"""Frozen four-workflow learned-score ablation. Commands: freeze, batch, report."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import controller_check
from testbed.diag import hsp_complete_compare as compare
from testbed.diag.host1_outcome_labels import DURATION, WARMUP, make_scenario
from testbed.diag.reserve_frozen_placement import APPS, ARMS, OUT
from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator
from dfps.hsp import CompleteLayoutScores

PROTO = ROOT/'knowledge/synthesis/frozen-placement-score-ablation.md'
FREEZE = OUT/'freeze.json'

def sha(blob):
    return hashlib.sha256(blob).hexdigest()

def dump(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=1, allow_nan=False)+'\n')
    tmp.replace(path)

def windows():
    return json.loads((OUT/'reservation.json').read_text())['windows']

def artifacts():
    paths = [*sorted((ROOT/'dfps').glob('*.py')), *[ROOT/x for x in (
        'config/assumptions.yaml','testbed/sebs_profiles.json','testbed/network_profiles/host1-lan-120.json',
        'testbed/sebs_scenario.py','testbed/controller_check.py','testbed/frozen_live.py',
        'testbed/baselines_live.py','experiments/run.py','output/data-analysis/frozen2.py',
        'data/traces_cache/F1_dev_top200_devsel.npy','testbed/diag/hsp_complete_compare.py',
        'testbed/diag/hsp_record.py','testbed/diag/hsp_imitation.py','testbed/diag/hsp_complete_layout.py',
        'testbed/diag/host1_outcome_labels.py','testbed/diag/reserve_frozen_placement.py',
        'results/rl_policy.pt')], compare.CHECKPOINT, Path(__file__), OUT/'reservation.json', PROTO]
    return {str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths}

def scenario(app, w):
    return make_scenario(app,w['seed'],'medium',trace_window=w)

def signature(sc,sampler,initial,app):
    def arr(x):
        return sha(np.asarray(x).tobytes())
    assert sc.meta['network_model']=='HOST-1' and sc.meta['capacity_model']=='CAP-W2'
    return dict(arrivals=sha(json.dumps(sc.arrivals,separators=(',',':')).encode()),
                counts=arr(sc.ecc), weights=arr(sc.fw), storage=arr(sc.esc), hosts=arr(sc.network.hosts),
                network=arr(sc.network.h), initial=arr(initial), draw_seed=int(sampler.seed),
                draw_distribution=arr(sampler.q), expected=sum(t>=WARMUP.get(app,60.) for t,_,_ in sc.arrivals),
                trace_row=sc.meta['trace_row'],trace_offset_min=sc.meta['trace_offset_min'])

def freeze():
    if FREEZE.exists(): raise FileExistsError(FREEZE)
    cases={}
    for app in APPS:
        for w in windows():
            sig=signature(*scenario(app,w),app)
            assert all(sig[k]==w[k] for k in ('trace_row','trace_offset_min'))
            cases[f"{app}-{w['seed']}"]=sig
    dump(FREEZE,dict(artifacts=artifacts(),cases=cases))
    print('Frozen input cases',len(cases),flush=True)

class Completions(dict):
    def __init__(self):
        super().__init__()
        self.done_ids=set()

    def pop(self,key,default=None):
        if key in self:
            if key in self.done_ids: raise ValueError('duplicate measured completion')
            self.done_ids.add(key)
        return super().pop(key,default)

def cell(app,w,arm):
    signal.alarm(2700)
    torch.set_num_threads(1)
    seed=w['seed']
    path=OUT/f'{app}-s{seed}-{arm}.json'
    if path.exists(): raise FileExistsError(path)
    frozen=json.loads(FREEZE.read_text())
    if artifacts()!=frozen['artifacts']: raise ValueError('source freeze changed')
    sc,sampler,initial=scenario(app,w)
    sig=signature(sc,sampler,initial,app)
    if sig!=frozen['cases'][f'{app}-{seed}']: raise ValueError('scenario changed')
    builder=controller_check.systems('frozen7' if arm in ('on','off','f7') else arm)[0]
    sim,adj=builder(sc,initial,seed,warmup=WARMUP.get(app,60.),duration=DURATION.get(app,960.),exec_sampler=sampler)
    sim.win=Completions()
    sim.track_res=True
    if arm in ('on','off','f7') and not np.array_equal(sim.cnt.T,initial):
        raise ValueError('initial provisioned layout differs')
    decisions=[]
    model_calls=0
    nonzeros=0
    if arm in ('on','off'):
        model=CompleteLayoutScores()
        model.load_state_dict(torch.load(compare.CHECKPOINT,map_location='cpu',weights_only=True)['model'])
        def apply_score_mode(module,inputs,out):
            nonlocal model_calls,nonzeros
            model_calls+=1
            if not torch.isfinite(out).all(): raise ValueError('invalid raw score')
            effective=out if arm=='on' else torch.zeros_like(out)
            nonzeros+=int(torch.count_nonzero(effective))
            return effective
        model.register_forward_hook(apply_score_mode)
        allocator=CompleteLayoutAllocator(model,retain_locality=True,max_repair_moves=2,
                                          repair_state_budget=500,reconcile_counts=True)
        allocator.prepare_topology(sim)
        def allocate(s):
            start=time.perf_counter()
            proposed=allocator(s)
            d=allocator.decisions[-1]
            target=compare.fill_leftover(s,proposed,np.asarray(d['feasible_counts']))
            if (target@s.sc.fw>s.sc.ecc+1e-8).any() or (target<0).any() or (target.sum(axis=0)<1).any():
                raise ValueError('infeasible placement')
            decisions.append(dict(time=s.now,ms=(time.perf_counter()-start)*1000,
                                  fallback=bool(d['fallback']),reduced=int(sum(d['shortfall'])),
                                  target=target.sum(0).tolist()))
            return target
        adj.standalone_allocator=allocate
    applied=[]
    if adj is not None:
        orig=adj.decide
        def observed(s):
            changed=orig(s)
            applied.append(dict(time=s.now,counts=s.cnt.sum(1).tolist(),
                                layout=sha(s.cnt.tobytes()),changed=bool(changed)))
            return changed
        adj.decide=observed
    started=time.perf_counter()
    m=sim.run()
    sim.check_invariants()
    if arm in ('on','off'):
        if not (len(decisions)==len(applied)==model_calls>0 and (nonzeros>0)==(arm=='on')):
            raise ValueError('score intervention integrity failure')
    expected_ids={i for i,(t,_,_) in enumerate(sc.arrivals) if sim.in_window(t)}
    complete=(m['n_completed']==m['n_arrived']==sig['expected'] and not m['n_unfinished'] and sim.win.done_ids==expected_ids)
    def val(k):
        x=m.get(k)
        return float(x) if x is not None and np.isfinite(x) else None
    data=dict(app=app,seed=seed,arm=arm,complete=complete,inputs=sig,
              freeze_sha256=sha(FREEZE.read_bytes()),wall_s=time.perf_counter()-started,
              cohort=sha(np.array(sorted(sim.win.done_ids),dtype='<i8').tobytes()),
              metrics={k:val(k) for k in ('p99_makespan','p50_makespan','avg_makespan','n_arrived','n_completed','n_unfinished','n_moved','cold_starts')},
              cross_host_mb=m['resources']['cross_host_mb'],decisions=decisions,applied=applied,
              model_calls=model_calls,nonzero_effective_scores=nonzeros,event_hash=m['event_hash'])
    dump(path,data)
    signal.alarm(0)
    return path.name

def batch(workers):
    if not FREEZE.exists(): raise RuntimeError('freeze required')
    jobs=[(app,w,arm) for app in ('690.ml','660.map-reduce','650.vid','680.excamera')
          for arm in ('clu','rl','heu','on','off','f7') for w in windows()
          if not (OUT/f"{app}-s{w['seed']}-{arm}.json").exists()]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(cell,*job):job for job in jobs}
        for fut in as_completed(futures):
            try: print('complete',fut.result(),flush=True)
            except Exception as exc: print('failed',futures[fut],repr(exc),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('command',choices=('freeze','batch'))
    p.add_argument('--workers',type=int,default=5)
    a=p.parse_args()
    if a.command=='freeze': freeze()
    else: batch(a.workers)
