import copy

import numpy as np
import pytest

from testbed.diag.f7_relayout_retention import retained_layout, verify_pair


def test_reset_only_active_shuffle_cooldowns_for_actual_reductions():
    from testbed.diag.f7_relayout_retention import clear_removed_cooldowns
    before = np.array([[2, 1], [1, 2], [2, 1], [2, 1]])
    after = np.array([[1, 2], [1, 1], [1, 2], [2, 1]])
    state = {'last_by_node_target': {(0, 0): 90., (1, 1): 90., (2, 0): 30., (3, 0): 90.}}
    rows = clear_removed_cooldowns(state, before, after, 100., 0, 60.)
    assert [r['node'] for r in rows] == [0]
    assert set(state['last_by_node_target']) == {(1, 1), (2, 0), (3, 0)}


def test_exchange_uses_feasible_largest_donor_and_preserves_input():
    current = np.array([[2, 0, 0], [1, 1, 1]])
    proposed = np.array([[1, 1, 1], [1, 1, 1]])
    original = proposed.copy()
    queues = [[[], [], []], [[], [], []]]
    donor, result = retained_layout(current, proposed, queues, np.array([1., 1., 2.]),
                                     np.array([4., 4.]), 0, 0)
    assert donor == 2
    assert result.tolist() == [[2, 1, 0], [1, 1, 1]]
    assert np.array_equal(proposed, original)


def test_exchange_rejects_queued_and_over_capacity_donors():
    current = np.array([[2, 0, 0], [1, 1, 1]])
    proposed = np.array([[1, 1, 1], [1, 1, 1]])
    queues = [[[], ['waiting'], []], [[], [], []]]
    donor, result = retained_layout(current, proposed, queues, np.array([3., 1., 2.]),
                                     np.array([6., 6.]), 0, 0)
    assert donor is None and result is None


def test_pair_check_rejects_changed_state_and_incomplete_cohort(monkeypatch):
    from types import SimpleNamespace
    from testbed.diag import f7_relayout_retention as mod
    sc = SimpleNamespace(meta={'function_names': ['660.map-reduce/shuffle', 'other']},
                         fw=np.array([1., 1.]), ecc=np.array([3., 3.]))
    monkeypatch.setattr(mod.study, 'checked_scenario', lambda seed: (sc, None, None))
    scenario = dict(trace_row=1, trace_offset_min=2, arrivals_hash='a', initial_layout_hash='b')
    result = dict(scenario=scenario, service_draw_hash='c',
                  metrics=dict(n_unfinished=0, n_completed=1, n_arrived=1),
                  layout_snapshots=[dict(time_s=10., layout_node_by_function=[[1, 2], [1, 1]])])
    event = dict(donor=1, prefix='x', time_s=10., node=0, proposal=[[1, 2], [1, 1]])
    arm = dict(seed=2200, mode='release', result=result, audit=dict(intervention=event),
               request_log=[[7, 10., 4., True]])
    other = copy.deepcopy(arm)
    other['mode'] = 'retain'
    other['result']['layout_snapshots'][0]['layout_node_by_function'] = [[2, 1], [1, 1]]
    assert verify_pair(arm, other)['workflow_count'] == 1
    other['audit']['intervention']['prefix'] = 'different'
    with pytest.raises(ValueError, match='state differs'):
        verify_pair(arm, other)
    other = copy.deepcopy(arm)
    other['mode'] = 'retain'
    other['result']['layout_snapshots'][0]['layout_node_by_function'] = [[2, 1], [1, 1]]
    other['result']['metrics']['n_unfinished'] = 1
    with pytest.raises(ValueError, match='incomplete'):
        verify_pair(arm, other)
