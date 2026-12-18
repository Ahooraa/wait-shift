import copy

import numpy as np

from dfps.current_state_exchange import FEATURES, features, fit_ridge, predict
from tests.test_route_exchange_scorer import state


def test_current_features_ignore_future_and_target():
    obs = state()
    layouts = np.array([obs['current_layout'], [[2, 0], [0, 2]]])
    expected = features(obs, layouts)
    other = copy.deepcopy(obs)
    other['future_completions'] = [1000]
    other['target_layout'] = [[0, 2], [2, 0]]
    np.testing.assert_array_equal(features(other, layouts), expected)
    assert expected.shape == (2, len(FEATURES))


def test_busy_donor_and_coverage_are_candidate_specific():
    obs = state()
    x = np.array([obs['current_layout'], [[2, 0], [0, 2]]])
    values = features(obs, x)
    assert values[0, 0] == 0
    assert values[1, 2] > 0 and values[1, 3] > 0
    obs['containers'][0][1][1] = 2
    assert features(obs, x)[1, 0] > values[1, 0]


def test_ridge_centers_each_state_and_uses_training_scale():
    x = np.array([[0., 1.], [1., 0.], [2., 2.]])
    model = fit_ridge([(x, [1., 2., 3.]), (x + 100, [2., 4., 6.])])
    np.testing.assert_allclose(predict(model, x), predict(model, x + 100))
    assert np.isfinite(model['coefficients']).all()
