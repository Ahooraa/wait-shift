from types import SimpleNamespace

import numpy as np
import pytest
from dfps.sim import BUSY

from testbed.diag import f7_task_move_study_v5 as study


def test_local_donor_is_resolved_by_order_not_nonunique_token():
    busy = SimpleNamespace(token=0, state=BUSY, run=object(), swap_to=None)
    idle = SimpleNamespace(token=0, state=study.IDLE, run=None, swap_to=None)
    sim = SimpleNamespace(
        N=1, F=3,
        cnt=np.asarray([[1], [2], [1]], dtype=int),
        sc=SimpleNamespace(fw=np.ones(3), ecc=np.asarray([4.0])),
        queue=[[[], [], []]],
        inst=[[[], [busy, idle], []]],
    )
    candidate = {"function": 1, "instance_token": 0}

    resolved, index = study._resolve_local_donor(sim, 0, 2, candidate)
    assert resolved is idle
    assert index == 1
    with pytest.raises(RuntimeError, match="no longer idle"):
        study._resolve_local_donor(sim, 0, 2, {"function": 0, "instance_token": 0})
