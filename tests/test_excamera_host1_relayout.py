from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

from dfps.sim import BUSY
from testbed.diag import excamera_host1_relayout as exp


def _observation(current, target):
    return {
        "node_to_machine": [0, 0, 1, 1],
        "workflows": [{"functions": [0, 1, 2],
                       "edges": [[0, 1, 10.0], [1, 2, 20.0]],
                       "input_mb": 2.0, "rate": 0.4}],
        "functions": [[1.0, 0.2, 1.0, 0.2],
                       [2.0, 0.2, 1.0, 0.2],
                       [3.0, 0.2, 1.0, 0.2]],
        "queues": [[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]],
        "containers": [[[0, BUSY, 0.5, -1]], [], [], []],
        "current_layout": np.asarray(current).tolist(),
        "target_layout": np.asarray(target).tolist(),
    }


def _fake_sim():
    return SimpleNamespace(sc=SimpleNamespace(fw=np.ones(3), ecc=np.full(4, 8.0)),
                           now=180.0,
                           _hash=SimpleNamespace(hexdigest=lambda: "decision-hash"))


def test_observable_features_are_finite_and_candidate_dependent():
    base = np.asarray([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]])
    moved = np.asarray([[1, 0, 0], [0, 1, 0], [0, 0, 0], [0, 0, 1]])
    obs = _observation(base, base)
    f0 = exp.observable_features(obs, base)
    f1 = exp.observable_features(obs, moved)
    assert f0.shape == (len(exp.FEATURES),)
    assert np.isfinite(f0).all() and np.isfinite(f1).all()
    assert not np.array_equal(f0, f1)


def test_candidate_bank_keeps_f7_when_no_feasible_alternative():
    layout = np.asarray([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]])
    obs = _observation(layout, layout)
    with patch.object(exp.collector, "observed_state", return_value=obs), \
            patch.object(exp, "_neighborhood", return_value=[]):
        bank = exp._candidate_bank(_fake_sim(), layout, layout, [0.2], [0.2] * 3, 1)
    assert len(bank["candidates"]) == 1
    assert bank["candidates"][0]["source"] == "f7"
    assert bank["candidate_generation"]["distinct_candidates"] == 0


def test_candidate_bank_is_feasible_and_preserves_function_counts():
    layout = np.asarray([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]])
    moved = layout.copy()
    moved[0, 0] -= 1
    moved[1, 0] += 1
    obs = _observation(layout, layout)
    with patch.object(exp.collector, "observed_state", return_value=obs), \
            patch.object(exp, "_neighborhood", return_value=[(moved, "move")]):
        bank = exp._candidate_bank(_fake_sim(), layout, layout, [0.2], [0.2] * 3, 1)
    assert len(bank["candidates"]) == 2
    actual = np.asarray(bank["candidates"][1]["layout"])
    assert np.array_equal(actual.sum(axis=0), layout.sum(axis=0))
    assert (actual @ np.ones(3) <= 8).all()


def test_registered_layout_validator_allows_bounded_count_preserving_redistribution():
    current = np.asarray([[1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 0, 0]])
    candidate = current.copy()
    candidate[0, 0] -= 1
    candidate[1, 0] += 1
    exp._validate_candidate_layout(candidate, current, current, np.ones(3), np.full(4, 8.0))
    with pytest.raises(ValueError, match="per-function counts"):
        invalid = candidate.copy()
        invalid[0, 0] -= 1
        exp._validate_candidate_layout(invalid, current, current, np.ones(3), np.full(4, 8.0))


def test_frozen_scorer_uses_both_joint_thresholds_and_keeps_f7_otherwise():
    model = {"feature_scale": [1.0, 1.0, 1.0, 1.0],
             "coefficients": [[0.02, 0.0], [0.0, 0.03], [0.0, 0.0], [0.0, 0.0]]}
    candidates = [
        {"id": 0, "features": [10.0, 10.0, 0.0, 0.5]},
        {"id": 1, "features": [9.0, 8.0, 1.0, 0.6]},
        {"id": 2, "features": [9.0, 12.0, 1.0, 0.7]},
    ]
    selected, predictions = exp._select(model, candidates)
    assert selected == 1
    assert predictions[1][0] <= -exp.P99_GATE
    assert predictions[1][1] <= -exp.CROSS_MB_GATE
    no_gain = {"feature_scale": [1.0] * 4, "coefficients": [[0.0, 0.0]] * 4}
    selected, _ = exp._select(no_gain, candidates)
    assert selected == 0
