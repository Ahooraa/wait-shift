import copy
import numpy as np
from tests.test_route_exchange_scorer import state
from dfps.observed_exchange_scorer import estimate

def test_observed_inflight_and_cold_change_forecasts():
 obs=state();x=obs['current_layout'];av={'incoming_distinct_tasks':[[0,0],[0,0]],'replica_busy':[[1,0],[0,0]],'replica_cold':[[0,0],[0,0]],'cold_remaining_s':[[0,0],[0,0]],'pending_add':[[0,0],[0,0]]}
 base=estimate(obs,x,[2,2],av);alt=copy.deepcopy(av);alt['incoming_distinct_tasks'][0][0]=7
 assert estimate(obs,x,[2,2],alt)['cost']>base['cost']
 alt=copy.deepcopy(av);alt['replica_cold'][0][0]=1;alt['cold_remaining_s'][0][0]=4
 assert estimate(obs,x,[2,2],alt)['cost'] > base['cost']
