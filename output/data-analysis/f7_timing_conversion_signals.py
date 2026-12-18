"""Evaluate past-only shuffle-convergence estimates in saved conversion states."""
from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "results/host-network/f7-timing-aware-conversion-v1/stage1"
OUT = ROOT / "output/data-analysis/f7-timing-aware-conversion-signals.csv"


def distinct_ids(rows):
    return {int(row[0]) for row in rows}


def signal_row(summary_path):
    pair = json.loads(summary_path.read_text(encoding="utf-8"))
    seed = int(pair["seed"])
    tag = pair["stratum"]
    with gzip.open(STAGE / f"s{seed}" / "timing-policy-capture.json.gz", "rt", encoding="utf-8") as stream:
        capture = json.load(stream)
    decision = capture["study_samples"][tag]
    state = decision["observable_state"]
    node = int(pair["node"])
    donor = int(pair["tested_conversion_donor"])
    recipient = int(pair["recipient_function"])
    n_nodes = len(state["hosts"])
    n_functions = len(state["counts"])
    queues = state["queues"]
    now = float(decision["time_s"])
    time_to_relayout = max(0.0, float(decision["nominal_next_relayout_s"]) - now)

    recipient_node_queue = queues[node * n_functions + recipient]
    recipient_all_queues = [queues[k * n_functions + recipient] for k in range(n_nodes)]
    donor_node_queue = queues[node * n_functions + donor]
    donor_all_queues = [queues[k * n_functions + donor] for k in range(n_nodes)]

    queued_recipient_ids = set().union(*(distinct_ids(q) for q in recipient_all_queues))
    queued_donor_ids = set().union(*(distinct_ids(q) for q in donor_all_queues))

    # Find the join task by its three incoming map branches in each workflow.
    # pending[join] is the number of parent state arrivals still outstanding.
    workflows_with_join = 0
    workflows_with_partial_maps = 0
    workflows_with_all_maps_arrived = 0
    map_tasks_running = 0
    map_tasks_unstarted_assigned_here = 0
    donor_requests_unstarted_here = set()
    donor_tasks_unstarted_here = 0
    donor_tasks_ready_here = 0
    donor_requests_one_input_pending_here = set()
    donor_tasks_one_input_pending_here = 0
    donor_requests_one_parent_active_here = set()
    donor_tasks_one_parent_active_here = 0
    donor_requests_unstarted_anywhere = set()
    donor_tasks_unstarted_anywhere = 0
    joins_planned_here = 0
    joins_one_map_input_pending_here = 0
    last_map_input_running_here = 0
    last_map_input_ready_here = 0
    predicted_map_input_arrivals_s = []
    predicted_join_eta = {}

    completed = set()
    started_at = {}
    past_map_durations = []
    task_functions = {}
    for workflow in state["active_workflows"]:
        task_functions = {task: int(function)
                          for task, function in enumerate(workflow["functions"])}
        break
    for row in capture["task_trace"]:
        request_id, task = int(row[0]), int(row[2])
        function = task_functions.get(task)
        started_s, ended_s = float(row[6]), float(row[7])
        if started_s <= now:
            started_at[(request_id, task)] = started_s
        if ended_s <= now:
            completed.add((request_id, task))
            if function == 0:
                past_map_durations.append(ended_s - started_s)

    for workflow in state["active_workflows"]:
        rid = int(workflow["request_id"])
        not_started = set(map(int, workflow["not_started"]))
        functions = list(map(int, workflow["functions"]))
        parents = workflow["parents"]
        pending = workflow["pending"]
        plan = workflow["plan"]
        joins = [t for t, f in enumerate(functions) if f == recipient and len(parents[t]) >= 2]
        for join in joins:
            if join not in not_started:
                continue
            if plan is not None and int(plan[join]) == node:
                joins_planned_here += 1
                map_parents = [int(parent) for parent in parents[join]
                               if functions[int(parent)] == 0]
                missing_maps = [parent for parent in map_parents
                                if (rid, parent) not in completed]
                if int(pending[join]) == 1 and len(missing_maps) == 1:
                    parent = missing_maps[0]
                    joins_one_map_input_pending_here += 1
                    if parent not in not_started and (rid, parent) in started_at:
                        age = max(0.0, now - started_at[(rid, parent)])
                        survivors = [duration - age for duration in past_map_durations
                                     if duration > age]
                        if survivors:
                            remaining_s = sum(survivors) / len(survivors)
                        elif past_map_durations:
                            remaining_s = sum(past_map_durations) / len(past_map_durations)
                        else:
                            remaining_s = None
                        if remaining_s is not None:
                            source_node = int(plan[parent])
                            same_host = state["hosts"][source_node] == state["hosts"][node]
                            size_mb = next(
                                float(size) for source, target, size in workflow["edge_sizes_mb"]
                                if int(source) == parent and int(target) == join
                            )
                            transfer_s = size_mb / (2000.0 if same_host else 120.0)
                            eta_s = remaining_s + transfer_s
                            predicted_map_input_arrivals_s.append(eta_s)
                            predicted_join_eta[(rid, join)] = eta_s
                            last_map_input_running_here += 1
                    elif parent in not_started and int(pending[parent]) == 0:
                        last_map_input_ready_here += 1
            workflows_with_join += 1
            n_arrived = len(parents[join]) - int(pending[join])
            if n_arrived > 0:
                workflows_with_partial_maps += 1
            if int(pending[join]) == 0:
                workflows_with_all_maps_arrived += 1
            for parent in parents[join]:
                parent = int(parent)
                if functions[parent] != 0:
                    continue
                if parent not in not_started and (rid, parent) not in completed:
                    map_tasks_running += 1
                if parent in not_started and plan is not None and int(plan[parent]) == node:
                    map_tasks_unstarted_assigned_here += 1

        for task, function in enumerate(functions):
            if function != donor or task not in not_started:
                continue
            donor_tasks_unstarted_anywhere += 1
            donor_requests_unstarted_anywhere.add(rid)
            if plan is not None and int(plan[task]) == node:
                donor_tasks_unstarted_here += 1
                donor_requests_unstarted_here.add(rid)
                donor_tasks_ready_here += int(pending[task]) == 0
                if int(pending[task]) == 1:
                    donor_tasks_one_input_pending_here += 1
                    donor_requests_one_input_pending_here.add(rid)
                    missing_parents = [int(parent) for parent in parents[task]
                                       if (rid, int(parent)) not in completed]
                    if len(missing_parents) == 1:
                        parent = missing_parents[0]
                        parent_active = (parent not in not_started
                                         or (parent in not_started and int(pending[parent]) == 0))
                        if parent_active:
                            donor_tasks_one_parent_active_here += 1
                            donor_requests_one_parent_active_here.add(rid)

    map_busy_elapsed = [float(x) for k in range(n_nodes) for x in state["busy_elapsed_s"][k][0]]
    estimated_arrivals_before_relayout = sum(
        eta <= time_to_relayout for eta in predicted_map_input_arrivals_s
    )
    task_outcomes = {(int(item[0]), int(item[2])): item for item in capture["task_trace"]}
    observed_join_arrivals = []
    for (request_id, task), eta_s in predicted_join_eta.items():
        outcome = task_outcomes.get((request_id, task))
        if outcome is None:
            continue
        actual_s = float(outcome[5]) - now
        if actual_s >= 0.0:
            observed_join_arrivals.append((eta_s, actual_s))
    observed_before_relayout = sum(actual_s <= time_to_relayout
                                   for _eta_s, actual_s in observed_join_arrivals)
    row = {
        "seed": seed,
        "stratum": tag,
        "classification": pair["classification"],
        "p99_change_percent": 100.0 * float(pair["p99_relative_delta"]),
        "decision_time_s": float(pair["decision_time_s"]),
        "seconds_to_relayout": float(pair["seconds_to_nominal_relayout"]),
        "node": node,
        "recipient_queue_local": len(recipient_node_queue),
        "recipient_queued_workflows_global": len(queued_recipient_ids),
        "active_workflows_with_unstarted_join": workflows_with_join,
        "join_workflows_with_some_map_inputs_arrived": workflows_with_partial_maps,
        "join_workflows_with_all_map_inputs_arrived": workflows_with_all_maps_arrived,
        "joins_planned_to_candidate_node": joins_planned_here,
        "joins_with_one_map_input_pending": joins_one_map_input_pending_here,
        "last_map_input_running": last_map_input_running_here,
        "last_map_input_ready": last_map_input_ready_here,
        "estimated_map_inputs_arriving_before_relayout": estimated_arrivals_before_relayout,
        "observed_predicted_joins_ready_before_relayout": observed_before_relayout,
        "predicted_join_count_with_observed_readiness": len(observed_join_arrivals),
        "median_eta_error_s": (
            sorted(actual_s - eta_s for eta_s, actual_s in observed_join_arrivals)
            [len(observed_join_arrivals) // 2] if observed_join_arrivals else None
        ),
        "median_estimated_map_input_arrival_s": (
            sorted(predicted_map_input_arrivals_s)[len(predicted_map_input_arrivals_s) // 2]
            if predicted_map_input_arrivals_s else None
        ),
        "map_branches_running": map_tasks_running,
        "map_branches_unstarted_planned_to_conversion_node": map_tasks_unstarted_assigned_here,
        "map_busy_instances_global": len(map_busy_elapsed),
        "map_busy_elapsed_seconds_max": max(map_busy_elapsed, default=0.0),
        "donor_function": donor,
        "donor_replicas_local_before": int(pair["score_details"]["donor_replicas_before_local"]),
        "donor_queue_local": len(donor_node_queue),
        "donor_queued_workflows_global": len(queued_donor_ids),
        "donor_unstarted_workflows_global": len(donor_requests_unstarted_anywhere),
        "donor_unstarted_tasks_global": donor_tasks_unstarted_anywhere,
        "donor_unstarted_workflows_planned_to_node": len(donor_requests_unstarted_here),
        "donor_unstarted_tasks_planned_to_node": donor_tasks_unstarted_here,
        "donor_ready_tasks_planned_to_node": donor_tasks_ready_here,
        "donor_tasks_one_input_pending_planned_to_node": donor_tasks_one_input_pending_here,
        "donor_workflows_one_input_pending_planned_to_node": len(donor_requests_one_input_pending_here),
        "donor_tasks_with_one_active_parent_planned_to_node": donor_tasks_one_parent_active_here,
        "donor_workflows_with_one_active_parent_planned_to_node": len(donor_requests_one_parent_active_here),
        "donor_queue_start_p99_keep_s": pair["donor_queue_to_start_p99_keep_s"],
        "donor_queue_start_p99_convert_s": pair["donor_queue_to_start_p99_convert_s"],
        "recipient_queue_start_p99_keep_s": pair["recipient_queue_to_start_p99_keep_s"],
        "recipient_queue_start_p99_convert_s": pair["recipient_queue_to_start_p99_convert_s"],
    }
    return row


def main():
    rows = [r for p in sorted(STAGE.glob("s*/pairs/*.summary.json")) if (r := signal_row(p))]
    fields = list(rows[0])
    with OUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} material states to {OUT}")
    for row in rows:
        print(row["seed"], row["stratum"], row["classification"],
              f"q={row['recipient_queue_local']}",
              f"partial={row['join_workflows_with_some_map_inputs_arrived']}",
              f"join-ready={row['join_workflows_with_all_map_inputs_arrived']}",
              f"near-map={row['estimated_map_inputs_arriving_before_relayout']}",
              f"donor-planned-local={row['donor_unstarted_workflows_planned_to_node']}",
              f"delta={row['p99_change_percent']:+.2f}%")


if __name__ == "__main__":
    main()
