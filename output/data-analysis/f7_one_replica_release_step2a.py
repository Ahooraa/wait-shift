"""Frozen saved-data Step 2A screen for knowledge/synthesis/f7-one-replica-release-capacity.md.

Reads only the 12 registered, consumed HOST-1 F7 summaries. Builds the matching
scenario to recover CAP-W2 per-function weights; it runs no simulator outcomes.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario as S  # noqa: E402


APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
SOURCE = ROOT / "results/host-network/audit-hop-comparison"
DEST = ROOT / "output/data-analysis/f7-one-replica-release-capacity"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    DEST.mkdir(parents=True, exist_ok=True)
    rows = []
    hashes = {}
    for app in APPS:
        for seed in (1, 2, 3):
            path = SOURCE / f"HOST-1.{app}.s{seed}.frozen7.json"
            obj = json.loads(path.read_text())
            assert (obj["app"], obj["seed"], obj["arm"]) == (app, seed, "frozen7")
            assert obj["network_model"] == "HOST-1" and obj["capacity_model"] == "CAP-W2"
            assert obj["n_nodes"] == 10 and obj["rho_nominal"] == 0.5 and obj["peak_tasks_cap"] == 300.0
            assert obj["n_arrived"] == obj["n_completed"] and obj["n_unfinished"] == 0
            r = obj["resources"]
            assert r["window_s"] == 900.0
            sc, _ = S.build(seed, apps=[app], rho=0.5, ne=10, duration_s=960,
                            arrivals="azure", weights="memory", peak_tasks_cap=300.0,
                            network_model="HOST-1",
                            network_profile=str(ROOT / "testbed/network_profiles/host1-lan-120.json"))
            assert sc.meta["capacity_model"] == "CAP-W2"
            assert sum(sc.ecc) == obj["capacity_total"]
            max_fw = float(max(sc.fw))
            cap_s = float(r["provisioned_capacity_s"])
            assert cap_s > 0
            rows.append(dict(app=app, seed=seed, rho_nominal=0.5, window_s=r["window_s"],
                             completed=obj["n_completed"], provisioned_capacity_s=cap_s,
                             capacity_s_per_completion=cap_s / obj["n_completed"],
                             mean_provisioned_capacity=cap_s / r["window_s"],
                             max_function_weight=max_fw,
                             one_replica_upper_capacity_s=max_fw * r["window_s"],
                             one_replica_upper_pct=100 * max_fw * r["window_s"] / cap_s,
                             archive_sha256=sha256(path)))
            hashes[str(path.relative_to(ROOT))] = sha256(path)
    with (DEST / "step2a.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for p in (ROOT / "testbed/sebs_scenario.py", ROOT / "testbed/sebs_profiles.json",
              ROOT / "testbed/network_profiles/host1-lan-120.json", ROOT / "dfps/sim.py",
              ROOT / "dfps/o3s.py", ROOT / "testbed/frozen_live.py", Path(__file__)):
        hashes[str(p.relative_to(ROOT))] = sha256(p)
    (DEST / "input-hashes.json").write_text(json.dumps(hashes, indent=2, sort_keys=True) + "\n")
    for app in APPS:
        a = [r for r in rows if r["app"] == app]
        print(app, "mean_cap", round(sum(r["mean_provisioned_capacity"] for r in a) / 3, 3),
              "max_w", a[0]["max_function_weight"],
              "pct", [round(r["one_replica_upper_pct"], 3) for r in a])


if __name__ == "__main__":
    main()
