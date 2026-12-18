"""Summarize frozen three-way F7 exchange replays by sampled state."""
from __future__ import annotations

import csv
import gzip
import json
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
STUDY = Path(os.environ.get("F7_REPLICA_EXCHANGE_STUDY",
                           str(ROOT / "results/host-network/f7-replica-exchange-v2")))
CELLS = STUDY / "cells"
OUT = Path(os.environ.get("F7_REPLICA_EXCHANGE_SUMMARY_OUT",
                          str(ROOT / "output/data-analysis/f7-replica-exchange-results")))
THRESHOLD_PCT = 1.0


def load(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def filename(action_id):
    return action_id.replace(":", "_").replace("/", "-").replace(">", "-")


def paired_rows(reference, alternative):
    def keyed(rows):
        found = {}
        for row in rows:
            key = int(row[0])
            if key in found:
                raise ValueError(f"duplicate request id {key}")
            found[key] = (float(row[1]), float(row[2]))
        return found
    left, right = keyed(reference), keyed(alternative)
    if left.keys() != right.keys():
        raise ValueError("request IDs differ across branches")
    if any(left[key][0] != right[key][0] for key in left):
        raise ValueError("arrivals differ across branches")
    return [(left[key][0], left[key][1], right[key][1]) for key in sorted(left)]


def classify(delta_pct):
    if delta_pct <= -THRESHOLD_PCT:
        return "win"
    if delta_pct >= THRESHOLD_PCT:
        return "harm"
    return "tie"


def write_csv(path, rows):
    if not rows:
        path.write_text("\n")
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, sort_keys=True, separators=(",", ":"))
                             if isinstance(value, (dict, list, tuple)) else value
                             for key, value in row.items()})


def main():
    freeze_path = STUDY / "freeze.json"
    frozen = json.loads(freeze_path.read_text())
    if frozen.get("training_only") is not True or frozen.get("evaluation_traces_opened") is not False:
        raise RuntimeError("unexpected freeze metadata")
    if float(frozen["settings"].get("material_p99_threshold_pct", THRESHOLD_PCT)) != THRESHOLD_PCT:
        raise RuntimeError("analysis threshold differs from frozen rule")
    reservation = json.loads((STUDY / "trace-reservation.json").read_text())
    if reservation.get("study") != "f7-replica-exchange-v2":
        raise RuntimeError("unexpected trace reservation")
    traces, states = [], []
    captures = sorted(CELLS.glob("*.capture.json.gz"))
    if len(captures) != 12:
        raise RuntimeError(f"expected 12 outcome traces, found {len(captures)}")
    for path in captures:
        capture = load(path)
        if capture.get("freeze_sha256") != __import__("hashlib").sha256(freeze_path.read_bytes()).hexdigest():
            raise RuntimeError(f"freeze mismatch in {path.name}")
        app, seed = capture["app"], int(capture["seed"])
        status_path = CELLS / f"{app}.s{seed}.status.json"
        status = json.loads(status_path.read_text())
        if status.get("state") != "complete":
            raise RuntimeError(f"incomplete run status for {app} s{seed}")
        trace_material = {"against_keep": False, "against_remove": False}
        for i, sample in enumerate(capture["samples"]):
            if len(sample["alternatives"]) != 2 or [x["type"] for x in sample["alternatives"]] != ["remove", "convert"]:
                raise RuntimeError(f"bad three-way action set in {app} s{seed} state {i}")
            native = load(CELLS / f"{app}.s{seed}.state{i}.native.json.gz")
            branches = {}
            for action in sample["alternatives"]:
                branch = load(CELLS / f"{app}.s{seed}.state{i}.{filename(action['id'])}.json.gz")
                for key in ("scenario", "service_draw_hash"):
                    if branch[key] != native[key]:
                        raise RuntimeError(f"{key} mismatch in {app} s{seed} state {i}")
                if branch["matched_state"] != native["matched_state"]:
                    raise RuntimeError(f"state-prefix mismatch in {app} s{seed} state {i}")
                pairs = paired_rows(native["request_log"], branch["request_log"])
                bm, am = native["metrics"], branch["metrics"]
                if (am["n_completed"] != bm["n_completed"] or am["n_unfinished"] != 0
                        or am["n_arrived"] != bm["n_arrived"]):
                    raise RuntimeError(f"incomplete cohort in {app} s{seed} state {i}")
                delta_p99 = float(am["p99_makespan"] - bm["p99_makespan"])
                delta_pct = 100.0 * delta_p99 / float(bm["p99_makespan"])
                baseline_cut = float(bm["p99_makespan"])
                original_tail = [alt - ref for _, ref, alt in pairs if ref >= baseline_cut]
                new_tail = [alt - ref for _, ref, alt in pairs if ref < baseline_cut <= alt]
                delta_cross = (float(branch["resources"]["cross_host_mb"])
                               - float(native["resources"]["cross_host_mb"])) / int(bm["n_completed"])
                branches[action["type"]] = {
                    "p99_s": float(am["p99_makespan"]), "delta_p99_s": delta_p99,
                    "delta_p99_pct": delta_pct, "class": classify(delta_pct),
                    "delta_mean_s": float(am["avg_makespan"] - bm["avg_makespan"]),
                    "cross_host_mb_per_completed": float(branch["resources"]["cross_host_mb"])
                    / int(am["n_completed"]), "delta_cross_host_mb_per_completed": delta_cross,
                    "completed": int(am["n_completed"]), "arrived": int(am["n_arrived"]),
                    "unfinished": int(am["n_unfinished"]), "moves": int(am["n_moved"]),
                    "delta_moves": int(am["n_moved"] - bm["n_moved"]),
                    "original_tail_mean_delta_s": float(np.mean(original_tail)) if original_tail else 0.0,
                    "new_tail_entrants": len(new_tail),
                    "new_tail_mean_delta_s": float(np.mean(new_tail)) if new_tail else 0.0,
                    "largest_workflow_loss_s": max((max(0.0, alt - ref) for _, ref, alt in pairs), default=0.0),
                }
            remove, convert = branches["remove"], branches["convert"]
            convert["vs_remove_delta_p99_s"] = convert["p99_s"] - remove["p99_s"]
            convert["vs_remove_delta_p99_pct"] = 100 * convert["vs_remove_delta_p99_s"] / remove["p99_s"]
            convert["vs_remove_class"] = classify(convert["vs_remove_delta_p99_pct"])
            if convert["class"] == "win":
                trace_material["against_keep"] = True
            if convert["vs_remove_class"] == "win":
                trace_material["against_remove"] = True
            states.append({"workflow": app, "seed": seed, "state_index": i,
                           "sample_class": sample["sample_class"], "stratum": sample["stratum"],
                           "time_s": float(sample["state"]["time_s"]),
                           "feasible_actions": [a["id"] for a in sample["alternatives"]],
                           "keep_f7_p99_s": float(native["metrics"]["p99_makespan"]),
                           "keep_f7_cross_host_mb_per_completed": float(native["resources"]["cross_host_mb"])
                           / int(native["metrics"]["n_completed"]),
                           "remove": remove, "convert": convert})
        scan = capture["scan_totals"]
        traces.append({"workflow": app, "seed": seed,
                       "sampled_states": len(capture["samples"]),
                       "opportunity_states_sampled": sum(x["sample_class"] == "opportunity" for x in capture["samples"]),
                       "ordinary_controls_sampled": sum(x["sample_class"] == "control" for x in capture["samples"]),
                       **scan, **trace_material,
                       "baseline_p99_s": float(capture["metrics"]["p99_makespan"]),
                       "completed": int(capture["metrics"]["n_completed"]),
                       "arrived": int(capture["metrics"]["n_arrived"]),
                       "unfinished": int(capture["metrics"]["n_unfinished"])})

    by_app = {}
    for app in sorted({r["workflow"] for r in traces}):
        app_traces = [r for r in traces if r["workflow"] == app]
        app_states = [r for r in states if r["workflow"] == app]
        by_app[app] = {
            "traces": len(app_traces),
            "decision_events": sum(r["decision_events"] for r in app_traces),
            "feasible_opportunity_events": sum(r["opportunity_events"] for r in app_traces),
            "feasible_opportunity_pairs": sum(r["feasible_opportunity_pairs"] for r in app_traces),
            "ordinary_control_events": sum(r["ordinary_control_events"] for r in app_traces),
            "feasible_control_pairs": sum(r["feasible_control_pairs"] for r in app_traces),
            "sampled_opportunity_states": sum(r["opportunity_states_sampled"] for r in app_traces),
            "sampled_ordinary_control_states": sum(r["ordinary_controls_sampled"] for r in app_traces),
            "traces_conversion_wins_vs_keep": sum(r["against_keep"] for r in app_traces),
            "traces_conversion_wins_vs_remove": sum(r["against_remove"] for r in app_traces),
            "state_conversions_winning_vs_keep": sum(r["convert"]["class"] == "win" for r in app_states),
            "state_conversions_winning_vs_remove": sum(r["convert"]["vs_remove_class"] == "win" for r in app_states),
            "state_conversions_harming_vs_keep": sum(r["convert"]["class"] == "harm" for r in app_states),
            "state_conversions_harming_vs_remove": sum(r["convert"]["vs_remove_class"] == "harm" for r in app_states),
        }
    eligible_apps = [app for app, row in by_app.items()
                     if row["traces_conversion_wins_vs_keep"] >= 2 and row["traces_conversion_wins_vs_remove"] >= 2]
    summary = {"study": "f7-replica-exchange-v2", "training_only": True,
               "evaluation_traces_opened": False, "material_p99_threshold_pct": THRESHOLD_PCT,
               "traces": len(traces), "sampled_states": len(states),
               "branches_per_state": 3, "alternative_branches": 2 * len(states),
               "apps_meeting_replication_rule": eligible_apps,
               "advancement_rule_passed": len(eligible_apps) >= 2, "by_workflow": by_app}
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv(OUT / "state-comparisons.csv", states)
    write_csv(OUT / "trace-summary.csv", traces)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
