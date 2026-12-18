"""Post-hoc critical-path attribution for standalone-action-v2; no policy changes."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import signal
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.nsga2 import PlacementProblem
from dfps.ondemand import OnDemandSim
from dfps.placement_actions import ActionOnDemandSim, PlacementAction, QueueTransferActionPolicy
from dfps.queue_transfer import QueueTransferPolicy
from dfps.sim import Sim
from dfps.solution import COLD
from testbed import controller_check, sebs_scenario

V2 = ROOT / "results/host-network/standalone-action-v2"
OUT = V2 / "latency-attribution"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
APPS = ("690.ml", "660.map-reduce")
SEEDS = (1203, 1204)
ARMS = ("f7", "qt", "action")
WARMUP, DURATION, MAX_END = 60.0, 960.0, 1560.0
LIMIT_S = 1800
DRAIN_FACTOR = 600.0 / DURATION
COMPONENTS = ("decision_wait", "input_transfer", "queue_wait", "cold_only",
              "move_only", "cold_move_overlap", "execution")


class CellTimeout(TimeoutError):
    pass


def _alarm(_signum, _frame):
    raise CellTimeout("diagnostic cell exceeded 30-minute limit")


def _atomic_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, allow_nan=False) + "\n")
    tmp.replace(path)


class Recorder:
    def _start(self, ins, run):
        key = (int(run.req.id), int(run.task))
        self._diag_cold[key] = {
            "cold": bool(ins.state == COLD),
            "warm_at": float(ins.warm_at),
            "created_at": float(ins.warm_at - self.cold_start[run.f]) if ins.state == COLD else None,
        }
        super()._start(ins, run)

    def _ev_done(self, ins, token, c):
        run = ins.run
        req = run.req
        key = (int(req.id), int(run.task))
        self._diag_tasks[key] = {
            "first_enqueue": float(run.t_first if run.t_first is not None else run.t_enq),
            "start": float(run.t_start),
            "done": float(self.now),
            "function": int(run.f),
            "node": int(run.node),
            "n_moves": int(run.n_moves),
            **self._diag_cold.get(key, {"cold": False, "warm_at": 0.0, "created_at": None}),
        }
        self._diag_reqs[int(req.id)] = req
        super()._ev_done(ins, token, c)


class RecSim(Recorder, Sim):
    def __init__(self, *args, **kwargs):
        self._diag_tasks, self._diag_reqs, self._diag_cold = {}, {}, {}
        super().__init__(*args, **kwargs)


class RecOD(Recorder, OnDemandSim):
    def __init__(self, *args, **kwargs):
        self._diag_tasks, self._diag_reqs, self._diag_cold = {}, {}, {}
        super().__init__(*args, **kwargs)


class RecAction(Recorder, ActionOnDemandSim):
    def __init__(self, *args, **kwargs):
        self._diag_tasks, self._diag_reqs, self._diag_cold = {}, {}, {}
        super().__init__(*args, **kwargs)


class TimedQT(QueueTransferPolicy):
    def __init__(self):
        super().__init__()
        self.choice_times = defaultdict(list)

    def choose(self, sim, req, task):
        node = super().choose(sim, req, task)
        self.choice_times[(int(req.id), int(task))].append(
            (float(sim.now), None if node is None else int(node)))
        return node


class TimedAction(QueueTransferActionPolicy):
    def __init__(self):
        super().__init__()
        self.choice_times = defaultdict(list)

    def choose_action(self, sim, req, task):
        action = super().choose_action(sim, req, task)
        self.choice_times[(int(req.id), int(task))].append(
            (float(sim.now), action.kind))
        return action


def scenario(app, seed):
    sc, sampler = sebs_scenario.build(
        seed, rho=0.5, ne=10, duration_s=DURATION, apps=[app],
        arrivals="azure", weights="memory", peak_tasks_cap=0.0,
        network_model="HOST-1", network_profile=str(PROFILE))
    x0 = PlacementProblem(sc.network, sc.ecc,
                          np.array([f.exec_time for f in sc.functions]), fw=sc.fw).random(
                              np.random.default_rng(seed))
    return sc, sampler, x0


def _arrivals_hash(sc):
    data = json.dumps(sc.arrivals, separators=(",", ":"), ensure_ascii=True).encode()
    return hashlib.sha256(data).hexdigest()


def _merge(intervals):
    rows = sorted((float(a), float(b)) for a, b in intervals if b > a)
    out = []
    for a, b in rows:
        if not out or a > out[-1][1]:
            out.append([a, b])
        else:
            out[-1][1] = max(out[-1][1], b)
    return out


def _measure(intervals):
    return sum(b - a for a, b in _merge(intervals))


def _intersection(a, b):
    aa, bb = _merge(a), _merge(b)
    i = j = 0
    total = 0.0
    while i < len(aa) and j < len(bb):
        total += max(0.0, min(aa[i][1], bb[j][1]) - max(aa[i][0], bb[j][0]))
        if aa[i][1] <= bb[j][1]:
            i += 1
        else:
            j += 1
    return total


def _path_components(sim, policy, arm):
    moves = defaultdict(list)
    for rid, task, t0, delay, _first in (sim.trace or {}).get("moves", []):
        moves[(int(rid), int(task))].append((float(t0), float(t0) + float(delay)))

    tasks_by_request = defaultdict(list)
    for rid, task in sim._diag_tasks:
        tasks_by_request[rid].append(task)
    per_request, mismatch = [], 0
    for rid, req in sim._diag_reqs.items():
        if not sim.in_window(req.t_arr) or req.left != 0:
            continue
        task_ids = tasks_by_request.get(rid, ())
        if not task_ids:
            continue
        end_task = max(task_ids, key=lambda t: sim._diag_tasks[(rid, t)]["done"])
        path = []
        t = end_task
        while True:
            row = sim._diag_tasks[(rid, t)]
            parents = list(req.wf.parents[t])
            ready = max((sim._diag_tasks[(rid, p)]["done"] for p in parents), default=float(req.t_arr))
            decision_t = ready
            if arm in ("qt", "action"):
                history = policy.choice_times.get((rid, t), [])
                accepted = [ts for ts, choice in history if choice is not None and choice != "wait"]
                if not accepted:
                    raise RuntimeError(f"no accepted online action for completed task ({rid},{t})")
                decision_t = float(accepted[0])
            decision_wait = max(0.0, decision_t - ready)
            transfer = max(0.0, row["first_enqueue"] - decision_t)
            window_start, window_end = row["first_enqueue"], row["start"]
            move_intervals = [(max(window_start, a), min(window_end, b))
                              for a, b in moves.get((rid, t), [])]
            cold_intervals = []
            if row["cold"] and row["created_at"] is not None:
                cold_intervals.append((max(window_start, row["created_at"]),
                                       min(window_end, row["warm_at"])))
            move_time = _measure(move_intervals)
            cold_time = _measure(cold_intervals)
            overlap = _intersection(move_intervals, cold_intervals)
            post_enqueue = max(0.0, window_end - window_start)
            move_only = max(0.0, move_time - overlap)
            cold_only = max(0.0, cold_time - overlap)
            queue = max(0.0, post_enqueue - move_only - cold_only - overlap)
            execution = max(0.0, row["done"] - row["start"])
            parts = {"decision_wait": decision_wait, "input_transfer": transfer,
                     "queue_wait": queue, "cold_only": cold_only,
                     "move_only": move_only, "cold_move_overlap": overlap,
                     "execution": execution}
            path.append((int(t), row, parts))
            if not parents:
                break
            t = max(parents, key=lambda p: sim._diag_tasks[(rid, p)]["done"])

        makespan = float(req.t_done - req.t_arr)
        parts_sum = sum(sum(x[2].values()) for x in path)
        if abs(parts_sum - makespan) > 1e-6 * max(1.0, makespan):
            mismatch += 1
        total = {k: sum(item[2][k] for item in path) for k in COMPONENTS}
        per_request.append({"id": rid, "makespan": makespan, **total})

    if mismatch:
        raise RuntimeError(f"critical-path component sums mismatched for {mismatch} requests")
    ordered = sorted(per_request, key=lambda x: x["makespan"], reverse=True)
    def population(items):
        if not items:
            return {"n": 0}
        mean_ms = float(np.mean([x["makespan"] for x in items]))
        out = {"n": len(items), "mean_makespan": mean_ms}
        for key in COMPONENTS:
            val = float(np.mean([x[key] for x in items]))
            out[key] = val
            out[key + "_share_pct"] = 100.0 * val / mean_ms if mean_ms else 0.0
        return out
    def tail(p):
        n = max(1, int(math.ceil(len(ordered) * p)))
        return population(ordered[:n])
    return {
        "n_requests": len(per_request), "sum_mismatch": mismatch,
        "all": population(ordered), "slowest_5pct": tail(0.05), "slowest_1pct": tail(0.01),
    }


def run_cell(app, seed, arm):
    sc, sampler, x0 = scenario(app, seed)
    arrivals_hash = _arrivals_hash(sc)
    if arm == "f7":
        builder, _, _ = controller_check.systems("frozen7")
        sim, policy = builder(sc, x0, seed, warmup=WARMUP, duration=DURATION,
                              drain_factor=DRAIN_FACTOR, exec_sampler=sampler,
                              sim_cls=RecSim, trace=True)
    elif arm == "qt":
        policy = TimedQT()
        sim = RecOD(sc, policy, seed=seed + 400, duration=DURATION, warmup=WARMUP,
                    drain_factor=DRAIN_FACTOR, exec_sampler=sampler, trace=True)
    else:
        policy = TimedAction()
        sim = RecAction(sc, policy, seed=seed + 400, duration=DURATION, warmup=WARMUP,
                        drain_factor=DRAIN_FACTOR, exec_sampler=sampler, trace=True)
    sim.track_res = True
    raw = sim.run()
    sim.check_invariants()
    selected = controller_check.pick(raw)
    saved = json.loads((V2 / f"{app}.s{seed}.{arm}.json").read_text())
    if arrivals_hash != saved.get("arrival_hash"):
        raise RuntimeError(f"saved v2 replay mismatch arrival_hash: {arrivals_hash} != {saved.get('arrival_hash')}")
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                "p50_makespan", "p99_makespan", "cold_starts"):
        if selected.get(key) != saved.get(key):
            raise RuntimeError(f"saved v2 replay mismatch {key}: {selected.get(key)} != {saved.get(key)}")
    if sim.now > MAX_END:
        raise RuntimeError(f"simulated end {sim.now} exceeded registered max {MAX_END}")
    if selected.get("n_completed") != selected.get("n_arrived") or selected.get("n_unfinished", 0):
        raise RuntimeError("incomplete measured requests")
    print(f"BREAKDOWN_START {app}.s{seed}.{arm} requests={selected['n_completed']}", flush=True)
    breakdown = _path_components(sim, policy, arm)
    return {
        "study": "standalone-action-v2-latency-attribution", "app": app,
        "seed": int(seed), "arm": arm, "arrival_hash": arrivals_hash,
        "event_hash": selected.get("event_hash"), "sim_end_t": float(sim.now),
        "n_arrived": int(selected["n_arrived"]), "n_completed": int(selected["n_completed"]),
        "n_unfinished": int(selected.get("n_unfinished", 0)),
        "avg_makespan": float(selected["avg_makespan"]),
        "p50_makespan": float(selected["p50_makespan"]),
        "p99_makespan": float(selected["p99_makespan"]),
        "cold_starts": int(selected["cold_starts"]),
        "n_recycled": int(raw.get("n_recycled", 0)),
        "policy": policy.stats() if policy is not None and hasattr(policy, "stats") else None,
        "breakdown": breakdown,
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    reservation = json.loads((V2 / "seed-reservation.json").read_text())
    if reservation.get("seeds") != list(SEEDS) or not reservation.get("metadata_only"):
        raise RuntimeError("v2 seed reservation does not match diagnostic scope")
    jobs = [(app, seed, arm) for seed in SEEDS for app in APPS for arm in ARMS]
    progress_path = OUT / "progress.json"
    progress = {"registered_cells": len(jobs), "finished": [], "failed": [],
                "timed_out": [], "current": None}
    if progress_path.exists():
        progress.update(json.loads(progress_path.read_text()))
    for app, seed, arm in jobs:
        cell = f"{app}.s{seed}.{arm}"
        output = OUT / f"{cell}.json"
        if output.exists():
            continue
        progress["current"] = cell
        _atomic_json(progress_path, progress)
        hb = OUT / "heartbeats" / f"{cell}.log"
        hb.parent.mkdir(parents=True, exist_ok=True)
        hb.unlink(missing_ok=True)
        os.environ["DFPS_HEARTBEAT"] = str(hb)
        os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
        print(f"START {cell}", flush=True)
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(LIMIT_S)
        t0 = time.time()
        try:
            result = run_cell(app, seed, arm)
        except CellTimeout as exc:
            signal.alarm(0)
            progress["timed_out"].append({"cell": cell, "reason": str(exc)})
            progress["current"] = None
            _atomic_json(progress_path, progress)
            print(f"TIMEOUT {cell}", flush=True)
            break
        except Exception as exc:
            signal.alarm(0)
            progress["failed"].append({"cell": cell, "reason": repr(exc)})
            progress["current"] = None
            _atomic_json(progress_path, progress)
            print(f"FAILED {cell}: {type(exc).__name__}", flush=True)
            break
        finally:
            signal.alarm(0)
        result["wall_s"] = round(time.time() - t0, 3)
        _atomic_json(output, result)
        progress["finished"].append(cell)
        progress["current"] = None
        _atomic_json(progress_path, progress)
        print(f"DONE {cell} n={result['n_completed']} p99={result['p99_makespan']:.4f}s wall={result['wall_s']:.0f}s", flush=True)

    progress["current"] = None
    progress["complete"] = (len(progress["finished"]) == len(jobs)
                             and not progress["failed"] and not progress["timed_out"])
    _atomic_json(progress_path, progress)
    print(f"END {len(progress['finished'])}/{len(jobs)} complete={progress['complete']}", flush=True)


if __name__ == "__main__":
    main()
