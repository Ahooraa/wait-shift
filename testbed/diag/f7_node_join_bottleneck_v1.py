"""Registered cluster-bottleneck gate comparison for MapReduce P99."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import platform
from pathlib import Path
import signal
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed.diag import f7_donor_swap as donor  # noqa: E402
from testbed.diag import f7_node_join_capacity as node_join  # noqa: E402

OUT = ROOT / "results/host-network/f7-node-join-bottleneck-v1"
RESERVATION = OUT / "training-seed-reservation.json"
FROZEN = OUT / "implementation-frozen.json"
REGISTRATION = ROOT / "knowledge/synthesis/f7-node-join-bottleneck-gate.md"
APP = "660.map-reduce"
ARMS = ("f7", "f7-node-join", "f7-node-join-bottleneck")
HORIZON_S = 60.0
EPS = 1e-9
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 20261203
MAX_CELL_S = 45 * 60

donor.OUT = OUT
node_join.donor.OUT = OUT

SOURCE_FILES = (
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/matching.py", "dfps/model.py",
    "dfps/network.py", "dfps/o3s.py", "dfps/queueing.py", "dfps/sim.py", "dfps/solution.py",
    "testbed/controller_check.py", "testbed/frozen_live.py", "testbed/sebs_scenario.py",
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "testbed/diag/f7_donor_swap.py", "testbed/diag/f7_workflow_donor.py",
    "testbed/diag/f7_node_join_capacity.py", "testbed/diag/f7_node_join_bottleneck_v1.py",
    "testbed/diag/reserve_f7_node_join_bottleneck_v1.py",
    "data/traces_cache/F1_dev_top200_devsel.npy",
    "knowledge/synthesis/f7-node-join-bottleneck-gate.md",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def read_reservation():
    manifest = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if manifest.get("study") != "f7-node-join-bottleneck-v1" or not manifest.get("metadata_only"):
        raise RuntimeError("metadata-only trace reservation is missing or malformed")
    return manifest


def freeze_sources():
    prior = node_join.verify_frozen()
    hashes = {name: sha(ROOT / name) for name in SOURCE_FILES}
    frozen = {
        "study": "f7-node-join-bottleneck-v1",
        "registered_rule": "max-current-projected-work-per-replica-v1",
        "reservation_sha256": sha(RESERVATION),
        "prior_node_join_freeze_sha256": sha(node_join.FROZEN),
        "source_sha256": hashes,
        "python": platform.python_version(),
        "numpy": np.__version__,
        "created_before_outcome_runs": True,
    }
    atomic_json(FROZEN, frozen)
    print(json.dumps({"study": frozen["study"], "source_files": len(hashes),
                      "reservation_sha256": frozen["reservation_sha256"],
                      "prior_predictor_verified": bool(prior)}, indent=2), flush=True)


def verify_frozen():
    if not FROZEN.exists():
        raise RuntimeError("implementation freeze is missing; use --freeze before outcome runs")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if frozen.get("study") != "f7-node-join-bottleneck-v1" or not frozen.get("created_before_outcome_runs"):
        raise RuntimeError("implementation freeze is malformed")
    if frozen.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("trace reservation changed after implementation freeze")
    if frozen.get("prior_node_join_freeze_sha256") != sha(node_join.FROZEN):
        raise RuntimeError("prior node-join freeze changed")
    node_join.verify_frozen()
    for name, expected in frozen["source_sha256"].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"frozen source changed: {name}")
    return frozen


def read_seeds():
    return tuple(int(seed) for seed in read_reservation()["seeds"])


def _pressure(sim, f: int, k: int) -> float:
    """Current queue + busy work + trailing-rate work, divided by replica count."""
    mean = float(sim.exec_time[f])
    # F7's Sim stores queues as per-node/per-function deques rather than qcnt.
    work = float(len(sim.queue[k][f])) * mean
    for ins in sim.inst[k][f]:
        if ins.state == node_join.sim_module.BUSY and ins.run is not None:
            elapsed = max(0.0, float(sim.now - ins.run.t_start))
            work += max(0.0, mean - elapsed)
    lam = np.asarray(sim.lam, dtype=float)
    if lam.shape == (sim.F, sim.N):
        work += HORIZON_S * max(0.0, float(lam[f, k])) * mean
    return work / max(1, int(sim.cnt[f, k]))


def _run_bottleneck_predictor(seed: int):
    """Frozen node-join score, gated on the target cell being cluster-max pressure."""
    original = node_join._feasible_candidates
    audit = {"checks": 0, "passed": 0, "skipped": 0, "decision_ms": [],
             "skip_by_competitor": {}, "samples": []}

    def gated_candidates(sim, node, target_f):
        started = time.perf_counter()
        target_pressure = _pressure(sim, int(target_f), int(node))
        max_other, max_cell = -float("inf"), None
        for x in range(sim.F):
            for j in range(sim.N):
                if x == int(target_f) and j == int(node):
                    continue
                pressure = _pressure(sim, x, j)
                if pressure > max_other:
                    max_other, max_cell = pressure, (x, j)
        passed = target_pressure + EPS >= max_other
        audit["checks"] += 1
        audit["decision_ms"].append((time.perf_counter() - started) * 1e3)
        rec = {"time_s": float(sim.now), "node": int(node), "target_function": int(target_f),
               "target_pressure_s": float(target_pressure), "max_other_pressure_s": float(max_other),
               "max_other_function": int(max_cell[0]), "max_other_node": int(max_cell[1]),
               "passed": bool(passed)}
        audit["samples"].append(rec)
        if passed:
            audit["passed"] += 1
            return original(sim, node, target_f)
        audit["skipped"] += 1
        key = f"f{max_cell[0]}"
        audit["skip_by_competitor"][key] = audit["skip_by_competitor"].get(key, 0) + 1
        return []

    node_join._feasible_candidates = gated_candidates
    try:
        result = node_join._run_predictor(int(seed))
    finally:
        node_join._feasible_candidates = original
    policy = result.get("donor_policy") or {}
    # Keep compact timing summaries; retain all gate decisions for audit/replay analysis.
    times = np.asarray(audit.pop("decision_ms"), dtype=float)
    audit["decision_time_ms"] = {
        "n": int(len(times)), "mean": float(times.mean()) if len(times) else 0.0,
        "p50": float(np.percentile(times, 50)) if len(times) else 0.0,
        "p99": float(np.percentile(times, 99)) if len(times) else 0.0,
    }
    policy["bottleneck_gate"] = audit
    result["donor_policy"] = policy
    result["study"] = "f7-node-join-bottleneck-v1"
    result["arm"] = "f7-node-join-bottleneck"
    return result


def _run_arm_with_reserved_trace(seed: int, arm: str):
    expected = read_reservation()["segments"][str(seed)]
    native_scenario = donor.scenario

    def checked_scenario(requested_seed):
        built = native_scenario(requested_seed)
        sc = built[0]
        observed = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
        reserved = (int(expected["trace_row"]), int(expected["trace_offset_min"]))
        if int(requested_seed) != int(seed) or observed != reserved:
            raise RuntimeError(f"pre-run trace mismatch for seed {seed}: {observed} != {reserved}")
        return built

    donor.scenario = checked_scenario
    try:
        if arm == "f7":
            return donor.run_arm(int(seed), "f7")
        if arm == "f7-node-join":
            return node_join._run_predictor(int(seed))
        if arm == "f7-node-join-bottleneck":
            return _run_bottleneck_predictor(int(seed))
        raise ValueError(f"unknown arm {arm}")
    finally:
        donor.scenario = native_scenario


def run_cell(seed: int, arm: str):
    verify_frozen()
    if seed not in read_seeds() or arm not in ARMS:
        raise ValueError("cell is outside the frozen study")
    path = OUT / f"{APP}.s{seed}.{arm}.json"
    status_path = OUT / "cell-status" / f"{APP}.s{seed}.{arm}.json"
    runner_hash = sha(Path(__file__))
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("study") != "f7-node-join-bottleneck-v1" or old.get("runner_sha256") != runner_hash:
            raise RuntimeError(f"refusing incompatible existing result: {path}")
        return old
    status_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(status_path, {"seed": seed, "arm": arm, "state": "running",
                              "started_epoch_s": time.time(), "runner_sha256": runner_hash})
    started = time.perf_counter()

    def timeout_handler(_signum, _frame):
        raise TimeoutError(f"cell exceeded the registered {MAX_CELL_S} s limit")

    old_handler = signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(MAX_CELL_S)
    try:
        result = _run_arm_with_reserved_trace(int(seed), arm)
        result["study"] = "f7-node-join-bottleneck-v1"
        result["arm"] = arm
        result["runner_sha256"] = runner_hash
        result["implementation_freeze_sha256"] = sha(FROZEN)
        result["wall_s_new_runner"] = float(time.perf_counter() - started)
        expected = read_reservation()["segments"][str(seed)]
        if (int(result["scenario"]["trace_row"]), int(result["scenario"]["trace_offset_min"])) != \
                (int(expected["trace_row"]), int(expected["trace_offset_min"])):
            raise RuntimeError("saved scenario trace metadata differs from checked reservation")
        metrics = result["metrics"]
        if int(metrics["n_unfinished"]) or int(metrics["n_completed"]) != int(metrics["n_arrived"]):
            raise RuntimeError(f"incomplete run: {arm} seed {seed}")
        atomic_json(path, result)
        atomic_json(status_path, {"seed": seed, "arm": arm, "state": "complete",
                                  "ended_epoch_s": time.time(), "runner_sha256": runner_hash,
                                  "result": str(path)})
    except BaseException as exc:
        atomic_json(status_path, {"seed": seed, "arm": arm, "state": "failed",
                                  "ended_epoch_s": time.time(), "runner_sha256": runner_hash,
                                  "error_type": type(exc).__name__, "error": str(exc)})
        raise
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
    print(f"done seed={seed} arm={arm}: P99={metrics['p99_makespan']:.3f}s "
          f"completed={metrics['n_completed']}/{metrics['n_arrived']}", flush=True)
    return result


def _bootstrap(values):
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    sample_means = np.empty(BOOTSTRAP_REPS)
    for i in range(BOOTSTRAP_REPS):
        sample_means[i] = float(arr[rng.integers(0, len(arr), len(arr))].mean())
    return float(arr.mean()), [float(x) for x in np.percentile(sample_means, [2.5, 97.5])]


def analyze():
    verify_frozen()
    seeds = read_seeds()
    rows, failures = [], []
    red_gate, red_node, gate_vs_node = [], [], []
    for seed in seeds:
        results = {}
        for arm in ARMS:
            path = OUT / f"{APP}.s{seed}.{arm}.json"
            if not path.exists():
                status = OUT / "cell-status" / f"{APP}.s{seed}.{arm}.json"
                failures.append({"seed": seed, "arm": arm,
                                 "status": json.loads(status.read_text()) if status.exists() else "not run"})
                continue
            results[arm] = json.loads(path.read_text(encoding="utf-8"))
        if len(results) != len(ARMS):
            continue
        reference = results["f7"]
        expected = read_reservation()["segments"][str(seed)]
        valid = True
        for arm, result in results.items():
            if result.get("seed") != seed or result.get("app") != APP:
                failures.append({"seed": seed, "arm": arm, "status": "seed/app mismatch"}); valid = False
            scenario = result.get("scenario", {})
            if (scenario.get("trace_row"), scenario.get("trace_offset_min")) != \
                    (expected["trace_row"], expected["trace_offset_min"]):
                failures.append({"seed": seed, "arm": arm, "status": "reserved trace window mismatch"}); valid = False
            for key in ("arrivals_hash", "initial_layout_hash"):
                if scenario.get(key) != reference["scenario"].get(key):
                    failures.append({"seed": seed, "arm": arm, "status": f"{key} mismatch"}); valid = False
            if result.get("service_draw_hash") != reference.get("service_draw_hash"):
                failures.append({"seed": seed, "arm": arm, "status": "service-draw hash mismatch"}); valid = False
            m = result["metrics"]
            if int(m["n_unfinished"]) or int(m["n_completed"]) != int(m["n_arrived"]):
                failures.append({"seed": seed, "arm": arm, "status": "incomplete workflows"}); valid = False
        if not valid:
            continue
        m0, m1, m2 = (results[a]["metrics"] for a in ARMS)
        p0, p1, p2 = (float(m["p99_makespan"]) for m in (m0, m1, m2))
        r_gate, r_node, r_inc = (p0-p2)/p0, (p0-p1)/p0, (p1-p2)/p1
        red_gate.append(r_gate); red_node.append(r_node); gate_vs_node.append(r_inc)
        pg = (results["f7-node-join-bottleneck"].get("donor_policy") or {}).get("bottleneck_gate", {})
        swaps_node = len((results["f7-node-join"].get("donor_policy") or {}).get("successful_swaps", []))
        swaps_gate = len((results["f7-node-join-bottleneck"].get("donor_policy") or {}).get("successful_swaps", []))
        denom = max(1, int(m0["n_completed"]))
        rows.append({
            "seed": seed, "arrived": int(m0["n_arrived"]), "completed": int(m0["n_completed"]),
            "unfinished": int(m0["n_unfinished"]), "f7_p99_s": p0, "node_join_p99_s": p1,
            "gated_p99_s": p2, "gated_reduction_vs_f7_pct": 100*r_gate,
            "node_join_reduction_vs_f7_pct": 100*r_node,
            "gated_incremental_reduction_vs_node_join_pct": 100*r_inc,
            "f7_mean_s": float(m0["avg_makespan"]), "node_join_mean_s": float(m1["avg_makespan"]),
            "gated_mean_s": float(m2["avg_makespan"]), "f7_p50_s": float(m0["p50_makespan"]),
            "node_join_p50_s": float(m1["p50_makespan"]), "gated_p50_s": float(m2["p50_makespan"]),
            "node_join_conversions": swaps_node, "gated_conversions": swaps_gate,
            "gate_checks": int(pg.get("checks", 0)), "gate_passed": int(pg.get("passed", 0)),
            "gate_skipped": int(pg.get("skipped", 0)),
            "gate_decision_ms_mean": float((pg.get("decision_time_ms") or {}).get("mean", 0.0)),
            "f7_cross_host_mb_per_workflow": float(results["f7"].get("resources", {}).get("cross_host_mb", 0.0))/denom,
            "node_join_cross_host_mb_per_workflow": float(results["f7-node-join"].get("resources", {}).get("cross_host_mb", 0.0))/denom,
            "gated_cross_host_mb_per_workflow": float(results["f7-node-join-bottleneck"].get("resources", {}).get("cross_host_mb", 0.0))/denom,
        })
    mean_gate, ci_gate = _bootstrap(red_gate) if red_gate else (None, [None, None])
    mean_node, ci_node = _bootstrap(red_node) if red_node else (None, [None, None])
    mean_inc, ci_inc = _bootstrap(gate_vs_node) if gate_vs_node else (None, [None, None])
    wins = sum(r >= .01 for r in red_gate)
    conversion_total = sum(r["gated_conversions"] for r in rows)
    conversion_traces = sum(r["gated_conversions"] > 0 for r in rows)
    all_valid = len(rows) == len(seeds) and not failures
    passed = bool(all_valid and mean_gate is not None and mean_gate >= .01 and ci_gate[0] > 0 and
                  wins >= 8 and conversion_total >= 12 and conversion_traces >= 4)
    report = {
        "study": "f7-node-join-bottleneck-v1", "arms": list(ARMS), "seeds": list(seeds),
        "primary": "mean paired per-trace relative reduction in arrival-to-completion workflow P99, gated node-join vs F7",
        "mean_gated_p99_reduction_vs_f7_pct": None if mean_gate is None else 100*mean_gate,
        "gated_paired_trace_bootstrap_95pct_ci_pct": [None if x is None else 100*x for x in ci_gate],
        "mean_node_join_p99_reduction_vs_f7_pct": None if mean_node is None else 100*mean_node,
        "node_join_paired_trace_bootstrap_95pct_ci_pct": [None if x is None else 100*x for x in ci_node],
        "mean_gated_incremental_reduction_vs_node_join_pct": None if mean_inc is None else 100*mean_inc,
        "gated_vs_node_join_bootstrap_95pct_ci_pct": [None if x is None else 100*x for x in ci_inc],
        "gated_traces_improving_at_least_1pct": wins,
        "gated_conversion_total": conversion_total, "gated_conversion_traces": conversion_traces,
        "all_12_triplets_complete_and_matched": bool(all_valid), "valid_pairs": len(rows),
        "failed_or_missing_cells": failures, "advance_rule_passed": passed,
        "rows": rows, "formal_evaluation_opened": False,
    }
    atomic_json(OUT / "registered-report.json", report)
    lines = [
        "# Cluster-bottleneck gate study", "",
        f"Advance rule passed: **{passed}**. Gated mean paired P99 reduction vs F7: **{('not estimable' if mean_gate is None else f'{100*mean_gate:.2f}%')}** "
        f"(paired trace-bootstrap 95% CI {('not estimable' if ci_gate[0] is None else f'{100*ci_gate[0]:.2f}% to {100*ci_gate[1]:.2f}%')}).",
        f"At least 1% improvement: {wins}/{len(rows)} traces. Gated conversions: {conversion_total} across {conversion_traces} traces.",
        "", "| Seed | Complete/arrived | F7 P99 (s) | Node-join P99 (s) | Gated P99 (s) | Gated reduction vs F7 | Gate pass/checks | Conversions node-join/gated |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(f"| {row['seed']} | {row['completed']:,}/{row['arrived']:,} | {row['f7_p99_s']:.3f} | {row['node_join_p99_s']:.3f} | {row['gated_p99_s']:.3f} | {row['gated_reduction_vs_f7_pct']:+.2f}% | {row['gate_passed']}/{row['gate_checks']} | {row['node_join_conversions']}/{row['gated_conversions']} |")
    lines += ["", "P99 is the registered optimization outcome. Mean, P50, cross-host MB, and decision time are diagnostics. The trace is the experimental unit.", ""]
    if failures:
        lines += ["Failed or missing cells:", ""]
        lines.extend(f"- seed {f['seed']} {f['arm']}: {f['status']}" for f in failures)
    (OUT / "registered-report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "mean_gated_p99_reduction_vs_f7_pct", "gated_paired_trace_bootstrap_95pct_ci_pct",
        "mean_gated_incremental_reduction_vs_node_join_pct", "gated_vs_node_join_bootstrap_95pct_ci_pct",
        "gated_traces_improving_at_least_1pct", "gated_conversion_total", "gated_conversion_traces",
        "valid_pairs", "advance_rule_passed")}, indent=2), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--analyze", action="store_true")
    ap.add_argument("--run-all", action="store_true")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--arm", choices=ARMS)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    if args.freeze:
        freeze_sources()
    elif args.analyze:
        analyze()
    elif args.seed is not None and args.arm:
        run_cell(args.seed, args.arm)
    elif args.run_all:
        verify_frozen()
        jobs = [(seed, arm) for seed in read_seeds() for arm in ARMS
                if not (OUT / f"{APP}.s{seed}.{arm}.json").exists()]
        failures = []
        with ProcessPoolExecutor(max_workers=max(1, int(args.workers))) as pool:
            futures = {pool.submit(run_cell, seed, arm): (seed, arm) for seed, arm in jobs}
            for future in as_completed(futures):
                seed, arm = futures[future]
                try:
                    future.result()
                except BaseException as exc:
                    failures.append({"seed": seed, "arm": arm, "error": f"{type(exc).__name__}: {exc}"})
                    print(f"failed seed={seed} arm={arm}: {type(exc).__name__}: {exc}", flush=True)
        status = {"expected": len(read_seeds()) * len(ARMS), "submitted": len(jobs), "failures": failures}
        atomic_json(OUT / "run-status.json", status)
        print(json.dumps(status, indent=2), flush=True)
        if failures:
            raise SystemExit(f"{len(failures)} registered cell(s) failed")
    else:
        ap.error("choose --freeze, --analyze, --run-all, or --seed and --arm")


if __name__ == "__main__":
    main()
