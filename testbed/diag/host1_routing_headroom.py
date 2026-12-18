"""Paired F7 versus queue-plus-transfer on-demand routing with enqueue headroom traces."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import signal
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps import traces
from dfps.ondemand import OnDemandSim
from dfps.queue_transfer import QueueTransferPolicy, headroom_snapshot
from dfps.sim import Sim
from dfps.solution import IDLE
from testbed import controller_check, sebs_scenario
from testbed.diag.host1_replica_destinations import PROFILE
from testbed.diag.host1_outcome_labels import digest_arrivals
from dfps.nsga2 import PlacementProblem

APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
SEEDS = (1102, 1103)
DURATION = {"680.excamera": 1080.0}
WARMUP = {"680.excamera": 180.0}
OUT = ROOT / "results/host-network/routing-headroom"


def scenario(app, seed):
    duration = DURATION.get(app, 960.0)
    sc, sampler = sebs_scenario.build(
        seed, rho=0.5, ne=10, duration_s=duration, apps=[app], arrivals="azure",
        weights="memory", peak_tasks_cap=0.0, network_model="HOST-1",
        network_profile=PROFILE)
    rate = np.asarray(sc.meta["rate_series"], dtype=float)
    sc.arrivals = traces.thin_arrivals(
        rate[None, :], 60.0, duration, 10, np.random.default_rng(seed + 94000))
    sc.meta.update(rho=0.5, rho_nominal=0.5,
                   rate_series=rate.tolist(), peak_tasks_cap=None,
                   n_arrivals=len(sc.arrivals))
    initial = PlacementProblem(
        sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]), fw=sc.fw
    ).random(np.random.default_rng(seed))
    return sc, sampler, initial


def task_key(run):
    return (int(run.req.id), int(run.task))


def summarize_tasks(tasks):
    classes = ("idle_feasible_alternative", "replica_exists_but_busy_or_cold",
               "can_create_or_recycle_now", "temporarily_capacity_blocked",
               "storage_or_capacity_blocked")
    counts = {name: 0 for name in classes}
    for row in tasks:
        counts[row["headroom"]["category"]] += 1
    started = [row for row in tasks if row.get("started")]
    waits = [row["enqueue_to_start_s"] for row in started
             if row["enqueue_to_start_s"] > 1e-9]
    slow_n = int(math.ceil(0.01 * len(waits))) if waits else 0
    slow = sorted((row for row in started if row["enqueue_to_start_s"] > 1e-9),
                  key=lambda row: (-row["enqueue_to_start_s"], row["request"], row["task"]))[:slow_n]
    slow_counts = {name: 0 for name in classes}
    for row in slow:
        slow_counts[row["headroom"]["category"]] += 1
    return {
        "tasks_with_headroom_snapshot": len(tasks),
        "tasks_without_start_at_stop": len(tasks) - len(started),
        "tasks_with_positive_wait": len(waits),
        "all_task_category_counts": counts,
        "positive_wait_p50_s": float(np.percentile(waits, 50)) if waits else 0.0,
        "positive_wait_p99_s": float(np.percentile(waits, 99)) if waits else 0.0,
        "slow_positive_wait_definition": "top 1% of positive first-enqueue-to-start delays",
        "slow_task_count": len(slow),
        "slow_task_category_counts": slow_counts,
        "slow_tasks": slow,
    }


def _record_start(sim, ins, run, table, od=False):
    key = task_key(run)
    row = table.get(key)
    if row is None or row.get("started"):
        return
    start = float(sim.now)
    enqueue = float(row["enqueue_time"])
    total = max(0.0, start - enqueue)
    if od:
        acquired = getattr(sim, "_headroom_acquired", {}).get(key)
        cold = max(0.0, start - acquired) if acquired is not None else 0.0
        cold = min(cold, float(sim.cold_start[run.f]))
    else:
        warm_at = float(getattr(ins, "warm_at", 0.0))
        cold = max(0.0, min(start, warm_at) - enqueue) if warm_at > enqueue else 0.0
    row.update(start_time=start, enqueue_to_start_s=total,
               cold_wait_estimate_s=cold, queue_wait_estimate_s=max(0.0, total - cold),
               started=True)


def run_arm(app, seed, arm):
    signal.alarm(1800)
    sc, sampler, initial = scenario(app, seed)
    duration, warmup = DURATION.get(app, 960.0), WARMUP.get(app, 60.0)
    arrivals_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    if arm == "f7":
        build, _, _ = controller_check.systems("frozen7")
        sim, adjuster = build(sc, initial, seed, warmup=warmup, duration=duration,
                              exec_sampler=sampler, record_requests=True)
        policy = None
    elif arm == "qtransfer":
        policy = QueueTransferPolicy()
        sim = OnDemandSim(sc, policy, seed=seed + 400, duration=duration,
                          warmup=warmup, exec_sampler=sampler, record_requests=True)
        adjuster = None
    else:
        raise ValueError(arm)
    sim.track_res = True
    heartbeat = OUT / f"hb-{app}.s{seed}.{arm}.log"
    if heartbeat.exists():
        heartbeat.unlink()
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    tasks = {}
    sim._headroom_acquired = {}

    def remember(run, k):
        key = task_key(run)
        if key in tasks or not sim.in_window(run.req.t_arr):
            return
        tasks[key] = {
            "request": key[0], "task": key[1], "function": int(run.f),
            "chosen_node": int(k), "enqueue_time": float(sim.now),
            "headroom": headroom_snapshot(sim, run.f, k, run.total),
        }

    t0 = time.perf_counter()
    if arm == "f7":
        base_enqueue, base_start = Sim._enqueue, Sim._start

        def enqueue(s, run, k):
            if s is sim and run.t_first is None and s.cnt[run.f, k] > 0:
                remember(run, k)
            return base_enqueue(s, run, k)

        def start(s, ins, run):
            if s is sim:
                _record_start(s, ins, run, tasks, od=False)
            return base_start(s, ins, run)

        with patch.object(Sim, "_enqueue", enqueue), patch.object(Sim, "_start", start):
            result = sim.run()
    else:
        base_state, base_start, base_acquire = OnDemandSim._ev_state, OnDemandSim._start, OnDemandSim._acquire

        def state(s, r, t, c):
            if s is sim and r.pending[t] == 1 and s.in_window(r.t_arr):
                key = (int(r.id), int(t))
                # _ev_state will enqueue at this node after the last input arrives.
                class ReadyRun:
                    req, task, f, total = r, t, r.wf.ft[t], r.wf.input_total(t)
                remember(ReadyRun(), int(r.plan[t]))
                if policy is not None:
                    tasks[key]["pre_enqueue_defer_s"] = float(policy.deferral_s.get(key, 0.0))
            return base_state(s, r, t, c)

        def acquire(s, k, run):
            before = s.cold_starts_total
            ret = base_acquire(s, k, run)
            if s is sim and s.cold_starts_total > before:
                s._headroom_acquired[task_key(run)] = float(s.now)
            return ret

        def start(s, ins, run):
            if s is sim:
                _record_start(s, ins, run, tasks, od=True)
            return base_start(s, ins, run)

        with patch.object(OnDemandSim, "_ev_state", state), \
             patch.object(OnDemandSim, "_acquire", acquire), \
             patch.object(OnDemandSim, "_start", start):
            result = sim.run()
    wall_s = time.perf_counter() - t0
    sim.check_invariants()
    for row in tasks.values():
        row.pop("enqueue_time", None)
        row.pop("start_time", None)
    if result["n_completed"] + result["n_unfinished"] != result["n_arrived"]:
        raise ValueError("completion accounting mismatch")
    record = {
        "app": app, "seed": seed, "arm": arm,
        "scenario": {k: sc.meta.get(k) for k in (
            "rho", "rho_nominal", "rho_effective", "rho_peak", "peak_tasks_per_s",
            "trace_row", "trace_offset_min", "trace_span", "n_arrivals", "network_model",
            "capacity_model", "fw_rounding", "fw_load_error")},
        "arrival_hash": arrivals_hash,
        "exec_sampler": "CRN keyed by (seed, request id, task)",
        "metrics": {k: result.get(k) for k in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived", "n_completed",
            "n_unfinished", "cold_starts", "cold_starts_total", "n_recycled", "n_moved",
            "mb_relocated", "provisioned_container_s", "warm_idle_slot_s", "state_mb",
            "same_host_mb", "cross_host_mb", "event_hash")},
        "resources": result.get("resources"),
        "task_headroom": summarize_tasks(list(tasks.values())),
        "wall_s": wall_s,
        "adjuster": (None if adjuster is None else {
            "n_adjust": result.get("n_adjust"), "n_moved": result.get("n_moved"),
            "adjust_ms_p95": result.get("adjust_ms_p95")}),
        "policy": (None if policy is None else {
            "name": policy.name, "decisions": policy.n_decisions,
            "no_feasible_decisions": policy.no_feasible,
            "decision_ms_p95": float(np.percentile(policy.decision_ms, 95)) if policy.decision_ms else 0.0,
            "decision_ms_mean": float(np.mean(policy.decision_ms)) if policy.decision_ms else 0.0,
            "deferred_task_s": float(sum(x.get("pre_enqueue_defer_s", 0.0) for x in tasks.values()))}),
    }
    return record


def write_reservation():
    path = OUT / "seed-reservation.json"
    if path.exists():
        existing = json.loads(path.read_text())
        if all(isinstance(row.get("trace_span_min"), int)
               for rows in existing.get("segments", {}).values() for row in rows):
            return existing
    segments = {}
    for seed in SEEDS:
        rows = []
        for app in APPS:
            sc, _, _ = scenario(app, seed)
            rows.append({"app": app, "trace_row": sc.meta["trace_row"],
                         "trace_offset_min": sc.meta["trace_offset_min"],
                         "trace_span_min": int(DURATION.get(app, 960.0) / 60),
                         "trace_peak_to_mean": sc.meta["trace_peak_to_mean"]})
        segments[str(seed)] = rows
    reservation = {"status": "reserved_before_outcomes", "metadata_files_scanned": 2470,
                   "minimum_gap_min": 30, "apps": list(APPS), "seeds": list(SEEDS),
                   "demand": "nominal rho=0.5, uncapped", "segments": segments}
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(reservation, indent=2))
    return reservation


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", choices=APPS, required=True)
    parser.add_argument("--seed", type=int, choices=SEEDS, required=True)
    parser.add_argument("--arm", choices=("f7", "qtransfer"), required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    write_reservation()
    dest = OUT / f"{args.app}.s{args.seed}.{args.arm}.json"
    if dest.exists():
        raise SystemExit(f"refuse overwrite: {dest}")
    row = run_arm(args.app, args.seed, args.arm)
    dest.write_text(json.dumps(row, allow_nan=False))
    print(json.dumps({"saved": str(dest), "metrics": row["metrics"],
                      "slow_tasks": row["task_headroom"]["slow_task_category_counts"]}), flush=True)


if __name__ == "__main__":
    main()
