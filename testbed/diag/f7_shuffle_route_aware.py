"""Frozen, observer-only route-preview study for F7 shuffle demand.

The preview mirrors F7's active single-parent late-bind rule. F7 has
join_bind=False, so multi-parent tasks retain their arrival-time plan. No
conversion is allowed by the capture hook.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from dfps.sim import BUSY  # noqa: E402
from testbed.diag import f7_shuffle_convergence as base  # noqa: E402
from testbed.diag import f7_conversion_replication as replication  # noqa: E402
from testbed.diag import f7_donor_swap as donor  # noqa: E402
from testbed.diag.f7_shuffle_convergence import EarlyWarningObserver  # noqa: E402

OUT = ROOT / "results/host-network/f7-shuffle-route-aware-v1"
RESERVATION = OUT / "trace-reservation.json"
FREEZE = OUT / "registration-freeze.json"
PROTOCOL = ROOT / "knowledge/synthesis/f7-shuffle-route-aware-preregistration.md"
OLD_CELLS = ROOT / "results/host-network/f7-shuffle-convergence-v1/cells"
PARITY_SEED = 2400
MAX_CELL_S = 45 * 60
EPS = 1e-9
SOURCE_FILES = (
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/matching.py", "dfps/model.py",
    "dfps/network.py", "dfps/o3s.py", "dfps/queueing.py", "dfps/sim.py",
    "dfps/solution.py", "testbed/controller_check.py", "testbed/frozen_live.py",
    "testbed/sebs_scenario.py", "testbed/sebs_profiles.json",
    "testbed/network_profiles/host1-lan-120.json",
    "data/traces_cache/F1_dev_top200_devsel.npy",
    "testbed/diag/f7_donor_swap.py", "testbed/diag/f7_workflow_donor.py",
    "testbed/diag/f7_node_join_capacity.py", "testbed/diag/f7_node_join_bottleneck_v1.py",
    "testbed/diag/conversion_capture_policy.py", "testbed/diag/conversion_recorder.py",
    "testbed/diag/conversion_replay_checks.py", "testbed/diag/f7_conversion_replication.py",
    "testbed/diag/reserve_f7_shuffle_route_aware.py",
    "testbed/diag/f7_shuffle_convergence.py",
    "testbed/diag/audit_f7_shuffle_destinations_exact.py",
    "testbed/diag/f7_shuffle_route_aware.py",
    "tests/test_f7_shuffle_route_aware.py",
    "knowledge/synthesis/f7-shuffle-route-aware-preregistration.md",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def reserved_traces():
    value = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if value.get("study") != "f7-shuffle-route-aware-v1" or not value.get("metadata_only"):
        raise RuntimeError("metadata-only route-aware reservation is invalid")
    traces = value.get("traces", [])
    if [int(x["seed"]) for x in traces] != [2405, 2406, 2407, 2408]:
        raise RuntimeError("reserved seed list changed")
    return value, {int(x["seed"]): x for x in traces}


def checked_scenario(seed: int, pilot: bool = False):
    _manifest, entries = reserved_traces()
    native = donor.scenario

    def build(requested):
        sc, sampler, initial = native(requested)
        if int(requested) != int(seed):
            raise RuntimeError("scenario seed changed during run")
        if not pilot:
            expected = entries.get(int(seed))
            if expected is None:
                raise RuntimeError(f"seed {seed} is outside the frozen reservation")
            actual = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
            want = (int(expected["trace_row"]), int(expected["trace_offset_min"]))
            if actual != want:
                raise RuntimeError(f"reserved trace mismatch for {seed}: {actual} != {want}")
        if (sc.network.model != "HOST-1" or sc.meta.get("capacity_model") != "CAP-W2"
                or sc.meta.get("apps") not in (None, ["660.map-reduce"])):
            raise RuntimeError("expected MapReduce / HOST-1 / CAP-W2 scenario")
        return sc, sampler, initial
    return build


def preview_late_bind(sim, req, parent_task: int, source_node: int, target_task: int):
    """Pure replica of Sim._late_bind, including sibling order and storage deltas."""
    wf = req.wf
    storage = np.asarray(sim.storage_used, dtype=float).copy()
    is_mapping = isinstance(req.plan, dict)
    plan = dict(req.plan) if is_mapping else np.asarray(req.plan, dtype=np.int64).copy()
    sent = {}
    target = None
    for child in wf.children[int(parent_task)]:
        child = int(child)
        if len(wf.parents[child]) != 1:
            continue
        f, total = int(wf.ft[child]), float(wf.input_total(child))
        old = int(plan[child])
        size = float(wf.ss[(int(parent_task), child)])
        count_by_node = sim.cnt[f].tolist()
        service = float(sim.exec_time[f])
        best, best_score, best_transfer = old, float("inf"), float("inf")
        scores = []
        for node, count in enumerate(count_by_node):
            if count <= 0:
                continue
            if float(sim.esc[node]) - storage[node] + (total if node == old else 0.0) < total - 1e-9:
                continue
            idle = int(sim._late_idle[node][f])
            queued = len(sim.queue[node][f]) + sent.get((f, node), 0)
            wait = 0.0 if idle > queued else (queued + 1 - idle) * service / count
            transfer = float(sim.net.stt(size, int(source_node), int(node)))
            score = transfer + wait
            scores.append({"node": int(node), "queue_length": len(sim.queue[node][f]),
                           "sibling_offset": int(sent.get((f, node), 0)), "idle_replicas": idle,
                           "replicas": int(count), "wait_s": float(wait),
                           "transfer_s": transfer, "score_s": float(score)})
            if (score < best_score - 1e-12
                    or (abs(score - best_score) <= 1e-12 and transfer < best_transfer - 1e-12)):
                best, best_score, best_transfer = int(node), score, transfer
        sent[(f, best)] = sent.get((f, best), 0) + 1
        if best != old:
            storage[old] -= total
            storage[best] += total
            plan[child] = best
        if child == int(target_task):
            target = {"destination": int(best), "scores": scores,
                      "plan_node_before": old, "chosen_score_s": None if not np.isfinite(best_score) else float(best_score)}
    return target


def _route_choice_preview(sim, req, task, running):
    task = int(task)
    parents = list(map(int, req.wf.parents[task]))
    parent_rows = [running.get((int(req.id), p)) for p in parents]
    active_parents = [(p, row) for p, row in zip(parents, parent_rows) if row is not None]
    if len(active_parents) != 1:
        return {"forecastable": False, "reason": "not_exactly_one_running_missing_parent"}
    parent, parent_row = active_parents[0]
    assignment = sim._active_workflow_tasks[int(req.id)].get("assigned", {}).get(task)
    plan = int(req.plan[task])
    effective = plan if assignment is None else int(assignment)
    if len(parents) == 1:
        preview = preview_late_bind(sim, req, parent, int(parent_row["node"]), task)
        if preview is None:
            return {"forecastable": False, "reason": "late_bind_preview_missing_child"}
        route_kind = "single_parent_late_bind"
        destination = int(preview["destination"])
        scores = preview["scores"]
    else:
        # frozen7 sets late_bind=True but leaves join_bind=False. Joins keep their arrival plan.
        if bool(getattr(sim, "join_bind", False)):
            raise RuntimeError("F7 configuration changed: join_bind must be disabled")
        route_kind = "multi_parent_arrival_plan"
        destination = effective
        scores = []
    return {"forecastable": True, "route_kind": route_kind,
            "plan_node": plan, "assigned_node": None if assignment is None else int(assignment),
            "effective_node": effective, "predicted_destination": destination,
            "candidate_scores": scores, "missing_parent_task": int(parent),
            "parent_node": int(parent_row["node"]),
            "parent_elapsed_s": float(parent_row["elapsed_s"])}


def install_route_capture():
    old_forecast = EarlyWarningObserver._forecast_tasks
    old_attach = EarlyWarningObserver.attach
    old_snapshot = EarlyWarningObserver._snapshot

    def forecast(self, sim, node, function, role, running, next_relayout):
        items = old_forecast(self, sim, node, function, role, running, next_relayout)
        for item in items:
            item["capture_candidate_node"] = int(node)
            item["capture_function"] = int(function)
            if not item.get("forecastable"):
                continue
            req_id, task = int(item["request_id"]), int(item["task"])
            req = sim._active_workflow_tasks[req_id]["req"]
            choice = _route_choice_preview(sim, req, task, running)
            if not choice.get("forecastable"):
                item.update(choice)
                item["forecastable"] = False
                continue
            if int(choice["effective_node"]) != int(node):
                raise RuntimeError("same-callback route/candidate mismatch")
            transfer = float(item["transfer_mb"])
            route_transfer_s = float(sim.net.stt(transfer, int(choice["parent_node"]),
                                                  int(choice["predicted_destination"])))
            residual = float(item["service_residual_s"])
            eta = residual + route_transfer_s
            item.update(choice)
            item.update({"current_route_eta_s": float(item["eta_to_node_s"]),
                         "predicted_route_transfer_s": route_transfer_s,
                         "predicted_route_eta_s": eta,
                         "time_to_nominal_relayout_s": max(0.0, float(next_relayout) - float(sim.now)),
                         "predicted_route_ready_before_relayout": bool(float(sim.now) + eta <= float(next_relayout) + EPS)})
        return items

    def snapshot(self, sim, node, function, run, policy_state, q_ids, feasible_donors,
                 candidate_scores, quartile, bucket, running, forecasts, donor_pressure,
                 next_relayout):
        state = old_snapshot(self, sim, node, function, run, policy_state, q_ids,
                             feasible_donors, candidate_scores, quartile, bucket,
                             running, forecasts, donor_pressure, next_relayout)
        for active in state.get("active_workflows", []):
            req_id = int(active["request_id"])
            req = sim._active_workflow_tasks[req_id]["req"]
            active["plan_nodes"] = [int(req.plan[t]) for t in range(req.wf.n)]
        state["state_hash"] = base.canonical_hash(state)
        return state

    def attach(self, sim):
        old_attach(self, sim)
        self.destination_events = []
        self.relayout_events = []
        if not bool(getattr(sim, "late_bind", False)) or bool(getattr(sim, "join_bind", False)):
            raise RuntimeError("unexpected frozen7 route configuration")

        native_late = sim._late_bind
        def late_bind(req, wf, parent_task, source_node):
            before = {int(ch): int(req.plan[int(ch)]) for ch in wf.children[int(parent_task)]
                      if len(wf.parents[int(ch)]) == 1}
            result = native_late(req, wf, parent_task, source_node)
            for ch, old_node in before.items():
                self.destination_events.append({"kind": "late_bind", "time_s": float(sim.now),
                    "request_id": int(req.id), "task": int(ch), "parent_task": int(parent_task),
                    "source_node": int(source_node), "from_node": old_node,
                    "to_node": int(req.plan[ch]), "changed": old_node != int(req.plan[ch])})
            return result
        sim._late_bind = late_bind

        native_reroute = sim._reroute
        def reroute(run):
            before = int(run.node)
            result = native_reroute(run)
            self.destination_events.append({"kind": "no_replica_reroute", "time_s": float(sim.now),
                "request_id": int(run.req.id), "task": int(run.task), "from_node": before,
                "to_node": int(run.node), "changed": before != int(run.node)})
            return result
        sim._reroute = reroute

        native_adjust = sim._ev_adjust
        def adjust(a, b, c):
            plans_before = {int(i): list(map(int, row["req"].plan))
                            for i, row in getattr(sim, "_active_workflow_tasks", {}).items()
                            if row["req"].plan is not None}
            counts_before = sim.cnt.T.astype(int).tolist()
            result = native_adjust(a, b, c)
            plans_after = {int(i): list(map(int, row["req"].plan))
                           for i, row in getattr(sim, "_active_workflow_tasks", {}).items()
                           if row["req"].plan is not None}
            changes = []
            for req_id in plans_before.keys() & plans_after.keys():
                for task, (old_node, new_node) in enumerate(zip(plans_before[req_id], plans_after[req_id])):
                    if old_node != new_node:
                        changes.append({"request_id": req_id, "task": task,
                                        "from_node": old_node, "to_node": new_node})
            event = {"kind": "scheduled_relayout_callback", "time_s": float(sim.now),
                     "plan_changes": changes, "counts_before": counts_before,
                     "counts_after": sim.cnt.T.astype(int).tolist()}
            self.destination_events.append(event)
            self.relayout_events.append(event)
            return result
        sim._ev_adjust = adjust

    EarlyWarningObserver._forecast_tasks = forecast
    EarlyWarningObserver.attach = attach
    EarlyWarningObserver._snapshot = snapshot
    return old_forecast, old_attach, old_snapshot


def restore_route_capture(old):
    (EarlyWarningObserver._forecast_tasks, EarlyWarningObserver.attach,
     EarlyWarningObserver._snapshot) = old


def lineage_rows(observer, seed):
    rows = []
    for sample in sorted(observer.samples.values(), key=lambda x: int(x["ordinal"])):
        state = sample["state"]
        start_time = float(state["time_s"])
        horizon = float(state["next_nominal_relayout_s"])
        sample_id = sample["sample_id"]
        groups = [("recipient", None, state["recipient_forecasts"])]
        groups.extend(("donor", int(x["donor_function"]), x["tasks_with_one_input_remaining"])
                      for x in state["donor_pressure"])
        for role, donor_f, forecasts in groups:
            for item in forecasts:
                if not item.get("forecastable"):
                    continue
                if int(item["effective_node"]) != int(item["capture_candidate_node"]):
                    raise RuntimeError("sampled callback route mismatch")
                req_id, task = int(item["request_id"]), int(item["task"])
                events = [e for e in observer.destination_events
                          if int(e.get("request_id", -1)) == req_id and int(e.get("task", -1)) == task
                          and start_time - EPS <= float(e["time_s"])]
                events.sort(key=lambda e: float(e["time_s"]))
                starts = [e for e in observer.start_events.get((req_id, task), [])
                          if float(e["time_s"]) >= start_time - EPS]
                starts.sort(key=lambda e: float(e["time_s"]))
                first_start = starts[0] if starts else None
                cutoff = float(first_start["time_s"]) if first_start else float("inf")
                before_start = [e for e in events if float(e["time_s"]) <= cutoff + EPS]
                route_kind = str(item["route_kind"])
                late = [e for e in before_start if e["kind"] == "late_bind"]
                reroutes = [e for e in before_start if e["kind"] == "no_replica_reroute"]
                layouts = [e for e in before_start if e["kind"] == "scheduled_relayout_callback"]
                moves = [e for e in observer.move_events.get((req_id, task), [])
                         if start_time - EPS <= float(e["time_s"]) <= cutoff + EPS]
                actual_late = next((e for e in late if float(e["time_s"]) <= horizon + EPS), None)
                ready = [e for e in observer.ready_events.get((req_id, task), [])
                         if float(e["time_s"]) >= start_time - EPS]
                ready.sort(key=lambda e: float(e["time_s"]))
                first_ready = ready[0] if ready else None
                predicted = int(item["predicted_destination"])
                row = {"seed": int(seed),
                       "sample_id": sample_id, "sample_ordinal": int(sample["ordinal"]),
                       "sample_time_s": start_time, "nominal_relayout_s": horizon,
                       "role": role, "donor_function": donor_f,
                       "request_id": req_id, "task": task,
                       "route_kind": route_kind, "candidate_node": int(item["capture_candidate_node"]),
                       "plan_node_at_capture": int(item["plan_node"]),
                       "assigned_node_at_capture": item["assigned_node"],
                       "effective_node_at_capture": int(item["effective_node"]),
                       "predicted_destination": predicted,
                       "route_candidate_scores": item["candidate_scores"],
                       "predicted_parent_residual_s": float(item["service_residual_s"]),
                       "predicted_route_transfer_s": float(item["predicted_route_transfer_s"]),
                       "predicted_route_eta_s": float(item["predicted_route_eta_s"]),
                       "predicted_ready_before_nominal_relayout": bool(item["predicted_route_ready_before_relayout"]),
                       "actual_late_bind_before_horizon": actual_late,
                       "all_late_bind_events_before_start": late,
                       "scheduled_relayout_events_before_start": layouts,
                       "request_moves_before_start": moves,
                       "no_replica_reroutes_before_start": reroutes,
                       "first_ready": first_ready, "first_start": first_start}
                if route_kind == "single_parent_late_bind":
                    row["destination_top1_observed"] = (None if actual_late is None else
                        predicted == int(actual_late["to_node"]))
                else:
                    # The multi-parent plan is static at this point; later changes are outcomes.
                    row["arrival_plan_matches_first_start"] = (None if first_start is None else
                        int(first_start["node"]) == predicted)
                row["ready_at_predicted_node_before_horizon"] = bool(
                    first_ready is not None and float(first_ready["time_s"]) <= horizon + EPS
                    and int(first_ready["node"]) == predicted)
                rows.append(row)
    return rows


def _jsonable(value):
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(x) for x in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def load_old_consumed(seed):
    path = OLD_CELLS / f"seed-{int(seed)}.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def run_seed(seed: int, pilot=False):
    seed = int(seed)
    cell_dir = OUT / ("pilot" if pilot else "cells")
    output = cell_dir / f"seed-{seed}.json.gz"
    if output.exists():
        raise FileExistsError(f"refusing to overwrite {output}")
    if not pilot:
        verify_frozen()
        if seed not in reserved_traces()[1]:
            raise ValueError("seed is outside reserved split")
    cell_dir.mkdir(parents=True, exist_ok=True)
    status = cell_dir / f"seed-{seed}.status.json"
    atomic_json(status, {"seed": seed, "state": "running", "pid": os.getpid(),
                         "started_epoch_s": time.time(), "pilot_excluded": bool(pilot)})
    old_observer_globals = (base.OUT, base._corrected_scenario)
    old_donor_scenario, old_donor_out = donor.scenario, donor.OUT
    old_capture = install_route_capture()
    donor.scenario = checked_scenario(seed, pilot=pilot)
    donor.OUT = OUT
    base.OUT = OUT

    def corrected(seed_arg, original, *, pilot=False):
        return checked_scenario(seed_arg, pilot=pilot)
    base._corrected_scenario = corrected

    start = time.monotonic()
    old_alarm = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError(f"registered {MAX_CELL_S}s per-cell limit")))
    signal.alarm(MAX_CELL_S)
    try:
        reference = replication.run_reference(seed, "f7", pilot=True)
        observed = base.run_observer(seed, pilot=pilot)
        parity = base._validate_pair(reference, observed)
        observer = observed.pop("observer")
        if bool(observer.sim.join_bind):
            raise RuntimeError("F7 join_bind unexpectedly enabled")
        if bool(observer.sim.late_bind) is not True:
            raise RuntimeError("F7 late_bind unexpectedly disabled")
        rows = lineage_rows(observer, seed)
        if not rows:
            raise RuntimeError("no forecastable route rows captured")
        mismatch = [x for x in rows if x["effective_node_at_capture"] != x["candidate_node"]]
        if mismatch:
            raise RuntimeError(f"same-callback route mismatch in {len(mismatch)} row(s)")
        refmetrics = reference["result"]["metrics"]
        obsmetrics = observed["result"]["metrics"]
        if pilot:
            old = load_old_consumed(seed)
            prior_metrics = old.get("reference_metrics", {})
            if prior_metrics.get("event_hash") != refmetrics.get("event_hash"):
                raise RuntimeError("consumed-trace event hash mismatch")
            if old.get("parity", {}).get("service_draw_hash") != reference["result"].get("service_draw_hash"):
                raise RuntimeError("consumed-trace service-draw hash mismatch")
        route_counts = {}
        for row in rows:
            route_counts[row["route_kind"]] = route_counts.get(row["route_kind"], 0) + 1
        result = {"study": "f7-shuffle-route-aware-v1", "seed": seed,
                  "pilot_excluded": bool(pilot), "parity": parity,
                  "scenario": observed["result"]["scenario"],
                  "metrics": {k: obsmetrics.get(k) for k in (
                      "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                      "p50_makespan", "p99_makespan", "event_hash")},
                  "service_draw_hash": observed["result"].get("service_draw_hash"),
                  "route_configuration": {"late_bind": bool(observer.sim.late_bind),
                                          "join_bind": bool(observer.sim.join_bind)},
                  "opportunities": int(observer.opportunities),
                  "opportunities_by_stratum": observer.by_stratum,
                  "sampled_state_count": len(observer.samples), "route_counts": route_counts,
                  "sampled_states": list(observer.samples.values()),
                  "destination_lineage": rows,
                  "destination_events": observer.destination_events,
                  "moves": {f"{r}:{t}": v for (r, t), v in observer.move_events.items()},
                  "route_row_count": len(rows), "callback_mismatches": 0,
                  "wall_s": time.monotonic() - start}
        result = _jsonable(result)
        tmp = output.with_suffix(".json.gz.tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as stream:
            json.dump(result, stream, allow_nan=False, separators=(",", ":"))
        tmp.replace(output)
        atomic_json(status, {"seed": seed, "state": "complete", "pid": os.getpid(),
                             "result": str(output), "wall_s": result["wall_s"],
                             "pilot_excluded": bool(pilot)})
        return {"seed": seed, "state": "complete", "path": str(output),
                "opportunities": result["opportunities"], "samples": len(observer.samples),
                "route_counts": route_counts, "p99_s": obsmetrics.get("p99_makespan"),
                "wall_s": result["wall_s"], "parity": parity}
    except Exception as exc:
        atomic_json(status, {"seed": seed, "state": "failed", "pid": os.getpid(),
                             "error": f"{type(exc).__name__}: {exc}",
                             "wall_s": time.monotonic() - start,
                             "pilot_excluded": bool(pilot)})
        raise
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_alarm)
        donor.scenario, donor.OUT = old_donor_scenario, old_donor_out
        base.OUT, base._corrected_scenario = old_observer_globals
        restore_route_capture(old_capture)


def source_hashes():
    return {name: sha(ROOT / name) for name in SOURCE_FILES}


def freeze_after_parity():
    if list((OUT / "cells").glob("*.json.gz")):
        raise RuntimeError("fresh outcomes already exist; refusing a late freeze")
    pilot = OUT / "pilot" / f"seed-{PARITY_SEED}.json.gz"
    if not pilot.exists():
        raise FileNotFoundError("parity pilot must pass before freeze")
    with gzip.open(pilot, "rt", encoding="utf-8") as stream:
        pilot_result = json.load(stream)
    if not pilot_result.get("parity", {}).get("metrics_equal") or pilot_result.get("callback_mismatches") != 0:
        raise RuntimeError("pilot parity gate did not pass")
    manifest, entries = reserved_traces()
    if list(entries) != [2405, 2406, 2407, 2408]:
        raise RuntimeError("reserved traces changed")
    data = json.loads(FREEZE.read_text(encoding="utf-8"))
    if data.get("implementation_frozen"):
        raise FileExistsError("implementation already frozen")
    data.update({"protocol_sha256": sha(PROTOCOL), "reservation_sha256": sha(RESERVATION),
                 "runner_sha256": sha(ROOT / "testbed/diag/f7_shuffle_route_aware.py"),
                 "source_sha256": source_hashes(), "parity_pilot_sha256": sha(pilot),
                 "parity_seed": PARITY_SEED, "implementation_frozen": True,
                 "new_outcomes_opened": False,
                 "created_after_consumed_trace_parity_and_before_fresh_outcomes": True,
                 "reserved_seeds": [int(x["seed"]) for x in manifest["traces"]],
                 "route_configuration": {"late_bind": True, "join_bind": False}})
    atomic_json(FREEZE, data)
    print(json.dumps({"frozen": True, "seeds": data["reserved_seeds"],
                      "pilot": str(pilot), "source_count": len(data["source_sha256"])}, indent=2), flush=True)


def verify_frozen():
    data = json.loads(FREEZE.read_text(encoding="utf-8"))
    if not data.get("implementation_frozen") or data.get("new_outcomes_opened"):
        raise RuntimeError("implementation is not frozen before fresh outcomes")
    if data.get("protocol_sha256") != sha(PROTOCOL) or data.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("protocol or reserved traces changed after freeze")
    if data.get("runner_sha256") != sha(ROOT / "testbed/diag/f7_shuffle_route_aware.py"):
        raise RuntimeError("route-aware runner changed after freeze")
    for name, value in data.get("source_sha256", {}).items():
        if sha(ROOT / name) != value:
            raise RuntimeError(f"frozen source changed: {name}")
    return data


def summarize():
    freeze = verify_frozen()
    rows = []
    per_seed = []
    for seed in freeze["reserved_seeds"]:
        path = OUT / "cells" / f"seed-{seed}.json.gz"
        if not path.exists():
            raise FileNotFoundError(f"missing reserved result {path}")
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            cell = json.load(stream)
        rows.extend(cell["destination_lineage"])
        per_seed.append({"seed": seed, "opportunities": cell["opportunities"],
                         "samples": cell["sampled_state_count"], "route_counts": cell["route_counts"],
                         "metrics": cell["metrics"]})
    single = [x for x in rows if x["route_kind"] == "single_parent_late_bind"]
    joins = [x for x in rows if x["route_kind"] == "multi_parent_arrival_plan"]
    decided = [x for x in single if x["actual_late_bind_before_horizon"] is not None]
    correct = sum(bool(x["destination_top1_observed"]) for x in decided)
    def early(group):
        pred = [x for x in group if x["predicted_ready_before_nominal_relayout"]]
        actual = [x for x in group if x["ready_at_predicted_node_before_horizon"]]
        tp = sum(x["ready_at_predicted_node_before_horizon"] for x in pred)
        return {"n": len(group), "predicted_positive": len(pred), "actual_positive": len(actual),
                "true_positive": int(tp), "precision": None if not pred else float(tp / len(pred)),
                "recall": None if not actual else float(tp / len(actual))}
    summary = {"study": "f7-shuffle-route-aware-v1", "seeds": freeze["reserved_seeds"],
               "completed_traces": len(per_seed), "per_trace": per_seed,
               "forecast_rows": len(rows), "single_parent_rows": len(single),
               "multi_parent_arrival_plan_rows": len(joins),
               "single_parent_native_decisions_before_horizon": len(decided),
               "single_parent_destination_top1": {"correct": int(correct), "n": len(decided),
                   "accuracy": None if not decided else float(correct / len(decided))},
               "early_warning_by_route_kind": {"single_parent": early(single), "multi_parent_plan": early(joins)},
               "evaluation_seeds_opened": False,
               "conversion_actions_taken": 0,
               "decision": "advance only if all preregistered gates pass"}
    atomic_json(OUT / "report.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--parity-seed", type=int, help="parity-only consumed seed; default check is seed 2400")
    group.add_argument("--freeze", action="store_true")
    group.add_argument("--run", action="store_true")
    group.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.parity_seed is not None:
        if args.parity_seed != PARITY_SEED:
            parser.error(f"only consumed parity seed {PARITY_SEED} is registered")
        print(json.dumps(run_seed(args.parity_seed, pilot=True), indent=2), flush=True)
    elif args.freeze:
        freeze_after_parity()
    elif args.run:
        freeze = verify_frozen()
        for seed in freeze["reserved_seeds"]:
            print(json.dumps(run_seed(int(seed), pilot=False)), flush=True)
    else:
        print(json.dumps(summarize(), indent=2), flush=True)


if __name__ == "__main__":
    main()
