#!/usr/bin/env python3
"""Saved-data check of the MapReduce Graph–Set score-spread signal.

No simulation, replay, model fitting, or threshold search is performed. The
MapReduce midpoint cutoff is loaded from the prior analysis and applied
unchanged to the other three workloads. Bootstrap units are source rows.
"""
from __future__ import annotations

import csv
import json
import math
import random
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/host-network/outcome-window-study"
EVAL = BASE / "evaluation"
CSV_IN = BASE / "evaluation-per-seed.csv"
SPLIT = ROOT / "output/data-analysis/outcome-supervised-layout-v2/split-manifest.json"
MR_SUMMARY = BASE / "near-boundary/graph-set-eval-variance.json"
OUT = BASE / "near-boundary/score-spread-cross-workload.json"
TABLE = BASE / "near-boundary/score-spread-cross-workload-per-trace.csv"
APPS = {
    "MapReduce": "660.map-reduce",
    "Video": "650.vid",
    "ExCamera": "680.excamera",
    "ML": "690.ml",
}
N_BOOT = 20_000
NEAR_TIE_PCT = 1.0


def load_json(path: Path):
    return json.loads(path.read_text())


def ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    result = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i + 1
        while j < len(order) and values[order[j]] == values[order[i]]:
            j += 1
        avg_rank = ((i + 1) + j) / 2.0
        for k in range(i, j):
            result[order[k]] = avg_rank
        i = j
    return result


def spearman(xs: list[float], ys: list[float]) -> float | None:
    rx, ry = ranks(xs), ranks(ys)
    mx, my = sum(rx) / len(rx), sum(ry) / len(ry)
    vx = sum((x - mx) ** 2 for x in rx)
    vy = sum((y - my) ** 2 for y in ry)
    if vx == 0 or vy == 0:
        return None
    return sum((x - mx) * (y - my) for x, y in zip(rx, ry)) / math.sqrt(vx * vy)


def percentile(sorted_values: list[float], p: float) -> float:
    return sorted_values[min(len(sorted_values) - 1, int(p * len(sorted_values)))]


def outcome(delta_pct: float) -> str:
    if delta_pct <= -NEAR_TIE_PCT:
        return "win"
    if delta_pct >= NEAR_TIE_PCT:
        return "loss"
    return "near_tie"


def main() -> None:
    windows = {
        int(w["seed"]): w
        for w in load_json(SPLIT)["windows"]
        if w.get("split") == "final_development_evaluation"
    }
    cutoff = load_json(MR_SUMMARY)["first_decision_score_spread"]["posthoc_midpoint_cut"]
    if not math.isclose(cutoff, 2.1493062376976013e-05, rel_tol=0.0, abs_tol=1e-15):
        raise ValueError("The saved MapReduce midpoint differs from the frozen analysis value")

    result_rows = [r for r in csv.DictReader(CSV_IN.open()) if r["workload"] in APPS.values()]
    by_app = {app: [r for r in result_rows if r["workload"] == app] for app in APPS.values()}
    expected_seeds = set(windows)
    if len(expected_seeds) != 8:
        raise ValueError(f"Expected eight final-development windows, got {len(expected_seeds)}")

    rows_by_app: dict[str, list[dict]] = {}
    for label, app in APPS.items():
        source_rows = by_app[app]
        if len(source_rows) != 8 or {int(r["seed"]) for r in source_rows} != expected_seeds:
            raise ValueError(f"{label}: expected the same eight saved evaluation seeds")
        rows = []
        for saved in source_rows:
            seed = int(saved["seed"])
            window = windows[seed]
            record = load_json(EVAL / f"{app}.s{seed}.graph.json")
            if record["arrival_hash"] != saved["f7_arrival_hash"]:
                raise ValueError(f"{label} {seed}: Graph–Set/F7 arrival hash mismatch")
            if record["cohort_hash"] != saved["f7_cohort_hash"]:
                raise ValueError(f"{label} {seed}: Graph–Set/F7 completion-cohort hash mismatch")
            if not math.isclose(float(record["metrics"]["p99_makespan"]),
                                float(saved["graph_p99_s"]), rel_tol=0.0, abs_tol=1e-10):
                raise ValueError(f"{label} {seed}: saved P99 summary differs from controller record")
            decisions = record["decisions"]
            if not decisions:
                raise ValueError(f"{label} {seed}: no saved placement decision")
            first = decisions[0]
            scores = [float(x) for x in first["scores"]]
            if len(scores) != int(first["candidates"]) or not all(math.isfinite(x) for x in scores):
                raise ValueError(f"{label} {seed}: invalid first-decision candidate scores")
            spread = max(scores) - min(scores)
            delta = float(saved["graph_vs_f7_pct"])
            rows.append({
                "workload": label,
                "app": app,
                "seed": seed,
                "source_row": int(window["trace_row"]),
                "demand": window["demand"],
                "f7_p99_s": float(saved["f7_p99_s"]),
                "graph_p99_s": float(saved["graph_p99_s"]),
                "graph_vs_f7_pct": delta,
                "outcome": outcome(delta),
                "first_score_spread": spread,
                "first_candidate_count": int(first["candidates"]),
                "first_chosen_id": int(first["chosen"]),
                "decision_callbacks": len(decisions),
                "spread_group": "low" if spread <= cutoff else "high",
                "arrival_hash_verified": True,
                "cohort_hash_verified": True,
            })
        rows.sort(key=lambda r: r["seed"])
        row_ids = {r["source_row"] for r in rows}
        if len(row_ids) != 8:
            raise ValueError(f"{label}: evaluation rows are not eight distinct source rows")
        rows_by_app[label] = rows

    row_maps = [{r["seed"]: r["source_row"] for r in rows_by_app[label]}
                for label in APPS]
    if any(mapping != row_maps[0] for mapping in row_maps[1:]):
        raise ValueError("Workloads do not use the same seed-to-source-row mapping")

    workload_summaries = {}
    for label, rows in rows_by_app.items():
        categories = Counter(r["outcome"] for r in rows)
        low_rows = [r for r in rows if r["spread_group"] == "low"]
        high_rows = [r for r in rows if r["spread_group"] == "high"]
        low_categories = Counter(r["outcome"] for r in low_rows)
        high_categories = Counter(r["outcome"] for r in high_rows)
        rho = spearman([r["first_score_spread"] for r in rows],
                       [r["graph_vs_f7_pct"] for r in rows])
        rng = random.Random(20261213 + sum(map(ord, label)))
        boot = []
        for _ in range(N_BOOT):
            sample = [rows[rng.randrange(len(rows))] for _ in rows]
            val = spearman([r["first_score_spread"] for r in sample],
                           [r["graph_vs_f7_pct"] for r in sample])
            if val is not None:
                boot.append(val)
        boot.sort()
        ci = [percentile(boot, 0.025), percentile(boot, 0.975)] if boot else [None, None]
        wins = sum(r["outcome"] == "win" for r in rows)
        losses = sum(r["outcome"] == "loss" for r in rows)
        workload_summaries[label] = {
            "n_traces": len(rows),
            "n_distinct_source_rows": len({r["source_row"] for r in rows}),
            "demand_levels": dict(Counter(r["demand"] for r in rows)),
            "decision_callback_counts": sorted({r["decision_callbacks"] for r in rows}),
            "outcomes_at_abs_1pct_threshold": {
                "material_wins": wins,
                "near_ties": categories["near_tie"],
                "material_losses": losses,
            },
            "fixed_mapreduce_cutoff": cutoff,
            "fixed_cutoff_groups": {
                "low_spread_predict_win": {
                    "n": len(low_rows),
                    "material_wins": low_categories["win"],
                    "near_ties": low_categories["near_tie"],
                    "material_losses": low_categories["loss"],
                },
                "high_spread_predict_loss": {
                    "n": len(high_rows),
                    "material_wins": high_categories["win"],
                    "near_ties": high_categories["near_tie"],
                    "material_losses": high_categories["loss"],
                },
            },
            "spearman_spread_vs_delta_pct": {
                "rho": rho,
                "interpretation_positive": "higher spread accompanies larger/worse Graph–Set P99 change; lower spread is the MapReduce win direction",
                "source_row_bootstrap_95pct_ci": ci,
                "bootstrap_requested": N_BOOT,
                "bootstrap_valid": len(boot),
                "direction_matches_mapreduce_point_estimate": bool(rho is not None and rho > 0),
                "ci_excludes_zero_in_mapreduce_direction": bool(rho is not None and ci[0] is not None and ci[0] > 0),
            },
            "cutoff_non_tie_classification": {
                "n_non_ties": wins + losses,
                "correct_material_direction": sum(
                    (r["spread_group"] == "low" and r["outcome"] == "win") or
                    (r["spread_group"] == "high" and r["outcome"] == "loss")
                    for r in rows if r["outcome"] != "near_tie"
                ),
            },
        }

    replicated = [
        name for name in ("Video", "ExCamera", "ML")
        if workload_summaries[name]["spearman_spread_vs_delta_pct"]["direction_matches_mapreduce_point_estimate"]
    ]
    ci_supported = [
        name for name in ("Video", "ExCamera", "ML")
        if workload_summaries[name]["spearman_spread_vs_delta_pct"]["ci_excludes_zero_in_mapreduce_direction"]
    ]
    if len(replicated) >= 2:
        decision = "cross-workload directional support; unvalidated, saved-data hypothesis only"
    else:
        decision = "close the gating hypothesis as MapReduce-specific post-hoc pattern; at most one other workload has the same point direction"

    summary = {
        "schema": 1,
        "status": "exploratory_saved_data_only",
        "purpose": "Apply the MapReduce first-decision score-spread midpoint unchanged to Video, ExCamera, and ML.",
        "no_simulations_replays_or_training": True,
        "near_tie_definition": "absolute Graph–Set versus F7 P99 change < 1 percentage point; descriptive classification matching the two sub-1% MapReduce wins previously called near-ties, not a registered materiality gate",
        "signal_direction": "MapReduce direction is LOW spread predicts lower/better P99 change; high spread does not predict wins.",
        "fixed_cutoff": cutoff,
        "n_traces_per_workload": 8,
        "source_row_design": "The same eight source rows are used across all four workloads. Each workload has eight distinct rows, but results across workloads are paired on shared source windows and are not 24 independent traces.",
        "hash_validation": "For every workload and seed, Graph–Set arrival and completion-cohort hashes match the saved F7 reference hashes.",
        "bootstrap": "Percentile bootstrap of whole source-row observations within each workload; 20,000 requested resamples, fixed workload-specific seed; descriptive at n=8.",
        "workloads_with_same_point_direction_as_mapreduce": replicated,
        "other_workloads_with_ci_excluding_zero_in_same_direction": ci_supported,
        "decision": decision,
        "limitations": [
            "The MapReduce threshold was derived from the same eight MapReduce outcomes and is post-hoc.",
            "The three cross-workload checks reuse the same eight source windows and are not independent replications across source rows.",
            "A first-decision score spread is a model output, not an external state variable; these saved-data associations do not validate a deployable gate.",
            "The 1% near-tie boundary is descriptive and was not a registered study gate.",
        ],
        "workloads": workload_summaries,
        "per_trace": [r for name in APPS for r in rows_by_app[name]],
    }
    OUT.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    fields = ["workload", "app", "seed", "source_row", "demand", "f7_p99_s", "graph_p99_s",
              "graph_vs_f7_pct", "outcome", "first_score_spread", "first_candidate_count",
              "first_chosen_id", "decision_callbacks", "spread_group",
              "arrival_hash_verified", "cohort_hash_verified"]
    with TABLE.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary["per_trace"])
    print(json.dumps({
        "fixed_mapreduce_cutoff": cutoff,
        "near_tie_definition": summary["near_tie_definition"],
        "same_direction_workloads": replicated,
        "same_direction_ci_support": ci_supported,
        "decision": decision,
        "workloads": {name: {
            "outcomes": info["outcomes_at_abs_1pct_threshold"],
            "low_group": info["fixed_cutoff_groups"]["low_spread_predict_win"],
            "high_group": info["fixed_cutoff_groups"]["high_spread_predict_loss"],
            "spearman": info["spearman_spread_vs_delta_pct"],
        } for name, info in workload_summaries.items()},
        "outputs": [str(OUT.relative_to(ROOT)), str(TABLE.relative_to(ROOT))],
    }, indent=2))


if __name__ == "__main__":
    main()
