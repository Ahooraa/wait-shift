"""One-time frozen Stage 3 evaluation for the completion-time Graph–Set router."""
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
from dfps.projected_router import CompletionTimeRouter, GraphSetCompletionScorer
from testbed import frozen_live
from testbed.diag.freeze_completion_time_router import BASE, FREEZE, ROOT as FREEZE_ROOT, sha
from testbed.diag.completion_time_router_scenario import digest_arrivals, scenario

EVAL_MANIFEST = BASE / "evaluation-seed-reservation.json"
EVAL_DIR = BASE / "evaluation"
MODEL_DIR = BASE / "stage2/training"
APPS = ("690.ml", "660.map-reduce")
ARMS = ("f7", "completion-time", "graph-set")
TIMEOUT_S = 1800


def verify_freeze() -> dict:
    if not FREEZE.is_file():
        raise RuntimeError("router has not been frozen; evaluation manifest remains closed")
    frozen = json.loads(FREEZE.read_text())
    if frozen.get("status") != "frozen-before-evaluation" or frozen.get("evaluation_manifest_opened") is not False:
        raise RuntimeError("freeze record is invalid")
    for name, expected in frozen["source_and_protocol_sha256"].items():
        path = ROOT / name
        if not path.is_file() or sha(path) != expected:
            raise RuntimeError(f"frozen source/checkpoint input changed: {name}")
    if sha(MODEL_DIR / "graph_set_completion_router.pt") != frozen["checkpoint_sha256"]:
        raise RuntimeError("frozen checkpoint hash mismatch")
    return frozen


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def _timeout(*_):
    raise TimeoutError("registered evaluation run exceeded 30 minutes")


def run_arm(app, seed, segment, arm, frozen):
    started = time.perf_counter()
    sc, sampler, initial = scenario(app, seed)
    if (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
            int(segment["trace_row"]), int(segment["trace_offset_min"])):
        raise RuntimeError("evaluation scenario differs from the reserved trace metadata")
    arrival_hash = digest_arrivals(sc)
    initial_hash = hashlib.sha256(initial.tobytes()).hexdigest()
    sim, _ = frozen_live.build(
        sc, initial, seed, arm="frozen7", warmup=60.0, duration=960.0,
        exec_sampler=sampler, drain_factor=600.0 / 960.0)
    router = None
    if arm in {"completion-time", "graph-set"}:
        scorer = None
        if arm == "graph-set":
            scorer = GraphSetCompletionScorer(
                sc, MODEL_DIR / "graph_set_completion_router.pt",
                MODEL_DIR / "checkpoint.json")
        router = CompletionTimeRouter(learned_scorer=scorer)
        sim.dispatcher = router.roots
        sim.router_policy = router
    elif arm != "f7":
        raise ValueError(f"unknown Stage 3 arm: {arm}")
    sim.track_res = True
    heartbeat = EVAL_DIR / "heartbeats" / f"{app}.s{seed}.{arm}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "10"
    signal.signal(signal.SIGALRM, _timeout)
    signal.alarm(TIMEOUT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete cell: {raw.get('n_completed')}/{raw.get('n_arrived')}")
    route_stats = None if router is None else router.stats()
    if router is not None and route_stats["no_destination"]:
        raise RuntimeError(f"router had no feasible destination: {route_stats['no_destination']}")
    if arm == "graph-set":
        if not route_stats["learned_scorer"] or route_stats["learned_scorer"]["calls"] <= 0:
            raise RuntimeError("learned router did not make any route choices")
        if not route_stats["decisions"].get("root") or not route_stats["decisions"].get("late_bind"):
            raise RuntimeError("learned router did not exercise both registered routing points")
    metrics = {key: raw.get(key) for key in (
        "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
        "n_completed", "n_unfinished", "cold_starts", "n_moved",
        "same_node_mb", "same_host_mb", "cross_host_mb", "mb_relocated",
        "event_hash")}
    return {
        "study": "completion-time-router-v1-stage3",
        "app": app, "seed": int(seed), "arm": arm,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "rho_nominal": float(sc.meta["rho"]),
        "rho_effective": float(sc.meta["rho_effective"]),
        "arrival_hash": arrival_hash, "initial_layout_sha256": initial_hash,
        "capacity_model": sc.meta["capacity_model"],
        "network_model": sc.network.model,
        "metrics": metrics, "resources": raw.get("resources"),
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router": route_stats,
        "frozen_bundle_sha256": sha(FREEZE),
        "checkpoint_sha256": frozen["checkpoint_sha256"],
        "evaluation_seed": True,
        "wall_s": time.perf_counter() - started,
    }


def validate_reservation(reservation, frozen):
    if reservation.get("study") != "completion-time-router-v1-frozen-evaluation":
        raise RuntimeError("evaluation reservation has the wrong study ID")
    if reservation.get("metadata_only") is not True or reservation.get("evaluation_seeds_opened") is not False:
        raise RuntimeError("evaluation reservation metadata is invalid")
    if tuple(reservation.get("apps", ())) != APPS:
        raise RuntimeError("registered application order differs")
    seeds = list(map(int, reservation.get("seeds", [])))
    if len(seeds) != 4 or len(set(seeds)) != 4:
        raise RuntimeError("registered evaluation must contain four distinct seeds")
    if set(seeds) & set(map(int, frozen["training_seeds"])):
        raise RuntimeError("evaluation seed overlaps training seeds")
    return seeds


def run_cell(app, seed, segment, frozen, resume):
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    cell_path = EVAL_DIR / f"{app}.s{seed}.cell.json"
    if cell_path.exists():
        if not resume:
            raise FileExistsError(f"cell already exists: {cell_path}; pass --resume to verify/reuse")
        saved = json.loads(cell_path.read_text())
        if saved.get("frozen_bundle_sha256") != sha(FREEZE):
            raise RuntimeError("saved evaluation cell belongs to a different frozen router")
        print(json.dumps({"reused_cell": f"{app}.s{seed}"}), flush=True)
        return
    results = {}
    for arm in ARMS:
        path = EVAL_DIR / f"{app}.s{seed}.{arm}.json"
        if path.exists():
            if not resume:
                raise FileExistsError(f"run output exists: {path}; pass --resume to reuse")
            row = json.loads(path.read_text())
            if row.get("frozen_bundle_sha256") != sha(FREEZE):
                raise RuntimeError("saved run belongs to a different frozen router")
        else:
            row = run_arm(app, seed, segment, arm, frozen)
            atomic(path, row)
        results[arm] = row
        m = row["metrics"]
        print(json.dumps({"finished": f"{app}.s{seed}.{arm}",
                          "mean": m["avg_makespan"], "p50": m["p50_makespan"],
                          "p99": m["p99_makespan"], "wall_s": row["wall_s"]}), flush=True)
    controls = [results[a] for a in ARMS]
    if len({r["arrival_hash"] for r in controls}) != 1 or len({r["initial_layout_sha256"] for r in controls}) != 1:
        raise RuntimeError("paired arms used different arrivals or initial layouts")
    atomic(cell_path, {
        "study": "completion-time-router-v1-stage3-cell",
        "app": app, "seed": int(seed), "arms": list(ARMS),
        "arrival_hash": controls[0]["arrival_hash"],
        "initial_layout_sha256": controls[0]["initial_layout_sha256"],
        "frozen_bundle_sha256": sha(FREEZE),
        "result_files": {arm: f"{app}.s{seed}.{arm}.json" for arm in ARMS},
    })


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cell", nargs=2, metavar=("APP", "SEED"))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    # This check happens before the evaluation reservation is opened.
    frozen = verify_freeze()
    if not EVAL_MANIFEST.is_file():
        raise FileNotFoundError("reserved evaluation metadata is missing")
    reservation = json.loads(EVAL_MANIFEST.read_text())
    seeds = validate_reservation(reservation, frozen)
    cells = [(app, seed) for seed in seeds for app in APPS]
    if args.cell:
        app, seed_text = args.cell
        cell = (app, int(seed_text))
        if cell not in cells:
            raise ValueError("requested cell is not in the evaluation reservation")
        cells = [cell]
    for app, seed in cells:
        segment = next(row for row in reservation["segments"][str(seed)]
                       if row["app"] == app)
        run_cell(app, seed, segment, frozen, args.resume)


if __name__ == "__main__":
    main()
