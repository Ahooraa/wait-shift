"""Cross-fitted checkpoint comparison on the frozen outcome-window banks."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
import multiprocessing as mp
from pathlib import Path
import platform
import sys
import time

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.outcome_window_train import (
    CandidatePlacementScorer, candidate_features, linear_features,
)

SOURCE = ROOT/'results/host-network/outcome-window-study'
DEST = ROOT/'results/host-network/graph-set-relative-regret-v1'
PROTOCOL = ROOT/'knowledge/synthesis/graph-set-relative-regret.md'
MANIFEST = ROOT/'output/data-analysis/outcome-supervised-layout-v2/split-manifest.json'
APPS = ('660.map-reduce', '650.vid', '690.ml', '680.excamera')
SEEDS = (17, 29, 43)
TIMES = {1: 12, 4: 192, 8: 432, 12: 672}
CRITERIA = ('relative', 'seconds')
BANKS = []


def read(p):
    return json.loads(p.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(p, data):
    tmp = p.with_suffix('.partial')
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False)+'\n')
    tmp.replace(p)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def assign():
    meta = read(MANIFEST)['windows']
    require(len(meta) == len({w['trace_row'] for w in meta}) == len({w['seed'] for w in meta}) == 40,
            'Source identity error')
    rows = {w['seed']:dict(w, fold=None) for w in meta if w['split'] in ('training','validation')}
    for demand in ('low', 'medium', 'high'):
        ids = sorted(s for s,w in rows.items() if w['demand']==demand and w['split']=='training')
        require(len(ids)==8, 'Wrong demand split')
        for i,s in enumerate(ids):
            rows[s]['fold'] = i % 4
    require(len(rows)==32 and sum(w['fold'] is None for w in rows.values())==8, 'Wrong row split')
    return rows


def inventory(rows):
    paths = [Path(__file__).resolve(), MANIFEST, DEST/'registration.md', SOURCE/'models/freeze.json']
    prior = read(SOURCE/'models/freeze.json')['artifacts']
    for name in ('dfps/hsp.py', 'testbed/diag/hsp_imitation.py', 'testbed/diag/outcome_window_train.py',
                 str(MANIFEST.relative_to(ROOT))):
        require(digest(ROOT/name)==prior[name], 'Original code or manifest mismatch '+name)
        paths.append(ROOT/name)
    banks = []
    for split in ('training', 'validation'):
        for f in sorted((SOURCE/split).glob('*.d*.json')):
            j = read(f)
            b = j['bank']
            pr = b['provenance']
            seed, app, callback = pr['seed'], pr['app'], b['decision_number']
            w = rows[seed]
            refpath = f.parent/f'{app}.s{seed}.reference.json'
            ref = read(refpath)
            paths.extend((f,refpath))
            obs = b['observation']
            require(f.name==f'{app}.s{seed}.d{callback}.json' and app in APPS and
                    split==w['split'] and all(pr[k]==w[k] for k in ('trace_row','trace_offset_min','demand','split'))
                    and np.isclose(obs['time'],TIMES[callback]) and b['arrival_hash']==ref['arrival_hash'],
                    'Unexpected bank '+f.name)
            candidates = b['candidates']
            outs = sorted(j['outcomes'],key=lambda x:x['candidate_id'])
            ids = list(range(len(candidates)))
            require([c['id'] for c in candidates]==[x['candidate_id'] for x in outs]==ids and
                    candidates[0]['layout']==b['target']==obs['target_layout'] and
                    all(outs[0]['metrics'][k]==v for k,v in ref['metrics'].items()) and
                    outs[0]['metrics']['event_hash']==ref['event_hash'], 'F7 parity '+f.name)
            for x in outs:
                m=x['metrics']
                require(x['eligible_for_training'] and x['completed_ids_sha256']==ref['cohort_hash']
                        and x['applied_counts']==outs[0]['applied_counts']
                        and m['n_arrived']==m['n_completed']==ref['completed'] and not m['n_unfinished'],
                        'Cohort or realized count mismatch '+f.name)
            p99=np.array([x['metrics']['p99_makespan'] for x in outs])
            require(np.isfinite(p99).all() and p99.min()>0, 'Invalid label')
            layouts=[c['layout'] for c in candidates]
            z=candidate_features(obs,layouts)
            linear=linear_features(obs,layouts)
            require(np.isfinite(linear).all() and all(torch.isfinite(t).all() for t in (*z[0], *z[1:])),
                    'Input not finite')
            y=torch.tensor((p99-p99[0])/p99[0],dtype=torch.float32)
            banks.append(dict(path=f.name, seed=seed, app=app, row=w['trace_row'], demand=w['demand'],
                              fold=w['fold'], callback=callback, z=z, linear=linear, y=y, p99=p99))
    require(len(banks)==512 and {(b['seed'],b['app'],b['callback']) for b in banks}==
            {(s,a,c) for s in rows for a in APPS for c in TIMES},'Grid incomplete')
    return banks, {str(p.relative_to(ROOT)):digest(p) for p in sorted(set(paths))}


def inputs(freeze=False):
    if freeze:
        DEST.mkdir(parents=True,exist_ok=False)
        (DEST/'registration.md').write_bytes(PROTOCOL.read_bytes())
    rows = assign()
    banks, hashes = inventory(rows)
    data = dict(rows=list(rows.values()), artifacts=hashes, torch=str(torch.__version__),
                python=platform.python_version(), numpy=np.__version__, epochs=80, seeds=list(SEEDS),
                counts={s:dict(banks=len(part),labels=sum(len(b['y']) for b in part))
                        for s,part in [('training',[b for b in banks if b['fold'] is not None]),
                                       ('validation',[b for b in banks if b['fold'] is None])]})
    if freeze:
        save(DEST/'freeze.json',data)
    require(data==read(DEST/'freeze.json'),'Frozen inputs or runtime differ')
    print('Freeze', digest(DEST/'freeze.json'), data['counts'],flush=True)
    return banks


def training(fold):
    return [b for b in BANKS if b['fold'] not in (None,fold)]


def ridge(banks):
    x=np.concatenate([b['linear'] for b in banks])
    y=np.concatenate([b['y'].numpy() for b in banks])
    w=np.concatenate([np.full(len(b['y']),1/len(b['y'])) for b in banks])
    w *= len(w)/w.sum()
    mean=np.average(x,axis=0,weights=w)
    std=np.sqrt(np.average((x-mean)**2,axis=0,weights=w))
    std[std<1e-12]=1.
    z=(x-mean)/std
    intercept=float(np.average(y,weights=w))
    beta=np.linalg.solve(z.T@(w[:,None]*z)+10*np.eye(z.shape[1]),z.T@(w*(y-intercept)))
    return dict(mean=mean.tolist(),std=std.tolist(),beta=beta.tolist(),intercept=intercept)


@torch.no_grad()
def predict(model,b):
    if len(b['y'])==1:
        return 0
    scores=model(b['z'])[:,1]
    require(torch.isfinite(scores).all(), 'Nonfinite prediction')
    return int(torch.argmin(scores))


@torch.no_grad()
def validate(model,va):
    model.eval()
    losses={a:[] for a in APPS}
    seconds=[]
    for b in va:
        idx=predict(model,b)
        loss=b['p99'][idx]-b['p99'].min()
        losses[b['app']].append(100*loss/b['p99'][0])
        seconds.append(loss)
    relative_by_app={app:float(np.mean(z)) for app,z in losses.items()}
    return dict(relative=float(np.mean(list(relative_by_app.values()))),seconds=float(np.mean(seconds)),
                by_app=relative_by_app)


def train(fold,seed):
    torch.set_num_threads(1)
    start=time.monotonic()
    cpu=time.process_time()
    root=DEST/f'f{fold}-s{seed}'
    root.mkdir(exist_ok=True)
    if (root/'done.json').exists():
        check_path(root)
        return root.name+' verified'
    tr=training(fold)
    va=[b for b in BANKS if b['fold'] is None]
    require(len(tr)==288 and len(va)==128, 'Fold sizes')
    torch.manual_seed(seed)
    model=CandidatePlacementScorer(width=64)
    opt=torch.optim.AdamW(model.parameters(),lr=.0003,weight_decay=.001)
    best={}
    history=[]
    for epoch in range(1,81):
        model.train()
        for ix in torch.randperm(len(tr)).tolist():
            b=tr[ix]
            y=b['y']
            pred=model(b['z'])[:,1]
            loss=F.smooth_l1_loss(pred,y)
            delta=y[:,None]-y[None,:]
            mask=delta>=.005
            if mask.any():
                loss=loss+.25*F.softplus(-(pred[:,None]-pred[None,:])[mask]).mean()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True)
            opt.step()
        v=dict(epoch=epoch,seed=seed,**validate(model,va))
        history.append(v)
        for k in CRITERIA:
            if k not in best or v[k]<best[k][k]:
                best[k]=v
                tmp=root/(k+'.tmp')
                torch.save(model.state_dict(),tmp)
                tmp.replace(root/(k+'.pt'))
        save(root/'history.json',history)
        if epoch==1 or epoch%10==0:
            print(root.name,epoch,'elapsed',round(time.monotonic()-start,1),flush=True)
    save(root/'done.json',dict(fold=fold,seed=seed,best=best,wall_s=time.monotonic()-start,
         cpu_s=time.process_time()-cpu,freeze=digest(DEST/'freeze.json'),
         files={n:digest(root/n) for n in ('history.json','seconds.pt','relative.pt')}))
    return root.name+' trained'


def check_path(root):
    d=read(root/'done.json')
    require(d['freeze']==digest(DEST/'freeze.json') and
            all(digest(root/p)==h for p,h in d['files'].items()),'Changed fit')
    hist=read(root/'history.json')
    require([v['epoch'] for v in hist]==list(range(1,81)), 'Training incomplete')
    for k in CRITERIA:
        require(d['best'][k]==min(hist,key=lambda v:(v[k],v['epoch'])), 'Checkpoint mismatch')
    return d


def fit(workers):
    if (DEST/'lock.json').exists():
        raise FileExistsError('Fold choices already locked')
    paths=[(i,s) for s in SEEDS for i in range(4)]
    with ProcessPoolExecutor(max_workers=workers,mp_context=mp.get_context('fork')) as pool:
        for fut in as_completed([pool.submit(train,*pair) for pair in paths]):
            print(fut.result(),flush=True)
    lock={}
    for i in range(4):
        runs=[check_path(DEST/f'f{i}-s{s}') for s in SEEDS]
        choices={}
        for k in CRITERIA:
            v=min((r['best'][k] for r in runs),key=lambda item:(item[k],item['epoch'],item['seed']))
            path=DEST/("f%d-s%d" % (i,v['seed']))/(k+'.pt')
            choices[k]=dict(**v,file=str(path.relative_to(DEST)),sha256=digest(path))
        lock[str(i)]=dict(choices=choices,ridge=ridge(training(i)))
    save(DEST/'lock.json',dict(freeze=digest(DEST/'freeze.json'),folds=lock))
    print('All choices locked',digest(DEST/'lock.json'),flush=True)


def score():
    lock=read(DEST/'lock.json')
    require(lock['freeze']==digest(DEST/'freeze.json'),'Lock mismatch')
    out=[]
    for i in range(4):
        fold=lock['folds'][str(i)]
        r=fold['ridge']
        require(r==ridge(training(i)), 'Ridge changed')
        models={}
        for k,z in fold['choices'].items():
            path=DEST/z['file']
            require(digest(path)==z['sha256'],'Changed model')
            model=CandidatePlacementScorer(width=64)
            model.load_state_dict(torch.load(path,weights_only=True,map_location='cpu'))
            scores=validate(model,[b for b in BANKS if b['fold'] is None])
            require(all(scores[name]==z[name] for name in CRITERIA),'Validation not reproduced')
            models[k]=model
        for b in BANKS:
            if b['fold']!=i:
                continue
            linear=((b['linear']-r['mean'])/r['std']) @ r['beta'] + r['intercept']
            require(np.isfinite(linear).all(),'Invalid Ridge scores')
            picks={k:predict(model,b) for k,model in models.items()}
            picks.update(ridge=int(linear.argmin()),f7=0)
            out.append(dict(**{k:b[k] for k in ('path','seed','row','demand','app','fold','callback')},
                            p99=b['p99'].tolist(),picks=picks))
    require(len({b['path'] for b in out})==len(out)==384,'Missing rows')
    save(DEST/'predictions.json',dict(lock=digest(DEST/'lock.json'),banks=out))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['freeze','fit','score'])
    parser.add_argument('--workers', type=int, default=5)
    args=parser.parse_args()
    torch.set_num_threads(1)
    BANKS=inputs(freeze=args.stage=='freeze')
    if args.stage=='fit':
        fit(args.workers)
    elif args.stage=='score':
        score()
