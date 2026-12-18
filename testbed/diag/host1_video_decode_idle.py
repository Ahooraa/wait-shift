"""Record decode alternatives at first successful enqueue for matched Video traces."""
import json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import simulate_candidate
BASE=ROOT/'results/host-network/outcome-labels/cells/650.vid.s422.high.json';PILOT=ROOT/'results/host-network/joint-candidate-pilot/650.vid.s422.high.json';PREV=ROOT/'results/host-network/video-422-slow-requests';OUT=ROOT/'results/host-network/video-422-decode-idle'

def run(cid):
 bank=json.loads(BASE.read_text());pilot=json.loads(PILOT.read_text());cand=bank['candidates'][0] if cid==0 else next(x for x in pilot['candidates'] if x['id']==cid);ref=pilot['f7_outcome'] if cid==0 else next(x for x in pilot['outcomes'] if x['candidate_id']==cid)
 enqueue0,start0=Sim._enqueue,Sim._start; rows={}
 def enqueue(s,run,k):
  if run.task==0 and run.t_first is None and s.in_window(run.req.t_arr) and s.cnt[run.f,k]>0:
   key=str(run.req.id)
   if key in rows:raise ValueError('duplicate first enqueue')
   options=[]; states=[]
   for node in range(s.N):
    if node==k or s.cnt[run.f,node]<=0:continue
    free=float(s.esc[node]-s.storage_used[node]);idle=int(s._late_idle[node][run.f]);queued=len(s.queue[node][run.f]);available=max(0,idle-queued)
    states.append({'node':int(node),'replicas':int(s.cnt[run.f,node]),'idle':idle,'queued':queued,'free_storage_mb':free,'idle_excess':available,'storage_ok':bool(free>=run.total-1e-9)})
    if free>=run.total-1e-9 and available:
     options.append({'node':int(node),'host':int(s.net.hosts[node]),'free_storage_mb':free,'idle_excess':available,'transfer_s':float(sum(s.net.stt(x,k,node)*s.move_cost for x in run.sizes))})
   rows[key]={'arrival':float(run.req.t_arr),'enqueue':float(s.now),'node':int(k),'host':int(s.net.hosts[k]),'replicas':int(s.cnt[run.f,k]),'idle':int(s._late_idle[k][run.f]),'queued':len(s.queue[k][run.f]),'input_mb':float(run.total),'alternatives':options,'other_nodes':states}
  return enqueue0(s,run,k)
 def start(s,ins,run):
  if run.task==0 and str(run.req.id) in rows:
   x=rows[str(run.req.id)];x.update(wait_s=float(s.now-run.t_first),start_node=int(ins.node),moves=int(run.n_moves))
  return start0(s,ins,run)
 with patch.object(Sim,'_enqueue',enqueue),patch.object(Sim,'_start',start):res=simulate_candidate('650.vid',422,'high',bank,cand)
 for k in ('event_hash','n_completed','n_arrived','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
  if res['metrics'][k]!=ref['metrics'][k]:raise ValueError('outcome mismatch '+k)
 if len(rows)!=res['metrics']['n_completed'] or any('wait_s' not in x for x in rows.values()):raise ValueError('missing enqueue/start')
 previous=json.loads((PREV/f'c{cid}.json').read_text())['requests'];assert set(rows)==set(previous)
 for k,row in rows.items():
  t=previous[k]['tasks']['0'];assert abs(row['wait_s']-(t['start']-t['first_enqueue']))<1e-8 and abs(row['enqueue']-t['first_enqueue'])<1e-8
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/f'c{cid}.json';dest.write_text(json.dumps({'candidate_id':cid,'arrival_hash':bank['arrival_hash'],'metrics':res['metrics'],'rows':rows},allow_nan=False));return dest.name
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=2) as pool:
  for f in as_completed([pool.submit(run,i) for i in (0,4)]):print('finished',f.result(),flush=True)
