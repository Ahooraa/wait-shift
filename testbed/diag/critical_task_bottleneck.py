"""Preregistered F7 critical-task bottleneck and route-headroom diagnostic.

Usage:
  capture APP SEED       run stock F7 and instrumented F7, check exact parity
  replay APP SEED        replay registered critical-path route alternatives
  all                   capture then replay all eight training cells
  report                aggregate completed cells and replay branches

Only the training-seed reservation is read. No evaluation manifest is opened.
"""
from __future__ import annotations

import argparse
import hashlib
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

from dfps.dispatchers import transfer_only
from dfps.root_routing import queue_aware_roots
from dfps.sim import BUSY, COLD, IDLE, Sim
from testbed import frozen_live
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario

OUT = ROOT / "results/host-network/critical-task-bottleneck-v1"
TRAIN_MANIFEST = OUT / "training-seed-reservation.json"
APPS = ("690.ml", "660.map-reduce")
SEEDS = (1400, 1401, 1402, 1403)
MEASURE_START, MEASURE_END = 60.0, 960.0
TAIL_FRACTION = 0.01
POSITIVE_S = 0.01
MATERIAL_ABS_S, MATERIAL_REL = 0.25, 0.05
WALL_LIMIT_S = 1800
METRICS = ("avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
           "n_completed", "n_unfinished", "n_moved", "mb_relocated")


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def key(app, seed):
    return f"{app}.s{int(seed)}"


def cell_path(app, seed):
    return OUT / "cells" / f"{key(app, seed)}.json"


def reservation():
    if not TRAIN_MANIFEST.is_file():
        raise FileNotFoundError("fresh training-only seed reservation is missing")
    doc = json.loads(TRAIN_MANIFEST.read_text())
    if (doc.get("study") != "critical-task-bottleneck-v1" or
            doc.get("training_only") is not True or
            doc.get("evaluation_manifest_created") is not False or
            doc.get("evaluation_manifest_opened") is not False or
            tuple(map(int, doc.get("seeds", ()))) != SEEDS or
            tuple(doc.get("apps", ())) != APPS):
        raise RuntimeError("refusing to use a changed or non-training reservation")
    return doc


def scenario_for(app, seed):
    doc = reservation()
    if app not in APPS or int(seed) not in SEEDS:
        raise ValueError("only registered ML/MapReduce training cells are allowed")
    expected = next(x for x in doc["segments"][str(seed)] if x["app"] == app)
    sc, sampler, initial = scenario(app, int(seed))
    if (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
            int(expected["trace_row"]), int(expected["trace_offset_min"])):
        raise RuntimeError("scenario trace differs from metadata reservation")
    return sc, sampler, initial, expected


def task_key(run):
    return (int(run.req.id), int(run.task))


def f7_candidate_state(sim, function, node, queued_extra=0, source=None,
                       transfer_size=0.0, storage_size=0.0, reserved=0):
    idle = (int(sim._late_idle[node][function]) if sim._late_idle is not None else
            sum(ins.state == IDLE and ins.run is None
                for ins in sim.inst[node][function]))
    count = int(sim.cnt[function, node])
    queued = len(sim.queue[node][function]) + int(queued_extra)
    wait = (0.0 if idle > queued else
            (queued + 1 - idle) * float(sim.exec_time[function]) / max(1, count))
    transfer = float(sim.net.stt(float(transfer_size), int(source), int(node)))
    instances = sim.inst[node][function]
    return {
        "node": int(node), "queue_length": int(len(sim.queue[node][function])),
        "queued_extra_same_decision": int(queued_extra), "idle_replicas": int(idle),
        "busy_replicas": int(sum(ins.state == BUSY for ins in instances)),
        "cold_replicas": int(sum(ins.state == COLD for ins in instances)),
        "replicas": count, "queue_wait_estimate_s": float(wait),
        "input_transfer_s": transfer, "f7_score_s": float(wait + transfer),
        "input_ready_s": float(sim.now + transfer),
    }


class F7RouteProbe:
    """Reproduce F7's root choices while recording, optionally forcing one route."""

    def __init__(self, sim, *, target=None, forced_node=None):
        self.sim = sim
        self.target = target
        self.forced_node = None if forced_node is None else int(forced_node)
        self.decisions = {}
        self.counts = Counter()
        self.forced_applied = 0
        self.reference_choice = None

    @staticmethod
    def state_id(kind, request, task):
        return f"{kind}:r{int(request)}:t{int(task)}"

    def _record_or_force(self, row):
        if not (MEASURE_START <= row["arrival_s"] < MEASURE_END):
            return int(row["f7_node"])
        candidates = row["candidates"]
        self.counts[row["kind"]] += 1
        if len(candidates) >= 2:
            self.counts[row["kind"] + "_multi"] += 1
        f7_node = int(row["f7_node"])
        target = self.target
        if target is not None and (row["kind"], int(row["request"]), int(row["task"])) == (
                target["kind"], int(target["request"]), int(target["task"])):
            checks = {
                "time_s": float(row["time_s"]) == float(target["time_s"]),
                "prefix": row["event_prefix_sha256"] == target["event_prefix_sha256"],
                "candidate_nodes": [x["node"] for x in candidates] ==
                                   list(map(int, target["candidate_nodes"])),
                "f7_node": f7_node == int(target["f7_node"]),
            }
            if not all(checks.values()):
                raise RuntimeError("route intervention state mismatch: " +
                                   ", ".join(name for name, ok in checks.items() if not ok))
            if self.forced_node not in {x["node"] for x in candidates}:
                raise RuntimeError("forced destination is not feasible at the matched state")
            self.reference_choice = f7_node
            self.forced_applied += 1
            selected = int(self.forced_node)
        else:
            selected = f7_node
        row["selected_node"] = selected
        row["state_id"] = self.state_id(row["kind"], row["request"], row["task"])
        self.decisions[(row["kind"], int(row["request"]), int(row["task"]))] = row
        return selected

    def roots(self, sim, request):
        native = queue_aware_roots(sim, request)
        if native is None:
            return None
        wf = request.wf
        plan = transfer_only(sim, request)
        free = np.asarray(sim.esc - sim.storage_used, dtype=float).copy()
        for task, node in native.items():
            if task not in set(wf.roots):
                free[node] -= wf.input_total(task)
        assigned = Counter()
        prefix = sim._hash.hexdigest()
        for root in wf.roots:
            function = int(wf.ft[root])
            size = float(wf.input_total(root))
            previous = int(native[root])
            free[previous] += size
            eligible = np.flatnonzero((sim.cnt[function] > 0) & (free >= size - 1e-9))
            candidates = [f7_candidate_state(
                sim, function, int(node), assigned[function, int(node)],
                request.origin, wf.input_size, size)
                for node in map(int, eligible)]
            # The native score and tie-breaking are exactly those in
            # dfps.root_routing.queue_aware_roots.
            candidates.sort(key=lambda item: (
                item["f7_score_s"], item["input_transfer_s"], item["node"]))
            f7_node = int(candidates[0]["node"]) if candidates else previous
            if f7_node != previous:
                raise RuntimeError("root probe no longer matches native F7 choice")
            if MEASURE_START <= float(request.t_arr) < MEASURE_END:
                row = {
                    "kind": "root", "request": int(request.id), "task": int(root),
                    "arrival_s": float(request.t_arr), "time_s": float(sim.now),
                    "event_prefix_sha256": prefix, "function": function,
                    "source_node": int(request.origin), "candidate_nodes":
                    [x["node"] for x in candidates], "f7_node": f7_node,
                    "candidates": candidates,
                }
                selected = self._record_or_force(row)
            else:
                selected = previous
            plan[root] = selected
            assigned[function, selected] += 1
            free[selected] -= size
        return plan


class CriticalTraceSim(Sim):
    """F7-equivalent observer for workflow timing and native late-binding routes."""

    def __init__(self, *args, route_probe=None, **kwargs):
        self.route_probe = route_probe
        self._active_done = None
        self.task_rows = {}
        self.request_rows = {}
        self.queue_segments = defaultdict(list)
        self.input_events = defaultdict(list)
        self.move_events = defaultdict(list)
        self.route_counts = Counter()
        super().__init__(*args, **kwargs)

    def _infer_parent(self, req, task, src_node, size):
        parents = list(map(int, req.wf.parents[int(task)]))
        if not parents:
            return None
        matches = []
        for parent in parents:
            row = self.task_rows.get((int(req.id), parent), {})
            edge_size = req.wf.ss.get((parent, int(task)))
            if (row.get("finish_node") == int(src_node) and edge_size is not None and
                    abs(float(edge_size) - float(size)) <= 1e-9):
                matches.append(parent)
        if self._active_done is not None:
            active_req, active_task, _ = self._active_done
            if int(active_req) == int(req.id) and int(active_task) in matches:
                return int(active_task)
        return min(matches) if matches else None

    def _at(self, t, kind, a=None, b=None, c=None):
        if kind == "state" and hasattr(self, "input_events"):
            req, task = a, int(b)
            if self.in_window(req.t_arr):
                ledger = self.__dict__.get("_xl", [])
                transfer = ledger[-1] if ledger else None
                src, dst, size = (transfer if transfer is not None else
                                  (int(req.origin), int(req.plan[task]), 0.0))
                self.input_events[(int(req.id), task)].append({
                    "source_node": int(src), "destination_node": int(dst),
                    "size_mb": float(size), "transfer_s": max(0.0, float(t-self.now)),
                    "ready_s": float(t),
                    "source_task": self._infer_parent(req, task, src, size),
                })
        elif kind == "enqueue" and hasattr(self, "move_events"):
            run, node = a, int(b)
            if run.t_start is None and run.n_moves > 0 and self.in_window(run.req.t_arr):
                ledger = self.__dict__.get("_xl", [])
                moves = ledger[-len(run.sizes):] if len(ledger) >= len(run.sizes) else ledger
                self.move_events[task_key(run)].append({
                    "move_s": float(self.now), "ready_s": float(t),
                    "transfer_s": max(0.0, float(t-self.now)),
                    "source_nodes": [int(x[0]) for x in moves],
                    "destination_nodes": [int(x[1]) for x in moves],
                    "state_mb": float(sum(x[2] for x in moves)),
                    "to_node": node,
                })
        return super()._at(t, kind, a, b, c)

    def _enqueue(self, run, node):
        if (self.in_window(run.req.t_arr) and self.cnt[run.f, int(node)] > 0 and
                run.t_start is None):
            self.task_rows.setdefault(task_key(run), {
                "request": int(run.req.id), "task": int(run.task),
                "function": int(run.f), "arrival_s": float(run.req.t_arr),
                "workflow_id": int(run.req.wf.id),
            })
        if (self.in_window(run.req.t_arr) and self.cnt[run.f, int(node)] > 0 and
                run.t_start is None):
            self.task_rows[task_key(run)].setdefault("queue_entries", []).append({
                "time_s": float(self.now), "node": int(node),
                "moves_so_far": int(run.n_moves),
            })
        return super()._enqueue(run, node)

    def relocate(self, run, new_node):
        old_node = int(run.node)
        if (run.t_start is None and run.t_first is not None and
                self.in_window(run.req.t_arr) and
                run in self.queue[old_node][run.f]):
            self.queue_segments[task_key(run)].append({
                "start_s": float(run.t_enq), "end_s": float(self.now),
                "node": old_node, "ended_by_move": True,
            })
        return super().relocate(run, new_node)

    def _start(self, ins, run):
        if self.in_window(run.req.t_arr):
            row = self.task_rows.setdefault(task_key(run), {
                "request": int(run.req.id), "task": int(run.task),
                "function": int(run.f), "arrival_s": float(run.req.t_arr),
                "workflow_id": int(run.req.wf.id),
            })
            self.queue_segments[task_key(run)].append({
                "start_s": float(run.t_enq), "end_s": float(self.now),
                "node": int(ins.node), "ended_by_move": False,
            })
            row.update(start_s=float(self.now), start_node=int(ins.node),
                       first_enqueue_s=(None if run.t_first is None else float(run.t_first)),
                       last_enqueue_s=float(run.t_enq),
                       moves_before_start=int(run.n_moves),
                       queue_wait_s=float(sum(max(0.0, x["end_s"]-x["start_s"])
                                              for x in self.queue_segments[task_key(run)])))
        return super()._start(ins, run)

    def _late_bind(self, req, wf, parent_task, source_node):
        """F7's native scoring, with a one-destination training intervention hook."""
        t0 = time.perf_counter()
        sent = {}
        prefix = self._hash.hexdigest()
        for child in wf.children[parent_task]:
            if len(wf.parents[child]) != 1:
                continue
            function, total = int(wf.ft[child]), float(wf.input_total(child))
            old = int(req.plan[child])
            transfer_size = float(wf.ss[(parent_task, child)])
            counts = self.cnt[function].tolist()
            execution = float(self.exec_time[function])
            rows = []
            best, best_score, best_transfer = old, float("inf"), float("inf")
            for node, count in enumerate(counts):
                if count <= 0 or self.esc[node] - self.storage_used[node] + (
                        total if node == old else 0.0) < total - 1e-9:
                    continue
                idle = self._late_idle[node][function]
                queued = len(self.queue[node][function]) + sent.get((function, node), 0)
                wait = (0.0 if idle > queued else
                        (queued + 1 - idle) * execution / count)
                transfer = float(self.net.stt(transfer_size, source_node, node))
                score = transfer + wait
                rows.append({
                    "node": int(node), "queue_length": int(len(self.queue[node][function])),
                    "queued_extra_same_decision": int(sent.get((function, node), 0)),
                    "idle_replicas": int(idle),
                    "busy_replicas": int(sum(x.state == BUSY for x in self.inst[node][function])),
                    "cold_replicas": int(sum(x.state == COLD for x in self.inst[node][function])),
                    "replicas": int(count), "queue_wait_estimate_s": float(wait),
                    "input_transfer_s": transfer, "f7_score_s": float(score),
                    "input_ready_s": float(self.now + transfer),
                })
                if (score < best_score - 1e-12 or
                        (abs(score-best_score) <= 1e-12 and
                         transfer < best_transfer - 1e-12)):
                    best, best_score, best_transfer = int(node), score, transfer
            row = {
                "kind": "late_bind", "request": int(req.id), "task": int(child),
                "arrival_s": float(req.t_arr), "time_s": float(self.now),
                "event_prefix_sha256": prefix, "function": function,
                "source_node": int(source_node), "candidate_nodes": [x["node"] for x in rows],
                "f7_node": int(best), "candidates": rows,
            }
            selected = int(best)
            if self.route_probe is not None:
                selected = self.route_probe._record_or_force(row)
            if selected not in {x["node"] for x in rows} and rows:
                raise RuntimeError("late-binding route selected an ineligible destination")
            sent[(function, selected)] = sent.get((function, selected), 0) + 1
            if selected != old:
                self.storage_used[old] -= total
                self.storage_used[selected] += total
                req.plan[child] = selected
        self.late_bind_ms.append((time.perf_counter()-t0)*1e3)

    def _ev_done(self, ins, token, c):
        run = ins.run
        if run is None:
            return super()._ev_done(ins, token, c)
        r, task = run.req, int(run.task)
        row = None
        if self.in_window(r.t_arr):
            row = self.task_rows.setdefault(task_key(run), {
                "request": int(r.id), "task": task, "function": int(run.f),
                "arrival_s": float(r.t_arr), "workflow_id": int(r.wf.id),
            })
            row.update(finish_s=float(self.now), finish_node=int(ins.node),
                       execution_s=(None if run.t_start is None else
                                    float(self.now-run.t_start)))
        old = self._active_done
        self._active_done = (int(r.id), task, int(ins.node))
        try:
            result = super()._ev_done(ins, token, c)
        finally:
            self._active_done = old
        if row is not None and r.left == 0:
            self.request_rows[int(r.id)] = {
                "request": int(r.id), "arrival_s": float(r.t_arr),
                "finish_s": float(self.now), "makespan_s": float(self.now-r.t_arr),
                "workflow_id": int(r.wf.id),
            }
        return result


def build_sim(app, seed, *, instrumented, target=None, forced_node=None):
    sc, sampler, initial, segment = scenario_for(app, seed)
    probe = F7RouteProbe(None, target=target, forced_node=forced_node)
    cls = CriticalTraceSim if instrumented else Sim
    extra = {"record_requests": True}
    if instrumented:
        extra["route_probe"] = probe
    sim, adjuster = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=60.0, duration=960.0,
        exec_sampler=sampler, sim_cls=cls, drain_factor=600.0/960.0, **extra)
    # This accounting switch observes existing transfers and adds no events.
    sim.track_res = True
    if instrumented:
        sim.dispatcher = probe.roots
    return sim, adjuster, probe, sc, initial, segment


def alarm_handler(*_):
    raise TimeoutError("cell/replay exceeded registered 30-minute limit")


def run_to_completion(sim):
    old = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, alarm_handler)
    signal.alarm(WALL_LIMIT_S)
    try:
        started = time.perf_counter()
        raw = sim.run()
        sim.check_invariants()
        if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
            raise RuntimeError("run did not complete every arrived request")
        return raw, time.perf_counter()-started
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def metric_slice(raw):
    return {name: raw.get(name) for name in METRICS}


def assert_parity(stock, observed):
    if stock.get("event_hash") != observed.get("event_hash"):
        raise RuntimeError("instrumented F7 event hash differs from stock F7")
    for name in METRICS:
        left, right = stock.get(name), observed.get(name)
        if left != right:
            raise RuntimeError(f"instrumented F7 changed metric {name}: {left} != {right}")


def critical_path_for(rid, request, tasks, input_events):
    by_id = {int(row["task"]): row for row in tasks}
    if not by_id:
        return []
    last = min(by_id.values(), key=lambda row: (-float(row["finish_s"]), int(row["task"])))
    path = []
    seen = set()
    current = int(last["task"])
    while current in by_id and current not in seen:
        seen.add(current)
        row = by_id[current]
        inputs = list(input_events.get((int(rid), current), ()))
        latest = max(inputs, key=lambda x: (float(x["ready_s"]),
                                             -(x["source_task"] if x["source_task"] is not None else -1)),
                     default=None)
        ready = max(float(request["arrival_s"]),
                    max((float(x["ready_s"]) for x in inputs), default=float(request["arrival_s"])))
        parent = None if latest is None else latest["source_task"]
        if parent is not None and int(parent) not in by_id:
            parent = None
        parent_row = by_id.get(int(parent)) if parent is not None else None
        transfer_s = max(0.0, float(latest["ready_s"])-float(parent_row["finish_s"])) if (
            latest is not None and parent_row is not None) else (
            max(0.0, float(latest["ready_s"])-float(request["arrival_s"]))
            if latest is not None else 0.0)
        moves = list(row.get("move_events", ()))
        move_s = float(sum(float(x["transfer_s"]) for x in moves))
        start = float(row["start_s"])
        qwait = float(row.get("queue_wait_s", 0.0))
        execution = float(row.get("execution_s", 0.0))
        residual = max(0.0, start-ready-qwait-move_s)
        enriched = dict(row)
        enriched.update(ready_s=ready, critical_parent_task=parent,
                        critical_input_transfer_s=transfer_s,
                        queue_wait_s=qwait, prestart_move_transfer_s=move_s,
                        execution_s=execution, residual_prestart_s=residual,
                        inputs=inputs, move_events=moves)
        path.append(enriched)
        if parent is None:
            break
        current = int(parent)
    path.reverse()
    return path


def summarize_components(requests, task_rows, input_events, move_events, route_decisions):
    makespans = sorted(requests.values(), key=lambda r: (float(r["makespan_s"]), int(r["request"])))
    tail_n = max(1, int(math.ceil(TAIL_FRACTION*len(makespans)))) if makespans else 0
    tail_ids = {int(x["request"]) for x in makespans[-tail_n:]}
    workflows = {}
    decision_stats = Counter()
    selected_candidates = []
    tasks_by_request = defaultdict(list)
    for (rid, _), row in task_rows.items():
        if "finish_s" in row:
            tasks_by_request[int(rid)].append(row)
    for rid, request in requests.items():
        tasks = tasks_by_request.get(int(rid), [])
        path = critical_path_for(rid, request, tasks, input_events)
        components = {
            name: float(sum(float(row[name]) for row in path))
            for name in ("critical_input_transfer_s", "queue_wait_s",
                         "prestart_move_transfer_s", "execution_s", "residual_prestart_s")
        }
        workflows[int(rid)] = {
            **request, "critical_path_tasks": path,
            "critical_path_components": components,
            "is_slowest_1pct": int(rid) in tail_ids,
        }
        for name, value in components.items():
            decision_stats[("tail" if int(rid) in tail_ids else "all", name, "positive")] += (
                float(value) > POSITIVE_S)
        if int(rid) in tail_ids:
            for row in path:
                d = route_decisions.get(("root", int(rid), int(row["task"]))) or route_decisions.get(
                    ("late_bind", int(rid), int(row["task"])))
                if d is None or len(d["candidate_nodes"]) < 2:
                    continue
                task = dict(row)
                task["route_decision"] = d
                task["workflow_makespan_s"] = float(request["makespan_s"])
                selected_candidates.append(task)
    def aggregate(rows, label):
        if not rows:
            return {"n": 0}
        names = ("critical_input_transfer_s", "queue_wait_s", "prestart_move_transfer_s",
                 "execution_s", "residual_prestart_s")
        return {"n": len(rows), **{
            name: {
                "mean_s": float(np.mean([r["critical_path_components"][name] for r in rows])),
                "p50_s": float(np.percentile([r["critical_path_components"][name] for r in rows], 50)),
                "p95_s": float(np.percentile([r["critical_path_components"][name] for r in rows], 95)),
                "positive_over_0_01_s": int(sum(r["critical_path_components"][name] > POSITIVE_S for r in rows)),
            } for name in names}}
    all_rows = list(workflows.values())
    tail_rows = [r for r in all_rows if r["is_slowest_1pct"]]
    total = Counter()
    for kind, count in Counter(d["kind"] for d in route_decisions.values()).items():
        total[kind] += count
    for d in route_decisions.values():
        if len(d["candidate_nodes"]) >= 2:
            total[d["kind"] + "_multi"] += 1
    return {
        "workflow_count": len(workflows), "slow_tail_count": len(tail_rows),
        "tail_definition": "top ceil(1%) of completed in-window workflows by makespan, request ID tie-break",
        "positive_component_threshold_s": POSITIVE_S,
        "all_workflows": aggregate(all_rows, "all"),
        "slowest_1pct": aggregate(tail_rows, "tail"),
        "route_decision_occurrence": dict(total),
        "slow_tail_routeable_critical_tasks": len(selected_candidates),
    }, workflows, selected_candidates


def select_states(app, seed, workflows, candidates):
    # Each state is on a slow-tail workflow's realized critical path and has
    # at least two feasible F7 destinations.
    def ordering(row, score_name):
        return (-float(row.get(score_name, 0.0)), -float(row["workflow_makespan_s"]),
                int(row["request"]), int(row["task"]))
    q_candidates = sorted(candidates, key=lambda x: ordering(x, "queue_wait_s"))
    queue_state = next((x for x in q_candidates if x["queue_wait_s"] > 0.0),
                       q_candidates[0] if q_candidates else None)
    chosen = []
    if queue_state is not None:
        chosen.append(queue_state)
    transfer_candidates = sorted(candidates, key=lambda x: (
        -(float(x["critical_input_transfer_s"])+float(x["prestart_move_transfer_s"])),
        -float(x["workflow_makespan_s"]), int(x["request"]), int(x["task"])))
    transfer_state = next((x for x in transfer_candidates if all(
        (int(x["request"]), int(x["task"])) !=
        (int(y["request"]), int(y["task"])) for y in chosen)), None)
    if transfer_state is None:
        transfer_state = next((x for x in transfer_candidates if all(
            (int(x["request"]), int(x["task"])) !=
            (int(y["request"]), int(y["task"])) for y in chosen)), None)
    if transfer_state is not None:
        chosen.append(transfer_state)
    states = []
    for stratum, taskrow in zip(("largest_queue", "largest_transfer"), chosen):
        decision = dict(taskrow["route_decision"])
        alternatives = []
        f7 = int(decision["f7_node"])
        by_transfer = min(decision["candidates"], key=lambda x: (
            x["input_transfer_s"], x["queue_wait_estimate_s"], x["node"]))
        by_queue = min(decision["candidates"], key=lambda x: (
            x["queue_wait_estimate_s"], x["input_transfer_s"], x["node"]))
        for rule, row in (("minimum_transfer", by_transfer), ("minimum_f7_queue_wait", by_queue)):
            node = int(row["node"])
            if node != f7 and node not in [x["node"] for x in alternatives]:
                alternatives.append({"rule": rule, "node": node})
        state = {
            "state_id": f"{app}.s{seed}.r{int(decision['request'])}.t{int(decision['task'])}.{decision['kind']}",
            "stratum": stratum, "kind": decision["kind"],
            "request": int(decision["request"]), "task": int(decision["task"]),
            "time_s": float(decision["time_s"]),
            "event_prefix_sha256": decision["event_prefix_sha256"],
            "candidate_nodes": list(map(int, decision["candidate_nodes"])),
            "f7_node": f7, "candidates": decision["candidates"],
            "alternatives": alternatives,
            "f7_workflow_makespan_s": float(taskrow["workflow_makespan_s"]),
            "critical_task": {name: taskrow[name] for name in (
                "start_s", "finish_s", "start_node", "moves_before_start",
                "queue_wait_s", "critical_input_transfer_s",
                "prestart_move_transfer_s", "execution_s", "residual_prestart_s")},
        }
        states.append(state)
    return states


def capture(app, seed):
    target = cell_path(app, seed)
    if target.exists():
        raise FileExistsError(f"capture exists; refusing overwrite: {target}")
    heartbeat = OUT / "heartbeats" / f"capture-{key(app,seed)}.log"
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    OUT.joinpath("heartbeats").mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    sc0, sampler0, initial0, segment0 = scenario_for(app, seed)
    initial_hash = hashlib.sha256(np.asarray(initial0).tobytes()).hexdigest()
    arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc0})())
    stock, _, _, _, initial_stock, _ = build_sim(app, seed, instrumented=False)
    stock.track_res = True
    stock_raw, stock_wall = run_to_completion(stock)
    if hashlib.sha256(np.asarray(initial_stock).tobytes()).hexdigest() != initial_hash:
        raise RuntimeError("stock F7 initial layout differs across deterministic construction")

    observed, _, probe, sc, initial, segment = build_sim(app, seed, instrumented=True)
    observed_raw, observed_wall = run_to_completion(observed)
    assert_parity(stock_raw, observed_raw)
    observed_arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    if observed_arrival_hash != arrival_hash:
        raise RuntimeError("stock/instrumented arrival streams differ")

    for row in observed.task_rows.values():
        rid, task = int(row["request"]), int(row["task"])
        row["input_events"] = observed.input_events.get((rid, task), [])
        row["move_events"] = observed.move_events.get((rid, task), [])
        row["queue_segments"] = observed.queue_segments.get((rid, task), [])
    summary, workflows, routeable = summarize_components(
        observed.request_rows, observed.task_rows, observed.input_events,
        observed.move_events, probe.decisions)
    if not probe.counts.get("root") or not probe.counts.get("late_bind"):
        raise RuntimeError("route instrumentation missed an F7 root or late-binding decision class")
    states = select_states(app, seed, workflows, routeable)
    cell = {
        "study": "critical-task-bottleneck-v1", "app": app, "seed": int(seed),
        "training_only": True, "evaluation_manifest_opened": False,
        "trace_row": int(segment["trace_row"]),
        "trace_offset_min": int(segment["trace_offset_min"]),
        "trace_span_min": int(segment["trace_span_min"]),
        "arrival_hash": arrival_hash, "initial_layout_hash": initial_hash,
        "stock_f7_event_hash": stock_raw.get("event_hash"),
        "instrumented_f7_event_hash": observed_raw.get("event_hash"),
        "parity": {"event_hash": True, "metrics": True,
                   "metrics_compared": metric_slice(stock_raw)},
        "stock_f7_metrics": metric_slice(stock_raw),
        "stock_wall_s": stock_wall, "instrumented_wall_s": observed_wall,
        "critical_path_summary": summary,
        "slow_tail_workflows": [workflows[rid] for rid in sorted(workflows)
                                if workflows[rid]["is_slowest_1pct"]],
        "selected_states": states,
        "route_decision_occurrence": summary["route_decision_occurrence"],
    }
    atomic(target, cell)
    print(json.dumps({"captured": key(app, seed), "parity": True,
                      "workflows": summary["workflow_count"],
                      "tail": summary["slow_tail_count"],
                      "selected_states": len(states),
                      "stock_wall_s": stock_wall,
                      "instrumented_wall_s": observed_wall}), flush=True)


def replay_one(app, seed, state, alternative):
    state_id = state["state_id"]
    path = OUT / "replays" / f"{state_id}.node{int(alternative['node'])}.json"
    if path.exists():
        return
    target = {name: state[name] for name in (
        "kind", "request", "task", "time_s", "event_prefix_sha256",
        "candidate_nodes", "f7_node")}
    os.environ["DFPS_HEARTBEAT"] = str(OUT / "heartbeats" /
                                      f"replay-{state_id}.node{int(alternative['node'])}.log")
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    OUT.joinpath("heartbeats").mkdir(parents=True, exist_ok=True)
    sim, _, probe, sc, initial, segment = build_sim(
        app, seed, instrumented=True, target=target, forced_node=alternative["node"])
    sim.route_probe = probe
    raw, wall = run_to_completion(sim)
    if probe.forced_applied != 1:
        raise RuntimeError(f"expected one forced decision, observed {probe.forced_applied}")
    row = sim.task_rows.get((int(state["request"]), int(state["task"])), {})
    request = sim.request_rows.get(int(state["request"]), {})
    if not row or not request:
        raise RuntimeError("counterfactual target task/workflow did not complete")
    baseline = json.loads(cell_path(app, seed).read_text())
    arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    initial_hash = hashlib.sha256(np.asarray(initial).tobytes()).hexdigest()
    if arrival_hash != baseline["arrival_hash"] or initial_hash != baseline["initial_layout_hash"]:
        raise RuntimeError("counterfactual arrivals or initial layout differ from F7 control")
    result = {
        "study": "critical-task-bottleneck-v1", "app": app, "seed": int(seed),
        "state_id": state_id, "alternative_rule": alternative["rule"],
        "forced_node": int(alternative["node"]), "f7_node": int(state["f7_node"]),
        "forced_applied": probe.forced_applied,
        "decision_time_s": float(state["time_s"]),
        "event_prefix_sha256": state["event_prefix_sha256"],
        "completion_status": "complete", "metrics": metric_slice(raw),
        "task": {"start_s": row.get("start_s"), "finish_s": row.get("finish_s"),
                 "start_node": row.get("start_node"),
                 "start_delay_from_decision_s": row.get("start_s", 0)-float(state["time_s"]),
                 "finish_delay_from_decision_s": row.get("finish_s", 0)-float(state["time_s"]),
                 "queue_wait_s": row.get("queue_wait_s"),
                 "moves_before_start": row.get("moves_before_start"),
                 "input_events": row.get("input_events", []),
                 "move_events": row.get("move_events", [])},
        "workflow": {"arrival_s": request["arrival_s"], "finish_s": request["finish_s"],
                     "makespan_s": request["makespan_s"],
                     "control_makespan_s": float(state["f7_workflow_makespan_s"]),
                     "paired_saving_vs_f7": float(state["f7_workflow_makespan_s"])-
                                             float(request["makespan_s"])},
        "arrival_hash": arrival_hash,
        "initial_layout_hash": initial_hash,
        "wall_s": wall, "training_only": True, "evaluation_manifest_opened": False,
    }
    atomic(path, result)
    print(json.dumps({"replayed": state_id, "rule": alternative["rule"],
                      "f7_node": state["f7_node"], "node": alternative["node"],
                      "workflow_saving_s": result["workflow"]["paired_saving_vs_f7"],
                      "wall_s": wall}), flush=True)


def replay_cell(app, seed):
    cell = json.loads(cell_path(app, seed).read_text())
    for state in cell["selected_states"]:
        for alt in state["alternatives"]:
            replay_one(app, seed, state, alt)


def report():
    cells = []
    missing = []
    for app in APPS:
        for seed in SEEDS:
            p = cell_path(app, seed)
            if not p.is_file():
                missing.append(key(app, seed))
            else:
                cells.append(json.loads(p.read_text()))
    branches = []
    for p in sorted((OUT / "replays").glob("*.json")) if (OUT / "replays").exists() else []:
        branches.append(json.loads(p.read_text()))
    by_app = {}
    for app in APPS:
        subset = [c for c in cells if c["app"] == app]
        b = [x for x in branches if x["app"] == app]
        saving = [float(x["workflow"]["paired_saving_vs_f7"]) for x in b]
        material = [x for x in b if float(x["workflow"]["paired_saving_vs_f7"]) >= max(
            MATERIAL_ABS_S, MATERIAL_REL*float(x["workflow"]["control_makespan_s"]))]
        seeds_material = sorted({int(x["seed"]) for x in material})
        seed_means = {str(seed): float(np.mean([
            float(x["workflow"]["paired_saving_vs_f7"]) for x in b
            if int(x["seed"]) == seed])) for seed in sorted({int(x["seed"]) for x in b})}
        pass_seeds = [seed for seed in seeds_material
                      if seed_means.get(str(seed), -float("inf")) >= -0.25]
        selected_states = [s for c in subset for s in c["selected_states"]]
        by_app[app] = {
            "cells_complete": len(subset), "selected_states": len(selected_states),
            "alternative_branches": len(b), "material_improving_branches": len(material),
            "seeds_with_material_gain": seeds_material,
            "seed_mean_saving_s": seed_means,
            "seeds_passing_both_gates": pass_seeds,
            "mean_paired_workflow_saving_s": float(np.mean(saving)) if saving else None,
            "worst_paired_workflow_loss_s": max(((-x) for x in saving if x < 0), default=0.0),
            "cells": [{"seed": c["seed"], "metrics": c["stock_f7_metrics"],
                       "critical_path_summary": c["critical_path_summary"],
                       "selected_states": [{"state_id": s["state_id"],
                           "stratum": s["stratum"], "kind": s["kind"],
                           "f7_node": s["f7_node"], "candidate_nodes": s["candidate_nodes"],
                           "alternatives": s["alternatives"],
                           "f7_workflow_makespan_s": s["f7_workflow_makespan_s"],
                           "critical_task": s["critical_task"]} for s in c["selected_states"]]}
                      for c in subset],
        }
    gate = all(len([c for c in cells if c["app"] == app]) == len(SEEDS) for app in APPS)
    advance = any(len(by_app[app]["seeds_passing_both_gates"]) >= 3 for app in APPS)
    result = {
        "study": "critical-task-bottleneck-v1", "status": "complete" if gate and not missing else "incomplete",
        "training_only": True, "evaluation_manifest_opened": False,
        "missing_cells": missing, "completed_cells": len(cells),
        "completed_branches": len(branches), "material_rule":
        "paired workflow saving >= max(0.25 s, 5% of that branch's makespan)",
        "decision": ("advance_to_separate_simple_feature_scorer_preregistration" if advance else
                     "stop_routing_only_work_or_investigate_capacity_per_registered_gate"
                     if gate else "wait_for_registered_cells"),
        "by_app": by_app,
    }
    atomic(OUT / "report.json", result)
    print(json.dumps(result, indent=2))


def all_cells():
    for app in APPS:
        for seed in SEEDS:
            if not cell_path(app, seed).exists():
                capture(app, seed)
    for app in APPS:
        for seed in SEEDS:
            replay_cell(app, seed)
    report()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("capture", "replay", "all", "report"))
    parser.add_argument("app", nargs="?")
    parser.add_argument("seed", nargs="?", type=int)
    args = parser.parse_args()
    reservation()
    if args.command == "capture":
        capture(args.app, args.seed)
    elif args.command == "replay":
        replay_cell(args.app, args.seed)
    elif args.command == "all":
        all_cells()
    else:
        report()


if __name__ == "__main__":
    main()
