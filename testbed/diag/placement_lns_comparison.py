"""Matched, bounded block-SA versus destroy/repair-SA on consumed MapReduce states."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_name] = "1"

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import placement_search_probe as block
from testbed.diag import placement_near_boundary as near

OUT = block.OUT / "lns-block-comparison-v1"
ARMS = ("block", "lns")
BUDGET = 12
SEED = 20261216


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    near.atomic_json(path, value)


def destroy_repair(base, target, weights, capacity, obs, rng, seen):
    """Free a related rectangle of assignments, then repair it with a MILP.

    The repair objective is a randomized linear proxy using the fixed outside
    replicas' host affinity. It never uses replay outcomes or future state.
    """
    n, f = base.shape
    hosts = np.asarray(obs["node_to_machine"], dtype=int)
    affinity = np.zeros((f, f))
    for wf in obs["workflows"]:
        for u, v, volume in wf["edges"]:
            a, b = wf["functions"][u], wf["functions"][v]
            affinity[a, b] += float(volume) * float(wf["rate"])
            affinity[b, a] += float(volume) * float(wf["rate"])
    for attempt in range(1, block.MAX_PROPOSALS_PER_LAYOUT + 1):
        anchor = int(rng.integers(f))
        nf = int(rng.integers(2, min(f, 4) + 1))
        related = sorted((j for j in range(f) if j != anchor),
                         key=lambda j: -(affinity[anchor, j] + rng.random() * max(1., affinity.max()) * .25))
        funcs = [anchor] + related[:nf - 1]
        nn = int(rng.integers(3, min(n, 6) + 1))
        occupied = np.flatnonzero(base[:, funcs].sum(axis=1))
        first = int(rng.choice(occupied)) if len(occupied) else int(rng.integers(n))
        nodes = [first] + list(map(int, rng.choice([j for j in range(n) if j != first], nn - 1, replace=False)))
        # All other cells remain fixed. Column totals and weighted capacity
        # make the repaired layout feasible even when nodes are nearly full.
        lo = base.astype(float).copy()
        hi = lo.copy()
        for node in nodes:
            for fn in funcs:
                lo[node, fn] = 0
                hi[node, fn] = target[:, fn].sum()
        outside = base.copy()
        outside[np.ix_(nodes, funcs)] = 0
        costs = rng.normal(0, .35, (n, f))
        for node in nodes:
            same_host = outside[hosts == hosts[node]].sum(axis=0)
            for fn in funcs:
                costs[node, fn] -= float(affinity[fn] @ same_host) / max(1., float(affinity[fn].sum()))
        matrix = np.zeros((f + n, n * f))
        for fn in range(f):
            matrix[fn, fn::f] = 1.
        for node in range(n):
            matrix[f + node, node * f:(node + 1) * f] = weights
        lower = np.r_[target.sum(axis=0), np.full(n, -np.inf)]
        upper = np.r_[target.sum(axis=0), capacity]
        sol = milp(costs.ravel(), integrality=np.ones(n * f),
                   bounds=Bounds(lo.ravel(), hi.ravel()),
                   constraints=LinearConstraint(matrix, lower, upper),
                   options={"presolve": False, "time_limit": 3., "node_limit": 2048, "mip_rel_gap": 0.})
        if sol.status != 0 or sol.x is None:
            continue
        raw = np.asarray(sol.x)
        if (not np.isfinite(raw).all() or np.max(np.abs(raw - np.rint(raw))) > 1e-6
                or (raw < lo.ravel() - 1e-7).any() or (raw > hi.ravel() + 1e-7).any()):
            continue
        candidate = np.rint(raw).astype(int).reshape(n, f)
        block.validate_candidate(candidate, target, base, weights, capacity)
        if candidate.tobytes() not in seen and not np.array_equal(candidate, base):
            return candidate, {"nodes": nodes, "functions": funcs, "attempts": attempt}
    return None, {"attempts": block.MAX_PROPOSALS_PER_LAYOUT}


def run_job(state, arm):
    seed, decision, demand = state
    path = OUT / f"s{seed}.d{decision}.{arm}.json"
    if path.exists():
        return str(path)
    bank, ref = block.load_state(seed, decision, demand)
    target = np.asarray(bank["target"], dtype=int)
    current = np.asarray(bank["current"], dtype=int)
    weights = np.asarray(bank["provenance"]["weights"], dtype=float)
    cap = np.asarray(bank["observation"]["capacity"], dtype=float)
    block.validate_candidate(target, target, current, weights, cap)
    parity = json.loads((OUT / f"s{seed}.d{decision}.reference.json").read_text())
    baseline = float(ref["metrics"]["p99_makespan"])
    if abs(baseline - parity["p99_s"]) > 1e-9:
        raise ValueError("Saved F7 parity differs")
    rng = np.random.default_rng(SEED + seed * 31 + decision * 7)
    chain, chain_score = target.copy(), baseline
    best_score = baseline
    temp0 = max(.05 * baseline, 1e-6)
    temp, stale = temp0, 0
    seen = {target.tobytes()}
    records = []
    started, cpu_started = time.perf_counter(), time.process_time()
    partial = path.with_suffix(".partial.json")
    freeze_hash = sha(OUT / "freeze.json")
    if partial.exists():
        p = json.loads(partial.read_text())
        if p["freeze_sha256"] != freeze_hash:
            raise ValueError("Partial belongs to a different registration")
        records, chain = p["records"], np.asarray(p["chain"], dtype=int)
        chain_score, best_score, temp, stale = (p[k] for k in ("chain_score", "best_score", "temp", "stale"))
        rng.bit_generator.state = p["rng_state"]
        seen.update(np.asarray(r["layout"], dtype=int).tobytes() for r in records)
    while len(records) < BUDGET:
        proposal_start = time.perf_counter()
        if arm == "block":
            candidate, info, attempts = block.proposal(chain, target, weights, cap, rng, seen)
            info = {**info, "attempts": attempts}
        else:
            candidate, info = destroy_repair(chain, target, weights, cap, bank["observation"], rng, seen)
        proposal_s = time.perf_counter() - proposal_start
        if candidate is None:
            break
        block.validate_candidate(candidate, target, current, weights, cap)
        previous_handler = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("replay timeout")))
        try:
            outcome = near.replay_candidate("660.map-reduce", seed, demand, decision, bank, candidate, len(records) + 1)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, previous_handler)
        for key in ("arrival_hash", "cohort_hash", "service_draw_hash", "cohort_size", "service_draws"):
            if outcome["hashes"][key] != parity["hashes"][key]:
                raise ValueError(f"Replay parity failed for {key}")
        applied = [r for r in outcome["relayout_history"] if abs(r["time"] - bank["observation"]["time"]) < 1e-8]
        if len(applied) != 1:
            raise ValueError("Missing sampled callback")
        score = outcome["p99_s"]
        delta = score - chain_score
        accepted = delta <= 0 or rng.random() < np.exp(-delta / max(temp, 1e-9))
        if accepted:
            chain, chain_score = candidate.copy(), score
        if score < best_score:
            best_score, stale = score, 0
        else:
            stale += 1
        temp *= .8
        if stale >= 3:
            temp, stale = max(temp, .5 * temp0), 0
        records.append({"layout": candidate.tolist(), "p99_s": score, "accepted": bool(accepted),
                        "proposal_s": proposal_s, "replay_wall_s": outcome["wall_s"],
                        "hashes": outcome["hashes"], "repair": info,
                        "moves_from_current": int(np.maximum(candidate - current, 0).sum()),
                        "different_from_f7": int(np.abs(candidate - target).sum() // 2)})
        seen.add(candidate.tobytes())
        write(partial, {"freeze_sha256": freeze_hash, "records": records, "chain": chain.tolist(),
                        "chain_score": chain_score, "best_score": best_score, "temp": temp,
                        "stale": stale, "rng_state": rng.bit_generator.state})
        print(f"s{seed} d{decision} {arm} {len(records)}/{BUDGET}", flush=True)
    result = {"seed": seed, "decision": decision, "demand": demand, "arm": arm,
              "freeze_sha256": freeze_hash, "f7_p99_s": baseline, "best_p99_s": best_score,
              "records": records, "wall_s_final_segment": time.perf_counter() - started,
              "cpu_s_final_segment": time.process_time() - cpu_started}
    write(path, result)
    partial.unlink(missing_ok=True)
    return str(path)


def freeze():
    path = OUT / "freeze.json"
    if path.exists():
        raise FileExistsError(path)
    files = [Path(__file__).resolve(), Path(block.__file__).resolve(), Path(near.__file__).resolve(),
             ROOT / "testbed/diag/host1_outcome_labels.py", ROOT / "dfps/sim.py", ROOT / "dfps/o3s.py",
             ROOT / "testbed/sebs_scenario.py"]
    for seed, decision, _ in block.SELECTION:
        files += [block.OUT / "training" / f"660.map-reduce.s{seed}.d{decision}.json"]
    write(path, {"study": "consumed MapReduce block versus LNS SA", "states": block.SELECTION,
                 "budget_per_arm_state": BUDGET, "seed": SEED, "arms": ARMS,
                 "constraints": "F7 per-function counts, weighted capacities, coverage; no configured F7 churn cap; no equal-change restriction",
                 "acceptance": "same SA temperature .05*F7 P99, cooling .8, reheat floor .5 initial after 3 nonbest",
                 "lns": "destroy 2-4 related functions on 3-6 nodes, repair by constrained randomized host-affinity MILP",
                 "repeatability_gate": "LNS best P99 >=2% below block best in >=3/5 states, including >=2 medium/high; otherwise exploratory only",
                 "files": {str(p.relative_to(ROOT)): sha(p) for p in files}})


def verify():
    spec = json.loads((OUT / "freeze.json").read_text())
    for name, digest in spec["files"].items():
        if sha(ROOT / name) != digest:
            raise ValueError(f"Frozen input changed: {name}")
    return spec


def reference(state):
    seed, decision, demand = state
    path = OUT / f"s{seed}.d{decision}.reference.json"
    if path.exists():
        return str(path)
    bank, f7 = block.load_state(seed, decision, demand)
    result = near.replay_candidate("660.map-reduce", seed, demand, decision, bank, bank["target"], 0)
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "p99_makespan"):
        if result["metrics"][key] != f7["metrics"][key]:
            raise ValueError(f"Reference parity failed: {key}")
    write(path, result)
    return str(path)


def report():
    verify()
    rows = []
    for seed, decision, demand in block.SELECTION:
        arms = {arm: json.loads((OUT / f"s{seed}.d{decision}.{arm}.json").read_text()) for arm in ARMS}
        base = arms["block"]["f7_p99_s"]
        rows.append({"seed": seed, "decision": decision, "demand": demand, "f7_p99_s": base,
                     **{a: {"best_p99_s": x["best_p99_s"], "change_vs_f7_pct": 100 * (x["best_p99_s"] / base - 1),
                            "replays": len(x["records"]), "cpu_s": x["cpu_s_final_segment"],
                            "wall_s": x["wall_s_final_segment"],
                            "proposal_s": sum(r["proposal_s"] for r in x["records"]),
                            "harmful_candidates": sum(r["p99_s"] > base for r in x["records"])}
                        for a, x in arms.items()},
                     "lns_vs_block_pct": 100 * (arms["lns"]["best_p99_s"] / arms["block"]["best_p99_s"] - 1)})
    wins = [r for r in rows if r["lns_vs_block_pct"] <= -2]
    result = {"rows": rows, "material_lns_wins": len(wins),
              "gate_pass": len(wins) >= 3 and sum(r["demand"] != "low" for r in wins) >= 2,
              "interpretation": "Exploratory selected consumed states; best-of-budget hindsight, not online policy performance."}
    write(OUT / "summary.json", result)
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("freeze", "reference", "run", "report"))
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    if a.stage == "freeze":
        freeze()
    elif a.stage == "report":
        print(json.dumps(report(), indent=2))
    elif a.stage == "reference":
        verify()
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            for result in pool.map(reference, block.SELECTION):
                print(result, flush=True)
    else:
        verify()
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            jobs = [pool.submit(run_job, state, arm) for state in block.SELECTION for arm in ARMS]
            for job in as_completed(jobs):
                print(job.result(), flush=True)


if __name__ == "__main__":
    main()
