"""Registered small matched development study for an independent online action policy."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.nsga2 import PlacementProblem
from dfps.ondemand import OnDemandSim
from dfps.placement_actions import ActionOnDemandSim, QueueTransferActionPolicy
from dfps.queue_transfer import QueueTransferPolicy
from testbed import controller_check, sebs_scenario

OUT = ROOT / "results/host-network/standalone-action-v1"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
APPS = ("690.ml", "660.map-reduce")
SEEDS = (1201, 1202)
WARMUP, WINDOW, DRAIN = 60.0, 900.0, 600.0
LIMIT_S = 1800
DRAIN_FACTOR = DRAIN / (WARMUP + WINDOW)
ARMS = ("f7", "qt", "action")


class CellTimeout(TimeoutError):
    pass


def _alarm(_signum, _frame):
    raise CellTimeout("cell exceeded its registered 30-minute limit")


def _atomic_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, sort_keys=True))
    tmp.replace(path)


def _arrivals_hash(sc):
    data = json.dumps(sc.arrivals, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(data).hexdigest()


def make_scenario(app, seed):
    sc, sampler = sebs_scenario.build(
        seed, rho=0.5, ne=10, duration_s=WARMUP + WINDOW, apps=[app],
        arrivals="azure", weights="memory", peak_tasks_cap=0.0,
        network_model="HOST-1", network_profile=str(PROFILE))
    x0 = PlacementProblem(sc.network, sc.ecc,
                          np.array([f.exec_time for f in sc.functions]), fw=sc.fw).random(
                              np.random.default_rng(seed))
    return sc, sampler, x0


def run_cell(app, seed, arm, *, replay=False):
    sc, sampler, x0 = make_scenario(app, seed)
    arrivals_hash = _arrivals_hash(sc)
    started = time.time()
    if arm == "f7":
        build, _, _ = controller_check.systems("frozen7")
        sim, _ = build(sc, x0, seed, warmup=WARMUP,
                       duration=WARMUP + WINDOW, drain_factor=DRAIN_FACTOR,
                       exec_sampler=sampler)
        policy = None
    elif arm == "qt":
        policy = QueueTransferPolicy()
        sim = OnDemandSim(sc, policy, seed=seed + 400,
                          duration=WARMUP + WINDOW, warmup=WARMUP,
                          drain_factor=DRAIN_FACTOR,
                          exec_sampler=sampler)
    elif arm == "action":
        policy = QueueTransferActionPolicy()
        sim = ActionOnDemandSim(sc, policy, seed=seed + 400,
                                duration=WARMUP + WINDOW, warmup=WARMUP,
                                drain_factor=DRAIN_FACTOR,
                                exec_sampler=sampler)
    else:
        raise ValueError(arm)

    sim.track_res = True
    heartbeat = OUT / "heartbeats" / f"{app}.s{seed}.{arm}{'.replay' if replay else ''}.json"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    if heartbeat.exists():
        heartbeat.unlink()
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, _alarm)
    signal.alarm(LIMIT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if policy is None:
        policy_stats = None
    elif hasattr(policy, "stats"):
        policy_stats = policy.stats()
    else:
        policy_stats = {
            "decisions": int(policy.n_decisions),
            "no_feasible": int(policy.no_feasible),
            "decision_ms_mean": float(np.mean(policy.decision_ms)) if policy.decision_ms else 0.0,
            "decision_ms_p95": float(np.percentile(policy.decision_ms, 95)) if policy.decision_ms else 0.0,
        }
    selected = controller_check.pick(raw)
    return {
        "study": OUT.name, "app": app, "seed": int(seed),
        "arm": arm, "replay": bool(replay), "arrival_hash": arrivals_hash,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "trace_peak_to_mean": float(sc.meta["trace_peak_to_mean"]),
        "rho_nominal": 0.5, "rho_effective": float(sc.meta["rho_effective"]),
        "network_model": sc.network.model, "capacity_model": sc.meta["capacity_model"],
        "fw_rounding": sc.meta.get("fw_rounding"),
        "duration_draws": "CrnSampler.for_run(seed, request_id, task_id)",
        "initial_layout_hash": hashlib.sha256(x0.tobytes()).hexdigest() if arm == "f7" else None,
        **selected,
        "resources": raw.get("resources"),
        "policy": policy_stats,
        "action_pins_at_end": int(raw.get("action_pins_at_end", 0)),
        "n_recycled": int(raw.get("n_recycled", 0)),
        "wall_s": round(time.time() - started, 3),
        "sim_end_t": float(sim.now),
        "code": {"commit": os.popen("git rev-parse HEAD").read().strip(),
                 "dirty": os.popen("git status --porcelain --untracked-files=no").read().splitlines()},
    }


def _cell_name(app, seed, arm, replay=False):
    suffix = ".replay" if replay else ""
    return f"{app}.s{seed}.{arm}{suffix}.json"


def main():
    global OUT, SEEDS
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--limit", type=int, default=LIMIT_S)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--seeds", type=int, nargs=2, default=SEEDS)
    args = ap.parse_args()
    if args.limit != LIMIT_S:
        ap.error("the registered per-cell limit is fixed at 1800 seconds")
    OUT = args.out.resolve()
    SEEDS = tuple(args.seeds)
    OUT.mkdir(parents=True, exist_ok=True)
    reservation = json.loads((OUT / "seed-reservation.json").read_text())
    if (reservation.get("seeds") != list(SEEDS) or not reservation.get("metadata_only")
            or reservation.get("study") != OUT.name):
        raise RuntimeError("seed reservation does not match the registered protocol")
    jobs = [(app, seed, arm, False) for seed in SEEDS for app in APPS for arm in ARMS]
    jobs.append((APPS[0], SEEDS[0], "action", True))
    progress_path = OUT / "progress.json"
    progress = {"registered_cells": len(jobs), "finished": [], "timed_out": [],
                "failed": [], "integrity_failures": [], "current": None}
    if args.resume and progress_path.exists():
        progress.update(json.loads(progress_path.read_text()))
    elif any((OUT / _cell_name(a, s, arm, rep)).exists() for a, s, arm, rep in jobs):
        raise RuntimeError("study result files already exist; use --resume")

    for app, seed, arm, replay in jobs:
        filename = _cell_name(app, seed, arm, replay)
        output = OUT / filename
        if output.exists():
            continue
        cell = f"{app}.s{seed}.{arm}{'.replay' if replay else ''}"
        progress["current"] = cell
        _atomic_json(progress_path, progress)
        print(f"START {cell}", flush=True)
        try:
            result = run_cell(app, seed, arm, replay=replay)
        except CellTimeout as exc:
            progress["timed_out"].append({"cell": cell, "reason": str(exc)})
            progress["current"] = None
            _atomic_json(progress_path, progress)
            print(f"TIMEOUT {cell}", flush=True)
            break
        except Exception as exc:
            progress["failed"].append({"cell": cell, "reason": repr(exc)})
            progress["current"] = None
            _atomic_json(progress_path, progress)
            print(f"FAILED {cell}: {type(exc).__name__}", flush=True)
            break
        _atomic_json(output, result)
        progress["finished"].append(cell)
        progress["current"] = None
        _atomic_json(progress_path, progress)
        print(f"DONE {cell} P99={result.get('p99_makespan')} complete={result.get('n_completed')}/{result.get('n_arrived')} wall={result['wall_s']}s", flush=True)

        if replay:
            original = json.loads((OUT / _cell_name(app, seed, arm)).read_text())
            fields = ("arrival_hash", "event_hash", "n_arrived", "n_completed", "n_unfinished",
                      "avg_makespan", "p50_makespan", "p99_makespan", "cold_starts", "n_recycled", "resources",
                      "action_pins_at_end", "sim_end_t")
            policy_same = (result.get("policy", {}).get("decisions") == original.get("policy", {}).get("decisions") and
                           result.get("policy", {}).get("actions") == original.get("policy", {}).get("actions"))
            if not policy_same or any(result.get(k) != original.get(k) for k in fields):
                progress.setdefault("integrity_failures", []).append({
                    "cell": cell,
                    "reason": "registered exact action-policy replay did not reproduce actions and metrics",
                    "event_hash_original": original.get("event_hash"),
                    "event_hash_replay": result.get("event_hash"),
                })
                progress["current"] = None
                _atomic_json(progress_path, progress)
                print(f"INTEGRITY_FAIL {cell}: replay mismatch; stopping registered study", flush=True)
                break

        group = [OUT / _cell_name(app, seed, a) for a in ARMS]
        if all(p.exists() for p in group):
            rows = [json.loads(p.read_text()) for p in group]
            if len({x["arrival_hash"] for x in rows}) != 1:
                raise RuntimeError(f"arrival mismatch in pair {app} seed {seed}")
            if any(x.get("n_unfinished", 0) for x in rows):
                print(f"INCOMPLETE {app} seed {seed}: at least one arm has unfinished requests", flush=True)

    progress["current"] = None
    progress["complete"] = (not progress["timed_out"] and not progress["failed"]
                             and not progress.get("integrity_failures")
                             and len(progress["finished"]) == len(jobs))
    _atomic_json(progress_path, progress)
    print(f"END finished={len(progress['finished'])}/{len(jobs)} timed_out={len(progress['timed_out'])} failed={len(progress['failed'])}", flush=True)


if __name__ == "__main__":
    main()
