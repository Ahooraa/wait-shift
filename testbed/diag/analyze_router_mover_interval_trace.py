"""Summarize the registered training-only F7 router/mover interval traces."""
from __future__ import annotations

import gzip
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/host-network/transformer-router-f7-v2/interval-trace"
APPS = ("690.ml", "660.map-reduce")
SEEDS = (1303, 1304)
OUT = DATA / "analysis.json"


def read_json(path):
    return json.loads(path.read_text())


def percentile(values, p):
    vals = sorted(values)
    if not vals:
        return None
    return float(vals[min(len(vals) - 1, int((len(vals) - 1) * p))])


def analyze_cell(app, seed):
    directory = DATA / app / f"s{seed}"
    reference = read_json(directory / "reference.json")
    observed = read_json(directory / "instrumented.json")
    for key in ("arrival_hash", "initial_layout_hash", "event_hash", "metrics", "f7_adjustments"):
        if reference[key] != observed[key]:
            raise RuntimeError(f"reference/instrumented mismatch {app}/s{seed}: {key}")
    if observed["metrics"]["n_unfinished"] or observed["metrics"]["n_completed"] != observed["metrics"]["n_arrived"]:
        raise RuntimeError(f"incomplete cell {app}/s{seed}")

    tasks = defaultdict(lambda: {"routes": [], "ready": None, "enqueue": None,
                                "start": None, "complete": None,
                                "moves": [], "reroutes": []})
    task_path = directory / f"{app}.s{seed}.task-events.jsonl.gz"
    with gzip.open(task_path, "rt") as stream:
        for line in stream:
            event = json.loads(line)
            key = (int(event["request"]), int(event["task"]))
            row = tasks[key]
            kind = event["event"]
            if kind == "route":
                row["routes"].append(event)
            elif kind == "inputs_ready":
                row["ready"] = event
            elif kind == "enqueue":
                row["enqueue"] = event
            elif kind == "start":
                row["start"] = event
            elif kind == "complete":
                row["complete"] = event
            elif kind == "mover_move":
                row["moves"].append(event)
            elif kind == "reroute":
                row["reroutes"].append(event)

    decisions = {}
    decision_path = directory / f"{app}.s{seed}.decisions.jsonl.gz"
    with gzip.open(decision_path, "rt") as stream:
        for line in stream:
            decision = json.loads(line)
            key = (int(decision["request"]), int(decision["task"]))
            if key not in decisions or decision["time_s"] >= decisions[key]["time_s"]:
                decisions[key] = decision

    task_rows = []
    event_counts = defaultdict(int)
    for key, row in tasks.items():
        if not row["routes"]:
            continue
        route = row["routes"][-1]
        ready, enqueue, start = row["ready"], row["enqueue"], row["start"]
        if enqueue is None or start is None:
            continue
        decision = decisions.get(key, {})
        chosen = int(route["node"])
        idle_alternatives = sum(
            1 for candidate in decision.get("candidates", [])
            if int(candidate["node"]) != chosen and int(candidate["idle_count"]) > 0)
        moves_before_start = [move for move in row["moves"]
                              if route["time_s"] <= move["time_s"] <= start["time_s"]]
        qwait = max(0.0, float(start["time_s"] - enqueue["time_s"]))
        task_rows.append({
            "request": key[0], "task": key[1], "function": int(route["function"]),
            "route_kind": route["route_kind"], "route_time_s": float(route["time_s"]),
            "chosen_node": chosen,
            "inflight_same_function": int(route.get("inflight_before", 0)),
            "inflight_arriving_before_estimate": int(route.get("inflight_arriving_before_estimate", 0)),
            "queue_at_decision": int(route.get("queue_at_decision", 0)),
            "queue_at_input_ready": (int(ready["queue_at_input_ready"]) if ready else None),
            "idle_replicas_chosen_at_input_ready": (int(ready["idle_replicas"]) if ready else None),
            "busy_replicas_chosen_at_input_ready": (int(ready["busy_replicas"]) if ready else None),
            "eligible_idle_alternatives_at_decision": int(idle_alternatives),
            "queue_wait_s": qwait,
            "moved_before_start": bool(moves_before_start),
            "move_count_before_start": len(moves_before_start),
            "reroute_count": len(row["reroutes"]),
        })
        event_counts[route["route_kind"]] += 1

    waits = [row["queue_wait_s"] for row in task_rows]
    p95 = percentile(waits, .95)
    slow = [row for row in task_rows if row["queue_wait_s"] >= p95]
    intervals = read_json(next(directory.glob("*.intervals.json")))
    measurement = [row for row in intervals if row["phase"] == "measurement"]
    traffic = {name: sum(float(row["traffic_delta_mb"].get(name, 0.0)) for row in measurement)
               for name in ("same_host_mb", "cross_host_mb", "relocated_mb", "state_mb")}
    metrics = observed["metrics"]
    return {
        "app": app, "seed": seed, "parity": True,
        "event_hash": observed["event_hash"],
        "completion": {"arrived": metrics["n_arrived"], "completed": metrics["n_completed"],
                       "unfinished": metrics["n_unfinished"]},
        "workflow_makespan_s": {"mean": metrics["avg_makespan"], "p50": metrics["p50_makespan"],
                                 "p99": metrics["p99_makespan"]},
        "routing_decisions": {"total": int(observed["router"]["decisions"]),
                              "root": event_counts["root"], "late_bind": event_counts["late_bind"],
                              "mean_ms": observed["router"]["decision_ms_mean"],
                              "p95_ms": observed["router"]["decision_ms_p95"]},
        "task_queue_wait": {
            "joined_tasks": len(task_rows),
            "positive_wait": sum(value > 1e-9 for value in waits),
            "mean_s": statistics.mean(waits) if waits else None,
            "p50_s": percentile(waits, .50), "p95_s": p95,
            "p99_s": percentile(waits, .99), "max_s": max(waits) if waits else None,
        },
        "slowest_5pct_tasks": {
            "count": len(slow),
            "inflight_arriving_before_estimate": sum(row["inflight_arriving_before_estimate"] > 0 for row in slow),
            "queue_at_input_ready_positive": sum((row["queue_at_input_ready"] or 0) > 0 for row in slow),
            "chosen_node_idle_at_input_ready": sum((row["idle_replicas_chosen_at_input_ready"] or 0) > 0 for row in slow),
            "other_eligible_node_idle_at_decision": sum(row["eligible_idle_alternatives_at_decision"] > 0 for row in slow),
            "moved_before_start": sum(row["moved_before_start"] for row in slow),
            "examples": sorted(slow, key=lambda row: row["queue_wait_s"], reverse=True)[:10],
        },
        "measurement_intervals": {
            "count": len(measurement),
            "mean_queued_tasks": statistics.mean(row["queue_and_layout"]["queued_tasks"] for row in measurement),
            "max_queued_tasks": max(row["queue_and_layout"]["queued_tasks"] for row in measurement),
            "max_inflight_at_boundary": max(row["queue_and_layout"]["inflight_routed_tasks"] for row in measurement),
            "mover_actions": sum(row["mover_and_reroute_actions"]["mover"] for row in measurement),
            "reroute_actions": sum(row["mover_and_reroute_actions"]["reroute"] for row in measurement),
            "actual_replica_layout_changes": sum(row["actual_replica_matrix_changes"] for row in measurement),
            "traffic_mb": traffic,
        },
    }


def main():
    rows = [analyze_cell(app, seed) for app in APPS for seed in SEEDS]
    output = {"training_only": True, "evaluation_seeds_read": False,
              "cells": rows,
              "interpretation_guard": "Idle alternatives are observed at route-decision time, not guaranteed to remain idle at input arrival."}
    OUT.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"cells": len(rows), "all_parity": all(row["parity"] for row in rows),
                      "output": str(OUT)}, indent=2))


if __name__ == "__main__":
    main()
