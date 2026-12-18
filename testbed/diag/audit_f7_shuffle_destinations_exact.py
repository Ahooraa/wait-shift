"""Exact callback-time destination lineage on previously consumed traces.

This engineering audit replays only the four already-consumed v1 traces. It
adds the task's live plan/assignment to each forecast row inside the very same
callback, and follows F7 late binding, scheduled layouts, reroutes, moves,
enqueue and start. It never allows a conversion or changes a routing choice.
"""
from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
import sys
from types import MethodType

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed.diag import f7_shuffle_convergence as study  # noqa: E402
from testbed.diag.f7_shuffle_convergence import EarlyWarningObserver  # noqa: E402

SOURCE = ROOT / "results/host-network/f7-shuffle-convergence-v1/cells"
OUT = ROOT / "results/host-network/f7-shuffle-convergence-v1/destination-audit-exact"
SEEDS = (2400, 2401, 2402, 2403)
EPS = 1e-9


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest_json(value) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":")
    ).encode()).hexdigest()


def read_cell(seed):
    with gzip.open(SOURCE / f"seed-{seed}.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


def install_exact_capture():
    """Temporarily enrich the frozen observer at the point it makes each forecast."""
    old_forecast = EarlyWarningObserver._forecast_tasks
    old_attach = EarlyWarningObserver.attach

    def forecast(self, sim, node, function, role, running, next_relayout):
        rows = old_forecast(self, sim, node, function, role, running, next_relayout)
        for item in rows:
            item["capture_ordinal"] = int(self.ordinal)
            item["candidate_node_at_capture"] = int(node)
            item["task_function_at_capture"] = int(function)
            item["snapshot_plan_node_at_capture"] = None
            item["snapshot_assigned_node_at_capture"] = None
            item["selected_node_at_capture"] = None
            item["snapshot_pending_inputs_at_capture"] = None
            if not item.get("forecastable"):
                continue
            req_id, task = int(item["request_id"]), int(item["task"])
            row = sim._active_workflow_tasks[req_id]
            assigned_map = row.get("assigned", {})
            assigned = assigned_map.get(task)
            plan = int(row["req"].plan[task])
            selected = plan if assigned is None else int(assigned)
            item["snapshot_plan_node_at_capture"] = plan
            item["snapshot_assigned_node_at_capture"] = assigned
            item["selected_node_at_capture"] = selected
            item["snapshot_pending_inputs_at_capture"] = int(row["req"].pending[task])
            item["selected_node_matches_forecast_candidate"] = selected == int(node)
        return rows

    def attach(self, sim):
        old_attach(self, sim)
        self.destination_events = []

        native_late = sim._late_bind
        def late_bind(req, wf, parent_task, source_node):
            children = [int(ch) for ch in wf.children[int(parent_task)]]
            before = {ch: int(req.plan[ch]) for ch in children}
            result = native_late(req, wf, parent_task, source_node)
            for ch in children:
                after = int(req.plan[ch])
                self.destination_events.append({
                    "kind": "late_bind", "time_s": float(sim.now),
                    "request_id": int(req.id), "task": ch,
                    "parent_task": int(parent_task), "source_node": int(source_node),
                    "from_node": before[ch], "to_node": after,
                    "changed": before[ch] != after,
                })
            return result
        sim._late_bind = late_bind

        native_reroute = sim._reroute
        def reroute(run):
            before = int(run.node)
            result = native_reroute(run)
            self.destination_events.append({
                "kind": "no_replica_reroute", "time_s": float(sim.now),
                "request_id": int(run.req.id), "task": int(run.task),
                "from_node": before, "to_node": int(run.node),
                "changed": before != int(run.node),
            })
            return result
        sim._reroute = reroute

        native_decide = sim.adjuster.decide
        def decide(_adjuster, _sim):
            plans_before = {}
            for req_id, row in getattr(_sim, "_active_workflow_tasks", {}).items():
                req = row["req"]
                if req.plan is not None:
                    plans_before[int(req_id)] = list(map(int, req.plan))
            counts_before = _sim.cnt.T.astype(int).tolist()
            result = native_decide(_sim)
            plans_after = {}
            for req_id, row in getattr(_sim, "_active_workflow_tasks", {}).items():
                req = row["req"]
                if req.plan is not None:
                    plans_after[int(req_id)] = list(map(int, req.plan))
            changes = []
            for req_id in plans_before.keys() & plans_after.keys():
                for task, (before, after) in enumerate(zip(plans_before[req_id], plans_after[req_id])):
                    if before != after:
                        changes.append({"request_id": req_id, "task": task,
                                        "from_node": before, "to_node": after})
            self.destination_events.append({
                "kind": "scheduled_relayout", "time_s": float(_sim.now),
                "changed_task_plans": changes,
                "counts_before": counts_before,
                "counts_after": _sim.cnt.T.astype(int).tolist(),
            })
            return result
        sim.adjuster.decide = MethodType(decide, sim.adjuster)

    EarlyWarningObserver._forecast_tasks = forecast
    EarlyWarningObserver.attach = attach
    return old_forecast, old_attach


def restore_capture(old):
    EarlyWarningObserver._forecast_tasks, EarlyWarningObserver.attach = old


def outcome_rows(observer, source_cell, seed):
    sampled = {int(x["ordinal"]): x for x in source_cell.get("sampled_states", [])}
    rows = []
    for sample in sorted(observer.samples.values(), key=lambda x: int(x["ordinal"])):
        ordinal = int(sample["ordinal"])
        previous = sampled.get(ordinal, {})
        previous_active = {
            int(r["request_id"]): r
            for r in previous.get("state", {}).get("active_workflows", [])
        }
        state = sample["state"]
        node = int(state["candidate_node"])
        forecasts = [("recipient", None, state["recipient_forecasts"])]
        forecasts.extend(("donor", int(d["donor_function"]), d["tasks_with_one_input_remaining"])
                         for d in state["donor_pressure"])
        for role, donor_f, items in forecasts:
            for item in items:
                if not item.get("forecastable"):
                    continue
                if int(item["candidate_node_at_capture"]) != node:
                    raise RuntimeError(f"seed {sample['seed']}: callback candidate mismatch")
                if not item.get("selected_node_matches_forecast_candidate"):
                    raise RuntimeError(
                        f"seed {sample['seed']} sample {ordinal}: forecast row is not assigned "
                        "to the captured candidate at callback time"
                    )
                req_id, task = int(item["request_id"]), int(item["task"])
                t0 = float(state["time_s"])
                horizon = float(state["next_nominal_relayout_s"])
                starts = [e for e in observer.start_events.get((req_id, task), [])
                          if float(e["time_s"]) >= t0 - EPS]
                starts.sort(key=lambda e: float(e["time_s"]))
                first_start = starts[0] if starts else None
                cutoff = float(first_start["time_s"]) if first_start else float("inf")
                events = [e for e in observer.destination_events
                          if e.get("request_id") == req_id and e.get("task") == task
                          and t0 - EPS <= float(e["time_s"]) <= cutoff + EPS]
                late = [e for e in events if e["kind"] == "late_bind"]
                relayout = [e for e in observer.destination_events
                            if e["kind"] == "scheduled_relayout"
                            and t0 - EPS <= float(e["time_s"]) <= cutoff + EPS]
                moves = [e for e in observer.move_events.get((req_id, task), [])
                         if t0 - EPS <= float(e["time_s"]) <= cutoff + EPS]
                reroutes = [e for e in events if e["kind"] == "no_replica_reroute"]
                function = int(item["task_function_at_capture"])
                relayout_effects = []
                for event in relayout:
                    before_count = int(event["counts_before"][node][function])
                    after_count = int(event["counts_after"][node][function])
                    changed_plan = [change for change in event["changed_task_plans"]
                                    if int(change["request_id"]) == req_id
                                    and int(change["task"]) == task]
                    relayout_effects.append({
                        "time_s": float(event["time_s"]),
                        "candidate_replica_count_before": before_count,
                        "candidate_replica_count_after": after_count,
                        "removed_last_candidate_replica": before_count > 0 and after_count == 0,
                        "task_plan_changes": changed_plan,
                    })
                old_active = previous_active.get(req_id, {})
                old_plan = old_active.get("plan_nodes", [])
                old_snapshot_plan = int(old_plan[task]) if task < len(old_plan) else None
                route_changes = [e for e in late if e["changed"]]
                if any(e["to_node"] != node for e in route_changes):
                    cause = "late_binding"
                elif any(e["to_node"] != node for e in reroutes):
                    cause = "no_replica_reroute"
                elif any(int(e["to_node"]) != node for e in moves):
                    cause = "request_mover"
                elif first_start and int(first_start["node"]) != node:
                    cause = "other_or_pre_sample_route"
                elif first_start:
                    cause = "unchanged_to_start"
                else:
                    cause = "not_started_in_replay"
                rows.append({
                    "seed": int(seed), "sample_ordinal": ordinal,
                    "sample_id": sample["sample_id"], "role": role,
                    "donor_function": donor_f, "request_id": req_id, "task": task,
                    "sample_time_s": t0, "next_nominal_relayout_s": horizon,
                    "candidate_node": node,
                    "plan_node_at_callback": int(item["snapshot_plan_node_at_capture"]),
                    "assigned_node_at_callback": item["snapshot_assigned_node_at_capture"],
                    "old_saved_snapshot_plan_node": old_snapshot_plan,
                    "old_snapshot_agrees_with_callback": old_snapshot_plan == int(item["snapshot_plan_node_at_capture"]),
                    "late_binding_after_sample": late,
                    "scheduled_relayout_effects_before_start": relayout_effects,
                    "request_moves_after_sample": moves,
                    "reroutes_after_sample": reroutes,
                    "first_start": first_start,
                    "destination_change_cause": cause,
                })
    return rows


def run_seed(seed):
    source = read_cell(seed)
    if not source.get("parity", {}).get("all_requests_completed"):
        raise RuntimeError(f"source seed {seed} was incomplete")
    old = install_exact_capture()
    try:
        replay = study.run_observer(int(seed), pilot=True)
    finally:
        restore_capture(old)
    observer = replay.pop("observer")
    metrics = replay["result"]["metrics"]
    service_hash = replay["result"].get("service_draw_hash")
    ref = source["reference_metrics"]
    if metrics.get("event_hash") != ref.get("event_hash"):
        raise RuntimeError(f"seed {seed}: event hash differs from consumed source")
    if service_hash != source["parity"].get("service_draw_hash"):
        raise RuntimeError(f"seed {seed}: service draw hash differs from consumed source")
    if metrics.get("n_unfinished") or metrics.get("n_completed") != metrics.get("n_arrived"):
        raise RuntimeError(f"seed {seed}: incomplete request cohort")
    rows = outcome_rows(observer, source, seed)
    if not rows:
        raise RuntimeError(f"seed {seed}: no forecasted task destinations captured")
    return {
        "seed": int(seed),
        "source_cell_sha256": sha(SOURCE / f"seed-{seed}.json.gz"),
        "parity": {"event_hash": metrics["event_hash"],
                   "service_draw_hash": service_hash,
                   "all_requests_completed": True},
        "sampled_states": len(observer.samples),
        "callback_time_route_consistency": {
            "forecast_rows": len(rows),
            "old_snapshot_agreements": sum(x["old_snapshot_agrees_with_callback"] for x in rows),
            "old_snapshot_disagreements": sum(not x["old_snapshot_agrees_with_callback"] for x in rows),
        },
        "destinations": rows,
    }


def summarize(results):
    rows = [r for result in results for r in result["destinations"]]
    by_role = {}
    for role in ("recipient", "donor"):
        group = [r for r in rows if r["role"] == role]
        causes = {}
        for row in group:
            causes[row["destination_change_cause"]] = causes.get(row["destination_change_cause"], 0) + 1
        by_role[role] = {"forecast_rows": len(group), "cause_counts": causes,
                         "callback_snapshot_disagreements": sum(not x["old_snapshot_agrees_with_callback"] for x in group)}
    return {"by_role": by_role, "forecast_rows": len(rows)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for seed in SEEDS:
        path = OUT / f"seed-{seed}.json"
        if path.exists():
            raise FileExistsError(f"refusing to overwrite {path}")
        result = run_seed(seed)
        path.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        results.append(result)
        print(seed, result["parity"], result["callback_time_route_consistency"], flush=True)
    report = {"study": "f7-shuffle-convergence-destination-audit-exact-v1",
              "source_study": "f7-shuffle-convergence-v1",
              "all_traces_previously_consumed": True,
              "seeds": list(SEEDS), "per_seed": [
                  {"seed": x["seed"], "callback_time_route_consistency": x["callback_time_route_consistency"]}
                  for x in results],
              "summary": summarize(results), "destinations": [
                  row for result in results for row in result["destinations"]]}
    report_path = OUT / "report.json"
    if report_path.exists():
        raise FileExistsError(f"refusing to overwrite {report_path}")
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2), flush=True)


if __name__ == "__main__":
    main()
