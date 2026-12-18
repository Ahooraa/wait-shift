"""Summarize the locked grouped predictions with paired source-row uncertainty."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
RUN = ROOT/'results/host-network/graph-set-relative-regret-v1'
OUT = ROOT/'output/data-analysis/graph-set-relative-regret-v1'
APPS = {'660.map-reduce':'MapReduce','650.vid':'Video','690.ml':'ML','680.excamera':'ExCamera'}
ARMS = ('relative','seconds','ridge','f7')
OTHERS = ARMS[1:]


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def read(file):
    return json.loads(file.read_text())


def check(ok, why):
    if not ok:
        raise ValueError(why)


def paired_bootstrap(values, demands):
    # One row already contains all four workloads and all callbacks of the stratum.
    rng=np.random.default_rng(15122026)
    samples=[]
    for level in ('low','medium','high'):
        indices=np.flatnonzero(np.array(demands)==level)
        check(len(indices)==8, 'Wrong demand grouping')
        samples.append(rng.choice(indices,(10000,len(indices)),replace=True))
    draws=np.concatenate(samples,axis=1)
    return np.percentile(values[draws].mean(axis=1),[2.5,97.5],axis=0).T.tolist()


def reduction(a,b):
    return float(100*(1-np.exp(np.log(a/b).mean())))


def record(b):
    costs=np.asarray(b['p99'])
    check(np.all(np.isfinite(costs)) and np.min(costs)>0 and b['picks']['f7']==0,'P99 or F7')
    check(all(0<=b['picks'][k]<len(costs) for k in ARMS),'Pick outside bank')
    actual=np.array([costs[b['picks'][k]] for k in ARMS])
    regret=100*(actual-min(costs))/costs[0]
    return np.array([actual,regret])


def summary(banks):
    by_row=defaultdict(list)
    for b in banks:
        by_row[b['row']].append(record(b))
    if not banks:
        return {'banks':0,'rows':0}
    p99=np.stack([record(b)[0] for b in banks])
    # Mean by row first also in the multiple-choice breakdown.
    per_row=np.stack([np.mean(by_row[r],axis=0) for r in sorted(by_row)])
    regrets=per_row[:,1,:]
    diff=regrets[:,0,None]-regrets[:,1:]
    return dict(banks=len(banks),rows=len(by_row),
                different_choices={k:sum(b['picks']['relative']!=b['picks'][k] for b in banks) for k in OTHERS},
                p99_s_per_bank=dict(zip(ARMS,p99.mean(axis=0).tolist())),
                regret_pp=dict(zip(ARMS,regrets.mean(axis=0).tolist())),
                relative_reduction_pct={k:reduction(p99[:,0],p99[:,i]) for i,k in enumerate(ARMS) if i},
                row_win_tie_loss={k:[int((v<0).sum()),int((v==0).sum()),int((v>0).sum())]
                                  for k,v in zip(OTHERS,diff.T)})


def analyze(banks,windows):
    meta={w['trace_row']:w for w in windows if w['split']=='training'}
    rows=sorted(meta)
    check(len(rows)==24,'Incomplete metadata')
    check(Counter((b['row'],b['app'],b['callback']) for b in banks)==
          Counter((r,a,c) for r in rows for a in APPS for c in (1,4,8,12)), 'Unbalanced predictions')
    for b in banks:
        check(all(b[k]==meta[b['row']][k] for k in ('seed','fold','demand')),'Split violation')
    out={}
    for stratum, first in [('first',True), ('later',False)]:
        subset=[b for b in banks if (b['callback']==1)==first]
        per_app={}
        for app in APPS:
            group=[b for b in subset if b['app']==app]
            stats=summary(group)
            stats['choice_only']=summary([b for b in group if len(b['p99'])>1])
            stats['practical_vs_ridge']=(stats['relative_reduction_pct']['ridge']>=2 and
                                         stats['row_win_tie_loss']['ridge'][0]>=18)
            per_app[app]=stats
        row_scores=np.array([np.mean([record(b)[1] for b in subset if b['row']==row],axis=0)
                             for row in rows])
        means=row_scores.mean(axis=0)
        check(np.allclose(means, np.mean([[v['regret_pp'][k] for k in ARMS]
                                         for v in per_app.values()],axis=0)), 'Macro weighting')
        deltas=row_scores[:,0,None]-row_scores[:,1:]
        ci=paired_bootstrap(deltas,[meta[r]['demand'] for r in rows])
        out[stratum]=dict(by_workload=per_app,macro_regret_pp=dict(zip(ARMS,means.tolist())),
            differences_pp={k:dict(mean=float(v.mean()),ci95=interval)
                            for k,v,interval in zip(OTHERS,deltas.T,ci)},
            choice_banks=sum(len(b['p99'])>1 for b in subset),total_banks=len(subset))
    d=out['first']['differences_pp']
    out['decision']='advance for consideration' if (all(d[k]['mean']<0 for k in OTHERS) and
        all(d[k]['ci95'][1]<0 for k in ('ridge','seconds'))) else 'hold'
    return out


def inspect_artifacts():
    freeze=read(RUN/'freeze.json')
    lock=read(RUN/'lock.json')
    data=read(RUN/'predictions.json')
    check(data['lock']==sha(RUN/'lock.json') and lock['freeze']==sha(RUN/'freeze.json'),'Lock mismatch')
    for name,digest in freeze['artifacts'].items():
        check(sha(ROOT/name)==digest,'Input changed '+name)
    checkpoints={}
    for fold in range(4):
        history=[]
        for seed in (17,29,43):
            d=RUN/f'f{fold}-s{seed}'
            hist=read(d/'history.json')
            done=read(d/'done.json')
            check(len(hist)==80 and done['freeze']==lock['freeze'],'Incomplete path')
            check(all(sha(d/f)==h for f,h in done['files'].items()),'Changed fit artifact')
            history.extend(hist)
        checkpoints[fold]={}
        for k,chosen in lock['folds'][str(fold)]['choices'].items():
            winner=min(history,key=lambda v:(v[k],v['epoch'],v['seed']))
            check(all(chosen[key]==val for key,val in winner.items()),'Choice mismatch')
            check(chosen['sha256']==sha(RUN/chosen['file']),'Model hash mismatch')
            checkpoints[fold][k]=[winner['seed'],winner['epoch']]
    for b in data['banks']:
        p=ROOT/'results/host-network/outcome-window-study/training'/b['path']
        labels={x['candidate_id']:x['metrics']['p99_makespan'] for x in read(p)['outcomes']}
        check([labels[i] for i in range(len(labels))]==b['p99'],'Label mismatch')
    return freeze,checkpoints,data


def main():
    freeze,checkpoints,data=inspect_artifacts()
    out=analyze(data['banks'],freeze['rows'])
    out['checkpoints_seed_epoch']=checkpoints
    out['provenance']={'freeze':sha(RUN/'freeze.json'), 'lock':sha(RUN/'lock.json'),
                       'predictions':sha(RUN/'predictions.json'), 'analysis':sha(Path(__file__))}
    OUT.mkdir(exist_ok=True)
    (OUT/'summary.json').write_text(json.dumps(out,indent=2,allow_nan=False)+'\n')
    (OUT/'held-out-decisions.json').write_bytes((RUN/'predictions.json').read_bytes())
    for name in ('first','later'):
        result=out[name]
        print(name, result['macro_regret_pp'], result['differences_pp'])
        for a,v in result['by_workload'].items():
            print(a, v['banks'],v['choice_only']['banks'],v['choice_only']['rows'],
                  'P99', np.round(list(v['p99_s_per_bank'].values()),5),
                  'regret',np.round(list(v['regret_pp'].values()),4),
                  'gain',np.round(list(v['relative_reduction_pct'].values()),4),v['row_win_tie_loss'])
    print(checkpoints,out['decision'])


if __name__=='__main__':
    main()
