"""Capture every scheduled F7 placement callback and audit HOST-1 Video exchanges."""
import hashlib
import json
import sys
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from testbed.diag import host1_outcome_labels as replay
from testbed.diag.host1_routing_aware_v2 import build_bank, validate_candidate

OUT = ROOT / "results/host-network/host1-video-later-capture"
SEEDS = (468, 469, 470, 471, 472, 473)
LEVELS = ("medium", "high")
THRESHOLD_MB = 1.0
THRESHOLD_SHARE = 0.10


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def one(seed, level, instrument):
    sim, adjuster = replay.init_sim("650.vid", seed, level)
    records, handoffs = [], []
    if instrument:
        active = {"sim": sim}
        original_stt, original_at, original_done = Sim._stt, Sim._at, Sim._ev_done

        def stt(s, size, src, dst):
            delay = original_stt(s, size, src, dst)
            if s is sim:
                s.__dict__["_later_pending_transfer"] = (int(src), int(dst), float(size))
            return delay

        def done(s, ins, token, c):
            run = ins.run
            if s is sim and run is not None:
                s.__dict__["_later_parent_task"] = int(run.task)
            try:
                return original_done(s, ins, token, c)
            finally:
                s.__dict__.pop("_later_parent_task", None)

        def at(s, t, kind, a=None, b=None, c=None):
            if s is sim:
                pending = s.__dict__.pop("_later_pending_transfer", None)
                if kind == "state" and pending is not None and hasattr(a, "wf"):
                    src, dst, size = pending
                    child = int(b)
                    parents = [p for p in a.wf.parents[child] if int(a.plan[p]) == src]
                    parent = s.__dict__.get("_later_parent_task")
                    if parent not in parents:
                        parent = parents[0] if len(parents) == 1 else None
                    handoffs.append({"time": float(s.now), "decision_time": float(s.now),
                                     "producer_function": None if parent is None else int(a.wf.ft[parent]),
                                     "consumer_function": int(a.wf.ft[child]),
                                     "pf": None if parent is None else int(a.wf.ft[parent]),
                                     "cf": int(a.wf.ft[child]), "source_host": int(s.net.hosts[src]),
                                     "destination_host": int(s.net.hosts[dst]), "mb": size,
                                     "request_id": int(a.id), "source_node": src, "destination_node": dst})
            return original_at(s, t, kind, a, b, c)

        def record(s, current, target, wf_rate, fn_rate, actions):
            bank = {"observation": replay.observed_state(s, current, target, wf_rate, fn_rate),
                    "current": current.tolist(), "target": target.tolist(),
                    "routing_history_60s": [r for r in handoffs if s.now - 60.0 <= r["time"] <= s.now],
                    "routing_history_cutoff": {"start": max(0.0, s.now - 60), "end": s.now,
                                                "available_seconds": min(60.0, s.now), "all_before_decision": True},
                    "candidate_slots": [], "candidates": []}
            build_bank(bank)
            bank["decision_number"] = len(records) + 1
            bank["event_hash"] = s._hash.hexdigest()
            bank["f7_proposal_counts"] = np.asarray(target).sum(axis=0).tolist()
            records.append(bank)

        adjuster.placement_recorder = record
        with patch.object(Sim, "_stt", stt), patch.object(Sim, "_at", at), patch.object(Sim, "_ev_done", done):
            result = sim.run()
    else:
        result = sim.run()
    summary = {"seed": seed, "demand": level, "event_hash": result.get("event_hash", sim._hash.hexdigest()),
               "arrival_hash": replay.digest_arrivals(sim), "metrics": result.get("metrics", result),
               "resources": result.get("resources", {}), "n_handoffs": len(handoffs)}
    return summary, records, handoffs


def audit(seed, level):
    base, _, _ = one(seed, level, False)
    observed, records, handoffs = one(seed, level, True)
    checks = {"event_hash": base["event_hash"] == observed["event_hash"],
              "arrivals": base["arrival_hash"] == observed["arrival_hash"],
              "p99": base["metrics"].get("p99_makespan") == observed["metrics"].get("p99_makespan"),
              "completed": base["metrics"].get("n_completed") == observed["metrics"].get("n_completed"),
              "cross_host_mb": base["resources"].get("cross_host_mb") == observed["resources"].get("cross_host_mb")}
    if not all(checks.values()):
        raise ValueError(f"F7 observer parity failed {seed}/{level}: {checks}")
    for i, row in enumerate(records):
        start, end = row["routing_history_cutoff"]["start"], row["routing_history_cutoff"]["end"]
        row["following_interval"] = [x for x in handoffs if end < x["time"] <= min(end + 60.0, records[i + 1]["observation"]["time"] if i + 1 < len(records) else end + 60.0)]
        flows = defaultdict(float)
        total_cross = sum(x["mb"] for x in row["routing_history_60s"] if x["source_host"] != x["destination_host"])
        for x in row["routing_history_60s"]:
            if x["pf"] is not None and x["source_host"] != x["destination_host"]:
                flows[(x["pf"], x["cf"], x["source_host"], x["destination_host"])]+=x["mb"]
            row["qualifying_paths"] = [{"pair":list(k),"mb":v,"share":v/total_cross if total_cross else 0}
                                    for k,v in sorted(flows.items()) if v>=THRESHOLD_MB and v>=THRESHOLD_SHARE*total_cross]
        routed = next((x for x in row["candidate_slots"] if x["slot"] == "routed_cross_host_pair_exchange"), None)
        routed_pair = None if routed is None else routed.get("detail", {}).get("ranked_pair")
        row["targeted_qualifying_exchange"] = any(x["pair"] == routed_pair for x in row["qualifying_paths"])
        row["handoffs_following"] = row.pop("following_interval")
        row["checks"] = checks
    out = OUT / f"650.vid.s{seed}.{level}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"baseline":base,"instrumented":observed,"callbacks":records,"handoffs":handoffs},separators=(",",":")))
    return {"seed":seed,"demand":level,"callbacks":len(records),"checks":checks,"file":str(out)}


if __name__ == "__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--all",action="store_true");p.add_argument("--seed",type=int);p.add_argument("--level",choices=LEVELS);a=p.parse_args()
    jobs=[(s,l) for s in SEEDS for l in LEVELS] if a.all else [(a.seed,a.level)]
    for seed,level in jobs: print(json.dumps(audit(seed,level)),flush=True)
