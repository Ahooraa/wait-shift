from types import SimpleNamespace

import numpy as np

from dfps.cumulative_release import CumulativeRelease
from dfps.sim import Instance
from dfps.solution import IDLE


def small_state():
    n, f = 2, 2
    inst = [[[Instance(g, k, IDLE) for _ in range(3)] for g in range(f)] for k in range(n)]
    return SimpleNamespace(now=0.0, N=n, F=f, inst=inst,
                           pending_add=[[], []], queue=[[[], []], [[], []]],
                           cnt=np.array([[3, 3], [3, 3]]), exec_time=np.array([1.0, 1.0]),
                           sc=SimpleNamespace(fw=np.array([1.0, 1.0]), ecc=np.array([6.0, 6.0])))


def test_budget_retention_and_no_double_subtraction():
    sim = small_state()
    policy = CumulativeRelease(budget=2, per_callback=2, retention_s=180)
    original = sim.cnt.T.copy()
    first = policy(sim, original, None, np.zeros(2))
    assert int((original - first).sum()) == 2
    assert len(policy.holds) == 2
    sim.cnt = first.T.copy()
    sim.now = 60.0
    kept = policy(sim, original, None, np.zeros(2))
    assert np.array_equal(kept, first)
    assert policy.peak_holds == 2
    sim.now = 180.0
    policy.per_callback = 0
    expired = policy(sim, original, None, np.zeros(2))
    assert np.array_equal(expired, original)
    assert policy.expiries == 2


def test_pressure_lifts_hold_and_capacity_coverage():
    sim = small_state()
    policy = CumulativeRelease(budget=1, per_callback=1)
    original = sim.cnt.T.copy()
    target = policy(sim, original, None, np.zeros(2))
    assert int((original - target).sum()) == 1
    (k, f), = policy.holds.keys()
    sim.cnt = target.T.copy()
    sim.queue[1 - k][f].append(object())
    policy.per_callback = 0
    sim.now = 60
    lifted = policy(sim, original, None, np.zeros(2))
    assert lifted[k, f] == original[k, f]
    assert policy.safety_exits == 1
    assert (lifted.sum(axis=0) >= 1).all()
    assert (lifted @ sim.sc.fw <= sim.sc.ecc).all()


def test_zero_budget_changes_no_target():
    sim = small_state()
    proposal = sim.cnt.T.copy()
    policy = CumulativeRelease(budget=0)
    assert np.array_equal(policy(sim, proposal, None, np.zeros(2)), proposal)
    assert policy.log[0]["selected"] == []
