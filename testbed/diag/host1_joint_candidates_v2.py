"""Generate v2 budget-matched joint layouts; reject numerical postcondition misses safely."""
import time

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from testbed.diag.host1_joint_retention import check_layout


def workflow_pairs(observation):
    """Rank distinct directed function pairs by past-rate-weighted edge size."""
    scores = {}
    for wf in observation["workflows"]:
        for start, end, size in wf["edges"]:
            producer, consumer = wf["functions"][start], wf["functions"][end]
            if producer != consumer:
                pair = (producer, consumer)
                scores[pair] = scores.get(pair, 0.) + float(wf["rate"]) * float(size)
    return [pair for pair, value in sorted(scores.items(), key=lambda item: (-item[1], item[0]))
            if value > 0][:2]


def overlap(layout, pair, groups):
    counts = layout.sum(axis=0)
    return sum(min(layout[groups == group, pair[0]].sum() / counts[pair[0]],
                   layout[groups == group, pair[1]].sum() / counts[pair[1]])
               for group in np.unique(groups))


def _overlap_postcondition_passes(chosen, required, tolerance=1e-7):
    """Accept only candidates meeting the solver target; reject numerical misses."""
    return float(chosen) >= float(required) - float(tolerance)


def joint_candidate(observation, pair, granularity):
    """Improve pair overlap, then minimize target deviation at matched budget."""
    current = np.asarray(observation["current_layout"], dtype=int)
    target = np.asarray(observation["target_layout"], dtype=int)
    weights = np.asarray([f[2] for f in observation["functions"]], dtype=float)
    capacity = np.asarray(observation["capacity"], dtype=float)
    nodes, functions = target.shape
    groups = np.arange(nodes) if granularity == "node" else np.asarray(observation["node_to_machine"])
    if granularity not in ("node", "host"):
        raise ValueError("Unknown granularity")
    if pair[0] == pair[1] or min(pair) < 0 or max(pair) >= functions:
        raise ValueError("Invalid producer/consumer pair")
    counts = target.sum(axis=0)
    if min(counts[pair[0]], counts[pair[1]]) <= 0:
        raise ValueError("Pair function has no replicas")
    centi = np.rint(weights * 100)
    if not np.allclose(centi, weights * 100, rtol=0, atol=1e-8):
        raise ValueError("Expected rounded CAP-W2 weights")
    width = nodes * functions
    unique = np.unique(groups)
    group_count = len(unique)
    y_start, deviation_start = 3 * width, 3 * width + group_count
    nvars = 4 * width + group_count
    initial = current.ravel()
    upper_x = np.tile(counts, nodes)
    big_m = np.maximum(initial, upper_x)
    rows, lower, upper = [], [], []

    def add(row, lo, hi):
        rows.append(row)
        lower.append(lo)
        upper.append(hi)

    for f in range(functions):
        row = np.zeros(nvars)
        row[np.arange(nodes) * functions + f] = 1
        add(row, counts[f], counts[f])
    for node in range(nodes):
        row = np.zeros(nvars)
        row[node * functions:(node + 1) * functions] = centi
        add(row, -np.inf, 100 * capacity[node])
    row = np.zeros(nvars)
    row[width:2 * width] = 1
    additions = int(np.maximum(target - current, 0).sum())
    add(row, additions, additions)

    for i in range(width):
        row = np.zeros(nvars)
        row[i], row[width + i] = 1, -1
        add(row, -np.inf, initial[i])
        row = np.zeros(nvars)
        row[i], row[width + i], row[2 * width + i] = -1, 1, big_m[i]
        add(row, -np.inf, big_m[i] - initial[i])
        row = np.zeros(nvars)
        row[width + i], row[2 * width + i] = 1, -big_m[i]
        add(row, -np.inf, 0)
        # Deviation d >= abs(x - target).
        row = np.zeros(nvars)
        row[i], row[deviation_start + i] = 1, -1
        add(row, -np.inf, target.ravel()[i])
        row = np.zeros(nvars)
        row[i], row[deviation_start + i] = -1, -1
        add(row, -np.inf, -target.ravel()[i])

    for j, group in enumerate(unique):
        members = np.flatnonzero(groups == group)
        for f in pair:
            row = np.zeros(nvars)
            row[y_start + j] = 1
            row[members * functions + f] = -1. / counts[f]
            add(row, -np.inf, 0)

    integrality = np.r_[np.ones(3 * width), np.zeros(group_count + width)]
    bounds = Bounds(np.zeros(nvars), np.r_[upper_x, big_m, np.ones(width),
                                           np.ones(group_count), upper_x])
    constraints = LinearConstraint(np.asarray(rows), np.asarray(lower), np.asarray(upper))
    objective = np.zeros(nvars)
    objective[y_start:deviation_start] = -1.
    started = time.perf_counter()
    options = {"time_limit": 5., "node_limit": 1024, "mip_rel_gap": 0.}
    first = milp(objective, integrality=integrality, bounds=bounds,
                 constraints=constraints, options=options)
    info = {"pair": list(pair), "granularity": granularity,
            "first_status": int(first.status), "second_status": None,
            "baseline_overlap": float(overlap(target, pair, groups)),
            "wall_s": None, "outcome": "fallback"}
    if first.status != 0 or first.x is None:
        info["wall_s"] = time.perf_counter() - started
        return target.copy(), info
    best = float(first.x[y_start:deviation_start].sum())
    info["optimal_overlap"] = best
    if best <= info["baseline_overlap"] + 1e-8:
        info.update(outcome="no_overlap_gain", wall_s=time.perf_counter() - started)
        return target.copy(), info
    required = info["baseline_overlap"] + .5 * (best - info["baseline_overlap"])
    row = np.zeros(nvars)
    row[y_start:deviation_start] = 1.
    add(row, required - 1e-9, np.inf)
    objective = np.zeros(nvars)
    objective[deviation_start:] = 1.
    second = milp(objective, integrality=integrality, bounds=bounds,
                  constraints=LinearConstraint(np.asarray(rows), np.asarray(lower), np.asarray(upper)),
                  options=options)
    info["second_status"] = int(second.status)
    info["wall_s"] = time.perf_counter() - started
    if second.status != 0 or second.x is None:
        return target.copy(), info
    raw = second.x[:width].reshape(target.shape)
    layout = np.rint(raw).astype(int)
    if not np.allclose(raw, layout, rtol=0, atol=1e-5):
        raise ValueError("Nonintegral candidate")
    check_layout(layout, target, current, weights, capacity)
    info["chosen_overlap"] = float(overlap(layout, pair, groups))
    if not _overlap_postcondition_passes(info["chosen_overlap"], required):
        info.update(outcome="postcondition_rejected",
                    required_overlap=float(required),
                    rejection="solver layout did not meet overlap-gain postcondition")
        return target.copy(), info
    info["changed_replicas_vs_f7"] = int(np.abs(layout - target).sum() // 2)
    info["outcome"] = "candidate"
    return layout, info


def generate(observation, existing):
    pairs = workflow_pairs(observation)
    layouts = [np.asarray(c["layout"], dtype=int) for c in existing]
    generated, attempts = [], []
    for pair in pairs:
        for granularity in ("node", "host"):
            layout, info = joint_candidate(observation, pair, granularity)
            duplicate = next((i for i, known in enumerate(layouts) if np.array_equal(layout, known)), None)
            info["duplicate_of"] = duplicate
            attempts.append(info)
            if info["outcome"] != "candidate" or duplicate is not None:
                continue
            candidate_id = len(layouts)
            layouts.append(layout)
            generated.append({"id": candidate_id, "layout": layout.tolist(),
                              "source": {"pair": list(pair), "granularity": granularity}})
    return generated, attempts
