"""Replay Video 423 F7 and sustained +2 with tick and request tracing."""
import json,sys,tempfile,os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim,IDLE,BUSY,COLD
from testbed.diag import host1_video_decode_sensitivity as base, host1_video_decode_sustained as sustain
SAVED=ROOT/'results/host-network/video-decode-sensitivity';OUT=ROOT/'results/host-network/video-423-queue-trace'

def run(mode):
 saved=json.loads((SAVED/'runs'/f's423.{mode}.json').read_text());adj0,start0,done0=Sim._ev_adjust,Sim._start,Sim._ev_done;ticks=[];req={}
 def row(s,r):
  if not s.in_window(r.t_arr):return None
  return req.setdefault(str(r.id),{'arrival':float(r.t_arr),'tasks':{}})
 def adjust(s,a,b,c):
  if 60<=s.now<960:
   sample={'t':float(s.now)}
   for name,f in [('analyse',0),('decode',1)]:
    states=[ins.state for node in s.inst for ins in node[f]];queue=[len(s.queue[k][f]) for k in range(s.N)]
    sample[name]={'queued':sum(queue),'queued_by_node':queue,'replicas':int(s.cnt[f].sum()),'idle':sum(x==IDLE for x in states),'busy':sum(x==BUSY for x in states),'cold':sum(x==COLD for x in states),'idle_by_node':[sum(ins.state==IDLE for ins in s.inst[k][f]) for k in range(s.N)],'busy_by_node':[sum(ins.state==BUSY for ins in s.inst[k][f]) for k in range(s.N)]}
   ticks.append(sample)
  return adj0(s,a,b,c)
 def start(s,ins,run):
  r=row(s,run.req)
  if r is not None:
   if run.t_first is None or str(run.task) in r['tasks']:raise ValueError('missing first enqueue or repeated task')
   r['tasks'][str(run.task)]={'enqueue':float(run.t_first),'start':float(s.now),'node':int(ins.node),'moves':int(run.n_moves)}
  return start0(s,ins,run)
 def done(s,ins,token,c):
  run=ins.run;r=row(s,run.req)
  if r is not None:
   t=r['tasks'][str(run.task)];t['done']=float(s.now);t['exec']=float(s.now-run.t_start)
   if run.req.left==1:r['makespan']=float(s.now-run.req.t_arr)
  return done0(s,ins,token,c)
 with tempfile.TemporaryDirectory(prefix='dfps-video-trace-') as temp:
  path=Path(temp);(path/'runs').mkdir();os.symlink(SAVED/'banks',path/'banks')
  with patch.object(base,'OUT',path),patch.object(sustain,'OUT',path),patch.object(Sim,'_ev_adjust',adjust),patch.object(Sim,'_start',start),patch.object(Sim,'_ev_done',done):
   if mode=='f7':base.run((423,'f7'))
   else:sustain.run((423,2))
  obtained=json.loads((path/'runs'/f's423.{mode}.json').read_text())
 for k in ('event_hash','n_completed','n_arrived','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
  if saved['result']['metrics'][k]!=obtained['result']['metrics'][k]:raise ValueError('replay mismatch '+k)
 if obtained['arrival_hash']!=saved['arrival_hash'] or len(req)!=saved['result']['metrics']['n_completed'] or any(set(r['tasks'])!={'0','1','2','3'} or 'makespan' not in r for r in req.values()):raise ValueError('request mismatch')
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/f'{mode}.json';dest.write_text(json.dumps({'mode':mode,'metrics':obtained['result']['metrics'],'arrival_hash':obtained['arrival_hash'],'ticks':ticks,'requests':req,'applications':obtained['applications']},allow_nan=False));return dest.name
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=2) as pool:
  for f in as_completed([pool.submit(run,m) for m in ('f7','plus2_sustained')]):print('completed',f.result(),flush=True)
