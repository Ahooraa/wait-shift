"""Outcome-selected single-reset causal replays, on already consumed traces only."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import signal
import sys

import numpy as np

from testbed.diag import f7_cooldown_fresh as fresh
from testbed.diag import f7_conversion_replication as study
from testbed.diag import f7_relayout_retention as base
from testbed.diag import f7_accepted_conversion_replay as accepted

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/host-network/f7-single-cooldown-reset-v1'
CASES={2300:(732.,5),2303:(792.,2)}


def freeze():
    fresh.verify()
    OUT.mkdir(parents=True,exist_ok=True)
    path=OUT/'freeze.json'
    if path.exists() or list(OUT.glob('s*.json.gz')):raise RuntimeError('already started')
    files=['testbed/diag/f7_single_reset_replay.py', 'knowledge/synthesis/f7-single-cooldown-reset-replay.md']
    x={'inputs':{p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
       'parent_freeze':hashlib.sha256((fresh.OUT/'freeze.json').read_bytes()).hexdigest(),
       'cases':CASES,'before_outcomes':True}
    path.write_text(json.dumps(x,indent=2)+'\n')


def verify():
    fresh.verify();x=json.loads((OUT/'freeze.json').read_text())
    if not x['before_outcomes'] or x['parent_freeze']!=hashlib.sha256((fresh.OUT/'freeze.json').read_bytes()).hexdigest():
        raise RuntimeError('parent freeze changed')
    if any(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()!=h for p,h in x['inputs'].items()):
        raise RuntimeError('source changed')


def run(seed,arm):
    verify()
    if seed not in CASES or arm not in ('control','single'):raise ValueError('unregistered cell')
    path=OUT/f's{seed}.{arm}.json.gz'
    if path.exists():raise FileExistsError(path)
    time_target,node_target=CASES[seed]; original=base.clear_removed_cooldowns; reservation=study.reservation
    study.reservation=lambda:json.loads((fresh.OUT/'trace-reservation.json').read_text())
    captured=[]
    def select(state,before,after,now,shuffle,cooldown_s):
        if abs(now-time_target)>1e-8:return []
        sim=sys._getframe(1).f_locals['s']
        snap={'time_s':float(now),'prefix':sim._hash.hexdigest(), 'counts_before':before.tolist(),
              'counts_after':np.asarray(after).tolist(),
              'cooldowns':[[int(k),int(f),float(t)] for (k,f),t in sorted(state['last_by_node_target'].items())],
              'queues':[[[int(q.req.id),int(q.task),float(q.t_enq)] for q in sim.queue[k][f]]
                        for k in range(sim.N) for f in range(sim.F)]}
        captured.append(snap)
        key=(node_target,shuffle)
        scoped={'last_by_node_target':{key:state['last_by_node_target'][key]}} if key in state['last_by_node_target'] else {'last_by_node_target':{}}
        rows=original(scoped,before,after,now,shuffle,cooldown_s)
        if arm=='single' and rows:del state['last_by_node_target'][key]
        return rows if arm=='single' else []
    base.clear_removed_cooldowns=select
    def timeout(*_):raise TimeoutError('45-minute limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(2700)
    try:value=base.run(seed,'release',reset_cooldown=True)
    finally:
        signal.alarm(0);base.clear_removed_cooldowns=original;study.reservation=reservation
    if len(captured)!=1 or (arm=='single' and len(value['audit']['cooldown_resets'])!=1):
        raise RuntimeError('target not reached or not eligible')
    value['single_reset_snapshot']=captured[0]
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as f:json.dump(value,f,separators=(',',':'),allow_nan=False)
    tmp.replace(path);print('finished',seed,arm,flush=True)


def report():
    verify();results=[]
    for seed in CASES:
        def read(path):
            with gzip.open(path,'rt') as f:return json.load(f)
        a=read(OUT/f's{seed}.control.json.gz');b=read(OUT/f's{seed}.single.json.gz')
        old=read(fresh.OUT/f's{seed}.existing.json.gz')
        if a['single_reset_snapshot']!=b['single_reset_snapshot']:
            raise RuntimeError('target state mismatch')
        if a['result']['metrics']['event_hash']!=old['result']['metrics']['event_hash'] or accepted._request_map(a)!=accepted._request_map(old):
            raise RuntimeError('no-reset replay does not reproduce existing rule')
        r0,r1=accepted._request_map(a),accepted._request_map(b)
        if r0.keys()!=r1.keys() or any(r0[i][0]!=r1[i][0] for i in r0):raise RuntimeError('cohort mismatch')
        if a['result']['service_draw_hash']!=b['result']['service_draw_hash']:raise RuntimeError('duration mismatch')
        if any(v['result']['metrics']['n_unfinished'] or v['result']['metrics']['n_arrived']!=len(r0) for v in (a,b)):
            raise RuntimeError('incomplete')
        d=np.array([r1[i][1]-r0[i][1] for i in r0]); out={'seed':seed,'workflows':len(r0),
          'helped':int((d < -1e-9).sum()),'harmed':int((d > 1e-9).sum()),'ties':int((abs(d)<=1e-9).sum()),
          'max_loss_s':max(0.,float(d.max()))}
        for key,v in (('control',a),('single',b)):
            x=v['result'];m=x['metrics'];out[key]={'mean_s':m['avg_makespan'],'p50_s':m['p50_makespan'],
              'p99_s':m['p99_makespan'],'moves':m['n_moved'],
              'cross_host_mb_per_workflow':x['resources']['cross_host_mb']/len(r0),
              'function_queue_wait':x['function_queue_wait'],
              'conversions':x['donor_policy']['successful_swaps']}
        results.append(out)
    path=OUT/'report.json'
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps(results,indent=2,allow_nan=False)+'\n')
    print(json.dumps(results,indent=2),flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=('freeze','run','report'))
    ap.add_argument('--seed',type=int);ap.add_argument('--arm',choices=('control','single'))
    a=ap.parse_args()
    if a.action=='freeze':freeze()
    elif a.action=='report':report()
    else:run(a.seed,a.arm)


if __name__=='__main__':main()
