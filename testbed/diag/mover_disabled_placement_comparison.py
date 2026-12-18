"""Bounded mover-disabled continuation comparison on saved placement banks.

The saved F7 prefix is replayed unchanged through one selected placement
callback. At that callback, the saved F7 proposal or its best saved alternative
is applied, then the periodic request mover is disabled in both continuations.
This preserves the exact captured decision state while isolating the mover's
post-decision contribution. Re-layouts, late binding, and lifecycle continue.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import date
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
SOURCE = ROOT / "results/host-network/outcome-window-study/validation"
OUT = ROOT / "results/host-network/outcome-window-study/mover-disabled-diagnostic"
FREEZE = ROOT / "output/data-analysis/mover-disabled-diagnostic-freeze.json"
APPS = ("660.map-reduce", "680.excamera")
N_PER_APP = 5
EPS_GAIN_S = 1e-6
FROZEN_CODE = (
    ROOT / "testbed/diag/host1_outcome_labels.py",
    ROOT / "testbed/frozen_live.py",
    ROOT / "output/data-analysis/frozen2.py",
    ROOT / "dfps/o3s.py",
    ROOT / "dfps/sim.py",
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                 allow_nan=False).encode()).hexdigest()


def read_eligible(app: str):
    rows = []
    for path in SOURCE.glob(f"{app}.s*.d*.json"):
        data = json.loads(path.read_text())
        bank = data["bank"]
        prov = bank["provenance"]
        if prov.get("app") != app or prov.get("split") != "validation":
            continue
        outcomes = [x for x in data["outcomes"]
                    if x.get("eligible_for_training")
                    and x.get("metrics", {}).get("p99_makespan") is not None]
        f7s = [x for x in outcomes if int(x["candidate_id"]) == 0]
        alts = [x for x in outcomes if int(x["candidate_id"]) != 0]
        if len(f7s) != 1 or not alts:
            continue
        f7 = f7s[0]
        best = min(alts, key=lambda x: (float(x["metrics"]["p99_makespan"]),
                                        int(x["candidate_id"])))
        cand = next(x for x in bank["candidates"]
                    if int(x["id"]) == int(best["candidate_id"]))
        f7cand = next(x for x in bank["candidates"] if int(x["id"]) == 0)
        target = np.asarray(bank["target"], dtype=int)
        current = np.asarray(bank["current"], dtype=int)
        layout = np.asarray(cand["layout"], dtype=int)
        weights = np.asarray(prov["weights"], dtype=float)
        capacity = np.asarray(bank["observation"]["capacity"], dtype=float)
        if (layout.shape != target.shape or (layout < 0).any()
                or not np.array_equal(layout.sum(axis=0), target.sum(axis=0))
                or (layout @ weights > capacity + 1e-8).any()
                or (layout.sum(axis=0) < 1).any()):
            raise ValueError(f"Saved alternative is infeasible in {path.name}")
        if np.array_equal(layout, np.asarray(f7cand["layout"], dtype=int)):
            raise ValueError(f"Non-F7 candidate duplicates F7 layout in {path.name}")
        rows.append({
            "path": path,
            "data": data,
            "f7": f7,
            "best": best,
            "candidate": cand,
            "sort_key": (int(prov["trace_row"]), int(prov["trace_offset_min"]),
                         int(prov["seed"]), int(bank["decision_number"])),
        })
    rows.sort(key=lambda x: x["sort_key"])
    return rows


def centered_indices(n: int, k: int) -> list[int]:
    if n < k:
        raise ValueError(f"Need {k} eligible states, found {n}")
    return [int((j + 0.5) * n / k) for j in range(k)]


def make_freeze() -> dict:
    selected = []
    inventory = {}
    for app in APPS:
        rows = read_eligible(app)
        inventory[app] = len(rows)
        for pos in centered_indices(len(rows), N_PER_APP):
            row = rows[pos]
            path, data, bank = row["path"], row["data"], row["data"]["bank"]
            p99_f7_on = float(row["f7"]["metrics"]["p99_makespan"])
            p99_alt_on = float(row["best"]["metrics"]["p99_makespan"])
            selected.append({
                "app": app,
                "seed": int(bank["provenance"]["seed"]),
                "demand": bank["provenance"]["demand"],
                "decision_number": int(bank["decision_number"]),
                "decision_time_s": float(bank["observation"]["time"]),
                "state_id": f"{app}.s{bank['provenance']['seed']}.d{bank['decision_number']}",
                "sample_index_0based": int(pos),
                "eligible_bank_count_for_workload": len(rows),
                "source_file": str(path.relative_to(ROOT)),
                "source_sha256": sha256(path),
                "decision_hash": bank["decision_hash"],
                "arrival_hash": bank["arrival_hash"],
                "f7_candidate_id": 0,
                "alternative_candidate_id": int(row["best"]["candidate_id"]),
                "alternative_layout_sha256": hashlib.sha256(
                    np.asarray(row["candidate"]["layout"], dtype=np.int64).tobytes()).hexdigest(),
                "saved_mover_enabled_f7_p99_s": p99_f7_on,
                "saved_mover_enabled_alternative_p99_s": p99_alt_on,
                "saved_mover_enabled_advantage_s": p99_f7_on - p99_alt_on,
                "saved_candidate_count": len(bank["candidates"]),
                "trace_row": int(bank["provenance"]["trace_row"]),
                "trace_offset_min": int(bank["provenance"]["trace_offset_min"]),
            })
    return {
        "schema": 1,
        "frozen_date": date.today().isoformat(),
        "purpose": "Bounded mover-disabled continuation comparison; no training or new trace reservation.",
        "selection_rule": (
            "For each workload, include validation-split saved banks with a complete candidate-0 F7 outcome "
            "and at least one complete non-F7 outcome. Sort by (source trace row, source offset, seed, "
            "decision number). Select the five centered systematic indices floor((j+0.5)*N/5), j=0..4. "
            "Within each selected bank, choose the non-F7 candidate with lowest saved mover-enabled P99; "
            "ties break by candidate ID."
        ),
        "inventory_eligible_states": inventory,
        "selection_count_per_workload": N_PER_APP,
        "branch_design": (
            "Replay saved mover-enabled prefix through the selected callback to reproduce the exact saved state; "
            "apply either F7 candidate 0 or the frozen best saved alternative, then disable periodic request "
            "rebalance in both branches from that callback onward. Scheduled re-layout, late binding, forced "
            "requeues caused by layout changes, and lifecycle remain active."
        ),
        "outcome_definition": {
            "advantage_s": "P99(F7) - P99(alternative); positive means the alternative lowers P99.",
            "comparison_of_comparisons_s": "advantage_mover_off - saved_advantage_mover_on",
            "direction_epsilon_s": EPS_GAIN_S,
            "positive_direction": "advantage grows when the mover is disabled",
            "negative_direction": "advantage shrinks when the mover is disabled",
            "same_direction": "absolute comparison-of-comparisons <= epsilon",
        },
        "interpretation_rule": (
            "Mover interaction supported if advantage grows on at least 3/5 states in each workload. "
            "No-growth pattern if advantage grows on at most 2/5 states in each workload (thus is unchanged "
            "or shrinks on a majority in each); otherwise mixed. This is a bounded diagnostic, not a population claim."
        ),
        "cannot_establish": (
            "The mover-disabled comparison isolates one component after a matched saved decision state. It cannot "
            "establish predictability under remaining late-binding and subsequent re-layout interactions."
        ),
        "readiness_track": "Primary track remains the registered four-workload readiness forecast; unaffected by this diagnostic.",
        "implementation_sha256": {str(path.relative_to(ROOT)): sha256(path)
                                   for path in (Path(__file__).resolve(), *FROZEN_CODE)},
        "states": selected,
    }


def load_freeze() -> tuple[dict, str]:
    freeze = json.loads(FREEZE.read_text())
    digest = canonical_sha(freeze)
    for relpath, expected in freeze["implementation_sha256"].items():
        if sha256(ROOT / relpath) != expected:
            raise ValueError(f"Frozen implementation changed: {relpath}")
    for state in freeze["states"]:
        path = ROOT / state["source_file"]
        if sha256(path) != state["source_sha256"]:
            raise ValueError(f"Frozen source changed: {path}")
    return freeze, digest


def _draw_recorder(sim):
    sampler = sim.exec_sampler
    if sampler is None or not hasattr(sampler, "for_run"):
        raise ValueError("Expected keyed task-duration sampler")
    original = sampler.for_run
    records = []

    def wrapped(function, request_id, task):
        duration = float(original(function, request_id, task))
        records.append((int(function), int(request_id), int(task), duration))
        return duration

    sampler.for_run = wrapped
    return records


def run_branch(state: dict, bank: dict, candidate: dict, branch: str,
               freeze_sha: str, output: Path) -> dict:
    if output.exists():
        cached = json.loads(output.read_text())
        if cached.get("freeze_sha256") != freeze_sha:
            raise ValueError(f"Existing branch belongs to another freeze: {output}")
        return cached

    from testbed.diag import host1_outcome_labels as old

    app, seed, demand = state["app"], int(state["seed"]), state["demand"]
    prov = bank["provenance"]
    window = {key: prov[key] for key in ("trace_row", "trace_offset_min", "trace_span", "seed", "demand")}
    original_scenario, original_init = old.make_scenario, old.init_sim
    branch_runtime = {}
    init_calls = []

    def scenario(actual_app, actual_seed, actual_demand, **kwargs):
        if (actual_app, int(actual_seed), actual_demand) != (app, seed, demand):
            raise ValueError("Replay scenario differs from the frozen source state")
        return original_scenario(actual_app, actual_seed, actual_demand, trace_window=window)

    def init(actual_app, actual_seed, actual_demand):
        sim, adj = original_init(actual_app, actual_seed, actual_demand)
        sim.record_requests = True
        draw_records = _draw_recorder(sim)
        branch_runtime.update(sim=sim, adj=adj, draw_records=draw_records,
                              callbacks=0, mover_enabled=True, mover_calls_before=0,
                              mover_calls_after=0, mover_moves_before=0,
                              disabled_at=None, moved_at_disable=None)
        branch_runtime["initial_layout_sha256"] = hashlib.sha256(
            np.asarray(sim.cnt.T, dtype=np.int64).tobytes()).hexdigest()
        init_calls.append((sim, adj))
        original_rebalance = adj.rebalance_step

        def guarded_rebalance(s, *args, **kwargs):
            if branch_runtime["mover_enabled"]:
                branch_runtime["mover_calls_before"] += 1
                before = int(s.n_moved)
                result = original_rebalance(s, *args, **kwargs)
                branch_runtime["mover_moves_before"] += int(s.n_moved) - before
                return result
            branch_runtime["mover_calls_after"] += 1
            return None

        adj.rebalance_step = guarded_rebalance
        original_candidates = adj.candidates

        def checked_candidates(s):
            result = original_candidates(s)
            branch_runtime["callbacks"] += 1
            if branch_runtime["callbacks"] == int(state["decision_number"]):
                prefix_hash = s._hash.hexdigest()
                if prefix_hash != bank["decision_hash"]:
                    raise ValueError("Saved decision prefix hash does not reproduce")
                branch_runtime["decision_hash"] = prefix_hash
                branch_runtime["disabled_at"] = float(s.now)
                branch_runtime["moved_at_disable"] = int(branch_runtime["mover_moves_before"])
                branch_runtime["mover_enabled"] = False
            return result

        adj.candidates = checked_candidates
        return sim, adj

    target_layout = np.asarray(candidate["layout"], dtype=int)

    def validator(layout, target, current, weights, capacity):
        layout = np.asarray(layout, dtype=int)
        target = np.asarray(target, dtype=int)
        if (layout.shape != target.shape or (layout < 0).any()
                or not np.array_equal(layout.sum(axis=0), target.sum(axis=0))
                or (layout @ np.asarray(weights) > np.asarray(capacity) + 1e-8).any()
                or (layout.sum(axis=0) < 1).any()):
            raise ValueError("Frozen candidate is infeasible at the matched callback")

    cand = {"id": int(candidate["id"]), "layout": target_layout.tolist()}
    started_wall, started_cpu = time.perf_counter(), time.process_time()
    with patch.object(old, "make_scenario", scenario), patch.object(old, "init_sim", init):
        result = old.simulate_candidate(app, seed, demand, bank, cand, layout_validator=validator)
    wall_s = time.perf_counter() - started_wall
    cpu_s = time.process_time() - started_cpu
    sim = branch_runtime["sim"]
    if not result["eligible_for_training"]:
        raise ValueError(f"Incomplete branch: {state['state_id']} {branch}")
    if branch_runtime["callbacks"] < int(state["decision_number"]):
        raise ValueError("Selected placement callback was not reached")
    if branch_runtime["disabled_at"] is None or not math.isclose(
            branch_runtime["disabled_at"], float(state["decision_time_s"]), abs_tol=1e-8):
        raise ValueError("Mover was not disabled at the frozen callback")
    # The simulator still invokes the periodic callback, but the wrapped
    # method must return without calling the original mover implementation.
    if branch_runtime["mover_enabled"]:
        raise ValueError("Periodic mover remained enabled after its frozen disable point")
    ids = sorted(int(row[0]) for row in sim.request_log)
    draw_records = branch_runtime["draw_records"]
    draw_records.sort(key=lambda x: (x[1], x[2], x[0]))
    draw_keys = [(x[0], x[1], x[2]) for x in draw_records]
    if len(set(draw_keys)) != len(draw_keys):
        raise ValueError("Duplicate keyed service draw in branch")
    payload = {
        "schema": 1,
        "freeze_sha256": freeze_sha,
        "state_id": state["state_id"],
        "branch": branch,
        "candidate_id": int(candidate["id"]),
        "candidate_layout_sha256": hashlib.sha256(target_layout.astype(np.int64).tobytes()).hexdigest(),
        "arrival_hash": old.digest_arrivals(sim),
        "initial_layout_sha256": branch_runtime["initial_layout_sha256"],
        "predecision_hash": branch_runtime["decision_hash"],
        "predecision_callback_time_s": branch_runtime["disabled_at"],
        "mover_calls_before_disable": int(branch_runtime["mover_calls_before"]),
        "mover_calls_suppressed_after_disable": int(branch_runtime["mover_calls_after"]),
        "periodic_mover_moves_before_disable": int(branch_runtime["moved_at_disable"]),
        "keyed_draw_count": len(draw_records),
        "keyed_draw_sha256": canonical_sha(draw_records),
        "completed_request_ids_sha256": canonical_sha(ids),
        "metrics": result["metrics"],
        "p99_mover_disabled_s": float(result["metrics"]["p99_makespan"]),
        "wall_s": wall_s,
        "cpu_s": cpu_s,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, sort_keys=True, allow_nan=False))
    tmp.replace(output)
    print(f"finished {state['state_id']} {branch}: P99={payload['p99_mover_disabled_s']:.6f}s "
          f"CPU={cpu_s:.2f}s wall={wall_s:.2f}s", flush=True)
    return payload


def run_all() -> dict:
    freeze, freeze_sha = load_freeze()
    OUT.mkdir(parents=True, exist_ok=True)
    total_wall, total_cpu = time.perf_counter(), time.process_time()
    pair_rows = []
    for state in freeze["states"]:
        source = ROOT / state["source_file"]
        data = json.loads(source.read_text())
        bank = data["bank"]
        if bank["decision_hash"] != state["decision_hash"] or bank["arrival_hash"] != state["arrival_hash"]:
            raise ValueError("Frozen bank identity changed")
        f7cand = next(c for c in bank["candidates"] if int(c["id"]) == 0)
        altcand = next(c for c in bank["candidates"]
                       if int(c["id"]) == int(state["alternative_candidate_id"]))
        state_dir = OUT / state["state_id"]
        f7 = run_branch(state, bank, f7cand, "f7_layout", freeze_sha,
                        state_dir / "f7.mover-off-after-fork.json")
        alt = run_branch(state, bank, altcand, "best_saved_alternative", freeze_sha,
                         state_dir / "alternative.mover-off-after-fork.json")
        comparable_keys = ("arrival_hash", "initial_layout_sha256", "predecision_hash",
                           "predecision_callback_time_s", "completed_request_ids_sha256",
                           "keyed_draw_count", "keyed_draw_sha256")
        for key in comparable_keys:
            if f7.get(key) != alt.get(key):
                raise ValueError(f"Matched branches differ for {state['state_id']}: {key}")
        gain_off = f7["p99_mover_disabled_s"] - alt["p99_mover_disabled_s"]
        gain_on = float(state["saved_mover_enabled_advantage_s"])
        change = gain_off - gain_on
        direction = ("grows" if change > EPS_GAIN_S else
                     "shrinks" if change < -EPS_GAIN_S else "same")
        pair = {
            "state_id": state["state_id"],
            "workload": state["app"],
            "seed": state["seed"],
            "demand": state["demand"],
            "decision_time_s": state["decision_time_s"],
            "alternative_candidate_id": state["alternative_candidate_id"],
            "saved_mover_enabled_f7_p99_s": state["saved_mover_enabled_f7_p99_s"],
            "saved_mover_enabled_alternative_p99_s": state["saved_mover_enabled_alternative_p99_s"],
            "advantage_mover_enabled_s": gain_on,
            "f7_p99_mover_disabled_s": f7["p99_mover_disabled_s"],
            "alternative_p99_mover_disabled_s": alt["p99_mover_disabled_s"],
            "advantage_mover_disabled_s": gain_off,
            "comparison_of_comparisons_s": change,
            "direction": direction,
            "f7_cpu_s": f7["cpu_s"], "alternative_cpu_s": alt["cpu_s"],
            "f7_wall_s": f7["wall_s"], "alternative_wall_s": alt["wall_s"],
            "matched_prefix_hash": f7["predecision_hash"],
            "keyed_draw_sha256": f7["keyed_draw_sha256"],
            "completed_request_ids_sha256": f7["completed_request_ids_sha256"],
        }
        pair_path = state_dir / "paired-summary.json"
        pair_path.write_text(json.dumps(pair, indent=2, sort_keys=True, allow_nan=False))
        pair_rows.append(pair)
    elapsed_wall = time.perf_counter() - total_wall
    elapsed_cpu = time.process_time() - total_cpu
    per_workload = {}
    for app in APPS:
        rows = [r for r in pair_rows if r["workload"] == app]
        grows = sum(r["direction"] == "grows" for r in rows)
        no_growth = sum(r["direction"] != "grows" for r in rows)
        per_workload[app] = {"n": len(rows), "gain_grows": grows,
                             "unchanged_or_shrinks": no_growth,
                             "median_comparison_of_comparisons_s": float(np.median(
                                 [r["comparison_of_comparisons_s"] for r in rows]))}
    if all(x["n"] == N_PER_APP and x["gain_grows"] >= 3 for x in per_workload.values()):
        interpretation = "mover_interaction_supported_in_both_workloads"
    elif all(x["n"] == N_PER_APP and x["gain_grows"] <= 2 for x in per_workload.values()):
        interpretation = "no_growth_pattern_in_both_workloads"
    else:
        interpretation = "mixed_across_workloads_or_states"
    report = {
        "schema": 1, "freeze_sha256": freeze_sha,
        "n_replays": 2 * len(pair_rows), "n_states": len(pair_rows),
        "wall_s": elapsed_wall, "cpu_s": elapsed_cpu,
        "per_workload": per_workload, "interpretation": interpretation,
        "states": pair_rows,
        "readiness_track_status": "primary; unchanged; implementation and full parity gate remain pending",
    }
    final = OUT / "summary.json"
    tmp = final.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    tmp.replace(final)
    print(f"SUMMARY: 20 branches; CPU={elapsed_cpu:.1f}s wall={elapsed_wall:.1f}s; {interpretation}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("freeze", "run"))
    args = parser.parse_args()
    if args.action == "freeze":
        if FREEZE.exists():
            raise FileExistsError(f"Refusing to overwrite frozen manifest: {FREEZE}")
        freeze = make_freeze()
        FREEZE.parent.mkdir(parents=True, exist_ok=True)
        FREEZE.write_text(json.dumps(freeze, indent=2, sort_keys=True, allow_nan=False) + "\n")
        print(json.dumps({"path": str(FREEZE.relative_to(ROOT)),
                          "sha256": sha256(FREEZE),
                          "inventory": freeze["inventory_eligible_states"],
                          "states": freeze["states"]}, indent=2))
    else:
        run_all()


if __name__ == "__main__":
    main()
