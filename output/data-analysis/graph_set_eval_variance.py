#!/usr/bin/env python3
"""Post-hoc descriptive characterization of the eight MapReduce eval traces.

This script reads saved evaluation summaries and controller decision logs only.
It fits no model and performs no simulator replay. The score-spread cutoff is
reported as a same-sample descriptive separator, not as a validated policy.
"""
from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/host-network/outcome-window-study"
EVAL = BASE / "evaluation"
CSV_IN = BASE / "evaluation-per-seed.csv"
SPLIT = ROOT / "output/data-analysis/outcome-supervised-layout-v2/split-manifest.json"
OUT = BASE / "near-boundary/graph-set-eval-variance.json"
TABLE = BASE / "near-boundary/graph-set-eval-variance-per-trace.csv"
APP = "660.map-reduce"


def read(path):
    return json.loads(path.read_text())


def thresholds(values):
    uniq = sorted(set(float(v) for v in values))
    if len(uniq) < 2:
        return []
    return [(a + b) / 2.0 for a, b in zip(uniq, uniq[1:])]


def one_feature_separators(rows, feature):
    values = [float(r["features"][feature]) for r in rows]
    labels = [bool(r["win_vs_f7"]) for r in rows]
    out = []
    for cut in thresholds(values):
        for op in ("<=", ">"):
            pred = [v <= cut if op == "<=" else v > cut for v in values]
            if pred == labels:
                out.append({"feature": feature, "operator": op, "threshold": cut,
                            "orientation": "win_if_condition_true"})
            if [not x for x in pred] == labels:
                out.append({"feature": feature, "operator": op, "threshold": cut,
                            "orientation": "win_if_condition_false"})
    return out


def main():
    split = read(SPLIT)
    windows = {int(w["seed"]): w for w in split["windows"]
               if w.get("split") == "final_development_evaluation"}
    rows_in = [r for r in csv.DictReader(CSV_IN.open()) if r["workload"] == APP]
    if len(rows_in) != 8:
        raise ValueError(f"Expected 8 saved MapReduce evaluation rows, got {len(rows_in)}")

    rows = []
    for result in rows_in:
        seed = int(result["seed"])
        if seed not in windows:
            raise ValueError(f"No final-development metadata for seed {seed}")
        graph = read(EVAL / f"{APP}.s{seed}.graph.json")
        f7 = read(EVAL / f"{APP}.s{seed}.f7.json")
        decisions = graph["decisions"]
        applied = graph["applied"]
        if len(decisions) != 16 or len(applied) != 16:
            raise ValueError(f"Expected 16 scheduled decisions for seed {seed}")
        first = decisions[0]
        scores = [float(x) for x in first["scores"]]
        if len(scores) != int(first["candidates"]):
            raise ValueError(f"Score/candidate count mismatch for seed {seed}")
        ordered = sorted(scores)
        spread = max(scores) - min(scores)
        margin = ordered[1] - ordered[0] if len(ordered) > 1 else 0.0
        delta_pct = float(result["graph_vs_f7_pct"])
        target_counts = [int(x) for x in first["target_counts"]]
        hist = Counter(int(d["candidates"]) for d in decisions)

        # These saved controller files contain counts and change flags, but no
        # per-node chosen target layouts; exact replica relocation churn is NA.
        all_keys = set(graph)
        decision_keys = set().union(*(set(d) for d in decisions))
        applied_keys = set().union(*(set(a) for a in applied))
        has_node_layout = any("layout" in k or "placement" in k or "node_assignment" in k
                              for k in all_keys | decision_keys | applied_keys)
        if has_node_layout:
            raise ValueError("Unexpected node-level placement field; audit before analysis")

        feature_values = {
            "candidate_count_first": float(first["candidates"]),
            "chosen_id_first": float(first["chosen"]),
            "split_replicas_first": float(target_counts[0]),
            "map_replicas_first": float(target_counts[1]),
            "shuffle_replicas_first": float(target_counts[2]),
            "reduce_replicas_first": float(target_counts[3]),
            "total_replicas_first": float(sum(target_counts)),
            "decision_ms_first": float(first["decision_ms"]),
            "score_margin_first": float(margin),
            "score_spread_first": float(spread),
            "selected_score_first": float(scores[int(first["chosen"])]),
        }
        feature_values.update({f"candidate_score_{i}_first": s for i, s in enumerate(scores)})
        row = {
            "seed": seed,
            "trace_row": int(windows[seed]["trace_row"]),
            "demand": windows[seed]["demand"],
            "win_vs_f7": delta_pct < 0,
            "graph_vs_f7_pct": delta_pct,
            "f7_p99_s": float(result["f7_p99_s"]),
            "graph_p99_s": float(result["graph_p99_s"]),
            "graph_vs_ridge_pct": float(result["graph_vs_ridge_pct"]),
            "candidate_count_histogram": {str(k): int(v) for k, v in sorted(hist.items())},
            "candidate_counts_by_callback": [int(d["candidates"]) for d in decisions],
            "first_target_counts_split_map_shuffle_reduce": target_counts,
            "first_chosen_candidate_id": int(first["chosen"]),
            "first_score_spread": spread,
            "first_score_margin": margin,
            "first_decision_ms": float(first["decision_ms"]),
            "layout_changed_callbacks_of_16": sum(bool(a.get("changed")) for a in applied),
            "exact_replica_churn_moves": None,
            "graph_request_moves_full_run": int(graph["metrics"]["n_moved"]),
            "f7_request_moves_full_run": int(f7["metrics"]["n_moved"]),
            "features": feature_values,
        }
        rows.append(row)

    rows.sort(key=lambda r: r["seed"])
    win_spreads = [r["first_score_spread"] for r in rows if r["win_vs_f7"]]
    loss_spreads = [r["first_score_spread"] for r in rows if not r["win_vs_f7"]]
    if len(win_spreads) != 5 or len(loss_spreads) != 3:
        raise ValueError("Win/loss split differs from the stated 5/3 result")
    if max(win_spreads) >= min(loss_spreads):
        spread_cut = None
        spread_separates = False
    else:
        spread_cut = (max(win_spreads) + min(loss_spreads)) / 2.0
        spread_separates = True

    candidate_features = list(rows[0]["features"])
    one_d = {name: one_feature_separators(rows, name) for name in candidate_features}
    leaky_f7_p99 = []
    vals = [r["f7_p99_s"] for r in rows]
    labels = [r["win_vs_f7"] for r in rows]
    for cut in thresholds(vals):
        for op in ("<=", ">"):
            p = [v <= cut if op == "<=" else v > cut for v in vals]
            if p == labels or [not x for x in p] == labels:
                leaky_f7_p99.append({"operator": op, "threshold": cut,
                                     "orientation": "win_if_condition_true" if p == labels
                                     else "win_if_condition_false"})

    ratios = [r["graph_p99_s"] / r["f7_p99_s"] for r in rows]
    ridge_ratios = [r["graph_p99_s"] / (r["graph_p99_s"] / (1.0 + r["graph_vs_ridge_pct"] / 100.0))
                    for r in rows]
    summary = {
        "schema": 1,
        "status": "exploratory_same_sample_characterization",
        "data_scope": "Saved final-development MapReduce evaluation logs only; no new traces, simulations, or fitting.",
        "n_traces": len(rows),
        "n_distinct_source_rows": len({r["trace_row"] for r in rows}),
        "demand_levels": dict(Counter(r["demand"] for r in rows)),
        "wins_vs_f7": sum(r["win_vs_f7"] for r in rows),
        "losses_vs_f7": sum(not r["win_vs_f7"] for r in rows),
        "arithmetic_mean_p99_s": {
            "f7": sum(r["f7_p99_s"] for r in rows) / len(rows),
            "graph_set": sum(r["graph_p99_s"] for r in rows) / len(rows),
        },
        "paired_geometric_mean_ratio_graph_over_f7": math.prod(ratios) ** (1 / len(ratios)),
        "graph_wins_vs_ridge": sum(float(r["graph_vs_ridge_pct"]) < 0 for r in rows),
        "first_decision_score_spread": {
            "win_max": max(win_spreads), "loss_min": min(loss_spreads),
            "posthoc_midpoint_cut": spread_cut,
            "perfect_same_sample_separation": spread_separates,
            "condition": "win when max(candidate scores)-min(candidate scores) <= midpoint",
            "wins_below_or_equal": sum(r["win_vs_f7"] and r["first_score_spread"] <= spread_cut
                                        for r in rows) if spread_cut is not None else None,
            "losses_below_or_equal": sum((not r["win_vs_f7"]) and r["first_score_spread"] <= spread_cut
                                          for r in rows) if spread_cut is not None else None,
            "interpretation": "same-sample post-hoc diagnostic; threshold was derived from these eight outcomes and is not validated",
        },
        "single_threshold_test": one_d,
        "two_feature_rule_test": {
            "performed": False,
            "reason": "A single decision-time model-output feature (first-decision score spread) already separates all eight outcomes in-sample; searching two-feature rules would add post-hoc selection without independent validation.",
        },
        "f7_p99_threshold_test": {
            "perfect_separation": bool(leaky_f7_p99),
            "separators": leaky_f7_p99,
            "valid_decision_time_gate": False,
            "reason": "F7's full-run P99 is an outcome, unavailable at the first re-layout decision.",
        },
        "replica_churn": {
            "node_level_replica_moves_saved": False,
            "available_proxy": "number of 16 applied re-layout callbacks marked changed",
            "not_equivalent_to": "exact number of replicas relocated between nodes",
        },
        "grouping_caveat": "Eight distinct source rows, one trace per row. The same outcomes were used to discover the score-spread cutoff; no independent validation or cross-validation estimate is available.",
        "features": rows,
    }
    OUT.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    fields = ["seed", "trace_row", "demand", "win_vs_f7", "graph_vs_f7_pct", "f7_p99_s",
              "graph_p99_s", "graph_vs_ridge_pct", "first_candidate_count",
              "candidate_count_histogram", "candidate_counts_by_callback", "first_chosen_id", "first_score_spread",
              "first_score_margin", "first_decision_ms", "first_target_counts",
              "layout_changed_callbacks_of_16", "exact_replica_churn_moves",
              "graph_request_moves_full_run", "f7_request_moves_full_run"]
    with TABLE.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({
                "seed": r["seed"], "trace_row": r["trace_row"], "demand": r["demand"],
                "win_vs_f7": r["win_vs_f7"], "graph_vs_f7_pct": r["graph_vs_f7_pct"],
                "f7_p99_s": r["f7_p99_s"], "graph_p99_s": r["graph_p99_s"],
                "graph_vs_ridge_pct": r["graph_vs_ridge_pct"],
                "first_candidate_count": r["features"]["candidate_count_first"],
                "candidate_count_histogram": json.dumps(r["candidate_count_histogram"], sort_keys=True),
                "candidate_counts_by_callback": json.dumps(r["candidate_counts_by_callback"]),
                "first_chosen_id": r["first_chosen_candidate_id"],
                "first_score_spread": r["first_score_spread"],
                "first_score_margin": r["first_score_margin"],
                "first_decision_ms": r["first_decision_ms"],
                "first_target_counts": json.dumps(r["first_target_counts_split_map_shuffle_reduce"]),
                "layout_changed_callbacks_of_16": r["layout_changed_callbacks_of_16"],
                "exact_replica_churn_moves": "not saved",
                "graph_request_moves_full_run": r["graph_request_moves_full_run"],
                "f7_request_moves_full_run": r["f7_request_moves_full_run"],
            })
    print(json.dumps({
        "n": summary["n_traces"], "source_rows": summary["n_distinct_source_rows"],
        "wins_losses": [summary["wins_vs_f7"], summary["losses_vs_f7"]],
        "score_spread": summary["first_decision_score_spread"],
        "perfect_single_threshold_features": [k for k, v in one_d.items() if v],
        "f7_p99_separates": bool(leaky_f7_p99),
        "outputs": [str(OUT.relative_to(ROOT)), str(TABLE.relative_to(ROOT))],
    }, indent=2))


if __name__ == "__main__":
    main()
