from types import SimpleNamespace as S

import pytest

from dfps.solution import IDLE, BUSY, COLD
from testbed.diag.placement_progress_instrumentation import PlacementProgressObserver


def test_boundary_samples_and_weighted_capacity():
    sim = S(warmup=2., duration=23., now=2., N=2, F=2,
            sc=S(fw=[2., 1.], ecc=[5., 5.]),
            queue=[[[], [1, 2]], [[], []]],
            inst=[[[S(state=BUSY)], [S(state=IDLE)]], [[], [S(state=COLD)]]])
    obs = PlacementProgressObserver(sim, 10)
    obs.before_event(12)
    assert [s['time_s'] for s in obs.samples] == [2., 12.]
    assert obs.samples[0]['busy_capacity'] == [2., 0.]
    assert obs.samples[0]['provisioned_capacity'] == [3., 1.]
    assert obs.samples[0]['busy_fraction'] == pytest.approx(.2)
    sim.queue[0][1].clear()
    obs.before_event(30)
    assert [s['time_s'] for s in obs.samples] == [2., 12., 22.]
    assert obs.samples[-1]['queues'][0][1] == 0


def test_invalid_bin_size():
    with pytest.raises(ValueError):
        PlacementProgressObserver(S(warmup=0), 0)
