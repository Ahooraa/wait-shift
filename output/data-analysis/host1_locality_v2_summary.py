"""Summarize the preregistered HOST-1 locality comparison v2 outputs."""
import csv
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "results/host-network/host1-locality-fresh-comparison-v2"
CELLS = STUDY / "cells"
ARMS = ("f7", "feature_only", "graph_set")
APPS = ("660.map-reduce", "650.vid")
SEEDS = tuple(range(450, 456))
LEVELS = ("low", "medium", "high")


def load_rows():
    paths = sorted(CELLS.glob("*.json"))
    expected = {f"{app}.s{seed}.{level}" for app in APPS for seed in SEEDS for level in LEVELS}
    found = {p.stem for p in paths}
    if found != expected:
        raise ValueError(f"cell coverage mismatch: missing={sorted(expected-found)} extra={sorted(found-expected)}")
    rows = []
    for path in paths:
        cell = json.loads(path.read_text())
        if cell.get("study") != "host1-locality-fresh-comparison-v2":
            raise ValueError(f"wrong study identity: {path.name}")
        if cell.get("integrity", {}).get("matched_complete_cohort") is not True:
            raise ValueError(f"invalid integrity flag: {path.name}")
        if not (cell["integrity"].get("same_arrival_hash") and cell["integrity"].get("same_captured_prefix")):
            raise ValueError(f"prefix/arrival mismatch: {path.name}")
        outcomes = cell["outcomes"]
        if set(outcomes) != set(ARMS):
            raise ValueError(f"arm coverage mismatch: {path.name}")
        row = {"cell": cell["cell"], "app": cell["provenance"]["app"],
               "seed": int(cell["provenance"]["seed"]), "demand": cell["provenance"]["demand"],
               "candidate_count": len(cell["candidates"]) - 1,
               "attempt_count": len(cell["candidate_attempts"]),
               "postcondition_rejected": sum(a.get("outcome") == "postcondition_rejected"
                                              for a in cell["candidate_attempts"]),
               "attempt_fallbacks": sum(a.get("outcome") == "fallback"
                                        for a in cell["candidate_attempts"])}
        ref_n = None
        for arm in ARMS:
            item = outcomes[arm]
            result = item["result"]
            metrics, resources = result["metrics"], result["resources"]
            n = int(metrics["n_completed"])
            if n <= 0 or int(metrics["n_unfinished"]) != 0:
                raise ValueError(f"incomplete run: {path.name} {arm}")
            if ref_n is None:
                ref_n = n
            elif n != ref_n or int(metrics["n_arrived"]) != ref_n:
                raise ValueError(f"unmatched cohort: {path.name} {arm}")
            prefix = arm + "_"
            row.update({prefix+"candidate_id": int(item["candidate_id"]),
                        prefix+"layout_hash": item["layout_sha256"],
                        prefix+"completions": n,
                        prefix+"mean_s": float(metrics["avg_makespan"]),
                        prefix+"p50_s": float(metrics["p50_makespan"]),
                        prefix+"p99_s": float(metrics["p99_makespan"]),
                        prefix+"cross_host_mb": float(resources["cross_host_mb"]),
                        prefix+"cross_host_mb_per_completion": float(resources["cross_host_mb"]) / n,
                        prefix+"moves": int(metrics["n_moved"])})
        for arm in ("feature_only", "graph_set"):
            row[arm+"_p99_guard_pass"] = row[arm+"_p99_s"] <= 1.02 * row["f7_p99_s"] + 1e-12
            row[arm+"_layout_changed"] = row[arm+"_layout_hash"] != row["f7_layout_hash"]
        rows.append(row)
    return rows


def bootstrap_mean_ci(values, seed):
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    draws = rng.choice(values, size=(20000, len(values)), replace=True).mean(axis=1)
    return float(values.mean()), [float(x) for x in np.quantile(draws, [.025, .975])]


def main():
    rows = load_rows()
    out_raw = STUDY / "cell-arm-raw.csv"
    raw_fields = ["cell", "app", "seed", "demand", "candidate_count", "attempt_count",
                  "postcondition_rejected", "attempt_fallbacks"] + [
        f"{arm}_{field}" for arm in ARMS for field in
        ("candidate_id", "layout_hash", "completions", "mean_s", "p50_s", "p99_s",
         "cross_host_mb", "cross_host_mb_per_completion", "moves")]
    raw_fields += [f"{arm}_{field}" for arm in ("feature_only", "graph_set")
                   for field in ("p99_guard_pass", "layout_changed")]
    with out_raw.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=raw_fields)
        writer.writeheader(); writer.writerows(rows)

    seed_rows = []
    for app in APPS:
        for seed in SEEDS:
            subset = [r for r in rows if r["app"] == app and r["seed"] == seed]
            if {r["demand"] for r in subset} != set(LEVELS):
                raise ValueError(f"incomplete demand levels: {app} seed {seed}")
            out = {"app": app, "seed": seed}
            for arm in ARMS:
                for metric in ("mean_s", "p50_s", "p99_s", "cross_host_mb_per_completion", "moves"):
                    out[f"{arm}_{metric}"] = float(np.mean([r[f"{arm}_{metric}"] for r in subset]))
            for arm in ("feature_only", "graph_set"):
                out[f"{arm}_cross_delta_vs_f7"] = out[f"{arm}_cross_host_mb_per_completion"] - out["f7_cross_host_mb_per_completion"]
            out["graph_set_cross_delta_vs_feature"] = (out["graph_set_cross_host_mb_per_completion"]
                                                       - out["feature_only_cross_host_mb_per_completion"])
            seed_rows.append(out)
    out_seed = STUDY / "seed-level-summary.csv"
    with out_seed.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(seed_rows[0]))
        writer.writeheader(); writer.writerows(seed_rows)

    summary = {"cells": len(rows), "complete": len(rows), "arms": list(ARMS),
               "unique_deduplicated_full_runs": int(sum(
                   json.loads(p.read_text())["deduplicated_full_runs"] for p in CELLS.glob("*.json"))),
               "candidate_attempts": int(sum(r["attempt_count"] for r in rows)),
               "candidate_layouts": int(sum(r["candidate_count"] for r in rows)),
               "postcondition_rejections": int(sum(r["postcondition_rejected"] for r in rows)),
               "solver_fallback_attempts": int(sum(r["attempt_fallbacks"] for r in rows)),
               "by_workload": {}}
    for app in APPS:
        subset = [r for r in rows if r["app"] == app]
        seeds = [r for r in seed_rows if r["app"] == app]
        details = {"cells": len(subset), "guard_passes": {}, "layout_changes": {},
                   "cell_mean": {}, "seed_paired_cross_host_delta": {}}
        for arm in ARMS:
            details["cell_mean"][arm] = {
                metric: float(np.mean([r[f"{arm}_{metric}"] for r in subset]))
                for metric in ("mean_s", "p50_s", "p99_s", "cross_host_mb_per_completion", "moves")}
        for arm in ("feature_only", "graph_set"):
            details["guard_passes"][arm] = int(sum(r[f"{arm}_p99_guard_pass"] for r in subset))
            details["layout_changes"][arm] = int(sum(r[f"{arm}_layout_changed"] for r in subset))
            details["seed_paired_cross_host_delta"][arm+"_vs_f7"] = bootstrap_mean_ci(
                [r[f"{arm}_cross_delta_vs_f7"] for r in seeds], 20261208)
        details["seed_paired_cross_host_delta"]["graph_set_vs_feature_only"] = bootstrap_mean_ci(
            [r["graph_set_cross_delta_vs_feature"] for r in seeds], 20261209)
        summary["by_workload"][app] = details
    (STUDY / "analysis-summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True)+"\n")
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
