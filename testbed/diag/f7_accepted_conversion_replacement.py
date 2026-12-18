"""Post-hoc timing of replacement conversions for two registered pilot decisions."""
from __future__ import annotations

import argparse
import json
import signal

from testbed.diag import conversion_replay_checks as checks
from testbed.diag import f7_accepted_conversion_replay as replay
from testbed.diag import f7_conversion_replication as study

PILOTS = {(2211, 2397), (2202, 3155)}


def run(seed, ordinal):
    if (seed, ordinal) not in PILOTS:
        raise ValueError("only the two registered pilot decisions")
    output = replay.OUT / f"s{seed}.o{ordinal}.replacement.json"
    if output.exists():
        raise FileExistsError(output)
    meta = json.loads((replay.OUT / f"s{seed}.accepted.json").read_text())
    decision = next(x for x in meta["accepted"] if x["ordinal"] == ordinal)
    capture = replay.load_capture(seed)
    keep, _ = replay.run_with_accepted(seed, decision, "keep")
    checks.check_replay(study.comparable(capture, decision),
                        study.comparable(keep, keep["replayed_decision"], forced=True))
    t = decision["time_s"]
    original = capture["result"]["donor_policy"]["successful_swaps"]
    later = [s for s in keep["result"]["donor_policy"]["successful_swaps"]
             if s["time_s"] >= t - 1e-8]
    same = next((s for s in later if s["node"] == decision["node"]
                 and s["donor_function"] == decision["donor_function"]
                 and s["target_function"] == decision["target_function"]), None)
    next_layout = next((s["time_s"] for s in capture["result"]["layout_snapshots"]
                        if s["time_s"] > t+1e-8), None)
    fields = ("time_s", "node", "donor_function", "target_function")
    reduced = lambda s: None if s is None else {k: s[k] for k in fields}
    payload = {"seed": seed, "ordinal": ordinal, "original_conversion": reduced(next(
        s for s in original if abs(s["time_s"]-t)<1e-8 and s["node"]==decision["node"])),
        "next_relayout_s": next_layout,
        "keep_first_later_conversion": reduced(later[0] if later else None),
        "keep_first_same_node_donor_conversion": reduced(same),
        "all_original_conversions_after": [reduced(s) for s in original if s["time_s"] >= t-1e-8],
        "all_keep_conversions_after": [reduced(s) for s in later],
        "conversion_count_native": len(original),
        "conversion_count_keep": len(keep["result"]["donor_policy"]["successful_swaps"]),
        "integrity": "state,prefix,inputs,draws,completed-ids,one-forced-action passed"}
    output.write_text(json.dumps(payload, indent=2) + "\n")
    print(seed, ordinal, "first later", payload["keep_first_later_conversion"],
          "same-node donor", payload["keep_first_same_node_donor_conversion"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--ordinal", type=int, required=True)
    args = parser.parse_args()
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("45-minute replacement check limit")))
    signal.alarm(2700)
    try:
        run(args.seed, args.ordinal)
    finally:
        signal.alarm(0)
