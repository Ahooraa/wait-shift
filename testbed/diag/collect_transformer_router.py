"""Collect bounded F7 root/late-bind imitation examples on registered train traces."""
import argparse, json, os, subprocess, sys, time
from collections import Counter
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.root_routing import queue_aware_roots
from dfps.solution import IDLE
from testbed import frozen_live
from testbed.diag.host1_routing_headroom import scenario
from testbed.diag.host1_outcome_labels import digest_arrivals

OUT=ROOT/'results/host-network/transformer-router-v1'
APPS=('690.ml','660.map-reduce'); LIMIT=20000

class Capture:
 def __init__(self,seed): self.rng=np.random.default_rng(seed);self.rows={'root':[],'late_bind':[]};self.seen=Counter()
 def add(self,kind,row):
  n=self.seen[kind];self.seen[kind]+=1; bucket=self.rows[kind]
  if len(bucket)<LIMIT:bucket.append(row)
  else:
   j=int(self.rng.integers(n+1))
   if j<LIMIT:bucket[j]=row

def cand_features(sim,f,source,size,nodes,chosen):
 out=[]
 for k in map(int,nodes):
  ins=sim.inst[k][f]; idle=sum(i.state==IDLE and i.run is None for i in ins)
  busy=sum(i.state not in (IDLE,) for i in ins)
  out.append({'node':k,'is_f7_choice':k==chosen,'queue':len(sim.queue[k][f]),'replicas':int(sim.cnt[f,k]),'idle':idle,'busy_or_cold':busy,'free_weight':float(sim.sc.ecc[k]-sim.weighted_used(k)),'free_storage':float(sim.esc[k]-sim.storage_used[k]),'transfer_s':float(sim.net.stt(size,source,k))})
 return out

def main():
 ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group(required=True);g.add_argument('--cell',nargs=2,metavar=('APP','SEED'));g.add_argument('--all-training',action='store_true');a=ap.parse_args()
 manifest=json.loads((OUT/'seed-reservation.json').read_text())
 if a.all_training:
  for seed in manifest['training_seeds']:
   for app in APPS:
    target=OUT/'training'/f'{app}.s{seed}.jsonl'
    if target.exists():continue
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
    code=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--cell',app,str(seed)],cwd=ROOT,env=env)
    if code.returncode:raise SystemExit(code.returncode)
  return
 app,seed=a.cell[0],int(a.cell[1])
 if app not in APPS or seed not in manifest['training_seeds']:raise ValueError('only registered training cells are allowed')
 sc,sampler,x0=scenario(app,seed);capture=Capture(seed);orig=frozen_live.queue_aware_roots
 def roots(sim,req):
  plan=orig(sim,req)
  if plan is None:return None
  free=np.array(sim.esc-sim.storage_used,copy=True)
  for t,k in plan.items():free[k]-=req.wf.input_total(t)
  for t in req.wf.roots:
   f=req.wf.ft[t];size=req.wf.input_total(t);old=plan[t];free[old]+=size
   ks=np.flatnonzero((sim.cnt[f]>0)&(free>=size-1e-9))
   capture.add('root',{'app':app,'seed':seed,'kind':'root','request':int(req.id),'task':int(t),'time_s':float(sim.now),'function':int(f),'source':int(req.origin),'input_mb':float(size),'chosen_node':int(old),'candidates':cand_features(sim,f,req.origin,size,ks,old)})
   free[old]-=size
  return plan
 frozen_live.queue_aware_roots=roots
 try:
  sim,_=frozen_live.build(sc,x0,seed,arm='frozen7',warmup=60.,duration=900.,exec_sampler=sampler,drain_factor=600./900.)
  original=sim._late_bind
  def late_bind(req,wf,t,source):
   before=sim.storage_used.copy();old={ch:int(req.plan[ch]) for ch in wf.children[t] if len(wf.parents[ch])==1}
   original(req,wf,t,source)
   free=np.array(sim.esc-before,copy=True)
   for ch,oldnode in old.items():
    f=wf.ft[ch];size=wf.input_total(ch);chosen=int(req.plan[ch]);
    free[oldnode]+=size
    ks=np.flatnonzero((sim.cnt[f]>0)&(free>=size-1e-9))
    capture.add('late_bind',{'app':app,'seed':seed,'kind':'single_parent_late_bind','request':int(req.id),'parent_task':int(t),'task':int(ch),'time_s':float(sim.now),'function':int(f),'source':int(source),'input_mb':float(size),'chosen_node':chosen,'candidates':cand_features(sim,f,source,size,ks,chosen)})
    free[chosen]-=size
  sim._late_bind=late_bind
  sim.track_res=True
  out=sim.run();sim.check_invariants()
 finally:frozen_live.queue_aware_roots=orig
 dest=OUT/'training';dest.mkdir(parents=True,exist_ok=True)
 target=dest/f'{app}.s{seed}.jsonl'
 meta=dest/f'{app}.s{seed}.meta.json'
 if target.exists() or meta.exists():raise RuntimeError('refusing to overwrite training examples')
 with target.open('w') as f:
  for kind in ('root','late_bind'):
   for row in capture.rows[kind]:f.write(json.dumps(row,separators=(',',':'))+'\n')
 meta.write_text(json.dumps({'app':app,'seed':seed,'arrival_hash':digest_arrivals(type('ScenarioView',(),{'sc':sc})()),'n_arrived':out['n_arrived'],'n_completed':out['n_completed'],'mean':out['avg_makespan'],'p99':out['p99_makespan'],'observed_decisions':dict(capture.seen),'saved_examples':{k:len(v) for k,v in capture.rows.items()},'sampling':'seeded reservoir sample up to 20,000 per decision type','label':'F7 chosen node; imitation warm-start only','f7_event_hash':out.get('event_hash')},indent=2)+'\n')
 print(json.dumps({'cell':f'{app}.s{seed}','saved':{k:len(v) for k,v in capture.rows.items()},'seen':dict(capture.seen),'complete':out['n_completed']==out['n_arrived']}),flush=True)

if __name__=='__main__':main()
