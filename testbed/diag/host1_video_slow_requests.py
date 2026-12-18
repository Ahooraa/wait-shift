"""Paired Video requests: start, wait, execution and branch completion."""
import json,sys,math
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import simulate_candidate
BASE=ROOT/'results/host-network/outcome-labels/cells/650.vid.s422.high.json';PILOT=ROOT/'results/host-network/joint-candidate-pilot/650.vid.s422.high.json';OUT=ROOT/'results/host-network/video-422-slow-requests'

def run(cid):
 bank=json.loads(BASE.read_text());pilot=json.loads(PILOT.read_text());cand=bank['candidates'][0] if cid==0 else next(x for x in pilot['candidates'] if x['id']==cid);ref=pilot['f7_outcome'] if cid==0 else next(x for x in pilot['outcomes'] if x['candidate_id']==cid)
 start0,done0=Sim._start,Sim._ev_done;rows={}
 def get(s,r):
  if not s.in_window(r.t_arr):return None
  return rows.setdefault(int(r.id),{'arrival':float(r.t_arr),'tasks':{}})
 def start(s,ins,run):
  row=get(s,run.req)
  if row is not None:
   if run.t_first is None:raise ValueError('task started without first enqueue')
   k=str(run.task)
   if k in row['tasks']:raise ValueError('duplicate task start')
   row['tasks'][k]={'first_enqueue':float(run.t_first),'start':float(s.now),'node':int(ins.node),'host':int(s.net.hosts[ins.node]),'moves':int(run.n_moves)}
  return start0(s,ins,run)
 def done(s,ins,token,c):
  run=ins.run;r=run.req;row=get(s,r)
  if row is not None:
   task=row['tasks'][str(run.task)];task['done']=float(s.now);task['exec_s']=float(s.now-run.t_start)
   if r.left==1:row['makespan']=float(s.now-r.t_arr)
  return done0(s,ins,token,c)
 with patch.object(Sim,'_start',start),patch.object(Sim,'_ev_done',done):result=simulate_candidate('650.vid',422,'high',bank,cand)
 for k in ('event_hash','n_completed','n_arrived','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
  if result['metrics'][k]!=ref['metrics'][k]:raise ValueError('control mismatch '+k)
 if len(rows)!=result['metrics']['n_completed'] or any(set(x['tasks'])!={'0','1','2','3'} or 'makespan' not in x for x in rows.values()):raise ValueError('incomplete trace')
 OUT.mkdir(parents=True,exist_ok=True);p=OUT/f'c{cid}.json';p.write_text(json.dumps({'candidate_id':cid,'arrival_hash':bank['arrival_hash'],'metrics':result['metrics'],'requests':rows},allow_nan=False));return str(p)

def summarize():
 a,b=[json.loads((OUT/f'c{i}.json').read_text()) for i in (0,4)];A=a['requests'];B=b['requests'];assert set(A)==set(B) and a['arrival_hash']==b['arrival_hash'];
 ids=sorted(A);assert all(A[i]['arrival']==B[i]['arrival'] for i in ids)
 n=math.ceil(.01*len(ids));tops=[set(sorted(ids,key=lambda i:(-x[i]['makespan'],int(i)))[:n]) for x in (A,B)];slow=tops[0]|tops[1]
 def vals(x):
  t=x['tasks'];arr=x['arrival'];return np.array([x['makespan'],t['0']['start']-t['0']['first_enqueue'],t['0']['exec_s'],t['1']['done']-arr,t['2']['done']-arr,t['1']['exec_s'],t['2']['exec_s'],max(t['1']['done'],t['2']['done'])-arr,t['1']['start']-t['1']['first_enqueue'],t['2']['start']-t['2']['first_enqueue']])
 names=['makespan','decode_wait','decode_execution','analyse1_completion_from_arrival','analyse2_completion_from_arrival','analyse1_execution','analyse2_execution','later_analyse_completion_from_arrival','analyse1_wait','analyse2_wait']
 def report(group):
  xs=np.stack([vals(A[i]) for i in group]);ys=np.stack([vals(B[i]) for i in group]);ds=ys-xs
  return {'n':len(group),'f7_mean':dict(zip(names,xs.mean(0).tolist())),'candidate_mean':dict(zip(names,ys.mean(0).tolist())),'mean_delta':dict(zip(names,ds.mean(0).tolist())),'median_delta':dict(zip(names,np.median(ds,axis=0).tolist())),'p95_abs_execution_delta_s':float(np.percentile(np.abs(ds[:,[2,5,6]]),95)),'changed_later_branch':sum((A[i]['tasks']['1']['done']>A[i]['tasks']['2']['done'])!=(B[i]['tasks']['1']['done']>B[i]['tasks']['2']['done']) for i in group)}
 out={'n':len(ids),'top_n_each':n,'top_overlap':len(tops[0]&tops[1]),'f7_top':sorted(tops[0],key=int),'candidate_top':sorted(tops[1],key=int),'all':report(ids),'slow_union':report(sorted(slow,key=int)),'f7_slowest':report(sorted(tops[0],key=int)),'candidate_slowest':report(sorted(tops[1],key=int)),'formal_evaluation':False}
 (OUT/'summary.json').write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=2) as pool:
  for f in as_completed([pool.submit(run,i) for i in (0,4)]):print('completed',f.result(),flush=True)
 summarize()
