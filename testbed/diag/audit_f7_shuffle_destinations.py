"""Destination-lineage audit on the already-consumed F7 early-warning traces.

This reruns the same four seeds only to identify route changes for tasks in the
saved forecast sample. It performs no conversion and makes no policy choices.
The original early-warning outputs remain immutable and are checked by hashes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import sys
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed import controller_check  # noqa: E402
from testbed.diag import conversion_capture_policy, f7_donor_swap as donor  # noqa: E402

SOURCE = ROOT / "results/host-network/f7-shuffle-convergence-v1/cells"
OUT = ROOT / "results/host-network/f7-shuffle-convergence-v1/destination-audit"
APP = "660.map-reduce"
SEEDS = (2400, 2401, 2402, 2403)
EPS = 1e-9


def digest_json(value):
    raw = json.dumps(value, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(raw).hexdigest()


def load_cell(seed):
    path = SOURCE / f"seed-{seed}.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def targets_from(cell):
    targets = {}
    for role, rows in cell["labels"]["task_labels"].items():
        for row in rows:
            key = (int(row["request_id"]), int(row["task"]))
            targets.setdefault(key, []).append({
                "role": role,
                "candidate_node": int(row["node"]),
                "donor_function": row.get("donor_function"),
                "snapshot_s": float(row["snapshot_s"]),
                "next_nominal_relayout_s": float(row["next_nominal_relayout_s"]),
                "predicted_before_relayout": bool(row["predicted_before_relayout"]),
                "actual_before_relayout": bool(row["actual_before_relayout"]),
                "old_first_ready_at_candidate_s": row.get("actual_first_ready_at_node_s"),
                "old_start_node": (None if row.get("start_time_s") is None
                                   else int(row.get("start_node", -1))),
            })
    return targets


def run_seed(seed):
    cell = load_cell(seed)
    targets = targets_from(cell)
    target_requests = {req for req, _task in targets}
    sc, sampler, initial = donor.scenario(seed)
    reserved = cell["trace_window"]
    actual_window = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
    expected_window = (int(reserved["trace_row"]), int(reserved["trace_offset_min"]))
    if actual_window != expected_window:
        raise RuntimeError(f"seed {seed}: trace window mismatch {actual_window} != {expected_window}")
    builder, _warm, _cls = controller_check.systems("frozen7")
    sim, adjuster = builder(
        sc, initial, seed, warmup=donor.WARMUP_S, duration=donor.DURATION_S,
        drain_factor=donor.MAX_DRAIN_S / donor.DURATION_S,
        exec_sampler=sampler, record_requests=True, debug=True,
    )
    sim.track_res = True
    # Match the original observer-only F7 run: the conversion hook is present but
    # always forces keep, so the diagnostic cannot alter the trajectory.
    sim._conversion_decision_hook = lambda _sim, _node, _function, _run, _state, _scored: ([], False)
    active = conversion_capture_policy.install_capture_policy(sim)
    # The capture policy returns its state for conversions; here the returned object
    # is intentionally unused. It supplies the same request/task assignment observer
    # used by the original parity run.
    del active

    plans = {}
    late_bind = {}
    layouts = []
    enqueues = {}
    starts = {}
    relocations = {}
    reroutes = {}
    context = {"cause": "simulation"}
    service_rows = []

    native_plan = sim._plan
    def observed_plan(req):
        ok = native_plan(req)
        if ok and int(req.id) in target_requests:
            plans.setdefault(int(req.id), []).append({
                "time_s": float(sim.now), "plan_nodes": list(map(int, req.plan))})
        return ok
    sim._plan = observed_plan

    native_late_bind = sim._late_bind
    def observed_late_bind(req, wf, parent_task, source_node):
        before = {int(child): int(req.plan[int(child)]) for child in wf.children[int(parent_task)]
                  if (int(req.id), int(child)) in targets and len(wf.parents[int(child)]) == 1}
        result = native_late_bind(req, wf, parent_task, source_node)
        for child, old_node in before.items():
            late_bind.setdefault((int(req.id), child), []).append({
                "time_s": float(sim.now), "parent_task": int(parent_task),
                "source_node": int(source_node), "old_node": old_node,
                "selected_node": int(req.plan[child]),
                "changed": int(req.plan[child]) != old_node,
            })
        return result
    sim._late_bind = observed_late_bind

    native_enqueue = sim._enqueue
    def observed_enqueue(run, node):
        key = (int(run.req.id), int(run.task))
        before = int(run.node)
        result = native_enqueue(run, node)
        if key in targets:
            enqueues.setdefault(key, []).append({
                "time_s": float(sim.now), "requested_node": int(node),
                "run_node_before": before, "run_node_after": int(run.node),
                "enqueued_at_s": None if run.t_enq is None else float(run.t_enq),
                "move_count": int(run.n_moves),
            })
        return result
    sim._enqueue = observed_enqueue

    native_start = sim._start
    def observed_start(ins, run):
        key = (int(run.req.id), int(run.task))
        if key in targets:
            starts.setdefault(key, []).append({
                "time_s": float(sim.now), "node": int(ins.node),
                "move_count": int(run.n_moves),
            })
        return native_start(ins, run)
    sim._start = observed_start

    native_relocate = sim.relocate
    def observed_relocate(run, new_node):
        key = (int(run.req.id), int(run.task))
        if key in targets:
            relocations.setdefault(key, []).append({
                "time_s": float(sim.now), "from_node": int(run.node),
                "to_node": int(new_node), "cause": context["cause"],
            })
        return native_relocate(run, new_node)
    sim.relocate = observed_relocate

    native_reroute = sim._reroute
    def observed_reroute(run):
        key = (int(run.req.id), int(run.task))
        old_cause = context["cause"]
        context["cause"] = "no_replica_reroute"
        if key in targets:
            reroutes.setdefault(key, []).append({
                "time_s": float(sim.now), "from_node": int(run.node),
                "function": int(run.f), "available_nodes": np.flatnonzero(sim.cnt[run.f]).astype(int).tolist(),
                "parent_cause": old_cause,
            })
        try:
            return native_reroute(run)
        finally:
            context["cause"] = old_cause
    sim._reroute = observed_reroute

    native_apply_solution = sim.apply_solution
    def observed_apply_solution(sol):
        old_cause = context["cause"]
        context["cause"] = "request_mover_solution"
        try:
            return native_apply_solution(sol)
        finally:
            context["cause"] = old_cause
    sim.apply_solution = observed_apply_solution

    native_apply_placement = sim.apply_placement
    def observed_apply_placement(layout):
        old_cause = context["cause"]
        if old_cause != "scheduled_relayout":
            context["cause"] = "placement_change"
        try:
            return native_apply_placement(layout)
        finally:
            context["cause"] = old_cause
    sim.apply_placement = observed_apply_placement

    native_decide = adjuster.decide
    def observed_decide(_adjuster, _sim):
        before = _sim.cnt.T.astype(int).tolist()
        old_cause = context["cause"]
        context["cause"] = "scheduled_relayout"
        try:
            result = native_decide(_sim)
        finally:
            context["cause"] = old_cause
        after = _sim.cnt.T.astype(int).tolist()
        touched = []
        for (req_id, task), refs in targets.items():
            row = getattr(_sim, "_active_workflow_tasks", {}).get(req_id)
            if row is None or task not in row["not_started"]:
                continue
            req = row["req"]
            f = int(req.wf.ft[task])
            plan_node = int(req.plan[task])
            candidates = sorted({int(x["candidate_node"]) for x in refs})
            for candidate in candidates:
                touched.append({
                    "request_id": req_id, "task": task,
                    "planned_node": plan_node, "candidate_node": candidate,
                    "candidate_replicas_before": int(before[candidate][f]),
                    "candidate_replicas_after": int(after[candidate][f]),
                    "planned_node_replicas_before": int(before[plan_node][f]),
                    "planned_node_replicas_after": int(after[plan_node][f]),
                })
        layouts.append({"time_s": float(_sim.now), "switched": bool(result),
                        "before": before, "after": after, "tracked_tasks": touched})
        return result
    adjuster.decide = MethodType(observed_decide, adjuster)

    native_exec = sim._exec_s
    def observed_exec(run):
        value = float(native_exec(run))
        service_rows.append((int(run.req.id), int(run.task), int(run.f), value))
        return value
    sim._exec_s = observed_exec

    result = sim.run()
    sim.check_invariants()
    service_rows.sort(key=lambda x: (x[0], x[1], x[2]))
    service_hash = digest_json(service_rows)
    parity = cell["parity"]
    metrics = {k: result.get(k) for k in (
        "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
        "p50_makespan", "p99_makespan", "n_moved", "n_rerouted", "event_hash")}
    for key, old in cell["reference_metrics"].items():
        if key in metrics and metrics[key] != old:
            raise RuntimeError(f"seed {seed}: replay metric mismatch at {key}: {metrics[key]} != {old}")
    if service_hash != parity["service_draw_hash"]:
        raise RuntimeError(f"seed {seed}: replay service-draw hash changed")
    if result["n_unfinished"] or result["n_completed"] != result["n_arrived"]:
        raise RuntimeError(f"seed {seed}: incomplete request cohort")

    task_rows = []
    for (req_id, task), refs in sorted(targets.items()):
        initial = plans.get(req_id, [{}])[0].get("plan_nodes")
        initial_node = None if initial is None or task >= len(initial) else int(initial[task])
        lb = late_bind.get((req_id, task), [])
        starts_for_task = starts.get((req_id, task), [])
        starts_for_task.sort(key=lambda x: x["time_s"])
        first_start = starts_for_task[0] if starts_for_task else None
        for ref in refs:
            snap = float(ref["snapshot_s"])
            horizon = float(ref["next_nominal_relayout_s"])
            cand = int(ref["candidate_node"])
            lb_after = [x for x in lb if x["time_s"] >= snap - EPS]
            lb_before_horizon = [x for x in lb_after if x["time_s"] <= horizon + EPS]
            moves = [x for x in relocations.get((req_id, task), []) if x["time_s"] >= snap - EPS]
            reroute_rows = [x for x in reroutes.get((req_id, task), []) if x["time_s"] >= snap - EPS]
            layout_rows = []
            for lay in layouts:
                if lay["time_s"] < snap - EPS:
                    continue
                for item in lay["tracked_tasks"]:
                    if (item["request_id"], item["task"], item["candidate_node"]) == (req_id, task, cand):
                        layout_rows.append({"time_s": lay["time_s"], **item})
            start_node = None if first_start is None else int(first_start["node"])
            redirect = any(x["old_node"] == cand and x["selected_node"] != cand
                           for x in lb_before_horizon)
            removed_last_replica = any(x["time_s"] <= horizon + EPS
                                       and x["candidate_replicas_before"] > 0
                                       and x["candidate_replicas_after"] == 0
                                       for x in layout_rows)
            if redirect:
                cause = "late_binding_changed_destination"
            elif any(x["parent_cause"] == "scheduled_relayout" for x in reroute_rows):
                cause = "relayout_orphan_reroute"
            elif any(x["cause"] == "request_mover_solution" for x in moves):
                cause = "request_mover_changed_destination"
            elif removed_last_replica:
                cause = "relayout_removed_candidate_replica"
            elif start_node == cand:
                cause = "started_at_candidate"
            elif start_node is None:
                cause = "no_start_record"
            else:
                cause = "other_or_plan_route"
            task_rows.append({
                **ref, "request_id": req_id, "task": task,
                "initial_arrival_plan_node": initial_node,
                "late_binding_decisions_after_sample": lb_after,
                "enqueue_attempts_after_sample": [x for x in enqueues.get((req_id, task), [])
                                                    if x["time_s"] >= snap - EPS],
                "scheduled_relayout_effects_after_sample": layout_rows,
                "reroutes_after_sample": reroute_rows,
                "request_moves_after_sample": moves,
                "first_start": first_start,
                "start_node": start_node,
                "destination_change_cause": cause,
            })

    output = {
        "study": "f7-shuffle-convergence-destination-audit-v1",
        "source_study": "f7-shuffle-convergence-v1",
        "seed": int(seed), "trace_window": actual_window,
        "source_cell_sha256": hashlib.sha256((SOURCE / f"seed-{seed}.json.gz").read_bytes()).hexdigest(),
        "parity": {"event_hash_matches_source": metrics["event_hash"] == cell["reference_metrics"]["event_hash"],
                   "service_draw_hash_matches_source": service_hash == parity["service_draw_hash"],
                   "all_requests_completed": metrics["n_completed"] == metrics["n_arrived"] and metrics["n_unfinished"] == 0,
                   "metrics": metrics},
        "plan_attempts": {str(k): v for k, v in plans.items()},
        "late_binding_events": [{"request_id": r, "task": t, **event}
                                 for (r, t), events in late_bind.items() for event in events],
        "scheduled_relayouts": layouts,
        "task_destinations": task_rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"seed-{seed}.json"
    path.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return output


def summarize(rows):
    # Use each sampled forecast row for the pre-registered false positives; repeated
    # observations are kept separate here because the forecast was made at each state.
    summary = {}
    for role in ("recipient", "donor"):
        role_rows = [x for x in rows if x["role"] == role]
        summary[role] = {
            "forecast_rows": len(role_rows),
            "actual_not_at_candidate_before_relayout": sum(not x["actual_before_relayout"] for x in role_rows),
            "late_binding_changed_away_before_horizon": sum(
                x["destination_change_cause"] == "late_binding_changed_destination"
                for x in role_rows),
            "relayout_removed_last_candidate_replica": sum(bool(x["scheduled_relayout_effects_after_sample"])
                and any(y["candidate_replicas_before"] > 0 and y["candidate_replicas_after"] == 0
                        and y["time_s"] <= x["next_nominal_relayout_s"] + EPS
                        for y in x["scheduled_relayout_effects_after_sample"]) for x in role_rows),
            "relayout_orphan_reroute": sum(x["destination_change_cause"] == "relayout_orphan_reroute"
                                            for x in role_rows),
            "request_mover_changed_destination": sum(
                x["destination_change_cause"] == "request_mover_changed_destination"
                for x in role_rows),
            "started_elsewhere": sum(x["start_node"] is not None and x["start_node"] != x["candidate_node"]
                                      for x in role_rows),
        }
    return summary


def snapshot_route_metadata(cell):
    """Recover the task's exact plan at the sampled state from the frozen capture."""
    out = {}
    for sample in cell["sampled_states"]:
        state = sample["state"]
        active = {int(x["request_id"]): x for x in state["active_workflows"]}
        forecasts = [("recipient", None, state["recipient_forecasts"])]
        forecasts.extend(("donor", int(x["donor_function"]), x["tasks_with_one_input_remaining"])
                         for x in state["donor_pressure"])
        for role, donor_f, items in forecasts:
            for item in items:
                if not item.get("forecastable"):
                    continue
                req_id, task = int(item["request_id"]), int(item["task"])
                row = active.get(req_id)
                if row is None:
                    continue
                plan = row.get("plan_nodes", [])
                assigned = row.get("assigned_nodes", {})
                key = (role, req_id, task, int(state["candidate_node"]), donor_f)
                value = {
                    "snapshot_s": float(state["time_s"]),
                    "snapshot_plan_node": int(plan[task]) if task < len(plan) else None,
                    "snapshot_assigned_node": assigned.get(str(task)),
                    "snapshot_pending_inputs": (int(row["pending_inputs"][task])
                                                if task < len(row["pending_inputs"]) else None),
                }
                previous = out.get(key)
                if previous is None or value["snapshot_s"] < previous["snapshot_s"]:
                    out[key] = value
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--run", action="store_true", help="audit the four already-consumed traces")
    ap.add_argument("--report", action="store_true")
    args = ap.parse_args()
    if args.run:
        for seed in SEEDS:
            path = OUT / f"seed-{seed}.json"
            if path.exists():
                raise FileExistsError(f"refusing to overwrite {path}")
            row = run_seed(seed)
            print(seed, row["parity"], "forecast rows", len(row["task_destinations"]), flush=True)
    if args.report:
        all_rows = []
        per_seed = {}
        for seed in SEEDS:
            path = OUT / f"seed-{seed}.json"
            row = json.loads(path.read_text(encoding="utf-8"))
            source_cell = load_cell(seed)
            meta = snapshot_route_metadata(source_cell)
            late_by_task = {}
            for event in row["late_binding_events"]:
                late_by_task.setdefault((int(event["request_id"]), int(event["task"])), []).append(event)
            enriched = []
            for task_row in row["task_destinations"]:
                role = task_row["role"]
                donor_f = (None if role == "recipient" else int(task_row["donor_function"]))
                key = (role, int(task_row["request_id"]), int(task_row["task"]),
                       int(task_row["candidate_node"]), donor_f)
                details = dict(task_row)
                details.update(meta.get(key, {}))
                full_history = sorted(late_by_task.get((int(task_row["request_id"]),
                                                        int(task_row["task"])), []),
                                      key=lambda x: float(x["time_s"]))
                snap = float(task_row["snapshot_s"])
                details["late_binding_before_sample"] = [x for x in full_history
                                                           if float(x["time_s"]) < snap - EPS]
                details["late_binding_after_sample"] = [x for x in full_history
                                                          if float(x["time_s"]) >= snap - EPS]
                details["route_lineage"] = ([{"stage": "arrival_plan",
                                               "node": task_row["initial_arrival_plan_node"]}]
                    + [{"stage": "late_bind_before_sample", "time_s": x["time_s"],
                        "from_node": x["old_node"], "to_node": x["selected_node"]}
                       for x in details["late_binding_before_sample"]]
                    + [{"stage": "sampled_state", "time_s": snap,
                        "node": details.get("snapshot_plan_node", task_row["candidate_node"])}]
                    + [{"stage": "late_bind_after_sample", "time_s": x["time_s"],
                        "from_node": x["old_node"], "to_node": x["selected_node"]}
                       for x in details["late_binding_after_sample"]]
                    + ([{"stage": "request_move", **x} for x in task_row["request_moves_after_sample"]])
                    + ([{"stage": "first_start", "time_s": task_row["first_start"]["time_s"],
                         "node": task_row["first_start"]["node"]}]
                       if task_row.get("first_start") else []))
                enriched.append(details)
            all_rows.extend(enriched)
            per_seed[str(seed)] = summarize(row["task_destinations"])
        report = {"study": "f7-shuffle-convergence-destination-audit-v1",
                  "all_traces_previously_consumed": True,
                  "seeds": list(SEEDS), "per_seed": per_seed,
                  "pooled": summarize(all_rows),
                  "task_destinations": all_rows}
        OUT.joinpath("report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n",
                                                encoding="utf-8")
        print(json.dumps({"per_seed": per_seed, "pooled": report["pooled"]}, indent=2))


if __name__ == "__main__":
    main()
