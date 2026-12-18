"""Regression check for the budget-matched joint placement search."""
from itertools import product

import numpy as np

from testbed.diag.host1_joint_candidates import joint_candidate, overlap
from testbed.diag.host1_joint_retention import check_layout


def test_joint_search_matches_exhaustive_small_problem():
    current = np.array([[0, 0], [0, 2], [2, 0]])
    target = np.array([[0, 0], [2, 0], [0, 2]])
    weights, capacity = np.ones(2), np.full(3, 2.)
    observation = {
        "current_layout": current.tolist(),
        "target_layout": target.tolist(),
        "functions": [[1., .2, 1., 1.], [1., .2, 1., 1.]],
        "capacity": capacity.tolist(),
        "node_to_machine": [0, 1, 2],
    }
    candidates = []
    for values in product(range(3), repeat=6):
        layout = np.array(values).reshape(3, 2)
        try:
            check_layout(layout, target, current, weights, capacity)
        except ValueError:
            continue
        candidates.append(layout)
    groups = np.arange(3)
    best = max(overlap(x, (0, 1), groups) for x in candidates)
    threshold = overlap(target, (0, 1), groups) + .5 * (best - overlap(target, (0, 1), groups))
    minimum_deviation = min(np.abs(x - target).sum() for x in candidates
                            if overlap(x, (0, 1), groups) >= threshold - 1e-8)
    actual, info = joint_candidate(observation, (0, 1), "node")
    assert info["first_status"] == info["second_status"] == 0
    assert np.isclose(info["optimal_overlap"], best)
    assert overlap(actual, (0, 1), groups) >= threshold - 1e-8
    assert np.abs(actual - target).sum() == minimum_deviation
    check_layout(actual, target, current, weights, capacity)
