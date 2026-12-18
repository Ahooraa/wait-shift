"""Matched, size-balanced candidate banks from previously observed states."""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_near_boundary as near
from testbed.diag import placement_search_probe as search
from testbed.diag.mover_history import MoverHistory

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'results/host-network/outcome-window-study/mover-history-study-v1'
OUT=ROOT/'results/host-network/outcome-window-study/balanced-placement-v1'
BANDS=((0.,.10),(.10,.30),(.30,1.))

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(path):return json.loads(path.read_text())
def save(path,data):near.atomic_json(path,data)

def generate(bank,seed):
 base=np.asarray(bank['target'],dtype=int); cap=np.asarray(bank['observation']['capacity'],float); weight=np.asarray(bank['provenance']['weights'],float); total=int(base.sum()); rng=np.random.default_rng(seed); selected=[]
 for band,(lo,hi) in enumerate(BANDS):
  best=None
  for restart in range(24):
   x=base.copy()
   for attempt in range(4000):
    n,f=x.shape;src,dst=rng.choice(n,2,replace=False);fn=int(rng.integers(f))
    if x[src,fn]<=0:continue
    y=x.copy();y[src,fn]-=1;y[dst,fn]+=1
    if y[dst]@weight>cap[dst]+1e-8:
     other=int(rng.integers(f))
     if other==fn or x[dst,other]<=0:continue
     y[dst,other]-=1;y[src,other]+=1
     if y[src]@weight>cap[src]+1e-8 or y[dst]@weight>cap[dst]+1e-8:continue
    old=np.abs(x-base).sum();new=np.abs(y-base).sum()
    if new<=old:continue
    x=y;distance=float(new/2/total)
    if distance>lo and distance<=hi:
     search.validate_candidate(x,base,bank['current'],weight,cap);best=x.copy();break
    if distance>hi:break
   if best is not None:break
  if best is None:raise ValueError(f'no feasible candidate in band {band} seed {seed}')
  selected.append(best)
 return selected

def reserve():
 if (OUT/'registration.json').exists():raise ValueError('already registered')
 prev=read(SOURCE/'registration.json'); items=[]
 for w in prev['windows']:
  path=SOURCE/'banks'/('s%d.json'%w['seed']); data=read(path); layouts=generate(data['bank'],20261217+w['seed']); total=np.asarray(data['bank']['target']).sum()
  items.append({'window':w,'source_sha256':sha(path),'layouts':[a.tolist() for a in layouts],'move_fractions':[float(np.abs(a-np.asarray(data['bank']['target'])).sum()/2/total) for a in layouts]})
 files=['testbed/diag/balanced_placement_study.py','testbed/diag/mover_history.py','testbed/diag/mover_history_fit.py','testbed/diag/placement_near_boundary.py','testbed/diag/host1_outcome_labels.py','dfps/block_sa_value.py','dfps/o3s.py','dfps/sim.py']
 save(OUT/'registration.json',{'states':items,'bands':'fraction of replicas moved relative to F7 target: (0,10%], (10%,30%], (30%,100%]; one feasible candidate each, independently constructed from F7', 'objective':'full-run arrival-to-completion P99', 'split':'same 8 training, 4 validation and 4 test source rows as mover-history study, all previously consumed', 'comparison':'Graph-Set ranking with mover history vs Ridge with same history; fixed training procedure from preceding study', 'metrics':'within-state Spearman, regret, worst regret, selection F7, gains and harms by band', 'provenance':'exploratory reused development states and historically uncertain source-row provenance', 'candidate_generator':'random feasible transfers and swaps, monotonic distance from F7, 24 restarts x 4000 proposals per band, seed 20261217+trace seed; no outcome inputs', 'code_sha256':{f:sha(ROOT/f) for f in files}})

def verify():
 reg=read(OUT/'registration.json')
 for f,h in reg['code_sha256'].items():
  if sha(ROOT/f)!=h:raise ValueError('changed frozen code '+f)
 return reg

def run(item):
 w=item['window'];p=OUT/'banks'/('s%d.json'%w['seed'])
 if p.exists():return str(p)
 source=read(SOURCE/'banks'/('s%d.json'%w['seed']))
 if sha(SOURCE/'banks'/('s%d.json'%w['seed']))!=item['source_sha256']:raise ValueError('source changed')
 bank=source['bank'];orig_init=old.init_sim;orig_observe=old.observed_state
 def init(*args,**kw):
  sim,adj=orig_init(*args,**kw);history=MoverHistory();history.attach(sim,adj);sim._mover_history=history;return sim,adj
 def observe(sim,*args):
  result=orig_observe(sim,*args);result['mover_history']=sim._mover_history.snapshot(sim);return result
 records=[source['records'][0]]
 with patch.object(old,'init_sim',init),patch.object(old,'observed_state',observe):
  for i,layout in enumerate(item['layouts'],1):
   result=near.replay_candidate('660.map-reduce',w['seed'],w['demand'],w['decision'],bank,layout,i)
   if result['hashes']!=records[0]['hashes']:raise ValueError('paired hashes mismatch')
   records.append(result)
   save(OUT/'partial'/p.name,{'window':w,'bank':bank,'records':records})
 save(p,{'window':w,'bank':bank,'records':records})
 return str(p)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('stage',choices=('reserve','collect'));ap.add_argument('--workers',type=int,default=5);a=ap.parse_args()
 if a.stage=='reserve':reserve();return
 reg=verify()
 with ProcessPoolExecutor(max_workers=a.workers) as pool:
  for future in as_completed([pool.submit(run,x) for x in reg['states']]):print(future.result(),flush=True)
if __name__=='__main__':main()
