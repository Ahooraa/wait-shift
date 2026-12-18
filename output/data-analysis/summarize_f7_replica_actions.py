"""Summarize the frozen F7 replica-action development replays."""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "results/host-network/f7-replica-actions-v1"
CELLS = STUDY / "cells"
OUT = ROOT / "output/data-analysis/f7-replica-action-results"
MATERIAL_P99_PCT = 1.0


def load_gz(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def action_file(action_id: str) -> str:
    return action_id.replace(":", "_").replace("/", "-").replace(">", "-")


def paired_requests(reference, candidate):
    def by_id(rows):
        out = {}
        for row in rows:
            key = int(row[0])
            if key in out:
                raise ValueError(f"duplicate request id {key}")
            out[key] = (float(row[1]), float(row[2]), bool(row[3]))
        return out
    ref, got = by_id(reference), by_id(candidate)
    if ref.keys() != got.keys():
        raise ValueError("request IDs differ")
    if any(ref[k][0] != got[k][0] for k in ref):
        raise ValueError("arrival times differ")
    return [got[k][1] - ref[k][1] for k in ref]


def write_csv(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    freeze_path = STUDY / "freeze.json"
    freeze_hash = hashlib.sha256(freeze_path.read_bytes()).hexdigest()
    rows, audit_rows = [], []
    status_files = list(CELLS.glob("*.status.json"))
    statuses = [json.loads(p.read_text()) for p in status_files]
    if len(statuses) != 12 or any(
        x.get("state") != "complete" or x.get("replays_done") != 12 or x.get("replays_total") != 12
        for x in statuses
    ):
        raise RuntimeError("expected 12 completed traces with 12 replay branches each")

    captures = sorted(CELLS.glob("*.capture.json.gz"))
    if len(captures) != 12:
        raise RuntimeError(f"expected 12 captures, found {len(captures)}")
    for capture_path in captures:
        capture = load_gz(capture_path)
        app, seed = capture["app"], int(capture["seed"])
        if capture.get("freeze_sha256") != freeze_hash:
            raise RuntimeError(f"capture freeze mismatch: {capture_path.name}")
        if len(capture["samples"]) != 4:
            raise RuntimeError(f"expected four registered strata: {capture_path.name}")
        for state_index, sample in enumerate(capture["samples"]):
            native_path = CELLS / f"{app}.s{seed}.state{state_index}.native.json.gz"
            native = load_gz(native_path)
            if native.get("freeze_sha256") != freeze_hash:
                raise RuntimeError(f"native freeze mismatch: {native_path.name}")
            expected_match = sample["id"]
            if len(native.get("matched_state", [])) != 1 or native["matched_state"][0]["id"] != expected_match:
                raise RuntimeError(f"native replay did not match state: {native_path.name}")

            for action_type, detail in sample["candidate_audit"].items():
                audit_rows.append({
                    "app": app, "seed": seed, "state_index": state_index,
                    "stratum": sample["stratum"], "action_type": action_type,
                    **{k: int(v) for k, v in detail.items()},
                })

            for action in sample["alternatives"]:
                alt_path = CELLS / f"{app}.s{seed}.state{state_index}.{action_file(action['id'])}.json.gz"
                alt = load_gz(alt_path)
                if alt.get("freeze_sha256") != freeze_hash:
                    raise RuntimeError(f"alternative freeze mismatch: {alt_path.name}")
                if alt["scenario"] != native["scenario"]:
                    raise RuntimeError(f"scenario mismatch: {alt_path.name}")
                if alt["service_draw_hash"] != native["service_draw_hash"]:
                    raise RuntimeError(f"service-draw mismatch: {alt_path.name}")
                if len(alt.get("matched_state", [])) != 1 or alt["matched_state"][0]["id"] != expected_match:
                    raise RuntimeError(f"alternative state mismatch: {alt_path.name}")
                request_deltas = paired_requests(native["request_log"], alt["request_log"])
                bm, am = native["metrics"], alt["metrics"]
                if (bm["n_completed"] != am["n_completed"] or am["n_unfinished"] != 0
                        or bm["n_arrived"] != am["n_arrived"]):
                    raise RuntimeError(f"incomplete/mismatched cohort: {alt_path.name}")
                p99_delta = float(am["p99_makespan"] - bm["p99_makespan"])
                p99_pct = 100.0 * p99_delta / float(bm["p99_makespan"])
                threshold = MATERIAL_P99_PCT
                if p99_pct <= -threshold:
                    category = "material_win"
                elif p99_pct >= threshold:
                    category = "material_harm"
                else:
                    category = "tie"
                n = int(bm["n_completed"])
                base_cross = float(native["resources"]["cross_host_mb"]) / n
                alt_cross = float(alt["resources"]["cross_host_mb"]) / n
                rows.append({
                    "app": app, "seed": seed, "state_index": state_index,
                    "state_id": sample["id"], "stratum": sample["stratum"],
                    "decision_time_s": sample["state"]["time_s"],
                    "feasible_alternative_count": sample["feasible_alternative_count"],
                    "action_type": action["type"], "action_id": action["id"],
                    "p99_category": category,
                    "baseline_p99_s": bm["p99_makespan"], "alternative_p99_s": am["p99_makespan"],
                    "delta_p99_s": p99_delta, "delta_p99_pct": p99_pct,
                    "baseline_mean_s": bm["avg_makespan"], "alternative_mean_s": am["avg_makespan"],
                    "delta_mean_s": am["avg_makespan"] - bm["avg_makespan"],
                    "baseline_p50_s": bm["p50_makespan"], "alternative_p50_s": am["p50_makespan"],
                    "delta_p50_s": am["p50_makespan"] - bm["p50_makespan"],
                    "n_arrived": bm["n_arrived"], "n_completed": am["n_completed"],
                    "n_unfinished": am["n_unfinished"],
                    "baseline_cross_host_mb_per_completed": base_cross,
                    "alternative_cross_host_mb_per_completed": alt_cross,
                    "delta_cross_host_mb_per_completed": alt_cross - base_cross,
                    "baseline_moves": bm["n_moved"], "alternative_moves": am["n_moved"],
                    "delta_moves": am["n_moved"] - bm["n_moved"],
                    "requests_improved": sum(x < -1e-12 for x in request_deltas),
                    "requests_worsened": sum(x > 1e-12 for x in request_deltas),
                    "largest_request_loss_s": max(0.0, max(request_deltas, default=0.0)),
                })

    by_app = defaultdict(list)
    by_app_seed = defaultdict(Counter)
    by_app_stratum = defaultdict(Counter)
    for row in rows:
        by_app[row["app"]].append(row)
        by_app_seed[(row["app"], row["seed"])][row["p99_category"]] += 1
        by_app_stratum[(row["app"], row["stratum"])][row["p99_category"]] += 1
    app_summary = {}
    eligible_apps = []
    for app, app_rows in sorted(by_app.items()):
        seeds = sorted({int(x["seed"]) for x in app_rows})
        win_seeds = [s for s in seeds if by_app_seed[(app, s)]["material_win"]]
        feasible_seed_count = sum(
            any(x["app"] == app and int(x["seed"]) == s and x["feasible_unique"] > 0 for x in audit_rows)
            for s in seeds
        )
        app_summary[app] = {
            "traces": len(seeds), "sampled_states": len({(x["seed"], x["state_index"]) for x in app_rows}),
            "alternatives": len(app_rows),
            "material_p99_wins": sum(x["p99_category"] == "material_win" for x in app_rows),
            "ties": sum(x["p99_category"] == "tie" for x in app_rows),
            "material_harms": sum(x["p99_category"] == "material_harm" for x in app_rows),
            "traces_with_material_win": win_seeds,
            "traces_with_feasible_selected_alternative": feasible_seed_count,
            "by_stratum": {st: dict(by_app_stratum[(app, st)]) for a, st in by_app_stratum if a == app},
        }
        if feasible_seed_count >= 2:
            eligible_apps.append(app)

    action_counts = dict(Counter(x["action_type"] for x in rows))
    material_win_apps = [app for app, x in app_summary.items() if len(x["traces_with_material_win"]) >= 2]
    summary = {
        "study": "f7-replica-actions-v1", "freeze_sha256": freeze_hash,
        "traces_complete": len(statuses), "sampled_states": len({(x["app"], x["seed"], x["state_index"]) for x in rows}),
        "alternative_replays": len(rows), "material_p99_threshold_pct": MATERIAL_P99_PCT,
        "action_types_evaluated": action_counts, "apps_with_material_wins_on_at_least_two_traces": material_win_apps,
        "apps_meeting_feasible_choice_minimum": eligible_apps,
        "advancement_rule_passed": len(set(material_win_apps).intersection(eligible_apps)) >= 2,
        "app_summary": app_summary,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "paired-alternatives.csv", rows)
    write_csv(OUT / "candidate-audit.csv", audit_rows)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
