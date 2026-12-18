import copy
import numpy as np
import pytest
from dfps.exchange_scorer import score_layouts, select_layout


def state():
    return {'current_layout': [[1,1],[1,1]], 'queues': [[6,0],[0,0]],
            'functions': [[1.,.1,1.,0.],[1.,.1,1.,0.]], 'capacity':[2.,2.],
            'node_to_machine':[0,1], 'containers': [[[0,0,0,None],[1,0,0,None]],
                                                    [[0,0,0,None],[1,0,0,None]]],
            'workflows':[{'functions':[0,1], 'edges':[[0,1,1.]],'rate':1.}]}


def test_queues_and_donor_busy_change_scores():
    obs=state(); layouts=[[[1,1],[1,1]],[[2,0],[0,2]]]
    first=score_layouts(obs, layouts, [2,2]); assert first[1] < first[0]
    busy=copy.deepcopy(obs);busy['containers'][0][1][1]=2
    second=score_layouts(busy,layouts,[2,2]);assert second[1]-second[0] > first[1]-first[0]


def test_host_alternates_and_downstream_are_used():
    obs=state();obs['queues'][1][1]=3;layouts=[[[1,1],[1,1]],[[2,0],[0,2]]]
    a=score_layouts(obs,layouts,[2,2]);obs['node_to_machine']=[0,0]
    b=score_layouts(obs,layouts,[2,2]);assert not np.allclose(a,b)
    obs['workflows'][0]['edges']=[]
    c=score_layouts(obs,layouts,[2,2]);assert not np.allclose(b,c)


def test_tie_and_invalid_layout():
    obs=state();x=obs['current_layout']; assert select_layout(obs,[x,x],[2,2])==0
    with pytest.raises(ValueError):score_layouts(obs,[x,[[3,0],[0,1]]],[2,2])
