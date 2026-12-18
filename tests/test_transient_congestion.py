import numpy as np
import pytest

from testbed.diag.transient_congestion import project


def fixture():
    x = np.ones((1, 4), dtype=int)
    obs = dict(current_layout=x.tolist(), functions=[[v, 0., 1., 0.] for v in (1., 2., 6., 1.)],
               network=dict(hops=[[0]], propagation_s=0., bandwidth_mb_s=10.),
               workflows=[dict(functions=[0, 1, 2, 3], input_mb=0.,
                               edges=[(0, 1, 0), (0, 2, 0), (1, 3, 0), (2, 3, 0)])])
    req = dict(request_id=1, workflow_id=0, plan=[0]*4, plan_time=0., origin=0,
               pending=[1, 1, 1, 2], completed={}, running={}, queued={})
    return obs, dict(time_s=0., progress=dict(requests=[req])), x


def test_join_waits_for_last_parent():
    obs, snap, x = fixture()
    p = project(obs, snap, x)
    assert p['events'][1,3][0] == pytest.approx(7.)
    assert p['mean'] == pytest.approx(8.)
    assert p['bins'].sum() == 4


def test_queued_work_not_counted_as_new_readiness():
    obs, snap, x = fixture()
    req = snap['progress']['requests'][0]
    req.update(queued={'0':dict(node=0, queued_since=0.)}, pending=[0, 1, 1, 2])
    p = project(obs, snap, x)
    assert (1,0) not in p['events']
    assert p['mean'] == pytest.approx(8.)


def test_running_elapsed_and_busy_slot():
    obs, snap, x = fixture()
    req = snap['progress']['requests'][0]
    req.update(running={'0':dict(node=0, elapsed_s=.75)}, pending=[0, 1, 1, 2])
    p = project(obs, snap, x)
    assert p['events'][1,3][0] == pytest.approx(6.25)
    assert p['mean'] == pytest.approx(7.25)
