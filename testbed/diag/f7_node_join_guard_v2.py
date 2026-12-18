"""Registered donor-capacity guard comparison for MapReduce P99."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
from pathlib import Path
import platform
import signal
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed.diag import f7_donor_swap as donor  # noqa: E402
from testbed.diag import f7_node_join_capacity as node_join  # noqa: E402

OUT = ROOT / "results/host-network/f7-node-join-guard-v2"
RESERVATION = OUT / "training-seed-reservation.json"
FROZEN = OUT / "implementation-frozen.json"
APP = "660.map-reduce"
ARMS = ("f7", "f7-node-join", "f7-node-join-guard")
HORIZON_S = 60.0
EPS = 1e-9
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 20261202
MAX_CELL_S = 45 * 60

donor.OUT = OUT
node_join.donor.OUT = OUT

SOURCE_FILES = (
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/matching.py", "dfps/model.py",
    "dfps/network.py", "dfps/o3s.py", "dfps/queueing.py", "dfps/sim.py", "dfps/solution.py",
    "testbed/controller_check.py", "testbed/frozen_live.py", "testbed/sebs_scenario.py",
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "testbed/diag/f7_donor_swap.py", "testbed/diag/f7_workflow_donor.py",
    "testbed/diag/f7_node_join_capacity.py", "testbed/diag/f7_node_join_guard_v2.py",
    "testbed/diag/reserve_f7_node_join_guard_v2.py", "data/traces_cache/F1_dev_top200_devsel.npy",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def read_reservation():
    manifest = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if manifest.get("study") != "f7-node-join-guard-v2" or not manifest.get("metadata_only"):
        raise RuntimeError("metadata-only trace reservation is missing or malformed")
    return manifest


def freeze_sources():
    # Also verify that the previous, unguarded predictor still matches its own freeze.
    prior = node_join.verify_frozen()
    hashes = {name: sha(ROOT / name) for name in SOURCE_FILES}
    frozen = {
        "study": "f7-node-join-guard-v2",
        "registered_rule": "60-second-donor-capacity-sufficiency-v1",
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
    if frozen.get("study") != "f7-node-join-guard-v2" or not frozen.get("created_before_outcome_runs"):
        raise RuntimeError("guard study freeze is malformed")
    if frozen.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("trace reservation changed after implementation freeze")
    if frozen.get("prior_node_join_freeze_sha256") != sha(node_join.FROZEN):
        raise RuntimeError("prior predictor freeze changed")
    node_join.verify_frozen()
    for name, expected in frozen["source_sha256"].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"frozen source changed: {name}")
    return frozen


def read_seeds():
    return tuple(int(seed) for seed in read_reservation()["seeds"])


def summarize(values):
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {"n": 0, "mean": None, "p99": None}
    return {"n": int(len(a)), "mean": float(a.mean()), "p99": float(np.percentile(a, 99))}


def _run_guarded_predictor(seed: int):
    """Run the frozen node-join predictor with a candidate-level donor guard."""
    original = node_join._feasible_candidates
    audit = {"candidates_checked": 0, "candidates_allowed": 0, "candidates_rejected": 0,
             "rejections": []}

    def guarded_candidates(sim, node, target_f):
        candidates = original(sim, node, target_f)
        allowed = []
        for donor_f, instance, capacity_margin in candidates:
            donor_work, _n_unstarted, _join_work = node_join._function_work(sim, int(node), int(donor_f))
            donor_before = int(sim.cnt[int(donor_f), int(node)])
            donor_after = donor_before - 1
            capacity_s = HORIZON_S * donor_after
            passes = donor_after >= 1 and donor_work <= capacity_s + EPS
            audit["candidates_checked"] += 1
            record = {
                "time_s": float(sim.now), "node": int(node), "target_function": int(target_f),
                "donor_function": int(donor_f), "donor_replicas_before": donor_before,
                "donor_replicas_after": donor_after, "estimated_donor_work_s": float(donor_work),
                "remaining_60s_capacity_s": float(capacity_s), "passed": bool(passes),
            }
            if passes:
                audit["candidates_allowed"] += 1
                allowed.append((donor_f, instance, capacity_margin))
            else:
                audit["candidates_rejected"] += 1
                audit["rejections"].append(record)
        return allowed

    node_join._feasible_candidates = guarded_candidates
    try:
        result = node_join._run_predictor(int(seed))
    finally:
        node_join._feasible_candidates = original
    policy = result.get("donor_policy") or {}
    policy["guard_diagnostics"] = audit
    result["donor_policy"] = policy
    result["study"] = "f7-node-join-guard-v2"
    result["arm"] = "f7-node-join-guard"
    return result


def _run_arm_with_reserved_trace(seed: int, arm: str):
    """Assert reserved trace identity before donor.run_arm starts Sim.run."""
    expected = read_reservation()["segments"][str(seed)]
    native_scenario = donor.scenario

    def checked_scenario(requested_seed):
        built = native_scenario(requested_seed)
        sc = built[0]
        observed = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
        reserved = (int(expected["trace_row"]), int(expected["trace_offset_min"]))
        if int(requested_seed) != int(seed) or observed != reserved:
            raise RuntimeError(
                f"pre-run trace mismatch for seed {seed}: observed {observed}, reserved {reserved}"
            )
        return built

    donor.scenario = checked_scenario
    try:
        if arm == "f7":
            return donor.run_arm(int(seed), "f7")
        if arm == "f7-node-join":
            return node_join._run_predictor(int(seed))
        if arm == "f7-node-join-guard":
            return _run_guarded_predictor(int(seed))
        raise ValueError(f"unknown arm {arm}")
    finally:
        donor.scenario = native_scenario


def run_cell(seed: int, arm: str):
    frozen = verify_frozen()
    if seed not in read_seeds() or arm not in ARMS:
        raise ValueError("cell is outside the frozen study")
    path = OUT / f"{APP}.s{seed}.{arm}.json"
    status_path = OUT / "cell-status" / f"{APP}.s{seed}.{arm}.json"
    runner_hash = sha(Path(__file__))
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("study") != "f7-node-join-guard-v2" or old.get("runner_sha256") != runner_hash:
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
        result["study"] = "f7-node-join-guard-v2"
        result["arm"] = arm
        result["runner_sha256"] = runner_hash
        result["implementation_freeze_sha256"] = sha(FROZEN)
        result["wall_s_new_runner"] = float(time.perf_counter() - started)
        expected = read_reservation()["segments"][str(seed)]
        if (int(result["scenario"]["trace_row"]), int(result["scenario"]["trace_offset_min"])) != \
                (int(expected["trace_row"]), int(expected["trace_offset_min"])):
            raise RuntimeError("saved scenario trace metadata differs from the checked reservation")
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
    policy = result.get("donor_policy") or {}
    swaps = len(policy.get("successful_swaps", []))
    print(f"done seed={seed} arm={arm}: P99={metrics['p99_makespan']:.3f}s "
          f"completed={metrics['n_completed']}/{metrics['n_arrived']} conversions={swaps}", flush=True)
    return result


def bootstrap_mean(values):
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    draws = np.empty(BOOTSTRAP_REPS)
    for i in range(BOOTSTRAP_REPS):
        draws[i] = float(arr[rng.integers(0, len(arr), len(arr))].mean())
    return float(arr.mean()), [float(x) for x in np.percentile(draws, [2.5, 97.5])]


def analyze():
    verify_frozen()
    seeds = read_seeds()
    rows = []
    failures = []
    guard_reductions_vs_f7 = []
    unguarded_reductions_vs_f7 = []
    incremental_guard_reductions = []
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
        expected_segment = read_reservation()["segments"][str(seed)]
        valid = True
        for arm, result in results.items():
            if result.get("seed") != seed or result.get("app") != APP:
                failures.append({"seed": seed, "arm": arm, "status": "seed/app mismatch"})
                valid = False
            if result.get("scenario", {}).get("trace_row") != expected_segment["trace_row"] or \
                    result.get("scenario", {}).get("trace_offset_min") != expected_segment["trace_offset_min"]:
                failures.append({"seed": seed, "arm": arm, "status": "reserved trace window mismatch"})
                valid = False
            for key in ("arrivals_hash", "initial_layout_hash"):
                if result["scenario"].get(key) != reference["scenario"].get(key):
                    failures.append({"seed": seed, "arm": arm, "status": f"{key} mismatch"})
                    valid = False
            if result.get("service_draw_hash") != reference.get("service_draw_hash"):
                failures.append({"seed": seed, "arm": arm, "status": "keyed service-draw hash mismatch"})
                valid = False
            metrics = result["metrics"]
            if int(metrics["n_unfinished"]) or int(metrics["n_completed"]) != int(metrics["n_arrived"]):
                failures.append({"seed": seed, "arm": arm, "status": "incomplete workflow set"})
                valid = False
        if not valid:
            continue
        m_f7 = results["f7"]["metrics"]
        m_base = results["f7-node-join"]["metrics"]
        m_guard = results["f7-node-join-guard"]["metrics"]
        p_f7, p_base, p_guard = (float(m["p99_makespan"]) for m in (m_f7, m_base, m_guard))
        red_guard = (p_f7 - p_guard) / p_f7
        red_base = (p_f7 - p_base) / p_f7
        red_incremental = (p_base - p_guard) / p_base
        guard_reductions_vs_f7.append(red_guard)
        unguarded_reductions_vs_f7.append(red_base)
        incremental_guard_reductions.append(red_incremental)
        policy_base = results["f7-node-join"].get("donor_policy") or {}
        policy_guard = results["f7-node-join-guard"].get("donor_policy") or {}
        swaps_base = len(policy_base.get("successful_swaps", []))
        swaps_guard = len(policy_guard.get("successful_swaps", []))
        diag = policy_guard.get("guard_diagnostics") or {}
        denom = max(1, int(m_f7["n_completed"]))
        row = {
            "seed": seed, "arrived": int(m_f7["n_arrived"]), "completed": int(m_f7["n_completed"]),
            "unfinished": int(m_f7["n_unfinished"]),
            "f7_p99_s": p_f7, "node_join_p99_s": p_base, "guard_p99_s": p_guard,
            "guard_p99_reduction_vs_f7_pct": 100 * red_guard,
            "node_join_p99_reduction_vs_f7_pct": 100 * red_base,
            "guard_incremental_p99_reduction_vs_node_join_pct": 100 * red_incremental,
            "f7_mean_s": float(m_f7["avg_makespan"]), "node_join_mean_s": float(m_base["avg_makespan"]),
            "guard_mean_s": float(m_guard["avg_makespan"]),
            "f7_p50_s": float(m_f7["p50_makespan"]), "node_join_p50_s": float(m_base["p50_makespan"]),
            "guard_p50_s": float(m_guard["p50_makespan"]),
            "node_join_conversions": swaps_base, "guard_conversions": swaps_guard,
            "guard_candidates_checked": int(diag.get("candidates_checked", 0)),
            "guard_candidates_allowed": int(diag.get("candidates_allowed", 0)),
            "guard_candidates_rejected": int(diag.get("candidates_rejected", 0)),
            "f7_cross_host_mb_per_workflow": float(results["f7"].get("resources", {}).get("cross_host_mb", 0.0)) / denom,
            "node_join_cross_host_mb_per_workflow": float(results["f7-node-join"].get("resources", {}).get("cross_host_mb", 0.0)) / denom,
            "guard_cross_host_mb_per_workflow": float(results["f7-node-join-guard"].get("resources", {}).get("cross_host_mb", 0.0)) / denom,
        }
        row["guard_severe_regression_vs_f7"] = red_guard < -0.05
        row["node_join_severe_regression_vs_f7"] = red_base < -0.05
        rows.append(row)

    if guard_reductions_vs_f7:
        mean_guard, ci_guard = bootstrap_mean(guard_reductions_vs_f7)
        mean_incremental, ci_incremental = bootstrap_mean(incremental_guard_reductions)
        mean_base, ci_base = bootstrap_mean(unguarded_reductions_vs_f7)
    else:
        mean_guard = mean_incremental = mean_base = None
        ci_guard = ci_incremental = ci_base = [None, None]
    wins_guard = sum(x >= 0.01 for x in guard_reductions_vs_f7)
    severe_guard = sum(bool(r["guard_severe_regression_vs_f7"]) for r in rows)
    severe_base = sum(bool(r["node_join_severe_regression_vs_f7"]) for r in rows)
    protection_inconclusive = severe_base < 2
    protection_pass = (not protection_inconclusive and severe_guard <= 0.5 * severe_base)
    all_valid = len(rows) == len(seeds) and not failures
    primary_pass = (all_valid and mean_guard is not None and mean_guard >= 0.01 and
                    ci_guard[0] is not None and ci_guard[0] > 0 and wins_guard >= 8)
    passed = bool(primary_pass and protection_pass)
    report = {
        "study": "f7-node-join-guard-v2", "arms": list(ARMS), "seeds": list(seeds),
        "primary": "mean paired per-trace relative reduction in arrival-to-completion workflow P99, guard vs F7",
        "mean_guard_p99_reduction_vs_f7_pct": None if mean_guard is None else 100 * mean_guard,
        "guard_paired_trace_bootstrap_95pct_ci_pct": [None if x is None else 100 * x for x in ci_guard],
        "mean_node_join_p99_reduction_vs_f7_pct": None if mean_base is None else 100 * mean_base,
        "node_join_paired_trace_bootstrap_95pct_ci_pct": [None if x is None else 100 * x for x in ci_base],
        "mean_incremental_guard_p99_reduction_vs_node_join_pct": None if mean_incremental is None else 100 * mean_incremental,
        "incremental_guard_paired_trace_bootstrap_95pct_ci_pct": [None if x is None else 100 * x for x in ci_incremental],
        "guard_traces_improving_at_least_1pct": wins_guard,
        "severe_regressions_over_5pct_vs_f7": {"node_join": severe_base, "guard": severe_guard},
        "guard_protection_test_inconclusive": bool(protection_inconclusive),
        "guard_protection_rule_passed": bool(protection_pass),
        "all_12_pairs_complete_and_matched": bool(all_valid),
        "valid_pairs": len(rows), "failed_or_missing_cells": failures,
        "advance_rule_passed": passed, "rows": rows, "formal_evaluation_opened": False,
    }
    atomic_json(OUT / "registered-report.json", report)
    lines = [
        "# Registered donor-capacity guard study", "",
        f"Advance rule passed: **{passed}**. Guard mean paired P99 reduction vs F7: "
        f"**{('not estimable' if mean_guard is None else f'{100*mean_guard:.2f}%')}** "
        f"(paired trace-bootstrap 95% CI {('not estimable' if ci_guard[0] is None else f'{100*ci_guard[0]:.2f}% to {100*ci_guard[1]:.2f}%')}).",
        f"Guard improved P99 by at least 1% on {wins_guard}/{len(rows)} valid traces.",
        f"Severe (>5%) P99 regressions vs F7: unguarded {severe_base}; guarded {severe_guard}.", "",
        "| Seed | Complete/arrived | F7 P99 (s) | Node-join P99 (s) | Guard P99 (s) | Guard change vs F7 | Change vs unguarded | Conversions unguarded/guarded | Guard vetoes |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {row['seed']} | {row['completed']:,}/{row['arrived']:,} | {row['f7_p99_s']:.3f} | "
            f"{row['node_join_p99_s']:.3f} | {row['guard_p99_s']:.3f} | "
            f"{row['guard_p99_reduction_vs_f7_pct']:+.2f}% | "
            f"{row['guard_incremental_p99_reduction_vs_node_join_pct']:+.2f}% | "
            f"{row['node_join_conversions']}/{row['guard_conversions']} | {row['guard_candidates_rejected']} |"
        )
    lines += ["", "P99 is the registered optimization outcome. Mean, P50, queue metrics, and cross-host MB are diagnostics. "
              "The trace is the experimental unit; individual workflows and conversions are not independent samples.", ""]
    if failures:
        lines += ["Failed or missing cells:", ""]
        lines.extend(f"- seed {f['seed']} {f['arm']}: {f['status']}" for f in failures)
    (OUT / "registered-report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "mean_guard_p99_reduction_vs_f7_pct", "guard_paired_trace_bootstrap_95pct_ci_pct",
        "mean_incremental_guard_p99_reduction_vs_node_join_pct",
        "incremental_guard_paired_trace_bootstrap_95pct_ci_pct",
        "guard_traces_improving_at_least_1pct", "severe_regressions_over_5pct_vs_f7",
        "guard_protection_test_inconclusive", "advance_rule_passed", "valid_pairs",
    )}, indent=2), flush=True)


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
        result = run_cell(args.seed, args.arm)
        print(json.dumps({"seed": args.seed, "arm": args.arm,
                          "p99_s": result["metrics"]["p99_makespan"],
                          "completed": result["metrics"]["n_completed"],
                          "arrived": result["metrics"]["n_arrived"]}, indent=2), flush=True)
    elif args.run_all:
        verify_frozen()
        seeds = read_seeds()
        jobs = [(seed, arm) for seed in seeds for arm in ARMS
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
        status = {"expected": len(seeds) * len(ARMS), "submitted": len(jobs), "failures": failures}
        atomic_json(OUT / "run-status.json", status)
        print(json.dumps(status, indent=2), flush=True)
        if failures:
            raise SystemExit(f"{len(failures)} registered cell(s) failed")
    else:
        ap.error("choose --freeze, --analyze, --run-all, or --seed and --arm")


if __name__ == "__main__":
    main()
