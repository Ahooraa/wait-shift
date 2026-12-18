"""Exploratory, saved-outcome oracle audit for the frozen per-node release bank.

This computes the best *observed* guard-compliant bundle within each sampled
state's fixed bank. It does not sum state outcomes: the sampled states overlap,
and each branch applies only one callback intervention before native F7 resumes.
"""
from __future__ import annotations

import csv
import gzip
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "results/host-network/f7-per-node-floor-v2/cells"
ANALYSIS = ROOT / "output/data-analysis/f7-per-node-floor"
DEST = ANALYSIS
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
SEEDS = (5014, 5015, 5016, 5018, 5019, 5020)
P99_GUARD = 1.05
MATERIAL_GAP_PP = 1.0  # reuse the registered same-state selection-gap margin


def load(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def median(values):
    return statistics.median(values) if values else None


def distribution(values):
    return {"min": min(values), "median": median(values), "max": max(values),
            "population_sd": statistics.pstdev(values) if len(values) > 1 else 0.0} if values else {
                "min": None, "median": None, "max": None, "population_sd": None}


def main():
    gap_rows = {
        (r["app"], int(r["seed"]), int(r["stratum"])): r
        for r in csv.DictReader((ANALYSIS / "selection_gaps.csv").open(encoding="utf-8"))
    }
    state_rows = []
    validation_count = 0

    for app in APPS:
        for seed in SEEDS:
            base = load(RUNS / f"{app}.s{seed}.native_f7.json.gz")
            capture = load(RUNS / f"{app}.s{seed}.capture.json.gz")
            if capture["metrics"]["event_hash"] != base["metrics"]["event_hash"]:
                raise RuntimeError(f"capture event hash mismatch: {app} seed {seed}")
            for sample in capture["observer"]["samples"]:
                stratum = int(sample["sampled_stratum"])
                if (app, seed, stratum) not in gap_rows:
                    raise RuntimeError(f"missing registered state row: {app} seed {seed} stratum {stratum}")
                bundles = sample["bundles"]
                alias = gap_rows[(app, seed, stratum)]["structural_bundle_alias"]
                branch_rows = []
                by_id = {b["id"]: b for b in bundles}
                if "global" not in by_id or alias not in by_id:
                    raise RuntimeError(f"missing rule bundle: {app} seed {seed} stratum {stratum}")
                for bundle in bundles:
                    path = RUNS / f"{app}.s{seed}.stratum{stratum}.{bundle['id']}.json.gz"
                    envelope = load(path)
                    row = envelope["branch"]
                    if envelope["freeze_sha256"] != base["freeze_sha256"]:
                        raise RuntimeError(f"freeze mismatch: {path.name}")
                    for field in ("arrival_hash", "initial_layout_hash", "service_draw_hash", "request_ids_hash"):
                        if row[field] != base[field]:
                            raise RuntimeError(f"paired {field} mismatch: {path.name}")
                    if row["metrics"]["n_unfinished"] != 0 or row["metrics"]["n_completed"] != base["metrics"]["n_completed"]:
                        raise RuntimeError(f"incomplete/mismatched cohort: {path.name}")
                    if not envelope.get("paired_complete_workflow_ids_match") or not envelope.get("paired_service_draws_match"):
                        raise RuntimeError(f"saved pair validation failed: {path.name}")
                    validation_count += 1
                    saving = 100.0 * (1.0 - float(row["capacity_seconds_per_completion"]) /
                                       float(base["capacity_seconds_per_completion"]))
                    p99_ratio = float(row["metrics"]["p99_makespan"]) / float(base["metrics"]["p99_makespan"])
                    branch_rows.append({"bundle": bundle["id"], "saving_pct": saving,
                                        "p99_ratio": p99_ratio, "guard_pass": p99_ratio <= P99_GUARD})

                safe = [x for x in branch_rows if x["guard_pass"]]
                if not safe:
                    raise RuntimeError(f"no guard-compliant bundle, including keep, at {app} {seed} {stratum}")
                tie_order = {"global": 0, alias: 1, "keep": 2}
                oracle = min(safe, key=lambda x: (-x["saving_pct"], tie_order.get(x["bundle"], 3), x["bundle"]))
                global_row = next(x for x in branch_rows if x["bundle"] == "global")
                structural_row = next(x for x in branch_rows if x["bundle"] == alias)
                rec = {"app": app, "seed": seed, "stratum": stratum,
                       "candidate_bundles": len(branch_rows), "guard_compliant_bundles": len(safe),
                       "oracle_bundle": oracle["bundle"], "oracle_saving_pct": oracle["saving_pct"],
                       "oracle_p99_ratio": oracle["p99_ratio"],
                       "global_bundle": global_row["bundle"], "global_saving_pct": global_row["saving_pct"],
                       "global_p99_ratio": global_row["p99_ratio"], "global_guard_pass": global_row["guard_pass"],
                       "oracle_minus_global_pp": oracle["saving_pct"] - global_row["saving_pct"],
                       "structural_bundle": structural_row["bundle"],
                       "structural_saving_pct": structural_row["saving_pct"],
                       "structural_p99_ratio": structural_row["p99_ratio"],
                       "structural_guard_pass": structural_row["guard_pass"],
                       "oracle_minus_structural_pp": oracle["saving_pct"] - structural_row["saving_pct"],
                       "oracle_gap_vs_global_material_both_guarded": bool(global_row["guard_pass"] and
                           oracle["saving_pct"] - global_row["saving_pct"] >= MATERIAL_GAP_PP - 1e-12),
                       "oracle_gap_vs_structural_material_both_guarded": bool(structural_row["guard_pass"] and
                           oracle["saving_pct"] - structural_row["saving_pct"] >= MATERIAL_GAP_PP - 1e-12)}
                state_rows.append(rec)

    summary = {"study": "f7-per-node-floor-v2", "analysis": "exploratory fixed-bank hindsight oracle",
               "saved_outcomes_only": True, "candidate_bank_upper_bound": True,
               "states_are_not_independent": True, "state_outcomes_must_not_be_summed": True,
               "oracle_is_not_decision_time_selectable": True, "new_simulation_runs": 0,
               "transformer_training": False, "p99_guard_ratio": P99_GUARD,
               "material_gap_pp": MATERIAL_GAP_PP, "states": len(state_rows),
               "validated_branches_read": validation_count, "workloads": {}}
    for app in APPS:
        rr = [x for x in state_rows if x["app"] == app]
        by_seed = defaultdict(list)
        for row in rr:
            by_seed[row["seed"]].append(row)
        global_gaps = [x["oracle_minus_global_pp"] for x in rr if x["global_guard_pass"]]
        structural_gaps = [x["oracle_minus_structural_pp"] for x in rr if x["structural_guard_pass"]]
        same_state_rule_diffs = [x["global_saving_pct"] - x["structural_saving_pct"] for x in rr
                                 if x["global_guard_pass"] and x["structural_guard_pass"]]
        report = {"states": len(rr), "independent_traces": len(by_seed),
                  "median_candidate_bundles": median([x["candidate_bundles"] for x in rr]),
                  "median_guard_compliant_bundles": median([x["guard_compliant_bundles"] for x in rr]),
                  "median_oracle_saving_pct": median([x["oracle_saving_pct"] for x in rr]),
                  "oracle_choice_counts": dict(Counter(x["oracle_bundle"] for x in rr)),
                  "oracle_minus_global_pp_distribution_both_guarded": distribution(global_gaps),
                  "states_with_material_oracle_gap_vs_global": sum(x["oracle_gap_vs_global_material_both_guarded"] for x in rr),
                  "traces_with_material_oracle_gap_vs_global": sum(any(
                      x["oracle_gap_vs_global_material_both_guarded"] for x in rows) for rows in by_seed.values()),
                  "oracle_minus_structural_pp_distribution_both_guarded": distribution(structural_gaps),
                  "states_with_material_oracle_gap_vs_structural": sum(x["oracle_gap_vs_structural_material_both_guarded"] for x in rr),
                  "traces_with_material_oracle_gap_vs_structural": sum(any(
                      x["oracle_gap_vs_structural_material_both_guarded"] for x in rows) for rows in by_seed.values()),
                  "global_minus_structural_pp_distribution_both_guarded": distribution(same_state_rule_diffs),
                  "states_global_saving_higher": sum(v > 1e-12 for v in same_state_rule_diffs),
                  "states_structural_saving_higher": sum(v < -1e-12 for v in same_state_rule_diffs)}
        summary["workloads"][app] = report

    DEST.mkdir(parents=True, exist_ok=True)
    with (DEST / "oracle_states.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(state_rows[0]))
        writer.writeheader(); writer.writerows(state_rows)
    (DEST / "oracle_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
