"""Summarize the frozen observer-only F7 destination-capture study."""
from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "results/host-network/f7-shuffle-route-aware-v1"
REPORT = RUNS / "report.json"
CSV = ROOT / "output/data-analysis/f7-shuffle-route-aware-summary.csv"
SEEDS = (2405, 2406, 2407, 2408)


def load_cells():
    cells = []
    for seed in SEEDS:
        path = RUNS / "cells" / f"seed-{seed}.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            cell = json.load(stream)
        if cell.get("seed") != seed or cell.get("parity", {}).get("metrics_equal") is not True:
            raise RuntimeError(f"seed {seed}: identity or parity check failed")
        if cell.get("metrics", {}).get("n_unfinished") != 0:
            raise RuntimeError(f"seed {seed}: incomplete request cohort")
        cells.append(cell)
    return cells


def unique_observations(cells):
    rows = {}
    for cell in cells:
        for row in cell["destination_lineage"]:
            key = (int(row["seed"]), row["sample_id"], int(row["request_id"]),
                   int(row["task"]), int(row["candidate_node"]), row["role"])
            rows[key] = row
    return list(rows.values())


def early_summary(rows):
    predicted = [r for r in rows if r["predicted_ready_before_nominal_relayout"]]
    actual = [r for r in rows if r["ready_at_predicted_node_before_horizon"]]
    tp = sum(bool(r["ready_at_predicted_node_before_horizon"]) for r in predicted)
    errors = [abs((float(r["first_ready"]["time_s"]) - float(r["sample_time_s"]))
                  - float(r["predicted_route_eta_s"]))
              for r in actual if r.get("first_ready")]
    n = len(rows)
    return {
        "observations": n,
        "distinct_tasks": len({(r["seed"], r["request_id"], r["task"]) for r in rows}),
        "predicted_before_relayout": len(predicted),
        "predicted_negative": n - len(predicted),
        "actual_before_relayout_at_predicted_node": len(actual),
        "true_positive": int(tp),
        "false_positive": int(len(predicted) - tp),
        "false_negative": int(len(actual) - tp),
        "precision": None if not predicted else tp / len(predicted),
        "recall": None if not actual else tp / len(actual),
        "median_abs_eta_error_s": None if not errors else statistics.median(errors),
        "eta_error_n": len(errors),
        "one_class_prediction": len(predicted) in (0, n),
        "one_class_observed_outcome": len(actual) in (0, n),
    }


def main():
    cells = load_cells()
    rows = unique_observations(cells)
    singles = [r for r in rows if r["route_kind"] == "single_parent_late_bind"]
    joins = [r for r in rows if r["route_kind"] == "multi_parent_arrival_plan"]
    native_decisions = [r for r in singles if r["actual_late_bind_before_horizon"] is not None]
    matched = sum(bool(r["destination_top1_observed"]) for r in native_decisions)
    by_seed = []
    for cell in cells:
        seed_rows = [r for r in rows if int(r["seed"]) == int(cell["seed"])]
        seed_singles = [r for r in seed_rows if r["route_kind"] == "single_parent_late_bind"]
        seed_decisions = [r for r in seed_singles if r["actual_late_bind_before_horizon"] is not None]
        seed_join = [r for r in seed_rows if r["route_kind"] == "multi_parent_arrival_plan"]
        started_join = [r for r in seed_join if r["first_start"] is not None]
        early = {role: early_summary([r for r in seed_rows if r["role"] == role])
                 for role in ("recipient", "donor")}
        by_seed.append({
            "seed": int(cell["seed"]), "opportunities": int(cell["opportunities"]),
            "sampled_states": int(cell["sampled_state_count"]),
            "forecast_rows": len(seed_rows), "single_parent_decisions": len(seed_decisions),
            "late_bind_top1_correct": sum(bool(r["destination_top1_observed"]) for r in seed_decisions),
            "late_bind_top1_accuracy": None if not seed_decisions else
                sum(bool(r["destination_top1_observed"]) for r in seed_decisions) / len(seed_decisions),
            "late_bind_changed_plan": sum(bool(r["actual_late_bind_before_horizon"]["changed"])
                                           for r in seed_decisions),
            "multi_parent_plan_rows": len(seed_join),
            "multi_parent_first_starts_matching_plan": sum(bool(r["arrival_plan_matches_first_start"])
                                                            for r in started_join),
            "multi_parent_first_starts": len(started_join),
            "recipient_early_warning": early["recipient"], "donor_early_warning": early["donor"],
            "metrics": cell["metrics"], "parity": cell["parity"],
        })

    role_summaries = {role: early_summary([r for r in rows if r["role"] == role])
                      for role in ("recipient", "donor")}
    traces_with_decisions = sum(any(r["seed"] == seed for r in native_decisions) for seed in SEEDS)
    destination_accuracy = None if not native_decisions else matched / len(native_decisions)
    changed = sum(bool(r["actual_late_bind_before_horizon"]["changed"])
                  for r in native_decisions)
    moves = sum(bool(r["request_moves_before_start"]) for r in rows)
    reroutes = sum(bool(r["no_replica_reroutes_before_start"]) for r in rows)
    relayout_plan_changes = sum(bool([e for e in r["scheduled_relayout_events_before_start"]
                                      if e.get("plan_changes")]) for r in rows)
    numeric_gate = {
        "at_least_30_unique_route_decisions_across_at_least_3_traces":
            len(native_decisions) >= 30 and traces_with_decisions >= 3,
        "single_parent_destination_top1_ge_70pct":
            destination_accuracy is not None and destination_accuracy >= 0.70,
    }
    for role, summary in role_summaries.items():
        numeric_gate[f"{role}_precision_ge_70pct"] = summary["precision"] is not None and summary["precision"] >= 0.70
        numeric_gate[f"{role}_recall_ge_50pct"] = summary["recall"] is not None and summary["recall"] >= 0.50
        numeric_gate[f"{role}_median_eta_error_le_0_25s"] = (
            summary["median_abs_eta_error_s"] is not None and summary["median_abs_eta_error_s"] <= 0.25)

    report = {
        "study": "f7-shuffle-route-aware-v1", "seeds": list(SEEDS),
        "fresh_traces_complete": len(cells), "all_native_observer_parity_passed": True,
        "all_request_cohorts_complete": True,
        "sampling": {"eligible_opportunities": sum(int(c["opportunities"]) for c in cells),
                     "sampled_states": sum(int(c["sampled_state_count"]) for c in cells),
                     "unique_observations": len(rows),
                     "unique_tasks_by_role": {role: role_summaries[role]["distinct_tasks"]
                                               for role in role_summaries}},
        "route_lineage": {
            "single_parent_late_bind_observations": len(singles),
            "native_late_bind_decisions_before_horizon": len(native_decisions),
            "preview_matches_native_late_bind": matched,
            "preview_top1_accuracy": destination_accuracy,
            "native_late_bind_changed_arrival_plan": changed,
            "multi_parent_arrival_plan_observations": len(joins),
            "multi_parent_join_bind_enabled": False,
            "multi_parent_first_starts_matching_plan": sum(bool(r["arrival_plan_matches_first_start"])
                                                            for r in joins if r["first_start"] is not None),
            "multi_parent_first_starts": sum(r["first_start"] is not None for r in joins),
            "sampled_rows_with_request_move_before_start": moves,
            "sampled_rows_with_no_replica_reroute_before_start": reroutes,
            "sampled_rows_with_relayout_plan_change_before_start": relayout_plan_changes,
        },
        "early_warning": role_summaries, "per_trace": by_seed,
        "registered_numeric_gate": numeric_gate,
        "one_class_warning": {role: {"no_negative_predictions": role_summaries[role]["predicted_negative"] == 0,
                                     "no_negative_observed_outcomes": role_summaries[role]["one_class_observed_outcome"]}
                              for role in role_summaries},
        "actions_taken": 0, "transformer_training": False,
        "p99_improvement_tested": False, "formal_evaluation_opened": False,
        "interpretation": "Route preview is descriptive; no conversion benefit or P99 effect was tested.",
    }
    REPORT.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with CSV.open("w", newline="", encoding="utf-8") as stream:
        fields = ["seed", "opportunities", "sampled_states", "forecast_rows", "single_parent_decisions",
                  "late_bind_top1_correct", "late_bind_top1_accuracy", "late_bind_changed_plan",
                  "multi_parent_plan_rows", "multi_parent_first_starts_matching_plan",
                  "recipient_precision", "recipient_recall", "recipient_median_eta_error_s",
                  "donor_precision", "donor_recall", "donor_median_eta_error_s"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in by_seed:
            writer.writerow({"seed": row["seed"], "opportunities": row["opportunities"],
                "sampled_states": row["sampled_states"], "forecast_rows": row["forecast_rows"],
                "single_parent_decisions": row["single_parent_decisions"],
                "late_bind_top1_correct": row["late_bind_top1_correct"],
                "late_bind_top1_accuracy": row["late_bind_top1_accuracy"],
                "late_bind_changed_plan": row["late_bind_changed_plan"],
                "multi_parent_plan_rows": row["multi_parent_plan_rows"],
                "multi_parent_first_starts_matching_plan": row["multi_parent_first_starts_matching_plan"],
                "recipient_precision": row["recipient_early_warning"]["precision"],
                "recipient_recall": row["recipient_early_warning"]["recall"],
                "recipient_median_eta_error_s": row["recipient_early_warning"]["median_abs_eta_error_s"],
                "donor_precision": row["donor_early_warning"]["precision"],
                "donor_recall": row["donor_early_warning"]["recall"],
                "donor_median_eta_error_s": row["donor_early_warning"]["median_abs_eta_error_s"]})
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
