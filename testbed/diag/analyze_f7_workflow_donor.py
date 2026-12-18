"""Recompute the registered seed-level P99 analysis from frozen run outputs."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/host-network/f7-workflow-donor-v1"
APP = "660.map-reduce"
ARMS = ("f7", "f7-donor", "f7-exposure")
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 20261201
P99_GATE = 0.01


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load():
    reservation = json.loads((OUT / "training-seed-reservation.json").read_text())
    seeds = [int(x) for x in reservation["seeds"]]
    status = json.loads((OUT / "run-status.json").read_text())
    if status.get("expected") != len(seeds) * len(ARMS) or status.get("errors"):
        raise ValueError("registered run batch is incomplete or has errors")
    rows = []
    for seed in seeds:
        data = {arm: json.loads((OUT / f"{APP}.s{seed}.{arm}.json").read_text()) for arm in ARMS}
        ref = data["f7"]
        for arm in ARMS[1:]:
            for key in ("arrivals_hash", "initial_layout_hash", "service_draw_hash"):
                if data[arm]["scenario"].get(key) != ref["scenario"].get(key):
                    raise ValueError(f"seed {seed}: {arm} differs on {key}")
        for arm, result in data.items():
            metrics = result["metrics"]
            if metrics["n_unfinished"] != 0 or metrics["n_completed"] != metrics["n_arrived"]:
                raise ValueError(f"seed {seed}: incomplete {arm} result")
        row = {"seed": seed, "arrived": int(ref["metrics"]["n_arrived"])}
        for arm, result in data.items():
            metrics = result["metrics"]
            row[f"{arm}_completed"] = int(metrics["n_completed"])
            row[f"{arm}_unfinished"] = int(metrics["n_unfinished"])
            row[f"{arm}_p99_s"] = float(metrics["p99_makespan"])
            row[f"{arm}_mean_s"] = float(metrics["avg_makespan"])
            row[f"{arm}_p50_s"] = float(metrics["p50_makespan"])
            row[f"{arm}_moves"] = int(metrics["n_moved"])
            row[f"{arm}_plan_ms_p95"] = float(metrics["plan_ms_p95"])
            n = max(1, int(metrics["n_completed"]))
            row[f"{arm}_cross_host_mb_per_workflow"] = float(result.get("resources", {}).get("cross_host_mb", 0.0)) / n
            row[f"{arm}_swaps"] = len((result.get("donor_policy") or {}).get("successful_swaps", []))
        row["exposure_reduction_pct"] = 100.0 * (row["f7_p99_s"]-row["f7-exposure_p99_s"])/row["f7_p99_s"]
        rows.append(row)
    return reservation, seeds, rows


def reduction_ci(rows, arm):
    base = np.asarray([r["f7_p99_s"] for r in rows], dtype=float)
    other = np.asarray([r[f"{arm}_p99_s"] for r in rows], dtype=float)
    point = float((base.mean()-other.mean())/base.mean())
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    values = np.empty(BOOTSTRAP_REPS, dtype=float)
    for i in range(BOOTSTRAP_REPS):
        ix = rng.integers(0, len(rows), len(rows))
        b, o = float(base[ix].mean()), float(other[ix].mean())
        values[i] = (b-o)/b if b else 0.0
    return point, [float(v) for v in np.percentile(values, [2.5, 97.5])]


def main():
    reservation, seeds, rows = load()
    mean_reduction, ci = reduction_ci(rows, "f7-exposure")
    fixed_reduction, fixed_ci = reduction_ci(rows, "f7-donor")
    winners = sum(r["exposure_reduction_pct"] >= 100.0*P99_GATE for r in rows)
    mean_p99 = {arm: float(np.mean([r[f"{arm}_p99_s"] for r in rows])) for arm in ARMS}
    mean_avg = {arm: float(np.mean([r[f"{arm}_mean_s"] for r in rows])) for arm in ARMS}
    mean_p50 = {arm: float(np.mean([r[f"{arm}_p50_s"] for r in rows])) for arm in ARMS}
    conversions = {arm: int(sum(r[f"{arm}_swaps"] for r in rows)) for arm in ARMS}
    moves = {arm: int(sum(r[f"{arm}_moves"] for r in rows)) for arm in ARMS}
    plan_p95 = {arm: float(np.mean([r[f"{arm}_plan_ms_p95"] for r in rows])) for arm in ARMS}
    valid = len(rows) == 6
    gates = {"mean_p99_reduction_ge_1pct": mean_reduction >= P99_GATE,
             "paired_trace_bootstrap_ci_excludes_zero": ci[0] > 0.0,
             "at_least_4_of_6_seed_p99_reductions_ge_1pct": winners >= 4,
             "improves_equal_mean_p99_over_fixed_donor": mean_p99["f7-exposure"] < mean_p99["f7-donor"],
             "all_pairs_complete_and_matched": valid}
    decision = "advance_to_new_transformer_registration" if all(gates.values()) else "stop_before_transformer_training"
    result = {"study":"f7-workflow-donor-v1", "registered_estimand":"relative reduction in equal-weight mean of six per-trace P99 values",
              "objective":"arrival-to-completion P99 only", "cross_host_mb_role":"diagnostic only",
              "seeds":seeds, "rows":rows, "per_trace_mean_p99_s":mean_p99,
              "per_trace_mean_of_mean_makespan_s":mean_avg, "per_trace_mean_of_p50_makespan_s":mean_p50,
              "total_task_moves":moves, "mean_per_trace_plan_ms_p95":plan_p95,
              "exposure_reduction_vs_f7":mean_reduction, "exposure_reduction_95pct_trace_bootstrap_ci":ci,
              "fixed_donor_reduction_vs_f7":fixed_reduction, "fixed_donor_reduction_95pct_trace_bootstrap_ci":fixed_ci,
              "exposure_p99_wins_ge_1pct":int(winners), "swaps_total":conversions,
              "gates":gates, "decision":decision,
              "formal_evaluation_opened":False, "reservation_sha256":sha(OUT/"training-seed-reservation.json"),
              "frozen_implementation_sha256":sha(OUT/"implementation-frozen.json"),
              "analysis_script_sha256":sha(Path(__file__))}
    (OUT/"registered-report.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    lines=["# F7 workflow-aware donor-selection test", "", f"Decision: **{decision}**.",
           "Primary estimand: relative reduction in the equal-weight mean of per-trace arrival-to-completion P99. Cross-host MB is diagnostic only.", "",
           f"F7 mean P99: {mean_p99['f7']:.3f} s; fixed-donor mean P99: {mean_p99['f7-donor']:.3f} s; exposure-gate mean P99: {mean_p99['f7-exposure']:.3f} s.",
           f"Exposure-gate reduction vs F7: {mean_reduction:.2%}; paired trace-bootstrap 95% CI [{ci[0]:.2%}, {ci[1]:.2%}].",
           f"Fixed-donor reduction vs F7: {fixed_reduction:.2%}; 95% CI [{fixed_ci[0]:.2%}, {fixed_ci[1]:.2%}].",
           f"Exposure gate improved P99 by at least 1% on {winners}/6 traces; swaps: fixed {conversions['f7-donor']}, exposure {conversions['f7-exposure']}.", "",
           "| Seed | Completed/arrived (all arms) | Unfinished (all arms) | F7 P99 (s) | Fixed donor P99 (s) | Exposure P99 (s) | Exposure change | Exposure swaps | Cross-host MB/workflow F7→exposure |",
           "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['seed']} | {r['f7_completed']}/{r['arrived']} | {r['f7_unfinished']} | {r['f7_p99_s']:.3f} | {r['f7-donor_p99_s']:.3f} | {r['f7-exposure_p99_s']:.3f} | {r['exposure_reduction_pct']:+.2f}% | {r['f7-exposure_swaps']} | {r['f7_cross_host_mb_per_workflow']:.3f}→{r['f7-exposure_cross_host_mb_per_workflow']:.3f} |")
    lines += ["", "Equal-weight per-trace diagnostic averages (seconds; not optimization targets):"]
    lines += [f"- Mean makespan: F7 {mean_avg['f7']:.3f}; fixed donor {mean_avg['f7-donor']:.3f}; exposure {mean_avg['f7-exposure']:.3f}.",
              f"- P50 makespan: F7 {mean_p50['f7']:.3f}; fixed donor {mean_p50['f7-donor']:.3f}; exposure {mean_p50['f7-exposure']:.3f}.",
              f"- Total task moves: F7 {moves['f7']}; fixed donor {moves['f7-donor']}; exposure {moves['f7-exposure']}; mean per-trace plan p95: F7 {plan_p95['f7']:.3f} ms, fixed donor {plan_p95['f7-donor']:.3f} ms, exposure {plan_p95['f7-exposure']:.3f} ms."]
    lines += ["", "Gate results:"]
    lines += [f"- {key}: {'PASS' if value else 'FAIL'}" for key,value in gates.items()]
    (OUT/"registered-report.md").write_text("\n".join(lines)+"\n")
    correction={"date":"2026-12-01", "type":"report-only estimand correction",
                "raw_outcomes_changed":False, "policy_or_scorer_changed":False,
                "registered_estimand":"relative change in the equal-weight mean of per-trace P99 values; bootstrap resamples paired traces then recomputes that ratio",
                "preliminary_runner_summary":"averaged the six per-trace percentage reductions, which is not the registered ratio of equal-weight mean P99 values",
                "corrected_report":"registered-report.json and registered-report.md",
                "decision_unchanged":"stop_before_transformer_training"}
    (OUT/"report-correction.json").write_text(json.dumps(correction,indent=2)+"\n")
    print("\n".join(lines[:7]))
    print("gates",json.dumps(gates,sort_keys=True))


if __name__ == "__main__":
    main()
