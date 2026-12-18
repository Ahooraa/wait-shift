"""Trace the frozen router pair with and without periodic request moves."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.projected_router import CompletionTimeRouter, GraphSetBoundedCorrectionScorer
from testbed import frozen_live
from testbed.diag.completion_time_router_scenario import digest_arrivals, scenario
from testbed.diag.evaluate_completion_time_router import atomic
from testbed.diag.freeze_completion_time_router import BASE, sha

OUT = ROOT / "results/host-network/completion-time-router-v2/training/diagnostic-1307"
CELLS = {"690.ml": 1307, "660.map-reduce": 1307}
BIN_S = 4
METRICS = ("avg_makespan", "p99_makespan", "n_arrived", "n_completed",
           "n_unfinished", "n_moved", "n_rerouted", "cross_host_mb",
           "mb_relocated", "event_hash")


class Trace:
    def __init__(self, sim, events):
        self.sim = sim
        self.events = events
        self.windows = defaultdict(lambda: {
            "routes": Counter(), "queue_peak": {}, "moves": Counter(),
            "layouts": 0,
        })
        self.first_routes = []
        self.first_override = None
        self.move_counts = Counter()
        self.visited = {}
        self.returns = 0
        self.ticks = []
        self.cause = "periodic"

    @property
    def window(self):
        return self.windows[int(self.sim.now // BIN_S)]

    def route(self, row):
        key = f'{row["kind"]}:{row["function"]}:{row["chosen_node"]}'
        self.window["routes"][key] += 1
        if len(self.first_routes) < 2048:
            self.first_routes.append(row)
        if self.first_override is None and row["chosen_node"] != row["completion_node"]:
            self.first_override = row

    def queue(self, node, function):
        peak = self.window["queue_peak"]
        key = f"{function}:{node}"
        peak[key] = max(peak.get(key, 0), len(self.sim.queue[node][function]))

    def observe(self):
        sim = self.sim
        enqueue, relocate = sim._enqueue, sim.relocate
        adjust, place, reroute = sim._ev_adjust, sim.apply_placement, sim._reroute

        def tracked_enqueue(run, node):
            result = enqueue(run, node)
            self.queue(node, run.f)
            return result

        def tracked_relocate(run, destination):
            key = (int(run.req.id), int(run.task))
            source = int(run.node)
            before = run.n_moves
            result = relocate(run, destination)
            if run.n_moves == before:
                return result
            self.window["moves"][self.cause] += 1
            self.move_counts[key] += 1
            visited = self.visited.setdefault(key, {source})
            returned = int(destination) in visited
            self.returns += returned
            visited.add(int(destination))
            row = (float(sim.now), *key, int(run.f), source, int(destination),
                   self.cause, int(run.n_moves), returned)
            self.events.write(json.dumps(row, separators=(",", ":")) + "\n")
            return result

        def tracked_reroute(run):
            previous, self.cause = self.cause, "orphan"
            try:
                return reroute(run)
            finally:
                self.cause = previous

        def tracked_place(layout):
            before = sim.cnt.copy()
            result = place(layout)
            if (before != sim.cnt).any():
                self.window["layouts"] += 1
            return result

        def tracked_adjust(*args):
            def queues():
                return [[len(q) for q in node] for node in sim.queue]

            row = {"time_s": float(sim.now), "queue_before": queues()}
            before = sim.n_moved
            result = adjust(*args)
            row.update(queue_after=queues(), relocations=int(sim.n_moved - before))
            self.ticks.append(row)
            return result

        sim._enqueue, sim.relocate = tracked_enqueue, tracked_relocate
        sim._reroute, sim.apply_placement = tracked_reroute, tracked_place
        sim._ev_adjust = tracked_adjust

    def summary(self):
        return {
            "bin_width_s": BIN_S, "windows": dict(self.windows),
            "ticks": self.ticks, "first_routes": self.first_routes,
            "first_override": self.first_override,
            "move_task_histogram": dict(Counter(self.move_counts.values())),
            "return_moves": self.returns,
            "move_event_columns": ["time", "request", "task", "function",
                                   "source", "destination", "cause", "move_count",
                                   "returned_to_visited_node"],
        }


def stop(*_):
    raise TimeoutError("router/mover diagnostic exceeded 30 minutes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", choices=CELLS)
    parser.add_argument("router", choices=("completion-time", "graph-set"))
    parser.add_argument("mover", choices=("on", "off"))
    args = parser.parse_args()
    seed = CELLS[args.app]
    manifest = BASE / "training-seed-reservation.json"
    reservation = json.loads(manifest.read_text())
    checkpoint = OUT.parent / "final-checkpoint.pt"
    metadata = OUT.parent / "final-checkpoint-metadata.json"
    meta = json.loads(metadata.read_text())
    if (reservation.get("only_training") is not True
            or seed not in reservation["seeds"]
            or sha(checkpoint) != meta["checkpoint_sha256"]
            or meta.get("evaluation_manifest_opened") is not False):
        raise RuntimeError("training reservation or frozen checkpoint mismatch")

    sc, sampler, initial = scenario(args.app, seed)
    segment = next(row for row in reservation["segments"][str(seed)] if row["app"] == args.app)
    if any(int(sc.meta[field]) != int(segment[field])
           for field in ("trace_row", "trace_offset_min")):
        raise RuntimeError("training trace mismatch")
    sim, adjuster = frozen_live.build(
        sc, initial, seed, arm="frozen7", warmup=60., duration=960.,
        exec_sampler=sampler, drain_factor=600. / 960.)
    if not adjuster.churn.get("rebal") or not adjuster.churn.get("no_inner"):
        raise RuntimeError("unexpected F7 mover path")
    if args.mover == "off":
        adjuster.rebalance_step = lambda sim: None

    OUT.mkdir(parents=True, exist_ok=True)
    name = f"{args.app}.s{seed}.{args.router}.mover-{args.mover}"
    output = OUT / f"{name}.json"
    if output.exists():
        raise FileExistsError(output)
    os.environ["DFPS_HEARTBEAT"] = str(OUT / f"{name}.heartbeat")
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    scorer = GraphSetBoundedCorrectionScorer(sc, checkpoint, metadata) if args.router == "graph-set" else None
    signal.signal(signal.SIGALRM, stop)
    signal.alarm(1800)
    events_path = OUT / f"{name}.moves.jsonl.gz"
    try:
        with gzip.open(events_path.with_suffix(".gz.partial"), "wt", compresslevel=1) as events:
            trace = Trace(sim, events)
            trace.observe()
            router = CompletionTimeRouter(learned_scorer=scorer, on_decision=trace.route)
            original_started = router.task_started
            trace.task_start = None
            def task_started(target_sim, ins, run):
                if trace.first_override is not None and (
                    int(run.req.id), int(run.task)
                ) == (int(trace.first_override["request"]), int(trace.first_override["task"])):
                    trace.task_start = {"time_s": float(target_sim.now),
                                        "node": int(run.node),
                                        "first_enqueue_s": run.t_first,
                                        "last_enqueue_s": run.t_enq,
                                        "moves": int(run.n_moves)}
                return original_started(target_sim, ins, run)
            router.task_started = task_started
            sim.dispatcher, sim.router_policy = router.roots, router
            sim.track_res = True
            raw = sim.run()
    finally:
        signal.alarm(0)

    sim.check_invariants()
    stats = router.stats()
    if (raw["n_unfinished"] or raw["n_arrived"] != raw["n_completed"]
            or stats["no_destination"]):
        raise RuntimeError("run has incomplete requests or infeasible routes")
    observed = trace.summary()
    observed["first_override_task_start"] = trace.task_start
    if (sum(count * tasks for count, tasks in observed["move_task_histogram"].items())
            != raw["n_moved"]):
        raise RuntimeError("relocation trace differs from simulator move count")
    if args.mover == "off" and any(w["moves"]["periodic"] for w in trace.windows.values()):
        raise RuntimeError("periodic moves observed in mover-off arm")
    events_path.with_suffix(".gz.partial").replace(events_path)
    atomic(output, {
        "app": args.app, "seed": seed, "router": args.router, "mover": args.mover,
        "arrival_hash": digest_arrivals(sc),
        "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest(),
        "checkpoint_sha256": sha(checkpoint),
        "training_only": True, "evaluation_manifest_opened": False,
        "metrics": {key: raw[key] if key in raw else raw["resources"][key] for key in METRICS},
        "trace": observed,
        "decisions": stats["decisions"],
    })
    print(f"Finished {name}", flush=True)


if __name__ == "__main__":
    main()
