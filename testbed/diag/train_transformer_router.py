"""Fit a small graph/set router to training-only same-state counterfactual labels."""
import json, sys
from pathlib import Path
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from testbed.diag.host1_routing_headroom import scenario

OUT=ROOT/'results/host-network/transformer-router-v1'; LABEL_DIR=OUT/'counterfactual-labels'; TRAIN=OUT/'training'; MODEL_DIR=OUT/'prototype'
APPS=('690.ml','660.map-reduce')

def graph_for(app,seed):
 sc,_,_=scenario(app,seed); n=len(sc.functions)
 edge=np.zeros((n,n),dtype=np.float32)
 indeg=np.zeros(n);outdeg=np.zeros(n)
 for wf in sc.workflows:
  for (u,v),size in wf.ss.items():edge[wf.ft[u],wf.ft[v]]+=float(size)
 indeg=(edge>0).sum(0);outdeg=(edge>0).sum(1)
 funcs=np.array([[f.exec_time,f.cold_start,float(sc.fw[i]),indeg[i],outdeg[i]] for i,f in enumerate(sc.functions)],np.float32)
 return funcs,edge

class GraphBlock(nn.Module):
 def __init__(self,d=32,h=4):
  super().__init__();self.h=h;self.d=d;self.qkv=nn.Linear(d,3*d);self.rel=nn.Embedding(4,h);self.proj=nn.Linear(d,d);self.n1=nn.LayerNorm(d);self.ff=nn.Sequential(nn.Linear(d,2*d),nn.GELU(),nn.Linear(2*d,d));self.n2=nn.LayerNorm(d)
 def forward(self,x,edge):
  b,n,d=x.shape;q,k,v=self.qkv(x).chunk(3,-1);q=q.view(b,n,self.h,d//self.h).transpose(1,2);k=k.view(b,n,self.h,d//self.h).transpose(1,2);v=v.view(b,n,self.h,d//self.h).transpose(1,2)
  rel=torch.zeros((n,n),device=x.device,dtype=torch.long);rel[edge>0]=1;rel[(edge>0).T]=2;rel[(edge>0)&(edge>0).T]=3
  bias=self.rel(rel).permute(2,0,1)[None]
  a=torch.softmax(q@k.transpose(-1,-2)/(d//self.h)**.5+bias,dim=-1)
  z=(a@v).transpose(1,2).reshape(b,n,d);x=self.n1(x+self.proj(z));return self.n2(x+self.ff(x))

class RouterRanker(nn.Module):
 def __init__(self,d=32):
  super().__init__();self.fn=nn.Sequential(nn.Linear(5,d),nn.GELU(),nn.Linear(d,d));self.graph=nn.ModuleList([GraphBlock(d),GraphBlock(d)])
  self.query=nn.Linear(d,d);self.cand=nn.Sequential(nn.Linear(9,d),nn.GELU(),nn.Linear(d,d));self.setatt=nn.MultiheadAttention(d,4,batch_first=True);self.setnorm=nn.LayerNorm(d);self.pool=nn.Sequential(nn.Linear(d,d),nn.GELU());self.out=nn.Sequential(nn.Linear(3*d,d),nn.GELU(),nn.Linear(d,2))
 def forward(self,funcs,edge,task,candidates):
  g=self.fn(funcs[None]);
  for layer in self.graph:g=layer(g,edge)
  q=self.query(g[0,task]);c=self.cand(candidates[None]);c=self.setnorm(c+self.setatt(c,c,c,need_weights=False)[0]);pool=self.pool(c.mean(1))[0]
  q=q.expand(c.shape[1],-1);p=pool.expand(c.shape[1],-1)
  return self.out(torch.cat((q,c[0],p),dim=-1))

def main():
 torch.set_num_threads(1);torch.manual_seed(29);np.random.seed(29)
 reservation=json.loads((OUT/'seed-reservation.json').read_text());train_seeds=set(reservation['training_seeds']);
 selection=json.loads((OUT/'counterfactual-selection.json').read_text())
 selection_map={(x['app'],int(x['seed']),x['kind'],int(x['request']),int(x['task'])):x for x in selection['states']}
 rows=[]
 for p in sorted(LABEL_DIR.glob('*.labels.json')):
  x=json.loads(p.read_text());
  if x['seed'] not in train_seeds:raise RuntimeError('evaluation seed found in training labels')
  if not x['outcomes'] or len(x['outcomes'])!=4:raise RuntimeError('incomplete counterfactual panel')
  base=next(y for y in x['outcomes'] if y['node']==x['f7_node']); ex=next(z for z in x['outcomes'] if z['node']==x['f7_node'])
  train_meta=TRAIN/f"{x['app']}.s{x['seed']}.jsonl"
  # Locate the exact decision snapshot by request/task identity.
  snap=None
  with train_meta.open() as stream:
   for line in stream:
    row=json.loads(line)
    if row['kind']==x['decision']['kind'] and row['request']==x['decision']['request'] and row['task']==x['decision']['task']:
     snap=row;break
  if snap is None:raise RuntimeError('decision snapshot missing')
  funcs,edge=graph_for(x['app'],x['seed']);sr=selection_map[(x['app'],int(x['seed']),x['decision']['kind'],int(x['decision']['request']),int(x['decision']['task']))];pred={int(z['node']):z for z in sr['_predicted_scores']}
  targets=[];joint_targets=[];candidate_features=[]
  for outcome in x['outcomes']:
   c=next(z for z in snap['candidates'] if int(z['node'])==int(outcome['node']))
   ps=pred[int(outcome['node'])]
   # node, queue pressure, replica state, capacity/storage, transfer, baseline marker
   candidate_features.append([c['node']/9.,np.log1p(c['queue']),np.log1p(c['replicas']),np.log1p(c['idle']),np.log1p(c['busy_or_cold']),np.log1p(max(0,c['free_weight'])),np.log1p(max(0,c['free_storage'])),np.log1p(c['transfer_s']*1000.),float(c['node']==x['f7_node'])])
   targets.append([np.log(max(outcome['mean'],1e-12)/max(base['mean'],1e-12)),np.log(max(outcome['p99'],1e-12)/max(base['p99'],1e-12))])
   joint_targets.append(float(targets[-1][0] < 0 and targets[-1][1] < 0))
  rows.append((x['app'],x['seed'],int(snap['function']),funcs,edge,np.asarray(candidate_features,np.float32),np.asarray(targets,np.float32),np.asarray(joint_targets,np.float32),x['f7_node'],[z['node'] for z in x['outcomes']]))
 if len(rows)!=16:raise RuntimeError(f'expected 16 registered training states, got {len(rows)}')
 # Scale the two continuous targets using training labels only. The decision
 # head is trained directly for joint improvement, not inferred from two tiny
 # uncalibrated regression outputs.
 yall=np.concatenate([r[6] for r in rows],axis=0)
 yscale=np.maximum(yall.std(axis=0),1e-6).astype(np.float32)
 positives=sum(int(r[7].sum()) for r in rows);negatives=sum(len(r[7])-int(r[7].sum()) for r in rows)
 if positives==0 or negatives==0:raise RuntimeError('training labels need both joint wins and non-wins')
 model=RouterRanker();model.out[-1]=nn.Linear(model.out[-1].in_features,3)
 opt=torch.optim.AdamW(model.parameters(),lr=0.002,weight_decay=1e-4);losses=[]
 for epoch in range(300):
  model.train();order=np.random.permutation(len(rows));ls=[]
  for i in order:
   _,_,task,funcs,edge,cands,y,joint_y,_,_=rows[i]
   pred=model(torch.tensor(funcs),torch.tensor(edge),task,torch.tensor(cands))
   yt=torch.tensor(y); jy=torch.tensor(joint_y)
   reg=F.smooth_l1_loss(pred[:,:2]/torch.tensor(yscale),yt/torch.tensor(yscale))
   # Equal positive/negative weight within each state prevents common
   # no-improvement candidates from drowning out the useful positive labels.
   bce=F.binary_cross_entropy_with_logits(pred[:,2],jy,reduction='none')
   pos=jy>0.5;neg=~pos
   class_loss=(bce[pos].mean()+bce[neg].mean())/2 if pos.any() else bce.mean()
   rank=F.softplus(-(pred[pos,2,None]-pred[neg,2][None,:])).mean() if pos.any() and neg.any() else pred[:,2].sum()*0
   loss=0.2*reg+class_loss+0.5*rank
   opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step();ls.append(float(loss.detach()))
  losses.append(float(np.mean(ls)))
 model.eval();report=[];joint=[];regret=[];candidate_correct=[];state_recall=[];false_positive_states=0;chosen_alt=0
 with torch.no_grad():
  for app,seed,task,funcs,edge,cands,y,joint_y,f7,nodes in rows:
   p=model(torch.tensor(funcs),torch.tensor(edge),task,torch.tensor(cands)).numpy();fidx=nodes.index(f7)
   select=[j for j,n in enumerate(nodes) if n!=f7 and 1/(1+np.exp(-float(p[j,2])))>=0.5]
   chosen=max(select,key=lambda j:float(p[j,2])) if select else fidx
   if chosen!=fidx:chosen_alt+=1
   actual=np.asarray(y);fidx=nodes.index(f7);joint_wins=[j for j in range(len(nodes)) if actual[j,0]<0 and actual[j,1]<0]
   candidate_correct.extend((np.asarray(p[:,2])>0).astype(int)==joint_y.astype(int))
   state_recall.append(bool(select) if joint_wins else not bool(select))
   if select and not joint_wins:false_positive_states+=1
   joint.append(bool(chosen in joint_wins) if joint_wins else chosen==fidx)
   regret.append(float(actual[chosen].sum()-actual[fidx].sum()))
   report.append({'app':app,'seed':seed,'f7_node':f7,'predicted_choice':nodes[chosen],'selected_alternatives':[nodes[j] for j in select],'actual_log_ratios_by_candidate':actual.tolist(),'predicted_mean_p99_and_joint_logits':p.tolist(),'joint_win_candidates':[nodes[j] for j in joint_wins]})
 out={'objective':'training-standardized mean/P99 regression + per-state balanced joint-win BCE + pairwise joint-win ranking','decision_rule':'choose highest joint-win probability among non-F7 candidates when sigmoid(logit) >= 0.5; otherwise keep F7','threshold':0.5,'training_states':len(rows),'candidate_outcomes':sum(len(r[5]) for r in rows),'joint_win_candidates':positives,'non_joint_candidates':negatives,'epochs':300,'initial_loss':losses[0],'final_loss':losses[-1],'joint_win_state_count':sum(bool(np.asarray(r[7]).any()) for r in rows),'selected_alternatives':chosen_alt,'selected_joint_or_f7_rate':float(np.mean(joint)),'training_state_detection_rate':float(np.mean(state_recall)),'training_candidate_accuracy':float(np.mean(candidate_correct)),'false_positive_states':false_positive_states,'mean_training_pairwise_regret_vs_f7_logratio_sum':float(np.mean(regret)),'training_seed_ids':sorted(train_seeds),'evaluation_data_opened':False,'states':report}
 MODEL_DIR.mkdir(parents=True,exist_ok=True);torch.save(model.state_dict(),MODEL_DIR/'router_ranker.pt');(MODEL_DIR/'train_report.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k!='states'},indent=2))
if __name__=='__main__':main()
