"""Attribute complete workflow latency to observed task paths in selected replays."""
import argparse
import gzip
import json
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

from testbed.diag import congestion_branch_trace as trace
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_near_boundary as near
from testbed.diag.mover_history import MoverHistory


def install(s, adj):
    history = MoverHistory()
    history.attach(s, adj)
    s._matched_history = history
    done, start = s._ev_done, s._start
    tasks, rows = {}, []

    def started(ins, run):
        if s.in_window(run.req.t_arr):
            tasks.setdefault(run.req.id, {})[run.task] = dict(
                node=int(ins.node), function=int(run.f), start=float(s.now),
                first=float(run.t_first), moves=int(run.n_moves))
        return start(ins, run)

    def finished(ins, token, extra):
        run = ins.run
        req = run.req if run is not None else None
        if req is not None and req.id in tasks:
            tasks[req.id][run.task]["end"] = float(s.now)
        result = done(ins, token, extra)
        if req is not None and req.t_done is not None and req.id in tasks:
            ts = tasks.pop(req.id)
            # Trace the predecessor whose completion plus observed transfer
            # best accounts for the child's first enqueue time.
            wf = req.wf
            t = max(ts, key=lambda k: ts[k]["end"])
            path = []
            while True:
                v = ts[t]
                parents = list(wf.parents[t])
                p = max(parents, key=lambda k: ts[k]["end"]) if parents else None
                prev = ts[p]["end"] if p is not None else req.t_arr
                path.append(dict(function=v["function"], node=v["node"],
                                 before_start=max(0., v["start"]-prev),
                                 queue_wait=max(0., v["start"]-v["first"]),
                                 execution=v["end"]-v["start"], moves=v["moves"]))
                if p is None:
                    break
                t = p
            rows.append(dict(request=int(req.id), arrival=float(req.t_arr),
                             latency=float(req.t_done-req.t_arr), path=path[::-1]))
        return result

    s._start, s._ev_done = started, finished
    return rows


def run(state):
    w = state["window"]
    row, seed = w["row"], w["seed"]
    src = trace.study.source
    bank = src.read(src.SOURCE/f"banks/s{seed}.json")["bank"]
    refs = src.read(trace.study.OUT/f"s{seed}.json")["records"]
    original_init, original_obs = old.init_sim, old.observed_state
    rows = None

    def init(*args, **kwargs):
        nonlocal rows
        sim, adj = original_init(*args, **kwargs)
        rows = install(sim, adj)
        return sim, adj

    def observe(sim, *args, **kwargs):
        result = original_obs(sim, *args, **kwargs)
        result["mover_history"] = sim._matched_history.snapshot(sim)
        return result

    out = trace.OUT/"critical"
    out.mkdir(exist_ok=True)
    for i in trace.CHOICES[row]:
        path = out/f"row{row}-c{i}.jsonl.gz"
        if path.exists():
            continue
        with patch.object(old, "init_sim", init), patch.object(old, "observed_state", observe):
            result = near.replay_candidate("660.map-reduce", seed, w["demand"], w["decision"],
                                           bank, state["layouts"][i], i)
        assert result["hashes"] == refs[i]["hashes"]
        assert result["p99_s"] == refs[i]["p99_s"]
        assert result["metrics"]["event_hash"] == refs[i]["metrics"]["event_hash"]
        assert len(rows) == result["metrics"]["n_completed"]
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt") as f:
            for record in rows:
                f.write(json.dumps(record, separators=(",", ":"))+"\n")
        tmp.replace(path)
        print(f"row {row} candidate {i} critical paths verified", flush=True)


def main():
    states = trace.verify()["states"]
    with ProcessPoolExecutor(max_workers=3) as pool:
        list(pool.map(run, states))


if __name__ == "__main__":
    main()
