"""Frozen, exploratory matched candidate study with pre-decision mover history."""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
from dfps.traces import load_counts
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_search_probe as search
from testbed.diag import placement_near_boundary as near
from testbed.diag.mover_history import MoverHistory

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/host-network/outcome-window-study/mover-history-study-v1'

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def save(path,value): near.atomic_json(path,value)
def read(path): return json.loads(path.read_text())

def reserve():
 if (OUT/'registration.json').exists(): raise ValueError('already reserved')
 audit=read(ROOT/'output/data-analysis/outcome-supervised-layout-v3/full-row-audit.json')
 oldsplit=read(ROOT/'results/host-network/outcome-window-study/surrogate-reduced-v1/freeze.json')
 excluded={e['row'] for group in oldsplit['splits'].values() for e in group}
 candidates=[r['row'] for r in audit['rows'] if r['optimistic_clean'] and r['row'] not in excluded]
 counts=load_counts('F1','dev'); rows=[]
 for row in sorted(candidates):
  for offset in range(1200,counts.shape[1]-18,37):
   v=counts[row,offset:offset+18].astype(float); mean=v.mean()
   if mean>0 and 1.5<=v.max()/mean<=2.5 and 1.5<=v[:16].max()/v[:16].mean()<=2.5:
    rows.append((row,offset));break
  if len(rows)==16:break
 if len(rows)<16:raise ValueError('insufficient eligible windows')
 windows=[]
 for i,(row,offset) in enumerate(rows):
  windows.append({'row':row,'trace_row':row,'trace_offset_min':offset,'trace_span':'dev',
   'seed':25000+i,'decision':4,'demand':('low','medium','high')[i%3],
   'split':'train' if i<8 else 'validation' if i<12 else 'test'})
 files=['testbed/diag/mover_history.py','testbed/diag/mover_history_study.py','testbed/diag/host1_outcome_labels.py','dfps/block_sa_value.py','dfps/sim.py','dfps/o3s.py','testbed/diag/placement_search_probe.py']
 save(OUT/'registration.json',{'windows':windows,'candidates':6,'decision_time_s':192,'objective':'absolute full-run log P99','source':'Azure dev, historically optimistic-clean rows, unresolved rowless outcome provenance',
  'comparison':'ranking-first Graph-Set with versus without mover history and Ridge with same history',
  'features':'prior 60s queue samples and mover relocations by node and function, interacted with candidate capacity changes; no post-decision data',
  'metrics':'mean within-state Spearman, top-choice regret, worst regret and per-row results',
  'independence':'8 train, 4 validation, 4 test source rows; seed 25000+i; prior diagnostic rows excluded; historical provenance limited',
  'gates':'descriptive development comparison; no inference of F7 improvement without full policy evaluation',
  'code_sha256':{f:sha(ROOT/f) for f in files}})

def verify():
 p=read(OUT/'registration.json')
 for f,h in p['code_sha256'].items():
  if sha(ROOT/f)!=h: raise ValueError('changed frozen code '+f)
 return p

def run(w):
 path=OUT/'banks'/('s%d.json'%w['seed'])
 if path.exists():return str(path)
 original_make,original_init,original_observe=old.make_scenario,old.init_sim,old.observed_state
 sims=[]
 draws=[]
 def make(a,seed,level,**kw):
  sc,sampler,initial=original_make(a,seed,level,trace_window=w)
  class Tracker:
   def for_run(self,f,req_id,task):
    value=float(sampler.for_run(f,req_id,task));draws.append((int(f),int(req_id),int(task),value.hex()));return value
  return sc,Tracker(),initial
 def init(a,seed,level):
  sim,adj=original_init(a,seed,level);hist=MoverHistory();hist.attach(sim,adj);sim._mover_history=hist;sim.record_requests=True;sims.append(sim);return sim,adj
 def observe(sim,*args):
  result=original_observe(sim,*args);result['mover_history']=sim._mover_history.snapshot(sim);return result
 with patch.object(old,'make_scenario',make),patch.object(old,'init_sim',init),patch.object(old,'observed_state',observe):
  bank=old.collect_bank('660.map-reduce',w['seed'],w['demand'],decision_number=w['decision'])
  hist=bank['observation']['mover_history']
  if any(item['time']>hist['time'] for item in hist['moves']+hist['queue_samples']):raise ValueError('history leakage')
  rng=np.random.default_rng(w['seed']); current=np.asarray(bank['current']); target=np.asarray(bank['target']); weights=np.asarray(bank['provenance']['weights']); cap=np.asarray(bank['observation']['capacity']); seen={target.tobytes()}; layouts=[target]
  while len(layouts)<6:
   x,_,_=search.proposal(layouts[-1],target,weights,cap,rng,seen)
   if x is None:raise ValueError('insufficient candidate diversity')
   seen.add(x.tobytes());layouts.append(x)
  records=[]
  for i,layout in enumerate(layouts):
   draws.clear()
   result=old.simulate_candidate('660.map-reduce',w['seed'],w['demand'],bank,{'id':i,'layout':layout.tolist()},layout_validator=search.validate_candidate)
   if not result['eligible_for_training']:raise ValueError('incomplete cohort')
   hashes=near._finish_hashes(sims[-1],draws)
   records.append({'layout':layout.tolist(),'p99_s':result['metrics']['p99_makespan'],'event_hash':result['metrics']['event_hash'],'hashes':hashes,'n_arrived':result['metrics']['n_arrived'],'wall_s':result['wall_s']})
   if any(r['hashes']!=hashes for r in records):raise ValueError('arrivals, completed request IDs or keyed draws differ')
   save(OUT/'partial'/('s%d.json'%w['seed']),{'window':w,'bank':bank,'records':records})
  if len({r['n_arrived'] for r in records})!=1:raise ValueError('cohort count mismatch')
  save(path,{'window':w,'bank':bank,'records':records})
 return str(path)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['reserve','collect']);ap.add_argument('--workers',type=int,default=5);a=ap.parse_args()
 if a.stage=='reserve': reserve();return
 p=verify()
 with ProcessPoolExecutor(max_workers=a.workers) as pool:
  for future in as_completed([pool.submit(run,w) for w in p['windows']]):print(future.result(),flush=True)
if __name__=='__main__':main()
