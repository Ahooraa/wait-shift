"""Matched fixed-budget coordinated-exchange versus balanced-layout study."""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
from testbed.diag import balanced_placement_study as balanced
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_near_boundary as near
from testbed.diag import placement_search_probe as search
from testbed.diag.mover_history import MoverHistory

ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'results/host-network/outcome-window-study/balanced-placement-v1'
OUT=ROOT/'results/host-network/outcome-window-study/coordinated-exchange-v1'

def reserve():
 if (OUT/'registration.json').exists():raise ValueError('already registered')
 prev=balanced.verify();states=[]
 for item in prev['states']:
  w=item['window'];p=SOURCE/'banks'/('s%d.json'%w['seed']); bank=balanced.read(p)['bank']; base=np.asarray(bank['target'],int);weights=np.asarray(bank['provenance']['weights']);capacity=np.asarray(bank['observation']['capacity']);rng=np.random.default_rng(20261218+w['seed']);layouts=[];seen={base.tobytes()}
  for i in range(3):
   x,info,attempts=search.proposal(base,base,weights,capacity,rng,seen)
   if x is None:raise ValueError('proposal unavailable '+str(w['seed']))
   seen.add(x.tobytes());layouts.append({'layout':x.tolist(),'proposal':info,'attempts':attempts,'moved_from_f7':int(np.abs(x-base).sum()/2),'moved_from_running':int(np.abs(x-np.asarray(bank['current'])).sum()/2)})
  states.append({'window':w,'source_sha256':balanced.sha(p),'candidates':layouts})
 files=['testbed/diag/coordinated_exchange_study.py','testbed/diag/balanced_placement_study.py','testbed/diag/mover_history.py','testbed/diag/placement_search_probe.py','testbed/diag/placement_near_boundary.py','testbed/diag/host1_outcome_labels.py','dfps/sim.py','dfps/o3s.py','dfps/block_sa_value.py','testbed/diag/mover_history_fit.py']
 balanced.save(OUT/'registration.json',{'states':states,'baseline':'saved size-balanced candidates, three distinct feasible layouts per state','candidate_rule':'three independent 2–5 node block MILP exchanges from F7 target with fixed random seed, no replay-guided search', 'replay_budget':'3 outcomes per generator per state, common saved F7 control', 'recurrence_gate':'coordinated has a >=2% best-of-three P99 improvement versus F7 in at least 3 distinct source rows excluding seed 25013, and exceeds balanced best-of-three P99 by >=2% in at least 3 of those rows', 'training_gate':'only if recurrence gate passes; use 8 train, 4 validation, 3 held-out rows excluding diagnostic 25013; paired candidate bank combines both generators and F7, original ranking procedure', 'cohort':'16 previously consumed MapReduce development rows, 25013 diagnostic only; not independent of past analyses, source provenance limited', 'constraints':'per-function target counts, capacity, coverage; no explicit one-decision move budget enforced, distance from running recorded', 'features':'saved decision-time state, queue trajectories and mover history only', 'code_sha256':{f:balanced.sha(ROOT/f) for f in files}})

def verify():
 d=balanced.read(OUT/'registration.json')
 for f,h in d['code_sha256'].items():
  if balanced.sha(ROOT/f)!=h:raise ValueError('changed file '+f)
 return d

def run(item):
 w=item['window'];p=OUT/'banks'/('s%d.json'%w['seed']);src=SOURCE/'banks'/p.name
 if p.exists():return str(p)
 if balanced.sha(src)!=item['source_sha256']:raise ValueError('source changed')
 data=balanced.read(src);bank=data['bank'];orig_init=old.init_sim;orig_obs=old.observed_state
 def init(*args,**kw):
  sim,adj=orig_init(*args,**kw);history=MoverHistory();history.attach(sim,adj);sim._mover_history=history;return sim,adj
 def observe(sim,*args):
  result=orig_obs(sim,*args);result['mover_history']=sim._mover_history.snapshot(sim);return result
 results=[]
 with patch.object(old,'init_sim',init),patch.object(old,'observed_state',observe):
  for i,candidate in enumerate(item['candidates']):
   r=near.replay_candidate('660.map-reduce',w['seed'],w['demand'],w['decision'],bank,candidate['layout'],i)
   if r['hashes']!=data['records'][0]['hashes']:raise ValueError('branch matching failed')
   results.append(r);balanced.save(OUT/'partial'/p.name,{'window':w,'coordinated':results})
 balanced.save(p,{'window':w,'bank':bank,'balanced':data['records'],'coordinated':results})
 return str(p)

def main():
 ap=argparse.ArgumentParser();ap.add_argument('stage',choices=('reserve','collect','summary'));ap.add_argument('--workers',type=int,default=5);a=ap.parse_args()
 if a.stage=='reserve':reserve();return
 reg=verify()
 if a.stage=='collect':
  with ProcessPoolExecutor(max_workers=a.workers) as pool:
   for f in as_completed([pool.submit(run,item) for item in reg['states']]):print(f.result(),flush=True)
  return
 rows=[]
 for item in reg['states']:
  w=item['window'];d=balanced.read(OUT/'banks'/('s%d.json'%w['seed']));base=d['balanced'][0]['p99_s'];bal=min(r['p99_s'] for r in d['balanced'][1:]);co=min(r['p99_s'] for r in d['coordinated']);rows.append({'seed':w['seed'],'row':w['row'],'split':w['split'],'diagnostic':w['seed']==25013,'f7_p99':base,'balanced_best':bal,'coordinated_best':co,'gain_vs_f7':1-co/base,'gain_vs_balanced':1-co/bal})
 qualifying=[x for x in rows if not x['diagnostic'] and x['gain_vs_f7']>=.02 and x['gain_vs_balanced']>=.02]
 balanced.save(OUT/'summary.json',{'rows':rows,'qualifying_rows':len(qualifying),'pass':len(qualifying)>=3,'interpretation':'development evidence on consumed states; best-of-three is hindsight, not an online policy'})
 print(json.dumps({'qualifying_rows':len(qualifying),'pass':len(qualifying)>=3}),flush=True)
if __name__=='__main__':main()
