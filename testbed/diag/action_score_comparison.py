"""Registered current-vs-projected action score comparison on fresh traces."""
from __future__ import annotations
import argparse, hashlib, json, os, signal, sys, time
from collections import Counter, defaultdict, deque
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from dfps.nsga2 import PlacementProblem
from dfps.ondemand import OnDemandSim
from dfps.placement_actions import (ActionOnDemandSim, ProjectedCompletionActionPolicy,
                                    QueueTransferActionPolicy)
from testbed import controller_check, sebs_scenario

OUT=ROOT/'results/host-network/action-score-v1'
APPS=('690.ml','660.map-reduce')
ARMS=('current','projected')
WARMUP,WINDOW,DRAIN=60.0,900.0,600.0
CELL_LIMIT=1800
PROFILE=ROOT/'testbed/network_profiles/host1-lan-120.json'
class CellTimeout(TimeoutError): pass
def _alarm(_s,_f): raise CellTimeout('cell exceeded 30-minute limit')
def atomic(path,obj):
 tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(obj,indent=1,sort_keys=True)); tmp.replace(path)
def arr_hash(sc):
 return hashlib.sha256(json.dumps(sc.arrivals,separators=(',',':')).encode()).hexdigest()
def scenario(app,seed):
 sc,sampler=sebs_scenario.build(seed,rho=.5,ne=10,duration_s=WARMUP+WINDOW,apps=[app],arrivals='azure',weights='memory',peak_tasks_cap=0.0,network_model='HOST-1',network_profile=str(PROFILE))
 x0=PlacementProblem(sc.network,sc.ecc,np.array([f.exec_time for f in sc.functions]),fw=sc.fw).random(np.random.default_rng(seed))
 return sc,sampler,x0
class AuditSim(ActionOnDemandSim):
 def __init__(self,*a,**kw):
  super().__init__(*a,**kw); self.audit_records={}; self._current_key=None
  self.selected=defaultdict(lambda:Counter()); self.observed=defaultdict(lambda:Counter())
  self.recycle_events=0; self._start_totals=defaultdict(lambda:[0,0.0])
  self._pending_recycle=deque(); self.recycle_impact=defaultdict(lambda:Counter())
 def _decide(self,r,t):
  self._current_key=(int(r.id),int(t))
  try:return super()._decide(r,t)
  finally:self._current_key=None
 def _ev_state(self,r,task,c):
  key=(int(r.id),int(task)); rec=self.audit_records.get(key)
  is_last=(r.pending[task]==1)
  if is_last and rec is not None:
   rec['actual_input_ready_s']=float(self.now)
   rec['actual_transfer_s']=max(0.0,float(self.now)-rec['decision_time_s'])
  return super()._ev_state(r,task,c)
 def _commit_action(self,action,f,k,key):
  rec=self.audit_records.get((int(key[0]),int(key[1])))
  if action.kind=='recycle_idle':
   victims=[]
   wanted=set(action.victim_ids)
   for g in range(self.F):
    for ins in self.inst[k][g]:
     if id(ins) in wanted:victims.append(ins)
   funcs=Counter(int(i.f) for i in victims)
   if rec is not None:
    rec['actual_recycled_count']=len(victims)
    rec['actual_recycled_functions']={str(g):int(n) for g,n in funcs.items()}
   self.recycle_events+=1
   self._pending_recycle.append({'time_s':float(self.now),'node':int(k),'victims':dict(funcs),
       'baseline':{int(g):tuple(self._start_totals[(int(k),int(g))]) for g in funcs}})
  return super()._commit_action(action,f,k,key)
 def _record_recycle_window(self,ev,span):
  for f,nvictim in ev['victims'].items():
   before=ev['baseline'][int(f)]; after=self._start_totals[(int(ev['node']),int(f))]
   row=self.recycle_impact[int(f)]; row['events']+=1; row['victims']+=int(nvictim)
   row['followup_s_sum']+=float(span); row['observed_tasks']+=max(0,int(after[0]-before[0]))
   row['observed_queue_wait_s_sum']+=max(0.0,float(after[1]-before[1]))
 def _finalize_recycle_windows(self,now):
  while self._pending_recycle and self._pending_recycle[0]['time_s']+60.0<=now:
   ev=self._pending_recycle.popleft(); self._record_recycle_window(ev,60.0)
 def _start(self,ins,run):
  super()._start(ins,run)
  key=(int(run.req.id),int(run.task)); rec=self.audit_records.get(key)
  if rec is None:return
  qwait=max(0.0,float(run.t_start)-float(run.t_enq))
  coldwait=max(0.0,min(qwait,float(ins.warm_at)-float(run.t_enq)))
  service=max(0.0,float(ins.busy_until)-float(run.t_start))
  rec.update(actual_start_s=float(run.t_start),actual_queue_wait_s=qwait,actual_cold_wait_s=coldwait,
             actual_execution_s=service,
             actual_completion_from_decision_s=max(0.0,float(run.t_start)-rec['decision_time_s'])+service)
  row=self.observed[rec['selected_kind']]
  row['n']+=1
  for field in ('predicted_transfer_s','predicted_queue_wait_s','predicted_cold_wait_s','predicted_exec_s','predicted_recycle_penalty_s'):
   row[field+'_sum']+=float(rec.get(field,0.0))
  for field,val in (('actual_transfer_s',rec.get('actual_transfer_s',0.0)),('actual_queue_wait_s',qwait),('actual_cold_wait_s',coldwait)):
   row[field+'_sum']+=float(val)
  row['predicted_finish_sum']+=float(rec.get('predicted_finish_s',0.0))
  row['actual_completion_sum']+=float(rec['actual_completion_from_decision_s'])
  row['completion_n']+=1
  totals=self._start_totals[(int(run.node),int(run.f))]
  totals[0]+=1; totals[1]+=qwait
  self.audit_records.pop(key,None)
  self._finalize_recycle_windows(float(self.now))

class CellRunner:
 def __init__(self,arm):
  self.arm=arm; self.candidate=defaultdict(lambda:Counter()); self.sim=None
 def observer(self,sim,r,t,choice):
  key=(int(r.id),int(t)); selected=choice['selected']; kind=selected['kind']
  for c in choice['candidates']:
   row=self.candidate[c['kind']]; row['n']+=1
   for k in ('transfer_s','predicted_finish_s','predicted_queue_wait_s','cold_start_s','execution_estimate_s','recycle_penalty_s','projected_arrivals_during_transfer'):
    if k in c:row[k+'_sum']+=float(c[k])
  if kind=='wait':return
  cand=next(x for x in choice['candidates'] if x['kind']==kind and int(x['node'])==int(selected['node']))
  rec={'decision_time_s':float(choice['time']),'selected_kind':kind,'node':int(selected['node']),'function':int(choice['function']),'predicted_finish_s':float(cand['predicted_finish_s']),
       'predicted_transfer_s':float(cand.get('transfer_s',0.0)),
       'predicted_queue_wait_s':float(cand.get('predicted_queue_wait_s',0.0)),
       'predicted_cold_wait_s':max(0.0,float(cand.get('cold_start_s',0.0))-float(cand.get('transfer_s',0.0))),
       'predicted_exec_s':float(cand.get('execution_estimate_s',0.0)),
       'predicted_recycle_penalty_s':float(cand.get('recycle_penalty_s',0.0)),
       'projected_arrivals_during_transfer':float(cand.get('projected_arrivals_during_transfer',0.0)),
       'victim_function_counts':cand.get('victim_function_counts',{})}
  sim.audit_records[key]=rec
  sim.selected[kind]['n']+=1
  for k,v in rec.items():
   if k.startswith('predicted_') or k=='projected_arrivals_during_transfer':sim.selected[kind][k+'_sum']+=float(v)

def means(counter):
 out={}
 for key,row in counter.items():
  n=max(1,int(row.get('n',0))); out[key]={k[:-4]:round(v/n,6) for k,v in row.items() if k.endswith('_sum')}
  out[key]['n']=int(row.get('n',0))
  cn=int(row.get('completion_n',0))
  if cn:out[key]['actual_completion_from_decision_s']=round(row.get('actual_completion_sum',0)/cn,6);out[key]['predicted_finish_s']=round(row.get('predicted_finish_sum',0)/cn,6)
 return out

def run_cell(app,seed,arm):
 sc,sampler,x0=scenario(app,seed); ah=arr_hash(sc); started=time.time(); runner=CellRunner(arm)
 policy=(QueueTransferActionPolicy(decision_observer=runner.observer) if arm=='current' else ProjectedCompletionActionPolicy(decision_observer=runner.observer,history_window_s=60.0))
 sim=AuditSim(sc,policy,seed=seed+400,duration=WARMUP+WINDOW,warmup=WARMUP,drain_factor=DRAIN/(WARMUP+WINDOW),exec_sampler=sampler)
 runner.sim=sim; sim.track_res=True
 hb=OUT/'heartbeats'/f'{app}.s{seed}.{arm}.json';hb.parent.mkdir(parents=True,exist_ok=True)
 if hb.exists():hb.unlink()
 os.environ['DFPS_HEARTBEAT']=str(hb);os.environ['DFPS_HEARTBEAT_EVERY']='30'
 signal.signal(signal.SIGALRM,_alarm);signal.alarm(CELL_LIMIT)
 try:raw=sim.run()
 finally:signal.alarm(0)
 sim.check_invariants();out=controller_check.pick(raw)
 # Bounded per-function summaries of tasks starting in each 60 s after recycling; descriptive, not causal.
 for ev in list(sim._pending_recycle):
  sim._record_recycle_window(ev,max(0.0,min(60.0,float(sim.now)-ev['time_s'])))
 sim._pending_recycle.clear()
 recycle_impact={str(f):{'events':int(x['events']),'victims':int(x['victims']),
      'followup_seconds_sum':round(float(x['followup_s_sum']),4),
      'observed_subsequent_tasks':int(x['observed_tasks']),
      'observed_queue_wait_s_sum':round(float(x['observed_queue_wait_s_sum']),6),
      'mean_observed_queue_wait_s':(round(float(x['observed_queue_wait_s_sum'])/int(x['observed_tasks']),6) if x['observed_tasks'] else None)}
      for f,x in sim.recycle_impact.items()}
 return {'study':OUT.name,'app':app,'seed':seed,'arm':arm,'arrival_hash':ah,'trace_row':int(sc.meta['trace_row']),'trace_offset_min':int(sc.meta['trace_offset_min']),'trace_peak_to_mean':float(sc.meta['trace_peak_to_mean']),'rho_nominal':.5,'rho_effective':float(sc.meta['rho_effective']),'capacity_model':sc.meta['capacity_model'],'network_model':sc.network.model,'duration_draws':'CrnSampler.for_run(seed, request_id, task_id)','n_recycled':int(raw.get('n_recycled',0)),'selected_prediction_vs_observation':means(sim.observed),'selected_predicted_terms':means(sim.selected),'all_candidate_predicted_terms':means(runner.candidate),'recycle_events':int(sim.recycle_events),'recycle_victim_observed_waits':recycle_impact,'decision_stats':policy.stats(),'resources':raw.get('resources'),**out,'sim_end_t':float(sim.now),'wall_s':round(time.time()-started,3),'code':{'commit':os.popen('git rev-parse HEAD').read().strip(),'dirty':os.popen('git status --porcelain --untracked-files=no').read().splitlines()}}

def cell_file(app,seed,arm,replay=False):return OUT/f'{app}.s{seed}.{arm}{".replay" if replay else ""}.json'
def main():
 global OUT
 ap=argparse.ArgumentParser();ap.add_argument('--out',type=Path,default=OUT)
 ap.add_argument('--cell',nargs=3,metavar=('APP','SEED','ARM'))
 ap.add_argument('--replay',action='store_true')
 args=ap.parse_args()
 OUT=args.out.resolve()
 reservation=json.loads((OUT/'seed-reservation.json').read_text()); seeds=tuple(reservation['seeds'])
 if reservation.get('study')!=OUT.name or not reservation.get('metadata_only') or len(seeds)!=2:raise RuntimeError('seed manifest does not match registered protocol')
 jobs=[(a,s,p,False) for s in seeds for a in APPS for p in ARMS]+[(APPS[0],seeds[0],'projected',True)]
 progress_path=OUT/'progress.json';progress={'registered_cells':len(jobs),'finished':[],'timed_out':[],'failed':[],'integrity_failures':[],'current':None}
 if args.cell:
  app,seed_text,arm=args.cell;seed=int(seed_text);replay=bool(args.replay)
  if app not in APPS or seed not in seeds or arm not in ARMS:raise RuntimeError('cell is outside the registered design')
  name=f'{app}.s{seed}.{arm}{".replay" if replay else ""}';output=cell_file(app,seed,arm,replay)
  if output.exists():raise RuntimeError(f'refusing to overwrite {output.name}')
  if replay and not cell_file(app,seed,arm).exists():raise RuntimeError('repeat requires a completed original cell')
  if progress_path.exists():progress.update(json.loads(progress_path.read_text()))
  progress['current']=name;atomic(progress_path,progress);print('START '+name,flush=True)
  try:result=run_cell(app,seed,arm)
  except CellTimeout as e:
   progress['timed_out'].append({'cell':name,'reason':str(e)});progress['current']=None;atomic(progress_path,progress);print('TIMEOUT '+name,flush=True);raise SystemExit(1)
  except Exception as e:
   progress['failed'].append({'cell':name,'reason':repr(e)});progress['current']=None;atomic(progress_path,progress);print('FAILED '+name+': '+type(e).__name__,flush=True);raise
  atomic(output,result);progress['finished'].append(name);progress['current']=None
  if replay:
   orig=json.loads(cell_file(app,seed,arm).read_text());keys=('arrival_hash','event_hash','n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan','p99_makespan','n_recycled','resources','sim_end_t')
   actions=orig.get('decision_stats',{}).get('actions')
   same=actions is not None and all(result.get(k)==orig.get(k) for k in keys) and result.get('decision_stats',{}).get('actions')==actions
   if not same:progress['integrity_failures'].append({'cell':name,'reason':'exact repeat mismatch','original_hash':orig.get('event_hash'),'repeat_hash':result.get('event_hash')})
  group=[cell_file(app,seed,a) for a in ARMS]
  if all(p.exists() for p in group) and len({json.loads(p.read_text())['arrival_hash'] for p in group})!=1:
   progress['integrity_failures'].append({'cell':name,'reason':'paired arrival hash mismatch'})
  normal=[x for x in progress['finished'] if not x.endswith('.replay')]
  progress['complete']=(len(normal)==8 and any(x.endswith('.replay') for x in progress['finished']) and not progress['failed'] and not progress['timed_out'] and not progress['integrity_failures'])
  atomic(progress_path,progress)
  print(f'DONE {name} p99={result.get("p99_makespan")} complete={result.get("n_completed")}/{result.get("n_arrived")} wall={result["wall_s"]:.0f}s',flush=True)
  if replay and progress['integrity_failures']:print('INTEGRITY_FAIL '+name,flush=True);raise SystemExit(1)
  print(f'PROGRESS {len(normal)}/8 unique cells; repeat={any(x.endswith(".replay") for x in progress["finished"])}',flush=True)
  return
 if progress_path.exists() or any(cell_file(a,s,p,r).exists() for a,s,p,r in jobs):raise RuntimeError('outputs already exist; do not overwrite')
 atomic(progress_path,progress)
 for app,seed,arm,replay in jobs:
  name=f'{app}.s{seed}.{arm}{".replay" if replay else ""}';progress['current']=name;atomic(progress_path,progress);print('START '+name,flush=True)
  try:result=run_cell(app,seed,arm)
  except CellTimeout as e:progress['timed_out'].append({'cell':name,'reason':str(e)});progress['current']=None;atomic(progress_path,progress);print('TIMEOUT '+name,flush=True);break
  except Exception as e:progress['failed'].append({'cell':name,'reason':repr(e)});progress['current']=None;atomic(progress_path,progress);print('FAILED '+name+': '+type(e).__name__,flush=True);break
  atomic(cell_file(app,seed,arm,replay),result);progress['finished'].append(name);progress['current']=None;atomic(progress_path,progress)
  print(f'DONE {name} p99={result.get("p99_makespan")} complete={result.get("n_completed")}/{result.get("n_arrived")} wall={result["wall_s"]:.0f}s',flush=True)
  if replay:
   orig=json.loads(cell_file(app,seed,arm).read_text());keys=('arrival_hash','event_hash','n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan','p99_makespan','n_recycled','resources','sim_end_t')
   actions=orig.get('decision_stats',{}).get('actions')
   same=actions is not None and all(result.get(k)==orig.get(k) for k in keys) and result.get('decision_stats',{}).get('actions')==actions
   if not same:progress['integrity_failures'].append({'cell':name,'reason':'exact repeat mismatch','original_hash':orig.get('event_hash'),'repeat_hash':result.get('event_hash')});atomic(progress_path,progress);print('INTEGRITY_FAIL '+name,flush=True);break
  pair=[json.loads(cell_file(app,seed,p).read_text()) for p in ARMS if cell_file(app,seed,p).exists()]
  if len(pair)==2 and len({x['arrival_hash'] for x in pair})!=1:raise RuntimeError(f'arrival mismatch: {app} seed {seed}')
 progress['complete']=(len(progress['finished'])==len(jobs) and not progress['timed_out'] and not progress['failed'] and not progress['integrity_failures']);progress['current']=None;atomic(progress_path,progress)
 print(f'END finished={len(progress["finished"])}/{len(jobs)} complete={progress["complete"]}',flush=True)
if __name__=='__main__':main()
