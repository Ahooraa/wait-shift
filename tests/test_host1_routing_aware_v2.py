import copy
import numpy as np
from testbed.diag import host1_routing_aware_v2 as v


def bank():
    return {'current': [[1, 0], [0, 1], [1, 0]], 'target': [[1, 0], [0, 1], [1, 0]],
            'observation': {'node_to_machine': [0, 1, 2], 'capacity': [2, 2, 2],
                'functions': [[1, .2, 1, 1], [1, .2, 1, 1]], 'queues': [[0, 0]] * 3,
                'containers': [[[0,0,0,None]], [[1,0,0,None]], [[0,0,0,None]]],
                'network': {'hops': [[0,1,1],[1,0,1],[1,1,0]],'bandwidth_mb_s': 120,'propagation_s': 0},
                'workflows': [{'functions':[0,1],'edges':[[0,1,1]],'rate':1}]},
            'routing_history_60s': [
                {'producer_function':0,'consumer_function':1,'source_host':0,'destination_host':1,'source_node':0,'mb':10},
                {'producer_function':0,'consumer_function':1,'source_host':2,'destination_host':0,'source_node':2,'mb':2}]}


def test_selects_largest_routed_flow_and_pair(monkeypatch):
    b=bank(); captured=[]
    def move(b, f, host, optimize):
        captured.append((f, host, optimize)); return None
    monkeypatch.setattr(v,'single_consumer_move',move)
    monkeypatch.setattr(v,'joint_candidate',lambda obs,pair,gran: (np.array(b['target']), {'outcome':'no_overlap_gain'}))
    result=v.build_bank(b)
    assert captured == [(1,1,False),(1,1,True)]
    detail=result['candidate_slots'][-1]['detail']
    assert detail['ranked_pair']==[0,1,0,1] and detail['recent_cross_host_mb']==10


def test_feasible_consumer_move_and_capacity_rejection():
    b=bank(); b['current']=[[1,1],[0,0],[1,0]]
    x=v.single_consumer_move(b,1,2,False)
    assert x is not None and x[2,1]==1 and x[1,1]==0
    v.validate_candidate(x,b)
    b['observation']['capacity'][2]=1
    assert v.single_consumer_move(b,1,2,False) is None


def test_count_and_budget_rejected():
    b=bank(); x=np.array(b['target']); x[0,1]+=1
    try: v.validate_candidate(x,b)
    except ValueError as e: assert 'count' in str(e)
    else: raise AssertionError('count change accepted')
    x=np.array(b['target']); x[1,1]-=1; x[2,1]+=1
    try: v.validate_candidate(x,b)
    except ValueError as e: assert 'budget' in str(e)
    else: raise AssertionError('extra changes accepted')
