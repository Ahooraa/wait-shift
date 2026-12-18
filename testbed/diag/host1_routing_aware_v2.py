"""Frozen HOST-1 routing-aware candidate bank and matched replay study (v1)."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import signal
import sys
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from testbed.diag import host1_outcome_labels as replay
from testbed.diag.host1_joint_candidates_v2 import joint_candidate, workflow_pairs
from testbed.diag.host1_joint_retention import check_layout

OUT = ROOT / "results/host-network/host1-routing-aware-locality-v2"
RESERVATION = OUT / "trace-reservation.json"
FREEZE = OUT / "implementation-freeze.json"
APPS = ("650.vid", "660.map-reduce")
SEEDS = tuple(range(462, 468))
LEVELS = ("medium", "high")
SLOT_NAMES = (
    "node_overlap", "host_overlap", "producer_preserving_max_input_host",
    "consumer_min_projected_queue_transfer", "routed_cross_host_pair_exchange",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_files():
    # Include the runner itself. The separate freeze manifest makes this
    # check non-circular and is written only after the implementation is final.
    names = (
        "testbed/diag/host1_routing_aware_v2.py",
        "testbed/diag/host1_outcome_labels.py",
        "testbed/diag/hsp_record.py",
        "testbed/diag/host1_joint_candidates_v2.py",
        "testbed/diag/host1_joint_retention.py",
        "testbed/sebs_scenario.py", "testbed/controller_check.py",
        "testbed/frozen_live.py", "testbed/sebs_profiles.json",
        "testbed/network_profiles/host1-lan-120.json",
        "dfps/sim.py", "dfps/o3s.py", "dfps/solution.py", "dfps/network.py",
        "dfps/root_routing.py", "dfps/dispatch_priority.py", "dfps/model.py",
        "dfps/traces.py", "dfps/sebsflow.py", "dfps/variants.py",
        "dfps/controllers.py", "dfps/dispatchers.py", "dfps/nsga2.py",
        "output/data-analysis/frozen2.py", "config/assumptions.yaml",
        "knowledge/synthesis/host1-routing-aware-locality-corrected.md",
    )
    return {name: sha(ROOT / name) for name in names}


def verify_freeze():
    record = json.loads(FREEZE.read_text())
    if record.get("files") != frozen_files():
        raise ValueError("Frozen implementation checksum mismatch; refusing outcomes")
    reservation = json.loads(RESERVATION.read_text())
    if reservation.get("selected_seeds") != list(SEEDS):
        raise ValueError("Reserved seed list mismatch")
    if reservation.get("implementation_status") != "frozen":
        raise ValueError("Reservation does not record frozen implementation")
    if reservation.get("implementation_sha256") != sha(FREEZE):
        raise ValueError("Reservation/freeze-record checksum mismatch")
    return record


@contextmanager
def branch_timeout(seconds=2700):
    def expired(signum, frame):
        raise TimeoutError(f"simulator branch exceeded registered {seconds}s limit")
    previous = signal.signal(signal.SIGALRM, expired)
    signal.alarm(int(seconds))
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def capture_routing_history(app: str, seed: int, level: str):
    """Capture actual DAG handoffs scheduled during the F7 prefix only."""
    history = []
    original_at, original_done = Sim._at, Sim._ev_done
    active_sim = {"sim": None}

    def at(sim, t, kind, a=None, b=None, c=None):
        if (sim is active_sim["sim"] and kind == "state" and a is not None
                and hasattr(a, "wf") and b is not None):
            wf, child = a.wf, int(b)
            pending = sim.__dict__.pop("_host1_last_actual_transfer", None)
            if pending is not None and wf.parents[child]:
                src, dst, size = pending
                possible = [p for p in wf.parents[child] if int(a.plan[p]) == int(src)]
                parent_task = sim.__dict__.get("_host1_parent_task")
                if parent_task in possible:
                    parent_task = int(parent_task)
                elif len(possible) == 1:
                    parent_task = int(possible[0])
                else:
                    parent_task = None
                history.append({"decision_time": float(sim.now), "source_node": int(src),
                                "destination_node": int(dst),
                                "source_host": int(sim.net.hosts[src]),
                                "destination_host": int(sim.net.hosts[dst]),
                                "request_id": int(a.id), "consumer_task": int(child),
                                "producer_task": parent_task,
                                "producer_function": None if parent_task is None else int(wf.ft[parent_task]),
                                "consumer_function": int(wf.ft[child]), "mb": float(size)})
            elif pending is not None:
                sim.__dict__.pop("_host1_last_actual_transfer", None)
        return original_at(sim, t, kind, a, b, c)

    def done(sim, ins, token, c):
        run = ins.run
        if sim is active_sim["sim"] and run is not None:
            sim.__dict__["_host1_parent_task"] = int(run.task)
        try:
            return original_done(sim, ins, token, c)
        finally:
            sim.__dict__.pop("_host1_parent_task", None)

    original_stt = Sim._stt

    def stt(sim, size_mb, src, dst):
        value = original_stt(sim, size_mb, src, dst)
        if sim is active_sim["sim"]:
            sim.__dict__["_host1_last_actual_transfer"] = (int(src), int(dst), float(size_mb))
        return value

    # The transfer hook is consumed only by the immediately following actual
    # state event. A relocation or root-input event clears any unmatched entry.
    def wrapped_at(sim, t, kind, a=None, b=None, c=None):
        if sim is active_sim["sim"] and kind != "state":
            sim.__dict__.pop("_host1_last_actual_transfer", None)
        return at(sim, t, kind, a, b, c)

    original_collect = replay.collect_bank

    def collect(*args, **kwargs):
        # Capture the simulator constructed by init_sim without changing the
        # shared replay implementation or its saved historical checksum.
        old_init = replay.init_sim
        def init(*a, **k):
            sim, adj = old_init(*a, **k)
            active_sim["sim"] = sim
            return sim, adj
        replay.init_sim = init
        try:
            return original_collect(*args, **kwargs)
        finally:
            replay.init_sim = old_init

    with patch.object(Sim, "_stt", stt), patch.object(Sim, "_at", wrapped_at), \
            patch.object(Sim, "_ev_done", done), patch.object(replay, "collect_bank", collect):
        bank = replay.collect_bank(app, seed, level, decision_number=1)
    decision_time = float(bank["observation"]["time"])
    kept = [x for x in history if decision_time - 60.0 <= x["decision_time"] <= decision_time]
    available_start = max(0.0, decision_time - 60.0)
    bank["routing_history_60s"] = kept
    bank["routing_history_cutoff"] = {"start_inclusive": decision_time - 60.0,
                                      "end_inclusive": decision_time,
                                      "simulation_start": 0.0,
                                      "available_history_start": available_start,
                                      "available_history_seconds": decision_time - available_start,
                                      "window_truncated_at_simulation_start": decision_time < 60.0,
                                      "all_events_before_decision": all(x["decision_time"] <= decision_time for x in kept),
                                      "source": "actual completed-task state events before captured re-layout"}
    if not bank["routing_history_cutoff"]["all_events_before_decision"]:
        raise ValueError("Future event in routed-history features")
    return bank


def routed_flows(bank):
    flows = {}
    for row in bank["routing_history_60s"]:
        key = (row["producer_function"], row["consumer_function"],
               row["source_host"], row["destination_host"])
        flows[key] = flows.get(key, 0.0) + row["mb"]
    return flows


def host_flow(bank):
    by_fc_host = {}
    cross_pairs = {}
    for r in bank["routing_history_60s"]:
        k = (r["consumer_function"], r["destination_host"])
        by_fc_host[k] = by_fc_host.get(k, 0.0) + float(r["mb"])
        if r["producer_function"] is not None and r["source_host"] != r["destination_host"]:
            p = (r["producer_function"], r["consumer_function"],
                 r["source_host"], r["destination_host"])
            cross_pairs[p] = cross_pairs.get(p, 0.0) + float(r["mb"])
    return by_fc_host, cross_pairs


def validate_candidate(layout, bank):
    target = np.asarray(bank["target"], dtype=int)
    current = np.asarray(bank["current"], dtype=int)
    obs = bank["observation"]
    weights = np.asarray([f[2] for f in obs["functions"]], dtype=float)
    capacity = np.asarray(obs["capacity"], dtype=float)
    layout = np.asarray(layout, dtype=int)
    if (layout < 0).any() or not np.array_equal(layout.sum(axis=0), target.sum(axis=0)):
        raise ValueError("Candidate changed an F7 per-function replica count")
    if (layout @ weights > capacity + 1e-9).any():
        raise ValueError("Candidate exceeded weighted node capacity")
    add_budget = int(np.maximum(target - current, 0).sum())
    remove_budget = int(np.maximum(current - target, 0).sum())
    if (np.maximum(layout - current, 0).sum() > add_budget
            or np.maximum(current - layout, 0).sum() > remove_budget):
        raise ValueError("Candidate exceeded F7's replica reconfiguration budget")
    if np.any(layout.sum(axis=0) < 1):
        raise ValueError("Candidate removes all replicas of a stage")


def queue_transfer_score(obs, bank, function, node, layout):
    """Observable projected finish: local queue/service availability plus past-weighted input transfer."""
    queues = np.asarray(obs["queues"], dtype=float)
    fn = obs["functions"]
    exec_s = np.asarray([float(x[0]) for x in fn])
    containers = obs["containers"][node]
    avail = []
    for token in containers:
        f, state, rem, swap = token
        final = int(swap) if swap is not None else int(f)
        if final == function:
            ready = 0.0 if int(state) == 0 else float(rem)
            if swap is not None:
                ready += float(fn[function][1])
            avail.append(ready)
    desired = int(layout[node, function])
    if len(avail) > desired:
        avail = sorted(avail)[:desired]
    elif len(avail) < desired:
        avail.extend([float(fn[function][1])] * (desired - len(avail)))
    ahead = int(queues[node][function])
    if avail:
        avail.sort()
        # List-schedule the already queued function work on the projected
        # replicas, then score when one more task can begin.
        for _ in range(ahead):
            ix = min(range(len(avail)), key=lambda j: (avail[j], j))
            avail[ix] += exec_s[function]
        qwait = min(avail)
    else:
        qwait = 1e9
    history = [r for r in bank["routing_history_60s"] if r["consumer_function"] == function]
    transfer_num = transfer_den = 0.0
    net = obs["network"]
    hosts = obs["node_to_machine"]
    for r in history:
        src, mb = int(r["source_node"]), float(r["mb"])
        hops = float(net["hops"][src][node])
        transfer_num += mb * hops * (float(net["propagation_s"]) + mb / float(net["bandwidth_mb_s"]))
        transfer_den += mb
    transfer = transfer_num / transfer_den if transfer_den > 0 else 0.0
    return float(qwait + transfer)


def single_consumer_move(bank, function, host, optimize_node):
    obs = bank["observation"]
    target = np.asarray(bank["target"], dtype=int)
    if np.any(target.sum(axis=0) < 1):
        raise ValueError("F7 proposal itself violates registered stage-coverage constraint")
    current = np.asarray(bank["current"], dtype=int)
    hosts = np.asarray(obs["node_to_machine"], dtype=int)
    flows, _ = host_flow(bank)
    src_nodes = [int(k) for k in np.flatnonzero(target[:, function] > 0)]
    dest_nodes = [int(k) for k in np.flatnonzero(hosts == host)]
    possibilities = []
    for src in src_nodes:
        for dst in dest_nodes:
            if src == dst:
                continue
            x = target.copy(); x[src, function] -= 1; x[dst, function] += 1
            try:
                validate_candidate(x, bank)
            except ValueError:
                continue
            # Slot 3 chooses an unscored deterministic destination; slot 4
            # uses the registered projected queue-plus-transfer finish.
            received = flows.get((function, int(hosts[src])), 0.0)
            score = (queue_transfer_score(obs, bank, function, dst, x) if optimize_node
                     else float(dst))
            possibilities.append((score, received, src, dst, x))
    if not possibilities:
        return None
    if optimize_node:
        return min(possibilities, key=lambda a: (a[0], a[2], a[3]))[-1]
    # Remove from the least-used consumer host, then use the lowest-index
    # feasible node on the highest-input host.
    return min(possibilities, key=lambda a: (a[1], a[2], a[3]))[-1]


def exchange_candidate(bank):
    obs = bank["observation"]
    target = np.asarray(bank["target"], dtype=int)
    hosts = np.asarray(obs["node_to_machine"], dtype=int)
    _, pairs = host_flow(bank)
    if not pairs:
        return None, {"reason": "no_cross_host_routed_pair_in_history"}
    pair, mb = min(pairs.items(), key=lambda kv: (-kv[1], kv[0]))
    pf, cf, source_host, dest_host = pair
    best = None
    for src in np.flatnonzero((hosts == source_host) & (target[:, pf] > 0)):
        for dst in np.flatnonzero((hosts == dest_host) & (target[:, cf] > 0)):
            x = target.copy()
            x[src, pf] -= 1; x[dst, pf] += 1
            x[dst, cf] -= 1; x[src, cf] += 1
            try:
                validate_candidate(x, bank)
            except ValueError:
                continue
            # Prefer the feasible exchange that most increases reciprocal
            # producer/consumer host overlap; tie-break by node id.
            overlap = (float(x[hosts == dest_host, pf].sum()) +
                       float(x[hosts == source_host, cf].sum()))
            key = (-overlap, int(src), int(dst))
            if best is None or key < best[0]:
                best = (key, x)
    return (None if best is None else best[1]), {
        "ranked_pair": [int(pf), int(cf), int(source_host), int(dest_host)],
        "recent_cross_host_mb": float(mb),
        "reason": "no_capacity_feasible_count_preserving_exchange" if best is None else "candidate",
    }


def build_bank(bank):
    obs = bank["observation"]
    target = np.asarray(bank["target"], dtype=int)
    candidates = [{"id": 0, "slot": "f7", "layout": target.tolist()}]
    slot_records = []

    def add(slot, layout, detail=None):
        if layout is None:
            slot_records.append({"slot": slot, "status": "empty", "detail": detail})
            return
        layout = np.asarray(layout, dtype=int)
        validate_candidate(layout, bank)
        duplicate = next((c["id"] for c in candidates if np.array_equal(layout, c["layout"])), None)
        if duplicate is not None:
            slot_records.append({"slot": slot, "status": "duplicate", "duplicate_of": duplicate,
                                 "detail": detail})
            return
        cid = len(candidates)
        candidates.append({"id": cid, "slot": slot, "layout": layout.tolist()})
        slot_records.append({"slot": slot, "status": "candidate", "candidate_id": cid,
                             "layout_sha256": hashlib.sha256(layout.tobytes()).hexdigest(),
                             "detail": detail})

    pairs = workflow_pairs(obs)
    if pairs:
        pair = pairs[0]
        for slot, granularity in (("node_overlap", "node"), ("host_overlap", "host")):
            layout, info = joint_candidate(obs, pair, granularity)
            add(slot, layout if info.get("outcome") == "candidate" else None,
                {"pair": pair, **info})
    else:
        add("node_overlap", None, {"reason": "no_workflow_edge_pair"})
        add("host_overlap", None, {"reason": "no_workflow_edge_pair"})

    by_fc_host, _ = host_flow(bank)
    if by_fc_host:
        (function, host), volume = min(by_fc_host.items(), key=lambda kv: (-kv[1], kv[0]))
        add("producer_preserving_max_input_host",
            single_consumer_move(bank, function, host, False),
            {"consumer_function": function, "destination_host": host,
             "recent_input_mb": volume, "producer_layout_held_fixed": True,
             "empty_reason": "no feasible move within count, capacity, coverage and F7 move-budget constraints"})
        add("consumer_min_projected_queue_transfer",
            single_consumer_move(bank, function, host, True),
            {"consumer_function": function, "destination_host": host,
             "recent_input_mb": volume, "score": "projected_queue_plus_transfer_finish",
             "empty_reason": "no feasible move within count, capacity, coverage and F7 move-budget constraints"})
    else:
        add("producer_preserving_max_input_host", None, {"reason": "no_routed_input_history"})
        add("consumer_min_projected_queue_transfer", None, {"reason": "no_routed_input_history"})

    layout, info = exchange_candidate(bank)
    add("routed_cross_host_pair_exchange", layout, info)
    if len(candidates) > 6:
        raise ValueError("Candidate budget exceeded")
    bank["candidate_slots"] = slot_records
    bank["replica_move_budget"] = {
        "f7_additions": int(np.maximum(target - np.asarray(bank["current"]), 0).sum()),
        "f7_removals": int(np.maximum(np.asarray(bank["current"]) - target, 0).sum()),
        "candidate_limit": "candidate additions and removals may each be lower than or equal to F7's count; never higher",
    }
    bank["candidates"] = candidates
    if [x["slot"] for x in slot_records] != list(SLOT_NAMES):
        raise ValueError("Fixed candidate slots missing, reordered, or substituted")
    return bank


def run_cell(app, seed, level, outdir):
    verify_freeze()
    stem = f"{app}.s{seed}.{level}"
    outdir.mkdir(parents=True, exist_ok=True)
    final = outdir / f"{stem}.json"
    part = outdir / f"{stem}.part.json"
    if final.exists():
        saved = json.loads(final.read_text())
        if (saved.get("study") != "host1-routing-aware-locality-v2"
                or saved.get("cell") != stem or saved.get("freeze_sha256") != sha(FREEZE)
                or saved.get("matched_cohort") is not True):
            raise ValueError(f"Existing completed cell failed identity/integrity check: {stem}")
        print(f"skip {stem}: already complete under frozen implementation", flush=True)
        return final
    bank_path = outdir / f"{stem}.bank.json"
    if bank_path.exists():
        bank = json.loads(bank_path.read_text())
        if bank.get("freeze_sha256") != sha(FREEZE) or bank.get("cell") != stem:
            raise ValueError(f"Saved bank identity/freeze mismatch: {stem}")
    else:
        bank = build_bank(capture_routing_history(app, seed, level))
        bank.update(schema=1, study="host1-routing-aware-locality-v2", cell=stem,
                    freeze_sha256=sha(FREEZE))
        tmp = outdir / f"{stem}.bank.part.json"
        tmp.write_text(json.dumps(bank, allow_nan=False))
        # Candidate bank is persisted before any outcome branch is opened.
        tmp.replace(bank_path)
    outcomes = []
    if part.exists():
        prior = json.loads(part.read_text())
        if prior.get("bank_sha256") != sha(bank_path) or prior.get("freeze_sha256") != sha(FREEZE):
            raise ValueError(f"Partial outcome bank/freeze mismatch: {stem}")
        outcomes = list(prior.get("outcomes", []))
    control = next((x for x in outcomes if x.get("candidate_id") == 0), None)
    for candidate in bank["candidates"]:
        if any(x["candidate_id"] == candidate["id"] for x in outcomes):
            continue
        fail_path = outdir / f"{stem}.failure-{candidate['id']}.json"
        if fail_path.exists():
            raise RuntimeError(f"Preserving previously failed branch; no automatic retry: {fail_path.name}")
        try:
            with branch_timeout():
                result = audited_replay(app, seed, level, bank, candidate)
            if (not result.get("eligible_for_training")
                    or result["metrics"]["n_arrived"] != result["metrics"]["n_completed"]
                    or result["metrics"]["n_unfinished"] != 0
                    or result["resources"].get("cross_host_mb") is None):
                raise ValueError(f"Incomplete branch or missing HOST-1 traffic metric: {stem}, candidate {candidate['id']}")
            if control is not None and (result["metrics"]["n_arrived"] != control["metrics"]["n_arrived"]
                    or result["metrics"]["n_completed"] != control["metrics"]["n_completed"]
                    or result["metrics"]["n_unfinished"] != 0
                    or result["completed_request_ids_sha256"] != control["completed_request_ids_sha256"]
                    or result["service_draws_sha256"] != control["service_draws_sha256"]):
                raise ValueError(f"Matched cohort failure: {stem}, candidate {candidate['id']}")
            outcomes.append(result)
            if candidate["id"] == 0:
                control = result
            payload = {"schema": 1, "study": "host1-routing-aware-locality-v2", "cell": stem,
                       "bank_sha256": sha(bank_path), "freeze_sha256": sha(FREEZE),
                       "provenance": bank["provenance"], "arrival_hash": bank["arrival_hash"],
                       "decision_hash": bank["decision_hash"], "candidates": bank["candidates"],
                       "candidate_slots": bank["candidate_slots"], "outcomes": outcomes,
                       "matched_prefix": True, "matched_arrivals": True,
                       "matched_cohort": control is not None and all(
                           x["metrics"]["n_completed"] == control["metrics"]["n_completed"]
                           for x in outcomes)}
            partial_tmp = outdir / f"{stem}.part.tmp.json"
            partial_tmp.write_text(json.dumps(payload, allow_nan=False))
            partial_tmp.replace(part)
            print(f"{stem}: branch {candidate['id']} saved ({len(outcomes)}/{len(bank['candidates'])})", flush=True)
        except Exception as exc:
            fail = {"cell": stem, "candidate_id": int(candidate["id"]),
                    "failure_type": type(exc).__name__, "failure": str(exc),
                    "bank_sha256": sha(bank_path), "freeze_sha256": sha(FREEZE)}
            fail_path.write_text(json.dumps(fail, indent=2) + "\n")
            raise
    if control is None or len(outcomes) != len(bank["candidates"]):
        raise ValueError(f"Incomplete outcome branches: {stem}")
    part.replace(final)
    print(f"finished {stem}: {len(outcomes)} branches ({len(outcomes)-1} unique alternatives)", flush=True)
    return final


def audited_replay(app, seed, level, bank, candidate):
    """Verify applied layout, request IDs and identity-keyed execution draws."""
    original_init, original_exec, original_apply = replay.init_sim, Sim._exec_s, Sim.apply_placement
    sims, draws, applied = [], {}, []

    def init(*args, **kwargs):
        sim, adj = original_init(*args, **kwargs)
        sim.record_requests = True
        sims.append(sim)
        return sim, adj

    def sample(sim, run):
        value = original_exec(sim, run)
        key = (int(run.req.id), int(run.task), int(run.f))
        if key in draws and draws[key] != value:
            raise ValueError("Inconsistent keyed task duration")
        draws[key] = value
        return value

    def apply(sim, layout):
        if sims and sim is sims[0] and not applied:
            applied.append(np.asarray(layout, dtype=int).copy())
        return original_apply(sim, layout)

    with patch.object(replay, "init_sim", init), patch.object(Sim, "_exec_s", sample), patch.object(Sim, "apply_placement", apply):
        result = replay.simulate_candidate(app, seed, level, bank, candidate,
            layout_validator=lambda layout, target, current, weights, capacity: validate_candidate(layout, bank))
    if not applied or not np.array_equal(applied[0], candidate["layout"]):
        raise ValueError("F7 did not apply the proposed first-decision layout unchanged")
    ids = sorted(int(r[0]) for r in sims[0].request_log)
    if len(ids) != result["metrics"]["n_completed"] or len(ids) != len(set(ids)):
        raise ValueError("Completed request cohort missing or duplicated")
    result["completed_request_ids_sha256"] = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
    result["service_draws_sha256"] = hashlib.sha256(json.dumps(sorted((k, v) for k, v in draws.items())).encode()).hexdigest()
    result["first_applied_layout_matches"] = True
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--all", action="store_true")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--app", choices=APPS)
    p.add_argument("--seed", type=int, choices=SEEDS)
    p.add_argument("--level", choices=LEVELS)
    p.add_argument("--out", type=Path, default=OUT / "cells")
    p.add_argument("--freeze", action="store_true", help="write checksums; does not open simulator outcomes")
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.freeze:
        reservation = json.loads(RESERVATION.read_text())
        if reservation.get("outcomes_opened_during_reservation"):
            raise SystemExit("reservation records outcomes already opened")
        record = {"study": reservation["study"], "frozen_at": "2026-12-08",
                  "files": frozen_files(), "outcomes_opened": False,
                  "reserved_seeds": list(SEEDS), "candidate_budget": 5}
        FREEZE.write_text(json.dumps(record, indent=2) + "\n")
        reservation["implementation_status"] = "frozen"
        reservation["implementation_freeze"] = str(FREEZE.relative_to(ROOT))
        reservation["implementation_sha256"] = sha(FREEZE)
        RESERVATION.write_text(json.dumps(reservation, indent=2) + "\n")
        print(f"frozen {len(record['files'])} files; freeze sha256={sha(FREEZE)}")
        return
    verify_freeze()
    if a.all:
        jobs = [(app, seed, level) for app in APPS for seed in SEEDS for level in LEVELS]
    elif a.app and a.seed is not None and a.level:
        jobs = [(a.app, a.seed, a.level)]
    else:
        p.error("use --freeze, --all, or provide --app, --seed, and --level")
    if a.workers < 1:
        p.error("--workers must be positive")
    reservation = json.loads(RESERVATION.read_text())
    reservation["launch_status"] = "running"
    reservation["launch_started_at"] = "2026-12-08"
    reservation["launch_workers"] = int(a.workers)
    reservation["launch_host"] = "hub"
    reservation["outcomes_opened_after_freeze"] = True
    RESERVATION.write_text(json.dumps(reservation, indent=2) + "\n")
    if a.workers == 1:
        for job in jobs:
            run_cell(*job, a.out)
    else:
        # Batch by independent seed so the registered four-complete-Video-seed
        # stop rule can halt later seeds if failures make that gate unreachable.
        for seed in SEEDS if a.all else sorted({job[1] for job in jobs}):
            batch = [job for job in jobs if job[1] == seed]
            errors = []
            with ProcessPoolExecutor(max_workers=min(a.workers, max(1, len(batch)))) as pool:
                futures = {pool.submit(run_cell, *job, a.out): job for job in batch}
                for future in as_completed(futures):
                    job = futures[future]
                    try:
                        print(f"cell complete: {future.result()}", flush=True)
                    except Exception as exc:
                        errors.append((job, repr(exc)))
                        print(f"cell failed: {job} {exc!r}", flush=True)
            complete_video_seeds = sum(
                all((a.out / f"650.vid.s{s}.{level}.json").exists() for level in LEVELS)
                for s in SEEDS)
            remaining = sum(s > seed for s in SEEDS)
            if complete_video_seeds + remaining < 4:
                raise SystemExit("Stopping before further seeds: fewer than four complete Video seeds remain possible")
            if errors:
                print(f"seed {seed}: {len(errors)} cell(s) failed; no replacement seeds", flush=True)


if __name__ == "__main__":
    main()
