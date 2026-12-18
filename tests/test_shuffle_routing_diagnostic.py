from types import SimpleNamespace
import numpy as np
from testbed.diag.shuffle_routing_diagnostic import choose


def scenario():
    sim = SimpleNamespace(esc=np.full(3, 10.), storage_used=np.zeros(3),
                          cnt=np.array([[0,0,0],[0,0,0],[1,3,0]]),
                          exec_time=[1.,1.,.06], _late_idle=[[0,0,1],[0,0,3],[0,0,0]],
                          net=SimpleNamespace(h=np.ones((3,3))-np.eye(3), bw=1000., epd=0.))
    wf = SimpleNamespace(ss={(i,4):.001 for i in [1,2,3]}, input_total=lambda t: 1.)
    return sim, wf, {0:0,1:0,2:0,3:0,4:0,5:1}


def test_incoming_load_and_replica_count_change_choice():
    sim,wf,plan = scenario()
    assert choose(sim,wf,plan,[0,0,0]) == 1
    assert choose(sim,wf,plan,[0,5,0]) == 0
    assert plan[4] == 0 and not sim.storage_used.any()


def test_storage_includes_other_planned_tasks():
    sim,wf,plan = scenario()
    sim.esc[1] = 1.5
    assert choose(sim,wf,plan,[10,0,0]) == 0


def test_tie_keeps_original_and_busy_changes_it():
    sim,wf,plan = scenario()
    sim.net.h.fill(0)
    plan[4] = 1
    assert choose(sim,wf,plan,[0,2,0]) == 1
    sim._late_idle[1][2] = 2
    assert choose(sim,wf,plan,[0,2,0]) == 0
