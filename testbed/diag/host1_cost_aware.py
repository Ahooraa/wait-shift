"""Own-state cost-aware placement pilot using persistence or frozen demand model."""
import argparse,hashlib,json,sys,time
from pathlib import Path
from unittest.mock import patch
import numpy as np, torch
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.sim_sweep import one
from testbed.diag.hsp_record import snapshot,validate_actions
from testbed.diag.hsp_explore import exchange
from testbed.diag.host1_transformer_designs import DemandModel,job,APPS,OUT

def run(app,seed):
 torch.set_num_threads(1);model=DemandModel();model.load_state_dict(torch.load(OUT/'demand.pt',map_location='cpu',weights_only=True));model.eval();outputs={}
 for mode in ('f7','persistence','demand'):
  events=[];rows=[];stats=[];simbox=[];enq=Sim._enqueue
  def observed(sim,run,k):
   if run.t_first is None and sim.cnt[run.f,k]>0:events.append((float(sim.now),int(k),int(run.f)))
   return enq(sim,run,k)
  def record(sim,current,target,wf_rate,fn_rate,actions):
   if not simbox:simbox.append(sim)
   validate_actions(current,target,actions,sim.sc.fw,sim.sc.ecc);row=snapshot(sim,current,target,wf_rate,fn_rate);past=np.zeros((sim.N,sim.F),dtype=int)
   for t,k,f in events:
    if sim.now-60<=t<sim.now:past[k,f]+=1
   row['past']=past.tolist();rows.append(row)
  def place(sim,target):
   start=time.perf_counter();chosen=target
   if sim.in_window(sim.now) and mode!='f7':
    row=rows[-1]
    with torch.no_grad():pred=np.asarray(row['past'],float) if mode=='persistence' else np.expm1(model(row).numpy())
    weights=sim.sc.fw;capacity=sim.sc.ecc;work=pred*sim.exec_time[None,:];scale=np.maximum(work.max(axis=0),1e-9);util=work/scale
    cand=exchange(target,weights,capacity,util)
    # Score entire layouts with predicted service pressure, dependency traffic,
    # and replica additions from the actual current state, all in seconds.
    def cost(x):
     cap=np.maximum(x,1); service=float(np.sum(work/cap)); network=0.
     for wf in sim.sc.workflows:
      for (u,v),size in wf.ss.items():
       a,b=wf.ft[u],wf.ft[v];dist=np.maximum(pred[:,a],0.);dist=dist/max(dist.sum(),1e-9);rep=x[:,b]/max(x[:,b].sum(),1);network+=float(size*dist@sim.net.h@rep/sim.net.bw)
     change=float(np.maximum(x-sim.cnt.T,0).sum());return service+network+change*float(np.mean(sim.cold_start))
    if cost(cand)<cost(target)-1e-9:chosen=cand
   if (chosen<0).any() or not np.array_equal(chosen.sum(axis=0),target.sum(axis=0)) or (chosen@sim.sc.fw>sim.sc.ecc+1e-9).any():raise ValueError('invalid placement')
   stats.append({'time':float(sim.now),'counts':chosen.sum(axis=0).tolist(),'changed':not np.array_equal(chosen,target),'wall_s':time.perf_counter()-start});return chosen
  with patch.object(Sim,'_enqueue',observed):res=one(job(app,seed),placement_recorder=record,placement_policy=place)
  res['arrival_hash']=hashlib.sha256(json.dumps(simbox[0].sc.arrivals,separators=(',',':')).encode()).hexdigest();res['decisions']=stats;outputs[mode]=res
 if len({r['arrival_hash'] for r in outputs.values()})!=1:raise ValueError('arrival mismatch')
 return {'app':app,'seed':seed,'arms':outputs}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('app',choices=APPS);p.add_argument('seed',type=int);a=p.parse_args();print('RESULT_JSON='+json.dumps(run(a.app,a.seed)),flush=True)
