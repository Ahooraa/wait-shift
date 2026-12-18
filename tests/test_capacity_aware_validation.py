from types import SimpleNamespace
import numpy as np
from testbed.diag.capacity_aware_validation import choose, alternatives


def test_join_uses_inflight_and_capacity():
    s=SimpleNamespace(esc=np.full(3,10.),storage_used=np.zeros(3),
        cnt=np.array([[0,0,0],[1,3,0]]),_late_idle=[[0,1],[0,3],[0,0]],
        exec_time=[1.,.1],net=SimpleNamespace(h=np.zeros((3,3)),epd=0.,bw=120.))
    wf=SimpleNamespace(ft=[0,1],parents=[[],[0]],ss={(0,1):1.},input_total=lambda t:1.)
    p={0:0,1:0}
    assert choose(s,wf,p,1,{})==1
    assert choose(s,wf,p,1,{(1,1):20})==0
    s.esc[1]=0
    assert choose(s,wf,p,1,{})==0
    assert p=={0:0,1:0}


def test_no_feasible_exchange():
    s=SimpleNamespace(N=2,sc=SimpleNamespace(fw=np.ones(1),ecc=np.ones(2)),
                      net=SimpleNamespace(h=np.zeros((2,2))),
                      sc_unused=None)
    s.sc.workflows=[SimpleNamespace(ft=[0],ss={})]
    assert alternatives(s,np.ones((2,1),dtype=int),np.ones((2,1),dtype=int))==[]
