"""V5 frozen replay after correcting non-unique simulator instance IDs."""
from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from contextlib import contextmanager
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform
import signal
import sys
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from dfps.solution import Sol
from dfps.sim import IDLE, Sim as _Sim
from testbed.diag import f7_donor_swap as donor

OUT = ROOT / "results/host-network/f7-task-move-v1"
RESERVATION = OUT / "trace-reservation.json"
BASE_FREEZE = OUT / "implementation-freeze.json"
PREVIOUS_FREEZE = OUT / "implementation-freeze-v4.json"
FREEZE = OUT / "implementation-freeze-v5.json"
STAGE4 = OUT / "stage4-v5"
PROTOCOL = ROOT / "knowledge/synthesis/f7-task-move-vs-convert.md"
APP = "660.map-reduce"
WARMUP_S = 60.0
DURATION_S = 960.0
MEASURE_S = 900.0
MAX_DRAIN_S = 600.0
MATERIAL_P99_REL = 0.01
EPS = 1e-9
PARITY_SEED = 2388

SOURCE_FILES = (
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/matching.py", "dfps/model.py",
    "dfps/network.py", "dfps/o3s.py", "dfps/queueing.py", "dfps/sim.py", "dfps/solution.py",
    "testbed/controller_check.py", "testbed/frozen_live.py", "testbed/sebs_scenario.py",
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "data/traces_cache/F1_dev_top200_devsel.npy", "testbed/diag/f7_donor_swap.py",
    "testbed/diag/reserve_f7_task_move.py", "testbed/diag/f7_task_move_study_v5.py",
    "tests/test_f7_task_move_study_v5.py", "knowledge/synthesis/f7-task-move-vs-convert.md",
)
METRIC_KEYS = ("n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan",
               "p99_makespan", "n_moved", "n_rerouted", "event_hash")


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def digest_json(value) -> str:
    return sha_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                default=json_default, allow_nan=False).encode())


def json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return value.tolist()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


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


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(safe(value), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def reservation():
    data = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if data.get("study") != "f7-task-move-v1" or not data.get("metadata_only"):
        raise RuntimeError("invalid metadata-only reservation")
    if data.get("outcomes_read_for_selection") or data.get("formal_evaluation_opened"):
        raise RuntimeError("reservation metadata claims outcomes were opened")
    return data


def freeze():
    if FREEZE.exists() or any(STAGE4.rglob("*.json*")):
        raise FileExistsError("refusing to overwrite an existing study freeze or outcome")
    if not PREVIOUS_FREEZE.exists():
        raise FileNotFoundError("the previous pre-outcome amendment is missing")
    previous_freeze_sha = sha(PREVIOUS_FREEZE)
    data = reservation()
    if len(data.get("stage4_replays", [])) != 4 or len(data.get("conditional_stage5", [])) != 4:
        raise RuntimeError("expected four Stage-4 and four conditional Stage-5 windows")
    for row in data["stage4_replays"] + data["conditional_stage5"]:
        if int(row["seed"]) in {7, 8, 9, 10} or int(row["trace_span_min"]) != 16:
            raise RuntimeError("reservation contains a held-out seed or unexpected trace span")
        _counts, trace_row, offset, _ptm = donor.sebs_scenario.azure_series(int(row["seed"]), 16)
        if (int(trace_row), int(offset)) != (int(row["trace_row"]), int(row["trace_offset_min"])):
            raise RuntimeError(f"reserved trace metadata mismatch for seed {row['seed']}")
    payload = {
        "study": "f7-task-move-v1", "protocol_sha256": sha(PROTOCOL),
        "reservation_sha256": sha(RESERVATION),
        "amendment_of_sha256": previous_freeze_sha,
        "amendment_reason": "The v4 capture completed, but all four local-conversion branches exposed that simulator Instance.token is initialized to 0 and is not unique. The prior branch failed when it looked up an idle donor by that token. V5 identifies the donor by the frozen deterministic donor rule plus its index in the node/function instance list. The four v4 captures and move branches are preserved and excluded; Stage 4 is recaptured and replayed on the same preregistered traces with unchanged sampling, choices, scores and thresholds. The opportunity summary also derives mover-pass count from the saved pass records instead of an unincremented counter. This repairs a measurement/identity defect; no conditional Stage-5 or formal-evaluation trace is opened.",
        "source_sha256": {name: sha(ROOT / name) for name in SOURCE_FILES},
        "python": platform.python_version(), "numpy": np.__version__,
        "created_before_outcome_runs": True, "formal_evaluation_opened": False,
        "stage4_replay_traces": [int(x["seed"]) for x in data["stage4_replays"]],
        "conditional_stage5_traces_sealed": [int(x["seed"]) for x in data["conditional_stage5"]],
    }
    atomic_json(FREEZE, payload)
    print(json.dumps({"frozen": str(FREEZE), "sources": len(SOURCE_FILES),
                      "stage4_traces": payload["stage4_replay_traces"],
                      "stage5_conditional_sealed": len(payload["conditional_stage5_traces_sealed"])}, indent=2))


def verify(*, allow_pilot=False):
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
    if not frozen.get("created_before_outcome_runs") or frozen.get("protocol_sha256") != sha(PROTOCOL):
        raise RuntimeError("protocol or freeze is invalid")
    if frozen.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("trace reservation changed after freeze")
    for name, expected in frozen["source_sha256"].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"frozen input changed: {name}")
    if not allow_pilot and frozen.get("formal_evaluation_opened"):
        raise RuntimeError("formal evaluation traces must remain closed")
    return frozen


def reserved_row(seed: int, split="stage4_replays"):
    rows = reservation()[split]
    return next((row for row in rows if int(row["seed"]) == int(seed)), None)


def checked_scenario(seed: int, *, pilot=False):
    original = donor.scenario
    sc, sampler, initial = original(int(seed))
    if not pilot:
        row = reserved_row(seed)
        if row is None:
            raise ValueError(f"seed {seed} is not in the Stage-4 reservation")
        if (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
                int(row["trace_row"]), int(row["trace_offset_min"])):
            raise RuntimeError("reserved trace row/offset mismatch")
    if (sc.network.model != "HOST-1" or sc.meta.get("capacity_model") != "CAP-W2"
            or sc.meta.get("apps") not in (None, [APP])):
        raise RuntimeError("scenario must be MapReduce / HOST-1 / CAP-W2")
    return sc, sampler, initial


def plan_node(req, task):
    return int(req.plan[int(task)])


def _queued_rank(sim, run, node):
    queue = list(sim.queue[int(node)][int(run.f)])
    if not queue_priority_available(sim):
        return queue.index(run) if run in queue else len(queue)
    prio = sim.queue_priority
    target = prio.peek(sim, run)
    if run in queue:
        index = queue.index(run)
        return sum(1 for j, other in enumerate(queue) if other is not run and
                   (prio.peek(sim, other) > target or (prio.peek(sim, other) == target and j < index)))
    return sum(1 for other in queue if prio.peek(sim, other) >= target)


def queue_priority_available(sim):
    return sim.queue_priority is not None and hasattr(sim.queue_priority, "peek")


def _event_task(event):
    _time, _seq, kind, a, b, _c = event
    if kind == "state":
        req, task = a, int(b)
        return req, task, int(req.wf.ft[task]), plan_node(req, task)
    if kind == "enqueue":
        run = a
        if int(run.node) != int(b):
            return None
        return run.req, int(run.task), int(run.f), int(b)
    return None


def incoming_count(sim, function: int, node: int, no_later_than: float):
    """Count distinct already-scheduled state/enqueue arrivals visible by a candidate input's arrival."""
    index = _incoming_index(sim)
    return incoming_count_indexed(index, function, node, float(sim.now), no_later_than)


def _incoming_index(sim):
    """Index visible scheduled state/enqueue work once per mover pass, not once per candidate node."""
    arrivals = {}
    for event in sim.events:
        when = float(event[0])
        if when < float(sim.now) - EPS:
            continue
        row = _event_task(event)
        if row is None:
            continue
        req, task, function, node = row
        key = (int(function), int(node), int(req.id), int(task))
        arrivals[key] = min(when, arrivals.get(key, math.inf))
    grouped = {}
    for (function, node, _req, _task), when in arrivals.items():
        grouped.setdefault((function, node), []).append(when)
    return {key: sorted(times) for key, times in grouped.items()}


def incoming_count_indexed(index, function: int, node: int, not_before: float, no_later_than: float):
    times = index.get((int(function), int(node)), ())
    return max(0, bisect_right(times, float(no_later_than) + EPS)
               - bisect_left(times, float(not_before) - EPS))


def _incoming_count_slow_reference(sim, function: int, node: int, no_later_than: float):
    """Small reference implementation retained for parity tests."""
    seen = set()
    for event in sim.events:
        when = float(event[0])
        if when > float(no_later_than) + EPS or when < float(sim.now) - EPS:
            continue
        row = _event_task(event)
        if row is None:
            continue
        req, task, f, dest = row
        if f == int(function) and dest == int(node):
            seen.add((int(req.id), int(task)))
    return len(seen)


def _destination_score(sim, run, node: int, score_sol=None, incoming_idx=None, layout_sol=None):
    """Decision-time projected completion score; does not schedule or charge a transfer."""
    node, source, function = int(node), int(run.node), int(run.f)
    if layout_sol is None and int(sim.cnt[function, node]) <= 0:
        return None
    score_sol = score_sol or Sol(sim)
    layout_sol = layout_sol or score_sol
    if int(sim.cnt[function, node]) <= 0 or int(layout_sol.cnt[function, node]) <= 0:
        return None
    # Sol is the complete F7 proposal that will be applied immediately after
    # this hook. Undo the selected task's native route only for this candidate
    # feasibility check; all other solution changes remain in the projection.
    free = float(layout_sol.free[node])
    native_node = int(layout_sol.node_of(run))
    if native_node != source:
        if node == source:
            free -= float(run.total)
        elif node == native_node:
            free += float(run.total)
    if node != source and free + EPS < float(run.total):
        return None
    transfer_s = float(sim.move_cost) * sum(float(sim.net.stt(size, source, node)) for size in run.sizes)
    input_ready_s = float(sim.now) + transfer_s
    ahead = _queued_rank(sim, run, node)
    if incoming_idx is None:
        incoming_idx = _incoming_index(sim)
    incoming = incoming_count_indexed(incoming_idx, function, node, float(sim.now), input_ready_s)
    service_finish_s = float(score_sol.service_estimate(function, node, ahead + incoming))
    mu = float(sim.exec_time[function])
    projected_finish = max(transfer_s, service_finish_s - mu) + mu
    downstream_s = sum(
        float(sim.net.stt(run.req.wf.ss[(run.task, child)], node,
                          plan_node(run.req, child)))
        for child in run.req.wf.children[run.task]
    )
    return {
        "node": node, "host": int(sim.net.hosts[node]),
        "host_class": "same-host" if int(sim.net.hosts[node]) == int(sim.net.hosts[source]) else "cross-host",
        "input_transfer_s": float(transfer_s), "input_ready_s": float(input_ready_s),
        "queue_ahead": int(ahead), "incoming_before_input": int(incoming),
        "projected_task_finish_s": float(projected_finish),
        "downstream_transfer_s": float(downstream_s),
        "score_s": float(projected_finish + downstream_s),
        "replicas": int(sim.cnt[function, node]),
        "queue_length": int(len(sim.queue[node][function])),
        "free_storage_mb": float(sim.esc[node] - sim.storage_used[node]),
    }


def move_options(sim, run, incoming_idx=None, score_sol=None, layout_sol=None):
    score_sol = score_sol or Sol(sim)
    layout_sol = layout_sol or score_sol
    incoming_idx = _incoming_index(sim) if incoming_idx is None else incoming_idx
    current = _destination_score(sim, run, int(run.node), score_sol, incoming_idx, layout_sol)
    if current is None:
        current = {
            "node": int(run.node), "host": int(sim.net.hosts[int(run.node)]),
            "host_class": "stay", "input_transfer_s": 0.0,
            "projected_task_finish_s": math.inf, "downstream_transfer_s": 0.0,
            "score_s": math.inf, "replicas": int(layout_sol.cnt[int(run.f), int(run.node)]),
            "queue_length": len(sim.queue[int(run.node)][int(run.f)]),
            "free_storage_mb": float(layout_sol.free[int(run.node)]),
        }
    alternatives = []
    for node in range(sim.N):
        if node == int(run.node):
            continue
        score = _destination_score(sim, run, node, score_sol, incoming_idx, layout_sol)
        if score is not None:
            alternatives.append(score)
    alternatives.sort(key=lambda x: (x["score_s"], x["node"]))
    by_host = {}
    for category in ("same-host", "cross-host"):
        candidates = [x for x in alternatives if x["host_class"] == category]
        if candidates:
            by_host[category] = candidates[0]
    best = alternatives[0] if alternatives else None
    selected = best if best is not None and best["score_s"] < current["score_s"] - 1e-12 else None
    return {"stay": current, "alternatives": alternatives, "best_any": best,
            "best_by_host": by_host, "policy_move": selected,
            "policy_action": "move" if selected is not None else "stay"}


def choose_local_donor(sim, node, target_function):
    row = donor.choose_donor(sim, int(node), int(target_function))
    if row is None:
        return None
    donor_f, instance, margin = row
    return {"function": int(donor_f), "instance_token": int(instance.token),
            "capacity_margin_mb": float(margin),
            "replicas_before_node": int(sim.cnt[int(donor_f), int(node)]),
            "replicas_before_cluster": int(sim.cnt[int(donor_f)].sum()),
            "target_replicas_before_node": int(sim.cnt[int(target_function), int(node)]),
            "cold_start_s": float(sim.cold_start[int(target_function)])}


def _solution_route_map(solution):
    """Index F7's exact proposed routes by stable task identity, not Run object lookup."""
    return {(int(run.req.id), int(run.task)): int(node)
            for run, node in solution.rnode.items()}


def _resolve_local_donor(sim, node, recipient, candidate):
    """Resolve the same first-idle donor used at capture; Instance.token is not unique."""
    row = donor.choose_donor(sim, int(node), int(recipient))
    if row is None or int(row[0]) != int(candidate["function"]):
        raise RuntimeError("selected donor is no longer idle and locally convertible")
    donor_f, instance, _margin = row
    index = next((i for i, current in enumerate(sim.inst[int(node)][int(donor_f)])
                  if current is instance), None)
    if index is None:
        raise RuntimeError("selected donor instance order changed at the matched decision")
    if instance.state != IDLE or instance.run is not None or instance.swap_to is not None:
        raise RuntimeError("selected donor is no longer idle and locally convertible")
    return instance, index


def _feasible_move_nodes(sim, run, solution, native_destination=None):
    """Fast feasibility scan for the complete solution returned by F7."""
    source, function, total = int(run.node), int(run.f), float(run.total)
    native_dest = (int(solution.node_of(run)) if native_destination is None
                   else int(native_destination))
    out = []
    for node in range(sim.N):
        if node == source or int(sim.cnt[function, node]) <= 0 or int(solution.cnt[function, node]) <= 0:
            continue
        free = float(solution.free[node])
        if native_dest == node:
            free += total  # undo this task's native reservation before testing its candidate destination
        if free + EPS >= total:
            out.append(node)
    return out


def _decision_state(sim, pass_ordinal, run, move, donor_choice, *, native_destination=None, solution=None,
                    score_sol=None):
    source, f = int(run.node), int(run.f)
    queue = list(sim.queue[source][f])
    wf = run.req.wf
    parents = getattr(wf, "parents", [[] for _ in range(wf.n)])
    children = getattr(wf, "children", {t: [] for t in range(wf.n)})
    workflow_graph = {
        "task_count": int(wf.n),
        "function_by_task": [int(x) for x in getattr(wf, "ft", [run.f])],
        "parents": [[int(p) for p in parents[t]] for t in range(wf.n)],
        "children": [[int(c) for c in children[t]] for t in range(wf.n)],
        "state_edges_mb": [[int(a), int(b), float(size)] for (a, b), size in sorted(getattr(wf, "ss", {}).items())],
    }
    all_queues = [[[{"request_id": int(item.req.id), "task": int(item.task)} for item in sim.queue[k][g]]
                   for g in range(len(sim.queue[k]))] for k in range(len(sim.queue))]
    availability = {}
    for candidate in [move["stay"], *move["alternatives"]]:
        node = int(candidate["node"])
        if score_sol is not None:
            availability[str(node)] = [
                {"available_in_s": float(remaining_s), "kind": int(kind)}
                for remaining_s, kind in score_sol.av(f, node)
            ]
    observable = {
        "time_s": float(sim.now), "pass_ordinal": int(pass_ordinal),
        "request_id": int(run.req.id), "task": int(run.task), "function": f,
        "node": source, "queue_position": int(queue.index(run)),
        "queue_ids": [[int(item.req.id), int(item.task)] for item in queue],
        "run_sizes_mb": [float(x) for x in run.sizes], "run_total_mb": float(run.total),
        "plan": [plan_node(run.req, t) for t in range(run.req.wf.n)],
        "counts": sim.cnt.T.astype(int).tolist(),
        "storage_used_mb": [float(x) for x in sim.storage_used],
        "node_capacity_mb": [float(x) for x in sim.esc],
        "move_options": move, "local_donor": donor_choice,
        "workflow_graph": workflow_graph, "all_node_queues": all_queues,
        "candidate_replica_availability": availability,
        "physical_host_by_node": [int(x) for x in sim.net.hosts],
        "nominal_service_s_by_function": [float(x) for x in getattr(sim, "exec_time", [])],
        "native_destination": (int(run.node) if native_destination is None else int(native_destination)),
        "solution_counts": None if solution is None else solution.cnt.T.astype(int).tolist(),
        "solution_routes": (None if solution is None else sorted(
            (int(r.req.id), int(r.task), int(k)) for r, k in solution.rnode.items())),
        "next_mover_s": float(sim.adjuster.next_sa),
        "next_nominal_relayout_s": float(sim.adjuster.next_dec),
        "seconds_to_nominal_relayout": max(0.0, float(sim.adjuster.next_dec - sim.now)),
    }
    prefix = sim._hash.hexdigest()
    state_hash = sha_bytes(json.dumps(safe(observable), sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode())
    state_id = sha_bytes(f"{pass_ordinal}|{prefix}|{state_hash}".encode())
    half = "early" if sim.now < WARMUP_S + MEASURE_S / 2 else "late"
    q_stratum = "ordinary" if len(queue) == 1 else "burst"
    return {
        "state_id": state_id, "event_prefix_hash": prefix, "observable_state_hash": state_hash,
        "observable_state": safe(observable), "stratum": f"{half}:{q_stratum}",
        "request_id": int(run.req.id), "task": int(run.task), "function": f, "node": source,
        "queue_length": len(queue), "move_options": move, "local_donor": donor_choice,
        "eligible_action": bool(move["alternatives"] or donor_choice),
        "native_moved_destination": (None if int(native_destination if native_destination is not None else run.node)
                                     == int(run.node) else int(native_destination)),
        "native_move_events": [],
    }


def _ordered_queued_runs(sim):
    queues = sorted(((len(sim.queue[k][f]), f, k) for k in range(sim.N)
                     for f in range(sim.F) if sim.queue[k][f]), reverse=True)
    for _length, function, node in queues:
        for run in reversed(list(sim.queue[node][function])):
            yield run


def _target_signature(target):
    return (target["state_id"], target["event_prefix_hash"], target["observable_state_hash"])


def _apply_solution_action(sim, solution, state, action, replay_log):
    """Change one action in F7's exact Sol route map, immediately before application."""
    run = next((r for r in sim.queue[state["node"]][state["function"]]
                if int(r.req.id) == int(state["request_id"]) and int(r.task) == int(state["task"])), None)
    if run is None:
        raise RuntimeError("selected task is no longer queued at the matched F7 solution")
    native_dest = _solution_route_map(solution).get(
        (int(run.req.id), int(run.task)), int(run.node))
    if action.startswith("move-"):
        category = action.split("-", 1)[1]
        candidate = state["move_options"]["best_by_host"].get(category)
        if candidate is None:
            raise RuntimeError(f"selected move category is no longer feasible: {category}")
        source, destination, function = int(run.node), int(candidate["node"]), int(run.f)
        if int(solution.cnt[function, destination]) <= 0:
            raise RuntimeError("F7's returned layout does not retain a replica at the selected destination")
        free = float(solution.free[destination])
        if native_dest == destination:
            free += float(run.total)
        if free + EPS < float(run.total):
            raise RuntimeError("selected destination lacks storage after the other F7 solution actions")
        solution.rnode[run] = destination
        replay_log.append({"action": action, "request_id": int(run.req.id), "task": int(run.task),
                           "source": source, "destination": destination, "native_destination": native_dest,
                           "host_class": category, "transfer_mb_expected": float(run.total),
                           "transfer_delay_s": float(candidate["input_transfer_s"]),
                           "intervention_point": "F7 Sol.rnode before Sim.apply_solution"})
    elif action == "convert":
        candidate = state["local_donor"]
        if candidate is None:
            raise RuntimeError("local donor conversion is no longer feasible")
        node, recipient, donor_f = int(state["node"]), int(state["function"]), int(candidate["function"])
        # Capacity and donor-coverage checks are against F7's complete proposed
        # solution, while the actual idle donor is checked against the live state.
        before_used = float(solution.cnt[:, node] @ sim.sc.fw)
        after_used = before_used - float(sim.sc.fw[donor_f]) + float(sim.sc.fw[recipient])
        donor_ins, donor_index = _resolve_local_donor(sim, node, recipient, candidate)
        if (int(solution.cnt[donor_f, node]) < 1 or int(solution.cnt[donor_f].sum()) < 2
                or int(solution.cnt[recipient, node]) < 0):
            raise RuntimeError("conversion would remove donor coverage in F7's resulting layout")
        if after_used > float(sim.sc.ecc[node]) + EPS:
            raise RuntimeError("conversion exceeds weighted node capacity in F7's resulting layout")
        # Perform the named donor exchange now, then carry the same +recipient/-donor
        # delta into F7's returned layout so its remaining changes still apply normally.
        sim._task_move_action_reason = "forced-study-conversion"
        try:
            sim.swap_instance(node, donor_f, recipient)
        finally:
            sim._task_move_action_reason = None
        solution.cnt[donor_f, node] -= 1
        solution.cnt[recipient, node] += 1
        solution.rnode.pop(run, None)  # the selected queued task remains on its local node
        sim._fst_cache = {}
        sim.check_invariants()
        replay_log.append({"action": action, "request_id": int(run.req.id), "task": int(run.task),
                           "node": node, "recipient_function": recipient, "donor_function": donor_f,
                           "donor_instance_index": int(donor_index),
                           "native_destination": native_dest,
                           "cold_start_s": float(sim.cold_start[recipient]),
                           "weighted_capacity_before": before_used, "weighted_capacity_after": after_used,
                           "n_forced_conversions": 1,
                           "intervention_point": "F7 Sol.rnode before Sim.apply_solution"})
    elif action == "native-equivalent":
        if native_dest != int(state["native_moved_destination"]):
            raise RuntimeError("native-equivalent control did not reproduce F7's planned destination")
        replay_log.append({"action": action, "request_id": int(run.req.id), "task": int(run.task),
                           "destination": native_dest,
                           "intervention": "none; unchanged F7 solution is applied"})
    else:
        raise ValueError(f"unknown action: {action}")


@contextmanager
def transfer_only_accounting():
    """Retain the HOST-1 transfer counters without scanning all instances at every event."""
    original = _Sim._res_step
    _Sim._res_step = lambda _sim, _when: None
    try:
        yield
    finally:
        _Sim._res_step = original


def _run_f7(seed, *, target=None, action=None, pilot=False):
    holder, replay_log, sample_counts = {}, [], {
        "mover_passes_in_window": 0, "queued_task_decisions": 0,
        "unique_queued_tasks": set(), "same_host_move_candidates": 0,
        "cross_host_move_candidates": 0, "local_conversion_candidates": 0,
        "move_opportunities": 0, "same_host_move_opportunities": 0,
        "cross_host_move_opportunities": 0, "three_way_opportunities": 0,
        "move_and_convert": 0, "native_moves": 0,
        "simple_rule_proposals": 0, "native_same_proposal": 0,
    }
    samples, native_move_states, per_pass, forced_count = {}, {}, [], 0
    native_systems = donor.controller_check.systems
    native_scenario, native_out = donor.scenario, donor.OUT

    def checked(requested):
        sc, sampler, initial = native_scenario(int(requested))
        if int(requested) != int(seed):
            raise RuntimeError("scenario seed changed during run")
        if not pilot:
            row = reserved_row(seed)
            if row is None or (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
                    int(row["trace_row"]), int(row["trace_offset_min"])):
                raise RuntimeError("scenario does not match frozen reservation")
        return sc, sampler, initial

    def systems(arm):
        builder, warmup, sim_cls = native_systems(arm)
        def capture_builder(*args, **kwargs):
            sim, adj = builder(*args, **kwargs)
            holder["sim"], holder["adj"] = sim, adj
            sim.trace = {"tasks": [], "reqs": []}
            sim._task_move_events = []
            native_relocate = sim.relocate

            def tracked_relocate(_sim, run, destination):
                source, destination = int(run.node), int(destination)
                forced_key = getattr(_sim, "_study_forced_route", None)
                is_forced = forced_key == (int(run.req.id), int(run.task))
                reason = ("forced-study-move" if is_forced else
                          getattr(_sim, "_task_move_action_reason", None) or "native-f7")
                row = {"time_s": float(_sim.now), "request_id": int(run.req.id),
                       "task": int(run.task), "function": int(run.f), "source": source,
                       "destination": destination, "reason": reason,
                       "input_mb": float(sum(run.sizes)), "run_move_count_before": int(run.n_moves)}
                before_state = float(_sim.__dict__.get("_tr_state_mb", 0.0))
                before_cross = float(_sim.__dict__.get("_tr_cross_host_mb", 0.0))
                before_n_moved = int(_sim.n_moved)
                result = native_relocate(run, destination)
                row.update(state_mb_accounted=float(_sim.__dict__.get("_tr_state_mb", 0.0)) - before_state,
                           cross_host_mb_accounted=float(_sim.__dict__.get("_tr_cross_host_mb", 0.0)) - before_cross,
                           n_moved_delta=int(_sim.n_moved) - before_n_moved)
                row["transfer_delay_s"] = float(_sim.move_cost) * sum(
                    float(_sim.net.stt(size, source, destination)) for size in run.sizes)
                if row["n_moved_delta"] != 1:
                    raise RuntimeError("one relocate call did not increment the move counter exactly once")
                if is_forced and abs(row["state_mb_accounted"] - row["input_mb"]) > 1e-8:
                    raise RuntimeError("relocation did not charge each input state exactly once")
                _sim._task_move_events.append(row)
                return result

            sim.relocate = MethodType(tracked_relocate, sim)
            native_apply = sim.apply_solution

            def tracked_apply(_sim, solution):
                nonlocal forced_count
                if solution is None or not (WARMUP_S - EPS <= _sim.now < DURATION_S - EPS):
                    return native_apply(solution)
                pass_no = len(per_pass)
                routes = _solution_route_map(solution)
                incoming_idx = _incoming_index(_sim)
                donor_cache, score_sol = {}, Sol(_sim)
                queued_this_pass = 0

                # The decision record is read from the exact route map that Sim.apply_solution
                # is about to execute. The earlier sampler's separate queue traversal missed
                # this linkage on a consumed parity trace.
                for run in _ordered_queued_runs(_sim):
                    queued_this_pass += 1
                    sample_counts["queued_task_decisions"] += 1
                    sample_counts["unique_queued_tasks"].add((int(run.req.id), int(run.task)))
                    key = (int(run.req.id), int(run.task))
                    native_destination = routes.get(key, int(run.node))
                    has_native_move = native_destination != int(run.node)
                    if has_native_move:
                        sample_counts["native_moves"] += 1

                    nodes = _feasible_move_nodes(_sim, run, solution, native_destination)
                    has_same = any(int(_sim.net.hosts[n]) == int(_sim.net.hosts[int(run.node)]) for n in nodes)
                    has_cross = any(int(_sim.net.hosts[n]) != int(_sim.net.hosts[int(run.node)]) for n in nodes)
                    sample_counts["same_host_move_candidates"] += sum(
                        int(_sim.net.hosts[n]) == int(_sim.net.hosts[int(run.node)]) for n in nodes)
                    sample_counts["cross_host_move_candidates"] += sum(
                        int(_sim.net.hosts[n]) != int(_sim.net.hosts[int(run.node)]) for n in nodes)
                    donor_key = (int(run.node), int(run.f))
                    if donor_key not in donor_cache:
                        donor_cache[donor_key] = choose_local_donor(_sim, *donor_key)
                    local_donor = donor_cache[donor_key]
                    if local_donor is not None:
                        df, node = int(local_donor["function"]), int(run.node)
                        used = float(solution.cnt[:, node] @ _sim.sc.fw)
                        after = used - float(_sim.sc.fw[df]) + float(_sim.sc.fw[int(run.f)])
                        if (int(solution.cnt[df, node]) < 1 or int(solution.cnt[df].sum()) < 2
                                or after > float(_sim.sc.ecc[node]) + EPS):
                            local_donor = None

                    has_move, has_convert = bool(nodes), local_donor is not None
                    sample_counts["local_conversion_candidates"] += int(has_convert)
                    sample_counts["move_opportunities"] += int(has_move)
                    sample_counts["same_host_move_opportunities"] += int(has_same)
                    sample_counts["cross_host_move_opportunities"] += int(has_cross)
                    sample_counts["move_and_convert"] += int(has_move and has_convert)
                    sample_counts["three_way_opportunities"] += int(has_move and has_convert)
                    q_len = len(_sim.queue[int(run.node)][int(run.f)])
                    stratum = (("early" if _sim.now < WARMUP_S + MEASURE_S / 2 else "late")
                               + (":ordinary" if q_len == 1 else ":burst"))
                    is_target = (target is not None and key ==
                                 (int(target["request_id"]), int(target["task"])))
                    parity_candidate = has_native_move and not native_move_states
                    if not (((has_move or has_convert) and
                             (stratum not in samples or is_target)) or parity_candidate):
                        continue

                    move = move_options(_sim, run, incoming_idx, score_sol=score_sol,
                                        layout_sol=solution)
                    state = _decision_state(_sim, pass_no, run, move, local_donor,
                                            native_destination=native_destination, solution=solution,
                                            score_sol=score_sol)
                    if has_native_move and not native_move_states:
                        state["native_move_events"].append({
                            "destination": int(native_destination), "source": int(run.node),
                            "move_route_present_in_solution": True,
                        })
                        native_move_states[state["state_id"]] = safe(state)
                    if move["policy_action"] == "move":
                        sample_counts["simple_rule_proposals"] += 1
                        if native_destination == int(move["policy_move"]["node"]):
                            sample_counts["native_same_proposal"] += 1
                    if state["eligible_action"] and stratum not in samples:
                        samples[stratum] = safe(state)
                    if not is_target:
                        continue
                    for field in ("event_prefix_hash", "observable_state_hash"):
                        if state[field] != target[field]:
                            raise RuntimeError(f"replayed decision mismatch: {field}")
                    if state["observable_state"] != target["observable_state"]:
                        raise RuntimeError("observable state or exact F7 route map differs at replay decision")
                    _apply_solution_action(_sim, solution, state, action, replay_log)
                    forced_count += 1
                    if action.startswith("move-"):
                        entry = replay_log[-1]
                        _sim._study_forced_route = (int(run.req.id), int(run.task))
                        _sim._study_pending_route = {"request_id": int(run.req.id), "task": int(run.task),
                                                     "destination": int(entry["destination"]),
                                                     "log_index": len(replay_log) - 1}

                native_routes = [{"request_id": int(r.req.id), "task": int(r.task),
                                  "source": int(r.node), "destination": int(k)}
                                 for r, k in solution.rnode.items() if int(k) != int(r.node)]
                per_pass.append({"time_s": float(_sim.now), "pass_ordinal": pass_no,
                                 "queued_tasks": queued_this_pass,
                                 "native_solution_moves": native_routes})
                event_start = len(_sim._task_move_events)
                result = native_apply(solution)
                pending = getattr(_sim, "_study_pending_route", None)
                if pending is not None:
                    key = (int(pending["request_id"]), int(pending["task"]))
                    moves = [row for row in _sim._task_move_events[event_start:]
                             if (row["request_id"], row["task"]) == key]
                    if len(moves) != 1 or moves[0]["destination"] != int(pending["destination"]):
                        raise RuntimeError("selected task did not receive exactly the forced route")
                    move_row = moves[0]
                    entry = replay_log[int(pending["log_index"])]
                    entry.update({"transfer_mb_observed": move_row["state_mb_accounted"],
                                  "cross_host_mb_observed": move_row["cross_host_mb_accounted"],
                                  "n_forced_relocations": 1})
                    _sim._study_forced_route = None
                    _sim._study_pending_route = None
                return result

            sim.apply_solution = MethodType(tracked_apply, sim)
            return sim, adj
        return capture_builder, warmup, sim_cls

    donor.scenario, donor.OUT, donor.controller_check.systems = checked, OUT, systems
    try:
        with transfer_only_accounting():
            result = donor.run_arm(int(seed), "f7")
        sim, adj = holder["sim"], holder["adj"]
        if target is not None and forced_count != 1:
            raise RuntimeError(f"target decision reached {forced_count} times, expected once")
        req_rows = list(sim.request_log)
        ids = [int(row[0]) for row in req_rows]
        if len(set(ids)) != len(ids):
            raise RuntimeError("duplicate request IDs in run")
        if result["metrics"]["n_unfinished"] != 0 or result["metrics"]["n_completed"] != result["metrics"]["n_arrived"]:
            raise RuntimeError("run has an incomplete request cohort")
        if result["metrics"]["n_moved"] != len(sim._task_move_events):
            raise RuntimeError("move event trace does not match simulator move count")
        if target is None and not native_move_states:
            raise RuntimeError("F7 applied no native queued-task route in the measured window")
        return {
            "study": "f7-task-move-v1", "seed": int(seed), "result": result,
            "request_log": req_rows, "task_trace": sim.trace["tasks"],
            "move_events": sim._task_move_events, "mover_passes": per_pass,
            "opportunity_counts": {**{k: v for k, v in sample_counts.items() if k != "unique_queued_tasks"},
                                   "unique_queued_tasks": len(sample_counts["unique_queued_tasks"])},
            "sampled_states": samples, "replay_log": replay_log,
            "native_move_states": native_move_states,
            "forced_action_count": forced_count,
            "scenario": result["scenario"], "metrics": result["metrics"],
            "service_draw_hash": result["service_draw_hash"],
            "completed_request_ids": sorted(ids),
            "relayouts": [dict(x) for x in adj.log],
            "sim_invariants_passed": True,
        }
    finally:
        donor.scenario, donor.OUT, donor.controller_check.systems = native_scenario, native_out, native_systems


def _metric_subset(metrics):
    return {key: metrics.get(key) for key in METRIC_KEYS}


def check_native_parity(reference, observed):
    for key in ("arrivals_hash", "initial_layout_hash", "trace_row", "trace_offset_min", "network_model", "capacity_model"):
        if reference["scenario"].get(key) != observed["scenario"].get(key):
            raise RuntimeError(f"native parity mismatch: scenario {key}")
    if reference["service_draw_hash"] != observed["service_draw_hash"]:
        raise RuntimeError("native parity mismatch: service draws")
    if _metric_subset(reference["metrics"]) != _metric_subset(observed["metrics"]):
        raise RuntimeError("native parity mismatch: event hash or summary metrics")
    if reference.get("completed_request_ids") and reference["completed_request_ids"] != observed["completed_request_ids"]:
        raise RuntimeError("native parity mismatch: request cohort")


def _write_gzip(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"refusing to overwrite {path}")
    tmp = path.with_suffix(path.suffix + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as stream:
        json.dump(safe(value), stream, allow_nan=False, separators=(",", ":"))
        stream.write("\n")
    tmp.replace(path)


def _status_path(seed, label):
    return STAGE4 / f"s{int(seed)}" / f"{label}.status.json"


def run_capture(seed):
    verify()
    seed = int(seed)
    if reserved_row(seed) is None:
        raise ValueError("capture seed is not reserved")
    out = STAGE4 / f"s{seed}" / "native-capture.json.gz"
    if out.exists():
        value = _load_gz(out)
        if value.get("freeze_sha256") != sha(FREEZE) or value.get("stage") != "observer-capture":
            raise RuntimeError(f"existing capture does not match the frozen run: {out}")
        return value
    status = _status_path(seed, "native-capture")
    atomic_json(status, {"seed": seed, "state": "running", "stage": "observer-capture",
                         "started_epoch_s": time.time()})
    started = time.monotonic()
    old = signal.signal(signal.SIGALRM, lambda _s, _f: (_ for _ in ()).throw(TimeoutError("45-minute cell cap")))
    signal.alarm(2700)
    try:
        value = _run_f7(seed)
        value.update({"freeze_sha256": sha(FREEZE), "wall_s": time.monotonic() - started,
                      "stage": "observer-capture"})
        _write_gzip(out, value)
        atomic_json(status, {"seed": seed, "state": "complete", "stage": "observer-capture",
                             "wall_s": value["wall_s"], "sampled_states": len(value["sampled_states"])})
        return value
    except BaseException as exc:
        atomic_json(status, {"seed": seed, "state": "failed", "stage": "observer-capture",
                             "error": f"{type(exc).__name__}: {exc}"})
        raise
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def run_action(seed, state_id, action):
    verify()
    seed = int(seed)
    capture_path = STAGE4 / f"s{seed}" / "native-capture.json.gz"
    with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
        capture = json.load(stream)
    target = next((row for row in capture["sampled_states"].values() if row["state_id"] == state_id), None)
    if target is None:
        raise ValueError("state_id is absent from the frozen native capture")
    if action not in ("move-same-host", "move-cross-host", "convert", "native-equivalent"):
        raise ValueError("unsupported replay action")
    path = STAGE4 / f"s{seed}" / f"{state_id[:12]}.{action}.json.gz"
    if path.exists():
        value = _load_gz(path)
        if (value.get("freeze_sha256") != sha(FREEZE) or value.get("state_id") != state_id
                or value.get("action") != action):
            raise RuntimeError(f"existing branch does not match the frozen replay: {path}")
        return value
    status = _status_path(seed, f"{state_id[:12]}-{action}")
    atomic_json(status, {"seed": seed, "state": "running", "stage": "matched-replay",
                         "action": action, "state_id": state_id, "started_epoch_s": time.time()})
    started = time.monotonic()
    old = signal.signal(signal.SIGALRM, lambda _s, _f: (_ for _ in ()).throw(TimeoutError("45-minute replay cap")))
    signal.alarm(2700)
    try:
        value = _run_f7(seed, target=target, action=action)
        if value["scenario"] != capture["scenario"]:
            raise RuntimeError("replay scenario metadata differs from capture")
        if value["service_draw_hash"] != capture["service_draw_hash"]:
            raise RuntimeError("replay keyed service-draw hash differs")
        if value["completed_request_ids"] != capture["completed_request_ids"]:
            raise RuntimeError("replay completed request cohort differs")
        if value["metrics"]["n_unfinished"] != 0:
            raise RuntimeError("replay has unfinished requests")
        if action == "native-equivalent":
            check_native_parity(capture, value)
        value.update({"freeze_sha256": sha(FREEZE), "baseline_event_hash": capture["metrics"]["event_hash"],
                      "baseline_metrics": capture["metrics"], "action": action,
                      "state_id": state_id, "wall_s": time.monotonic() - started,
                      "native_prefix_matched": True})
        _write_gzip(path, value)
        atomic_json(status, {"seed": seed, "state": "complete", "stage": "matched-replay",
                             "action": action, "state_id": state_id,
                             "wall_s": value["wall_s"], "event_hash": value["metrics"]["event_hash"]})
        return value
    except BaseException as exc:
        atomic_json(status, {"seed": seed, "state": "failed", "stage": "matched-replay",
                             "action": action, "state_id": state_id,
                             "error": f"{type(exc).__name__}: {exc}"})
        raise
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def parity_pilot():
    verify(allow_pilot=True)
    report = {"study": "f7-task-move-v1", "pilot_attempt": 5,
              "pilot_seed": PARITY_SEED, "consumed_trace_only": True,
              "fresh_outcomes_opened": False, "state": "running",
              "capture_hook": "Sim.apply_solution entry; exact Sol.rnode keyed by (request_id, task)"}
    try:
        reference = donor.run_arm(PARITY_SEED, "f7")
        observed = _run_f7(PARITY_SEED, pilot=True)
        ref = {"scenario": reference["scenario"], "metrics": reference["metrics"],
               "service_draw_hash": reference["service_draw_hash"]}
        check_native_parity(ref, observed)
        targets = list(observed.get("native_move_states", {}).values())
        if not targets:
            raise RuntimeError("no native moved task was captured from the exact Sol.rnode route map")
        target = targets[0]
        control = _run_f7(PARITY_SEED, target=target, action="native-equivalent", pilot=True)
        check_native_parity(observed, control)
        conversion_state = next((s for s in observed["sampled_states"].values()
                                 if s.get("local_donor") is not None), None)
        if conversion_state is None:
            raise RuntimeError("consumed pilot has no feasible local donor for identity validation")
        conversion = _run_f7(PARITY_SEED, target=conversion_state, action="convert", pilot=True)
        if conversion["forced_action_count"] != 1 or not conversion["sim_invariants_passed"]:
            raise RuntimeError("consumed local-conversion identity pilot failed its action/invariant gate")
        report.update({"state": "passed", "unmodified_vs_instrumented_match": True,
                       "native_equivalent_move_match": True,
                       "local_conversion_identity_check": True,
                       "local_conversion_state_id": conversion_state["state_id"],
                       "local_conversion_metrics_consumed_trace_only": conversion["metrics"],
                       "event_hash": observed["metrics"]["event_hash"],
                       "p99_s": observed["metrics"]["p99_makespan"],
                       "n_native_moves": observed["opportunity_counts"]["native_moves"],
                       "state_id": target["state_id"],
                       "native_move": target["native_move_events"][0]})
        atomic_json(OUT / "parity-pilot-v5.json", report)
        print(json.dumps(report, indent=2))
    except BaseException as exc:
        report.update({"state": "failed", "error": f"{type(exc).__name__}: {exc}"})
        atomic_json(OUT / "parity-pilot-attempt5.json", report)
        raise


def run_all_captures():
    verify()
    rows = reservation()["stage4_replays"]
    for row in rows:
        run_capture(int(row["seed"]))


def run_all_replays():
    verify()
    for row in reservation()["stage4_replays"]:
        seed = int(row["seed"])
        path = STAGE4 / f"s{seed}" / "native-capture.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            capture = json.load(stream)
        for state in capture["sampled_states"].values():
            actions = []
            if state["move_options"]["best_by_host"].get("same-host"):
                actions.append("move-same-host")
            if state["move_options"]["best_by_host"].get("cross-host"):
                actions.append("move-cross-host")
            if state.get("local_donor"):
                actions.append("convert")
            for action in actions:
                run_action(seed, state["state_id"], action)


def _load_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def summarize():
    verify()
    outdir = ROOT / "output/data-analysis/f7-task-move-vs-convert-v5"
    outdir.mkdir(parents=True, exist_ok=True)
    opportunity_rows, replay_rows = [], []
    for row in reservation()["stage4_replays"]:
        seed = int(row["seed"])
        capture_path = STAGE4 / f"s{seed}" / "native-capture.json.gz"
        if not capture_path.exists():
            continue
        capture = _load_gz(capture_path)
        count = capture["opportunity_counts"]
        opportunity_rows.append({"seed": seed, "trace_row": row["trace_row"],
                                 "trace_offset_min": row["trace_offset_min"], **count,
                                 "mover_passes_in_window": len(capture["mover_passes"]),
                                 "sampled_states": len(capture["sampled_states"]),
                                 "native_p99_s": capture["metrics"]["p99_makespan"]})
        for state in capture["sampled_states"].values():
            native_req = {int(x[0]): (float(x[1]), float(x[2])) for x in capture["request_log"]}
            tail_cutoff = float(capture["metrics"]["p99_makespan"])
            branches = []
            sid = state["state_id"]
            for path in sorted((STAGE4 / f"s{seed}").glob(f"{sid[:12]}.*.json.gz")):
                branch = _load_gz(path)
                req = {int(x[0]): (float(x[1]), float(x[2])) for x in branch["request_log"]}
                if req.keys() != native_req.keys() or any(req[k][0] != native_req[k][0] for k in req):
                    raise RuntimeError(f"request cohort/arrival mismatch: {path.name}")
                spans = [req[k][1] - native_req[k][1] for k in native_req]
                outcomes = {
                    "workflow_wins": sum(x < -1e-12 for x in spans),
                    "workflow_ties": sum(abs(x) <= 1e-12 for x in spans),
                    "workflow_losses": sum(x > 1e-12 for x in spans),
                    "largest_loss_s": max([0.0] + spans),
                    "tail_entrants": sum(native_req[k][1] <= tail_cutoff < req[k][1] for k in req),
                    "tail_exits": sum(req[k][1] <= tail_cutoff < native_req[k][1] for k in req),
                }
                category = branch["action"]
                p99_delta = float(branch["metrics"]["p99_makespan"]) - float(capture["metrics"]["p99_makespan"])
                replay_rows.append({"seed": seed, "state_id": sid, "stratum": state["stratum"],
                                    "request_id": state["request_id"], "task": state["task"],
                                    "node": state["node"], "action": category,
                                    "native_moved_same_task": state["native_moved_destination"] is not None,
                                    "native_destination": state["native_moved_destination"],
                                    "simple_rule_action": state["move_options"]["policy_action"],
                                    "simple_rule_destination": (None if state["move_options"]["policy_move"] is None
                                                                 else state["move_options"]["policy_move"]["node"]),
                                    "action_destination": branch.get("replay_log", [{}])[0].get("destination"),
                                    "native_p99_s": capture["metrics"]["p99_makespan"],
                                    "action_p99_s": branch["metrics"]["p99_makespan"],
                                    "p99_delta_s": p99_delta,
                                    "p99_delta_rel": p99_delta / max(1e-12, capture["metrics"]["p99_makespan"]),
                                    "material_result": "tie" if abs(p99_delta) < MATERIAL_P99_REL * capture["metrics"]["p99_makespan"] else ("harm" if p99_delta > 0 else "win"),
                                    "cross_host_mb_per_completion": float(branch["result"].get("resources", {}).get("cross_host_mb", 0.0)) / max(1, branch["metrics"]["n_completed"]),
                                    "same_host_mb_per_completion": float(branch["result"].get("resources", {}).get("same_host_mb", 0.0)) / max(1, branch["metrics"]["n_completed"]),
                                    "n_moved": branch["metrics"].get("n_moved"), **outcomes})
                branches.append(category)
    for name, rows in (("opportunities.csv", opportunity_rows), ("matched-replays.csv", replay_rows)):
        if rows:
            import csv
            fields = list(dict.fromkeys(key for item in rows for key in item))
            with (outdir / name).open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=fields)
                writer.writeheader(); writer.writerows(rows)
    traces = {}
    for row in opportunity_rows:
        traces[str(row["seed"])] = {"mover_passes": row["mover_passes_in_window"],
                                     "queued_task_decisions": row["queued_task_decisions"],
                                     "unique_queued_tasks": row["unique_queued_tasks"],
                                     "sampled_states": row["sampled_states"]}
    policy_rows = [r for r in replay_rows if r["action"].startswith("move-")
                   and r["simple_rule_action"] == "move"
                   and r["action_destination"] == r["simple_rule_destination"]]
    policy_wins = [r for r in policy_rows if r["material_result"] == "win"]
    policy_harms = [r for r in policy_rows if r["material_result"] == "harm"]
    win_seeds, harm_seeds = {r["seed"] for r in policy_wins}, {r["seed"] for r in policy_harms}
    traces_with_move = {r["seed"] for r in opportunity_rows
                        if r["cross_host_move_candidates"] + r["same_host_move_candidates"] > 0}
    advance = (len(traces_with_move) >= 3 and len(win_seeds) >= 2 and len(policy_wins) >= 2
               and len(policy_harms) <= len(policy_wins))
    expected_replays = []
    for reserved in reservation()["stage4_replays"]:
        seed = int(reserved["seed"])
        capture_path = STAGE4 / f"s{seed}" / "native-capture.json.gz"
        if not capture_path.exists():
            continue
        capture = _load_gz(capture_path)
        for state in capture["sampled_states"].values():
            sid = state["state_id"]
            if state["move_options"]["best_by_host"].get("same-host"):
                expected_replays.append((seed, sid, "move-same-host"))
            if state["move_options"]["best_by_host"].get("cross-host"):
                expected_replays.append((seed, sid, "move-cross-host"))
            if state.get("local_donor"):
                expected_replays.append((seed, sid, "convert"))
    complete_replays = 0
    for seed, sid, action in expected_replays:
        path = STAGE4 / f"s{seed}" / f"{sid[:12]}.{action}.json.gz"
        if path.exists():
            branch = _load_gz(path)
            if (branch.get("freeze_sha256") != sha(FREEZE)
                    or branch.get("state_id") != sid or branch.get("action") != action):
                raise RuntimeError(f"saved branch failed frozen identity check: {path}")
            complete_replays += 1
    captures_complete = len(opportunity_rows) == len(reservation()["stage4_replays"])
    replays_complete = complete_replays == len(expected_replays)
    summary = {
        "stage4_complete_trace_captures": len(opportunity_rows),
        "sampled_state_count": sum(x["sampled_states"] for x in opportunity_rows),
        "expected_replay_branch_count": len(expected_replays),
        "complete_replay_branch_count": complete_replays,
        "replay_branch_count": len(replay_rows),
        "material_wins": sum(x["material_result"] == "win" for x in replay_rows),
        "material_harms": sum(x["material_result"] == "harm" for x in replay_rows),
        "ties": sum(x["material_result"] == "tie" for x in replay_rows),
        "trace_opportunities": traces,
        "advance_to_stage5": bool(advance),
        "captures_complete": captures_complete,
        "replays_complete": replays_complete,
        "advance_rule": "at least one feasible move on >=3/4 traces and >=2 material move-vs-native P99 wins across >=2 traces, with no more material harms than wins",
        "formal_evaluation_opened": False,
        "decision": ("advance to Stage 5" if advance and captures_complete and replays_complete else
                     "stop: the registered move-policy gate did not pass"
                     if captures_complete and replays_complete else
                     "await remaining captures or matched replay branches"),
    }
    atomic_json(outdir / "summary.json", summary)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("freeze", "verify", "pilot", "capture", "captures",
                                               "replay", "replays", "summary"))
    parser.add_argument("--seed", type=int)
    parser.add_argument("--state-id")
    parser.add_argument("--action")
    args = parser.parse_args()
    if args.command == "freeze":
        freeze()
    elif args.command == "verify":
        verify(); print("freeze valid")
    elif args.command == "pilot":
        parity_pilot()
    elif args.command == "capture":
        if args.seed is None:
            parser.error("capture requires --seed")
        run_capture(args.seed)
    elif args.command == "captures":
        run_all_captures()
    elif args.command == "replay":
        if args.seed is None or not args.state_id or not args.action:
            parser.error("replay requires --seed, --state-id and --action")
        run_action(args.seed, args.state_id, args.action)
    elif args.command == "replays":
        run_all_replays()
    else:
        summarize()


if __name__ == "__main__":
    main()
