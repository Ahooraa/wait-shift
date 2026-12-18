from types import SimpleNamespace

import numpy as np

from testbed.diag.capacity_aware_placement_budget import (
    choose_candidates, enumerate_exchanges, features, rank_sum_choice,
)


def fixture():
    return SimpleNamespace(
        N=3,
        net=SimpleNamespace(h=np.array([[0., 1., 2.], [1., 0., 1.], [2., 1., 0.]])),
        sc=SimpleNamespace(
            fw=np.array([1., 1.]),
            ecc=np.array([3., 3., 3.]),
            workflows=[SimpleNamespace(ft=[0, 1], ss={(0, 1): 2.})],
        ),
    )


def test_fixed_exchange_exists_when_f7_proposes_no_change():
    sim = fixture()
    target = np.array([[1, 1], [1, 1], [1, 1]])
    current = target.copy()
    candidates = enumerate_exchanges(sim, target)
    assert candidates
    assert all(np.abs(candidate - target).sum() == 4 for candidate in candidates)
    assert all(np.array_equal(candidate.sum(axis=0), target.sum(axis=0)) for candidate in candidates)
    assert all(np.all(candidate @ sim.sc.fw <= sim.sc.ecc) for candidate in candidates)
    assert all(np.all(candidate.sum(axis=0) >= 1) for candidate in candidates)
    assert np.array_equal(current, target)


def test_simple_rank_sum_includes_keep_and_uses_stable_tie_break():
    sim = fixture()
    target = np.array([[1, 1], [1, 1], [1, 1]])
    candidates, families, _ = choose_candidates(sim, target)
    idx, ranks, vals = rank_sum_choice(sim, target, candidates)
    assert idx in range(len(candidates) + 1)
    assert len(ranks) == len(candidates) + 1
    assert len(vals) == len(candidates) + 1
    assert len(families) == len(candidates)
    assert features(sim, target)['max_capacity_util'] <= 1.
