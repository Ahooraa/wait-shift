from itertools import product
from types import SimpleNamespace

import numpy as np
import pytest

from dfps import o3s
from testbed.diag.independent_placement import (
    IndependentPlacement, neighbors, reconcile,
)


def test_packing_preserves_coverage_even_if_dropping_low_weight_is_cheaper():
    # Aggregate memory fits the request but two heavy replicas cannot share a node.
    cur = np.array([[1, 0], [1, 0]])
    result = reconcile(cur, [2, 1], [1.5, 1.], [2, 2])
    np.testing.assert_array_equal(result.sum(0), [1, 1])
    assert (result @ [1.5, 1.] <= 2).all()


@pytest.mark.parametrize("requested", [[3, 3], [1, 2], [2, 1], [2, 2]])
def test_packing_matches_exhaustive_search(requested):
    cur = np.array([[1, 1], [1, 0]])
    weights, cap = np.array([1., 1.5]), np.array([2.5, 2.])
    result = reconcile(cur, requested, weights, cap)
    feasible = []
    for flat in product(range(4), repeat=4):
        x = np.array(flat).reshape(2, 2)
        if (x.sum(0) >= 1).all() and (x.sum(0) <= requested).all() and (x @ weights <= cap).all():
            feasible.append(x)

    def objective(x):
        return x.sum(), np.minimum(cur, x).sum()

    assert objective(result) == max(map(objective, feasible))


def test_unfit_coverage_and_fractional_inputs_raise():
    with pytest.raises(RuntimeError, match="No verified"):
        reconcile([[1, 0]], [1, 1], [1., 1.], [1.])
    with pytest.raises(ValueError, match="integer"):
        reconcile([[1.1]], [1], [1.], [1.])


def test_neighborhood_includes_both_move_directions_and_only_feasible_swaps():
    cur = np.eye(2, dtype=int)
    layouts = neighbors(cur, [1., 2.], [3., 3.])
    assert {tuple(x.ravel()) for x in layouts} == {
        (1, 0, 0, 1), (0, 1, 1, 0), (0, 0, 1, 1), (1, 1, 0, 0)}
    assert len(layouts) == 4
    np.testing.assert_array_equal(neighbors(cur, [1., 2.], [1., 2.]), cur[None])


def test_hook_has_no_native_placement_and_selection_responds_to_scores(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Native placement was called")

    monkeypatch.setattr(o3s, "bottleneck_first_placement", forbidden)
    monkeypatch.setattr(o3s, "queue_aware_placement", forbidden)
    fn = SimpleNamespace(exec_time=.5, cold_start=.2)
    wf = SimpleNamespace(n=2, ft=[0, 1], ss={(0, 1): 3.})
    sc = SimpleNamespace(ecc=np.ones(2), fw=np.ones(2), functions=[fn, fn], workflows=[wf])
    net = SimpleNamespace(hosts=[0, 1], h=[[0, 1], [1, 0]])
    adj = o3s.O3SimAdjuster(None, 4., blind=True, cand_mode="nosim")
    adj.forecast = lambda s: ([], np.array([1.]))
    cur = np.eye(2, dtype=int)
    sim = SimpleNamespace(now=12., cnt=cur.T, adjuster=adj, sc=sc, net=net,
                          queue=[[[], []], [[], []]])
    for cost, expected in ((lambda s, x: np.zeros(len(x)), cur),
                           (lambda s, x: x[:, 0, 0], cur[::-1])):
        policy = IndependentPlacement(cost)
        adj.standalone_allocator = policy
        names, options, rates, _ = adj.candidates(sim)
        assert names == ["keep", "standalone"]
        np.testing.assert_array_equal(rates, [1., 1.])
        np.testing.assert_array_equal(options[1], expected)
        np.testing.assert_array_equal(sim.cnt.T, np.eye(2))
        assert len(policy.decisions[0]["layouts"]) == 2
    adj.standalone_allocator = IndependentPlacement(lambda s, x: np.full(len(x), np.nan))
    with pytest.raises(ValueError, match="finite score"):
        adj.candidates(sim)
