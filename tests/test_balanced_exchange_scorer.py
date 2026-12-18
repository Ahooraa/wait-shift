import copy

import numpy as np
import pytest

from dfps.balanced_exchange_scorer import debit_inflight, estimate, forecast_rates
from tests.test_route_exchange_scorer import state


def availability():
    return dict(incoming_distinct_tasks=[[0, 0], [0, 0]],
                replica_busy=[[0, 0], [0, 0]], replica_cold=[[0, 0], [0, 0]],
                cold_remaining_s=[[0, 0], [0, 0]], pending_add=[[0, 0], [0, 0]])


def test_debit_conserves_mass_and_does_not_make_negative_rates():
    rates = np.array([[.25, 0.], [.75, .1]])
    incoming = np.array([[3., 20.], [2., 0.]])
    bins, debited = debit_inflight(rates, incoming, horizon=10, step=4)
    assert np.all(bins >= 0)
    np.testing.assert_allclose(debited, [5., 1.])
    np.testing.assert_allclose(bins.sum((0, 1)) + debited, rates.sum(0) * 10)
    assert np.all(bins[0, :, 0] == 0)


def test_busy_is_not_a_new_start_or_a_waiter():
    obs = state()
    obs['queues'] = [[0, 0], [0, 0]]
    obs['workflows'][0]['rate'] = 0
    av = availability()
    av['replica_busy'][0][0] = 1
    pred = estimate(obs, obs['current_layout'], [2, 2], av)
    assert pred['starts'].sum() == 0
    assert pred['queue'].sum() == 0


def test_known_inflight_is_not_added_twice():
    obs = state()
    av = availability()
    av['incoming_distinct_tasks'][0][1] = 2
    pred = estimate(obs, obs['current_layout'], [2, 2], av)
    np.testing.assert_allclose(pred['debited'][1], 2.)
    np.testing.assert_allclose(pred['forecast_new'].sum((0, 1)) + pred['debited'],
                               forecast_rates(obs, obs['current_layout'], obs['queues']).sum(0) * 60)


def test_cold_delay_spans_bins_and_future_fields_ignored():
    obs = state()
    av = availability()
    av['replica_cold'][0][0] = 1
    av['cold_remaining_s'][0][0] = 12
    base = estimate(obs, obs['current_layout'], [2, 2], av)
    other = copy.deepcopy(av)
    other['cold_remaining_s'][0][0] = 1
    assert estimate(obs, obs['current_layout'], [2, 2], other)['cost'] < base['cost']
    obs['future_service_draws'] = [999]
    assert estimate(obs, obs['current_layout'], [2, 2], av)['cost'] == base['cost']
    with pytest.raises(ValueError):
        estimate(obs, [[3, 0], [0, 1]], [2, 2], av)
