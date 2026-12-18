"""Fixed timing/node group ablations on two consumed MapReduce traces."""
from __future__ import annotations

import argparse
import gzip
import json
import signal

from testbed.diag import f7_accepted_conversion_replay as replay

MODES = {
    "early": lambda t, k: 60 <= t < 300,
    "middle": lambda t, k: 300 <= t < 600,
    "late": lambda t, k: 600 <= t < 960,
    "nodes17": lambda t, k: k in (1, 7),
    "othernodes": lambda t, k: k not in (1, 7),
}


class FilteredRecorder(replay.AcceptedRecorder):
    mode = None

    def __call__(self, sim, node, function, run, policy_state, scored):
        before = len(self.accepted)
        choice, forced = super().__call__(sim, node, function, run, policy_state, scored)
        if len(self.accepted) > before and not MODES[self.mode](float(sim.now), int(node)):
            return [], False
        return choice, forced


def run(seed, mode):
    if seed not in (2211, 2202) or mode not in MODES:
        raise ValueError("unregistered group arm")
    out = replay.OUT / f"s{seed}.group-{mode}.json"
    if out.exists():
        raise FileExistsError(out)
    with gzip.open(replay.SOURCE / f"{replay.APP}.s{seed}.f7-node-join-bottleneck.json.gz", "rt") as stream:
        gate = json.load(stream)
    native = replay.AcceptedRecorder
    try:
        FilteredRecorder.mode = mode
        replay.AcceptedRecorder = FilteredRecorder
        value, possible = replay.run_with_accepted(seed)
    finally:
        replay.AcceptedRecorder = native
    sc = value["result"]["scenario"]
    base = gate["result"]["scenario"]
    for key in ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash"):
        if sc.get(key) != base.get(key):
            raise RuntimeError(f"scenario mismatch: {key}")
    if value["result"]["service_draw_hash"] != gate["result"]["service_draw_hash"]:
        raise RuntimeError("keyed service draws differ")
    if {int(r[0]) for r in value["request_log"]} != {int(r[0]) for r in gate["request_log"]}:
        raise RuntimeError("completed request sets differ")
    metrics = value["result"]["metrics"]
    if metrics["n_unfinished"] or metrics["n_completed"] != metrics["n_arrived"]:
        raise RuntimeError("incomplete grouped arm")
    swaps = value["result"]["donor_policy"]["successful_swaps"]
    if any(not MODES[mode](float(s["time_s"]), int(s["node"])) for s in swaps):
        raise RuntimeError("conversion escaped the fixed group rule")
    row = {"seed": seed, "mode": mode, "matches_inputs": True,
           "p99_s": metrics["p99_makespan"], "mean_s": metrics["avg_makespan"],
           "completed": metrics["n_completed"], "moves": metrics["n_moved"],
           "accepted_conversions": len(swaps), "possible_conversions": len(possible),
           "cross_host_mb": value["result"]["resources"].get("cross_host_mb"),
           "function_queue_wait": value["result"]["function_queue_wait"],
           "event_hash": metrics["event_hash"]}
    out.write_text(json.dumps(row, separators=(",", ":")) + "\n")
    print(f"group seed={seed} mode={mode} P99={row['p99_s']:.4f}s conversions={len(swaps)}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--mode", choices=tuple(MODES), required=True)
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("45-minute grouped cell limit")))
    signal.alarm(2700)
    try:
        run(args.seed, args.mode)
    finally:
        signal.alarm(0)
