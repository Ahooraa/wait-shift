"""Validate and summarize the frozen HOST-1 routing-aware v1 branches."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.host1_routing_aware_v2 import APPS, LEVELS, OUT, SEEDS, sha
MUTABLE_REPORT = "knowledge/synthesis/host1-routing-aware-locality-corrected.md"


def verify_run_freeze():
    freeze_path = OUT / "implementation-freeze.json"
    manifest = json.loads(freeze_path.read_text())
    # The preregistration page was updated with results only after every run
    # finished. Its pre-outcome hash remains recorded in this freeze manifest.
    for name, expected in manifest["files"].items():
        if name == MUTABLE_REPORT:
            continue
        if sha(ROOT / name) != expected:
            raise ValueError(f"Frozen implementation changed: {name}")
    if len(manifest["files"].get(MUTABLE_REPORT, "")) != 64:
        raise ValueError("Missing pre-outcome registration checksum")
    return manifest


def analyze():
    manifest = verify_run_freeze()
    cells = OUT / "cells"
    rows = []
    for app in APPS:
        for seed in SEEDS:
            for level in LEVELS:
                stem = f"{app}.s{seed}.{level}"
                path = cells / f"{stem}.json"
                bank_path = cells / f"{stem}.bank.json"
                if not path.exists() or not bank_path.exists():
                    raise ValueError(f"Missing registered cell or bank: {stem}")
                data, bank = json.loads(path.read_text()), json.loads(bank_path.read_text())
                if (data.get("cell") != stem or data.get("study") != "host1-routing-aware-locality-v2"
                        or data.get("freeze_sha256") != sha(OUT / "implementation-freeze.json")
                        or data.get("bank_sha256") != sha(bank_path)
                        or not all(data.get(k) is True for k in ("matched_prefix", "matched_arrivals", "matched_cohort"))):
                    raise ValueError(f"Integrity failure: {stem}")
                outcomes = {int(x["candidate_id"]): x for x in data["outcomes"]}
                candidates = {int(x["id"]): x for x in bank["candidates"]}
                if outcomes.keys() != candidates.keys() or len(outcomes) != len(candidates):
                    raise ValueError(f"Outcome/candidate mismatch: {stem}")
                base = outcomes[0]
                bm = base["resources"]["cross_host_mb"] / base["metrics"]["n_completed"]
                bp = base["metrics"]["p99_makespan"]
                alt_rows = []
                for cid, candidate in candidates.items():
                    result = outcomes[cid]
                    metrics = result["metrics"]
                    if (not result.get("first_applied_layout_matches") or result.get("completed_request_ids_sha256") != base.get("completed_request_ids_sha256") or result.get("service_draws_sha256") != base.get("service_draws_sha256") or not result["eligible_for_training"] or metrics["n_unfinished"] != 0
                            or metrics["n_arrived"] != metrics["n_completed"]
                            or metrics["n_completed"] != base["metrics"]["n_completed"]):
                        raise ValueError(f"Incomplete/unmatched branch: {stem} candidate {cid}")
                    if cid == 0:
                        continue
                    traffic = result["resources"]["cross_host_mb"] / metrics["n_completed"]
                    p99 = metrics["p99_makespan"]
                    saving = (bm - traffic) / bm if bm > 0 else None
                    ratio = p99 / bp
                    alt_rows.append({"id": cid, "slot": candidate["slot"],
                                     "p99_s": p99, "p99_delta_s": p99 - bp,
                                     "p99_ratio": ratio, "cross_host_mb_per_completion": traffic,
                                     "traffic_saving_fraction": saving,
                                     "guard_2pct": ratio <= 1.02, "guard_5pct": ratio <= 1.05,
                                     "qualifies": ratio <= 1.05 and saving is not None and saving >= .10})
                guarded = [x for x in alt_rows if x["guard_5pct"]]
                best = min(guarded, key=lambda x: x["cross_host_mb_per_completion"]) if guarded else None
                rows.append({"app": app, "seed": seed, "demand": level,
                             "n_arrived": base["metrics"]["n_arrived"],
                             "f7_p99_s": bp, "f7_cross_host_mb_per_completion": bm,
                             "n_alternatives": len(alt_rows), "alternatives": alt_rows,
                             "candidate_slots": data["candidate_slots"],
                             "best_under_5pct": best,
                             "cell_has_qualifying_candidate": any(x["qualifies"] for x in alt_rows)})

    summary = {"study": "host1-routing-aware-locality-v2", "cells": len(rows),
               "independent_seeds": list(SEEDS), "workloads": list(APPS), "demand_levels": list(LEVELS),
               "implementation_freeze_sha256": sha(OUT / "implementation-freeze.json"),
               "frozen_registration_sha256": manifest["files"][MUTABLE_REPORT],
               "all_outcome_branches_complete": True, "rows": rows, "by_workload_demand": {},
               "video_seed_recurrence": {}}
    for app in APPS:
        for demand in LEVELS:
            subset = [r for r in rows if r["app"] == app and r["demand"] == demand]
            summary["by_workload_demand"][f"{app}:{demand}"] = {
                "cells": len(subset),
                "mean_f7_p99_s": sum(r["f7_p99_s"] for r in subset) / len(subset),
                "mean_f7_cross_host_mb_per_completion": sum(r["f7_cross_host_mb_per_completion"] for r in subset) / len(subset),
                "states_with_qualifying_alternative": sum(r["cell_has_qualifying_candidate"] for r in subset),
                "feasible_alternative_branches": sum(r["n_alternatives"] for r in subset),
                "slot_status_counts": {},
            }
            slot_counts = summary["by_workload_demand"][f"{app}:{demand}"]["slot_status_counts"]
            for row in subset:
                for slot in row["candidate_slots"]:
                    key = f"{slot['slot']}:{slot['status']}"
                    slot_counts[key] = slot_counts.get(key, 0) + 1
    for seed in SEEDS:
        levels = {}
        for demand in LEVELS:
            row = next(r for r in rows if r["app"] == "650.vid" and r["seed"] == seed and r["demand"] == demand)
            levels[demand] = row["cell_has_qualifying_candidate"]
        summary["video_seed_recurrence"][str(seed)] = levels
    summary["video_seeds_qualifying_at_both_demands"] = [
        int(seed) for seed, levels in summary["video_seed_recurrence"].items() if all(levels.values())]
    summary["video_recurrence_gate_pass"] = len(summary["video_seeds_qualifying_at_both_demands"]) >= 4
    return summary


if __name__ == "__main__":
    result = analyze()
    out = OUT / "analysis-summary.json"
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}, indent=2))
