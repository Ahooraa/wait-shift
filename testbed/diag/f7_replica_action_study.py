"""Frozen matched-state runner for the F7 one-replica action study.

Run `freeze` only after implementation checks, then `pilot --seed 2318`.
Outcome branches are refused unless the freeze manifest still matches.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import sys
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.nsga2 import PlacementProblem
from dfps.sim import BUSY, COLD, IDLE
from testbed import controller_check, sebs_scenario

OUT = ROOT / "results/host-network/f7-replica-actions-v1"
RESERVATION = OUT / "trace-reservation.json"
FREEZE = OUT / "freeze.json"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
WARMUP_S, WINDOW_S, DURATION_S, DRAIN_S = 60.0, 900.0, 960.0, 600.0
MIDPOINT_S = WARMUP_S + WINDOW_S / 2.0
EPS = 1e-9

SOURCE_FILES = (
    "testbed/diag/f7_replica_action_study.py",
    "knowledge/synthesis/f7-replica-action-opportunity.md",
    "testbed/diag/reserve_f7_replica_actions.py",
    "dfps/sim.py", "dfps/o3s.py", "dfps/solution.py", "dfps/network.py",
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/dispatch_priority.py",
    "dfps/root_routing.py", "dfps/nsga2.py", "testbed/frozen_live.py",
    "testbed/sebs_scenario.py", "testbed/sebs_profiles.json",
    "dfps/traces.py", "data/traces_cache/F1_dev_top200_devsel.npy",
    "testbed/network_profiles/host1-lan-120.json",
    "output/data-analysis/frozen2.py", "config/assumptions.yaml",
)


def sha_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value) -> str:
    return sha_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"),
                               default=_json_default, allow_nan=False).encode())


def _json_default(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)


def safe(value):
    if isinstance(value, dict):
        return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return safe(value.tolist())
    if isinstance(value, np.generic):
        return safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def reservation():
    value = json.loads(RESERVATION.read_text())
    if value.get("study") != "f7-replica-actions-v1" or not value.get("training_only"):
        raise RuntimeError("unexpected trace reservation")
    if value.get("evaluation_manifest_created") is not False:
        raise RuntimeError("evaluation split must remain closed")
    return value


def source_hashes():
    missing = [p for p in SOURCE_FILES if not (ROOT / p).is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return {p: sha_bytes((ROOT / p).read_bytes()) for p in SOURCE_FILES}


def freeze():
    if FREEZE.exists():
        raise FileExistsError(FREEZE)
    if list(OUT.glob("*.json.gz")) or (OUT / "cells").exists():
        raise RuntimeError("outcome files already exist; do not freeze after outcomes")
    manifest_hash = sha_bytes(RESERVATION.read_bytes())
    protocol_hash = sha_bytes((ROOT / "knowledge/synthesis/f7-replica-action-opportunity.md").read_bytes())
    value = {
        "study": "f7-replica-actions-v1", "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "training_only": True, "evaluation_traces_opened": False,
        "reservation_sha256": manifest_hash, "protocol_sha256": protocol_hash,
        "sources_sha256": source_hashes(),
        "settings": {"arm": "frozen7", "network": "HOST-1", "capacity": "CAP-W2 rounded",
                     "nodes": 10, "arrivals": "Azure 2019 F1 development span",
                     "rho_nominal": 0.5, "peak_tasks_cap": 0,
                     "warmup_s": WARMUP_S, "measurement_s": WINDOW_S, "drain_max_s": DRAIN_S,
                     "sample_rule": "first feasible state in each decision-time x measurement-half stratum",
                     "max_alternatives_per_state": 2,
                     "alternative_order": ["add", "remove", "move", "retain"],
                     "cell_timeout_s": 2700},
    }
    FREEZE.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps({"frozen": str(FREEZE), "source_count": len(value["sources_sha256"]),
                      "reservation_sha256": manifest_hash}, indent=2))


def verify():
    reservation()
    if not FREEZE.exists():
        raise RuntimeError("protocol/source freeze missing; run freeze after checks")
    value = json.loads(FREEZE.read_text())
    if value.get("reservation_sha256") != sha_bytes(RESERVATION.read_bytes()):
        raise RuntimeError("trace reservation changed after freeze")
    if value.get("protocol_sha256") != sha_bytes((ROOT / "knowledge/synthesis/f7-replica-action-opportunity.md").read_bytes()):
        raise RuntimeError("registration changed after freeze")
    if value.get("sources_sha256") != source_hashes():
        raise RuntimeError("frozen source changed after freeze")
    if value.get("evaluation_traces_opened") is not False:
        raise RuntimeError("formal evaluation traces must stay closed")
    return value


def scenario(app, seed):
    row = next((x for x in reservation()["training"] if int(x["seed"]) == int(seed)), None)
    if row is None or row["app"] != app:
        raise ValueError(f"seed {seed} is not reserved for {app}")
    profile = ROOT / "testbed/network_profiles/host1-lan-120.json"
    sc, sampler = sebs_scenario.build(
        int(seed), rho=0.5, ne=10, duration_s=DURATION_S, apps=[app],
        arrivals="azure", weights="memory", peak_tasks_cap=0.0,
        network_model="HOST-1", network_profile=str(profile))
    if sc.meta.get("capacity_model") != "CAP-W2":
        raise RuntimeError("runner requires CAP-W2 rounded")
    if int(sc.meta["trace_row"]) != int(row["trace_row"]):
        raise RuntimeError("reserved Azure trace row mismatch")
    if int(sc.meta["trace_offset_min"]) != int(row["trace_offset_min"]):
        raise RuntimeError("reserved Azure trace window mismatch")
    initial = PlacementProblem(sc.network, sc.ecc,
                               np.asarray([f.exec_time for f in sc.functions]),
                               fw=sc.fw).random(np.random.default_rng(int(seed)))
    return sc, sampler, initial, row


def layout_ok(layout, sim):
    x = np.asarray(layout, dtype=int)
    return bool((x >= 0).all() and (x.sum(axis=0) >= 1).all()
                and (x @ sim.sc.fw <= sim.sc.ecc + 1e-9).all())


def _queue_rows(sim):
    return [[[int(r.req.id), int(r.task), round(float(r.t_enq), 9), int(r.n_moves)]
             for r in sim.queue[k][f]] for k in range(sim.N) for f in range(sim.F)]


def planned_node_values(plan, n_tasks):
    """Return node IDs in task order; schedule() returns a task->node mapping."""
    if plan is None:
        return None
    if isinstance(plan, dict):
        return [int(plan[t]) for t in range(int(n_tasks))]
    nodes = list(map(int, plan))
    if len(nodes) != int(n_tasks):
        raise ValueError(f"plan length {len(nodes)} does not match workflow task count {n_tasks}")
    return nodes


def state_snapshot(sim, kind, current):
    current = np.asarray(current, dtype=int)
    containers = []
    active_reqs = {}
    for k in range(sim.N):
        per_fn = []
        for f in range(sim.F):
            items = []
            for ins in sim.inst[k][f]:
                run = ins.run
                if run is not None:
                    req = run.req
                    active_reqs[int(req.id)] = req
                items.append({"state": int(ins.state), "function": int(ins.f),
                              "final_function": int(ins.swap_to if ins.swap_to is not None else ins.f),
                              "busy_elapsed_s": (max(0.0, float(sim.now - run.t_start)) if run else None),
                              "task": (int(run.task) if run else None),
                              "request": (int(run.req.id) if run else None)})
            per_fn.append(items)
            for run in sim.queue[k][f]:
                active_reqs[int(run.req.id)] = run.req
        containers.append(per_fn)
    for req in sim.waiting:
        active_reqs[int(req.id)] = req
    workflows = []
    for req_id in sorted(active_reqs):
        req = active_reqs[req_id]
        workflows.append({"request": req_id, "workflow": int(req.wf.id),
                          "arrival_s": float(req.t_arr), "tasks_left": int(req.left),
                          "parent_counts_pending": list(map(int, req.pending)),
                          "planned_nodes": planned_node_values(req.plan, req.wf.n)})
    qrows = _queue_rows(sim)
    inflight = getattr(sim, "_infl", {})
    past = sim.adjuster.past_arrivals(sim)
    recent_by_origin = [0] * sim.N
    recent_cut = sim.now - 60.0
    for t, _wid, origin in past:
        if recent_cut <= t < sim.now:
            recent_by_origin[int(origin)] += 1
    donor_pressure = []
    for k in range(sim.N):
        donor_pressure.append([{
            "queued": len(sim.queue[k][f]),
            "busy": sum(ins.state == BUSY and ins.run is not None for ins in sim.inst[k][f]),
            "cold": sum(ins.state == COLD for ins in sim.inst[k][f]),
            "idle": sum(ins.state == IDLE and ins.run is None for ins in sim.inst[k][f]),
        } for f in range(sim.F)])
    return {
        "kind": kind, "time_s": float(sim.now), "event_prefix": sim._hash.hexdigest(),
        "counts_node_function": current.tolist(), "node_capacity": sim.sc.ecc.tolist(),
        "function_weights": sim.sc.fw.tolist(), "node_to_host": sim.net.hosts.tolist(),
        "queue_entries_node_function": qrows,
        "incoming_work": [[int(f), int(k), int(n)] for (f, k), n in sorted(inflight.items())],
        "containers_node_function": containers,
        "storage_used": sim.storage_used.tolist(),
        "recent_arrivals": [[float(t), int(w), int(origin)] for t, w, origin in past if t < sim.now],
        "recent_demand_by_origin_60s": recent_by_origin,
        "donor_pressure_node_function": donor_pressure,
        "time_to_next_scheduled_relayout_s": max(0.0, float(sim.adjuster.next_dec - sim.now)),
        "unfinished_workflows": workflows,
        "workflow_graphs": [{"workflow": int(w.id), "parents": [list(map(int, x)) for x in w.parents],
                             "children": [list(map(int, x)) for x in w.children],
                             "task_functions": list(map(int, w.ft))}
                            for w in sim.sc.workflows],
    }


def _append_candidate(out, seen, base, candidate, item, sim, audit):
    candidate = np.asarray(candidate, dtype=int)
    key = candidate.tobytes()
    typ = item["type"]
    audit[typ]["attempted"] += 1
    if np.array_equal(candidate, base):
        audit[typ]["duplicate_or_noop"] += 1
        return
    if key in seen:
        audit[typ]["feasible_duplicate_layout"] += 1
        alias = {k: v for k, v in item.items() if k != "layout_node_function"}
        seen[key].setdefault("equivalent_actions", []).append(alias)
        return
    if (candidate < 0).any() or (candidate.sum(axis=0) < 1).any():
        audit[typ]["blocked_minimum_coverage"] += 1
        return
    if not (candidate @ sim.sc.fw <= sim.sc.ecc + 1e-9).all():
        audit[typ]["blocked_weighted_capacity"] += 1
        return
    audit[typ]["feasible_unique"] += 1
    item = dict(item)
    item["layout_node_function"] = candidate.tolist()
    seen[key] = item
    out.append(item)


def candidates(sim, current, proposed, kind):
    """Deterministic feasible one-replica actions; no outcome enters this generator."""
    current, base = np.asarray(current, dtype=int), np.asarray(proposed, dtype=int)
    if not layout_ok(base, sim):
        raise RuntimeError("native F7 proposal is infeasible")
    found, seen = [], {}
    audit = {name: {"attempted": 0, "feasible_unique": 0,
                    "blocked_minimum_coverage": 0, "blocked_weighted_capacity": 0,
                    "duplicate_or_noop": 0, "feasible_duplicate_layout": 0}
             for name in ("add", "remove", "move", "retain")}
    n, fcount = base.shape
    # Fixed order is part of the registration and freeze.
    for f in range(fcount):
        for k in range(n):
            x = base.copy(); x[k, f] += 1
            _append_candidate(found, seen, base, x,
                             {"id": f"add:f{f}:n{k}", "type": "add", "function": f, "node": k}, sim, audit)
    for f in range(fcount):
        if int(base[:, f].sum()) <= 1:
            audit["remove"]["blocked_minimum_coverage"] += n
            continue
        for k in range(n):
            if base[k, f] <= 0:
                continue
            x = base.copy(); x[k, f] -= 1
            _append_candidate(found, seen, base, x,
                             {"id": f"remove:f{f}:n{k}", "type": "remove", "function": f, "node": k}, sim, audit)
    for f in range(fcount):
        if int(base[:, f].sum()) < 1:
            continue
        for src in range(n):
            if base[src, f] <= 0:
                continue
            for dst in range(n):
                if dst == src:
                    continue
                x = base.copy(); x[src, f] -= 1; x[dst, f] += 1
                _append_candidate(found, seen, base, x,
                                 {"id": f"move:f{f}:n{src}->n{dst}", "type": "move",
                                  "function": f, "source": src, "destination": dst}, sim, audit)
    if kind == "scheduled_relayout":
        for f in range(fcount):
            for k in range(n):
                if current[k, f] <= base[k, f]:
                    continue
                x = base.copy()
                x[k, f] += 1
                donor = None
                if float(x[k] @ sim.sc.fw) > float(sim.sc.ecc[k]) + 1e-9:
                    for g in range(fcount):
                        if g == f or x[k, g] <= 0 or int(base[:, g].sum()) <= 1:
                            continue
                        if not any(ins.state == IDLE and ins.run is None and ins.swap_to is None
                                   for ins in sim.inst[k][g]):
                            continue
                        y = x.copy(); y[k, g] -= 1
                        if layout_ok(y, sim):
                            x, donor = y, g
                            break
                    else:
                        audit["retain"]["blocked_weighted_capacity"] += 1
                        continue
                _append_candidate(found, seen, base, x,
                                 {"id": f"retain:f{f}:n{k}" + (f":donor{donor}" if donor is not None else ""),
                                  "type": "retain", "function": f, "node": k,
                                  "donor_function": donor}, sim, audit)
    return found, audit


def _bucket(kind, now):
    half = "pre" if now < MIDPOINT_S - EPS else "post"
    return f"{kind}.{half}"


def _state_id(kind, snap):
    return f"{kind}@{snap['time_s']:.9f}:{snap['event_prefix'][:16]}"


def wait_summary(values):
    a = np.asarray(values, dtype=float)
    return {"n": int(len(a)), "mean_s": float(a.mean()) if len(a) else None,
            "p50_s": float(np.percentile(a, 50)) if len(a) else None,
            "p99_s": float(np.percentile(a, 99)) if len(a) else None}


def run_trace(app, seed, *, mode="capture", expected=None, action_id=None):
    if mode not in ("plain", "capture", "replay"):
        raise ValueError(mode)
    sc, sampler, initial, reserved = scenario(app, seed)
    build, _, _ = controller_check.systems("frozen7")
    sim, adj = build(sc, initial, int(seed), warmup=WARMUP_S, duration=DURATION_S,
                     drain_factor=DRAIN_S / DURATION_S, exec_sampler=sampler,
                     record_requests=True, debug=True)
    sim.track_res = True
    exec_draws = []
    native_exec = sim._exec_s

    def audited_exec(run):
        value = float(native_exec(run))
        exec_draws.append((int(run.req.id), int(run.task), int(run.f), value))
        return value

    sim._exec_s = audited_exec
    samples, buckets, matched = [], set(), []
    expected_sig = expected.get("state_signature") if expected else None
    if mode == "replay" and (expected is None or action_id is None):
        raise ValueError("replay requires a captured state and action id")
    action_state = {"applied": 0, "time_s": None, "candidate": None}
    observer_wall_s = 0.0
    endpoint_waits = {"recipient": [], "donor": []}

    def state_signature(kind, snap):
        # State and prefix are both required: a clock-only match is never enough.
        return digest({"kind": kind, "time_s": round(float(snap["time_s"]), 9),
                       "event_prefix": snap["event_prefix"],
                       "counts": snap["counts_node_function"],
                       "queues": snap["queue_entries_node_function"],
                       "containers": snap["containers_node_function"],
                       "storage": snap["storage_used"], "incoming": snap["incoming_work"]})

    def process(kind, current, proposed):
        nonlocal observer_wall_s
        t0 = time.perf_counter()
        try:
            return _process(kind, current, proposed)
        finally:
            observer_wall_s += time.perf_counter() - t0

    def _process(kind, current, proposed):
        if not (WARMUP_S - EPS <= sim.now < DURATION_S - EPS):
            return proposed, None
        key = _bucket(kind, sim.now)
        if mode == "capture" and key in buckets:
            return proposed, None
        if mode == "replay":
            target_state = expected["state"]
            if kind != target_state["kind"] or abs(float(sim.now) - float(target_state["time_s"])) > EPS:
                return proposed, None
            if sim._hash.hexdigest() != target_state["event_prefix"]:
                raise RuntimeError("event prefix diverged before the registered replay state")
        options, candidate_audit = candidates(sim, current, proposed, kind)
        if not options:
            return proposed, None
        snap = state_snapshot(sim, kind, current)
        sig = state_signature(kind, snap)
        selected = None
        if mode == "capture":
            buckets.add(key)
            selected = {
                "id": _state_id(kind, snap), "stratum": key,
                "state_signature": sig, "state": snap,
                "f7_proposal_node_function": np.asarray(proposed, dtype=int).tolist(),
                "alternatives": options[:2],
                "feasible_alternative_count": len(options),
                "candidate_audit": candidate_audit,
            }
            samples.append(selected)
        if mode == "replay":
            if sig != expected_sig:
                raise RuntimeError("matched-state signature differs after event-prefix match")
            if not np.array_equal(np.asarray(proposed), np.asarray(expected["f7_proposal_node_function"])):
                raise RuntimeError("F7 proposal differs at matched state")
            if not np.array_equal(np.asarray(current), np.asarray(expected["state"]["counts_node_function"])):
                raise RuntimeError("pre-action counts differ")
            matched.append({"id": expected["id"], "prefix": snap["event_prefix"],
                            "signature": sig, "time_s": float(sim.now)})
            if action_id != "native":
                candidate = next((x for x in options if x["id"] == action_id), None)
                archived = next((x for x in expected["alternatives"] if x["id"] == action_id), None)
                if candidate is None or archived is None:
                    raise RuntimeError("selected action is not feasible at matched state")
                if candidate["layout_node_function"] != archived["layout_node_function"]:
                    raise RuntimeError("candidate layout changed on replay")
                proposed = np.asarray(candidate["layout_node_function"], dtype=int)
                if not layout_ok(proposed, sim):
                    raise RuntimeError("candidate failed capacity or coverage check")
                action_state["candidate"] = candidate
        return proposed, selected

    native_apply = sim.apply_placement
    native_decide = adj.decide
    native_adjust = adj.run
    native_start = sim._start

    def observe_start(ins, run):
        candidate = action_state["candidate"]
        applied_at = action_state["time_s"]
        if candidate is not None and applied_at is not None and sim.now + EPS >= applied_at:
            endpoints = []
            if candidate["type"] == "move":
                endpoints = [("recipient", int(candidate["destination"]), int(candidate["function"])),
                             ("donor", int(candidate["source"]), int(candidate["function"]))]
            else:
                endpoints = [("recipient", int(candidate["node"]), int(candidate["function"]))]
                if candidate.get("donor_function") is not None:
                    endpoints.append(("donor", int(candidate["node"]), int(candidate["donor_function"])))
            for role, node, function in endpoints:
                if int(ins.node) == node and int(run.f) == function:
                    endpoint_waits[role].append(max(0.0, float(sim.now - run.t_enq)))
        return native_start(ins, run)

    sim._start = observe_start

    if mode != "plain":
        def decide_hook(_adj, s):
            current = s.cnt.T.copy()
            called = False
            def placement_hook(layout):
                nonlocal called
                called = True
                proposed = np.asarray(layout, dtype=int)
                prior_matches = len(matched)
                replacement, _ = process("scheduled_relayout", current, proposed)
                result = native_apply(replacement)
                if mode == "replay" and len(matched) > prior_matches and action_id != "native":
                    action_state["applied"] += 1
                    action_state["time_s"] = float(s.now)
                return result
            s.apply_placement = placement_hook
            try:
                result = native_decide(s)
            finally:
                s.apply_placement = native_apply
            if not called:
                prior_matches = len(matched)
                replacement, _ = process("scheduled_relayout", current, current.copy())
                # F7 made no change; a forced replay is applied after its decision returns.
                if mode == "replay" and len(matched) > prior_matches:
                    if not layout_ok(replacement, s):
                        raise RuntimeError("no-op scheduled action is infeasible")
                    if action_id != "native":
                        native_apply(replacement)
                        action_state["applied"] += 1
                        action_state["time_s"] = float(s.now)
            return result

        def adjust_hook(_adj, s):
            scheduled = (s.now + EPS >= _adj.next_dec and s.now < s.duration - EPS
                         and not _adj.churn.get("no_relayout"))
            if not scheduled:
                current = s.cnt.T.copy()
                prior_matches = len(matched)
                replacement, selected = process("between_mover_tick", current, current.copy())
                if mode == "replay" and len(matched) > prior_matches:
                    # prevent applying the same intervention more than once
                    if action_id != "native" and action_state["applied"] == 0:
                        native_apply(replacement)
                        action_state["applied"] += 1
                        action_state["time_s"] = float(s.now)
            return native_adjust(s)

        adj.decide = MethodType(decide_hook, adj)
        adj.run = MethodType(adjust_hook, adj)

    start = time.monotonic()
    old_alarm = signal.getsignal(signal.SIGALRM)
    def timeout(_signum, _frame):
        raise TimeoutError("registered 45-minute cell timeout")
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(2700)
    heartbeat_dir = OUT / "heartbeats"
    heartbeat_dir.mkdir(parents=True, exist_ok=True)
    hb_tag = str(action_id or mode).replace(":", "_").replace("/", "-").replace(">", "-")
    heartbeat = heartbeat_dir / f"{app}.s{seed}.{mode}.{hb_tag}.{os.getpid()}.log"
    old_hb, old_every = os.environ.get("DFPS_HEARTBEAT"), os.environ.get("DFPS_HEARTBEAT_EVERY")
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    try:
        result = sim.run()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_alarm)
        if old_hb is None:
            os.environ.pop("DFPS_HEARTBEAT", None)
        else:
            os.environ["DFPS_HEARTBEAT"] = old_hb
        if old_every is None:
            os.environ.pop("DFPS_HEARTBEAT_EVERY", None)
        else:
            os.environ["DFPS_HEARTBEAT_EVERY"] = old_every
        sim.apply_placement = native_apply
        sim._start = native_start
        adj.decide, adj.run = native_decide, native_adjust
    sim.check_invariants()
    if result["n_unfinished"] != 0 or result["n_completed"] != result["n_arrived"]:
        raise RuntimeError(f"incomplete run: {result['n_completed']}/{result['n_arrived']} completed, {result['n_unfinished']} unfinished")
    if mode == "replay" and (len(matched) != 1 or action_state["applied"] != (0 if action_id == "native" else 1)):
        raise RuntimeError(f"replay intervention matched={len(matched)} applied={action_state['applied']}")
    if mode == "capture" and not samples:
        raise RuntimeError("no feasible sampled action states were captured")
    exec_draws.sort()
    return {
        "study": "f7-replica-actions-v1", "mode": mode, "app": app, "seed": int(seed),
        "freeze_sha256": sha_bytes(FREEZE.read_bytes()),
        "reservation": reserved,
        "scenario": {"trace_row": int(sc.meta["trace_row"]),
                     "trace_offset_min": int(sc.meta["trace_offset_min"]),
                     "trace_peak_to_mean": float(sc.meta["trace_peak_to_mean"]),
                     "arrival_hash": digest(sc.arrivals),
                     "initial_layout_hash": sha_bytes(np.asarray(initial, dtype=np.int64).tobytes()),
                     "capacity_model": sc.meta["capacity_model"],
                     "weight_hash": digest(sc.fw.tolist()),
                     "network_model": sc.network.model,
                     "host_hash": digest(sc.network.hosts.tolist())},
        "metrics": {**{k: result.get(k) for k in (
            "event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
            "p50_makespan", "p99_makespan", "n_moved", "n_rerouted", "cold_starts",
            "cold_starts_total", "plan_ms_p95", "late_bind_ms_p95")},
            "adjust_ms_p95_instrumented": result.get("adjust_ms_p95")},
        "resources": result.get("resources", {}),
        "request_log": sim.request_log,
        "service_draw_hash": digest(exec_draws), "service_draw_count": len(exec_draws),
        "samples": samples, "matched_state": matched,
        "action_id": action_id, "action_applied": action_state["applied"],
        "action": ({k: v for k, v in action_state["candidate"].items() if k != "layout_node_function"}
                   if action_state["candidate"] else None),
        "endpoint_waits": {k: wait_summary(v) for k, v in endpoint_waits.items()},
        "observer_wall_s": observer_wall_s,
        "wall_s": time.monotonic() - start,
    }


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as stream:
        json.dump(safe(value), stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
    tmp.replace(path)


def compare_parity(reference, candidate):
    for key in ("scenario", "service_draw_hash"):
        if reference[key] != candidate[key]:
            raise RuntimeError(f"parity mismatch: {key}")
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                "p50_makespan", "p99_makespan"):
        if reference["metrics"][key] != candidate["metrics"][key]:
            raise RuntimeError(f"parity mismatch: {key}")
    def outcomes_by_id(rows):
        outcomes = {}
        for row in rows:
            request_id = int(row[0])
            if request_id in outcomes:
                raise RuntimeError("parity log contains duplicate request IDs")
            outcomes[request_id] = tuple(row[1:])
        return outcomes

    # Completion callbacks for tied events can be appended in a different order
    # even when the event hash, aggregate metrics, and every request outcome are
    # identical. Compare the paired outcomes by request ID, not list position.
    if outcomes_by_id(reference["request_log"]) != outcomes_by_id(candidate["request_log"]):
        raise RuntimeError("parity mismatch: per-request outcomes")


def arrivals_by_id(rows):
    arrivals = {}
    for row in rows:
        request_id = int(row[0])
        if request_id in arrivals:
            raise RuntimeError("request log contains duplicate request IDs")
        arrivals[request_id] = float(row[1])
    return arrivals


def pilot(seed):
    frozen = verify()
    row = next((x for x in reservation()["training"] if int(x["seed"]) == seed), None)
    if row is None:
        raise ValueError("pilot seed is not reserved")
    cell = OUT / "pilot" / f"{row['app']}.s{seed}"
    if cell.exists():
        raise FileExistsError(cell)
    cell.mkdir(parents=True)
    plain = run_trace(row["app"], seed, mode="plain")
    captured = run_trace(row["app"], seed, mode="capture")
    compare_parity(plain, captured)
    write_json(cell / "plain.json.gz", plain)
    write_json(cell / "capture.json.gz", captured)
    selected = captured["samples"][0]
    control = run_trace(row["app"], seed, mode="replay", expected=selected, action_id="native")
    compare_parity(captured, control)
    write_json(cell / "native-replay.json.gz", control)
    alternative = selected["alternatives"][0]
    branch = run_trace(row["app"], seed, mode="replay", expected=selected, action_id=alternative["id"])
    if branch["scenario"] != captured["scenario"]:
        raise RuntimeError("alternative scenario hashes differ")
    if branch["matched_state"] != control["matched_state"]:
        raise RuntimeError("alternative did not start at the same state")
    if branch["service_draw_hash"] != captured["service_draw_hash"]:
        raise RuntimeError("alternative task service draws differ")
    if arrivals_by_id(captured["request_log"]) != arrivals_by_id(branch["request_log"]):
        raise RuntimeError("alternative request IDs or arrival times differ")
    write_json(cell / f"alternative-{alternative['id'].replace(':','_').replace('/','-').replace('>','-')}.json.gz", branch)
    summary = {"seed": seed, "app": row["app"], "freeze_sha256": sha_bytes(FREEZE.read_bytes()),
               "capture_matches_plain": True, "native_replay_matches_capture": True,
               "alternative_state_prefix_matches": True, "alternative_service_draws_match": True,
               "sampled_states": [{"id": x["id"], "stratum": x["stratum"],
                                   "time_s": x["state"]["time_s"],
                                   "feasible_alternatives": x["feasible_alternative_count"],
                                   "selected_alternatives": [a["id"] for a in x["alternatives"]]}
                                  for x in captured["samples"]],
               "pilot_alternative": alternative["id"],
               "control_metrics": captured["metrics"], "alternative_metrics": branch["metrics"]}
    (cell / "parity.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2), flush=True)


def capture(seed):
    verify()
    row = next((x for x in reservation()["training"] if int(x["seed"]) == seed), None)
    if row is None:
        raise ValueError("seed is not in training reservation")
    path = OUT / "cells" / f"{row['app']}.s{seed}.capture.json.gz"
    if path.exists():
        raise FileExistsError(path)
    value = run_trace(row["app"], seed, mode="capture")
    write_json(path, value)
    print(f"captured {row['app']} seed={seed} states={len(value['samples'])}", flush=True)


def replay(seed, state_index, action_id):
    verify()
    row = next((x for x in reservation()["training"] if int(x["seed"]) == seed), None)
    if row is None:
        raise ValueError("seed is not in training reservation")
    source = OUT / "cells" / f"{row['app']}.s{seed}.capture.json.gz"
    if not source.exists():
        raise FileNotFoundError(source)
    with gzip.open(source, "rt", encoding="utf-8") as stream:
        captured = json.load(stream)
    if captured.get("freeze_sha256") != sha_bytes(FREEZE.read_bytes()):
        raise RuntimeError("capture was made under a different source freeze")
    if not 0 <= state_index < len(captured["samples"]):
        raise IndexError("sampled state index out of range")
    target = captured["samples"][state_index]
    if action_id != "native" and action_id not in {x["id"] for x in target["alternatives"]}:
        raise ValueError("action id is not one of the registered alternatives")
    out = OUT / "cells" / f"{row['app']}.s{seed}.state{state_index}.{action_id.replace(':','_').replace('/','-').replace('>','-')}.json.gz"
    if out.exists():
        raise FileExistsError(out)
    result = run_trace(row["app"], seed, mode="replay", expected=target, action_id=action_id)
    if action_id == "native":
        compare_parity(captured, result)
    else:
        if result["scenario"] != captured["scenario"]:
            raise RuntimeError("replay scenario differs from captured F7")
        if result["service_draw_hash"] != captured["service_draw_hash"]:
            raise RuntimeError("replay keyed service draws differ")
        if arrivals_by_id(captured["request_log"]) != arrivals_by_id(result["request_log"]):
            raise RuntimeError("replay request IDs or arrival times differ")
        if result["metrics"]["n_completed"] != captured["metrics"]["n_completed"] or result["metrics"]["n_unfinished"]:
            raise RuntimeError("replay did not complete the captured workflow cohort")
        expected_match = [{"id": target["id"], "prefix": target["state"]["event_prefix"],
                           "signature": target["state_signature"], "time_s": target["state"]["time_s"]}]
        if result["matched_state"] != expected_match:
            raise RuntimeError("replay did not match the captured pre-action state")
    write_json(out, result)
    print(f"replayed {row['app']} seed={seed} state={state_index} action={action_id}", flush=True)


def _action_filename(action_id):
    return action_id.replace(":", "_").replace("/", "-").replace(">", "-")


def run_seed(seed):
    verify()
    row = next((x for x in reservation()["training"] if int(x["seed"]) == seed), None)
    if row is None:
        raise ValueError("seed is not in training reservation")
    directory = OUT / "cells"
    status = directory / f"{row['app']}.s{seed}.status.json"
    capture_path = directory / f"{row['app']}.s{seed}.capture.json.gz"
    if status.exists() and json.loads(status.read_text()).get("state") == "complete":
        print(f"already complete {row['app']} seed={seed}", flush=True)
        return
    status.parent.mkdir(parents=True, exist_ok=True)
    status.write_text(json.dumps({"app": row["app"], "seed": seed, "state": "running",
                                  "started_epoch_s": time.time()}) + "\n")
    try:
        if capture_path.exists():
            with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
                captured = json.load(stream)
            if (captured.get("mode") != "capture"
                    or captured.get("scenario", {}).get("trace_row") != row["trace_row"]
                    or captured.get("freeze_sha256") != sha_bytes(FREEZE.read_bytes())):
                raise RuntimeError("existing capture does not match reservation")
        else:
            capture(seed)
            with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
                captured = json.load(stream)
        total = sum(1 + len(x["alternatives"]) for x in captured["samples"])
        done = 0
        for i, sample in enumerate(captured["samples"]):
            actions = ["native"] + [x["id"] for x in sample["alternatives"]]
            for action_id in actions:
                output = directory / f"{row['app']}.s{seed}.state{i}.{_action_filename(action_id)}.json.gz"
                if output.exists():
                    done += 1
                    continue
                replay(seed, i, action_id)
                done += 1
                status.write_text(json.dumps({"app": row["app"], "seed": seed, "state": "running",
                                              "replays_done": done, "replays_total": total,
                                              "updated_epoch_s": time.time()}) + "\n")
        status.write_text(json.dumps({"app": row["app"], "seed": seed, "state": "complete",
                                      "replays_done": done, "replays_total": total,
                                      "finished_epoch_s": time.time()}) + "\n")
        print(f"completed {row['app']} seed={seed}: {done} replay branches", flush=True)
    except BaseException as exc:
        status.write_text(json.dumps({"app": row["app"], "seed": seed, "state": "failed",
                                      "error": f"{type(exc).__name__}: {exc}",
                                      "updated_epoch_s": time.time()}) + "\n")
        raise


def run_grid():
    verify()
    for row in reservation()["training"]:
        run_seed(int(row["seed"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("freeze")
    sub.add_parser("verify")
    p = sub.add_parser("pilot"); p.add_argument("--seed", type=int, required=True)
    p = sub.add_parser("capture"); p.add_argument("--seed", type=int, required=True)
    p = sub.add_parser("replay"); p.add_argument("--seed", type=int, required=True)
    p.add_argument("--state", type=int, required=True); p.add_argument("--action", required=True)
    p = sub.add_parser("run-seed"); p.add_argument("--seed", type=int, required=True)
    sub.add_parser("run-grid")
    args = parser.parse_args()
    if args.command == "freeze": freeze()
    elif args.command == "verify": print(json.dumps(verify(), indent=2))
    elif args.command == "pilot": pilot(args.seed)
    elif args.command == "capture": capture(args.seed)
    elif args.command == "replay": replay(args.seed, args.state, args.action)
    elif args.command == "run-seed": run_seed(args.seed)
    elif args.command == "run-grid": run_grid()


if __name__ == "__main__":
    main()
