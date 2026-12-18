"""Trace spare weighted capacity and test temporary decode without removing analyse."""
import json,sys,tempfile,os,math
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim,IDLE,BUSY,COLD
from dfps.o3s import O3SimAdjuster
from testbed.diag import host1_video_decode_sensitivity as runner
from testbed.diag.host1_outcome_labels import simulate_candidate
SAVED=ROOT/'results/host-network/video-decode-sensitivity';OUT=ROOT/'results/host-network/video-423-temporary-decode'

def run(mode):
 ref=json.loads((SAVED/'runs/s423.f7.json').read_text());adj0=Sim._ev_adjust;cand0=O3SimAdjuster.candidates;start0=Sim._start;apply0=Sim.apply_placement;ticks=[];decisions=[];apps=[];waits={};reference=json.loads((OUT/'f7.json').read_text())['proposals'] if mode=='temporary' else []; proposals=[]
 def adjust(s,a,b,c):
  if 60<=s.now<960:
   free=s.sc.ecc-s.cnt.T@s.sc.fw
   tick={'t':float(s.now),'free_per_node':free.tolist(),'total_free':float(free.sum()),'max_node_free':float(free.max()),'counts':s.cnt.sum(axis=1).tolist()}
   for name,f in [('analyse',0),('decode',1),('summarize',2)]:
    states=[i.state for row in s.inst for i in row[f]];tick[name]={'queue':sum(len(s.queue[k][f]) for k in range(s.N)),'idle':sum(x==IDLE for x in states),'busy':sum(x==BUSY for x in states),'cold':sum(x==COLD for x in states)}
   ticks.append(tick)
  return adj0(s,a,b,c)
 def candidates(adj,s):
  names,layouts,lam,n=cand0(adj,s); target=np.asarray(layouts[1],int); t=float(s.now)
  if mode=='f7':
   proposals.append({'time':t,'counts':target.sum(0).tolist(),'pre_hash':s._hash.hexdigest()})
  elif t>=252-1e-9:
   matches=[x for x in reference if abs(x['time']-t)<1e-8]
   if len(matches)!=1:raise ValueError('missing baseline decision')
   desired=np.asarray(matches[0]['counts'],int);active=t<372-1e-9
   if active:desired=desired+np.array([0,1,-5])
   nnode,nfunc=target.shape; size=nnode*nfunc; A=[];lb=[];ub=[]
   def add(row,lo,hi):A.append(row);lb.append(lo);ub.append(hi)
   for f in range(nfunc):
    row=np.zeros(size*2);row[np.arange(nnode)*nfunc+f]=1;add(row,desired[f],desired[f])
   for k in range(nnode):
    row=np.zeros(size*2);row[k*nfunc:(k+1)*nfunc]=s.sc.fw;add(row,-np.inf,s.sc.ecc[k])
   for i in range(size):
    row=np.zeros(size*2);row[i]=1;row[size+i]=-1;add(row,-np.inf,target.ravel()[i])
    row=np.zeros(size*2);row[i]=-1;row[size+i]=-1;add(row,-np.inf,-target.ravel()[i])
   limits=np.r_[np.tile(desired,nnode),np.full(size,float(desired.sum()))]
   result=milp(np.r_[np.zeros(size),np.ones(size)],integrality=np.r_[np.ones(size),np.zeros(size)],bounds=Bounds(np.zeros(size*2),limits),constraints=LinearConstraint(np.asarray(A),np.asarray(lb),np.asarray(ub)),options={'time_limit':10.,'mip_rel_gap':0.})
   if result.status!=0:raise ValueError('capacity-fit solver failed')
   x=np.rint(result.x[:size]).astype(int).reshape(nnode,nfunc)
   if np.any(x@s.sc.fw>s.sc.ecc+1e-9) or not np.array_equal(x.sum(0),desired):raise ValueError('temporary counts invalid')
   layouts[1]=x;decisions.append({'time':t,'pre_hash':s._hash.hexdigest(),'baseline_pre_hash':matches[0]['pre_hash'],'baseline_counts':matches[0]['counts'],'own_f7_proposal_counts':target.sum(0).tolist(),'active':active,'new_counts':x.sum(0).tolist(),'l1_from_own_proposal':int(np.abs(x-target).sum())})
  return names,layouts,lam,n
 def start(s,ins,run):
  if s.in_window(run.req.t_arr):
   if run.t_first is None:raise ValueError('missing enqueue')
   key=f'{run.req.id}:{run.task}';waits[key]=float(s.now-run.t_first)
  return start0(s,ins,run)
 def apply(s,x):
  x=np.asarray(x);apps.append({'time':float(s.now),'counts':x.sum(0).tolist(),'adds':int(np.maximum(x-s.cnt.T,0).sum()),'removes':int(np.maximum(s.cnt.T-x,0).sum())});return apply0(s,x)
 bank=json.loads((runner.BASE/'650.vid.s423.high.json').read_text()); first=bank['candidates'][0]
 with patch.object(Sim,'_ev_adjust',adjust),patch.object(O3SimAdjuster,'candidates',candidates),patch.object(Sim,'_start',start),patch.object(Sim,'apply_placement',apply):
  result={'result':simulate_candidate('650.vid',423,'high',bank,first),'arrival_hash':bank['arrival_hash']}
 if result['arrival_hash']!=ref['arrival_hash'] or not result['result']['eligible_for_training']:raise ValueError('mismatch or unfinished')
 if mode=='f7':
  for k in ('event_hash','n_completed','avg_makespan','p50_makespan','p99_makespan'):
   if result['result']['metrics'][k]!=ref['result']['metrics'][k]:raise ValueError('baseline mismatch '+k)
 if len(waits)!=result['result']['metrics']['n_completed']*4:raise ValueError('missing task waits')
 if mode=='temporary' and (sum(d['active'] for d in decisions)!=2 or not any(abs(d['time']-372.)<1e-8 and not d['active'] for d in decisions)):raise ValueError('unexpected intervention schedule')
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/f'{mode}.json';dest.write_text(json.dumps({'mode':mode,'result':result['result'],'arrival_hash':result['arrival_hash'],'ticks':ticks,'proposals':proposals,'decisions':decisions,'applications':apps,'waits':waits},allow_nan=False));return dest.name
if __name__=='__main__':
 print('completed',run('f7'),flush=True)
 print('completed',run('temporary'),flush=True)
