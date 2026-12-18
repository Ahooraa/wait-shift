"""Record F6 placement demonstrations on training-only simulator seeds."""
import argparse
import gzip
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dfps.solution import BUSY, COLD
from testbed.livesim import LiveLink
from testbed.sim_sweep import one


def teacher_steps(current, actions, weights, capacity):
    """Yield each label and mask. The prefix layout is a view valid until the next step."""
    layout = np.asarray(current, dtype=int).copy()
    weights, capacity = np.asarray(weights, dtype=float), np.asarray(capacity, dtype=float)
    free = capacity - layout @ weights
    if (layout < 0).any() or (free < -1e-9).any():
        raise ValueError("Invalid initial PL-5 layout")
    for delta, f, node in actions:
        if delta == 1:
            mask = free >= weights[f] - 1e-9
        elif delta == -1:
            mask = layout[:, f] > 0
        else:
            raise ValueError("Unknown PL-5 action")
        if not mask[node]:
            raise ValueError("Invalid recorded PL-5 action")
        yield delta, f, node, layout, mask
        layout[node, f] += delta
        free[node] -= delta * weights[f]
    return layout


def validate_actions(current, target, actions, weights, capacity):
    """Check every teacher action and reconstruct its final proposal."""
    steps = teacher_steps(current, actions, weights, capacity)
    try:
        while True:
            next(steps)
    except StopIteration as finished:
        if not np.array_equal(finished.value, target):
            raise ValueError("PL-5 actions do not reproduce the proposal")


def snapshot(sim, current, target, workflow_rates, function_rates):
    """Build the same observable features for training and live selection."""
    sc, net = sim.sc, sim.sc.network
    queue = [[len(q) for q in row] for row in sim.queue]
    containers = []
    for row in sim.inst:
        tokens = []
        for instances in row:
            for ins in instances:
                until = ins.busy_until if ins.state == BUSY else ins.warm_at if ins.state == COLD else sim.now
                tokens.append([ins.f, ins.state, max(0.0, until - sim.now), ins.swap_to])
        containers.append(tokens)

    return {
        "time": sim.now,
        "node_to_machine": list(LiveLink.blocks(sim.N, range(4)).values()),
        "network": {"hops": net.h.tolist(), "bandwidth_mb_s": net.bw, "propagation_s": net.epd},
        "workflows": [
            {"functions": list(w.ft), "edges": [[u, v, size] for (u, v), size in w.ss.items()],
             "input_mb": w.input_size, "rate": float(rate)}
            for w, rate in zip(sc.workflows, workflow_rates)
        ],
        "functions": [[f.exec_time, f.cold_start, float(weight), float(rate)]
                      for f, weight, rate in zip(sc.functions, sc.fw, function_rates)],
        "capacity": sc.ecc.tolist(),
        "current_layout": current.tolist(),
        "queues": queue,
        "containers": containers,
        "target_counts": target.sum(axis=0).tolist(),
        "target_layout": target.tolist(),
    }


class Recorder:
    def __init__(self, stream, score=None):
        self.stream = stream
        self.score = score

    def __call__(self, sim, current, target, workflow_rates, function_rates, actions):
        validate_actions(current, target, actions, sim.sc.fw, sim.sc.ecc)
        record = snapshot(sim, current, target, workflow_rates, function_rates)
        record["actions"] = actions
        if self.score is not None:
            record["rollouts"] = self.score(sim, target)
        self.stream.write(json.dumps(record, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--rho", type=float, default=0.5)
    parser.add_argument("--nodes", type=int, choices=(10, 20, 40), default=10)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="Compare event hashes with recording disabled")
    args = parser.parse_args()
    if not 101 <= args.seed <= 400:
        parser.error("Recording uses training-pool seeds 101–400")
    job = ("frozen6", args.app, args.seed, args.nodes, "memory", args.rho, None, None)
    args.out.mkdir(parents=True, exist_ok=True)
    stem = f"{args.app}.s{args.seed}.n{args.nodes}.rho{args.rho:g}"
    final = args.out / f"{stem}.jsonl.gz"
    interim = final.with_suffix(".part")
    if final.exists():
        parser.error(f"Dataset already exists at {final}")
    try:
        with gzip.open(interim, "wt") as stream:
            result = one(job, placement_recorder=Recorder(stream))
        if args.check:
            baseline = one(job)
            if result["event_hash"] != baseline["event_hash"]:
                raise RuntimeError("Recording changed the F6 event hash")
        (args.out / f"{stem}.summary.json").write_text(json.dumps(result, indent=2))
        interim.replace(final)
    finally:
        interim.unlink(missing_ok=True)
    print(f"{final}  {result['event_hash']}  recording check={args.check}")


if __name__ == "__main__":
    main()
