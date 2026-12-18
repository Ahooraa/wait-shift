"""Training-only interval trace of the frozen Graph–Set router with F7 active."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import signal
import sys
import time
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import GraphSetF7Router
from dfps.sim import Sim
from testbed import frozen_live
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario

DATA = ROOT / "results/host-network/transformer-router-f7-v2"
OUT = DATA / "interval-trace"
CHECKPOINT = DATA / "training/router_ranker_closed_loop.pt"
APPS = ("690.ml", "660.map-reduce")
SEEDS = (1303, 1304)
INTERVAL_S = 60.0


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def validate_training_only():
    reservation = json.loads((DATA / "seed-reservation.json").read_text())
    if set(map(int, reservation.get("seeds", []))) != set(SEEDS):
        raise RuntimeError("training-seed reservation mismatch")
    if reservation.get("only_training") is not True:
        raise RuntimeError("refusing non-training reservation")
    if reservation.get("evaluation_seeds_opened") is True:
        raise RuntimeError("training manifest says evaluation seeds were opened")


class Trace:
    def __init__(self, sim, router, directory, app, seed):
        self.sim, self.router = sim, router
        self.directory, self.app, self.seed = directory, app, int(seed)
        self.interval_rows = []
        self.event_counts = Counter()
        self.route_counts = Counter()
        self.route_nodes = Counter()
        self.moves = Counter()
        self.layout_changes = []
        self.reservations = {}
        self.task_routes = {}
        self._in_adjust_apply = False
        self._in_reroute = False
        self._last_boundary = 0.0
        self._next_boundary = INTERVAL_S
        self._traffic_prev = self._traffic()
        self._event_file = gzip.open(directory / f"{app}.s{seed}.task-events.jsonl.gz",
                                     "wt", compresslevel=1)
        self._decision_file = gzip.open(directory / f"{app}.s{seed}.decisions.jsonl.gz",
                                        "wt", compresslevel=1)

    def _traffic(self):
        return {key: float(self.sim.__dict__.get(attr, 0.0)) for key, attr in (
            ("state_mb", "_tr_state_mb"), ("same_host_mb", "_tr_same_host_mb"),
            ("cross_host_mb", "_tr_cross_host_mb"), ("relocated_mb", "_tr_reloc_mb"))}

    def _queue_snapshot(self):
        names = [str(x).rsplit("/", 1)[-1] for x in self.sim.sc.meta["function_names"]]
        return {
            "by_node_function": [
                {"node": k, "function": names[f], "queued": len(self.sim.queue[k][f]),
                 "idle": sum(i.state == 0 and i.run is None for i in self.sim.inst[k][f]),
                 "busy": sum(i.state == 2 for i in self.sim.inst[k][f]),
                 "cold": sum(i.state == 1 for i in self.sim.inst[k][f]),
                 "replicas_target": int(self.sim.cnt[f, k])}
                for k in range(self.sim.N) for f in range(self.sim.F)
            ],
            "active_requests": int(self.sim.active),
            "waiting_requests": len(self.sim.waiting),
            "queued_tasks": int(sum(len(self.sim.queue[k][f])
                                     for k in range(self.sim.N)
                                     for f in range(self.sim.F))),
            "inflight_routed_tasks": len(self.reservations),
            "inflight_by_node_function": {
                f"f{f}:n{k}": int(count)
                for (f, k), count in sorted(Counter(
                    (row["function"], row["node"])
                    for row in self.reservations.values()).items())},
            "replica_matrix": self.sim.cnt.T.astype(int).tolist(),
        }

    def _flush_interval(self, boundary, observed_at):
        now_traffic = self._traffic()
        delta = {key: now_traffic[key] - self._traffic_prev[key]
                 for key in now_traffic}
        phase = ("warmup" if boundary <= self.sim.warmup + 1e-9 else
                 "measurement" if boundary <= self.sim.duration + 1e-9 else "drain")
        idx = int(round((boundary - INTERVAL_S) / INTERVAL_S))
        self.interval_rows.append({
            "app": self.app, "seed": self.seed, "interval_start_s": self._last_boundary,
            "interval_end_s": boundary, "phase": phase,
            "sampled_at_event_s": float(observed_at),
            "sampling_lag_s": float(observed_at - boundary),
            "route_decisions": {"root": int(self.route_counts[(idx, "root")]),
                                "late_bind": int(self.route_counts[(idx, "late_bind")])},
            "chosen_nodes": {f"{kind}:{node}": int(count)
                             for (bucket, kind, node), count in self.route_nodes.items()
                             if bucket == idx},
            "mover_and_reroute_actions": {name: int(self.moves[(idx, name)])
                                           for name in ("mover", "reroute")},
            "actual_replica_matrix_changes": sum(
                1 for row in self.layout_changes if row["interval"] == idx),
            "adjustment_events": {name: int(self.event_counts[(idx, name)])
                                  for name in ("adjust", "noop_adjust")},
            "queue_and_layout": self._queue_snapshot(),
            "traffic_delta_mb": delta,
        })
        self._traffic_prev = now_traffic
        self._last_boundary = boundary

    def before_event(self, now, kind, args):
        while self._next_boundary <= now + 1e-12:
            self._flush_interval(self._next_boundary, now)
            self._next_boundary += INTERVAL_S
        interval = int(float(now) // INTERVAL_S)
        if kind == "state" and len(args) >= 2:
            req, task = args[0], int(args[1])
            if 0 <= task < len(req.pending) and req.pending[task] == 1:
                key = (int(req.id), task)
                route = self.task_routes.get(key, {})
                f = int(req.wf.ft[task])
                node = route.get("chosen_node", int(req.plan[task]))
                self.task_event(
                    "inputs_ready", req, task, node=int(node),
                    queue_at_input_ready=len(self.sim.queue[int(node)][f]),
                    idle_replicas=sum(i.state == 0 and i.run is None
                                      for i in self.sim.inst[int(node)][f]),
                    busy_replicas=sum(i.state == 2
                                      for i in self.sim.inst[int(node)][f]),
                    inflight_before_arrival=len(self.reservations))
                self.reservations.pop((int(req.id), task), None)

    def on_decision(self, row):
        t = float(row["time_s"])
        bucket = int(t // INTERVAL_S)
        kind, node = str(row["kind"]), int(row["chosen_node"])
        self.route_counts[(bucket, kind)] += 1
        self.route_nodes[(bucket, kind, node)] += 1
        key = (int(row["request"]), int(row["task"]))
        candidate_data = []
        for c in row["candidates"]:
            features = c["features"]
            transfer_s = max(0.0, float(np.expm1(features[7])) / 1000.0)
            candidate_data.append({"node": c["node"], "transfer_estimate_s": transfer_s,
                                   "queue_count": max(0, int(round(np.expm1(features[1])))),
                                   "replica_count": max(0, int(round(np.expm1(features[2])))),
                                   "idle_count": max(0, int(round(np.expm1(features[3])))),
                                   "free_storage_feature": float(features[6]),
                                   "ranking_score": float(0.5 * (c["outputs"][0] + c["outputs"][1]))})
        chosen = next(c for c in candidate_data if int(c["node"]) == node)
        eta = t + float(chosen["transfer_estimate_s"])
        rec = {"app": self.app, "seed": self.seed,
               "kind": row["kind"], "request": int(row["request"]),
               "task": int(row["task"]), "time_s": t,
               "function": int(row["function"]),
               "source_node": int(row["source_node"]),
               "input_size_mb": float(row["input_size_mb"]),
               "chosen_node": node, "candidate_count": len(candidate_data),
               "candidates": candidate_data,
               "input_ready_estimate_s": eta,
               "queue_at_decision": int(len(self.sim.queue[node][int(row["function"])])),
               "inflight_same_function_on_chosen_node": sum(
                   1 for x in self.reservations.values()
                   if x["function"] == int(row["function"]) and x["node"] == node),
               "inflight_work_arriving_before_estimate": sum(
                   1 for x in self.reservations.values()
                   if x["function"] == int(row["function"]) and x["node"] == node
                   and x["eta_s"] <= eta)}
        self._decision_file.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self.reservations[key] = {"function": int(row["function"]), "node": node,
                                  "eta_s": eta, "route_time_s": t}
        self.task_routes[key] = rec
        self.task_event("route", request_id=key[0], task=key[1],
                        function=int(row["function"]), node=node,
                        route_kind=kind, transfer_estimate_s=chosen["transfer_estimate_s"],
                        queue_at_decision=rec["queue_at_decision"],
                        inflight_before=rec["inflight_same_function_on_chosen_node"],
                        inflight_arriving_before_estimate=rec["inflight_work_arriving_before_estimate"])

    def task_event(self, name, req=None, task=None, **extra):
        if req is not None:
            request_id, task_id = int(req.id), int(task)
            route = self.task_routes.get((request_id, task_id), {})
            f = int(req.wf.ft[task_id])
            node = route.get("chosen_node", int(req.plan[task_id]) if req.plan else None)
        else:
            request_id = int(extra.pop("request_id"))
            task_id = int(task if task is not None else extra.pop("task"))
            route = self.task_routes.get((request_id, task_id), {})
            f, node = extra.pop("function", route.get("function")), extra.pop("node", route.get("chosen_node"))
        self._event_file.write(json.dumps({"app": self.app, "seed": self.seed,
                                          "time_s": float(self.sim.now), "event": name,
                                          "request": request_id, "task": task_id,
                                          "function": f, "node": node, **extra},
                                         separators=(",", ":")) + "\n")

    def finish(self):
        last = self.sim.now
        while self._next_boundary <= last + 1e-12:
            self._flush_interval(self._next_boundary, last)
            self._next_boundary += INTERVAL_S
        for stream in (self._event_file, self._decision_file):
            stream.flush()
            stream.close()
        interval_path = self.directory / f"{self.app}.s{self.seed}.intervals.json"
        atomic(interval_path, self.interval_rows)


def instrument(sim, trace: Trace):
    stack = ExitStack()
    for name in dir(Sim):
        if not name.startswith("_ev_"):
            continue
        original = getattr(Sim, name)
        kind = name[4:]
        def event(target, *args, _original=original, _kind=kind):
            if target is sim:
                trace.before_event(target.now, _kind, args)
                prior_adjust = (target.n_adjust, target.n_noop_adjust) if _kind == "adjust" else None
                if _kind == "done" and args and getattr(args[0], "run", None) is not None:
                    run = args[0].run
                    trace.task_event("complete", request_id=run.req.id,
                                     task=run.task, function=run.f, node=run.node)
                result = _original(target, *args)
                if prior_adjust is not None:
                    bucket = int(float(target.now) // INTERVAL_S)
                    if target.n_adjust > prior_adjust[0]:
                        trace.event_counts[(bucket, "adjust")] += 1
                    if target.n_noop_adjust > prior_adjust[1]:
                        trace.event_counts[(bucket, "noop_adjust")] += 1
                return result
            return _original(target, *args)
        stack.enter_context(patch.object(Sim, name, event))

    original_start = sim._start
    def start(ins, run):
        original_start(ins, run)
        trace.task_event("start", request_id=run.req.id, task=run.task,
                         function=run.f, node=run.node)
    sim._start = start

    original_enqueue = sim._enqueue
    def enqueue(run, node):
        trace.task_event("enqueue", request_id=run.req.id, task=run.task,
                         function=run.f, node=int(node),
                         queue_before=len(sim.queue[int(node)][run.f]))
        return original_enqueue(run, node)
    sim._enqueue = enqueue

    original_relocate = sim.relocate
    def relocate(run, node_new):
        before = run.n_moves
        source = int(run.node)
        out = original_relocate(run, node_new)
        if run.n_moves > before:
            category = "reroute" if trace._in_reroute else "mover"
            bucket = int(float(sim.now) // INTERVAL_S)
            trace.moves[(bucket, category)] += 1
            trace.task_event("mover_move" if category == "mover" else "reroute",
                             request_id=run.req.id, task=run.task, function=run.f,
                             source_node=source, destination_node=int(node_new),
                             repeat_move_count=int(run.n_moves), input_mb=float(run.total),
                             category=category)
        return out
    sim.relocate = relocate

    original_reroute = sim._reroute
    def reroute(run):
        trace._in_reroute = True
        try:
            return original_reroute(run)
        finally:
            trace._in_reroute = False
    sim._reroute = reroute

    original_apply = sim.apply_placement
    def apply_placement(layout):
        before = sim.cnt.copy()
        trace._in_adjust_apply = True
        try:
            result = original_apply(layout)
        finally:
            trace._in_adjust_apply = False
        after = sim.cnt.copy()
        delta = after - before
        if np.any(delta):
            row = {"time_s": float(sim.now), "interval": int(float(sim.now) // INTERVAL_S),
                   "matrix_delta": delta.T.astype(int).tolist(),
                   "changed_node_function_entries": int(np.count_nonzero(delta)),
                   "replica_count_l1": int(np.abs(delta).sum())}
            trace.layout_changes.append(row)
            trace.task_event("replica_layout_change", request_id=-1, task=-1,
                             function=None, node=None,
                             **{k: v for k, v in row.items() if k != "time_s"})
        return result
    sim.apply_placement = apply_placement

    return stack


def run_cell(app, seed, mode):
    sc, sampler, initial = scenario(app, seed)
    arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    sim, _ = frozen_live.build(sc, initial, seed, arm="frozen7", warmup=60.,
                               duration=960., exec_sampler=sampler,
                               drain_factor=600. / 960.)
    sim.track_res = True
    router = GraphSetF7Router.from_checkpoint(sc, CHECKPOINT, ranking="latency")
    sim.dispatcher = router.roots
    from types import MethodType
    sim._late_bind = MethodType(
        lambda self, req, wf, task, source: router.late_bind(self, req, wf, task, source), sim)

    directory = OUT / app / f"s{seed}"
    directory.mkdir(parents=True, exist_ok=True)
    result_path = directory / f"{mode}.json"
    if result_path.exists():
        raise RuntimeError(f"refusing to overwrite existing result: {result_path}")
    trace = None
    patcher = None
    if mode == "instrumented":
        trace = Trace(sim, router, directory, app, seed)
        router.on_decision = trace.on_decision
        patcher = instrument(sim, trace)
    os.environ["DFPS_HEARTBEAT"] = str(directory / f"{mode}.heartbeat.log")
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    started = time.perf_counter()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError("interval trace cell exceeded 30-minute limit")))
    signal.alarm(1800)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
        if patcher is not None:
            patcher.close()
    sim.check_invariants()
    if trace is not None:
        trace.finish()
    result = {"app": app, "seed": int(seed), "mode": mode,
              "arrival_hash": arrival_hash,
              "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest(),
              "event_hash": raw.get("event_hash"),
              "metrics": {key: raw.get(key) for key in (
                  "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                  "p50_makespan", "p99_makespan", "n_moved", "cold_starts",
                  "same_host_mb", "cross_host_mb", "mb_relocated", "state_mb")},
              "f7_adjustments": {key: raw.get(key) for key in (
                  "n_adjust", "n_noop_adjust", "n_placements_applied")},
              "router": router.stats(), "sim_end_t": float(sim.now),
              "wall_s": time.perf_counter() - started}
    if result["metrics"]["n_unfinished"] or result["metrics"]["n_completed"] != result["metrics"]["n_arrived"]:
        raise RuntimeError(f"incomplete cell: {app}/s{seed}/{mode}")
    atomic(result_path, result)
    return result


def assert_exact(reference, observed):
    for key in ("arrival_hash", "initial_layout_hash", "event_hash", "metrics", "f7_adjustments"):
        if reference[key] != observed[key]:
            raise RuntimeError(f"instrumentation changed {key}: {reference['app']}/s{reference['seed']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--cell", nargs=2, metavar=("APP", "SEED"))
    args = parser.parse_args()
    if args.all == bool(args.cell):
        parser.error("choose exactly one of --all or --cell")
    validate_training_only()
    if not CHECKPOINT.is_file():
        raise FileNotFoundError(CHECKPOINT)
    OUT.mkdir(parents=True, exist_ok=True)
    cells = [(app, seed) for seed in SEEDS for app in APPS] if args.all else [(args.cell[0], int(args.cell[1]))]
    for app, seed in cells:
        if app not in APPS or seed not in SEEDS:
            raise ValueError("cell is outside training-only registration")
        directory = OUT / app / f"s{seed}"
        directory.mkdir(parents=True, exist_ok=True)
        reference_path = directory / "reference.json"
        if not reference_path.exists():
            reference = run_cell(app, seed, "reference")
        else:
            reference = json.loads(reference_path.read_text())
        observed = run_cell(app, seed, "instrumented")
        assert_exact(reference, observed)
        print(json.dumps({"cell": f"{app}.s{seed}", "matched": True,
                          "event_hash": reference["event_hash"],
                          "mean": reference["metrics"]["avg_makespan"],
                          "p99": reference["metrics"]["p99_makespan"],
                          "moved": reference["metrics"]["n_moved"]}), flush=True)


if __name__ == "__main__":
    main()
