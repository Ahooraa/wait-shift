"""Bounded full-simulator search probe on consumed F7-only MapReduce states.

Each candidate is a feasible, count-preserving layout evaluated from the same
captured simulator prefix. No evaluation-split data or model fitting is used.
"""
import concurrent.futures
import hashlib
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import host1_outcome_labels as old
from testbed.diag.outcome_window_replay import OUT

DEST = OUT / "search-probe"
SELECTION = ((12104, 12, "low"), (12111, 4, "low"),
             (12101, 4, "medium"), (12108, 4, "medium"),
             (12102, 4, "high"))
REPLAYS_PER_ARM = 12
MAX_PROPOSALS_PER_LAYOUT = 100


def load_state(seed, decision, demand):
    path = OUT / "training" / f"660.map-reduce.s{seed}.d{decision}.json"
    data = json.loads(path.read_text())
    bank = data["bank"]
    if bank["provenance"]["demand"] != demand or len(bank["candidates"]) != 1:
        raise ValueError(f"Selection is not a saved F7-only training state: {path.name}")
    if bank["provenance"]["split"] != "training":
        raise ValueError("Probe may use training states only")
    f7 = data["outcomes"][0]
    return bank, f7


def validate_candidate(layout, target, current, weights, capacity):
    layout = np.asarray(layout, dtype=int)
    target, weights, capacity = np.asarray(target), np.asarray(weights), np.asarray(capacity)
    if (layout < 0).any() or not np.array_equal(layout.sum(axis=0), target.sum(axis=0)):
        raise ValueError("Search candidate changed replica counts or made a negative count")
    if (layout @ weights > capacity + 1e-8).any() or (layout.sum(axis=0) < 1).any():
        raise ValueError("Search candidate violates capacity or function coverage")


def feasible_reallocation(base, target, weights, capacity, rng, block=None):
    """Random linear MILP proposal; block limits changes to selected nodes."""
    base = np.asarray(base, dtype=int)
    target = np.asarray(target, dtype=int)
    weights, capacity = np.asarray(weights, dtype=float), np.asarray(capacity, dtype=float)
    n, f = target.shape
    width = n * f
    counts = target.sum(axis=0)
    rows, lbs, ubs = [], [], []

    def add(row, lo, hi):
        rows.append(row)
        lbs.append(lo)
        ubs.append(hi)

    for fn in range(f):
        row = np.zeros(width)
        row[np.arange(n) * f + fn] = 1.
        add(row, counts[fn], counts[fn])
    for node in range(n):
        row = np.zeros(width)
        row[node * f:(node + 1) * f] = weights
        add(row, -np.inf, capacity[node])

    allowed = set(range(n)) if block is None else set(map(int, block))
    if block is not None:
        for fn in range(f):
            row = np.zeros(width)
            row[np.asarray(block) * f + fn] = 1.
            value = int(base[np.asarray(block), fn].sum())
            add(row, value, value)

    lower = np.zeros(width)
    upper = np.tile(counts, n).astype(float)
    for node in range(n):
        if node not in allowed:
            lower[node * f:(node + 1) * f] = base[node]
            upper[node * f:(node + 1) * f] = base[node]
    objective = rng.normal(size=width)
    matrix = np.asarray(rows)
    lb, ub = np.asarray(lbs), np.asarray(ubs)
    result = milp(objective, integrality=np.ones(width), bounds=Bounds(lower, upper),
                  constraints=LinearConstraint(matrix, lb, ub),
                  options={"presolve": False, "time_limit": 3., "node_limit": 2048,
                           "mip_rel_gap": 0.})
    if result.status != 0 or result.x is None:
        return None, {"status": int(result.status), "message": result.message}
    raw = np.asarray(result.x, dtype=float)
    activity = matrix @ raw
    if (not np.isfinite(raw).all() or (raw < lower - 1e-7).any()
            or (raw > upper + 1e-7).any()
            or (activity < lb - 1e-7).any() or (activity > ub + 1e-7).any()
            or np.max(np.abs(raw - np.rint(raw))) > 1e-6):
        raise ValueError("Search MILP returned a solution failing independent feasibility checks")
    layout = np.rint(raw).astype(int).reshape(n, f)
    validate_candidate(layout, target, base, weights, capacity)
    return layout, {"status": 0, "message": result.message,
                    "nodes_in_block": None if block is None else sorted(allowed)}


def proposal(base, target, weights, capacity, rng, seen, global_start=False):
    n = len(base)
    for attempt in range(MAX_PROPOSALS_PER_LAYOUT):
        if global_start:
            block = None
        else:
            k = int(rng.integers(2, min(5, n) + 1))
            block = rng.choice(n, size=k, replace=False)
        candidate, info = feasible_reallocation(base, target, weights, capacity, rng, block)
        if candidate is None or np.array_equal(candidate, base):
            continue
        key = candidate.tobytes()
        if key in seen:
            continue
        return candidate, info, attempt + 1
    return None, {"status": "diversity_exhausted"}, MAX_PROPOSALS_PER_LAYOUT


def run_candidate(seed, demand, bank, layout, candidate_id):
    original = old.make_scenario
    # Keep only trace-window fields consumed by make_scenario, not derived metrics.
    window = {k: bank["provenance"][k] for k in
              ("trace_row", "trace_offset_min", "trace_span", "seed", "demand")}

    def scenario(app, actual_seed, actual_demand, **kwargs):
        return original(app, actual_seed, actual_demand, trace_window=window)

    def validator(candidate, target, current, weights, capacity):
        validate_candidate(candidate, target, current, weights, capacity)

    cand = {"id": candidate_id, "layout": np.asarray(layout, dtype=int).tolist()}
    with patch.object(old, "make_scenario", scenario):
        result = old.simulate_candidate("660.map-reduce", seed, demand, bank, cand,
                                        layout_validator=validator)
    if not result["eligible_for_training"]:
        raise ValueError("Search replay did not complete the full workflow cohort")
    result.pop("request_makespans_s", None)
    result["arrival_hash"] = bank["arrival_hash"]
    return result


def anneal_arm(seed, decision, demand, arm):
    output_path = DEST / f"660.map-reduce.s{seed}.d{decision}.{arm}.json"
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite consumed search result: {output_path}")
    bank, f7 = load_state(seed, decision, demand)
    target = np.asarray(bank["target"], dtype=int)
    current = np.asarray(bank["current"], dtype=int)
    weights = np.asarray(bank["provenance"]["weights"], dtype=float)
    capacity = np.asarray(bank["observation"]["capacity"], dtype=float)
    validate_candidate(target, target, current, weights, capacity)
    baseline = float(f7["metrics"]["p99_makespan"])
    rng = np.random.default_rng(20261212 + seed * 31 + decision * 7 + (0 if arm == "f7_start" else 1))
    seen = {target.tobytes()}
    records = []
    total_started = time.perf_counter()
    temp0 = max(.05 * baseline, 1e-6)
    anneal = {"temperature_initial_s": temp0, "cooling_factor": .8,
              "reheat_after_nonbest": 3, "reheat_temperature_fraction": .5}

    def evaluate(layout, tag, info):
        idx = len(records)
        cpu_started = time.process_time()
        outcome = run_candidate(seed, demand, bank, layout, 1000 + idx)
        cpu_s = time.process_time() - cpu_started
        p99 = float(outcome["metrics"]["p99_makespan"])
        at_decision = [x for x in outcome["relayout_history"]
                       if abs(float(x["time"]) - float(bank["observation"]["time"])) < 1e-8]
        if len(at_decision) != 1:
            raise ValueError("Replay did not record exactly one application at the sampled re-layout")
        moved_from_target = int(np.abs(layout - target).sum() // 2)
        moved_from_current = int(np.maximum(layout - current, 0).sum())
        records.append({"candidate_id": 1000 + idx, "source": tag, "p99_s": p99,
                        "delta_vs_f7_s": p99 - baseline,
                        "delta_vs_f7_pct": 100 * (p99 / baseline - 1),
                        "different_replicas_vs_f7": moved_from_target,
                        "fraction_replicas_reassigned_vs_f7": moved_from_target / max(1, int(target.sum())),
                        "reconfiguration_additions_from_current": moved_from_current,
                        "application_at_sampled_relayout": at_decision[0],
                        "layout": np.asarray(layout, dtype=int).tolist(),
                        "solver": info, "event_hash": outcome["metrics"]["event_hash"],
                        "arrival_hash": outcome.get("arrival_hash"),
                        "cpu_s": cpu_s,
                        "completed": outcome["metrics"]["n_completed"],
                        "reference_cohort_completed": f7["metrics"]["n_completed"]})
        seen.add(np.asarray(layout, dtype=int).tobytes())
        return p99

    if arm == "f7_start":
        chain_layout, chain_score = target.copy(), baseline
        best_layout, best_score = target.copy(), baseline
        temperature = temp0
        stale = 0
        for step in range(REPLAYS_PER_ARM):
            cand, info, attempts = proposal(chain_layout, target, weights, capacity, rng, seen)
            if cand is None:
                break
            score = evaluate(cand, "block_from_f7_chain", {**info, "proposal_attempts": attempts})
            delta = score - chain_score
            accept = delta <= 0 or rng.random() < np.exp(-delta / max(temperature, 1e-9))
            if accept:
                chain_layout, chain_score = cand, score
            if score < best_score:
                best_layout, best_score, stale = cand.copy(), score, 0
            else:
                stale += 1
            temperature *= .8
            if stale >= 3:
                temperature = max(temperature, .5 * temp0)
                stale = 0
            records[-1].update(step=step + 1, chain_accepted=bool(accept),
                               chain_score_after=chain_score, temperature_after_s=temperature)
    else:
        chains = []
        for chain_id in range(2):
            start, info, attempts = proposal(target, target, weights, capacity, rng, seen,
                                             global_start=True)
            if start is None:
                break
            score = evaluate(start, f"random_feasible_start_{chain_id + 1}",
                             {**info, "proposal_attempts": attempts})
            chains.append([start, score, start.copy(), score, temp0, 0])
        if len(chains) == 2:
            for chain_id, chain in enumerate(chains):
                for step in range(5):
                    cand, info, attempts = proposal(chain[0], target, weights, capacity, rng, seen)
                    if cand is None:
                        break
                    score = evaluate(cand, f"block_from_random_chain_{chain_id + 1}",
                                     {**info, "proposal_attempts": attempts})
                    delta = score - chain[1]
                    accept = delta <= 0 or rng.random() < np.exp(-delta / max(chain[4], 1e-9))
                    if accept:
                        chain[0], chain[1] = cand, score
                    if score < chain[3]:
                        chain[2], chain[3], chain[5] = cand.copy(), score, 0
                    else:
                        chain[5] += 1
                    chain[4] *= .8
                    if chain[5] >= 3:
                        chain[4] = max(chain[4], .5 * temp0)
                        chain[5] = 0
                    records[-1].update(step=step + 1, chain=chain_id + 1,
                                       chain_accepted=bool(accept), chain_score_after=chain[1],
                                       temperature_after_s=chain[4])

    result = {"schema": 1, "workload": "660.map-reduce", "seed": seed,
              "demand": demand, "decision": decision,
              "decision_time_s": bank["observation"]["time"], "arm": arm,
              "f7_p99_s": baseline, "replay_budget": REPLAYS_PER_ARM,
              "replays_used": len(records), "best_p99_s": min([baseline] + [r["p99_s"] for r in records]),
              "best_delta_vs_f7_pct": 100 * (min([baseline] + [r["p99_s"] for r in records]) / baseline - 1),
              "distinct_layouts_evaluated": len(records), "annealing": anneal,
              "wall_s": time.perf_counter() - total_started, "candidates": records}
    DEST.mkdir(parents=True, exist_ok=True)
    path = output_path
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, indent=2, allow_nan=False))
    tmp.replace(path)
    return {"seed": seed, "decision": decision, "demand": demand, "arm": arm,
            "used": len(records), "best_delta_pct": result["best_delta_vs_f7_pct"],
            "wall_s": result["wall_s"], "file": str(path)}


def main():
    freeze_path = DEST / "freeze.json"
    if not freeze_path.exists():
        raise ValueError("Write and freeze the probe manifest before running")
    freeze = json.loads(freeze_path.read_text())
    frozen_selection = tuple((int(x[0]), int(x[1]), str(x[2])) for x in freeze["selection"])
    if frozen_selection != SELECTION:
        raise ValueError("Frozen state selection differs from the runner")
    for name, digest in freeze["code_hashes"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen search input changed: {name}")
    for name, digest in freeze["data_hashes"].items():
        if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen search data changed: {name}")
    for seed, decision, demand in SELECTION:
        load_state(seed, decision, demand)
    jobs = [(s, d, l, arm) for s, d, l in SELECTION
            for arm in ("f7_start", "random_starts")]
    results = []
    with concurrent.futures.ProcessPoolExecutor(max_workers=5) as pool:
        futures = {pool.submit(anneal_arm, *job): job for job in jobs}
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            results.append(result)
            print(json.dumps(result), flush=True)
    (DEST / "probe-results.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
