"""Replay selected consumed branches with read-only congestion observations."""
import argparse
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from unittest.mock import patch

import numpy as np

from testbed.diag import matched_structural_replay as study
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_near_boundary as near
from testbed.diag.mover_history import MoverHistory

OUT = study.source.BASE / "congestion-branch-trace-v1"
# Include F7 to distinguish baseline behavior from the two alternatives.
CHOICES = {8: (0, 2, 3), 14: (0, 3, 2), 15: (0, 2, 1)}


class Trace:
    def __init__(self, sim, decision_time=192., bin_s=5.):
        self.sim, self.t0, self.bin = sim, decision_time, bin_s
        self.samples, self.events = [], []
        self.next = decision_time
        self.end = decision_time + 60

    def sample(self, t):
        s = self.sim
        while self.next <= min(t, self.end):
            busy = np.array([[sum(i.state == 2 for i in v) for v in row] for row in s.inst])
            counts = np.array([[len(v) for v in row] for row in s.inst])
            queues = [[len(q) for q in row] for row in s.queue]
            self.samples.append(dict(t=self.next-self.t0, queues=queues,
                                     busy=busy.tolist(), replicas=counts.tolist()))
            self.next += self.bin

    def event(self, kind, **fields):
        t = float(self.sim.now)
        if self.t0 <= t <= self.end or kind == "layout" and t >= self.t0:
            self.events.append(dict(t=t-self.t0, kind=kind, **fields))

    def install(self):
        s = self.sim
        res, start, move = s._res_step, s._start, s.relocate
        bind, place, enqueue = s._late_bind, s.apply_placement, s._enqueue

        def res_step(t):
            self.sample(t)
            return res(t)

        def task_start(ins, run):
            if self.t0 <= s.now <= self.end:
                self.event("start", request=int(run.req.id), task=int(run.task), function=int(run.f),
                           node=int(ins.node), wait=float(s.now-run.t_enq),
                           since_first=float(s.now-run.t_first))
            return start(ins, run)

        def relocate(run, node):
            self.event("move", request=int(run.req.id), task=int(run.task), function=int(run.f),
                       source=int(run.node), destination=int(node))
            return move(run, node)

        def late(req, wf, task, node):
            children = list(wf.children[task])
            before = [int(req.plan[c]) for c in children]
            result = bind(req, wf, task, node)
            for c, old_node in zip(children, before):
                if old_node != req.plan[c]:
                    self.event("redirect", request=int(req.id), task=int(c), function=int(wf.ft[c]),
                               source=old_node, destination=int(req.plan[c]))
            return result

        def placement(x):
            self.event("layout", target=np.asarray(x).tolist(), live=s.cnt.T.tolist())
            return place(x)

        def enq(run, node):
            self.event("enqueue", request=int(run.req.id), task=int(run.task),
                       function=int(run.f), node=int(node))
            return enqueue(run, node)

        s._res_step, s._start, s.relocate = res_step, task_start, relocate
        s._late_bind, s.apply_placement, s._enqueue = late, placement, enq


def reserve():
    if OUT.exists():
        raise FileExistsError(OUT)
    reg = study.verify()
    states = [s for s in reg["states"] if s["window"]["row"] in CHOICES]
    paths = ["testbed/diag/congestion_branch_trace.py", "testbed/diag/matched_structural_replay.py"]
    study.source.save(OUT/"registration.json", dict(
        states=states, choices=CHOICES, code={p:study.source.sha(study.source.ROOT/p) for p in paths},
        source_hash=study.source.sha(study.OUT/"registration.json"),
        protocol="Exploratory reused MapReduce states. F7 and selected win/catastrophe; 5 s samples for 60 s, "
                 "events and later layouts. Match saved hashes, P99 and F7 event hash. No training."))


def verify():
    reg = study.source.read(OUT/"registration-amended.json")
    study.verify()
    assert reg["source_hash"] == study.source.sha(study.OUT/"registration.json")
    for p,h in reg["code"].items():
        assert study.source.sha(study.source.ROOT/p) == h
    return reg


def run(state):
    w = state["window"]
    seed, row = w["seed"], w["row"]
    bank = study.source.read(study.source.SOURCE/f"banks/s{seed}.json")["bank"]
    references = study.source.read(study.OUT/f"s{seed}.json")["records"]
    original_init = old.init_sim
    original_observe = old.observed_state
    trace = None

    def init(*args, **kwargs):
        nonlocal trace
        sim, adj = original_init(*args, **kwargs)
        history = MoverHistory()
        history.attach(sim, adj)
        sim._matched_history = history
        trace = Trace(sim, float(bank["observation"]["time"]))
        trace.install()
        return sim, adj

    def observe(sim, *args, **kwargs):
        result = original_observe(sim, *args, **kwargs)
        result["mover_history"] = sim._matched_history.snapshot(sim)
        return result

    for i in CHOICES[row]:
        path = OUT/f"row{row}-c{i}.json"
        if path.exists():
            continue
        with patch.object(old, "init_sim", init), patch.object(old, "observed_state", observe):
            result = near.replay_candidate("660.map-reduce", seed, w["demand"], w["decision"],
                                           bank, state["layouts"][i], i)
        ref = references[i]
        assert result["hashes"] == ref["hashes"]
        assert result["p99_s"] == ref["p99_s"]
        assert result["metrics"]["event_hash"] == ref["metrics"]["event_hash"]
        study.source.save(path, dict(row=row, candidate=i, p99_s=result["p99_s"],
                                   hashes=result["hashes"], samples=trace.samples, events=trace.events))
        print(f"row {row} candidate {i} verified", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("reserve", "run"))
    args = p.parse_args()
    if args.stage == "reserve":
        reserve()
    else:
        states = verify()["states"]
        with ProcessPoolExecutor(max_workers=3) as pool:
            for f in as_completed([pool.submit(run, s) for s in states]):
                f.result()


if __name__ == "__main__":
    main()
