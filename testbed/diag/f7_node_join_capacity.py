"""Registered node-local join-demand capacity predictor versus frozen F7."""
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
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from dfps import sim as sim_module  # noqa: E402
from dfps.sim import COLD, IDLE  # noqa: E402
from testbed.diag import f7_donor_swap as donor  # noqa: E402
from testbed.diag import f7_workflow_donor as workflow  # noqa: E402

OUT = ROOT / "results/host-network/f7-node-join-capacity-v1"
RESERVATION = OUT / "training-seed-reservation.json"
FROZEN = OUT / "implementation-frozen.json"
APP = "660.map-reduce"
ARMS = ("f7", "f7-node-join")
HORIZON_S = 60.0
COOLDOWN_S = 60.0
EPS = 1e-9
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 20261201
MAX_CELL_S = 45 * 60
donor.OUT = OUT

SOURCE_FILES = (
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/matching.py", "dfps/model.py",
    "dfps/network.py", "dfps/o3s.py", "dfps/queueing.py", "dfps/sim.py",
    "dfps/solution.py", "testbed/controller_check.py", "testbed/frozen_live.py",
    "testbed/sebs_scenario.py", "testbed/sebs_profiles.json",
    "testbed/network_profiles/host1-lan-120.json", "testbed/diag/f7_donor_swap.py",
    "testbed/diag/f7_workflow_donor.py", "testbed/diag/f7_node_join_capacity.py",
    "data/traces_cache/F1_dev_top200_devsel.npy",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest_json(value) -> str:
    return hashlib.sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def atomic_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def freeze_sources():
    reservation_hash = sha(RESERVATION)
    hashes = {name: sha(ROOT / name) for name in SOURCE_FILES}
    frozen = {"study": "f7-node-join-capacity-v1", "registered_rule": "node-local-join-pressure-v1",
              "reservation_sha256": reservation_hash, "source_sha256": hashes,
              "python": platform.python_version(), "numpy": np.__version__,
              "created_before_outcome_runs": True}
    atomic_json(FROZEN, frozen)
    print(json.dumps({"frozen": str(FROZEN), "source_files": len(hashes),
                      "reservation_sha256": reservation_hash}, indent=2))


def verify_frozen():
    if not FROZEN.exists():
        raise RuntimeError("implementation freeze is missing; use --freeze before running cells")
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if frozen.get("study") != "f7-node-join-capacity-v1" or not frozen.get("created_before_outcome_runs"):
        raise RuntimeError("implementation freeze is malformed")
    if frozen.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("trace reservation changed after implementation freeze")
    for name, expected in frozen["source_sha256"].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"frozen source changed: {name}")
    return frozen


def read_seeds():
    manifest = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if manifest.get("study") != "f7-node-join-capacity-v1" or not manifest.get("metadata_only"):
        raise ValueError("fresh metadata-only training reservation missing")
    return tuple(map(int, manifest["seeds"]))


def _function_work(sim, node: int, f: int) -> tuple[float, int, float]:
    """Observable next-60-second work, unstarted-task count and join-work subset."""
    work = 0.0
    unstarted = 0
    join_work = 0.0
    for row in getattr(sim, "_active_workflow_tasks", {}).values():
        req = row["req"]
        if req.plan is None:
            continue
        for task in row["not_started"]:
            assigned = row.get("assigned", {}).get(int(task), int(req.plan[int(task)]))
            if int(req.wf.ft[int(task)]) != f or int(assigned) != node:
                continue
            nominal = float(sim.exec_time[f])
            work += nominal
            unstarted += 1
            if len(req.wf.parents[int(task)]) >= 2:
                join_work += nominal
    for ins in sim.inst[node][f]:
        if ins.state == sim_module.BUSY and ins.run is not None:
            elapsed = max(0.0, float(sim.now - ins.run.t_start))
            work += max(0.0, float(sim.exec_time[f]) - elapsed)
    lam = np.asarray(sim.lam, dtype=float)
    if lam.shape == (sim.F, sim.N):
        work += HORIZON_S * max(0.0, float(lam[f, node])) * float(sim.exec_time[f])
    return work, unstarted, join_work


def _has_target_pending(sim, f: int) -> bool:
    if any(int(f) in row for row in sim.pending_add):
        return True
    for node in range(sim.N):
        for g in range(sim.F):
            for ins in sim.inst[node][g]:
                final_f = ins.swap_to if ins.swap_to is not None else ins.f
                if final_f == f and (ins.state == COLD or ins.swap_to is not None):
                    return True
    return False


def _local_idle_can_serve(sim, node: int, f: int, run) -> bool:
    total = float(run.total)
    room = float(sim.esc[node] - sim.storage_used[node])
    if room + total < total - EPS:
        return False
    for ins in sim.inst[node][f]:
        if ins.state == IDLE and ins.run is None and ins.swap_to is None:
            return True
    return False


def _feasible_candidates(sim, node: int, target_f: int):
    candidates = []
    used = float(sim.cnt[:, node] @ sim.sc.fw)
    for donor_f in range(sim.F):
        if donor_f == target_f or int(sim.cnt[donor_f, node]) < 2:
            continue
        if donor.queue_count(sim, donor_f) > 0:
            continue
        if used - float(sim.sc.fw[donor_f]) + float(sim.sc.fw[target_f]) > float(sim.sc.ecc[node]) + EPS:
            continue
        idle = next((ins for ins in sim.inst[node][donor_f]
                     if ins.state == IDLE and ins.run is None and ins.swap_to is None), None)
        if idle is not None:
            candidates.append((int(donor_f), idle,
                               float(sim.sc.ecc[node] - used + sim.sc.fw[donor_f] - sim.sc.fw[target_f])))
    return candidates


def _pressure(work: float, replicas: int) -> float:
    return float(work) / max(1, int(replicas))


def _install_node_join_policy(sim):
    active = workflow._track_arrived_workflows(sim)
    native_enqueue = sim._enqueue

    def tracked_enqueue(_sim, run, node):
        result = native_enqueue(run, node)
        row = active.get(int(run.req.id))
        if row is not None:
            row.setdefault("assigned", {})[int(run.task)] = int(run.node)
        return result

    sim._enqueue = MethodType(tracked_enqueue, sim)
    native_relocate = sim.relocate

    def tracked_relocate(_sim, run, node):
        result = native_relocate(run, node)
        row = active.get(int(run.req.id))
        if row is not None:
            row.setdefault("assigned", {})[int(run.task)] = int(run.node)
        return result

    sim.relocate = MethodType(tracked_relocate, sim)
    state = {"opportunities": 0, "join_queue_decisions": 0, "eligible_action_sets": 0,
             "successful_swaps": [], "skip_reasons": {}, "seen": set(),
             "last_by_node_target": {}, "check_ms": [], "layout_snapshots": [], "scores": []}
    native_dispatch = sim._dispatch
    native_decide = sim.adjuster.decide

    def bump(reason):
        state["skip_reasons"][reason] = state["skip_reasons"].get(reason, 0) + 1

    def wrapped_dispatch(_sim, k, f):
        native_dispatch(k, f)
        if _sim.now < donor.WARMUP_S - EPS or _sim.now >= donor.DURATION_S - EPS:
            return
        queue = _sim.queue[k][f]
        if not queue:
            return
        joins = [run for run in queue if len(run.req.wf.parents[int(run.task)]) >= 2]
        if not joins:
            return
        run = min(joins, key=lambda x: (float(x.t_enq), int(x.req.id), int(x.task)))
        key = (round(float(_sim.now), 9), int(k), int(f), int(run.req.id), int(run.task))
        if key in state["seen"]:
            return
        state["seen"].add(key)
        state["opportunities"] += 1
        state["join_queue_decisions"] += 1
        started = time.perf_counter()
        try:
            if _local_idle_can_serve(_sim, int(k), int(f), run):
                bump("usable_idle_target_on_same_node")
                return
            if _has_target_pending(_sim, int(f)):
                bump("target_cold_or_pending")
                return
            cooldown_key = (int(k), int(f))
            previous = state["last_by_node_target"].get(cooldown_key, -math.inf)
            if _sim.now - previous < COOLDOWN_S - EPS:
                bump("node_target_cooldown")
                return

            target_work, target_unstarted, target_join_work = _function_work(_sim, int(k), int(f))
            target_n = int(_sim.cnt[int(f), int(k)])
            scored = []
            feasible = _feasible_candidates(_sim, int(k), int(f))
            state["eligible_action_sets"] += 1
            for donor_f, ins, margin in feasible:
                donor_work, donor_unstarted, donor_join_work = _function_work(_sim, int(k), donor_f)
                donor_n = int(_sim.cnt[donor_f, int(k)])
                before = max(_pressure(target_work, target_n), _pressure(donor_work, donor_n))
                target_after = float(_sim.cold_start[int(f)]) + _pressure(target_work, target_n + 1)
                after = max(target_after, _pressure(donor_work, donor_n - 1))
                gain = before - after
                scored.append({"gain_work_s": float(gain), "donor_function": donor_f,
                               "instance": ins, "capacity_margin_after": margin,
                               "target_work_s": float(target_work), "target_unstarted_tasks": target_unstarted,
                               "target_join_work_s": float(target_join_work),
                               "donor_work_s": float(donor_work), "donor_unstarted_tasks": donor_unstarted,
                               "donor_join_work_s": float(donor_join_work),
                               "target_replicas_before": target_n, "donor_replicas_before": donor_n,
                               "pressure_before_s": float(before),
                               "target_pressure_after_s": float(target_after),
                               "pressure_after_s": float(after)})
            scored.sort(key=lambda x: (-x["gain_work_s"], x["donor_function"]))
            state["scores"].append({"time_s": float(_sim.now), "node": int(k), "target_function": int(f),
                                    "queued_join_request": int(run.req.id), "queued_join_task": int(run.task),
                                    "queued_join_wait_s": max(0.0, float(_sim.now - run.t_enq)),
                                    "target_work_s": float(target_work), "target_join_work_s": float(target_join_work),
                                    "candidates": [{key: value for key, value in item.items() if key != "instance"}
                                                   for item in scored]})
            if not scored or scored[0]["gain_work_s"] <= EPS:
                bump("no_positive_feasible_local_conversion")
                return

            best = scored[0]
            donor_f, ins = int(best["donor_function"]), best["instance"]
            counts_before = int(_sim.cnt[:, int(k)].sum())
            _sim.swap_instance(int(k), donor_f, int(f))
            _sim._fst_cache = {}
            if int(_sim.cnt[:, int(k)].sum()) != counts_before:
                raise AssertionError("node join conversion changed the per-node replica count")
            if int(_sim.cnt[donor_f, int(k)]) < 1:
                raise AssertionError("node join conversion removed the donor's last local replica")
            if float(_sim.cnt[:, int(k)] @ _sim.sc.fw) > float(_sim.sc.ecc[int(k)]) + EPS:
                raise AssertionError("node join conversion exceeded rounded weighted capacity")
            _sim.check_invariants()
            state["last_by_node_target"][cooldown_key] = float(_sim.now)
            state["successful_swaps"].append({
                "time_s": float(_sim.now), "node": int(k), "target_function": int(f),
                "donor_function": donor_f, "queued_join_request_id": int(run.req.id),
                "queued_join_task": int(run.task), "join_queue_len": sum(
                    1 for q in _sim.queue[int(k)][int(f)]
                    if len(q.req.wf.parents[int(q.task)]) >= 2),
                "target_work_s": best["target_work_s"], "target_join_work_s": best["target_join_work_s"],
                "donor_work_s": best["donor_work_s"], "gain_work_s": best["gain_work_s"],
                "pressure_before_s": best["pressure_before_s"], "pressure_after_s": best["pressure_after_s"],
                "capacity_margin_after": best["capacity_margin_after"],
                "cold_start_s": float(_sim.cold_start[int(f)])})
        finally:
            state["check_ms"].append((time.perf_counter() - started) * 1e3)

    def wrapped_decide(_adjuster, _sim):
        result = native_decide(_sim)
        state["layout_snapshots"].append({"time_s": float(_sim.now),
                                          "layout_node_by_function": _sim.cnt.T.astype(int).tolist(),
                                          "switch_log": dict(_adjuster.log[-1]) if _adjuster.log else None})
        return result

    sim._dispatch = MethodType(wrapped_dispatch, sim)
    sim.adjuster.decide = MethodType(wrapped_decide, sim.adjuster)
    return state


def _run_predictor(seed: int):
    original_install = donor.install_donor_policy
    holder = {}

    def install(sim):
        state = _install_node_join_policy(sim)
        holder["state"] = state
        return state

    donor.install_donor_policy = install
    try:
        result = donor.run_arm(int(seed), "f7-donor")
    finally:
        donor.install_donor_policy = original_install
    policy = result.get("donor_policy") or {}
    state = holder.get("state", {})
    policy["node_join_diagnostics"] = donor.safe({
        key: state.get(key) for key in (
            "opportunities", "join_queue_decisions", "eligible_action_sets",
            "skip_reasons", "check_ms", "scores")
    })
    result["donor_policy"] = policy
    result["study"] = "f7-node-join-capacity-v1"
    result["arm"] = "f7-node-join"
    return result


def run_cell(seed: int, arm: str):
    frozen = verify_frozen()
    if seed not in read_seeds() or arm not in ARMS:
        raise ValueError("cell is outside the frozen study")
    path = OUT / f"{APP}.s{seed}.{arm}.json"
    status_path = OUT / "cell-status" / f"{APP}.s{seed}.{arm}.json"
    runner_hash = sha(Path(__file__))
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("study") != "f7-node-join-capacity-v1" or old.get("runner_sha256") != runner_hash:
            raise RuntimeError(f"refusing incompatible existing result: {path}")
        return old
    started = time.perf_counter()
    status_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(status_path, {"seed": seed, "arm": arm, "state": "running",
                              "started_epoch_s": time.time(), "runner_sha256": runner_hash})

    def timeout_handler(_signum, _frame):
        raise TimeoutError(f"cell exceeded the registered {MAX_CELL_S} s limit")

    old_handler = signal.signal(signal.SIGALRM, timeout_handler)
    signal.alarm(MAX_CELL_S)
    try:
        result = donor.run_arm(seed, "f7") if arm == "f7" else _run_predictor(seed)
        result["study"] = "f7-node-join-capacity-v1"
        result["arm"] = arm
        result["runner_sha256"] = runner_hash
        result["implementation_freeze_sha256"] = sha(FROZEN)
        result["wall_s_new_runner"] = float(time.perf_counter() - started)
        if result["metrics"]["n_unfinished"] != 0 or result["metrics"]["n_completed"] != result["metrics"]["n_arrived"]:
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
    met = result["metrics"]
    swaps = len((result.get("donor_policy") or {}).get("successful_swaps", []))
    print(f"done seed={seed} arm={arm}: P99={met['p99_makespan']:.3f}s "
          f"completed={met['n_completed']}/{met['n_arrived']} swaps={swaps}", flush=True)
    return result


def paired_reduction_ci(values):
    arr = np.asarray(values, dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    samples = np.empty(BOOTSTRAP_REPS)
    for i in range(BOOTSTRAP_REPS):
        samples[i] = float(arr[rng.integers(0, len(arr), len(arr))].mean())
    return float(arr.mean()), [float(x) for x in np.percentile(samples, [2.5, 97.5])]


def analyze():
    verify_frozen()
    seeds = read_seeds()
    rows = []
    failed_cells = []
    reductions = []
    conversion_by_seed = {}
    for seed in seeds:
        f7_path = OUT / f"{APP}.s{seed}.f7.json"
        alt_path = OUT / f"{APP}.s{seed}.f7-node-join.json"
        if not (f7_path.exists() and alt_path.exists()):
            for arm, path in (("f7", f7_path), ("f7-node-join", alt_path)):
                if not path.exists():
                    status = OUT / "cell-status" / f"{APP}.s{seed}.{arm}.json"
                    failed_cells.append({"seed": seed, "arm": arm,
                                         "status": json.loads(status.read_text()) if status.exists() else "not run"})
            continue
        try:
            f7 = json.loads(f7_path.read_text(encoding="utf-8"))
            alt = json.loads(alt_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            failed_cells.append({"seed": seed, "arm": "pair", "status": f"unreadable result: {exc}"})
            continue
        for key in ("arrivals_hash", "initial_layout_hash"):
            if f7["scenario"].get(key) != alt["scenario"].get(key):
                failed_cells.append({"seed": seed, "arm": "pair", "status": f"matched scenario {key} mismatch"})
                break
        else:
            if f7.get("service_draw_hash") != alt.get("service_draw_hash"):
                failed_cells.append({"seed": seed, "arm": "pair", "status": "keyed service draw hash mismatch"})
                continue
            if any(int(r["metrics"]["n_unfinished"]) or
                   int(r["metrics"]["n_completed"]) != int(r["metrics"]["n_arrived"])
                   for r in (f7, alt)):
                failed_cells.append({"seed": seed, "arm": "pair", "status": "incomplete arm"})
                continue
            m0, m1 = f7["metrics"], alt["metrics"]
            reduction = (float(m0["p99_makespan"]) - float(m1["p99_makespan"])) / float(m0["p99_makespan"])
            reductions.append(reduction)
            swaps = len((alt.get("donor_policy") or {}).get("successful_swaps", []))
            conversion_by_seed[seed] = swaps
            n = max(1, int(m1["n_completed"]))
            rows.append({"seed": seed, "arrived": int(m0["n_arrived"]), "f7_completed": int(m0["n_completed"]),
                         "predictor_completed": int(m1["n_completed"]), "unfinished": 0,
                         "f7_p99_s": float(m0["p99_makespan"]), "predictor_p99_s": float(m1["p99_makespan"]),
                         "p99_reduction_pct": 100.0 * reduction,
                         "f7_mean_s": float(m0["avg_makespan"]), "predictor_mean_s": float(m1["avg_makespan"]),
                         "f7_p50_s": float(m0["p50_makespan"]), "predictor_p50_s": float(m1["p50_makespan"]),
                         "f7_cross_host_mb_per_workflow": float(f7.get("resources", {}).get("cross_host_mb", 0.0)) /
                         max(1, int(m0["n_completed"])),
                         "predictor_cross_host_mb_per_workflow": float(alt.get("resources", {}).get("cross_host_mb", 0.0)) / n,
                         "conversions": swaps,
                         "eligible_join_decisions": int((alt.get("donor_policy") or {}).get("node_join_diagnostics", {}).get(
                             "join_queue_decisions", 0))})
            continue
        # A scenario mismatch is a failed pair; retain the cell identifiers and move on.
        continue

    mean_reduction, ci = paired_reduction_ci(reductions) if reductions else (None, [None, None])
    active_seeds = sum(v > 0 for v in conversion_by_seed.values())
    total_conversions = sum(conversion_by_seed.values())
    per_seed_wins = sum(x >= 0.01 for x in reductions)
    passed = (len(rows) == 6 and mean_reduction is not None and mean_reduction >= 0.01 and
              ci[0] is not None and ci[0] > 0 and per_seed_wins >= 4 and
              total_conversions >= 12 and active_seeds >= 4)
    report = {"study": "f7-node-join-capacity-v1", "arms": list(ARMS), "seeds": list(seeds),
              "primary": "equal-weight mean paired per-trace relative reduction in arrival-to-completion P99",
              "mean_paired_reduction_pct": 100.0 * mean_reduction,
              "paired_trace_bootstrap_95pct_ci_pct": [100.0 * x for x in ci],
              "traces_improving_at_least_1pct": per_seed_wins,
              "successful_conversions": total_conversions,
              "traces_with_at_least_one_conversion": active_seeds,
              "all_pairs_complete_and_matched": len(rows) == 6,
              "valid_pairs": len(rows), "failed_or_missing_cells": failed_cells,
              "advance_rule_passed": bool(passed), "rows": rows,
              "formal_evaluation_opened": False}
    atomic_json(OUT / "registered-report.json", report)
    if mean_reduction is None:
        mean_text, ci_text = "not estimable", "not estimable"
    else:
        mean_text = f"{100*mean_reduction:.2f}%"
        ci_text = f"{100*ci[0]:.2f}% to {100*ci[1]:.2f}%"
    lines = ["# Registered node-specific join-demand capacity study", "",
             f"Advance rule passed: **{passed}**. Mean paired P99 reduction: **{mean_text}** "
             f"(paired trace-bootstrap 95% CI {ci_text}).",
             f"At least 1% P99 gain on {per_seed_wins}/6 traces; {total_conversions} conversions on {active_seeds}/6 traces.", "",
             "| Seed | Completed | F7 P99 (s) | Predictor P99 (s) | P99 reduction | F7 mean (s) | Predictor mean (s) | Conversions | Cross-host MB/workflow F7 → predictor |",
             "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row['seed']} | {row['arrived']:,}/{row['arrived']:,} | {row['f7_p99_s']:.3f} | "
                     f"{row['predictor_p99_s']:.3f} | {row['p99_reduction_pct']:+.2f}% | "
                     f"{row['f7_mean_s']:.3f} | {row['predictor_mean_s']:.3f} | {row['conversions']} | "
                     f"{row['f7_cross_host_mb_per_workflow']:.4f} → {row['predictor_cross_host_mb_per_workflow']:.4f} |")
    if failed_cells:
        lines += ["", "Failed or missing cells:", ""]
        lines.extend(f"- seed {item['seed']} {item['arm']}: {item['status']}" for item in failed_cells)
    lines += ["", "P99 is the registered optimization outcome. Mean and cross-host MB are diagnostics. "
              "The trace is the experimental unit; individual workflows/conversions are not treated as independent samples.", ""]
    (OUT / "registered-report.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("mean_paired_reduction_pct", "paired_trace_bootstrap_95pct_ci_pct",
                                              "traces_improving_at_least_1pct", "successful_conversions",
                                              "traces_with_at_least_one_conversion", "advance_rule_passed")}, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", action="store_true", help="freeze source and reservation hashes before outcomes")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--arm", choices=ARMS)
    parser.add_argument("--analyze", action="store_true")
    parser.add_argument("--run-all", action="store_true", help="run all registered cells")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    if args.freeze:
        freeze_sources()
    elif args.analyze:
        analyze()
    elif args.run_all:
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
        print(json.dumps({"submitted": len(jobs), "failures": failures}, indent=2))
    elif args.seed is not None and args.arm:
        row = run_cell(args.seed, args.arm)
        print(json.dumps({"seed": args.seed, "arm": args.arm,
                          "p99_s": row["metrics"]["p99_makespan"],
                          "completed": row["metrics"]["n_completed"],
                          "arrived": row["metrics"]["n_arrived"]}, indent=2))
    else:
        parser.error("choose --freeze, --analyze, or --seed SEED --arm ARM")


if __name__ == "__main__":
    main()
