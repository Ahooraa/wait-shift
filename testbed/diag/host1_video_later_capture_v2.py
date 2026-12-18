"""Capture every scheduled F7 placement callback and audit HOST-1 Video exchanges."""
import hashlib
import json
import sys
from collections import defaultdict, deque
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from testbed.diag import host1_outcome_labels as replay
from testbed.diag.host1_routing_aware_v2 import build_bank, validate_candidate

OUT = ROOT / "results/host-network/host1-video-later-capture-v2"
SEEDS = (474, 475, 476, 477, 478, 479)
LEVELS = ("medium", "high")
THRESHOLD_MB = 1.0
THRESHOLD_SHARE = 0.10
FREEZE = OUT / "implementation-freeze.json"
RESERVATION = OUT / "trace-reservation.json"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_freeze():
    freeze = json.loads(FREEZE.read_text(encoding="utf-8"))
    body = {k: v for k, v in freeze.items() if k != "freeze_sha256"}
    digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if freeze.get("freeze_sha256") != digest:
        raise ValueError("Implementation-freeze record checksum is invalid")
    changed = [name for name, expected in freeze["files"].items()
               if sha(ROOT / name) != expected]
    if changed:
        raise ValueError(f"Frozen implementation files changed: {changed}")
    reservation = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if reservation.get("selected_seeds") != list(SEEDS):
        raise ValueError("Fresh trace reservation does not match the runner")
    if reservation.get("implementation_sha256") != sha(FREEZE):
        raise ValueError("Reservation/freeze-record checksum mismatch")
    if reservation.get("implementation_status") != "frozen":
        raise ValueError("Implementation was not frozen before outcomes")
    return freeze["freeze_sha256"]


def one(seed, level, instrument):
    sim, adjuster = replay.init_sim("650.vid", seed, level)
    records, handoffs, completed_ids = [], [], []
    observer = {"scheduled_state_events": 0, "delivered_state_events": 0,
                "unmatched_state_events": 0, "unmatched_stt_calls": 0}
    if instrument:
        scheduled = defaultdict(deque)
        pending_stt = []
        original_stt, original_at = Sim._stt, Sim._at
        original_done, original_state = Sim._ev_done, Sim._ev_state

        def stt(s, size, src, dst):
            delay = original_stt(s, size, src, dst)
            if s is sim:
                pending_stt.append((int(src), int(dst), float(size)))
            return delay

        def done(s, ins, token, c):
            run = ins.run
            if s is sim and run is not None:
                s.__dict__["_later_parent_task"] = int(run.task)
                if run.req.left == 1 and s.in_window(run.req.t_arr):
                    completed_ids.append(int(run.req.id))
            try:
                return original_done(s, ins, token, c)
            finally:
                s.__dict__.pop("_later_parent_task", None)

        def at(s, t, kind, a=None, b=None, c=None):
            if s is sim:
                if kind == "state" and a is not None and b is not None:
                    observer["scheduled_state_events"] += 1
                    if not pending_stt:
                        observer["unmatched_state_events"] += 1
                    else:
                        src, dst, size = pending_stt.pop()
                        wf, child = a.wf, int(b)
                        parents = [int(x) for x in wf.parents[child]]
                        parent = s.__dict__.get("_later_parent_task")
                        if parent not in parents or (parent is not None and int(a.plan[parent]) != src):
                            possible = [x for x in parents if int(a.plan[x]) == src]
                            parent = possible[0] if len(possible) == 1 else None
                        key = (int(a.id), child, float(t))
                        scheduled[key].append({
                            "source_node": src, "destination_node": dst, "mb": size,
                            "producer_task": None if parent is None else int(parent),
                        })
                elif pending_stt:
                    observer["unmatched_stt_calls"] += len(pending_stt)
                    pending_stt.clear()
            return original_at(s, t, kind, a, b, c)

        def state(s, r, task, c):
            if s is sim:
                key = (int(r.id), int(task), float(s.now))
                queue = scheduled.get(key)
                if queue:
                    move = queue.popleft()
                    if not queue:
                        scheduled.pop(key, None)
                    observer["delivered_state_events"] += 1
                    parent = move["producer_task"]
                    if parent is None:
                        possible = [int(x) for x in r.wf.parents[int(task)]
                                    if int(r.plan[int(x)]) == move["source_node"]]
                        parent = possible[0] if len(possible) == 1 else None
                    pf = None if parent is None else int(r.wf.ft[parent])
                    cf = int(r.wf.ft[int(task)])
                    handoffs.append({
                        "time": float(s.now), "producer_function": pf,
                        "consumer_function": cf, "pf": pf, "cf": cf,
                        "source_host": int(s.net.hosts[move["source_node"]]),
                        "destination_host": int(s.net.hosts[move["destination_node"]]),
                        "mb": float(move["mb"]), "request_id": int(r.id),
                        "source_node": int(move["source_node"]),
                        "destination_node": int(move["destination_node"]),
                        "event_observed": "state_arrival",
                    })
                else:
                    observer["unmatched_state_events"] += 1
            return original_state(s, r, task, c)

        def record(s, current, target, wf_rate, fn_rate, actions):
            bank = {"observation": replay.observed_state(s, current, target, wf_rate, fn_rate),
                    "current": current.tolist(), "target": target.tolist(),
                    "routing_history_60s": [r for r in handoffs if s.now - 60.0 <= r["time"] <= s.now],
                    "routing_history_cutoff": {"start": max(0.0, s.now - 60), "end": s.now,
                                                "available_seconds": min(60.0, s.now),
                                                "all_before_decision": True,
                                                "time_semantics": "actual state-delivery time"},
                    "candidate_slots": [], "candidates": []}
            build_bank(bank)
            bank["decision_number"] = len(records) + 1
            bank["event_hash"] = s._hash.hexdigest()
            bank["f7_proposal_counts"] = np.asarray(target).sum(axis=0).tolist()
            records.append(bank)

        adjuster.placement_recorder = record
        with patch.object(Sim, "_stt", stt), patch.object(Sim, "_at", at), \
                patch.object(Sim, "_ev_done", done), patch.object(Sim, "_ev_state", state):
            result = sim.run()
        observer["pending_state_events"] = sum(len(q) for q in scheduled.values())
        observer["unmatched_stt_calls"] += len(pending_stt)
    else:
        original_done = Sim._ev_done
        def done(s, ins, token, c):
            run = ins.run
            if s is sim and run is not None and run.req.left == 1 and s.in_window(run.req.t_arr):
                completed_ids.append(int(run.req.id))
            return original_done(s, ins, token, c)
        with patch.object(Sim, "_ev_done", done):
            result = sim.run()
    completed_ids.sort()
    summary = {"seed": seed, "demand": level, "event_hash": result.get("event_hash", sim._hash.hexdigest()),
               "arrival_hash": replay.digest_arrivals(sim), "metrics": result.get("metrics", result),
               "resources": result.get("resources", {}), "n_handoffs": len(handoffs),
               "completed_request_ids_count": len(completed_ids),
               "completed_request_ids_sha256": hashlib.sha256(json.dumps(completed_ids, separators=(",", ":")).encode()).hexdigest(),
               "observer": observer}
    return summary, records, handoffs

def audit(seed, level):
    freeze_sha = verify_freeze()
    if seed not in SEEDS or level not in LEVELS:
        raise ValueError(f"Unregistered cell: {seed}/{level}")
    out = OUT / f"650.vid.s{seed}.{level}.json"
    if out.exists():
        saved = json.loads(out.read_text(encoding="utf-8"))
        if (saved.get("study") != "HOST-1 Video later scheduled capture v2"
                or saved.get("freeze_sha256") != sha(FREEZE)):
            raise ValueError(f"Existing output belongs to a different study/freeze: {out}")
        return {"seed": seed, "demand": level, "status": "already_complete", "file": str(out)}
    base, _, _ = one(seed, level, False)
    observed, records, handoffs = one(seed, level, True)
    checks = {"event_hash": base["event_hash"] == observed["event_hash"],
              "arrivals": base["arrival_hash"] == observed["arrival_hash"],
              "p99": base["metrics"].get("p99_makespan") == observed["metrics"].get("p99_makespan"),
              "completed": base["metrics"].get("n_completed") == observed["metrics"].get("n_completed"),
              "completed_request_ids": base["completed_request_ids_sha256"] == observed["completed_request_ids_sha256"],
              "request_id_counts_match_metrics": (
                  base["completed_request_ids_count"] == base["metrics"].get("n_completed")
                  and observed["completed_request_ids_count"] == observed["metrics"].get("n_completed")),
              "cross_host_mb": base["resources"].get("cross_host_mb") == observed["resources"].get("cross_host_mb"),
              "handoff_observer": observed["observer"].get("unmatched_state_events", 0) == 0,
              "scheduled_handoffs": observed["observer"].get("scheduled_state_events", 0)
                                    == observed["observer"].get("delivered_state_events", 0)
                                    + observed["observer"].get("pending_state_events", 0)}
    if not all(checks.values()):
        raise ValueError(f"F7 observer parity failed {seed}/{level}: {checks}; observer={observed['observer']}")
    for i, row in enumerate(records):
        start, end = row["routing_history_cutoff"]["start"], row["routing_history_cutoff"]["end"]
        row["following_interval"] = [x for x in handoffs if end < x["time"] <= min(end + 60.0, records[i + 1]["observation"]["time"] if i + 1 < len(records) else end + 60.0)]
        flows = defaultdict(float)
        total_cross = sum(x["mb"] for x in row["routing_history_60s"] if x["source_host"] != x["destination_host"])
        for x in row["routing_history_60s"]:
            if x["pf"] is not None and x["source_host"] != x["destination_host"]:
                flows[(x["pf"], x["cf"], x["source_host"], x["destination_host"])] += x["mb"]
        row["qualifying_paths"] = [{"pair": list(k), "mb": v,
                                    "share": v / total_cross if total_cross else 0.0}
                                   for k, v in sorted(flows.items())
                                   if v >= THRESHOLD_MB and total_cross > 0
                                   and v >= THRESHOLD_SHARE * total_cross]
        routed = next((x for x in row["candidate_slots"] if x["slot"] == "routed_cross_host_pair_exchange"), None)
        routed_pair = None if routed is None else routed.get("detail", {}).get("ranked_pair")
        row["targeted_qualifying_exchange"] = any(x["pair"] == routed_pair for x in row["qualifying_paths"])
        row["handoffs_following"] = row.pop("following_interval")
        row["checks"] = checks
    out.parent.mkdir(parents=True, exist_ok=True)
    payload = {"study": "HOST-1 Video later scheduled capture v2", "cell": f"650.vid.s{seed}.{level}",
               "freeze_sha256": sha(FREEZE), "baseline": base, "instrumented": observed,
               "callbacks": records, "handoffs": handoffs}
    out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return {"seed": seed, "demand": level, "callbacks": len(records), "checks": checks,
            "observer": observed["observer"], "file": str(out)}


if __name__ == "__main__":
    import argparse
    p=argparse.ArgumentParser();p.add_argument("--all",action="store_true");p.add_argument("--seed",type=int);p.add_argument("--level",choices=LEVELS);a=p.parse_args()
    jobs=[(s,l) for s in SEEDS for l in LEVELS] if a.all else [(a.seed,a.level)]
    for seed,level in jobs: print(json.dumps(audit(seed,level)),flush=True)
