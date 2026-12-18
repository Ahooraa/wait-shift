"""Fit registered ranking comparison using completed mover-history banks."""
import json
from pathlib import Path
import numpy as np
import torch
from scipy.stats import spearmanr
from torch.nn import functional as F
from dfps.block_sa_value import tensors,BlockValue,state_arrays,candidate_arrays
from testbed.diag import mover_history_study as study

torch.set_num_threads(1)
OUT=study.OUT

def history_features(obs,layouts):
 h=obs['mover_history']; current=np.asarray(obs['current_layout'],float); x=np.asarray(layouts,float); n,f=current.shape
 trend=np.zeros((n,f)); samples=h['queue_samples']
 if len(samples)>1:
  first,last=samples[0],samples[-1]; dt=last['time']-first['time']
  if dt>0:trend=(np.asarray(last['queues'])-np.asarray(first['queues']))/dt*60
 incoming=np.zeros((n,f));outgoing=np.zeros((n,f));repeat=np.zeros((n,f))
 for move in h['moves']:
  fn=move['function'];incoming[move['destination'],fn]+=1;outgoing[move['source'],fn]+=1
  repeat[move['source'],fn]+=int(move['repeat'])
 removed=np.maximum(current[None]-x,0)
 return np.stack((np.broadcast_to(trend,x.shape),np.broadcast_to(incoming,x.shape),np.broadcast_to(outgoing,x.shape),removed*np.maximum(trend[None],0),removed*(incoming+repeat)[None]),axis=-1)

def graph_inputs(st,obs,x,history):
 values=list(tensors(st,x))
 if history:
  h=history_features(obs,x); values[5]=torch.cat((values[5],torch.as_tensor(np.sign(h)*np.log1p(abs(h)),dtype=torch.float32)),dim=-1)
 return values

def linear(st,obs,x):
 _,base=candidate_arrays(st,x);h=history_features(obs,x);return np.column_stack((base,h.reshape(len(h),-1)))

def rankloss(p,y):
 d=y[:,None]-y[None,:]; mask=d.abs()>.01
 return F.softplus(-torch.sign(d[mask])*(p[:,None]-p[None,:])[mask]).mean() if mask.any() else p.sum()*0

def main():
 reg=study.verify(); sets={k:[] for k in ('train','validation','test')}
 for w in reg['windows']:
  data=study.read(OUT/'banks'/('s%d.json'%w['seed']));obs=data['bank']['observation'];rec=data['records']
  sets[w['split']].append((w,obs,state_arrays(obs),np.asarray([r['layout'] for r in rec]),np.log([r['p99_s'] for r in rec])))
 scores={}
 for history in (False,True):
  models=[]
  for seed in (17,29,43):
   torch.manual_seed(seed);m=BlockValue()
   if history:m.local=torch.nn.Linear(11,64)
   opt=torch.optim.AdamW(m.parameters(),lr=.0003,weight_decay=.001);best=float('inf');saved=None;stale=0
   for epoch in range(60):
    m.train()
    for i in torch.randperm(len(sets['train'])).tolist():
     _,obs,st,x,y=sets['train'][i];yy=torch.tensor(y,dtype=torch.float32);p=m(graph_inputs(st,obs,x,history));loss=rankloss(p,yy)+.05*F.smooth_l1_loss(p-p.mean(),yy-yy.mean());opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1);opt.step()
    m.eval()
    with torch.no_grad():val=np.mean([rankloss(m(graph_inputs(st,obs,x,history)),torch.tensor(y,dtype=torch.float32)).item() for _,obs,st,x,y in sets['validation']])
    if val<best-1e-6:best=val;saved={k:v.detach().clone() for k,v in m.state_dict().items()};stale=0
    else:stale+=1
    if stale>=12:break
   m.load_state_dict(saved);m.eval();models.append(m);torch.save(saved,OUT/f'graph-{int(history)}-{seed}.pt')
  scores['graph_history' if history else 'graph_base']=lambda st,obs,x,models=models,history=history:np.mean([m(graph_inputs(st,obs,x,history)).detach().numpy() for m in models],axis=0)
 X=np.concatenate([linear(st,obs,x) for _,obs,st,x,y in sets['train']]);Y=np.concatenate([y for _,obs,st,x,y in sets['train']]);mean=X.mean(0);std=X.std(0);std[std<1e-8]=1;Z=(X-mean)/std;beta=np.linalg.solve(Z.T@Z+10*np.eye(Z.shape[1]),Z.T@(Y-Y.mean()));scores['ridge_history']=lambda st,obs,x:((linear(st,obs,x)-mean)/std)@beta+Y.mean()
 result={}
 for split,rows in sets.items():
  result[split]=[]
  for w,obs,st,x,y in rows:
   item={'row':w['row'],'seed':w['seed'],'history_moves':len(obs['mover_history']['moves']),'queue_samples':len(obs['mover_history']['queue_samples'])}
   for name,fn in scores.items():
    p=fn(st,obs,x);rho=spearmanr(p,y).statistic;item[name]={'spearman':float(rho) if np.isfinite(rho) else None,'regret_percent':float(100*np.expm1(y[np.argmin(p)]-min(y)))}
   result[split].append(item)
 study.save(OUT/'comparison.json',result)
 print(json.dumps(result['test']),flush=True)
if __name__=='__main__':main()
