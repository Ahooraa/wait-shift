"""Fresh-trace, observer-only validation of F7 shuffle convergence warnings."""
from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import signal
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from dfps import sim as sim_module  # noqa: E402
from dfps.sim import BUSY  # noqa: E402
from dfps.solution import Sol  # noqa: E402
from testbed.diag import conversion_capture_policy, f7_conversion_replication as replication  # noqa: E402
from testbed.diag import f7_donor_swap as donor  # noqa: E402

OUT = ROOT / "results/host-network/f7-shuffle-convergence-v1"
RESERVATION = OUT / "trace-reservation.json"
PROTOCOL = ROOT / "knowledge/synthesis/f7-shuffle-convergence-early-warning.md"
FREEZE = OUT / "implementation-freeze.json"
APP = "660.map-reduce"
WARMUP_S = 60.0
DURATION_S = 960.0
MEASURE_S = 900.0
MAX_DRAIN_S = 600.0
MAX_CELL_S = 45 * 60
EPS = 1e-9

SOURCE_FILES = tuple(sorted(set((
    "dfps/controllers.py dfps/dispatchers.py dfps/matching.py dfps/model.py "
    "dfps/network.py dfps/o3s.py dfps/queueing.py dfps/sim.py dfps/solution.py "
    "testbed/controller_check.py testbed/frozen_live.py testbed/sebs_scenario.py "
    "testbed/sebs_profiles.json testbed/network_profiles/host1-lan-120.json "
    "data/traces_cache/F1_dev_top200_devsel.npy "
    "testbed/diag/f7_donor_swap.py testbed/diag/f7_workflow_donor.py "
    "testbed/diag/f7_node_join_capacity.py testbed/diag/f7_node_join_bottleneck_v1.py "
    "testbed/diag/conversion_capture_policy.py testbed/diag/conversion_recorder.py "
    "testbed/diag/conversion_replay_checks.py testbed/diag/f7_conversion_replication.py "
    "testbed/diag/reserve_f7_shuffle_convergence.py testbed/diag/f7_shuffle_convergence.py "
    "tests/test_f7_shuffle_convergence.py knowledge/synthesis/f7-shuffle-convergence-early-warning.md"
).split())))


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_hash(value) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def read_reservation():
    data = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if data.get("study") != "f7-shuffle-convergence-v1" or not data.get("metadata_only"):
        raise RuntimeError("fresh metadata-only reservation is missing or malformed")
    if len(data.get("traces", [])) != 4:
        raise RuntimeError("expected exactly four reserved traces")
    return data


def freeze():
    if FREEZE.exists() or list((OUT / "cells").glob("*.json.gz")):
        raise FileExistsError("refusing to overwrite an existing freeze or outcome")
    manifest = read_reservation()
    data = {
        "study": "f7-shuffle-convergence-v1",
        "reservation_sha256": sha(RESERVATION),
        "protocol_sha256": sha(PROTOCOL),
        "source_sha256": {name: sha(ROOT / name) for name in SOURCE_FILES},
        "python": platform.python_version(), "numpy": np.__version__,
        "trace_seeds": [int(x["seed"]) for x in manifest["traces"]],
        "created_before_fresh_outcomes": True,
        "formal_evaluation_opened": False,
    }
    atomic_json(FREEZE, data)
    print(json.dumps({"freeze": str(FREEZE), "sources": len(SOURCE_FILES),
                      "seeds": data["trace_seeds"]}, indent=2), flush=True)


def verify_frozen():
    data = json.loads(FREEZE.read_text(encoding="utf-8"))
    if not data.get("created_before_fresh_outcomes"):
        raise RuntimeError("implementation was not frozen before fresh outcomes")
    if data.get("reservation_sha256") != sha(RESERVATION) or data.get("protocol_sha256") != sha(PROTOCOL):
        raise RuntimeError("reservation or preregistration changed after freeze")
    for name, expected in data["source_sha256"].items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"frozen source changed: {name}")
    return data


def measurement_quartile(t: float) -> int | None:
    if not WARMUP_S <= float(t) < DURATION_S:
        return None
    width = MEASURE_S / 4.0
    return min(3, int((float(t) - WARMUP_S) // width))


def queue_bucket(distinct_workflows: int) -> int | None:
    n = int(distinct_workflows)
    return min(3, n) if n >= 1 else None


def estimate_remaining(history, age_s: float, profile_mean_s: float):
    """Past-only conditional residual mean, with frozen fallback hierarchy."""
    age = max(0.0, float(age_s))
    durations = [float(x) for x in history if float(x) > age]
    if durations:
        return float(np.mean([x - age for x in durations])), "conditional_residual", len(durations)
    prior = [float(x) for x in history]
    if prior:
        return float(np.mean(prior)), "past_mean_fallback", len(prior)
    return float(profile_mean_s), "profile_mean_fallback", 0


def _function_names(sim):
    return list(sim.sc.meta.get("function_names", []))


def _running_tasks(sim):
    running = {}
    for k in range(sim.N):
        for f in range(sim.F):
            for ins in sim.inst[k][f]:
                run = ins.run
                if ins.state == BUSY and run is not None:
                    running[(int(run.req.id), int(run.task))] = {
                        "node": int(k), "function": int(f),
                        "elapsed_s": max(0.0, float(sim.now - run.t_start)),
                    }
    return running


class EarlyWarningObserver:
    """Counts and samples decision-time signals, then always forces keep."""
    latest = None

    def __init__(self, target=None, forced_action=None):
        self.ordinal = 0
        self.target = target
        self.forced_action = forced_action
        self.opportunities = 0
        self.by_stratum = {f"q{q}:w{w}": 0 for q in range(4) for w in (1, 2, 3)}
        self.samples = {}
        # Compatibility with the shared capture runner's result envelope.
        self.selected = self.samples
        self.counts = self.by_stratum
        self.forced_action_count = 0
        self.replayed_decision = None
        self.completed_durations = defaultdict(list)
        self.completed_tasks = defaultdict(set)
        self.ready_events = defaultdict(list)
        self.start_events = defaultdict(list)
        self.move_events = defaultdict(list)
        self._native = {}
        EarlyWarningObserver.latest = self

    def attach(self, sim):
        self.sim = sim
        self.map_function = next((i for i, name in enumerate(_function_names(sim))
                                  if str(name).endswith("/map")), None)
        self.shuffle_function = next((i for i, name in enumerate(_function_names(sim))
                                      if str(name).endswith("/shuffle")), None)
        if self.map_function is None or self.shuffle_function is None:
            raise RuntimeError("MapReduce map/shuffle functions not found in scenario metadata")

        native_done = sim._ev_done
        native_enqueue = sim._enqueue
        native_start = sim._start
        native_relocate = sim.relocate

        # These are functions stored on the instance, so Python does not bind `self`.
        def observed_done(ins, token, c):
            run = ins.run
            if run is not None:
                req_id, task, function = int(run.req.id), int(run.task), int(run.f)
                elapsed = max(0.0, float(self.sim.now - run.t_start))
                self.completed_durations[function].append(elapsed)
                self.completed_tasks[req_id].add(task)
            return native_done(ins, token, c)

        def observed_enqueue(run, node):
            result = native_enqueue(run, node)
            if run.t_first is not None:
                key = (int(run.req.id), int(run.task))
                self.ready_events[key].append({"time_s": float(self.sim.now),
                                               "node": int(run.node),
                                               "first_ready": len(self.ready_events[key]) == 0})
            return result

        def observed_start(ins, run):
            result = native_start(ins, run)
            self.start_events[(int(run.req.id), int(run.task))].append({
                "time_s": float(self.sim.now), "node": int(ins.node)})
            return result

        def observed_relocate(run, new_node):
            self.move_events[(int(run.req.id), int(run.task))].append({
                "time_s": float(self.sim.now), "from_node": int(run.node),
                "to_node": int(new_node)})
            return native_relocate(run, new_node)

        sim._ev_done = observed_done
        sim._enqueue = observed_enqueue
        sim._start = observed_start
        sim.relocate = observed_relocate
        self._native = {"done": native_done, "enqueue": native_enqueue,
                        "start": native_start, "relocate": native_relocate}

    def _forecast_tasks(self, sim, node: int, function: int, role: str,
                        running, next_relayout_s: float):
        items = []
        active = getattr(sim, "_active_workflow_tasks", {})
        for req_id, row in sorted(active.items()):
            req = row["req"]
            if req.plan is None:
                continue
            for task in sorted(row["not_started"]):
                task = int(task)
                if int(req.wf.ft[task]) != int(function):
                    continue
                assigned = row.get("assigned", {}).get(task, int(req.plan[task]))
                if int(assigned) != int(node):
                    continue
                pending = int(req.pending[task])
                if pending != 1:
                    continue
                running_parents = [int(p) for p in req.wf.parents[task]
                                   if (int(req_id), int(p)) in running]
                if len(running_parents) != 1:
                    items.append({"request_id": int(req_id), "task": task,
                                  "role": role, "forecastable": False,
                                  "reason": "one_input_remains_but_no_unique_running_parent",
                                  "pending_inputs": pending})
                    continue

                parent = running_parents[0]
                run_state = running[(int(req_id), parent)]
                parent_f = int(run_state["function"])
                age = float(run_state["elapsed_s"])
                mean = float(sim.exec_time[parent_f])
                residual, source, n_hist = estimate_remaining(
                    self.completed_durations[parent_f], age, mean)
                transfer_mb = float(req.wf.ss[(parent, task)])
                transfer_s = float(sim.net.stt(transfer_mb, int(run_state["node"]), int(node)))
                eta = residual + transfer_s
                items.append({
                    "request_id": int(req_id), "task": task, "role": role,
                    "forecastable": True, "missing_parent_task": parent,
                    "parent_function": parent_f, "parent_node": int(run_state["node"]),
                    "parent_elapsed_s": age, "service_residual_s": residual,
                    "service_estimator": source, "history_n": int(n_hist),
                    "profile_mean_s": mean, "transfer_mb": transfer_mb,
                    "transfer_s": transfer_s, "eta_to_node_s": eta,
                    "time_to_nominal_relayout_s": max(0.0, float(next_relayout_s) - float(sim.now)),
                    "predicted_before_relayout": bool(float(sim.now) + eta <= float(next_relayout_s) + EPS),
                })
        return items

    def _snapshot(self, sim, node, function, run, policy_state, q_ids, feasible_donors,
                  candidate_scores, quartile, bucket, running, forecasts, donor_pressure,
                  next_relayout):
        graph = sim.sc.workflows[0]
        active = []
        histories = {}
        for req_id, row in sorted(getattr(sim, "_active_workflow_tasks", {}).items()):
            req = row["req"]
            if req.plan is None:
                continue
            active.append({
                "request_id": int(req_id), "arrival_s": float(req.t_arr),
                "not_started": sorted(map(int, row["not_started"])),
                "assigned_nodes": {str(k): int(v) for k, v in row.get("assigned", {}).items()},
                "plan_nodes": list(map(int, req.plan)),
                "pending_inputs": list(map(int, req.pending)),
                "completed_tasks": sorted(map(int, self.completed_tasks.get(int(req_id), ()))),
            })
        parent_functions = {int(req.wf.ft[p]) for row in getattr(sim, "_active_workflow_tasks", {}).values()
                            for req in [row["req"]] if req.plan is not None
                            for task in row["not_started"] for p in req.wf.parents[int(task)]}
        for f in sorted(parent_functions):
            histories[str(f)] = list(map(float, self.completed_durations[f]))
        queues = []
        for k in range(sim.N):
            for f in range(sim.F):
                if sim.queue[k][f]:
                    queues.append({"node": int(k), "function": int(f),
                                   "items": [[int(x.req.id), int(x.task), float(x.t_enq)]
                                             for x in sim.queue[k][f]]})
        candidate_inputs = []
        service = Sol(sim)
        input_mb = float(run.total)
        for k in range(sim.N):
            replicas = int(sim.cnt[int(function), k])
            room = float(sim.esc[k] - sim.storage_used[k])
            if int(k) == int(run.node):
                room += input_mb
            feasible = replicas > 0 and room + EPS >= input_mb
            if not feasible:
                continue
            q = sim.queue[k][int(function)]
            ahead = q.index(run) if run in q else len(q)
            service_s = float(service.service_estimate(int(function), int(k), int(ahead)))
            availability = sim.live_availability(int(function), int(k))
            incoming = []
            for req_id, row in sorted(getattr(sim, "_active_workflow_tasks", {}).items()):
                req = row["req"]
                if req.plan is None:
                    continue
                for task in row["not_started"]:
                    task = int(task)
                    assigned = int(row.get("assigned", {}).get(task, int(req.plan[task])))
                    if (assigned == int(k) and int(req.wf.ft[task]) == int(function)
                            and (int(req_id), task) != (int(run.req.id), int(run.task))
                            and int(req.pending[task]) > 0):
                        incoming.append({"request_id": int(req_id), "task": task,
                                         "pending_inputs": int(req.pending[task])})
            transfer_s = float(sum(sim.net.stt(size, int(run.node), int(k))
                                   for size in run.sizes))
            candidate_inputs.append({
                "node": int(k), "eligible": True, "replicas": replicas,
                "queue_length": len(q),
                "queued_workflows": len({int(x.req.id) for x in q}),
                "incoming_work": incoming,
                "busy_replica_ages_s": [float(a) for a, kind in availability if kind == BUSY],
                "live_availability_s_and_kind": [[float(a), int(kind)] for a, kind in availability],
                "input_transfer_s": transfer_s,
                "predicted_service_finish_s": service_s,
                "predicted_queue_wait_s": max(0.0, service_s - float(sim.exec_time[int(function)])),
                "predicted_finish_from_now_s": transfer_s + service_s,
            })
        busy = [{"request_id": req_id, "task": task, **state}
                for (req_id, task), state in sorted(running.items())]
        nodes = []
        for f, name in enumerate(_function_names(sim)):
            nodes.append({"function": int(f), "name": name,
                          "replicas_by_node": sim.cnt[f].astype(int).tolist()})
        value = {
            "time_s": float(sim.now), "measurement_quartile": int(quartile),
            "queued_distinct_workflows": sorted(map(int, q_ids)),
            "queued_task_ids": [[int(x.req.id), int(x.task)] for x in sim.queue[node][function]],
            "candidate_node": int(node), "target_function": int(function),
            "next_nominal_relayout_s": float(next_relayout),
            "host_by_node": None if sim.net.hosts is None else list(map(int, sim.net.hosts)),
            "node_capacity": list(map(float, sim.sc.ecc)),
            "function_weights": list(map(float, sim.sc.fw)), "functions": nodes,
            "workflow_graph": {"task_functions": list(map(int, graph.ft)),
                               "parents": [list(map(int, x)) for x in graph.parents],
                               "edges_mb": [[int(a), int(b), float(size)]
                                            for (a, b), size in sorted(graph.ss.items())]},
            "active_workflows": active, "nonempty_queues": queues, "busy_tasks": busy,
            "past_service_durations_by_function": histories,
            "feasible_donor_functions": list(map(int, feasible_donors)),
            "f7_candidate_scores": [{k: v for k, v in x.items() if k != "instance"}
                                    for x in candidate_scores],
            "eligible_nodes_and_inputs": candidate_inputs,
            "recipient_forecasts": forecasts, "donor_pressure": donor_pressure,
            "state_hash": None,
        }
        value["state_hash"] = canonical_hash(value)
        return value

    def __call__(self, sim, node, function, run, policy_state, scored):
        self.ordinal += 1
        self.opportunities += 1
        quartile = measurement_quartile(float(sim.now))
        if quartile is None:
            return [], False
        queue = sim.queue[int(node)][int(function)]
        q_ids = sorted({int(item.req.id) for item in queue})
        bucket = queue_bucket(len(q_ids))
        if bucket is None:
            return [], False
        self.by_stratum[f"q{quartile}:w{bucket}"] += 1

        donor_ids = sorted({int(item["donor_function"]) for item in scored})
        key = (quartile, bucket)
        if key not in self.samples:
            running = _running_tasks(sim)
            next_relayout = float(sim.adjuster.next_dec)
            recipient = self._forecast_tasks(sim, int(node), self.shuffle_function,
                                             "recipient", running, next_relayout)
            donor_pressure = []
            for donor_f in donor_ids:
                queued = sum(len(sim.queue[k][donor_f]) for k in range(sim.N))
                donor_tasks = self._forecast_tasks(sim, int(node), donor_f,
                                                   f"donor:{donor_f}", running, next_relayout)
                donor_pressure.append({
                    "donor_function": int(donor_f),
                    "local_replicas_before": int(sim.cnt[donor_f, int(node)]),
                    "local_replicas_after_conversion": int(sim.cnt[donor_f, int(node)]) - 1,
                    "cluster_replicas": int(sim.cnt[donor_f].sum()),
                    "queued_tasks_cluster": int(queued),
                    "planned_unstarted_workflows_local": len({x["request_id"] for x in donor_tasks}),
                    "ready_planned_tasks_local": sum(
                        1 for row in sim._active_workflow_tasks.values()
                        for task in row["not_started"]
                        if int(row["req"].wf.ft[int(task)]) == donor_f
                        and int(row["assigned"].get(int(task), row["req"].plan[int(task)])) == int(node)
                        and int(row["req"].pending[int(task)]) == 0),
                    "tasks_with_one_input_remaining": donor_tasks,
                })
            state = self._snapshot(sim, int(node), int(function), run, policy_state,
                                   q_ids, donor_ids, scored, quartile, bucket, running,
                                   recipient, donor_pressure, next_relayout)
            sample_id = hashlib.sha256(
                f"{self.ordinal}|{sim._hash.hexdigest()}|{state['state_hash']}".encode()
            ).hexdigest()
            self.samples[key] = {
                "sample_id": sample_id, "ordinal": int(self.ordinal),
                "event_prefix_hash": sim._hash.hexdigest(),
                "stratum": {"quartile": int(quartile), "queue_workflows": int(bucket)},
                "candidate_request_id": int(run.req.id), "candidate_task": int(run.task),
                "state": state,
            }
        # Observer-only: the tested F7 trajectory never performs a local conversion.
        return [], False


def _corrected_scenario(seed, original, *, pilot=False):
    entry = next((x for x in read_reservation()["traces"] if int(x["seed"]) == int(seed)), None)
    if not pilot and entry is None:
        raise ValueError(f"seed {seed} is outside the reserved split")

    def checked(requested):
        sc, sampler, initial = original(requested)
        actual = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
        expected = None if entry is None else (
            int(entry["trace_row"]), int(entry["trace_offset_min"]))
        if int(requested) != int(seed) or (not pilot and actual != expected):
            raise RuntimeError(f"reserved trace mismatch for seed {seed}: {actual} != {expected}")
        if (sc.network.model != "HOST-1" or sc.meta.get("capacity_model") != "CAP-W2"
                or sc.meta.get("apps") not in (None, [APP])):
            raise RuntimeError("scenario did not use MapReduce / HOST-1 / CAP-W2")
        return sc, sampler, initial
    return checked


def run_observer(seed, *, pilot=False):
    original_scenario = donor.scenario
    original_recorder = replication.conversion_recorder.Recorder
    original_install = conversion_capture_policy.install_capture_policy
    original_out = donor.OUT
    donor.scenario = _corrected_scenario(seed, original_scenario, pilot=pilot)
    donor.OUT = OUT
    replication.conversion_recorder.Recorder = EarlyWarningObserver
    observer_ref = {}

    def install_and_attach(sim):
        state = original_install(sim)
        observer = EarlyWarningObserver.latest
        observer.attach(sim)
        observer_ref["observer"] = observer
        return state

    conversion_capture_policy.install_capture_policy = install_and_attach
    try:
        value = replication.run_instrumented(int(seed), pilot=True)
        observer = observer_ref["observer"]
        value["observer"] = observer
        return value
    finally:
        donor.scenario = original_scenario
        donor.OUT = original_out
        replication.conversion_recorder.Recorder = original_recorder
        conversion_capture_policy.install_capture_policy = original_install


def _validate_pair(reference, observed):
    a, b = reference["result"], observed["result"]
    for key in ("scenario", "service_draw_hash", "service_draw_count"):
        if a.get(key) != b.get(key):
            raise RuntimeError(f"native/observer parity mismatch: {key}")
    am, bm = a["metrics"], b["metrics"]
    keys = ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
            "p50_makespan", "p99_makespan", "n_moved", "n_rerouted")
    for key in keys:
        if am.get(key) != bm.get(key):
            raise RuntimeError(f"native/observer parity mismatch: metrics.{key}")
    if reference["request_log"] != observed["request_log"]:
        raise RuntimeError("native/observer parity mismatch: request-level outcomes")
    policy = (observed["result"].get("donor_policy") or {})
    if policy.get("successful_swaps"):
        raise RuntimeError("observer changed F7 by allowing a conversion")
    if not bm.get("n_completed") or bm.get("n_unfinished"):
        raise RuntimeError("incomplete request cohort")
    return {"arrivals_hash": a["scenario"]["arrivals_hash"],
            "initial_layout_hash": a["scenario"]["initial_layout_hash"],
            "service_draw_hash": a["service_draw_hash"],
            "event_hash": am["event_hash"], "request_outcomes_equal": True,
            "metrics_equal": True, "all_requests_completed": True}


def _resolve_labels(observer: EarlyWarningObserver, metrics):
    by_role = {"recipient": {}, "donor": {}}
    for sample in observer.samples.values():
        state = sample["state"]
        now = float(state["time_s"])
        horizon = float(state["next_nominal_relayout_s"])
        node = int(state["candidate_node"])
        for role, forecasts in (("recipient", state["recipient_forecasts"]),
                                ("donor", [task for donor_row in state["donor_pressure"]
                                           for task in donor_row["tasks_with_one_input_remaining"]])):
            for forecast in forecasts:
                if not forecast.get("forecastable"):
                    continue
                req_id, task = int(forecast["request_id"]), int(forecast["task"])
                donor_f = int(forecast.get("role", "donor:-1").split(":")[-1]) if role == "donor" else None
                key = (req_id, task, node, donor_f)
                record = {"request_id": req_id, "task": task, "node": node,
                          "donor_function": donor_f, "snapshot_s": now,
                          "next_nominal_relayout_s": horizon,
                          "eta_to_node_s": float(forecast["eta_to_node_s"]),
                          "predicted_before_relayout": bool(forecast["predicted_before_relayout"]),
                          "service_estimator": forecast["service_estimator"],
                          "history_n": int(forecast["history_n"])}
                current = by_role[role].get(key)
                if current is None or now < current["snapshot_s"]:
                    by_role[role][key] = record

    label_rows = {"recipient": [], "donor": []}
    for role, records in by_role.items():
        for key, row in sorted(records.items()):
            events = observer.ready_events.get((row["request_id"], row["task"]), [])
            starts = observer.start_events.get((row["request_id"], row["task"]), [])
            moves = observer.move_events.get((row["request_id"], row["task"]), [])
            actual_at_node = [x for x in events if int(x["node"]) == row["node"]
                              and float(x["time_s"]) >= row["snapshot_s"] - EPS]
            first = min(actual_at_node, key=lambda x: float(x["time_s"])) if actual_at_node else None
            actual_positive = bool(first and float(first["time_s"]) <= row["next_nominal_relayout_s"] + EPS)
            start = min(starts, key=lambda x: float(x["time_s"])) if starts else None
            task_moves = [m for m in moves if start is not None
                          and float(m["time_s"]) >= (float(first["time_s"]) if first else row["snapshot_s"]) - EPS
                          and float(m["time_s"]) < float(start["time_s"]) - EPS]
            observed = dict(row)
            observed.update({
                "actual_first_ready_at_node_s": None if first is None else float(first["time_s"]),
                "actual_ready_delay_s": None if first is None else float(first["time_s"]) - row["snapshot_s"],
                "actual_before_relayout": actual_positive,
                "starts_at_candidate_node": bool(start and int(start["node"]) == row["node"]),
                "start_time_s": None if start is None else float(start["time_s"]),
                "moves_before_start": len(task_moves),
                "move_events": task_moves,
            })
            if actual_positive:
                observed["absolute_eta_error_s"] = abs(
                    float(observed["actual_ready_delay_s"]) - row["eta_to_node_s"])
            else:
                observed["absolute_eta_error_s"] = None
            label_rows[role].append(observed)

    def summarize(rows):
        predicted = [x for x in rows if x["predicted_before_relayout"]]
        positives = [x for x in rows if x["actual_before_relayout"]]
        tp = sum(x["actual_before_relayout"] for x in predicted)
        errors = [x["absolute_eta_error_s"] for x in rows if x["absolute_eta_error_s"] is not None]
        return {"n_unique_forecastable_tasks": len(rows),
                "predicted_before_relayout": len(predicted),
                "actual_before_relayout": len(positives), "true_positive": int(tp),
                "false_positive": int(len(predicted) - tp),
                "false_negative": int(len(positives) - tp),
                "precision": None if not predicted else float(tp / len(predicted)),
                "recall": None if not positives else float(tp / len(positives)),
                "median_absolute_eta_error_s": None if not errors else float(np.median(errors)),
                "n_eta_errors": len(errors)}
    return {"recipient": summarize(label_rows["recipient"]),
            "donor": summarize(label_rows["donor"]), "task_labels": label_rows}


def _cell(seed: int, pilot=False):
    if not pilot:
        verify_frozen()
        if int(seed) not in {int(x["seed"]) for x in read_reservation()["traces"]}:
            raise ValueError("fresh seed is outside the frozen reservation")
    cell_dir = OUT / ("pilot" if pilot else "cells")
    cell_dir.mkdir(parents=True, exist_ok=True)
    target = cell_dir / f"seed-{int(seed)}.json.gz"
    if target.exists():
        raise FileExistsError(f"refusing to overwrite {target}")
    status_path = cell_dir / f"seed-{int(seed)}.status.json"
    atomic_json(status_path, {"seed": int(seed), "state": "running", "pid": os.getpid(),
                             "started_epoch_s": time.time(), "pilot_excluded": bool(pilot)})
    previous_scenario = donor.scenario
    donor.scenario = _corrected_scenario(seed, previous_scenario, pilot=pilot)
    donor.OUT = OUT
    old_handler = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError(f"registered {MAX_CELL_S}s per-cell limit")))
    signal.alarm(MAX_CELL_S)
    started = time.monotonic()
    try:
        reference = replication.run_reference(int(seed), "f7", pilot=True)
        observed = run_observer(int(seed), pilot=pilot)
        parity = _validate_pair(reference, observed)
        observer = observed.pop("observer")
        metrics = observed["result"]["metrics"]
        labels = _resolve_labels(observer, metrics)
        manifest_entry = next((x for x in read_reservation()["traces"] if int(x["seed"]) == int(seed)), None)
        value = {
            "study": "f7-shuffle-convergence-v1", "seed": int(seed),
            "pilot_excluded": bool(pilot),
            "trace_window": None if manifest_entry is None else manifest_entry,
            "parity": parity,
            "reference_metrics": metrics,
            "scenario": observed["result"]["scenario"],
            "opportunity_count": observer.opportunities,
            "opportunities_by_quartile_queue_bucket": observer.by_stratum,
            "sampled_state_count": len(observer.samples),
            "sampled_states": list(observer.samples.values()),
            "labels": labels,
            "wall_s": float(time.monotonic() - started),
            "freeze_sha256": None if pilot else sha(FREEZE),
        }
        tmp = target.with_suffix(".json.gz.tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as stream:
            json.dump(value, stream, allow_nan=False, separators=(",", ":"))
        tmp.replace(target)
        atomic_json(status_path, {"seed": int(seed), "state": "complete", "pid": os.getpid(),
                                 "result": str(target), "wall_s": value["wall_s"],
                                 "pilot_excluded": bool(pilot)})
        return {"seed": int(seed), "state": "complete", "path": str(target),
                "opportunities": observer.opportunities,
                "samples": len(observer.samples), "p99_s": metrics["p99_makespan"],
                "wall_s": value["wall_s"]}
    except Exception as exc:
        atomic_json(status_path, {"seed": int(seed), "state": "failed", "pid": os.getpid(),
                                  "error": f"{type(exc).__name__}: {exc}",
                                  "wall_s": float(time.monotonic() - started),
                                  "pilot_excluded": bool(pilot)})
        raise
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
        donor.scenario = previous_scenario


def _aggregate():
    verify_frozen()
    seeds = [int(x["seed"]) for x in read_reservation()["traces"]]
    cells = []
    for seed in seeds:
        path = OUT / "cells" / f"seed-{seed}.json.gz"
        if not path.exists():
            raise FileNotFoundError(f"missing fresh trace result: {path}")
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            cells.append(json.load(stream))
    role_rows = {"recipient": [], "donor": []}
    opportunities = 0
    strata = defaultdict(int)
    for cell in cells:
        opportunities += int(cell["opportunity_count"])
        for key, val in cell["opportunities_by_quartile_queue_bucket"].items():
            strata[key] += int(val)
        for role in role_rows:
            role_rows[role].extend(cell["labels"]["task_labels"][role])
    def summary(rows):
        predicted = [x for x in rows if x["predicted_before_relayout"]]
        positives = [x for x in rows if x["actual_before_relayout"]]
        tp = sum(bool(x["actual_before_relayout"]) for x in predicted)
        errors = [float(x["absolute_eta_error_s"]) for x in rows
                  if x["absolute_eta_error_s"] is not None]
        return {"n_unique_tasks": len(rows), "predicted_before_relayout": len(predicted),
                "actual_before_relayout": len(positives), "true_positive": int(tp),
                "false_positive": int(len(predicted) - tp), "false_negative": int(len(positives) - tp),
                "precision": None if not predicted else float(tp / len(predicted)),
                "recall": None if not positives else float(tp / len(positives)),
                "median_absolute_eta_error_s": None if not errors else float(np.median(errors)),
                "n_eta_errors": len(errors)}
    by_seed = []
    for cell in cells:
        by_seed.append({"seed": cell["seed"], "opportunities": cell["opportunity_count"],
                        "sampled_states": cell["sampled_state_count"],
                        "strata": cell["opportunities_by_quartile_queue_bucket"],
                        "recipient": cell["labels"]["recipient"],
                        "donor": cell["labels"]["donor"],
                        "metrics": {k: cell["reference_metrics"].get(k) for k in
                                    ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                                     "p50_makespan", "p99_makespan", "event_hash")}})
    traces_with_both_conditions = sum(
        any(s["stratum"]["queue_workflows"] in (1, 2)
            and any(task.get("forecastable")
                    for donor_row in s["state"]["donor_pressure"]
                    for task in donor_row["tasks_with_one_input_remaining"])
            for s in cell["sampled_states"])
        for cell in cells)
    recipient, donor_summary = summary(role_rows["recipient"]), summary(role_rows["donor"])
    checks = {
        "at_least_3_of_4_traces_have_low_queue_and_forecastable_donor_in_same_sample": traces_with_both_conditions >= 3,
        "recipient_precision_ge_0_70": recipient["precision"] is not None and recipient["precision"] >= 0.70,
        "recipient_recall_ge_0_50": recipient["recall"] is not None and recipient["recall"] >= 0.50,
        "recipient_median_eta_error_le_0_25s": recipient["median_absolute_eta_error_s"] is not None and recipient["median_absolute_eta_error_s"] <= 0.25,
        "donor_precision_ge_0_70": donor_summary["precision"] is not None and donor_summary["precision"] >= 0.70,
        "donor_recall_ge_0_50": donor_summary["recall"] is not None and donor_summary["recall"] >= 0.50,
        "donor_median_eta_error_le_0_25s": donor_summary["median_absolute_eta_error_s"] is not None and donor_summary["median_absolute_eta_error_s"] <= 0.25,
    }
    report = {"study": "f7-shuffle-convergence-v1", "seeds": seeds,
              "fresh_traces_complete": len(cells), "total_eligible_opportunities": opportunities,
              "opportunities_by_stratum": dict(sorted(strata.items())),
              "traces_with_low_queue_and_forecastable_donor_in_same_sample": int(traces_with_both_conditions),
              "pooled_unique_task_accuracy": {"recipient": recipient, "donor": donor_summary},
              "per_trace": by_seed, "advance_gate": checks,
              "decision": "advance to prospective conversion-rule test" if all(checks.values()) else "stop; early-warning gate failed",
              "conversion_actions_taken": 0, "transformer_training": "not performed",
              "evaluation_seeds_opened": False}
    atomic_json(OUT / "report.json", report)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--pilot-seed", type=int, help="parity-only smoke check on a previously used seed; excluded from study")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    if args.freeze:
        freeze()
        return
    if args.pilot_seed is not None:
        result = _cell(int(args.pilot_seed), pilot=True)
        print(json.dumps(result, indent=2), flush=True)
        return
    if args.run:
        verify_frozen()
        seeds = [int(x["seed"]) for x in read_reservation()["traces"]]
        jobs = []
        for seed in seeds:
            out = OUT / "cells" / f"seed-{seed}.json.gz"
            if out.exists():
                continue
            status_path = OUT / "cells" / f"seed-{seed}.status.json"
            if status_path.exists():
                status = json.loads(status_path.read_text(encoding="utf-8"))
                pid = int(status.get("pid", -1))
                if status.get("state") == "running" and pid > 0:
                    try:
                        os.kill(pid, 0)
                    except ProcessLookupError:
                        pass
                    else:
                        raise RuntimeError(f"seed {seed} already has a live process {pid}")
            jobs.append(seed)
        if not jobs:
            print("all reserved cells already have completed artifacts", flush=True)
            return
        print(f"running {len(jobs)} reserved traces with {max(1, args.workers)} workers", flush=True)
        with ProcessPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = {pool.submit(_cell, seed, False): seed for seed in jobs}
            for future in as_completed(futures):
                print(json.dumps(future.result()), flush=True)
        return
    if args.report:
        print(json.dumps(_aggregate(), indent=2), flush=True)
        return
    ap.error("choose --freeze, --pilot-seed, --run or --report")


if __name__ == "__main__":
    main()
