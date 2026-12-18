import json,sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from testbed.diag import block_sa_surrogate_study as s
from dfps.block_sa_value import tensors,BlockValue,candidate_arrays
import numpy as np, torch
from scipy.stats import spearmanr
from torch.nn import functional as F
out=Path('results/host-network/outcome-window-study/surrogate-ranking-followup')
spec=s.verify(); sets={k:s.banks(spec,k) for k in ('train','validation','test')}
def extra(st,x):
 c,q,cap,func,*_=st
 x=np.asarray(x); delta=x-c
 lost=q[None]*((c[None]>0)&(x==0)); removed=q[None]*np.maximum(-delta,0); backlog=q[None]/(1+x)
 return np.stack((lost,removed,backlog),axis=-1)
def inputs(st,x,add):
 t=list(tensors(st,x))
 if add: t[5]=torch.cat((t[5],torch.tensor(np.log1p(extra(st,x)),dtype=torch.float32)),dim=-1)
 return t
def loss(pred,y):
 d=y[:,None]-y[None,:]; mask=d.abs()>.01
 return F.softplus(-torch.sign(d[mask])*(pred[:,None]-pred[None,:])[mask]).mean() if mask.any() else pred.sum()*0
scores={}
for add in (False,True):
 models=[]
 for seed in (17,29,43):
  torch.manual_seed(seed); m=BlockValue()
  if add: m.local=torch.nn.Linear(9,64)
  opt=torch.optim.AdamW(m.parameters(),lr=.0003,weight_decay=.001); best=float('inf'); weights=None; stale=0
  for epoch in range(60):
   m.train()
   for i in torch.randperm(len(sets['train'])).tolist():
    _,_,st,x,y,_=sets['train'][i]; yy=torch.tensor(y,dtype=torch.float32); p=m(inputs(st,x,add)); l=loss(p,yy)+.05*F.smooth_l1_loss(p-p.mean(),yy-yy.mean()); opt.zero_grad();l.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1);opt.step()
   m.eval()
   with torch.no_grad(): v=np.mean([loss(m(inputs(st,x,add)),torch.tensor(y,dtype=torch.float32)).item() for _,_,st,x,y,_ in sets['validation']])
   if v<best-1e-6: best=v;weights={k:v.detach().clone() for k,v in m.state_dict().items()};stale=0
   else: stale+=1
   if stale>=12:break
  m.load_state_dict(weights);m.eval();models.append(m)
  torch.save(weights,out/f'graph-{int(add)}-{seed}.pt')
 scores['graph_plus' if add else 'graph_base']=lambda st,x,models=models,add=add: np.mean([m(inputs(st,x,add)).detach().numpy() for m in models],axis=0)
def linear(st,x):
 _,base=candidate_arrays(st,x); z=extra(st,x); return np.column_stack((base,z.sum((1,2))))
X=np.concatenate([linear(st,x) for _,_,st,x,y,_ in sets['train']]); Y=np.concatenate([y for _,_,st,x,y,_ in sets['train']]); mean=X.mean(0);std=X.std(0);std[std<1e-8]=1; Z=(X-mean)/std; beta=np.linalg.solve(Z.T@Z+10*np.eye(Z.shape[1]),Z.T@(Y-Y.mean())); scores['ridge_plus']=lambda st,x: ((linear(st,x)-mean)/std)@beta+Y.mean()
result={}
for split,bank in sets.items():
 result[split]=[]
 for e,b,st,x,y,_ in bank:
  item={'row':e['row'],'seed':e['seed'],'decision':e['decision']}
  for name,fn in scores.items():
   p=fn(st,x); rho=spearmanr(p,y).statistic; item[name]={'spearman':float(rho) if np.isfinite(rho) else None,'regret_percent':float(100*np.expm1(y[np.argmin(p)]-min(y)))}
  result[split].append(item)
(out/'results.json').write_text(json.dumps(result,indent=2))
for split,rows in result.items():
 print(split,[(name,round(np.nanmean([r[name]['spearman'] if r[name]['spearman'] is not None else np.nan for r in rows]),3),round(np.mean([r[name]['regret_percent'] for r in rows]),2)) for name in scores])
print('test',json.dumps(result['test']))
