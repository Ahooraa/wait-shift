import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from testbed.diag import rank_saved_readiness_layouts as ranking


def test_costs_include_startup_and_keep_ties_prefer_native():
    current = np.array([[2, 0], [0, 2]])
    alternate = np.array([[1, 1], [1, 1]])
    demand = np.array([[0., 2.], [2., 0.]])
    values = ranking.costs([current, alternate], demand, np.ones(2),
                           np.array([3., 4.]), current)
    assert values[0] == pytest.approx(4.)
    assert values[1] == pytest.approx(2. + 7.)
    assert ranking.pick([1., 1.], ["other", "native"], "native") == 1


def test_past_observations_excludes_future_readiness(monkeypatch):
    arrivals = [(1., 0, 2), (3., 0, 1), (12., 0, 0)]
    digest = hashlib.sha256(json.dumps(arrivals, separators=(",", ":")).encode()).hexdigest()
    monkeypatch.setattr(ranking, "make_scenario", lambda *a, **k: (
        SimpleNamespace(arrivals=arrivals), None, None))
    monkeypatch.setattr(ranking, "_source_window", lambda bank: {})
    events = [
        dict(ready_time=2., request_id=0, workflow_id=0, task_id=0),
        dict(ready_time=10., request_id=1, workflow_id=0, task_id=0),
        dict(ready_time=13., request_id=2, workflow_id=0, task_id=0),
    ]
    case = dict(app="test", seed=1, demand="low")
    past, delays = ranking.past_observations(case, dict(arrival_hash=digest), events, 10.)
    assert past == arrivals[:2]
    assert list(delays[(0, 0)]) == [1.]


def test_past_observations_rejects_changed_arrivals(monkeypatch):
    monkeypatch.setattr(ranking, "make_scenario", lambda *a, **k: (
        SimpleNamespace(arrivals=[]), None, None))
    monkeypatch.setattr(ranking, "_source_window", lambda bank: {})
    with pytest.raises(ValueError, match="arrival stream"):
        ranking.past_observations(dict(app="test", seed=1, demand="low"),
                                  dict(arrival_hash="different"), [], 10.)
