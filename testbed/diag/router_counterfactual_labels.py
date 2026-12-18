"""Same-state, one-node-at-a-time F7 router counterfactual labels (training seeds only)."""
import argparse, hashlib, json, os, sys, time
from pathlib import Path
from collections import Counter
import numpy as np

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.root_routing import queue_aware_roots
from dfps.solution import IDLE
from testbed import frozen_live, controller_check
from testbed.diag.host1_routing_headroom import scenario
from testbed.diag.host1_outcome_labels import digest_arrivals

OUT=ROOT/'results/host-network/transformer-router-v1'; TRAIN=OUT/'training'; LABELS=OUT/'counterfactual-labels'

def run(app,seed,target=None,forced=None):
 sc,sampler,x0=scenario(app,seed); arrivals=digest_arrivals(type('ScenarioView',(),{'sc':sc})())
 oldroot=frozen_live.queue_aware_roots
 def roots(sim,req):
  plan=oldroot(sim,req)
  if plan is not None and target and target['kind']=='root' and req.id==target['request'] and target['task'] in plan:
   plan[target['task']]=forced
  return plan
 frozen_live.queue_aware_roots=roots
 sim,_=frozen_live.build(sc,x0,seed,arm='frozen7',warmup=60.,duration=900.,exec_sampler=sampler,drain_factor=600./900.)
 if target and target['kind']=='single_parent_late_bind':
  base=sim._late_bind
  def late(req,wf,parent,source):
   before=sim.storage_used.copy(); prior={ch:int(req.plan[ch]) for ch in wf.children[parent] if len(wf.parents[ch])==1}
   base(req,wf,parent,source)
   if req.id==target['request'] and parent==target['parent_task'] and target['task'] in prior:
    ch=target['task']; old=prior[ch]; size=wf.input_total(ch); dest=int(forced)
    if dest!=int(req.plan[ch]):
     if sim.esc[dest]-(before[dest]) < size-1e-9: raise RuntimeError('forced node became storage-infeasible')
     sim.storage_used[int(req.plan[ch])]-=size;sim.storage_used[dest]+=size;req.plan[ch]=dest
  sim._late_bind=late
 sim.track_res=True
 try: raw=sim.run();sim.check_invariants()
 finally:frozen_live.queue_aware_roots=oldroot
 return {'arrival_hash':arrivals,'event_hash':raw.get('event_hash'),'n_arrived':raw.get('n_arrived'),'n_completed':raw.get('n_completed'),'n_unfinished':raw.get('n_unfinished'),'mean':raw.get('avg_makespan'),'p50':raw.get('p50_makespan'),'p99':raw.get('p99_makespan'),'cold_starts':raw.get('cold_starts'),'moves':raw.get('n_moved'),'resources':raw.get('resources'),'sim_end_t':float(sim.now)}

def load_examples(app,seed,kind):
 p=TRAIN/f'{app}.s{seed}.jsonl'; rows=[]
 for line in p.open():
  x=json.loads(line)
  if x['kind']==kind and len(x['candidates'])>1:rows.append(x)
 return rows

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--pilot',action='store_true');ap.add_argument('--batch-selected',action='store_true');ap.add_argument('--app',default='690.ml');ap.add_argument('--seed',type=int,default=1211);a=ap.parse_args()
 manifest=json.loads((OUT/'seed-reservation.json').read_text())
 if a.batch_selected:
  selection=json.loads((OUT/'counterfactual-selection.json').read_text())
  allowed=set(manifest['training_seeds'])
  if any(int(x['seed']) not in allowed for x in selection['states']):raise ValueError('selection contains an evaluation seed')
  for ex in selection['states']:
   app,seed=ex['app'],int(ex['seed']);key=f"{app}.s{seed}.{ex['kind']}.{ex['request']}.{ex['task']}"
   base_path=LABELS/f'{app}.s{seed}.baseline.json'
   if not base_path.exists():
    base=run(app,seed);meta=json.loads((TRAIN/f'{app}.s{seed}.meta.json').read_text())
    if base['event_hash']!=meta['f7_event_hash'] or base['arrival_hash']!=meta['arrival_hash']:raise RuntimeError('F7 control replay mismatch; stopped')
    base_path.write_text(json.dumps(base,indent=2)+'\n')
   else:base=json.loads(base_path.read_text())
   target={k:ex[k] for k in ('kind','request','task')}
   if ex['kind']=='single_parent_late_bind':target['parent_task']=ex['parent_task']
   labels_path=LABELS/f'{key}.labels.json'
   if labels_path.exists():continue
   outcomes=[]
   for node in ex['outcome_candidate_nodes']:
    node=int(node);fname=f'{key}.node{node}.json';path=LABELS/fname
    if path.exists():outcome=json.loads(path.read_text())
    elif node==int(ex['chosen_node']):outcome=base;path.write_text(json.dumps(outcome,indent=2)+'\n')
    else:
     outcome=run(app,seed,target,node)
     if outcome['arrival_hash']!=base['arrival_hash'] or outcome['n_completed']!=base['n_completed'] or outcome['n_unfinished']!=0:raise RuntimeError('counterfactual integrity failure')
     path.write_text(json.dumps(outcome,indent=2)+'\n')
    outcomes.append({'node':node,'mean':outcome['mean'],'p99':outcome['p99'],'event_hash':outcome['event_hash'],'completed':outcome['n_completed']})
   record={'app':app,'seed':seed,'decision':target,'f7_node':int(ex['chosen_node']),'candidate_nodes':ex['outcome_candidate_nodes'],'selection_features':ex['_feature_spread'],'f7_baseline_hash':base['event_hash'],'outcomes':outcomes,'objective':'paired mean and P99; retain trade-offs explicitly','selection_used_outcomes':False}
   labels_path.write_text(json.dumps(record,indent=2)+'\n')
   print(json.dumps({'state':key,'candidate_count':len(outcomes),'finished':sum(x['completed'] is not None for x in outcomes)}),flush=True)
  print('COUNTERFACTUAL_LABELS_COMPLETE',flush=True);return
 if a.seed not in manifest['training_seeds']:raise ValueError('evaluation traces are forbidden here')
 if a.pilot and (a.app,a.seed)!=('690.ml',1211):raise ValueError('registered pilot is ML/1211')
 LABELS.mkdir(parents=True,exist_ok=True)
 rows=[]
 for kind in ('root','single_parent_late_bind'):
  examples=load_examples(a.app,a.seed,kind)
  examples.sort(key=lambda r:(r['request'],r['task']))
  if not examples:raise RuntimeError(f'no feasible alternatives for {kind}')
  rows.append((kind,examples[len(examples)//2]))
 for kind,ex in rows:
  key=f"{a.app}.s{a.seed}.{kind}.{ex['request']}.{ex['task']}"
  base_path=LABELS/f'{key}.base.json'
  if base_path.exists():raise RuntimeError('refusing to overwrite counterfactual record')
  base=run(a.app,a.seed)
  meta=json.loads((TRAIN/f'{a.app}.s{a.seed}.meta.json').read_text())
  if base['event_hash']!=meta['f7_event_hash'] or base['arrival_hash']!=meta['arrival_hash']:
   raise RuntimeError('F7 control replay mismatch; counterfactuals stopped')
  atomic=lambda p,x:p.write_text(json.dumps(x,indent=2)+'\n')
  atomic(base_path,base)
  chosen=int(ex['chosen_node']); candidates=sorted({int(c['node']) for c in ex['candidates']})
  alternatives=[k for k in candidates if k!=chosen]
  alt=alternatives[0]
  target={k:ex[k] for k in ('kind','request','task')}
  if kind=='single_parent_late_bind':target['parent_task']=ex['parent_task']
  result=run(a.app,a.seed,target,alt)
  if result['arrival_hash']!=base['arrival_hash'] or result['n_completed']!=base['n_completed'] or result['n_unfinished']!=0:
   raise RuntimeError('counterfactual exogenous/completion integrity check failed')
  record={'app':a.app,'seed':a.seed,'decision':target,'f7_node':chosen,'alternative_node':alt,'candidates':candidates,'control':base,'alternative':result,'delta_mean':result['mean']-base['mean'],'delta_p99':result['p99']-base['p99'],'pilot':'one alternative per decision; training seeds only'}
  atomic(LABELS/f'{key}.json',record)
  print(json.dumps({'decision':key,'candidate_nodes':candidates,'f7_node':chosen,'alternative':alt,'delta_mean':record['delta_mean'],'delta_p99':record['delta_p99']}),flush=True)

if __name__=='__main__':main()
