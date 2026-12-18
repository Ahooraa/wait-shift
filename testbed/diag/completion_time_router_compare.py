"""Registered F7 vs projected-completion router training-seed comparison.

The evaluator deliberately reads only training-seed-reservation.json. It does
not open the separately reserved evaluation manifest.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.projected_router import CompletionTimeRouter, QueueWaitObserver
from testbed import frozen_live
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario

OUT = ROOT / "results/host-network/completion-time-router-v1/stage1"
TRAIN_MANIFEST = OUT.parent / "training-seed-reservation.json"
APPS = ("690.ml", "660.map-reduce")
ARMS = ("f7", "f7-repeat", "completion-time")
TIMEOUT_S = 1800


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def timeout(*_):
    raise TimeoutError("projected-router comparison exceeded 30 minutes")


def run_once(app, seed, arm, expected):
    started = time.perf_counter()
    sc, sampler, initial = scenario(app, seed)
    if (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
            int(expected["trace_row"]), int(expected["trace_offset_min"])):
        raise RuntimeError("scenario trace differs from training-only reservation")
    arrivals_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    initial_hash = hashlib.sha256(initial.tobytes()).hexdigest()
    sim, _ = frozen_live.build(
        sc, initial, seed, arm="frozen7", warmup=60.0, duration=960.0,
        exec_sampler=sampler, drain_factor=600.0 / 960.0)
    router = None
    wait_observer = QueueWaitObserver()
    sim.route_observer = wait_observer
    if arm == "completion-time":
        router = CompletionTimeRouter()
        sim.dispatcher = router.roots
        sim.router_policy = router
    elif arm not in {"f7", "f7-repeat"}:
        raise ValueError(arm)
    sim.track_res = True
    heartbeat = OUT / "heartbeats" / f"{app}.s{seed}.{arm}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(TIMEOUT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete run: {raw.get('n_completed')}/{raw.get('n_arrived')}")
    return {
        "study": "completion-time-router-v1-stage1",
        "app": app, "seed": int(seed), "arm": arm,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "rho_nominal": float(sc.meta["rho"]),
        "rho_effective": float(sc.meta["rho_effective"]),
        "arrival_hash": arrivals_hash, "initial_layout_hash": initial_hash,
        "capacity_model": sc.meta["capacity_model"],
        "network_model": sc.network.model,
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
            "n_completed", "n_unfinished", "cold_starts", "n_moved",
            "same_node_mb", "same_host_mb", "cross_host_mb",
            "mb_relocated", "event_hash")},
        "resources": raw.get("resources"),
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router": None if router is None else router.stats(),
        "observed_queue_wait_s": wait_observer.stats(),
        "sim_end_t": float(sim.now),
        "wall_s": time.perf_counter() - started,
    }


def same_control(a, b):
    fields = ("arrival_hash", "initial_layout_hash", "metrics", "resources")
    same = all(a.get(key) == b.get(key) for key in fields)
    return same and all(a.get("adjuster", {}).get(key) == b.get("adjuster", {}).get(key)
                        for key in ("n_adjust", "n_noop_adjust"))


def run_cell(app, seed, segment):
    names = {arm: OUT / f"{app}.s{seed}.{arm}.json" for arm in ARMS}
    if names["completion-time"].exists():
        print(json.dumps({"already_finished": f"{app}.s{seed}"}), flush=True)
        return
    f7_path, repeat_path = names["f7"], names["f7-repeat"]
    f7 = json.loads(f7_path.read_text()) if f7_path.exists() else None
    if f7 is None:
        f7 = run_once(app, seed, "f7", segment)
        atomic(f7_path, f7)
    f7_repeat = json.loads(repeat_path.read_text()) if repeat_path.exists() else None
    if f7_repeat is None:
        f7_repeat = run_once(app, seed, "f7-repeat", segment)
        atomic(repeat_path, f7_repeat)
    if not same_control(f7, f7_repeat):
        raise RuntimeError(f"F7 exact-repeat integrity check failed for {app}.s{seed}")
    result = run_once(app, seed, "completion-time", segment)
    atomic(names["completion-time"], result)
    print(json.dumps({
        "finished": f"{app}.s{seed}",
        "repeat_exact": True,
        "f7": {k: f7["metrics"].get(k) for k in ("avg_makespan", "p50_makespan", "p99_makespan")},
        "completion_time": {k: result["metrics"].get(k) for k in (
            "avg_makespan", "p50_makespan", "p99_makespan")},
        "router_ms": result["router"]["decision_ms"],
        "no_destination": result["router"]["no_destination"],
        "wall_s": result["wall_s"],
    }), flush=True)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--cell", nargs=2, metavar=("APP", "SEED"))
    group.add_argument("--all", action="store_true")
    args = parser.parse_args()
    if not TRAIN_MANIFEST.is_file():
        raise FileNotFoundError("training reservation is missing")
    reservation = json.loads(TRAIN_MANIFEST.read_text())
    if reservation.get("study") != "completion-time-router-v1-training" or not reservation.get("only_training"):
        raise RuntimeError("refusing to run without the registered training-only reservation")
    segments = reservation["segments"]
    cells = [(app, int(seed)) for seed in reservation["seeds"] for app in APPS]
    if args.cell:
        app, seed_s = args.cell
        seed = int(seed_s)
        if (app, seed) not in cells:
            raise ValueError("requested cell is not in the training reservation")
        cells = [(app, seed)]
    OUT.mkdir(parents=True, exist_ok=True)
    for app, seed in cells:
        segment = next(row for row in segments[str(seed)] if row["app"] == app)
        run_cell(app, seed, segment)


if __name__ == "__main__":
    main()
