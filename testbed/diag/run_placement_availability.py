"""Parity-checked recorder on existing native F7 training states."""
import argparse,hashlib,time
import numpy as np
from unittest.mock import patch
from dfps.coverage_placement import validate_layout
from dfps.route_exchange_scorer import estimate
from testbed.diag import host1_outcome_labels as old
from testbed.diag.coverage_placement_preflight import ROOT,read,write
from testbed.diag.run_coverage_placement import verify,result_path,require
from testbed.diag.placement_near_boundary import _track_context,_finish_hashes
from testbed.diag.placement_availability_recorder import snapshot

OUT=ROOT/'output/data-analysis/placement-availability'
CASES={'660.map-reduce':12123,'650.vid':12114,'690.ml':12131,'680.excamera':12108}

def check():
 for line in (OUT/'freeze.sha256').read_text().splitlines():
  h,p=line.split(maxsplit=1);require(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,'frozen input changed')

def run(app):
 check();c=next(c for c in verify()['cases'] if c['case']['app']==app and c['case']['seed']==CASES[app]);a=c['case'];bank=read(ROOT/a['path'])['bank'];key=c['native'];ref=read(result_path(c,key));out=OUT/(app+'.json')
 if out.exists():return
 x=np.asarray(c['layouts'][key]);_,_,make,init,sims,draws=_track_context(app,a['seed'],a['demand'],bank)
 holder={'decision':0,'state':None,'end':None};starts=np.zeros_like(x,dtype=int)
 def setup(app,seed,level):
  sim,adj=init(app,seed,level);decide=adj.decide;run0=adj.run
  def capture(s):
   holder['decision']+=1
   if holder['decision']==a['decision']:
    holder['state']=snapshot(s);holder['prefix']=s._hash.hexdigest()
   return decide(s)
  def capture_end(s):
   if holder['state'] is not None and holder['end'] is None and s.now>=holder['state']['time']+60-1e-8:
    holder['end']=dict(time=s.now,queues=[[len(q) for q in row] for row in s.queue])
   return run0(s)
  adj.decide=capture;adj.run=capture_end;return sim,adj
 original_start=old.Sim._start
 def record_start(s,ins,run):
  if holder['state'] is not None and holder['state']['time']<=s.now<holder['state']['time']+60:
   starts[int(ins.node),int(run.f)]+=1
  return original_start(s,ins,run)
 def valid(layout,target,cur,weights,capacity):require(validate_layout(layout,c['counts'],weights,capacity),'invalid')
 now=time.monotonic()
 with patch.object(old,'make_scenario',make),patch.object(old,'init_sim',setup),patch.object(old.Sim,'_start',record_start):
  res=old.simulate_candidate(app,a['seed'],a['demand'],bank,dict(id=0,layout=x.tolist()),layout_validator=valid)
 require(holder['state'] is not None and holder['end'] is not None,'missing snapshots')
 require(holder['prefix']==bank['decision_hash'],'prefix mismatch')
 require(abs(holder['end']['time']-holder['state']['time']-60)<1e-7,'end callback mismatch')
 require(_finish_hashes(sims[0],draws)==ref['hashes'],'matching failure')
 for name in ('event_hash','p99_makespan','n_completed','n_moved','cold_starts'):
  require(res['metrics'][name]==ref['metrics'][name],name+' mismatch')
 est=estimate(bank['observation'],x,c['counts']); busy=np.asarray(holder['state']['replica_busy']);pred=np.maximum(est['starts']-busy,0.)
 actualq=np.asarray(holder['end']['queues']);guess=est['queue'];
 write(out,dict(case=a,parity=True,prefix=holder['prefix'],decision=holder['state'],end=holder['end'],predicted_starts=pred.tolist(),actual_starts=starts.tolist(),predicted_queues=guess.tolist(),start_error=float(abs(pred-starts).sum()),start_denominator=int(starts.sum()),queue_error=float(abs(guess-actualq).sum()),queue_denominator=int(actualq.sum()),elapsed_s=time.monotonic()-now))
 print(app,'parity passed',round(time.monotonic()-now,1),'start',int(starts.sum()),'queue',int(actualq.sum()),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('app',choices=CASES);run(p.parse_args().app)
