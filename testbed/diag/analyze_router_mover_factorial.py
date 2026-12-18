"""Summarise complete pairs from the registered router/mover diagnostic."""
from __future__ import annotations

from collections import Counter
import gzip
import json

from testbed.diag.router_mover_factorial import BASE, BIN_S, CELLS, OUT


def first_excess(learned, control, measure, threshold=10):
    for bucket in sorted(set(learned) | set(control), key=int):
        gaps = measure(learned.get(bucket, {}), control.get(bucket, {}))
        if gaps and max(gaps.values()) >= threshold:
            return {"start_s": int(bucket) * BIN_S, "excess": gaps}
    return None


def queue_excess(a, b):
    first, second = a.get("queue_peak", {}), b.get("queue_peak", {})
    return {key: count - second.get(key, 0) for key, count in first.items()
            if count - second.get(key, 0) >= 10}


def move_excess(a, b):
    return {"periodic": a.get("moves", {}).get("periodic", 0)
            - b.get("moves", {}).get("periodic", 0)}


def move_details(row, surge):
    name = f"{row['app']}.s{row['seed']}.{row['router']}.mover-{row['mover']}"
    file = OUT / f"{name}.moves.jsonl.gz"
    request_moves = Counter()
    periodic_task_moves = Counter()
    returns = 0
    first_periodic = None
    surge_times = Counter()
    with gzip.open(file, "rt") as stream:
        for line in stream:
            t, req, task, _, _, _, cause, _, returned = json.loads(line)
            request_moves[req] += 1
            returns += returned
            if cause == "periodic":
                periodic_task_moves[req, task] += 1
                if first_periodic is None:
                    first_periodic = t
                if surge is not None and surge <= t < surge + BIN_S:
                    surge_times[t] += 1
    if sum(request_moves.values()) != row["metrics"]["n_moved"]:
        raise RuntimeError(f"unreconciled moves: {name}")
    if returns != row["trace"]["return_moves"]:
        raise RuntimeError(f"unreconciled return moves: {name}")
    return {
        "requests_with_multiple_relocations": sum(v > 1 for v in request_moves.values()),
        "tasks_with_multiple_periodic_moves": sum(v > 1 for v in periodic_task_moves.values()),
        "max_periodic_moves_for_one_task": max(periodic_task_moves.values(), default=0),
        "first_periodic_move_s": first_periodic,
        "periodic_moves_at_each_tick_in_surge_bin": dict(surge_times),
    }


def pair(control, learned):
    for key in ("seed", "app", "mover", "arrival_hash", "initial_layout_hash", "checkpoint_sha256"):
        if learned[key] != control[key]:
            raise RuntimeError(f"unmatched {key} for {learned['app']}")

    ct, lt = control["trace"], learned["trace"]
    first = lt["first_override"]
    match = None
    if first is not None:
        identity = ("request", "task", "kind")
        reference = next((row for row in ct["first_routes"]
                          if all(row[key] == first[key] for key in identity)), None)
        if reference is not None:
            match = all(reference[key] == first[key] for key in (
                "time_s", "candidate_nodes", "event_prefix_sha256", "candidates"))
            match = match and reference["chosen_node"] == first["completion_node"]
        first = {key: first[key] for key in (
            "kind", "request", "task", "time_s", "function", "source", "completion_node",
            "chosen_node", "candidates")}
        first["matched_reference_state"] = match

    summary = {
        "first_override": first,
        "first_excess_queue_bin": first_excess(lt["windows"], ct["windows"], queue_excess),
        "first_excess_mover_bin": first_excess(lt["windows"], ct["windows"], move_excess),
    }
    surge = summary["first_excess_mover_bin"]
    if surge:
        start = surge["start_s"]
        summary["adjustments_around_surge"] = {
            name: [tick for tick in trace["ticks"]
                   if start - BIN_S <= tick["time_s"] < start + 2 * BIN_S]
            for name, trace in (("completion-time", ct), ("graph-set", lt))
        }
    for name, row in (("completion-time", control), ("graph-set", learned)):
        trace = row["trace"]
        repeated = sum(count for moves, count in trace["move_task_histogram"].items()
                       if int(moves) > 1)
        summary[name] = dict(
            row["metrics"], repeated_tasks=repeated, return_moves=trace["return_moves"],
            layout_changes=sum(w["layouts"] for w in trace["windows"].values()),
            periodic_moves=sum(w["moves"].get("periodic", 0) for w in trace["windows"].values()),
            **move_details(row, surge["start_s"] if surge else None))
    return summary


def main():
    report = {}
    for app, seed in CELLS.items():
        entry = report[app] = {}
        reference_path = BASE / "stage1" / f"{app}.s{seed}.completion-time.json"
        for mode in ("on", "off"):
            paths = [OUT / f"{app}.s{seed}.{arm}.mover-{mode}.json"
                     for arm in ("completion-time", "graph-set")]
            if not all(path.exists() for path in paths):
                continue
            control, learned = (json.loads(path.read_text()) for path in paths)
            entry[mode] = pair(control, learned)
            if mode == "on" and reference_path.exists():
                prior = json.loads(reference_path.read_text())
                if all(prior[k] == control[k] for k in ("arrival_hash", "initial_layout_hash")):
                    exact = prior["metrics"]["event_hash"] == control["metrics"]["event_hash"]
                    entry[mode]["archived_control_exact"] = exact
                    if not exact:
                        raise RuntimeError(f"archived completion-time control diverged for {app}")
                else:
                    entry[mode]["archived_control_exact"] = "different scenario"

        if {"on", "off"} <= entry.keys():
            entry["mover_effect_on_gap_s"] = {
                m: (entry["on"]["graph-set"][m] - entry["on"]["completion-time"][m])
                - (entry["off"]["graph-set"][m] - entry["off"]["completion-time"][m])
                for m in ("avg_makespan", "p99_makespan")}
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
