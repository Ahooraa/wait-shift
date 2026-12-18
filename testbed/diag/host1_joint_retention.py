"""Joint replica retention and placement with exactly matched change counts."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import host1_replica_destinations as reference
from dfps.sim import BUSY

OUT = ROOT / "results/host-network/joint-retention"
SOLVES = []


def check_layout(layout, target, current, weights, capacity):
    if (layout < 0).any() or not np.array_equal(layout.sum(0), target.sum(0)):
        raise ValueError("Function counts changed")
    for sign in (1, -1):
        if np.maximum(sign * (layout - current), 0).sum() != np.maximum(sign * (target - current), 0).sum():
            raise ValueError("Reconfiguration count changed")
    if (layout @ weights > capacity + 1e-9).any():
        raise ValueError("Weighted capacity exceeded")


def coefficients(sim, target, rates):
    traffic = np.zeros_like(target, dtype=float)
    fractions = target / target.sum(0)[None, :]
    counts = target.sum(0)
    for wf, rate in zip(sim.sc.workflows, rates):
        for (u, v), mb in wf.ss.items():
            producer, consumer = wf.ft[u], wf.ft[v]
            traffic[:, producer] += rate * mb * (sim.net.h @ fractions[:, consumer]) / (counts[producer] * sim.net.bw)
            traffic[:, consumer] += rate * mb * (sim.net.h.T @ fractions[:, producer]) / (counts[consumer] * sim.net.bw)
    work = np.array([[len(q) for q in row] for row in sim.queue]) * sim.exec_time[None, :]
    for node, functions in enumerate(sim.inst):
        for f, instances in enumerate(functions):
            for instance in instances:
                if instance.state == BUSY and instance.run is not None:
                    work[node, f] += max(0., instance.busy_until - sim.now)
    pressure = -work / (target + 1.) ** 2
    return traffic, pressure


def solve_layout(current, target, weights, capacity, objective, change_objective=None):
    """Linearize max(x-current, 0) exactly using a sign binary per cell."""
    nodes, functions = target.shape
    width = target.size
    counts = target.sum(0)
    initial = current.ravel()
    big_m = np.maximum(initial, np.tile(counts, nodes))
    centi_weights = np.rint(100 * weights)
    if not np.allclose(centi_weights, 100 * weights, rtol=0, atol=1e-8):
        raise ValueError("Expected rounded CAP-W2")
    # Variables are allocations x, positive changes a, and sign binaries z.
    rows = []
    lower, upper = [], []

    def constrain(row, lo, hi):
        rows.append(row)
        lower.append(lo)
        upper.append(hi)

    for f in range(functions):
        row = np.zeros(3 * width)
        row[np.arange(nodes) * functions + f] = 1
        constrain(row, counts[f], counts[f])
    for node in range(nodes):
        row = np.zeros(3 * width)
        row[node * functions:(node + 1) * functions] = centi_weights
        constrain(row, -np.inf, 100 * capacity[node])
    row = np.zeros(3 * width)
    row[width:2 * width] = 1
    changes = int(np.maximum(target - current, 0).sum())
    constrain(row, changes, changes)
    for i in range(width):
        row = np.zeros(3 * width)
        row[i], row[width + i] = 1, -1
        constrain(row, -np.inf, initial[i])
        row = np.zeros(3 * width)
        row[i], row[width + i], row[2 * width + i] = -1, 1, big_m[i]
        constrain(row, -np.inf, big_m[i] - initial[i])
        row = np.zeros(3 * width)
        row[width + i], row[2 * width + i] = 1, -big_m[i]
        constrain(row, -np.inf, 0)
    if change_objective is None:
        change_objective = np.zeros_like(target, dtype=float)
    else:
        change_objective = np.asarray(change_objective, dtype=float)
        if (change_objective.shape != target.shape or not np.isfinite(change_objective).all()
                or (change_objective < 0).any()):
            raise ValueError("Added-replica costs must be finite, nonnegative, and match the layout")
    costs = np.r_[objective.ravel(), change_objective.ravel(), np.zeros(width)]
    limits = np.r_[np.tile(counts, nodes), big_m, np.ones(width)]
    matrix = np.asarray(rows)
    lower, upper = np.asarray(lower), np.asarray(upper)
    result = milp(costs, integrality=np.ones(3 * width),
                  bounds=Bounds(np.zeros(3 * width), limits),
                  constraints=LinearConstraint(matrix, lower, upper),
                  # HiGHS 1.13 presolve can return an "optimal" vector that
                  # violates the sign-binary rows in this formulation. Keep
                  # presolve off and independently validate the returned
                  # point before rounding it into a placement.
                  options={"presolve": False, "time_limit": 5., "node_limit": 1024, "mip_rel_gap": 0.})
    info = {"status": int(result.status), "message": result.message,
            "objective_before": float(np.sum(objective * target) +
                                      np.sum(change_objective * np.maximum(target - current, 0)))}
    if result.status != 0 or result.x is None:
        return target.copy(), info
    raw_all = np.asarray(result.x, dtype=float)
    activity = matrix @ raw_all
    if (not np.isfinite(raw_all).all()
            or (raw_all < -1e-7).any()
            or (raw_all > limits + 1e-7).any()
            or (activity < lower - 1e-7).any()
            or (activity > upper + 1e-7).any()):
        raise ValueError("MILP returned a solution violating its bounds or placement constraints")
    raw = result.x[:width].reshape(target.shape)
    layout = np.rint(raw).astype(int)
    if not np.allclose(raw, layout, rtol=0, atol=1e-5):
        raise ValueError("Nonintegral solver solution")
    check_layout(layout, target, current, weights, capacity)
    info["objective_after"] = float(np.sum(objective * layout) +
                                    np.sum(change_objective * np.maximum(layout - current, 0)))
    if info["objective_after"] >= info["objective_before"] - 1e-9:
        return target.copy(), info
    return layout, info


def alternative(sim, current, target, rates, mode):
    start = time.perf_counter()
    traffic, pressure = coefficients(sim, target, rates)
    if mode == "locality":
        objective = traffic
    elif mode == "pressure":
        objective = pressure
    else:
        objective = traffic / max(np.abs(traffic).max(), 1e-9) + pressure / max(np.abs(pressure).max(), 1e-9)
    layout, info = solve_layout(current, target, sim.sc.fw, sim.sc.ecc, objective)
    info.update(mode=mode, wall_s=time.perf_counter() - start,
                different=not np.array_equal(layout, target),
                changes_from_proposal=int(np.abs(layout - target).sum() // 2))
    SOLVES.append(info)
    return layout, int(info["different"]), [float(np.sum(traffic * target)), float(np.sum(pressure * target))], [float(np.sum(traffic * layout)), float(np.sum(pressure * layout))]


def run(app, seed):
    SOLVES.clear()
    with patch.object(reference, "check_layout", check_layout), patch.object(reference, "alternative", alternative):
        result = reference.run(app, seed)
    prior = json.loads((reference.OUT / f"{app}.s{seed}.json").read_text())["arms"]["f7"]
    baseline = result["arms"]["f7"]
    for key in ("event_hash", "avg_makespan", "p99_makespan", "n_completed", "resources"):
        if baseline[key] != prior[key]:
            raise ValueError("F7 reference replay mismatch: " + key)
    result["solver"] = list(SOLVES)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run, app, seed): (app, seed)
                for app in reference.APPS for seed in reference.SEEDS
                if not (OUT / f"{app}.s{seed}.json").exists()}
        for future in as_completed(jobs):
            app, seed = jobs[future]
            result = future.result()
            path = OUT / f"{app}.s{seed}.json"
            temp = path.with_suffix(".part")
            temp.write_text(json.dumps(result))
            temp.replace(path)
            print(f"finished {app} seed {seed}", flush=True)


if __name__ == "__main__":
    main()
