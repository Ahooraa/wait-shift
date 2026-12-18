"""Describe recipient-benefit and donor-cost estimates in saved F7 replays.

This is a post-hoc analysis of consumed development outcomes. The two pressure
components are taken from the frozen decision-time scorer; outcome fields are
joined only after those estimates are read. They are projected stage-pressure
relief/cost proxies in seconds, not per-workflow observed queue wait.
"""
from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
STAGE = ROOT / "results/host-network/f7-timing-aware-conversion-v1/stage1"
SIGNALS = ROOT / "output/data-analysis/f7-timing-aware-conversion-signals.csv"
OUT = ROOT / "output/data-analysis/f7-timing-aware-conversion/benefit-cost.csv"


def load_signal_rows():
    with SIGNALS.open(newline="", encoding="utf-8") as stream:
        return {(int(row["seed"]), row["stratum"]): row
                for row in csv.DictReader(stream)}


def local_queued_workflows(state, node: int, function: int) -> tuple[int, int]:
    n_functions = len(state["counts"])
    queue = state["queues"][node * n_functions + function]
    return len(queue), len({int(item[0]) for item in queue})


def build_rows():
    signals = load_signal_rows()
    captures = {}
    rows = []
    for path in sorted(STAGE.glob("s*/pairs/*.summary.json")):
        pair = json.loads(path.read_text(encoding="utf-8"))
        key = (int(pair["seed"]), pair["stratum"])
        signal = signals[key]
        scorer = pair["score_details"]
        benefit = (float(scorer["recipient_pressure_before_s"])
                   - float(scorer["recipient_pressure_after_including_cold_s"]))
        cost = (float(scorer["donor_pressure_after_s"])
                - float(scorer["donor_pressure_before_s"]))

        seed = int(pair["seed"])
        if seed not in captures:
            capture_path = STAGE / f"s{seed}" / "timing-policy-capture.json.gz"
            with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
                captures[seed] = json.load(stream)
        capture = captures[seed]
        sample = capture["study_samples"][pair["stratum"]]
        state = sample["observable_state"]
        q_tasks, q_workflows = local_queued_workflows(
            state, int(pair["node"]), int(pair["recipient_function"]))
        rows.append({
            "seed": int(pair["seed"]),
            "stratum": pair["stratum"],
            "decision_time_s": float(pair["decision_time_s"]),
            "outcome": pair["classification"],
            "keep_p99_s": float(pair["keep_p99_s"]),
            "convert_p99_s": float(pair["convert_p99_s"]),
            "p99_delta_convert_minus_keep_s": float(pair["p99_delta_convert_minus_keep_s"]),
            "p99_change_percent": 100.0 * float(pair["p99_relative_delta"]),
            "recipient_benefit_pressure_s": benefit,
            "donor_cost_pressure_s": cost,
            "net_benefit_minus_cost_s": benefit - cost,
            "recipient_local_queued_tasks": q_tasks,
            "recipient_local_queued_workflows": q_workflows,
            "recipient_distinct_joins_estimated_ready_before_relayout": int(
                signal["estimated_map_inputs_arriving_before_relayout"] or 0),
            "recipient_queued_workflows_global": int(
                signal["recipient_queued_workflows_global"] or 0),
            "donor_unstarted_workflows_planned_to_node": int(
                signal["donor_unstarted_workflows_planned_to_node"] or 0),
            "donor_workflows_one_parent_active_planned_to_node": int(
                signal["donor_workflows_with_one_active_parent_planned_to_node"] or 0),
            "donor_ready_tasks_planned_to_node": int(
                signal["donor_ready_tasks_planned_to_node"] or 0),
            "recipient_replicas_before_local": int(scorer["recipient_replicas_before"]),
            "recipient_replicas_after_local": int(scorer["recipient_replicas_before"]) + 1,
            "donor_replicas_after_local": int(scorer["donor_replicas_after_local"]),
            "new_replica_cold_start_s": float(scorer["cold_start_s"]),
            "seconds_to_nominal_relayout": float(pair["seconds_to_nominal_relayout"]),
        })
    return rows


def concordance(rows):
    wins = [row for row in rows if row["outcome"] == "win"]
    harms = [row for row in rows if row["outcome"] == "harm"]
    pairs = [(win, harm) for win in wins for harm in harms]
    if not pairs:
        return None, len(wins), len(harms), 0
    correct = sum(w["net_benefit_minus_cost_s"] > h["net_benefit_minus_cost_s"]
                  for w, h in pairs)
    tied = sum(w["net_benefit_minus_cost_s"] == h["net_benefit_minus_cost_s"]
               for w, h in pairs)
    return (correct + 0.5 * tied) / len(pairs), len(wins), len(harms), len(pairs)


def main():
    rows = build_rows()
    if len(rows) != 28:
        raise SystemExit(f"Expected 28 frozen replay summaries; found {len(rows)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    for label, subset in (("all", rows),
                          ("without_2390", [r for r in rows if r["seed"] != 2390])):
        rank, n_win, n_harm, n_pairs = concordance(subset)
        counts = {name: sum(r["outcome"] == name for r in subset)
                  for name in ("win", "harm", "tie")}
        print(f"{label}: n={len(subset)} outcomes={counts}; "
              f"win-over-harm concordance={rank} ({n_win} wins x {n_harm} harms, {n_pairs} pairs)")
    for outcome in ("win", "harm", "tie"):
        subset = [r for r in rows if r["outcome"] == outcome]
        print(outcome, "n", len(subset),
              "mean benefit", sum(r["recipient_benefit_pressure_s"] for r in subset)/len(subset),
              "mean cost", sum(r["donor_cost_pressure_s"] for r in subset)/len(subset),
              "mean net", sum(r["net_benefit_minus_cost_s"] for r in subset)/len(subset))
    wins = [r for r in rows if r["outcome"] == "win"]
    harms = [r for r in rows if r["outcome"] == "harm"]
    best_win = min(wins, key=lambda r: r["p99_delta_convert_minus_keep_s"])
    worst_delta = max(r["p99_delta_convert_minus_keep_s"] for r in harms)
    worst_harms = [r for r in harms if r["p99_delta_convert_minus_keep_s"] == worst_delta]
    for label, row in [("largest_win", best_win), *[("largest_harm", r) for r in worst_harms]]:
        print(label, json.dumps(row, sort_keys=True))
    print("csv", OUT)


if __name__ == "__main__":
    main()
