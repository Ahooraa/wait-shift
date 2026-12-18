"""All-keep mechanism check on two consumed MapReduce training traces."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import signal

from testbed.diag import f7_accepted_conversion_replay as replay


class AllKeepRecorder(replay.AcceptedRecorder):
    def __call__(self, sim, node, function, run, policy_state, scored):
        before = len(self.accepted)
        choice, forced = super().__call__(sim, node, function, run, policy_state, scored)
        if len(self.accepted) > before:
            return [], False
        return choice, forced


def run(seed):
    if seed not in (2211, 2202):
        raise ValueError("only the two registered consumed training traces")
    out = replay.OUT / f"s{seed}.all-keep.json"
    if out.exists():
        raise FileExistsError(out)
    with gzip.open(replay.SOURCE / f"{replay.APP}.s{seed}.f7.json.gz", "rt") as stream:
        f7 = json.load(stream)
    original = replay.AcceptedRecorder
    try:
        replay.AcceptedRecorder = AllKeepRecorder
        kept, would_accept = replay.run_with_accepted(seed)
    finally:
        replay.AcceptedRecorder = original
    keys = ("event_hash", "n_arrived", "n_completed", "n_unfinished",
            "avg_makespan", "p50_makespan", "p99_makespan")
    parity = {key: f7["result"]["metrics"][key] == kept["result"]["metrics"][key]
              for key in keys}
    scenario_keys = ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash")
    for key in scenario_keys:
        parity[key] = f7["result"]["scenario"][key] == kept["result"]["scenario"][key]
    parity["service_draw_hash"] = f7["result"]["service_draw_hash"] == kept["result"]["service_draw_hash"]
    parity["completed_request_ids"] = ({int(r[0]) for r in f7["request_log"]}
                                       == {int(r[0]) for r in kept["request_log"]})
    payload = {"seed": seed, "parity": parity,
               "all_exact": all(parity.values()),
               "would_accept_count": len(would_accept),
               "actual_swap_count": len(kept["result"]["donor_policy"]["successful_swaps"]),
               "f7_metrics": {key: f7["result"]["metrics"][key] for key in keys},
               "all_keep_metrics": {key: kept["result"]["metrics"][key] for key in keys}}
    if payload["actual_swap_count"]:
        raise RuntimeError("all-keep control still converted a replica")
    out.write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps({"seed": seed, "all_exact": payload["all_exact"],
                      "failed": [key for key, same in parity.items() if not same],
                      "would_accept_count": len(would_accept)}, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("45-minute mechanism check limit")))
    signal.alarm(2700)
    try:
        run(args.seed)
    finally:
        signal.alarm(0)
