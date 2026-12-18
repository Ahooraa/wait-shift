"""Summarize the frozen F7 per-node count-floor study without retuning it."""
from __future__ import annotations

import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/host-network/f7-per-node-floor-v2"
CELLS = OUT / "cells"
DEST = ROOT / "output/data-analysis/f7-per-node-floor"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
SEEDS = (5014, 5015, 5016, 5018, 5019, 5020)
ARMS = ("native_f7", "global_release", "structural_release")
P99_GUARD = 1.05
MIN_SAVING_PCT = 5.0
MIN_SELECTION_GAP_PP = 1.0


def load(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def assert_matched(base, row, label):
    for key in ("arrival_hash", "initial_layout_hash", "service_draw_hash", "request_ids_hash"):
        if base[key] != row[key]:
            raise RuntimeError(f"{label}: unmatched {key}")
    for key in ("n_arrived", "n_completed", "n_unfinished"):
        if base["metrics"][key] != row["metrics"][key]:
            raise RuntimeError(f"{label}: unmatched metric {key}")
    if row["metrics"]["n_unfinished"] != 0:
        raise RuntimeError(f"{label}: unfinished workflows")


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    freeze = json.loads((OUT / "implementation-freeze.json").read_text())
    verify = json.loads(__import__("subprocess").run(
        ["/home/ahoora/venv-dfps/bin/python", str(ROOT / "testbed/diag/f7_per_node_floor.py"), "verify"],
        cwd=ROOT, check=True, capture_output=True, text=True).stdout)
    if verify["freeze_sha256"] != __import__("hashlib").sha256((OUT / "implementation-freeze.json").read_bytes()).hexdigest():
        raise RuntimeError("freeze hash did not verify")
    if freeze["formal_evaluation_opened"] or freeze["transformer_training"] != "not started and not authorized by this study":
        raise RuntimeError("unexpected study scope in freeze")

    full_rows = []
    aggregate = {app: {"full": {}, "selection": {}} for app in APPS}
    joint_counts = defaultdict(int)
    advantage_counts = defaultdict(int)
    structural_trace_savings = defaultdict(list)
    selection_gap_seeds = defaultdict(set)
    selection_rows = []
    completed_capture_checks = 0
    completed_replay_checks = 0

    for app in APPS:
        for seed in SEEDS:
            base = load(CELLS / f"{app}.s{seed}.native_f7.json.gz")
            if base["freeze_sha256"] != verify["freeze_sha256"]:
                raise RuntimeError(f"{app} seed {seed}: native run has wrong freeze")
            all_arms = {arm: load(CELLS / f"{app}.s{seed}.{arm}.json.gz") for arm in ARMS}
            for arm, row in all_arms.items():
                assert_matched(base, row, f"{app} seed {seed} {arm}")
                if row["freeze_sha256"] != verify["freeze_sha256"]:
                    raise RuntimeError(f"{app} seed {seed} {arm}: wrong freeze")
                bcap = float(base["capacity_seconds_per_completion"])
                cap = float(row["capacity_seconds_per_completion"])
                p99_ratio = float(row["metrics"]["p99_makespan"]) / float(base["metrics"]["p99_makespan"])
                saving = 100.0 * (1.0 - cap / bcap)
                full_rows.append({
                    "app": app, "seed": seed, "arm": arm,
                    "n_arrived": row["metrics"]["n_arrived"], "n_completed": row["metrics"]["n_completed"],
                    "n_unfinished": row["metrics"]["n_unfinished"],
                    "mean_makespan_s": row["metrics"]["avg_makespan"],
                    "p50_makespan_s": row["metrics"]["p50_makespan"],
                    "p99_makespan_s": row["metrics"]["p99_makespan"],
                    "p99_ratio_vs_f7": p99_ratio,
                    "capacity_seconds_per_completion": cap,
                    "capacity_saving_pct_vs_f7": saving,
                    "joint_gate_pass": bool(arm != "native_f7" and saving >= MIN_SAVING_PCT and p99_ratio <= P99_GUARD),
                    "cold_starts": row["metrics"]["cold_starts"], "moves": row["metrics"]["n_moved"],
                    "selected_releases": row["release"]["selected"],
                    "realized_releases": row["release"]["realized"],
                    "hold_expiries": row["release"]["expiries"],
                    "safety_exits": row["release"]["safety_exits"],
                    "instrumented_callback_cpu_mean_ms": row["observer"]["decision_cpu_ms_mean"],
                    "instrumented_callback_cpu_p95_ms": row["observer"]["decision_cpu_ms_p95"],
                    "cross_host_mb_per_completion": row["resources"].get("cross_host_mb", 0.0) / row["metrics"]["n_completed"],
                    "same_host_mb_per_completion": row["resources"].get("same_host_mb", 0.0) / row["metrics"]["n_completed"],
                })

            # Native observer-only reconstruction must reproduce the registered F7 run.
            cap = load(CELLS / f"{app}.s{seed}.capture.json.gz")
            assert_matched(base, cap, f"{app} seed {seed} observer capture")
            if cap["metrics"]["event_hash"] != base["metrics"]["event_hash"]:
                raise RuntimeError(f"{app} seed {seed}: capture event hash mismatch")
            completed_capture_checks += 1

            samples = cap["observer"]["samples"]
            if len(samples) > 3 or len({int(x["sampled_stratum"]) for x in samples}) != len(samples):
                raise RuntimeError(f"{app} seed {seed}: sample rule violated")
            trace_has_gap = False
            sample_count = 0
            best_trace_gap = None
            for sample in samples:
                sample_count += 1
                stratum = int(sample["sampled_stratum"])
                bundles = sample["bundles"]
                by_id = {x["id"]: x for x in bundles}
                if "structural" in by_id:
                    structural_id = "structural"
                elif int(sample["available_slots"]) == 0:
                    structural_id = "keep"
                elif "global" in by_id:
                    # The bank deduplicates identical pair lists and retains the global label first.
                    structural_id = "global"
                else:
                    raise RuntimeError(f"{app} seed {seed} stratum {stratum}: structural bundle not represented")
                structural_pairs = by_id[structural_id]["pairs"]
                structural_path = CELLS / f"{app}.s{seed}.stratum{stratum}.{structural_id}.json.gz"
                sr = load(structural_path)["branch"]
                assert_matched(base, sr, f"{app} seed {seed} stratum {stratum} structural replay")
                s_save = 100.0 * (1.0 - float(sr["capacity_seconds_per_completion"]) /
                                  float(base["capacity_seconds_per_completion"]))
                s_p99 = float(sr["metrics"]["p99_makespan"]) / float(base["metrics"]["p99_makespan"])
                best_gap = None
                if s_p99 <= P99_GUARD:
                    for bundle in bundles:
                        if bundle["pairs"] == structural_pairs:
                            continue
                        branch_file = CELLS / f"{app}.s{seed}.stratum{stratum}.{bundle['id']}.json.gz"
                        envelope = load(branch_file)
                        r = envelope["branch"]
                        assert_matched(base, r, f"{app} seed {seed} stratum {stratum} {bundle['id']} replay")
                        if not envelope.get("paired_complete_workflow_ids_match") or not envelope.get("paired_service_draws_match"):
                            raise RuntimeError(f"{app} seed {seed} stratum {stratum} {bundle['id']}: paired check failed")
                        completed_replay_checks += 1
                        alt_save = 100.0 * (1.0 - float(r["capacity_seconds_per_completion"]) /
                                            float(base["capacity_seconds_per_completion"]))
                        alt_p99 = float(r["metrics"]["p99_makespan"]) / float(base["metrics"]["p99_makespan"])
                        if alt_p99 <= P99_GUARD:
                            gap = alt_save - s_save
                            if gap >= MIN_SELECTION_GAP_PP and (best_gap is None or gap > best_gap["gap_pp"]):
                                best_gap = {"gap_pp": gap, "alternative": bundle["id"],
                                            "alternative_saving_pct": alt_save, "alternative_p99_ratio": alt_p99,
                                            "structural_saving_pct": s_save, "structural_p99_ratio": s_p99}
                if best_gap:
                    trace_has_gap = True
                    if best_trace_gap is None or best_gap["gap_pp"] > best_trace_gap["gap_pp"]:
                        best_trace_gap = best_gap
                selection_rows.append({"app": app, "seed": seed, "stratum": stratum,
                                       "candidate_count": len(bundles), "eligible_pair_count": sample["eligible_count"],
                                       "structural_bundle_alias": structural_id,
                                       "structural_capacity_saving_pct": s_save,
                                       "structural_p99_ratio": s_p99,
                                       "selection_gap_at_least_1pp": bool(best_gap),
                                       "best_gap": best_gap})
            aggregate[app]["selection"][str(seed)] = {"sampled_strata": sample_count,
                "has_selection_gap": trace_has_gap, "max_gap": best_trace_gap}
            if trace_has_gap:
                selection_gap_seeds[app].add(seed)

    # Per-workload preregistered gates, keeping independent traces separate.
    for app in APPS:
        subset = [r for r in full_rows if r["app"] == app]
        by_arm = {}
        for arm in ARMS:
            rows = [r for r in subset if r["arm"] == arm]
            saves = [r["capacity_saving_pct_vs_f7"] for r in rows]
            ratios = [r["p99_ratio_vs_f7"] for r in rows]
            by_arm[arm] = {
                "n": len(rows),
                "capacity_saving_pct_by_seed": [round(x, 6) for x in saves],
                "p99_ratio_by_seed": [round(x, 6) for x in ratios],
                "joint_gate_passes": sum(bool(r["joint_gate_pass"]) for r in rows),
                "median_capacity_saving_pct": sorted(saves)[len(saves)//2] if len(saves) % 2 else
                    (sorted(saves)[len(saves)//2-1] + sorted(saves)[len(saves)//2]) / 2,
            }
        advantage_traces = sum(1 for seed in SEEDS
            if next(r for r in subset if r["seed"] == seed and r["arm"] == "structural_release")["p99_ratio_vs_f7"] <= P99_GUARD
            and next(r for r in subset if r["seed"] == seed and r["arm"] == "global_release")["p99_ratio_vs_f7"] <= P99_GUARD
            and next(r for r in subset if r["seed"] == seed and r["arm"] == "structural_release")["capacity_saving_pct_vs_f7"]
                - next(r for r in subset if r["seed"] == seed and r["arm"] == "global_release")["capacity_saving_pct_vs_f7"] >= 1.0)
        aggregate[app]["full"] = by_arm
        aggregate[app]["structural_advantage_over_global_traces_ge_1pp_with_guard"] = advantage_traces
        aggregate[app]["selection_gap_traces_ge_1pp_with_guard"] = len(selection_gap_seeds[app])

    replay_status = json.loads((OUT / "replay-dispatch-status.json").read_text())
    if replay_status["status"] != "complete" or replay_status["phases"]["replays"]["done"] != 493 or replay_status["phases"]["replays"]["failed"] != 0:
        raise RuntimeError("replay dispatcher status incomplete")
    if completed_capture_checks != 24:
        raise RuntimeError(f"expected 24 exact captures, got {completed_capture_checks}")
    if len(full_rows) != 72:
        raise RuntimeError(f"expected 72 full-run rows, got {len(full_rows)}")

    with (DEST / "full_runs.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(full_rows[0]))
        writer.writeheader(); writer.writerows(full_rows)
    with (DEST / "selection_gaps.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(selection_rows[0]))
        writer.writeheader(); writer.writerows(selection_rows)
    summary = {
        "study": "f7-per-node-floor-v2", "freeze_sha256": verify["freeze_sha256"],
        "full_run_cells": len(full_rows), "capture_parity_checks": completed_capture_checks,
        "replay_branches": 493, "replay_pair_checks": replay_status["replay_checks_passed"],
        "failed_runs": 0, "formal_evaluation_opened": False, "transformer_training": False,
        "thresholds": {"minimum_capacity_saving_pct": MIN_SAVING_PCT,
                       "p99_guard_ratio": P99_GUARD,
                       "structural_advantage_over_global_pp": 1.0,
                       "selection_gap_advantage_pp": MIN_SELECTION_GAP_PP},
        "eligible_alternative_comparisons": completed_replay_checks,
        "workloads": aggregate,
        "selection_gap_trace_counts": {app: len(selection_gap_seeds[app]) for app in APPS},
    }
    (DEST / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"summary": summary, "csv_dir": str(DEST)}, indent=2))


if __name__ == "__main__":
    main()
