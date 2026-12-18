"""Registered cumulative-release readings from the 12 parity-checked HOST-1 cells."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "output/data-analysis/f7-cumulative-release"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")


def main():
    rows = []
    for app in APPS:
        for seed in (1, 2, 3):
            path = DIR / "instrumented" / f"{app}.s{seed}.json"
            d = json.loads(path.read_text())
            assert d["parity"] == "pass" and d["app"] == app and d["seed"] == seed
            b, v = d["baseline"], d["variant"]
            assert b["n_arrived"] == v["n_arrived"] == b["n_completed"] == v["n_completed"]
            assert b["request_ids_sha256"] == v["request_ids_sha256"]
            rel = v["release"]
            assert rel["realized"] <= rel["selected"]
            rows.append(dict(app=app, seed=seed, completed=b["n_completed"],
                             f7_capacity_s=b["resources"]["provisioned_capacity_s"],
                             variant_capacity_s=v["resources"]["provisioned_capacity_s"],
                             f7_capacity_s_per_completion=b["resources"]["provisioned_capacity_s"] / b["n_completed"],
                             variant_capacity_s_per_completion=v["resources"]["provisioned_capacity_s"] / v["n_completed"],
                             saving_pct=100 * d["saving_fraction"],
                             f7_p99_s=b["p99_makespan"], variant_p99_s=v["p99_makespan"],
                             p99_delta_pct=100 * (d["p99_ratio"] - 1),
                             f7_mean_s=b["avg_makespan"], variant_mean_s=v["avg_makespan"],
                             f7_p50_s=b["p50_makespan"], variant_p50_s=v["p50_makespan"],
                             f7_moves=b["n_moved"], variant_moves=v["n_moved"],
                             f7_cold=b["cold_starts"], variant_cold=v["cold_starts"],
                             f7_cross_host_mb_per_completion=b["resources"]["cross_host_mb"] / b["n_completed"],
                             variant_cross_host_mb_per_completion=v["resources"]["cross_host_mb"] / v["n_completed"],
                             proposed_releases=rel["selected"], realized_releases=rel["realized"],
                             suppressed_callbacks=rel["suppressed"], peak_holds=rel["peak_holds"],
                             expiries=rel["expiries"], safety_exits=rel["safety_exits"],
                             joint_pass=bool(d["joint_pass"])))
    with (DIR / "readings.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for app in APPS:
        rr = [x for x in rows if x["app"] == app]
        print(app, "joint", sum(x["joint_pass"] for x in rr), "/3",
              "savings", [round(x["saving_pct"], 2) for x in rr],
              "p99_delta", [round(x["p99_delta_pct"], 2) for x in rr],
              "realized", [x["realized_releases"] for x in rr])


if __name__ == "__main__":
    main()
