"""Explore mixed full-window traffic targets and initial-interval prediction."""
import hashlib,json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import numpy as np, torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.host1_locality_scorers import load,evaluate,DATA,OUT as OLD
OUT=ROOT/'results/host-network/locality-target-development'

def data():
 rows=load()
 for r in rows:
  key=r['meta']['id']; lab=json.loads((DATA/'labels'/f'{key}.json').read_text()); arrivals=lab['f7_outcome']['metrics']['n_arrived']
  r['abs_per_request']=r['y'][:,2]*r['baseline'][2]/arrivals
  values=[json.loads((OUT/'intervals'/f'{key}.c{i}.json').read_text()) for i in r['ids']]
  b=values[0]; assert all(v['arrival_hash']==b['arrival_hash'] and v['decision_hash']==b['decision_hash'] for v in values)
  r['initial_delta']=np.array([(v['initial_mb']-b['initial_mb'])/60. for v in values]); r['initial_values']=[v['initial_mb'] for v in values]
  r['measurement_delta']=np.array([v['measured_mb']-b['measured_mb'] for v in values])
 return rows

def train(job):
 seed,mode=job; torch.set_num_threads(1); np.random.seed(902); torch.manual_seed(902)
 rows=data(); tr=[r for r in rows if r['meta']['seed']!=seed]; te=[r for r in rows if r['meta']['seed']==seed]
 def target(r):
  return np.c_[r['y'],r['abs_per_request']] if mode=='mixed' else r['y'] if mode=='relative' else r['initial_delta'][:,None]
 scales=np.array([.1,.1,.5,.25] if mode=='mixed' else [.1,.1,.5] if mode=='relative' else [1.],dtype=np.float32)
 X=np.concatenate([r['x']-r['x'][0] for r in tr]);Y=np.concatenate([target(r) for r in tr]);sc=StandardScaler().fit(X); reg=Ridge(alpha=10.).fit(sc.transform(X),Y)
 m=CandidatePlacementScorer(32);m.output[-1]=torch.nn.Linear(32,len(scales));opt=torch.optim.AdamW(m.parameters(),lr=.0003,weight_decay=.001)
 for epoch in range(60):
  m.train()
  for i in np.random.permutation(len(tr)):
   r=tr[i];p=m(r['sample']); p=p-p[:1]; y=torch.as_tensor(target(r),dtype=torch.float32); loss=torch.nn.functional.smooth_l1_loss(p/torch.tensor(scales),y/torch.tensor(scales))
   opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),2.);opt.step()
 m.eval();torch.save({'state_dict':m.state_dict(),'mode':mode,'heldout_seed':seed,'epochs':60},OUT/f'{mode}-transformer-{seed}.pt')
 np.savez(OUT/f'{mode}-ridge-{seed}.npz',mean=sc.mean_,scale=sc.scale_,coef=reg.coef_,intercept=reg.intercept_)
 results=[]
 for r in te:
  with torch.no_grad(): pred=m(r['sample']).numpy();pred-=pred[:1]
  ridge=reg.predict(sc.transform(r['x']-r['x'][0]));ridge-=ridge[:1]
  for name,p in [('graph_set',pred),('feature_ridge',ridge)]:
   result={'condition':r['meta']['id'],'app':r['meta']['app'],'seed':seed,'mode':mode,'model':name,'ids':r['ids'],
           'predictions':p.tolist(),'actual_target':target(r).tolist(),'initial_mb':r['initial_values'],
           'initial_delta_mb_s':r['initial_delta'].tolist(),'measurement_delta_mb':r['measurement_delta'].tolist()}
   if mode in ('mixed','relative'):result['selection']=evaluate(r,p[:,:3].copy())
   results.append(result)
 (OUT/f'{mode}-{seed}.json').write_text(json.dumps(results,indent=2,allow_nan=False));return f'{mode}-{seed}'

def main():
 OUT.mkdir(parents=True,exist_ok=True)
 with ProcessPoolExecutor(max_workers=3) as pool:
  for f in as_completed([pool.submit(train,(seed,mode)) for mode in (sys.argv[1:] or ['mixed','initial','relative']) for seed in (421,422,423)]):print('finished',f.result(),flush=True)
if __name__=='__main__':main()
