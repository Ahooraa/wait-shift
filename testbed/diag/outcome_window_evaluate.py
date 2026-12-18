"""Closed-loop placement selector for the window-separated development study."""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from dfps.o3s import limit_changes, backlog_per_function
from testbed.diag import host1_outcome_labels as old
from testbed.diag.host1_joint_retention import check_layout, solve_layout
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.outcome_window_train import linear_features
from testbed.diag.outcome_window_replay import MANIFEST, OUT


def run(app, window, arm):
    original=old.make_scenario
    def scenario(a,s,l,**kw): return original(a,s,l,trace_window=window)
    with patch.object(old,'make_scenario',scenario):
        sim,adj=old.init_sim(app,window['seed'],window['demand'])
    sim.record_requests=True
    records=[]; model=None; ridge=None
    if arm=='graph':
        checkpoint=torch.load(OUT/'models/graph-set.pt',map_location='cpu',weights_only=True)
        model=CandidatePlacementScorer(width=checkpoint['width']);model.load_state_dict(checkpoint['model']);model.eval()
    elif arm=='ridge':
        ridge=json.loads((OUT/'models/ridge.json').read_text())
    def policy(s,target,wf_rate,fn_rate):
        started=time.perf_counter();current=s.cnt.T.copy()
        obs=old.observed_state(s,current,target,wf_rate,fn_rate)
        traffic,pressure=old.candidate_coefficients(s,target,wf_rate)
        objectives=(traffic,pressure,traffic/max(np.abs(traffic).max(),1e-9)+pressure/max(np.abs(pressure).max(),1e-9))
        candidates=[target.copy()];statuses=[]
        for objective in objectives:
            layout,info=solve_layout(current,target,s.sc.fw,s.sc.ecc,objective)
            statuses.append(info['status']);check_layout(layout,target,current,s.sc.fw,s.sc.ecc)
            if not any(np.array_equal(layout,x) for x in candidates):candidates.append(layout)
        # F7's own common churn handling can change totals. Reject candidates
        # that would produce a different count vector after that same handling.
        ch=adj.churn; slots=float(s.sc.ecc.sum());backlog=float(backlog_per_function(s).sum())
        def applied_target(layout):
            n=int(max(np.maximum(0,layout-current).sum(),np.maximum(0,current-layout).sum()))
            out=limit_changes(current,layout,ch['cap']) if ch['cap'] else layout
            return current if n < ch['min_frac']*slots or backlog < ch['min_backlog']*slots else out
        desired=applied_target(target).sum(axis=0)
        candidates=[x for x in candidates if np.array_equal(applied_target(x).sum(axis=0),desired)]
        if not candidates or not np.array_equal(candidates[0],target):raise ValueError('F7 candidate missing')
        if arm=='ridge':
            features=linear_features(obs,candidates); scores=((features-np.asarray(ridge['mean']))/np.asarray(ridge['std']))@np.asarray(ridge['beta'])+ridge['intercept']
        else:
            with torch.no_grad():scores=model(candidate_features(obs,candidates))[:,1].numpy()
        if not np.isfinite(scores).all():raise ValueError('Non-finite score')
        chosen=int(np.argmin(scores));records.append({'time':float(s.now),'candidates':len(candidates),'chosen':chosen,'scores':scores.tolist(),'solver_statuses':statuses,'target_counts':desired.tolist(),'decision_ms':1000*(time.perf_counter()-started)})
        return candidates[chosen]
    policy.takes_rates=True
    if arm!='f7':adj.placement_policy=policy
    original_decide=adj.decide
    applied=[]
    def observed_decide(s):
        started=time.perf_counter()
        changed=original_decide(s)
        applied.append({'time':float(s.now),'counts':s.cnt.sum(axis=1).tolist(),'changed':bool(changed),'decision_ms':1000*(time.perf_counter()-started)})
        return changed
    adj.decide=observed_decide
    start=time.perf_counter(); m=sim.run();sim.check_invariants()
    ids=sorted(row[0] for row in sim.request_log)
    if m['n_arrived']!=m['n_completed'] or m['n_unfinished'] or len(ids)!=m['n_completed']:raise ValueError('Incomplete cohort')
    return {'app':app,'seed':window['seed'],'arm':arm,'arrival_hash':old.digest_arrivals(sim),'cohort_hash':hashlib.sha256(json.dumps(ids).encode()).hexdigest(),'event_hash':m['event_hash'],'wall_s':time.perf_counter()-start,'metrics':{k:m[k] for k in ('n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan','p99_makespan','n_moved','cold_starts')},'cross_host_mb':m['resources']['cross_host_mb'],'decisions':records,'applied':applied}


def main():
    p=argparse.ArgumentParser();p.add_argument('--app',choices=old.APPS,required=True);p.add_argument('--seed',type=int,required=True);p.add_argument('--arm',choices=('f7','ridge','graph'),required=True);a=p.parse_args()
    freeze_path=OUT/'models/freeze.json'
    if not freeze_path.exists():raise ValueError('Models are not frozen; final evaluation is closed')
    freeze=json.loads(freeze_path.read_text())
    for name,digest in freeze['artifacts'].items():
        path=ROOT/name
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Frozen artifact differs: {name}')
    w=next(w for w in json.loads(MANIFEST.read_text())['windows'] if w['seed']==a.seed and w['split']=='final_development_evaluation')
    torch.set_num_threads(1); result=run(a.app,w,a.arm)
    out=OUT/'evaluation';out.mkdir(parents=True,exist_ok=True);p=out/f'{a.app}.s{a.seed}.{a.arm}.json';tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2,allow_nan=False));tmp.replace(p)
    print(json.dumps({'file':str(p),'p99_s':result['metrics']['p99_makespan']}))
if __name__=='__main__':main()
