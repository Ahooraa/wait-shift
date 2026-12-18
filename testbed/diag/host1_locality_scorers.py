"""Trace-grouped exploratory comparison of candidate locality scorers."""
import hashlib, json, random, sys
from pathlib import Path
import numpy as np
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features

DATA = ROOT / 'results/host-network/joint-candidate-pilot'
OUT = ROOT / 'results/host-network/locality-scorer-development'
SCALE = np.array([.1, .1, .5], dtype=np.float32)

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def engineered(row, layouts):
    """Past-only workload rates, queue distribution and host/node co-location."""
    cur = np.asarray(row['current_layout'], float); target = np.asarray(row['target_layout'], float)
    groups = np.asarray(row['node_to_machine']); q = np.asarray(row['queues'], float)
    hist = np.asarray(row['arrival_history_4s'], float).sum(axis=0)
    edges = []
    for w in row['workflows']:
        for a,b,size in w['edges']:
            edges.append((w['functions'][a],w['functions'][b],size*w['rate']))
    all_features = []
    for x in np.asarray(layouts, float):
        vals = [np.abs(x-target).sum(), np.abs(x-cur).sum(), np.square(x-target).sum(),
                (x*q).sum(), (x*hist[:,None]).sum(), np.square(x.sum(axis=1)).sum()]
        for mode in (0,1):
            overlap=0.; traffic=0.
            for a,b,w in edges:
                if mode == 0: aa,bb=x[:,a],x[:,b]
                else:
                    aa=np.array([x[groups==g,a].sum() for g in np.unique(groups)])
                    bb=np.array([x[groups==g,b].sum() for g in np.unique(groups)])
                aa=aa/max(aa.sum(),1); bb=bb/max(bb.sum(),1)
                overlap+=w*np.minimum(aa,bb).sum(); traffic+=w*np.dot(aa,bb)
            vals.extend((overlap,traffic))
        all_features.append(vals)
    return np.asarray(all_features)

def load():
    manifest=json.loads((DATA/'manifest.json').read_text()); result=[]
    assert manifest['status']=='complete'
    for c in manifest['conditions']:
        assert c['split']=='train' and c['seed'] in (421,422,423)
        for f in c['files'].values(): assert sha(DATA/f['path']) == f['sha256']
        inp=json.loads((DATA/c['files']['inputs']['path']).read_text())
        lab=json.loads((DATA/c['files']['labels']['path']).read_text())
        layouts=[a['layout'] for a in inp['candidates']]; ids=[a['id'] for a in inp['candidates']]
        assert ids[0]==0 and len(set(ids))==len(ids)
        base=lab['f7_outcome']; outcomes={x['candidate_id']:x for x in lab['outcomes']}; outcomes[0]=base
        assert set(ids)==set(outcomes) and all(outcomes[i]['eligible_for_training'] for i in ids)
        def metric(x): return np.array([x['metrics']['avg_makespan'],x['metrics']['p99_makespan'],x['resources']['cross_host_mb']],float)
        baseline=metric(base); assert (baseline>0).all()
        y=np.stack([(metric(outcomes[i])-baseline)/baseline for i in ids]); assert np.allclose(y[0],0)
        result.append(dict(meta=c, ids=ids, sample=candidate_features(inp['observation'], layouts),
                           x=engineered(inp['observation'], layouts), y=y, baseline=baseline))
    assert len(result)==18
    return result

def evaluate(row,pred):
    pred=pred-pred[0]; pred[0]=0
    eligible=np.where((pred[:,0]<=.02)&(pred[:,1]<=.02)&(pred[:,2]<0))[0]
    i=int(eligible[np.argmin(pred[eligible,2])]) if len(eligible) else 0
    y=row['y']; valid=(y[:,0]<=.02)&(y[:,1]<=.02)&(y[:,2]<0)
    n=len(y); pairs=[(a,b) for a in range(n) for b in range(a+1,n) if abs(y[a,2]-y[b,2])>1e-10]
    return {'condition':row['meta']['id'],'app':row['meta']['app'],'seed':row['meta']['seed'],
            'ids':row['ids'],'predicted_deltas':pred.tolist(),'actual_deltas':y.tolist(),
            'selected_id':row['ids'][i],'selected_actual_delta':y[i].tolist(),
            'safe_saving':bool(i and valid[i]),'unsafe':bool(i and (y[i,0]>.02 or y[i,1]>.02)),
            'traffic_increase':bool(i and y[i,2]>0),'opportunity':bool(valid.any()),
            'missed_opportunity':bool(valid.any() and not (i and valid[i])),
            'traffic_pairs':len(pairs),'traffic_pairs_correct':int(sum((pred[a,2]-pred[b,2])*(y[a,2]-y[b,2])>0 for a,b in pairs))}

def main():
    torch.set_num_threads(1); random.seed(902); np.random.seed(902); torch.manual_seed(902)
    rows=load(); OUT.mkdir(parents=True,exist_ok=True); output=[]
    for seed in (421,422,423):
        train=[r for r in rows if r['meta']['seed']!=seed]; test=[r for r in rows if r['meta']['seed']==seed]
        assert len(train)==12 and len(test)==6
        X=np.concatenate([r['x']-r['x'][0] for r in train]); Y=np.concatenate([r['y'] for r in train])
        scaler=StandardScaler().fit(X); ridge=Ridge(alpha=10.).fit(scaler.transform(X),Y)
        model=CandidatePlacementScorer(width=32); opt=torch.optim.AdamW(model.parameters(),lr=.0003,weight_decay=.001)
        checkpoint=OUT/f'transformer-fold-{seed}.pt'
        if '--evaluate-only' in sys.argv:
            model.load_state_dict(torch.load(checkpoint, map_location='cpu', weights_only=True)['state_dict'])
        else:
            for epoch in range(60):
                model.train()
                for ix in np.random.permutation(len(train)):
                    r=train[ix]; p=model(r['sample']); p=p-p[:1]
                    target=torch.as_tensor(r['y']/SCALE); loss=torch.nn.functional.smooth_l1_loss(p/torch.tensor(SCALE),target)
                    opt.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),2.); opt.step()
            torch.save({'state_dict':model.state_dict(),'width':32,'heldout_seed':seed,'epochs':60},checkpoint)
        np.savez(OUT/f'feature-ridge-fold-{seed}.npz', mean=scaler.mean_, scale=scaler.scale_,
                 coef=ridge.coef_, intercept=ridge.intercept_)
        model.eval()
        for r in test:
            with torch.no_grad(): pred=model(r['sample']).numpy()
            for name,p in [('graph_set',pred),('feature_ridge',ridge.predict(scaler.transform(r['x']-r['x'][0])) )]:
                rec=evaluate(r,p); rec['model']=name; output.append(rec)
    summary={}
    for name in ('graph_set','feature_ridge'):
        for app in ('all','650.vid','660.map-reduce'):
            v=[r for r in output if r['model']==name and (app=='all' or r['app']==app)]
            summary[f'{name}:{app}']={'conditions':len(v),'selected':sum(r['selected_id']!=0 for r in v),
             'safe_saving':sum(r['safe_saving'] for r in v),'unsafe':sum(r['unsafe'] for r in v),
             'traffic_increase':sum(r['traffic_increase'] for r in v),'opportunities':sum(r['opportunity'] for r in v),
             'missed_opportunities':sum(r['missed_opportunity'] for r in v),
             'mean_selected_delta':np.mean([r['selected_actual_delta'] for r in v],axis=0).tolist(),
             'traffic_pairs_correct':sum(r['traffic_pairs_correct'] for r in v),'traffic_pairs':sum(r['traffic_pairs'] for r in v)}
    payload={'protocol':'leave-one-seed-out; development only','source_manifest_sha256':sha(DATA/'manifest.json'),
             'script_sha256':sha(Path(__file__)),'epochs':60,'seed':902,'summary':summary,'predictions':output}
    (OUT/'results.json').write_text(json.dumps(payload,indent=2,allow_nan=False)); print(json.dumps(summary,indent=2))
if __name__=='__main__': main()
