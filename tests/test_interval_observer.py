from collections import deque
from types import SimpleNamespace

import pytest

from testbed.diag.interval_observer import IntervalObserver


def test_queue_integral_and_transfer_categories_at_boundaries():
    sim = SimpleNamespace(N=2, sc=SimpleNamespace(meta={'function_names': ['app/decode', 'app/analyse']}),
                          queue=[[deque(), deque()], [deque(), deque()]],
                          net=SimpleNamespace(hosts=[0, 1]), now=0., active=0)
    obs = IntervalObserver(sim, 10, 20)
    sim.queue[0][0].append(1)
    obs.tick(12)
    sim.queue[0][0].append(2)
    sim.queue[1][1].append(3)
    obs.tick(16)
    sim.queue[0][0].clear()
    sim.queue[1][1].clear()
    for t, src, dst, size in [(9, 0, 1, 11), (10, 0, 0, 2), (15, 0, 1, 3), (20, 0, 1, 17)]:
        sim.now = t
        sim._xl = [(src, dst, size)]
        obs.transfers('state', None)
    result = obs.result()
    assert result['queue_mean']['decode'] == pytest.approx(1.)
    assert result['queue_mean']['analyse'] == pytest.approx(.4)
    assert result['transfer_mb'] == {'same_node': 2., 'same_host': 0., 'cross_host': 3., 'relocated': 0.}
