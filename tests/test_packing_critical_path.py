import numpy as np
import pytest

from testbed.diag.packing_critical_path import critical_path, pick, throughput, comparison


def test_slow_branch_sets_join_time_and_noncritical_delay_can_be_absorbed():
    x = np.ones((1, 4), dtype=int)
    obs = dict(workflows=[dict(functions=[0, 1, 2, 3], input_mb=0.,
                               edges=[(0, 1, 0), (0, 2, 0), (1, 3, 0), (2, 3, 0)])],
               functions=[[s, 0., 1., 1.] for s in (1., 2., 6., 1.)],
               current_layout=x, queues=[[0, 0, 0, 0]], arrival_history_4s=[[1]],
               network=dict(hops=[[0]], bandwidth_mb_s=10., propagation_s=0.))
    def score():
        return critical_path(obs, x, x*0, [np.zeros_like(x)])
    assert score() == pytest.approx(8.)
    obs['queues'][0][1] = 1
    assert score() == pytest.approx(8.)
    obs['queues'][0][2] = 1
    assert score() == pytest.approx(14.)


def test_candidate_changes_route_and_accounts_for_startup():
    x = np.array([[1], [0]])
    obs = dict(workflows=[dict(functions=[0], edges=[], input_mb=10.)],
               functions=[[1., .5, 1., 1.]], current_layout=x, queues=[[3], [0]],
               arrival_history_4s=[[0, 1]],
               network=dict(hops=[[0, 1], [1, 0]], bandwidth_mb_s=10., propagation_s=0.))
    assert critical_path(obs, x, x*0, [x*0]) == pytest.approx(5.)
    # The queued tasks move to the remaining node too.
    assert critical_path(obs, x[::-1], x*0, [x*0]) == pytest.approx(4.5)
    obs['queues'] = [[0], [0]]
    assert critical_path(obs, x[::-1], x*0, [x*0]) == pytest.approx(1.5)


def test_capacity_accounts_for_visits_and_ties_keep_f7():
    assert throughput([1, 2], {'functions': [0, 1, 1]}, np.array([1., 2.])) == .5
    a = dict(throughput=1., path=2., area=0., preview=[1, 1], relocations=0)
    scores = {'z': a, 'a': dict(a, relocations=2), 'b': dict(a, relocations=3, throughput=2.)}
    assert pick(scores, 'z', 'combined') == 'b'
    row = dict(native='z', scores=scores, case={})
    result = comparison(row, {'z': 10., 'b': 7., 'a': 9.}, 2)
    assert result['arms']['best']['key'] == 'a'
    assert result['arms']['combined']['key'] == 'z'
    assert result['flags']['packing']['missed'] == 1
