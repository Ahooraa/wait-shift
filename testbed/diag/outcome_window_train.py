"""Train outcome-supervised Graph–Set and linear candidate scorers."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features


def linear_features(row, layouts):
    current = np.asarray(row['current_layout'], float)
    q = np.asarray(row['queues'], float)
    hosts = np.asarray(row['node_to_machine'])
    cap = np.asarray(row['capacity'], float)
    weights = np.asarray([f[2] for f in row['functions']], float)
    execution = np.asarray([f[0] for f in row['functions']], float)
    history = np.asarray(row['arrival_history_4s'], float)
    out = []
    for layout in np.asarray(layouts, float):
        move = np.abs(layout-current)
        free = cap - layout @ weights
        traffic = 0.
        for wf in row['workflows']:
            for u, v, size in wf['edges']:
                f, g = wf['functions'][u], wf['functions'][v]
                a, b = layout[:, f], layout[:, g]
                if a.sum() and b.sum():
                    traffic += wf['rate'] * size * ((a[:, None]*b[None, :]) * (hosts[:,None] != hosts[None,:])).sum() / (a.sum()*b.sum())
        queue_work = q * execution[None,:]
        out.append([move.sum(), np.count_nonzero(move), (queue_work/(1+layout)).sum(),
                    (queue_work*(layout == 0)).sum(), traffic, free.min(), free.std(),
                    (layout*current).sum(), history.sum(), (q*layout).sum()])
    return np.asarray(out, float)


def read_banks(path):
    banks=[]
    for f in sorted(path.glob('*.d*.json')):
        x=json.loads(f.read_text()); bank=x['bank']; obs=bank['observation']
        cand=bank['candidates']; results={z['candidate_id']: z for z in x['outcomes']}
        if set(results)!={z['id'] for z in cand}: raise ValueError(f'Incomplete labels {f}')
        layouts=[z['layout'] for z in cand]
        base=results[0]['metrics']['p99_makespan']
        if not base or base <= 0: raise ValueError(f'Invalid baseline {f}')
        y=np.asarray([(results[z['id']]['metrics']['p99_makespan']-base)/base for z in cand],dtype=np.float32)
        banks.append(dict(path=f.name, seed=int(bank['provenance']['seed']), observation=obs,
                          layouts=layouts, y=y, base=base))
    return banks


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=ROOT/'results/host-network/outcome-window-study');args=ap.parse_args()
    tr,va=read_banks(args.root/'training'),read_banks(args.root/'validation')
    if len(tr)!=384 or len(va)!=128: raise ValueError(f'Expected 384 training and 128 validation banks; got {len(tr)}, {len(va)}')
    # Equal weight per bank: every registered window has the same number of banks.
    X=np.concatenate([linear_features(b['observation'],b['layouts']) for b in tr]); Y=np.concatenate([b['y'] for b in tr])
    weights=np.concatenate([np.full(len(b['y']),1.0/len(b['y'])) for b in tr]); weights *= len(weights)/weights.sum()
    mean=np.average(X,axis=0,weights=weights); std=np.sqrt(np.average((X-mean)**2,axis=0,weights=weights)); std[std<1e-12]=1.; Z=(X-mean)/std
    ymean=float(np.average(Y,weights=weights))
    beta=np.linalg.solve(Z.T@(weights[:,None]*Z)+10*np.eye(Z.shape[1]),Z.T@(weights*(Y-ymean)))
    def ridge(b):return ((linear_features(b['observation'],b['layouts'])-mean)/std)@beta+ymean
    torch.set_num_threads(1); best=None; history=[]
    for seed in (17,29,43):
        torch.manual_seed(seed); model=CandidatePlacementScorer(width=64)
        opt=torch.optim.AdamW(model.parameters(),lr=0.0003,weight_decay=0.001)
        for epoch in range(1,81):
            model.train()
            for ix in torch.randperm(len(tr)).tolist():
                b=tr[ix]; z=candidate_features(b['observation'],b['layouts']); y=torch.tensor(b['y'])
                pred=model(z)[:,1]; loss=F.smooth_l1_loss(pred,y)
                delta=y[:,None]-y[None,:]; mask=delta>=0.005
                if mask.any(): loss=loss+0.25*F.softplus(-(pred[:,None]-pred[None,:])[mask]).mean()
                opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step()
            model.eval(); regrets=[]
            with torch.no_grad():
                for b in va:
                    p=model(candidate_features(b['observation'],b['layouts']))[:,1].numpy(); i=int(np.argmin(p)); regrets.append((float(b['y'][i])-float(b['y'].min()))*b['base'])
            regret=float(np.mean(regrets));history.append(dict(seed=seed,epoch=epoch,validation_regret_s=regret))
            if best is None or (regret,epoch,seed) < best[:3]: best=(regret,epoch,seed,{k:v.detach().clone() for k,v in model.state_dict().items()})
    out=args.root/'models';out.mkdir(parents=True,exist_ok=True)
    torch.save({'model':best[3],'width':64,'seed':best[2],'epoch':best[1]},out/'graph-set.pt')
    (out/'ridge.json').write_text(json.dumps(dict(mean=mean.tolist(),std=std.tolist(),beta=beta.tolist(),intercept=ymean),indent=2))
    (out/'training.json').write_text(json.dumps(dict(training_banks=len(tr),validation_banks=len(va),best_regret_s=best[0],best_epoch=best[1],best_seed=best[2],history=history),indent=2))

if __name__=='__main__':main()
