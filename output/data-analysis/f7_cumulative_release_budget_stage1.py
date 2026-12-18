"""Saved-data-only audit for the cumulative-release budget-safety prompt."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "results/host-network/f7-cumulative-release-v2/cells"
OUT = ROOT / "output/data-analysis/f7-cumulative-release-budget-attribution"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    intervals, summaries = [], []
    required_features = ["queue_depth_by_function", "recent_claim_rate_60_180s",
                         "unfinished_upstream_work_by_function_host", "pending_work_host_locality",
                         "recent_arrival_rate_60_180s", "interval_p99_guard_outcome",
                         "interval_p99_overshoot_s", "interval_p99_overshoot_pct",
                         "realized_arrivals", "realized_claims", "per_request_p99_contribution"]
    for path in sorted(SRC.glob("*.json")):
        run = json.loads(path.read_text())
        arms = run["arms"]
        f7, b12, b24 = arms["f7"], arms["release12"], arms["release24"]
        rel = b24["release"]
        logs = rel["log"]
        for i, row in enumerate(logs):
            t = float(row["t"])
            t1 = float(logs[i + 1]["t"]) if i + 1 < len(logs) else 960.0
            intervals.append(dict(app=run["app"], seed=run["seed"], interval=i,
                                  callback_t=t, next_callback_t=t1, active_holds=row.get("active"),
                                  selected_count=len(row.get("selected", [])),
                                  suppressed_count=len(row.get("suppressed", [])),
                                  exit_count=len(row.get("exits", [])),
                                  selected=row.get("selected"), suppressed=row.get("suppressed"), exits=row.get("exits"),
                                  interval_guard_outcome="unavailable; run-level only",
                                  queue_and_work_features="unavailable in saved record"))
        n = f7["n_completed"]
        saving12 = 100 * (1 - b12["resources"]["provisioned_capacity_s"] / f7["resources"]["provisioned_capacity_s"])
        saving24 = 100 * (1 - b24["resources"]["provisioned_capacity_s"] / f7["resources"]["provisioned_capacity_s"])
        pp12 = saving12 / max(1, b12["release"]["realized"])
        extra_count = b24["release"]["realized"] - b12["release"]["realized"]
        extra_pp = saving24 - saving12
        summaries.append(dict(app=run["app"], seed=run["seed"], completed=n,
                              run_p99_guard_24="violate" if b24["p99_ratio"] > 1.05 else "pass",
                              p99_ratio_24=b24["p99_ratio"], p99_overshoot_s=max(0.0, b24["p99_makespan"] - 1.05 * f7["p99_makespan"]),
                              saving12_pct=saving12, realized12=b12["release"]["realized"],
                              pp_per_release12=pp12, saving24_pct=saving24,
                              realized24=b24["release"]["realized"], extra_releases=extra_count,
                              extra_saving_pp=extra_pp, extra_pp_per_release=extra_pp / max(1, extra_count),
                              cold_f7=f7["cold_starts"], cold12=b12["cold_starts"], cold24=b24["cold_starts"],
                              cold_start_cause="unavailable; aggregate only",
                              count_floor_comparison="no matched count-floor arm found"))
    for name, rows in (("interval-coverage.csv", intervals), ("per-trace-summary.csv", summaries)):
        with (OUT / name).open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
    coverage = dict(cells=len(summaries), scheduled_intervals=len(intervals),
                    available_at_callback=["callback time", "active hold count", "selected/suppressed action IDs", "hold exits"],
                    missing_decision_inputs=required_features[:5],
                    missing_interval_outcomes=required_features[5:8],
                    missing_retrospective_detail=required_features[8:],
                    cold_start_source_cause_available=False, count_floor_matched_arm_available=False,
                    run_level_p99_only=True)
    (OUT / "field-coverage.json").write_text(json.dumps(coverage, indent=2) + "\n")
    print(json.dumps(coverage, indent=2))


if __name__ == "__main__":
    main()
