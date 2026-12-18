"""Analyze the frozen, corrected actual-delivery HOST-1 Video capture."""
from collections import Counter
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/host-network/host1-video-later-capture-v2"
OUT = DATA / "analysis.json"
SEEDS = (474, 475, 476, 477, 478, 479)
LEVELS = ("medium", "high")


def violations(layout, bank):
    obs = bank["observation"]
    x = np.asarray(layout, dtype=int)
    current = np.asarray(bank["current"], dtype=int)
    target = np.asarray(bank["target"], dtype=int)
    weights = np.asarray([f[2] for f in obs["functions"]], dtype=float)
    capacity = np.asarray(obs["capacity"], dtype=float)
    fail = []
    if (x < 0).any():
        fail.append("missing_donor_replica")
    if not np.array_equal(x.sum(axis=0), target.sum(axis=0)):
        fail.append("count_preservation")
    if (x @ weights > capacity + 1e-9).any():
        fail.append("capacity")
    if int(np.maximum(x-current, 0).sum()) > int(np.maximum(target-current, 0).sum()):
        fail.append("addition_budget")
    if int(np.maximum(current-x, 0).sum()) > int(np.maximum(current-target, 0).sum()):
        fail.append("removal_budget")
    if (x.sum(axis=0) < 1).any():
        fail.append("stage_coverage")
    return fail


def path_exchange_audit(path, bank):
    pf, cf, source_host, dest_host = map(int, path)
    target = np.asarray(bank["target"], dtype=int)
    hosts = np.asarray(bank["observation"]["node_to_machine"], dtype=int)
    counts = Counter()
    feasible = []
    attempts = 0
    for src in np.flatnonzero((hosts == source_host) & (target[:, pf] > 0)):
        for dst in np.flatnonzero((hosts == dest_host) & (target[:, cf] > 0)):
            if src == dst:
                continue
            attempts += 1
            candidate = target.copy()
            candidate[src, pf] -= 1
            candidate[dst, pf] += 1
            candidate[dst, cf] -= 1
            candidate[src, cf] += 1
            reasons = violations(candidate, bank)
            if reasons:
                counts.update(reasons)
            elif not np.array_equal(candidate, target):
                feasible.append({
                    "source_node": int(src), "destination_node": int(dst),
                    "layout": candidate.tolist(),
                })
            else:
                counts["no_change"] += 1
    return {"path": [pf, cf, source_host, dest_host], "attempts": attempts,
            "feasible_distinct_exchanges": feasible, "rejection_counts": dict(counts)}


def analyze_cell(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("study") != "HOST-1 Video later scheduled capture v2":
        raise ValueError(f"Wrong study identity: {path}")
    base, obs = data["baseline"], data["instrumented"]
    checks = {
        "event_hash": base.get("event_hash") == obs.get("event_hash"),
        "arrival_hash": base.get("arrival_hash") == obs.get("arrival_hash"),
        "p99": base["metrics"].get("p99_makespan") == obs["metrics"].get("p99_makespan"),
        "completed_count": base["metrics"].get("n_completed") == obs["metrics"].get("n_completed"),
        "completed_request_ids": base.get("completed_request_ids_sha256") == obs.get("completed_request_ids_sha256"),
        "cross_host_mb": base["resources"].get("cross_host_mb") == obs["resources"].get("cross_host_mb"),
        "observer_unmatched_state_events": obs["observer"].get("unmatched_state_events") == 0,
        "observer_scheduled_delivered_accounting":
            obs["observer"].get("scheduled_state_events")
            == obs["observer"].get("delivered_state_events", 0)
            + obs["observer"].get("pending_state_events", 0),
    }
    if not all(checks.values()):
        raise ValueError(f"Saved parity failure: {path.name}: {checks}")
    callbacks = data["callbacks"]
    details = []
    all_feasible_layouts = set()
    for i, bank in enumerate(callbacks):
        decision_time = float(bank["observation"]["time"])
        history = bank["routing_history_60s"]
        if not bank["routing_history_cutoff"].get("all_before_decision"):
            raise ValueError(f"History marked non-past in {path.name} callback {i}")
        if any(float(x["time"]) > decision_time for x in history):
            raise ValueError(f"Future handoff leaked into callback history: {path.name} callback {i}")
        cross_total = sum(float(x["mb"]) for x in history
                          if int(x["source_host"]) != int(x["destination_host"]))
        flows = Counter()
        for row in history:
            if row["producer_function"] is None:
                continue
            if int(row["source_host"]) == int(row["destination_host"]):
                continue
            key = (int(row["producer_function"]), int(row["consumer_function"]),
                   int(row["source_host"]), int(row["destination_host"]))
            flows[key] += float(row["mb"])
        qualifying = [
            {"pair": list(key), "mb": amount, "share": amount/cross_total}
            for key, amount in sorted(flows.items())
            if cross_total > 0 and amount >= 1.0 and amount >= 0.10*cross_total
        ]
        if qualifying != bank["qualifying_paths"]:
            raise ValueError(f"Saved path qualification mismatch: {path.name} callback {i}")
        path_audits = [path_exchange_audit(row["pair"], bank) for row in qualifying]
        feasible_paths = [x for x in path_audits if x["feasible_distinct_exchanges"]]
        for row in feasible_paths:
            for exchange in row["feasible_distinct_exchanges"]:
                all_feasible_layouts.add(json.dumps(exchange["layout"], separators=(",", ":")))
        slot = next((x for x in bank["candidate_slots"]
                     if x.get("slot") == "routed_cross_host_pair_exchange"), None)
        ranked = None if slot is None else slot.get("detail", {}).get("ranked_pair")
        selected_feasible = bool(slot and slot.get("status") == "candidate"
                                 and ranked is not None
                                 and any(list(map(int, row["path"])) == list(map(int, ranked))
                                         and row["feasible_distinct_exchanges"] for row in path_audits))
        following = bank.get("handoffs_following", [])
        persistent = []
        for p in qualifying:
            pair = list(map(int, p["pair"]))
            amount = sum(float(x["mb"]) for x in following
                         if [x["producer_function"], x["consumer_function"],
                             x["source_host"], x["destination_host"]] == pair)
            if amount:
                persistent.append({"pair": pair, "mb": amount})
        details.append({
            "callback_index": i + 1,
            "phase": "first" if i == 0 else "later",
            "time_s": decision_time,
            "total_cross_host_handoff_mb_60s": cross_total,
            "qualifying_paths": qualifying,
            "path_exchange_audits": path_audits,
            "any_qualifying_path_has_feasible_exchange": bool(feasible_paths),
            "frozen_generator_pair": ranked,
            "frozen_generator_selected_qualifying_feasible_exchange": selected_feasible,
            "following_interval_cross_host_mb": sum(float(x["mb"]) for x in following
                                                       if x["source_host"] != x["destination_host"]),
            "following_interval_persistent_paths": persistent,
            "candidate_slots": bank["candidate_slots"],
        })
    later_opportunities = sum(
        x["any_qualifying_path_has_feasible_exchange"] for x in details if x["phase"] == "later"
    )
    first_opportunity = bool(details and details[0]["any_qualifying_path_has_feasible_exchange"])
    return {
        "seed": int(base["seed"]), "demand": base["demand"], "checks": checks,
        "callback_count": len(details), "first_callback_opportunity": first_opportunity,
        "later_callback_opportunities": int(later_opportunities),
        "has_later_opportunity": bool(later_opportunities),
        "distinct_feasible_exchange_layouts": len(all_feasible_layouts),
        "F7_P99_s": base["metrics"].get("p99_makespan"),
        "F7_cross_host_MB": base["resources"].get("cross_host_mb"),
        "F7_cross_host_MB_per_completion": (
            base["resources"].get("cross_host_mb", 0.0)
            / max(1, base["metrics"].get("n_completed", 0))
        ),
        "completed": base["metrics"].get("n_completed"),
        "completed_request_ids_sha256": base["completed_request_ids_sha256"],
        "observer": obs["observer"],
        "callbacks": details,
    }


def main():
    summaries = []
    for seed in SEEDS:
        for level in LEVELS:
            path = DATA / f"650.vid.s{seed}.{level}.json"
            if not path.exists():
                raise FileNotFoundError(f"Missing registered cell: {path.name}")
            summaries.append(analyze_cell(path))
    report = {}
    for level in LEVELS:
        rows = [x for x in summaries if x["demand"] == level]
        recurrence = sum(x["has_later_opportunity"] for x in rows)
        full_coverage = sum(
            bool(x["checks"]) and all(x["checks"].values()) and x["callback_count"] > 1
            for x in rows
        )
        report[level] = {
            "traces": len(rows),
            "fully_instrumented_traces": full_coverage,
            "first_callback_opportunity_traces": sum(x["first_callback_opportunity"] for x in rows),
            "later_callback_opportunity_traces": recurrence,
            "later_callback_opportunities": sum(x["later_callback_opportunities"] for x in rows),
            "recurrence_gate_required_traces": 3,
            "recurrence_gate_pass": recurrence >= 3,
            "close_coverage_required_traces": 3,
            "close_coverage_pass": full_coverage >= 3,
        }
    valid = all(all(x["checks"].values()) for x in summaries)
    if not valid:
        decision = "FIX_MEASUREMENT"
    elif all(report[level]["recurrence_gate_pass"] for level in LEVELS):
        decision = "ADVANCE_TO_SEPARATELY_REGISTERED_REPLAY"
    elif all(report[level]["close_coverage_pass"] for level in LEVELS):
        decision = "CLOSE_LATER_CALLBACK_VARIANT"
    else:
        decision = "INSUFFICIENT_COVERAGE"
    output = {"study": "HOST-1 Video later scheduled capture v2",
              "seeds": list(SEEDS), "demand_levels": list(LEVELS),
              "qualified_path_threshold": {"minimum_cross_host_MB": 1.0,
                                           "minimum_share_of_all_cross_host_handoffs": 0.10},
              "decision": decision, "by_demand": report, "traces": summaries}
    OUT.write_text(json.dumps(output, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"decision": decision, "by_demand": report,
                      "trace_counts": {level: len([x for x in summaries if x["demand"] == level])
                                       for level in LEVELS},
                      "analysis_file": str(OUT)}, indent=2))


if __name__ == "__main__":
    main()
