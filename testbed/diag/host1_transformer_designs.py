"""Exploratory HOST-1 demand-prediction and direct-layout transformer pilots."""
import argparse,hashlib,json,sys,time
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.hsp import PlacementModel
from dfps.sim import Sim
from testbed.sim_sweep import one
from testbed.diag.hsp_record import snapshot,validate_actions
from testbed.diag.hsp_imitation import features,labels,greedy
from testbed.diag.hsp_explore import exchange
PROFILE='testbed/network_profiles/host1-lan-120.json'
OUT=ROOT/'results/host-network/transformer-designs'
APPS=('690.ml','660.map-reduce','650.vid','680.excamera')
TRAIN=(401,402); VAL=(403,); TEST=(404,405,406,407)

class DemandModel(nn.Module):
    def __init__(self,width=32):
        super().__init__();self.encoder=PlacementModel(width);self.query=nn.Linear(width,width);self.past=nn.Linear(1,1);self.scale=width**-.5
        nn.init.zeros_(self.query.weight);nn.init.zeros_(self.query.bias);nn.init.zeros_(self.past.weight);nn.init.zeros_(self.past.bias)
    def forward(self,row):
        fn,nodes=self.encoder.encode(features(row));past=torch.tensor(row['past'],dtype=torch.float32)
        return torch.clamp(torch.log1p(past)+(nodes@self.query(fn).T)*self.scale+self.past(torch.log1p(past)[...,None]).squeeze(-1),min=0.,max=8.)

def job(app,seed):return ('frozen7',app,seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE)

def collect(app,seed):
    events=[];rows=[]; simbox=[]; enq=Sim._enqueue
    def observed(sim,run,k):
        if run.t_first is None and sim.cnt[run.f,k]>0:events.append((float(sim.now),int(k),int(run.f)))
        return enq(sim,run,k)
    def record(sim,current,target,wf_rate,fn_rate,actions):
        if not simbox:simbox.append(sim)
        validate_actions(current,target,actions,sim.sc.fw,sim.sc.ecc)
        row=snapshot(sim,current,target,wf_rate,fn_rate);row['actions']=actions;row['measured']=bool(sim.in_window(sim.now))
        past=np.zeros((sim.N,sim.F),dtype=int)
        for t,k,f in events:
            if sim.now-60.<=t<sim.now:past[k,f]+=1
        row['past']=past.tolist();rows.append(row)
    with patch.object(Sim,'_enqueue',observed):result=one(job(app,seed),placement_recorder=record)
    end={'680.excamera':1080.}.get(app,960.)
    for row in rows:
        row['horizon_s']=min(60.,max(0.,end-row['time']))
        future=np.zeros((len(row['capacity']),len(row['functions'])),dtype=int)
        for t,k,f in events:
            if row['time']<=t<min(row['time']+60.,end):future[k,f]+=1
        row['future']=future.tolist()
    result['arrival_hash']=hashlib.sha256(json.dumps(simbox[0].sc.arrivals,separators=(',',':')).encode()).hexdigest()
    return {'app':app,'seed':seed,'result':result,'rows':rows}

def path(app,seed):return OUT/'cells'/f'{app}.s{seed}.json'
def load_rows(seeds):
    return [row for app in APPS for seed in seeds for row in json.loads(path(app,seed).read_text())['rows'] if row['measured'] and row['horizon_s']>=60.]

def train():
    torch.set_num_threads(1);torch.manual_seed(441);train_rows=load_rows(TRAIN);val_rows=load_rows(VAL)
    demand=DemandModel();direct=PlacementModel(width=32);od=torch.optim.AdamW(demand.parameters(),lr=.0005);oi=torch.optim.AdamW(direct.parameters(),lr=.0005)
    losses=[]
    for epoch in range(8):
        demand.train();direct.train();ld=[];li=[]
        for i in torch.randperm(len(train_rows)).tolist():
            row=train_rows[i]; truth=torch.log1p(torch.tensor(row['future'],dtype=torch.float32))
            od.zero_grad(set_to_none=True);loss=F.smooth_l1_loss(demand(row),truth);loss.backward();torch.nn.utils.clip_grad_norm_(demand.parameters(),1.);od.step();ld.append(float(loss.detach()))
            packed=labels(row)
            if packed is not None:
                *args,target=packed;oi.zero_grad(set_to_none=True);loss2=F.cross_entropy(direct.logits(direct.encode(features(row)),*args),target);loss2.backward();torch.nn.utils.clip_grad_norm_(direct.parameters(),1.);oi.step();li.append(float(loss2.detach()))
        losses.append({'epoch':epoch+1,'demand':float(np.mean(ld)),'imitation':float(np.mean(li))})
    demand.eval();direct.eval();pred=[];naive=[];correct=total=0
    with torch.no_grad():
        for row in val_rows:
            truth=np.array(row['future']); past=np.array(row['past']); y=np.expm1(demand(row).numpy()); pred.append(float(np.abs(y-truth).mean()));naive.append(float(np.abs(past-truth).mean()))
            packed=labels(row)
            if packed is not None:
                *args,target=packed; p=direct.logits(direct.encode(features(row)),*args).argmax(dim=-1);correct+=int((p==target).sum());total+=len(target)
    OUT.mkdir(parents=True,exist_ok=True);torch.save(demand.state_dict(),OUT/'demand.pt');torch.save(direct.state_dict(),OUT/'direct.pt')
    report={'train_snapshots':len(train_rows),'validation_snapshots':len(val_rows),'epochs':8,'losses':losses,'validation_future_count_mae':float(np.mean(pred)),'validation_persistence_mae':float(np.mean(naive)),'validation_imitation_correct':correct,'validation_imitation_actions':total}
    (OUT/'training.json').write_text(json.dumps(report,indent=2));return report

def evaluate(app,seed):
    torch.set_num_threads(1);demand=DemandModel();direct=PlacementModel(width=32)
    demand.load_state_dict(torch.load(OUT/'demand.pt',map_location='cpu',weights_only=True));direct.load_state_dict(torch.load(OUT/'direct.pt',map_location='cpu',weights_only=True));demand.eval();direct.eval()
    ref=json.loads(path(app,seed).read_text());reference=ref['rows'];outputs={}
    for mode in ('persistence','demand','direct'):
        events=[];rows=[];stats=[];simbox=[];enq=Sim._enqueue
        def observed(sim,run,k):
            if run.t_first is None and sim.cnt[run.f,k]>0:events.append((float(sim.now),int(k),int(run.f)))
            return enq(sim,run,k)
        def record(sim,current,target,wf_rate,fn_rate,actions):
            if not simbox:simbox.append(sim)
            validate_actions(current,target,actions,sim.sc.fw,sim.sc.ecc);row=snapshot(sim,current,target,wf_rate,fn_rate);row['actions']=actions
            past=np.zeros((sim.N,sim.F),dtype=int)
            for t,k,f in events:
                if sim.now-60<=t<sim.now:past[k,f]+=1
            row['past']=past.tolist();rows.append(row)
        def place(sim,target):
            refrow=reference[len(stats)];row=rows[-1]
            if abs(refrow['time']-sim.now)>1e-9:raise ValueError('layout time mismatch')
            fixed=np.asarray(refrow['target_layout']); count_fallback=not np.array_equal(target.sum(axis=0),fixed.sum(axis=0)); base=fixed if count_fallback else target; start=time.perf_counter();fallback=False
            if not sim.in_window(sim.now):chosen=fixed
            elif mode=='direct':
                if count_fallback:chosen=fixed;fallback=True
                else:
                    with torch.no_grad():chosen,fallback=greedy(direct,row,direct.encode(features(row)))
            else:
                with torch.no_grad(): pred=np.asarray(row['past'],float) if mode=='persistence' else np.expm1(demand(row).numpy())
                work=pred*np.array([f.exec_time for f in sim.sc.functions])[None,:]; denom=np.maximum(work.max(axis=0),1e-9);utility=work/denom
                chosen=exchange(base,sim.sc.fw,sim.sc.ecc,utility)
            if (chosen<0).any() or not np.array_equal(chosen.sum(axis=0),fixed.sum(axis=0)) or (chosen@sim.sc.fw>sim.sc.ecc+1e-9).any():raise ValueError('invalid layout')
            stats.append({'time':float(sim.now),'count_fallback':bool(count_fallback),'direct_fallback':bool(fallback),'changed':not np.array_equal(chosen,base),'wall_s':time.perf_counter()-start})
            return chosen
        with patch.object(Sim,'_enqueue',observed):result=one(job(app,seed),placement_recorder=record,placement_policy=place)
        result['arrival_hash']=hashlib.sha256(json.dumps(simbox[0].sc.arrivals,separators=(',',':')).encode()).hexdigest()
        baseline=ref['result']
        for k in ('arrival_hash','n_arrived','capacity_model','capacity_total','rho_effective','n_nodes'):
            if baseline[k]!=result[k]:raise ValueError('scenario mismatch '+k)
        if len(stats)!=len(reference):raise ValueError('decision count mismatch')
        result['decisions']=stats;outputs[mode]=result
    return {'app':app,'seed':seed,'f7':ref['result'],'arms':outputs}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=('collect','train','evaluate'));parser.add_argument('--app',choices=APPS);parser.add_argument('--seed',type=int);args=parser.parse_args()
    if args.command=='train':out=train()
    elif args.command=='collect':out=collect(args.app,args.seed)
    else:out=evaluate(args.app,args.seed)
    print('RESULT_JSON='+json.dumps(out),flush=True)
