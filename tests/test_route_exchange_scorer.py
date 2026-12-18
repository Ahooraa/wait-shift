import copy
import numpy as np
import pytest
from dfps.route_exchange_scorer import estimate

def state():
 return dict(current_layout=[[1,1],[1,1]],queues=[[6,0],[0,0]],functions=[[1,.1,1,.1],[1,.1,1,.1]],capacity=[2,2],node_to_machine=[0,1],containers=[[[0,2,1,None],[1,0,0,None]],[[0,0,0,None],[1,0,0,None]]],arrival_history_4s=[[1,1],[1,1],[1,1]],network={'hops':[[0,1],[1,0]],'bandwidth_mb_s':10},workflows=[{'functions':[0,1],'edges':[[0,1,1]],'rate':.1,'input_mb':20}])

def test_future_fields_are_ignored_and_feasibility_enforced():
 a=state();x=[[1,1],[1,1]];base=estimate(a,x,[2,2]);a['future_service_draws']=[10000];assert estimate(a,x,[2,2])['cost']==base['cost']
 with pytest.raises(ValueError):estimate(a,[[3,0],[0,1]],[2,2])

def test_queue_and_busy_donor_affect_estimate():
 a=state();x=[[2,0],[0,2]];cost=estimate(a,x,[2,2])['cost'];a['queues'][0][0]=20;assert estimate(a,x,[2,2])['cost']>cost
 a=state();b=copy.deepcopy(a);b['containers'][0][1][1]=2
 assert estimate(a,x,[2,2])['cost'] != estimate(b,x,[2,2])['cost']

def test_downstream_and_route_change():
 a=state();x=[[1,1],[1,1]];a['arrival_history_4s']=[[10,0],[10,0],[10,0]];p=estimate(a,x,[2,2]);a['arrival_history_4s']=[[0,10],[0,10],[0,10]];q=estimate(a,x,[2,2]);assert not np.allclose(p['rates'],q['rates'])
 a['workflows'][0]['edges']=[];assert not np.allclose(q['rates'],estimate(a,x,[2,2])['rates'])
