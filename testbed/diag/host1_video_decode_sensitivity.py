"""First-decision decode redistribution and separate count sensitivity."""
import hashlib,json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy.optimize import milp,Bounds,LinearConstraint
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.diag import host1_outcome_labels as original
from testbed.diag.host1_outcome_labels import simulate_candidate
BASE=ROOT/'results/host-network/outcome-labels/cells';OUT=ROOT/'results/host-network/video-decode-sensitivity';SEEDS=(421,422,423); MODES=('f7','node','host','plus2','plus4')

def build(obs,mode):
 target=np.array(obs['target_layout'],int);cur=np.array(obs['current_layout'],int);n,f=target.shape;weights=np.array([x[2] for x in obs['functions']]);caps=np.array(obs['capacity']);counts=target.sum(0).copy();extra={'plus2':2,'plus4':4}.get(mode,0);counts[1]+=extra;counts[0]-=extra
 groups=np.arange(n) if mode=='node' else np.array(obs['node_to_machine']);ug=np.unique(groups); hist=np.array(obs['arrival_history_4s'],float).sum(0); assert hist.sum()>0
 demand=np.array([hist[groups==g].sum() for g in ug]);desired=counts[1]*demand/demand.sum();width=n*f;start=2*width;dim=2*width+len(ug); upper=np.r_[np.tile(counts,n),np.full(width,float(counts.sum())),np.full(len(ug),float(counts.sum()))];A=[];lb=[];ub=[]
 def add(r,l,u):A.append(r);lb.append(l);ub.append(u)
 for j in range(f):
  r=np.zeros(dim);r[np.arange(n)*f+j]=1;add(r,counts[j],counts[j])
 for i in range(n):
  r=np.zeros(dim);r[i*f:i*f+f]=weights;add(r,-np.inf,caps[i])
 for i in range(width):
  r=np.zeros(dim);r[i]=1;r[width+i]=-1;add(r,-np.inf,target.ravel()[i]);r=np.zeros(dim);r[i]=-1;r[width+i]=-1;add(r,-np.inf,-target.ravel()[i])
 for g,group in enumerate(ug):
  indices=np.flatnonzero(groups==group)*f+1
  r=np.zeros(dim);r[indices]=1;r[start+g]=-1;add(r,-np.inf,desired[g]);r=np.zeros(dim);r[indices]=-1;r[start+g]=-1;add(r,-np.inf,-desired[g])
 objective=np.r_[np.zeros(width),np.full(width,.001),np.ones(len(ug))]
 res=milp(objective,integrality=np.r_[np.ones(width),np.zeros(width+len(ug))],bounds=Bounds(np.zeros(dim),upper),constraints=LinearConstraint(np.array(A),np.array(lb),np.array(ub)),options={'time_limit':15.,'mip_rel_gap':0.})
 if res.status!=0:raise ValueError(f'solver failed {mode}: {res.message}')
 x=np.rint(res.x[:width]).astype(int).reshape(n,f)
 if np.any(x<0) or not np.array_equal(x.sum(0),counts) or np.any(x@weights>caps+1e-9):raise ValueError('invalid generated layout')
 return {'layout':x.tolist(),'mode':mode,'target_counts':counts.tolist(),'additions_from_current':int(np.maximum(x-cur,0).sum()),'removals_from_current':int(np.maximum(cur-x,0).sum()),'l1_from_f7':int(np.abs(x-target).sum()),'objective':float(res.fun),'history':hist.tolist()}

def prepare():
 (OUT/'banks').mkdir(parents=True,exist_ok=True)
 for seed in SEEDS:
  path=BASE/f'650.vid.s{seed}.high.json';bank=json.loads(path.read_text());assert bank['provenance']['split']=='train';o=bank['observation'];target=np.array(o['target_layout']);cur=np.array(o['current_layout']);variants={'f7':{'layout':o['target_layout'],'mode':'f7','target_counts':target.sum(0).tolist(),'additions_from_current':int(np.maximum(target-cur,0).sum()),'removals_from_current':int(np.maximum(cur-target,0).sum()),'l1_from_f7':0}}
  for mode in MODES[1:]:variants[mode]=build(o,mode)
  data={'seed':seed,'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'arrival_hash':bank['arrival_hash'],'decision_hash':bank['decision_hash'],'variants':variants};(OUT/'banks'/f's{seed}.json').write_text(json.dumps(data,indent=2))

def run(job):
 seed,mode=job;path=BASE/f'650.vid.s{seed}.high.json';bank=json.loads(path.read_text());frozen=json.loads((OUT/'banks'/f's{seed}.json').read_text());assert frozen['source_sha256']==hashlib.sha256(path.read_bytes()).hexdigest();variant=frozen['variants'][mode];layout=np.array(variant['layout']);events=[];waits={};enq=Sim._enqueue;start=Sim._start;apply=Sim.apply_placement
 def check(x,target,current,weights,caps):
  if not np.array_equal(x,layout) or not np.array_equal(x.sum(0),variant['target_counts']) or np.any(x@weights>caps+1e-9):raise ValueError('layout mismatch')
 def en(s,run,k):
  if run.task==0 and run.t_first is None and s.in_window(run.req.t_arr) and s.cnt[run.f,k]>0:waits[str(run.req.id)]={'enqueue':float(s.now),'node':int(k)}
  return enq(s,run,k)
 def st(s,ins,run):
  if run.task==0 and str(run.req.id) in waits:waits[str(run.req.id)]['wait']=float(s.now-run.t_first)
  return start(s,ins,run)
 def ap(s,x):
  x=np.asarray(x);events.append({'time':float(s.now),'counts':x.sum(0).tolist(),'adds':int(np.maximum(x-s.cnt.T,0).sum()),'removes':int(np.maximum(s.cnt.T-x,0).sum())});return apply(s,x)
 with patch.object(original,'check_layout',check),patch.object(Sim,'_enqueue',en),patch.object(Sim,'_start',st),patch.object(Sim,'apply_placement',ap):
  r=simulate_candidate('650.vid',seed,'high',bank,{'id':0,'layout':layout.tolist()})
 if not r['eligible_for_training'] or len(waits)!=r['metrics']['n_completed'] or any('wait' not in x for x in waits.values()):raise ValueError('incomplete run')
 if mode=='f7':
  ref=next(x for x in bank['outcomes'] if x['candidate_id']==0)
  for k in ('event_hash','n_completed','n_arrived','avg_makespan','p50_makespan','p99_makespan'):
   if r['metrics'][k]!=ref['metrics'][k]:raise ValueError('control mismatch '+k)
 out={'seed':seed,'mode':mode,'variant':variant,'arrival_hash':bank['arrival_hash'],'result':r,'decode_waits':waits,'decode_wait_mean':float(np.mean([x['wait'] for x in waits.values()])),'decode_wait_p99':float(np.percentile([x['wait'] for x in waits.values()],99)),'applications':events};(OUT/'runs').mkdir(parents=True,exist_ok=True);dest=OUT/'runs'/f's{seed}.{mode}.json';dest.write_text(json.dumps(out,allow_nan=False));return dest.name
if __name__=='__main__':
 prepare()
 with ProcessPoolExecutor(max_workers=4) as pool:
  for f in as_completed([pool.submit(run,(s,m)) for s in SEEDS for m in MODES]):print('completed',f.result(),flush=True)
