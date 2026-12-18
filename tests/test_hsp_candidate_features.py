"""Regression checks for complete-layout and observed-history inputs."""
import copy

import numpy as np
import pytest
import torch

from dfps.hsp import CandidatePlacementScorer, PlacementModel
from testbed.diag.hsp_imitation import candidate_features


@pytest.fixture
def state():
    return {
        "time": 12.,
        "node_to_machine": [0, 1],
        "network": {"hops": [[0., 1.], [1., 0.]], "bandwidth_mb_s": 120., "propagation_s": 0.},
        "workflows": [{"functions": [0, 1], "edges": [[0, 1, 2.]], "input_mb": 1., "rate": 2.}],
        "functions": [[1., .2, 1., 2.], [2., .2, 1., 2.]],
        "capacity": [2., 2.],
        "current_layout": [[1, 1], [1, 1]],
        "queues": [[0, 1], [1, 0]],
        "containers": [[[0, 0, 0., None], [1, 0, 0., None]],
                       [[0, 0, 0., None], [1, 0, 0., None]]],
        "target_counts": [2, 2],
        "target_layout": [[1, 1], [1, 1]],
        "arrival_history_4s": [[1, 2], [3, 4], [5, 6]],
    }


def test_candidate_and_history_are_used_and_preserve_candidate_order(state):
    torch.manual_seed(5)
    model = CandidatePlacementScorer(32).eval()
    model.encoder.load_state_dict(PlacementModel(32).state_dict(), strict=True)
    layouts = np.array([[[1, 1], [1, 1]], [[2, 0], [0, 2]]])
    graph, history, local = candidate_features(state, layouts)
    history, local = history.requires_grad_(), local.requires_grad_()
    scores = model((graph, history, local))
    assert scores.shape == (2, 3)
    assert torch.isfinite(scores).all()
    assert not torch.allclose(scores[0], scores[1])
    assert not torch.allclose(model((graph, history + 1., local)), scores)
    assert torch.allclose(model((graph, history, local.flip(0))), scores.flip(0), atol=1e-6)
    scores.square().sum().backward()
    assert history.grad.abs().sum() > 0
    assert local.grad.abs().sum() > 0


def test_node_order_does_not_change_scores(state):
    torch.manual_seed(6)
    model = CandidatePlacementScorer(32).eval()
    layouts = np.array([[[1, 1], [1, 1]], [[2, 0], [0, 2]]])
    other = copy.deepcopy(state)
    for key in ("node_to_machine", "capacity", "current_layout", "target_layout", "queues", "containers"):
        other[key] = list(reversed(other[key]))
    other["network"]["hops"] = np.asarray(other["network"]["hops"])[::-1, ::-1].tolist()
    other["arrival_history_4s"] = np.asarray(other["arrival_history_4s"])[:, ::-1].tolist()
    with torch.no_grad():
        original = model(candidate_features(state, layouts))
        permuted = model(candidate_features(other, layouts[:, ::-1, :].copy()))
    assert torch.allclose(original, permuted, atol=1e-5, rtol=1e-5)


def test_invalid_layouts_and_future_fields_are_rejected(state):
    valid = np.array([[1, 1], [1, 1]])
    with pytest.raises(ValueError):
        candidate_features(state, [[2, 1], [0, 1]])
    with pytest.raises(ValueError):
        candidate_features(state, [[2, 1], [0, 0]])
    bad = copy.deepcopy(state)
    bad["future_arrivals"] = []
    with pytest.raises(ValueError):
        candidate_features(bad, valid)
    bad = copy.deepcopy(state)
    bad["workflows"][0]["future_rate"] = 2.
    with pytest.raises(ValueError):
        candidate_features(bad, valid)
