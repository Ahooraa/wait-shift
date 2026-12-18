"""Controlled suppression of the 72 s re-layout, Video 422 high."""
import json,sys,hashlib
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from dfps.o3s import O3SimAdjuster
from testbed.diag.host1_outcome_labels import simulate_candidate
BASE=ROOT/'results/host-network/outcome-labels/cells/650.vid.s422.high.json'
PILOT=ROOT/'results/host-network/joint-candidate-pilot/650.vid.s422.high.json'
OUT=ROOT/'results/host-network/video-422-relayout-counterfactual'

def run(job):
 cid,suppress=job;bank=json.loads(BASE.read_text());pilot=json.loads(PILOT.read_text())
 cand=bank['candidates'][0] if cid==0 else next(x for x in pilot['candidates'] if x['id']==cid)
 ref=pilot['f7_outcome'] if cid==0 else next(x for x in pilot['outcomes'] if x['candidate_id']==cid)
 orig_cand=O3SimAdjuster.candidates; orig_track=Sim._track_transfer; orig_apply=Sim.apply_placement
 bins=[{'start':60+60*i,'state_cross_mb':0.,'reloc_cross_mb':0.,'host_pairs':{}} for i in range(15)];apps=[]; decision=[]
 def candidates(adj,s):
  names,layouts,lam,n=orig_cand(adj,s)
  if abs(s.now-72.)<1e-8:
   if decision:raise ValueError('duplicate 72 s decision')
   cur,target=map(np.asarray,layouts[:2]); add=int(np.maximum(target-cur,0).sum());rem=int(np.maximum(cur-target,0).sum())
   if add!=1 or rem!=1:raise ValueError(f'unexpected proposal add={add} rem={rem} counts={cur.sum(0).tolist()} -> {target.sum(0).tolist()}')
   if np.any(cur@s.sc.fw>s.sc.ecc+1e-9):raise ValueError('current layout infeasible')
   decision.append({'time':float(s.now),'pre_hash':s._hash.hexdigest(),'current':cur.tolist(),'proposed':target.tolist(),'adds':add,'removes':rem,'suppressed':suppress})
   if suppress:layouts[1]=cur.copy()
  return names,layouts,lam,n
 def track(s,kind,a):
  ent=s.__dict__.get('_xl',[]);ent=ent[-1:] if kind=='state' and ent else ent[-len(a.sizes):] if kind=='enqueue' and ent and hasattr(a,'sizes') and len(a.sizes) and len(ent)>=len(a.sizes) else []
  if 60<=s.now<960:
   bucket=bins[int((s.now-60)//60)];category='state_cross_mb' if kind=='state' else 'reloc_cross_mb'
   for u,v,mb in ent:
    h1,h2=int(s.net.hosts[u]),int(s.net.hosts[v])
    if h1!=h2:
     bucket[category]+=float(mb);name=f'{h1}-{h2}';bucket['host_pairs'][name]=bucket['host_pairs'].get(name,0.)+float(mb)
  return orig_track(s,kind,a)
 def apply(s,layout):
  cur=s.cnt.T.copy();x=np.asarray(layout);apps.append({'time':float(s.now),'adds':int(np.maximum(x-cur,0).sum()),'removes':int(np.maximum(cur-x,0).sum()),'layout':x.tolist()});return orig_apply(s,layout)
 with patch.object(O3SimAdjuster,'candidates',candidates),patch.object(Sim,'_track_transfer',track),patch.object(Sim,'apply_placement',apply):
  result=simulate_candidate('650.vid',422,'high',bank,cand)
 if len(decision)!=1:raise ValueError('missing 72 s decision')
 if not suppress:
  for k in ('event_hash','n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
   if result['metrics'][k]!=ref['metrics'][k]:raise ValueError(f'control mismatch {k}')
  if not np.isclose(result['resources']['cross_host_mb'],ref['resources']['cross_host_mb'],atol=1e-7,rtol=1e-8):raise ValueError('control traffic mismatch')
 cross=sum(b['state_cross_mb']+b['reloc_cross_mb'] for b in bins)
 if not np.isclose(cross,result['resources']['cross_host_mb'],atol=1e-7,rtol=1e-8):raise ValueError('bin mismatch')
 if not result['eligible_for_training']:raise ValueError('incomplete requests')
 if sum(abs(x['time']-72.)<1e-8 for x in apps)!=(0 if suppress else 1):raise ValueError('intervention not applied as intended')
 out={'candidate_id':cid,'suppressed_72':suppress,'arrival_hash':bank['arrival_hash'],'decision':decision[0], 'applications':apps,'result':result,'bins':bins}
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/f'c{cid}.{"skip" if suppress else "control"}.json';dest.write_text(json.dumps(out,indent=2,allow_nan=False));return dest.name

def main():
 with ProcessPoolExecutor(max_workers=4) as pool:
  for f in as_completed([pool.submit(run,(cid,s)) for cid in (0,4) for s in (False,True)]):print('completed',f.result(),flush=True)
if __name__=='__main__':main()
