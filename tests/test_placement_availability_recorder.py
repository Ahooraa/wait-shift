from types import SimpleNamespace as S
from testbed.diag.placement_availability_recorder import snapshot
from dfps.solution import BUSY,COLD,IDLE

def test_dedup_join_and_no_future_times():
 req=S(id=4,plan=[0,1],wf=S(ft=[0,1]));run=S(req=req,task=1,f=1,t_start=7.)
 busy=S(state=BUSY,swap_to=None,run=run,busy_until=99999.)
 cold=S(state=COLD,swap_to=None,run=None,warm_at=11.)
 idle=S(state=IDLE,swap_to=0,run=None)
 s=S(N=2,F=2,now=10.,inst=[[[busy],[idle]],[[cold],[]]],pending_add=[[],[1]],queue=[[[],[]],[[],[]]],events=[(15,1,'state',req,1,None),(16,2,'state',req,1,None)])
 out=snapshot(s);assert out['incoming_distinct_tasks'][1][1]==1;assert out['incoming_state_pieces'][1][1]==2
 assert out['busy_elapsed_s'][0][0]==3 and out['cold_remaining_s'][1][0]==1 and out['pending_add'][1][1]==1
 assert '99999' not in str(out) and '15' not in str(out)
 s.events=[(2000,1,'state',req,1,None),(3000,2,'state',req,1,None)]
 assert snapshot(s)==out
