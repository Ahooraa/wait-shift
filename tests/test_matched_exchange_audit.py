"""Small synthetic checks for the retrospective exchange audit."""
import numpy as np
import pandas as pd
import pytest

from testbed.diag import matched_exchange_audit as audit
from testbed.diag import matched_exchange_repair as fix


def observation():
    # F7 wants one extra f0 at node 0. Undoing this proposal leaves both busy replicas intact.
    return {"current_layout": [[1,1],[1,1]], "target_layout": [[2,0],[0,2]],
            "queues": [[1,0],[0,0]], "functions": [[1,0,1,1],[1,0,1,1]],
            "time": 192, "mover_history":{"time":192,"horizon_s":60,"moves":[]},
            "containers": [[[0,2,1,None],[1,0,0,None]],[[0,2,1,None],[1,0,0,None]]]}


def test_running_reference():
    obs=observation()
    unchanged=np.asarray(obs["current_layout"])
    assert audit.source.features(obs,unchanged)["busy_removed"]==1
    assert fix.fixed_exposure(obs,unchanged)["busy_removed"]==0
    assert fix.fixed_exposure(obs,unchanged)["delta_busy_removed"]==-1
    assert fix.fixed_exposure(obs,np.array(obs["target_layout"]))["delta_busy_removed"]==0


def test_pending_and_future_are_rejected():
    o=observation()
    o["containers"][0][0][-1]=-1
    with pytest.raises(ValueError):
        audit.deployment(o, np.array(o["current_layout"]))
    o=observation()
    o["mover_history"]["moves"]=[dict(time=193,destination=0,function=0)]
    with pytest.raises(AssertionError):
        fix.fixed_exposure(o,np.array(o["target_layout"]))


def test_matched_pair_requires_same_state_and_size():
    rows=[]
    for state,size,ratio,dist in [("s",4,.98,2),("s",4,1.20,3),
                                  ("s",6,1.9,2),("other",4,1.6,2)]:
        rows.append(dict(state=state, change=size, ratio=ratio, row=1, time=192,
                         family="a", layout_hash=str(ratio), reassigned=dist,
                         **dict.fromkeys(audit.NAMES,0)))
    pairs=audit.compare(pd.DataFrame(rows))
    assert len(pairs)==1 and not pairs.double.any() and pairs.busy.iloc[0]==.5


def test_matching_group_blind_to_labels():
    rows = pd.DataFrame(dict(reassigned=[5,5,5,5,6], change=[4,4,4,4,4],
                             host_mismatch=[0,3,2,1,4],layout_hash=list("abcde"),ratio=[1,2,3,4,5]))
    assert list(fix.matching_group(rows,10).index)==[0,3,1]
    assert list(fix.matching_group(rows.drop(columns="ratio"),10).index)==[0,3,1]
