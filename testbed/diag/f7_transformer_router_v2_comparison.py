"""Fresh matched F7 versus closed-loop-trained Graph–Set router cells."""
import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import GraphSetF7Router
from testbed import controller_check, frozen_live
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario

OUT = ROOT / "results/host-network/transformer-router-f7-v2/evaluation"
CHECKPOINT = ROOT / "results/host-network/transformer-router-f7-v2/training/router_ranker_closed_loop.pt"
APPS = ("690.ml", "660.map-reduce")
ARMS = ("f7", "graph_set")


def atomic(path, value):
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def on_timeout(*_):
    raise TimeoutError("comparison cell exceeded 30-minute limit")


def run_cell(app, seed, arm, expected_segment):
    started = time.perf_counter()
    sc, sampler, initial = scenario(app, seed)
    if (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
            int(expected_segment["trace_row"]), int(expected_segment["trace_offset_min"])):
        raise RuntimeError("scenario trace segment differs from the metadata-only reservation")
    arrivals_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    sim, adjuster = frozen_live.build(
        sc, initial, seed, arm="frozen7", warmup=60., duration=960.,
        exec_sampler=sampler, drain_factor=600. / 960.)
    router = None
    if arm == "graph_set":
        if not CHECKPOINT.is_file():
            raise FileNotFoundError(f"frozen training checkpoint missing: {CHECKPOINT}")
        router = GraphSetF7Router.from_checkpoint(sc, CHECKPOINT, ranking="latency")
        sim.dispatcher = router.roots
        sim._late_bind = MethodType(
            lambda self, req, wf, task, source: router.late_bind(
                self, req, wf, task, source), sim)
    elif arm != "f7":
        raise ValueError(arm)
    sim.track_res = True
    heartbeat = OUT / "heartbeats" / f"{app}.s{seed}.{arm}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, on_timeout)
    signal.alarm(1800)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError("comparison cell did not complete every request")
    stats = None if router is None else router.stats()
    selected_nodes = (None if router is None else {
        "root_and_late_bind_decisions": stats["decisions"],
        "no_destination": stats["no_destination"]})
    return {
        "study": OUT.name, "app": app, "seed": int(seed), "arm": arm,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "arrival_hash": arrivals_hash,
        "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest(),
        "duration_draws": "CrnSampler keyed by seed/request/task",
        "capacity_model": sc.meta["capacity_model"],
        "network_model": sc.network.model,
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
            "n_completed", "n_unfinished", "cold_starts", "n_moved",
            "same_host_mb", "cross_host_mb", "mb_relocated", "event_hash")},
        "resources": raw.get("resources"),
        "f7_adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router": stats, "selected_nodes": selected_nodes,
        "sim_end_t": float(sim.now), "wall_s": time.perf_counter() - started,
    }


def validate_reservation(reservation):
    if reservation.get("study") != "transformer-router-f7-v2-fresh-matched-evaluation":
        raise ValueError("unexpected reservation")
    if reservation.get("seeds") != [1305, 1306]:
        raise ValueError("seed list differs from metadata-only evaluation reservation")
    if reservation.get("metadata_only") is not True or reservation.get("evaluation_seeds_opened") is not False:
        raise ValueError("reservation is not metadata-only")


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--cell", nargs=3, metavar=("APP", "SEED", "ARM"))
    group.add_argument("--all", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    reservation = json.loads((OUT.parent / "eval-seed-reservation.json").read_text())
    validate_reservation(reservation)
    progress_path = OUT / "progress.json"
    state = json.loads(progress_path.read_text()) if progress_path.exists() else {
        "finished": [], "failures": [], "current": None}
    if args.all:
        if state["failures"] or state["current"]:
            raise RuntimeError("study has an active cell or recorded failure; inspect progress")
        for seed in reservation["seeds"]:
            for app in APPS:
                for arm in ARMS:
                    name = f"{app}.s{seed}.{arm}"
                    if name in state["finished"]:
                        continue
                    result = subprocess.run([
                        sys.executable, str(Path(__file__).resolve()),
                        "--cell", app, str(seed), arm], cwd=ROOT,
                        env=dict(os.environ, OMP_NUM_THREADS="1",
                                 OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1"))
                    if result.returncode:
                        raise SystemExit(result.returncode)
        return

    app, seed, arm = args.cell[0], int(args.cell[1]), args.cell[2]
    if app not in APPS or seed not in reservation["seeds"] or arm not in ARMS:
        raise ValueError("cell is outside the registered design")
    name = f"{app}.s{seed}.{arm}"
    target = OUT / f"{name}.json"
    if target.exists():
        raise RuntimeError(f"refusing to overwrite {target.name}")
    if state["failures"] or state["current"]:
        raise RuntimeError("study has an active cell or recorded failure; inspect progress")
    state["current"] = name
    atomic(progress_path, state)
    print("START", name, flush=True)
    try:
        segment = next(x for x in reservation["segments"][str(seed)] if x["app"] == app)
        result = run_cell(app, seed, arm, segment)
        for prior_path in OUT.glob(f"{app}.s{seed}.*.json"):
            prior = json.loads(prior_path.read_text())
            if (prior["arrival_hash"], prior["initial_layout_hash"]) != (
                    result["arrival_hash"], result["initial_layout_hash"]):
                raise RuntimeError("matched arrival or initial-layout hash mismatch")
        atomic(target, result)
        state["finished"].append(name)
        state["current"] = None
        state["complete"] = len(state["finished"]) == 8
        atomic(progress_path, state)
    except Exception as exc:
        state["failures"].append({"cell": name, "reason": repr(exc)})
        state["current"] = None
        atomic(progress_path, state)
        raise
    print("DONE", name, flush=True)


if __name__ == "__main__":
    main()
