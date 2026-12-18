"""Maintain additional decode replicas relative to each F7 proposal."""
import json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from dfps.o3s import O3SimAdjuster
from testbed.diag import host1_outcome_labels as original
from testbed.diag.host1_outcome_labels import simulate_candidate
from testbed.diag.host1_video_decode_sensitivity import BASE,OUT

def run(job):
 seed,extra=job;bank=json.loads((BASE/f'650.vid.s{seed}.high.json').read_text());frozen=json.loads((OUT/'banks'/f's{seed}.json').read_text());variant=frozen['variants'][f'plus{extra}'];first=np.array(variant['layout']);decisions=[];apps=[];waits={};cand0=O3SimAdjuster.candidates;start0=Sim._start;apply0=Sim.apply_placement
 def check(x,target,current,w,caps):
  if not np.array_equal(x,first) or np.any(x@w>caps+1e-9):raise ValueError('first layout invalid')
 def candidates(adj,s):
  names,layouts,lam,n=cand0(adj,s)
  if s.now<=12.+1e-8:return names,layouts,lam,n
  original_target=np.asarray(layouts[1],int).copy();x=original_target.copy();w=s.sc.fw
  if abs(w[0]-w[1])>1e-9:raise ValueError('replacement weights differ')
  past=adj.past_arrivals(s);hist=np.zeros(s.N)
  for t,_,origin in past:
   if t>=s.now:raise ValueError('future arrival')
   hist[origin]+=1
  groups=s.net.hosts;hosts=np.unique(groups);demand=np.array([hist[groups==h].sum() for h in hosts]);demand=demand/demand.sum() if demand.sum() else np.full(len(hosts),1./len(hosts))
  for _ in range(extra):
   choices=np.flatnonzero(x[:,0]>0)
   if not len(choices):raise ValueError('not enough analyse instances')
   hostcounts=np.array([x[groups==h,1].sum() for h in hosts]);wanted=demand*(x[:,1].sum()+1)
   score={int(k):float(wanted[np.flatnonzero(hosts==groups[k])[0]]-hostcounts[np.flatnonzero(hosts==groups[k])[0]]) for k in choices}
   node=min(map(int,choices),key=lambda k:(-score[k],k));x[node,0]-=1;x[node,1]+=1
  if np.any(x@w>s.sc.ecc+1e-9) or not np.array_equal(x.sum(0),original_target.sum(0)+np.array([-extra,extra,0])):raise ValueError('invalid maintained counts')
  decisions.append({'time':float(s.now),'proposal_counts':original_target.sum(0).tolist(),'modified_counts':x.sum(0).tolist(),'past_arrivals':int(hist.sum())});layouts[1]=x
  return names,layouts,lam,n
 def start(s,ins,run):
  if run.task==0 and s.in_window(run.req.t_arr):waits[str(run.req.id)]=float(s.now-run.t_first)
  return start0(s,ins,run)
 def apply(s,x):
  x=np.asarray(x);apps.append({'time':float(s.now),'counts':x.sum(0).tolist(),'adds':int(np.maximum(x-s.cnt.T,0).sum()),'removes':int(np.maximum(s.cnt.T-x,0).sum())});return apply0(s,x)
 with patch.object(original,'check_layout',check),patch.object(O3SimAdjuster,'candidates',candidates),patch.object(Sim,'_start',start),patch.object(Sim,'apply_placement',apply):r=simulate_candidate('650.vid',seed,'high',bank,{'id':0,'layout':first.tolist()})
 if not r['eligible_for_training'] or len(waits)!=r['metrics']['n_completed']:raise ValueError('incomplete')
 out={'seed':seed,'mode':f'plus{extra}_sustained','variant':variant,'arrival_hash':bank['arrival_hash'],'result':r,'decode_wait_mean':float(np.mean(list(waits.values()))),'decode_wait_p99':float(np.percentile(list(waits.values()),99)),'decode_waits':waits,'applications':apps,'decisions':decisions};dest=OUT/'runs'/f's{seed}.plus{extra}_sustained.json';dest.write_text(json.dumps(out,allow_nan=False));return dest.name
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=4) as pool:
  for f in as_completed([pool.submit(run,(s,e)) for s in (421,422,423) for e in (2,4)]):print('completed',f.result(),flush=True)
