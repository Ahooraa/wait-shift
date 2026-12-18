"""Reproduce selected candidate/F7 outcomes and record traffic and layouts."""
import json,sys,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import simulate_candidate
BASE=ROOT/'results/host-network/outcome-labels/cells'; PILOT=ROOT/'results/host-network/joint-candidate-pilot'; OUT=ROOT/'results/host-network/locality-reversal-review'
CASES=(('650.vid.s421.high',3),('650.vid.s422.high',4),('660.map-reduce.s421.high',4))

def run(job):
 key,cid=job; app,ss,level=key.rsplit('.',2);seed=int(ss[1:]);b=json.loads((BASE/f'{key}.json').read_text());p=json.loads((PILOT/f'{key}.json').read_text());
 cand=next(x for x in ([b['candidates'][0]] if cid==0 else p['candidates']) if x['id']==cid)
 ref=p['f7_outcome'] if cid==0 else next(x for x in p['outcomes'] if x['candidate_id']==cid)
 bins=[{'start':60+60*i,'state':0.,'relocation':0.,'pairs':{}} for i in range(15)];layouts=[]
 orig_track=Sim._track_transfer;orig_apply=Sim.apply_placement
 def track(s,kind,a):
  entries=s.__dict__.get('_xl',[]); entries=entries[-1:] if kind=='state' and entries else entries[-len(a.sizes):] if kind=='enqueue' and entries and hasattr(a,'sizes') and len(a.sizes) and len(entries)>=len(a.sizes) else []
  if 60<=s.now<960:
   bucket=bins[int((s.now-60)//60)];cat='state' if kind=='state' else 'relocation'
   for u,v,mb in entries:
    h1,h2=int(s.net.hosts[u]),int(s.net.hosts[v])
    if h1!=h2:
     bucket[cat]+=float(mb);pair=f'{h1}-{h2}';bucket['pairs'][pair]=bucket['pairs'].get(pair,0.)+float(mb)
  return orig_track(s,kind,a)
 def apply(s,layout):
  before=s.cnt.T.copy(); layout=np.asarray(layout)
  layouts.append({'t':float(s.now),'add':int(np.maximum(layout-before,0).sum()),'remove':int(np.maximum(before-layout,0).sum()),'layout':layout.tolist()})
  return orig_apply(s,layout)
 with patch.object(Sim,'_track_transfer',track),patch.object(Sim,'apply_placement',apply):out=simulate_candidate(app,seed,level,b,cand)
 for k in ('event_hash','n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
  if out['metrics'][k]!=ref['metrics'][k]:raise ValueError(f'{key}/{cid}: {k} mismatch')
 actual=out['resources']['cross_host_mb'];computed=sum(x['state']+x['relocation'] for x in bins)
 if not np.isclose(actual,computed,rtol=1e-8,atol=1e-7):raise ValueError(f'traffic mismatch {actual} {computed}')
 result={'condition':key,'candidate_id':cid,'arrival_hash':b['arrival_hash'],'event_hash':out['metrics']['event_hash'],'cross_host_mb':actual,'bins':bins,'layouts':layouts}
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/f'{key}.c{cid}.json';dest.write_text(json.dumps(result,indent=2));return dest.name

def main():
 jobs=[(key,i) for key,cid in CASES for i in (0,cid)]
 with ProcessPoolExecutor(max_workers=4) as pool:
  for f in as_completed([pool.submit(run,j) for j in jobs]): print('finished',f.result(),flush=True)
if __name__=='__main__':main()
