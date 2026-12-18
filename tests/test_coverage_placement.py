import numpy as np
import pytest
from dfps.block_sa_value import state_arrays
from dfps.coverage_placement import (
    coverage_features, coverage_score, generate, select_diverse, validate_layout,
)


def state():
    return state_arrays(dict(current_layout=[[2, 0, 1], [0, 2, 0], [1, 0, 1]],
        capacity=[4, 4, 4], node_to_machine=[0, 0, 1],
        functions=[[.4, .2, 1, 2], [.3, .2, 1, 1], [.2, .2, 1, 1]],
        queues=[[1, 0, 0], [0, 2, 0], [0, 0, 0]],
        workflows=[dict(functions=[0, 1, 2], edges=[[0, 1, 2], [1, 2, 1]], rate=1)],
        network=dict(hops=[[0, 0, 1], [0, 0, 1], [1, 1, 0]])))


def test_deterministic_feasible_diverse_and_scored():
    s = state()
    x, family = generate(s, s[0], budget=64, seed=10)
    y, f = generate(s, s[0], budget=64, seed=10)
    np.testing.assert_array_equal(x, y)
    assert family == f and len(x) == 64
    assert len({a.tobytes() for a in x}) == len(x)
    assert all(validate_layout(a, s[0].sum(0), s[3][:, 2], s[2]) for a in x)
    picks = select_diverse(s, x, family, s[0], k=12)
    assert len(set(picks)) == 12 and picks[0] == 0
    assert np.argmin(coverage_score(s, x, s[0])) in picks


def test_last_node_and_host_coverage_are_distinct():
    s = state()
    x = s[0].copy()
    x[0, 0] -= 2
    x[1, 0] += 2
    x[1, 1] -= 2
    x[0, 1] += 2
    f = coverage_features(s, x, s[0])
    assert f['node_loss'][0] > 0
    assert f['host_loss'][0] == 0  # same physical host
    assert f['churn'][0] == 4


def test_tight_capacity_and_invalid_anchor():
    s = state()
    with pytest.raises(ValueError):
        generate(s, -s[0])
    x, _ = generate(s, s[0], budget=1)
    assert len(x) == 1
    assert select_diverse(s, x, ['anchor'], s[0], k=12).tolist() == [0]


def test_features_ignore_target_and_outcomes():
    from dfps.coverage_placement import propose
    obs = dict(current_layout=[[2, 0], [0, 2]], capacity=[3, 3], node_to_machine=[0, 1],
        functions=[[.4, .2, 1, 2], [.3, .2, 1, 1]], queues=[[1, 0], [0, 1]],
        workflows=[dict(functions=[0, 1], edges=[[0, 1, 2]], rate=1)],
        network=dict(hops=[[0, 1], [1, 0]]))
    a = propose(obs, [2, 2], budget=8, seed=2)
    b = propose(dict(obs, target_layout=[[0, 2], [2, 0]], final_p99=999), [2, 2], budget=8, seed=2)
    np.testing.assert_array_equal(a['layouts'], b['layouts'])
    np.testing.assert_array_equal(a['picks'], b['picks'])
    assert a['choice'] == b['choice']


def test_allocator_hook_without_native_placement(monkeypatch):
    from types import SimpleNamespace as NS
    from dfps import o3s
    from dfps.coverage_placement import CoveragePlacement
    def forbidden(*args, **kwargs):
        pytest.fail('Native placement called')
    monkeypatch.setattr(o3s, 'bottleneck_first_placement', forbidden)
    fn = NS(exec_time=.5, cold_start=.2)
    wf = NS(n=2, ft=[0, 1], ss={(0, 1): 3.})
    sc = NS(ecc=np.array([3., 3.]), fw=np.ones(2), functions=[fn, fn], workflows=[wf])
    adj = o3s.O3SimAdjuster(None, 4., blind=True, cand_mode='nosim')
    adj.forecast = lambda sim: ([], np.array([1.]))
    sim = NS(now=12., cnt=np.eye(2, dtype=int), adjuster=adj, sc=sc,
             net=NS(hosts=[0, 1], h=[[0, 1], [1, 0]]), queue=[[[], []], [[], []]])
    policy = CoveragePlacement(budget=8, k=4)
    adj.standalone_allocator = policy
    names, layouts, _, _ = adj.candidates(sim)
    assert names == ['keep', 'standalone']
    assert (layouts[1] @ sc.fw <= sc.ecc).all()
    assert policy.decisions[0]['counts'] == layouts[1].sum(0).tolist()
    assert all(v >= 0 for v in policy.decisions[0]['shortfall'])
