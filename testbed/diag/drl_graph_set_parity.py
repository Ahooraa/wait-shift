"""Full-run parity gate for the zero-initialized Graph–Set DRL actor."""
from __future__ import annotations

import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.drl_router import ZeroInitializedGraphSetScorer  # noqa: E402
from dfps.projected_router import CompletionTimeRouter  # noqa: E402
from testbed import frozen_live  # noqa: E402
from testbed.diag.completion_time_router_scenario import (  # noqa: E402
    digest_arrivals, scenario,
)

OUT = ROOT / "results/host-network/drl-graph-set-router-v1/parity"
APPS = ("690.ml", "660.map-reduce")
SEED = 1307
TIMEOUT_S = 1800
METRICS = (
    "avg_makespan", "p50_makespan", "p95_makespan", "p99_makespan",
    "n_arrived", "n_completed", "n_unfinished", "n_moved",
    "same_node_mb", "same_host_mb", "cross_host_mb", "mb_relocated",
    "event_hash",
)


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def timeout(*_):
    raise TimeoutError("parity run exceeded the registered 30-minute limit")


def run_one(app: str, *, initialized: bool):
    started = time.perf_counter()
    sc, sampler, initial = scenario(app, SEED)
    initial_hash = sha_bytes(initial.tobytes())
    choices = []
    router = CompletionTimeRouter(
        on_decision=lambda row: choices.append([
            row["kind"], row["request"], row["task"], row["time_s"],
            row["candidate_nodes"], row["chosen_node"],
        ])
    )
    scorer = ZeroInitializedGraphSetScorer(sc) if initialized else None
    if scorer is not None:
        router.learned_scorer = scorer

    sim, _ = frozen_live.build(
        sc, initial, SEED, arm="frozen7", warmup=60.0, duration=960.0,
        exec_sampler=sampler, drain_factor=600.0 / 960.0,
    )
    sim.dispatcher = router.roots
    sim.router_policy = router
    sim.track_res = True

    heartbeat = OUT / "heartbeats" / f"{app}.s{SEED}.{'zero' if initialized else 'completion'}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "20"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(TIMEOUT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete run: {raw.get('n_completed')}/{raw.get('n_arrived')}")
    if router.no_destination:
        raise RuntimeError(f"router had no feasible destination: {router.no_destination}")
    return {
        "arm": "zero_initialized_graph_set" if initialized else "completion_time",
        "app": app, "seed": SEED,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "arrival_hash": digest_arrivals(sc),
        "initial_layout_sha256": initial_hash,
        "metrics": {key: raw.get(key) for key in METRICS},
        "resources": raw.get("resources"),
        "router_stats": router.stats(),
        "zero_model_stats": None if scorer is None else scorer.stats(),
        "decisions_sha256": sha_bytes(json.dumps(
            choices, separators=(",", ":"), allow_nan=False).encode()),
        "decision_count": len(choices),
        "decisions": choices,
        "wall_s": time.perf_counter() - started,
    }


def compare(a, b):
    exact = [
        a["trace_row"] == b["trace_row"],
        a["trace_offset_min"] == b["trace_offset_min"],
        a["arrival_hash"] == b["arrival_hash"],
        a["initial_layout_sha256"] == b["initial_layout_sha256"],
        a["decisions"] == b["decisions"],
        a["metrics"] == b["metrics"],
        a["decision_count"] == b["decision_count"],
    ]
    return {
        "pass": all(exact),
        "checks": {
            "trace_metadata": exact[0] and exact[1],
            "arrivals": exact[2], "initial_layout": exact[3],
            "every_route_choice": exact[4], "metrics_and_event_hash": exact[5],
            "decision_count": exact[6],
        },
        "comparison": {
            key: {"completion_time": a["metrics"].get(key),
                  "zero_initialized": b["metrics"].get(key)}
            for key in METRICS
        },
        "completion_decisions": a["decision_count"],
        "zero_model_calls": (b["zero_model_stats"] or {}).get("calls", 0),
        "zero_model_candidates_scored": (b["zero_model_stats"] or {}).get(
            "candidates_scored", 0),
        "zero_model_max_abs_output": (b["zero_model_stats"] or {}).get(
            "max_abs_model_output"),
        "zero_model_inference_ms_mean": (b["zero_model_stats"] or {}).get(
            "inference_ms_mean"),
        "zero_model_inference_ms_p95": (b["zero_model_stats"] or {}).get(
            "inference_ms_p95"),
    }


def main():
    if OUT.exists() and any(OUT.glob("*.json")):
        raise FileExistsError(f"parity outputs already exist: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    results = {}
    for app in APPS:
        baseline = run_one(app, initialized=False)
        zero = run_one(app, initialized=True)
        report = compare(baseline, zero)
        payload = {"study": "drl-graph-set-router-v1-parity", "app": app,
                   "seed": SEED, "baseline": baseline, "zero_initialized": zero,
                   "parity": report}
        atomic(OUT / f"{app}.s{SEED}.parity.json", payload)
        results[app] = report
        print(json.dumps({"app": app, "pass": report["pass"],
                          "decisions": report["completion_decisions"],
                          "zero_model_calls": report["zero_model_calls"],
                          "event_hash": report["comparison"]["event_hash"]},
                         allow_nan=False), flush=True)
        if not report["pass"]:
            break
    overall = len(results) == len(APPS) and all(x["pass"] for x in results.values())
    atomic(OUT / "parity-summary.json", {
        "study": "drl-graph-set-router-v1-parity", "seed": SEED,
        "apps": list(APPS), "results": results, "pass": overall,
        "training_started": False,
    })
    print(json.dumps({"overall_pass": overall, "training_started": False,
                      "summary": str((OUT / 'parity-summary.json').relative_to(ROOT))},
                     allow_nan=False), flush=True)
    if not overall:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
