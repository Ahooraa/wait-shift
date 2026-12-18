#!/usr/bin/env python3
"""Freeze and evaluate the saved-data shuffle-concentration guard.

`--freeze` reads only bank observations and candidate layouts; it never accesses
the saved `outcomes` field. `--evaluate` is allowed only after the registration
and bank-only manifest are frozen, then reads the matched outcomes.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/host-network/outcome-window-study"
NEAR = BASE / "near-boundary"
REG_PATH = NEAR / "shuffle-guard-registration.json"
FREEZE_PATH = NEAR / "shuffle-guard-freeze.json"
RESULT_PATH = NEAR / "shuffle-guard-results.json"
STATE_CSV = NEAR / "shuffle-guard-per-state.csv"
SIGNALS_PATH = NEAR / "guard-signals.json"
AMENDMENT_PATH = NEAR / "shuffle-guard-analysis-amendment.json"
APPS = ("650.vid", "660.map-reduce", "690.ml", "680.excamera")
DECISIONS = (1, 4, 8, 12)
BUSY_STATE = 2  # dfps.solution.BUSY
SHUFFLE_FUNCTION = 2  # MapReduce workflow's shuffle stage
BUSY_THRESHOLD = 29
BOOTSTRAP_REPS = 20_000
BOOTSTRAP_SEED = 20261213


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_hash(value) -> str:
    return sha256_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                  allow_nan=False).encode())


def read_json(path: Path):
    return json.loads(path.read_text())


def bank_states(split: str):
    records = []
    for path in sorted((BASE / split).glob("*.json")):
        # The whole JSON document is decoded by the standard library, but this
        # freeze phase deliberately reads only `bank`; it never inspects labels.
        document = read_json(path)
        bank = document.get("bank")
        if not isinstance(bank, dict) or bank.get("decision_number") not in DECISIONS:
            continue
        provenance = bank.get("provenance", {})
        app = provenance.get("app")
        if app not in APPS:
            raise ValueError(f"Unknown app in {path}")
        obs = bank["observation"]
        hosts = obs["node_to_machine"]
        busy = sum(1 for node in obs["containers"] for instance in node
                   if int(instance[1]) == BUSY_STATE)
        record = {
            "app": app,
            "seed": int(provenance["seed"]),
            "demand": provenance["demand"],
            "trace_row": int(provenance["trace_row"]),
            "decision": int(bank["decision_number"]),
            "split": split,
            "path": path.relative_to(ROOT).as_posix(),
            "bank_sha256": canonical_hash(bank),
            "decision_time_s": float(obs["time"]),
            "cluster_busy_replicas": busy,
            "n_candidates": len(bank["candidates"]),
            "candidate_ids": [int(c["id"]) for c in bank["candidates"]],
        }
        if app == "660.map-reduce":
            f7 = bank["candidates"][0]["layout"]
            candidate_meta = []
            for candidate in bank["candidates"]:
                layout = candidate["layout"]  # [node][function]
                sh_counts = [int(layout[n][SHUFFLE_FUNCTION]) for n in range(len(hosts))]
                host_counts = Counter()
                for node, count in enumerate(sh_counts):
                    host_counts[int(hosts[node])] += count
                count_match = all(
                    sum(int(layout[n][f]) for n in range(len(hosts))) ==
                    sum(int(f7[n][f]) for n in range(len(hosts)))
                    for f in range(len(layout[0]))
                )
                moves = sum(abs(int(layout[n][f]) - int(f7[n][f]))
                            for n in range(len(hosts))
                            for f in range(len(layout[0]))) // 2
                candidate_meta.append({
                    "id": int(candidate["id"]),
                    "sources": candidate.get("sources", []),
                    "layout_sha256": canonical_hash(layout),
                    "shuffle_host_counts": {str(k): int(v)
                                            for k, v in sorted(host_counts.items()) if v},
                    "all_shuffle_replicas_one_host": bool(sum(sh_counts) > 0 and
                                                              sum(v > 0 for v in host_counts.values()) == 1),
                    "count_matched_to_f7": count_match,
                    "moves_from_f7_target": int(moves),
                })
            alternatives = [c for c in candidate_meta
                            if c["id"] != 0 and c["count_matched_to_f7"] and
                            c["all_shuffle_replicas_one_host"] and
                            c["moves_from_f7_target"] > 0]
            selected = min(alternatives,
                           key=lambda c: (c["moves_from_f7_target"], c["id"]),
                           default=None)
            record["candidate_features"] = candidate_meta
            record["selected_concentrated_candidate_id"] = (
                selected["id"] if selected is not None else None)
            record["rule_applies"] = bool(busy >= BUSY_THRESHOLD and selected is not None)
        else:
            record["rule_applies"] = None  # Guard is specifically MapReduce shuffle.
        records.append(record)
    return records


def freeze():
    registration = read_json(REG_PATH)
    code_hash = sha256_file(Path(__file__))
    if registration.get("analysis_code_sha256") != code_hash:
        raise ValueError("Analysis script hash differs from the frozen registration")
    signal_data = read_json(SIGNALS_PATH)
    cases = signal_data["cases"]
    material = [c for c in cases if c.get("outcome") in ("win", "harm")]
    generating_rows = sorted({int(c["source_row"]) for c in material})
    if (len(material) != 15 or Counter(c["outcome"] for c in material) !=
            Counter({"win": 7, "harm": 8}) or len(generating_rows) != 13):
        raise ValueError("Retrospective generator set no longer matches the stated 7/8, 13-row provenance")

    training = bank_states("training")
    validation = bank_states("validation")
    all_records = training + validation
    train_rows = {r["trace_row"] for r in training}
    validation_rows = {r["trace_row"] for r in validation}
    if train_rows & validation_rows:
        raise ValueError("Training and validation source rows overlap")
    if not set(generating_rows) <= train_rows:
        raise ValueError("A hypothesis-generating row is not in the training split")
    test_rows = sorted((train_rows | validation_rows) - set(generating_rows))
    heldout = [r for r in all_records if r["trace_row"] in test_rows]

    counts = {}
    for app in APPS:
        app_all = [r for r in all_records if r["app"] == app]
        app_train = [r for r in training if r["app"] == app]
        app_val = [r for r in validation if r["app"] == app]
        app_test = [r for r in heldout if r["app"] == app]
        counts[app] = {
            "total_saved_decision_states": len(app_all),
            "training_states": len(app_train),
            "validation_states": len(app_val),
            "heldout_non_generator_states": len(app_test),
            "heldout_source_rows": len({r["trace_row"] for r in app_test}),
            "candidate_count_distribution": {
                str(k): v for k, v in sorted(Counter(r["n_candidates"] for r in app_all).items())
            },
            "total_saved_candidate_records": sum(r["n_candidates"] for r in app_all),
        }
    mr_heldout = [r for r in heldout if r["app"] == "660.map-reduce"]
    if len(mr_heldout) < 30:
        underpowered = True
    else:
        underpowered = False

    # Confirm the pair-derived threshold against the original decision snapshots.
    pair_busy = {}
    for seed, expected in ((12119, 51), (12133, 6)):
        path = BASE / "training" / f"660.map-reduce.s{seed}.d1.json"
        document = read_json(path)
        bank = document["bank"]
        busy = sum(1 for node in bank["observation"]["containers"] for inst in node
                   if int(inst[1]) == BUSY_STATE)
        if busy != expected:
            raise ValueError(f"Pair busy count changed for seed {seed}: {busy} != {expected}")
        pair_busy[str(seed)] = busy

    freeze_data = {
        "schema": 1,
        "prepared_on": registration["prepared_on"],
        "registration_sha256": sha256_file(REG_PATH),
        "analysis_code_sha256": code_hash,
        "generator_signal_sha256": sha256_file(SIGNALS_PATH),
        "generating_cases": [{"app": "660.map-reduce", "seed": int(c["seed"]),
                              "decision": int(c["decision"]),
                              "source_row": int(c["source_row"]),
                              "outcome_category": c["outcome"]} for c in material],
        "generating_source_rows": generating_rows,
        "training_source_rows": sorted(train_rows),
        "validation_source_rows": sorted(validation_rows),
        "heldout_source_rows": test_rows,
        "source_row_overlap_training_validation": sorted(train_rows & validation_rows),
        "bank_inventory_by_workload": counts,
        "pair_busy_count_check": pair_busy,
        "all_heldout_states": heldout,
        "heldout_mapreduce_under_30_states": underpowered,
        "outcomes_opened": False,
    }
    FREEZE_PATH.write_text(json.dumps(freeze_data, indent=2, sort_keys=True) + "\n")
    print(json.dumps({
        "freeze": FREEZE_PATH.relative_to(ROOT).as_posix(),
        "registration_sha256": freeze_data["registration_sha256"],
        "analysis_code_sha256": code_hash,
        "generating_rows": generating_rows,
        "heldout_rows": test_rows,
        "inventory": counts,
        "heldout_mr_states": len(mr_heldout),
        "heldout_mr_rule_applications_from_inputs_only": sum(bool(r["rule_applies"]) for r in mr_heldout),
        "outcomes_opened": False,
    }, indent=2))


def category(delta_pct: float) -> str:
    if delta_pct <= -2.0:
        return "win"
    if delta_pct >= 2.0:
        return "harm"
    return "neutral"


def ratios(records, row_multiplicity=None):
    row_multiplicity = row_multiplicity or Counter()
    def weight(r):
        return row_multiplicity.get(r["trace_row"], 1)
    applied_n = sum(weight(r) for r in records if r["rule_applies"])
    applied_wins = sum(weight(r) for r in records if r["rule_applies"] and r["selected_category"] == "win")
    applied_harms = sum(weight(r) for r in records if r["rule_applies"] and r["selected_category"] == "harm")
    win_opps = sum(weight(r) for r in records if r["win_opportunity"])
    win_captured = sum(weight(r) for r in records if r["win_opportunity"] and
                       r["rule_applies"] and r["selected_category"] == "win")
    harm_opps = sum(weight(r) for r in records if r["harm_opportunity"])
    harm_exposed = sum(weight(r) for r in records if r["harm_opportunity"] and
                       r["rule_applies"] and r["selected_category"] == "harm")
    return {
        "n_heldout_states": sum(weight(r) for r in records),
        "n_applied": applied_n,
        "n_win_opportunity_states": win_opps,
        "n_harm_opportunity_states": harm_opps,
        "precision": applied_wins / applied_n if applied_n else None,
        "win_recall": win_captured / win_opps if win_opps else None,
        "harm_rate_applied": applied_harms / applied_n if applied_n else None,
        "harm_exposure_rate": harm_exposed / harm_opps if harm_opps else None,
        "recall_minus_harm_exposure": (
            win_captured / win_opps - harm_exposed / harm_opps
            if win_opps and harm_opps else None),
        "n_applied_wins": applied_wins,
        "n_applied_harms": applied_harms,
        "n_win_opportunities_captured": win_captured,
        "n_harm_opportunities_exposed": harm_exposed,
    }


def cluster_bootstrap(records):
    groups = sorted({r["trace_row"] for r in records})
    by_row = {g: [r for r in records if r["trace_row"] == g] for g in groups}
    rng = random.Random(BOOTSTRAP_SEED)
    vals = {k: [] for k in ("precision", "win_recall", "harm_rate_applied",
                            "harm_exposure_rate", "recall_minus_harm_exposure")}
    valid = 0
    for _ in range(BOOTSTRAP_REPS):
        sampled = rng.choices(groups, k=len(groups))
        mult = Counter(sampled)
        stats = ratios(records, mult)
        for key in vals:
            if stats[key] is not None and math.isfinite(stats[key]):
                vals[key].append(float(stats[key]))
        if stats["recall_minus_harm_exposure"] is not None:
            valid += 1
    def percentile(values, q):
        ordered = sorted(values)
        if not ordered:
            return None
        position = (len(ordered) - 1) * q
        lo = int(math.floor(position))
        hi = int(math.ceil(position))
        fraction = position - lo
        return float(ordered[lo] * (1.0 - fraction) + ordered[hi] * fraction)

    result = {k: {"valid_replicates": len(v),
                  "ci95": [percentile(v, .025), percentile(v, .975)] if v else None}
              for k, v in vals.items()}
    result["row_groups"] = len(groups)
    result["bootstrap_replicates"] = BOOTSTRAP_REPS
    result["seed"] = BOOTSTRAP_SEED
    result["valid_risk_difference_replicates"] = valid
    return result


def evaluate():
    registration = read_json(REG_PATH)
    freeze_data = read_json(FREEZE_PATH)
    amendment = read_json(AMENDMENT_PATH)
    if freeze_data["registration_sha256"] != sha256_file(REG_PATH):
        raise ValueError("Registration changed after freeze")
    chain = amendment.get("amendment_chain", [])
    if not chain or chain[0]["prior_sha256"] != freeze_data["analysis_code_sha256"]:
        raise ValueError("Analysis amendment chain does not start from the frozen code")
    for previous, following in zip(chain, chain[1:]):
        if previous["amended_sha256"] != following["prior_sha256"]:
            raise ValueError("Analysis amendment chain is discontinuous")
    if chain[-1]["amended_sha256"] != sha256_file(Path(__file__)):
        raise ValueError("Analysis amendment hash mismatch")
    if freeze_data["generator_signal_sha256"] != sha256_file(SIGNALS_PATH):
        raise ValueError("Hypothesis-generating artifact changed after freeze")

    evaluated = []
    missing = []
    for frozen in freeze_data["all_heldout_states"]:
        if frozen["app"] != "660.map-reduce":
            continue
        data = read_json(ROOT / frozen["path"])
        bank = data["bank"]
        if canonical_hash(bank) != frozen["bank_sha256"]:
            raise ValueError(f"Saved bank changed after freeze: {frozen['path']}")
        candidates = {int(c["id"]): c for c in bank["candidates"]}
        outcomes = {int(o["candidate_id"]): o for o in data.get("outcomes", [])}
        if set(outcomes) != set(candidates):
            missing.append({"path": frozen["path"],
                            "missing_candidate_ids": sorted(set(candidates) - set(outcomes)),
                            "extra_candidate_ids": sorted(set(outcomes) - set(candidates))})
            continue
        if not all(bool(o.get("eligible_for_training")) for o in outcomes.values()):
            raise ValueError(f"Incomplete paired candidate outcome in {frozen['path']}")
        cohorts = {o.get("completed_ids_sha256") for o in outcomes.values()}
        if len(cohorts) != 1 or None in cohorts:
            raise ValueError(f"Candidate completed-request cohorts differ in {frozen['path']}")
        applied_counts = {tuple(o.get("applied_counts", [])) for o in outcomes.values()}
        if len(applied_counts) != 1 or not next(iter(applied_counts)):
            raise ValueError(f"Candidate count parity failed in {frozen['path']}")
        base = outcomes[0]["metrics"]["p99_makespan"]
        if not isinstance(base, (int, float)) or not math.isfinite(base) or base <= 0:
            raise ValueError(f"Invalid F7 P99 in {frozen['path']}")
        deltas = {}
        for cid, outcome in outcomes.items():
            p99 = outcome["metrics"]["p99_makespan"]
            if not isinstance(p99, (int, float)) or not math.isfinite(p99):
                raise ValueError(f"Invalid P99 for candidate {cid} in {frozen['path']}")
            deltas[cid] = 100.0 * (float(p99) / float(base) - 1.0)
        concentrated = [c for c in frozen["candidate_features"]
                        if c["id"] != 0 and c["count_matched_to_f7"] and
                        c["all_shuffle_replicas_one_host"] and c["moves_from_f7_target"] > 0]
        win_opportunity = any(deltas[c["id"]] <= -2.0 for c in concentrated)
        harm_opportunity = any(deltas[c["id"]] >= 2.0 for c in concentrated)
        selected = frozen["selected_concentrated_candidate_id"] if frozen["rule_applies"] else 0
        delta = deltas[selected]
        evaluated.append({
            "app": frozen["app"], "seed": frozen["seed"], "demand": frozen["demand"],
            "trace_row": frozen["trace_row"], "decision": frozen["decision"],
            "decision_time_s": frozen["decision_time_s"],
            "busy_replicas": frozen["cluster_busy_replicas"],
            "concentrated_candidate_ids": [c["id"] for c in concentrated],
            "selected_candidate_id": selected,
            "rule_applies": bool(frozen["rule_applies"]),
            "selected_delta_p99_pct": delta,
            "selected_category": category(delta),
            "win_opportunity": bool(win_opportunity),
            "harm_opportunity": bool(harm_opportunity),
            "f7_p99_s": float(base),
            "selected_p99_s": float(outcomes[selected]["metrics"]["p99_makespan"]),
            "arrival_hash": bank.get("arrival_hash"),
            "completed_ids_sha256": next(iter(cohorts)),
            "applied_counts": list(next(iter(applied_counts))),
        })
    if missing:
        # Do not silently run missing branches. The user explicitly requested
        # a cost report before any new replay.
        saved_cpu = []
        for frozen in freeze_data["all_heldout_states"]:
            if frozen["app"] != "660.map-reduce":
                continue
            data = read_json(ROOT / frozen["path"])
            saved_cpu.extend(float(o["cpu_s"]) for o in data.get("outcomes", [])
                             if isinstance(o.get("cpu_s"), (int, float)) and
                             math.isfinite(o["cpu_s"]))
        estimate = sorted(saved_cpu)[len(saved_cpu)//2] if saved_cpu else None
        blocked = {"status": "blocked_missing_saved_outcomes", "missing": missing,
                   "median_historical_branch_cpu_s": estimate,
                   "estimated_additional_cpu_s": (estimate * sum(len(m["missing_candidate_ids"])
                                                                  for m in missing)
                                                    if estimate is not None else None),
                   "new_replays_started": 0}
        RESULT_PATH.write_text(json.dumps(blocked, indent=2) + "\n")
        print(json.dumps(blocked, indent=2))
        return

    stats = ratios(evaluated)
    bootstrap = cluster_bootstrap(evaluated)
    diff_ci = bootstrap["recall_minus_harm_exposure"]["ci95"]
    lower_exceeds_chance = bool(diff_ci and diff_ci[0] > 0.0)
    pass_gate = bool(stats["win_recall"] is not None and stats["win_recall"] >= .70 and
                     stats["harm_exposure_rate"] is not None and stats["harm_exposure_rate"] <= .25 and
                     lower_exceeds_chance)
    directional = bool(stats["recall_minus_harm_exposure"] is not None and
                        stats["recall_minus_harm_exposure"] > 0)
    decision = "PASS" if pass_gate else ("NEAR-BOUNDARY" if directional else "FAIL")
    row_folds = []
    for row in sorted({r["trace_row"] for r in evaluated}):
        fold = [r for r in evaluated if r["trace_row"] == row]
        row_folds.append({"source_row": row, "n_states": len(fold), **ratios(fold)})
    summary = {
        "schema": 1,
        "status": "complete_saved_bank_evaluation",
        "decision": decision,
        "rule": registration["frozen_rule"],
        "bank_inventory_by_workload": freeze_data["bank_inventory_by_workload"],
        "generator_case_count": len(freeze_data["generating_cases"]),
        "generator_source_row_count": len(freeze_data["generating_source_rows"]),
        "heldout_source_rows": freeze_data["heldout_source_rows"],
        "heldout_mapreduce_states": len(evaluated),
        "independent_source_rows": len({r["trace_row"] for r in evaluated}),
        "heldout_mapreduce_under_30_states": len(evaluated) < 30,
        "metrics": stats,
        "bootstrap": bootstrap,
        "chance_definition": "risk difference = win-opportunity recall minus harmful-opportunity exposure; chance is zero; CI must have lower bound > 0",
        "gate": {"required_win_recall": .70, "maximum_harm_exposure_rate": .25,
                 "ci_lower_bound_must_exceed_zero": True,
                 "passed": pass_gate},
        "grouped_source_row_folds": row_folds,
        "per_state": evaluated,
        "analysis_code_sha256": sha256_file(Path(__file__)),
        "freeze_sha256": sha256_file(FREEZE_PATH),
        "registration_sha256": sha256_file(REG_PATH),
        "new_simulator_replays": 0,
        "model_training": 0,
    }
    RESULT_PATH.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    fields = list(evaluated[0]) if evaluated else []
    with STATE_CSV.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(evaluated)
    print(json.dumps({"status": summary["status"], "decision": decision,
                      "heldout_mapreduce_states": len(evaluated),
                      "independent_source_rows": summary["independent_source_rows"],
                      "rule_metrics": stats, "bootstrap": bootstrap,
                      "outputs": [RESULT_PATH.relative_to(ROOT).as_posix(),
                                  STATE_CSV.relative_to(ROOT).as_posix()]}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("freeze", "evaluate"))
    args = parser.parse_args()
    if args.mode == "freeze":
        freeze()
    else:
        evaluate()


if __name__ == "__main__":
    main()
