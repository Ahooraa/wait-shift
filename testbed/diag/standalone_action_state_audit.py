"""Registered state-level feasibility audit for the v2 explicit-action policy."""
from __future__ import annotations

import json
import math
import os
import signal
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed" / "diag"))
import standalone_action_breakdown as base
from dfps.placement_actions import ActionOnDemandSim, QueueTransferActionPolicy
from testbed import controller_check

V2 = base.V2
OUT = V2 / "decision-state-audit"
APPS, SEEDS = base.APPS, base.SEEDS
LIMIT_S = 1800


class CellTimeout(TimeoutError):
    pass


def _alarm(_signum, _frame):
    raise CellTimeout("decision-state cell exceeded its 30-minute limit")


def _write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, allow_nan=False) + "\n")
    tmp.replace(path)


class ObservedAction(QueueTransferActionPolicy):
    def __init__(self):
        self.choice_records = defaultdict(lambda: defaultdict(list))
        super().__init__(decision_observer=self._observe)

    def _observe(self, sim, req, task, observation):
        if sim.in_window(req.t_arr):
            self.choice_records[int(req.id)][int(task)].append(observation)


class RecStateAction(base.Recorder, ActionOnDemandSim):
    def __init__(self, *args, tail_cutoff, **kwargs):
        self._diag_tasks, self._diag_reqs, self._diag_cold = {}, {}, {}
        self._tail_cutoff = float(tail_cutoff)
        self._tail_decisions = {}
        super().__init__(*args, **kwargs)

    def _ev_done(self, ins, token, c):
        req = ins.run.req
        super()._ev_done(ins, token, c)
        if req.left == 0:
            rid = int(req.id)
            choices = self.policy.choice_records.pop(rid, {})
            makespan = float(req.t_done - req.t_arr)
            if self.in_window(req.t_arr) and makespan >= self._tail_cutoff:
                self._tail_decisions[rid] = choices


def _critical_path(sim, rid):
    req = sim._diag_reqs[rid]
    task_ids = [t for r, t in sim._diag_tasks if r == rid]
    if not task_ids:
        raise RuntimeError(f"request {rid} has no recorded task completions")
    t = max(task_ids, key=lambda q: sim._diag_tasks[(rid, q)]["done"])
    path = []
    while True:
        path.append(t)
        parents = list(req.wf.parents[t])
        if not parents:
            return list(reversed(path))
        t = max(parents, key=lambda q: sim._diag_tasks[(rid, q)]["done"])


def _queue_wait(row):
    elapsed = max(0.0, float(row["start"]) - float(row["first_enqueue"]))
    if row.get("cold") and row.get("created_at") is not None:
        cold = max(0.0, min(float(row["start"]), float(row["warm_at"])) -
                   max(float(row["first_enqueue"]), float(row["created_at"])))
        elapsed = max(0.0, elapsed - cold)
    return elapsed


def _task_decision(sim, rid, task, row, attempts):
    if not attempts:
        raise RuntimeError(f"missing decision snapshot for critical task ({rid},{task})")
    accepted = [x for x in attempts if x["selected"]["kind"] != "wait"]
    if not accepted:
        raise RuntimeError(f"completed critical task ({rid},{task}) has no accepted action")
    choice = accepted[-1]
    selected = choice["selected"]
    selected_key = (selected["kind"], selected["node"])
    alternatives = [x for x in choice["candidates"]
                    if (x["kind"], x["node"]) != selected_key]
    idle_alternatives = [x for x in alternatives if x["kind"] == "use_idle"]
    idle_elsewhere = [x for x in idle_alternatives if x["node"] != selected["node"]]
    create_alternatives = [x for x in alternatives if x["kind"] == "create_free"]
    recycle_alternatives = [x for x in alternatives if x["kind"] == "recycle_idle"]
    any_idle = any(x["kind"] == "use_idle" for x in choice["candidates"])
    busy_or_cold_only = (not any_idle and not create_alternatives and not recycle_alternatives and
                         selected["kind"] == "queue_existing" and
                         not any(x["kind"] in ("use_idle", "create_free", "recycle_idle")
                                 for x in choice["candidates"]))
    if idle_elsewhere:
        classification = "idle_replica_available_elsewhere"
    elif create_alternatives or recycle_alternatives:
        classification = "create_or_recycle_alternative_feasible"
    elif busy_or_cold_only:
        classification = "only_busy_or_cold_resident_capacity"
    elif not choice["candidates"]:
        classification = "no_feasible_action_at_retry"
    else:
        classification = "no_better_cross_node_action_under_recorded_candidates"
    best_other = min((float(x["predicted_finish_s"]) for x in alternatives), default=None)
    start_t = float(attempts[0]["time"])
    accepted_t = float(choice["time"])
    return {
        "request_id": int(rid), "task": int(task), "function": int(row["function"]),
        "task_queue_wait_s": _queue_wait(row), "task_cold_wait_s": float(row["start"] - row["first_enqueue"] - _queue_wait(row)),
        "decision_attempts": len(attempts), "decision_deferral_s": max(0.0, accepted_t - start_t),
        "classification": classification, "selected": selected,
        "selected_score_s": selected["predicted_finish_s"],
        "best_alternative_score_s": best_other,
        "alternative_minus_selected_score_s": (None if best_other is None else
                                                  float(best_other) - float(selected["predicted_finish_s"])),
        "idle_replica_alternatives": idle_alternatives,
        "idle_replica_alternatives_elsewhere": idle_elsewhere,
        "create_alternatives": create_alternatives,
        "recycle_alternatives": recycle_alternatives,
        "selected_state_by_node": choice["nodes"],
        "all_feasible_candidates": choice["candidates"],
    }


def _tail_audit(sim, policy, saved):
    reqs = [(float(r.t_done - r.t_arr), int(rid)) for rid, r in sim._diag_reqs.items()
            if sim.in_window(r.t_arr) and r.left == 0]
    reqs.sort(reverse=True)
    n_tail = max(1, int(math.ceil(len(reqs) * 0.01)))
    tail = reqs[:n_tail]
    if not tail or tail[0][0] < float(saved["p99_makespan"]):
        raise RuntimeError("saved-P99 threshold did not retain the measured slowest 1%")
    rows = []
    request_rows = []
    for makespan, rid in tail:
        path = _critical_path(sim, rid)
        decisions = sim._tail_decisions.get(rid, {})
        request_rows.append({"request_id": rid, "makespan_s": makespan,
                             "critical_path_tasks": path})
        for task in path:
            rows.append(_task_decision(sim, rid, task, sim._diag_tasks[(rid, task)],
                                       decisions.get(task, [])))
    counts = Counter(x["classification"] for x in rows)
    return {"requests_top_1pct": request_rows, "critical_path_decisions": rows,
            "classification_counts": dict(counts), "n_requests_top_1pct": len(tail),
            "n_critical_path_decisions": len(rows)}


def run_cell(app, seed):
    sc, sampler, _x0 = base.scenario(app, seed)
    arrivals_hash = base._arrivals_hash(sc)
    saved = json.loads((V2 / f"{app}.s{seed}.action.json").read_text())
    policy = ObservedAction()
    sim = RecStateAction(sc, policy, seed=seed + 400, duration=base.DURATION,
                         warmup=base.WARMUP, drain_factor=base.DRAIN_FACTOR,
                         exec_sampler=sampler, trace=True,
                         tail_cutoff=saved["p99_makespan"])
    sim.track_res = True
    raw = sim.run()
    sim.check_invariants()
    selected = controller_check.pick(raw)
    if arrivals_hash != saved.get("arrival_hash"):
        raise RuntimeError("arrival hash differs from the saved v2 action run")
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                "p50_makespan", "p99_makespan", "cold_starts"):
        if selected.get(key) != saved.get(key):
            raise RuntimeError(f"saved action replay mismatch {key}")
    if sim.now > base.MAX_END or selected["n_completed"] != selected["n_arrived"] or selected.get("n_unfinished", 0):
        raise RuntimeError("cell exceeded registered end/completion requirements")
    audit = _tail_audit(sim, policy, saved)
    return {"study": "standalone-action-v2-decision-state-audit", "app": app,
            "seed": int(seed), "arrival_hash": arrivals_hash,
            "event_hash": selected["event_hash"], "n_arrived": int(selected["n_arrived"]),
            "n_completed": int(selected["n_completed"]), "n_unfinished": int(selected.get("n_unfinished", 0)),
            "avg_makespan": float(selected["avg_makespan"]), "p99_makespan": float(selected["p99_makespan"]),
            "p99_cutoff_s": float(saved["p99_makespan"]), "n_recycled": int(raw.get("n_recycled", 0)),
            "policy": policy.stats(), "audit": audit, "sim_end_t": float(sim.now)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(app, seed) for seed in SEEDS for app in APPS]
    progress_path = OUT / "progress.json"
    progress = {"registered_cells": len(jobs), "finished": [], "failed": [],
                "timed_out": [], "current": None}
    if progress_path.exists():
        progress.update(json.loads(progress_path.read_text()))
    for app, seed in jobs:
        cell = f"{app}.s{seed}.action"
        output = OUT / f"{cell}.json"
        if output.exists():
            continue
        progress["current"] = cell
        _write(progress_path, progress)
        heartbeat = OUT / "heartbeats" / f"{cell}.log"
        heartbeat.parent.mkdir(parents=True, exist_ok=True)
        heartbeat.unlink(missing_ok=True)
        os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
        os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
        print(f"START {cell}", flush=True)
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(LIMIT_S)
        start = time.time()
        try:
            result = run_cell(app, seed)
        except CellTimeout as exc:
            signal.alarm(0)
            progress["timed_out"].append({"cell": cell, "reason": str(exc)})
            progress["current"] = None
            _write(progress_path, progress)
            print(f"TIMEOUT {cell}", flush=True)
            break
        except Exception as exc:
            signal.alarm(0)
            progress["failed"].append({"cell": cell, "reason": repr(exc)})
            progress["current"] = None
            _write(progress_path, progress)
            print(f"FAILED {cell}: {type(exc).__name__}", flush=True)
            break
        finally:
            signal.alarm(0)
        result["wall_s"] = round(time.time() - start, 3)
        _write(output, result)
        progress["finished"].append(cell)
        progress["current"] = None
        _write(progress_path, progress)
        print(f"DONE {cell} requests={result['audit']['n_requests_top_1pct']} "
              f"critical_tasks={result['audit']['n_critical_path_decisions']} wall={result['wall_s']:.0f}s", flush=True)
    progress["current"] = None
    progress["complete"] = (len(progress["finished"]) == len(jobs) and
                             not progress["failed"] and not progress["timed_out"])
    _write(progress_path, progress)
    print(f"END {len(progress['finished'])}/{len(jobs)} complete={progress['complete']}", flush=True)


if __name__ == "__main__":
    main()
