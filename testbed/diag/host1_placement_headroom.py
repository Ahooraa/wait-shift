"""Count-matched HOST-1 placement headroom diagnostic; no model training."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import time
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from dfps.o3s import clone_scores
from dfps.root_routing import queue_aware_roots
from testbed.diag.hsp_explore import swaps, structured_candidates
from testbed.sim_sweep import one

PROFILE='testbed/network_profiles/host1-lan-120.json'
ORIGINAL=Sim._track_transfer
CURRENT=None

def track(self,kind,a):
    if CURRENT is not None and self is CURRENT['sim']:
        xl=self.__dict__.get('_xl',[])
        ent=xl[-1:] if kind=='state' and xl else (xl[-len(a.sizes):] if kind=='enqueue' and xl and hasattr(a,'sizes') and a.sizes and len(xl)>=len(a.sizes) else [])
        if ent and self.in_window(self.now):
            for i,j,mb in ent:
                typ='same_node' if i==j else ('same_host' if self.net.hosts[i]==self.net.hosts[j] else 'cross_host')
                key=('relocation_' if kind=='enqueue' else 'handoff_')+typ
                CURRENT['traffic'][key]=CURRENT['traffic'].get(key,0.)+mb
    return ORIGINAL(self,kind,a)


def run(app,seed):
    global CURRENT
    Sim._track_transfer=track
    reference=[]
    def simulate(search):
        global CURRENT
        state={'sim':None,'traffic':{}}; CURRENT=state
        layouts=[]; decisions=[]; rng=np.random.default_rng(seed+88712)
        def place(sim,target):
            if state['sim'] is None: state['sim']=sim
            if sim.dispatcher is not queue_aware_roots: raise ValueError('router changed')
            chosen=target
            if search:
                ref=reference[len(layouts)]
                if sim.now!=ref['time']: raise ValueError('decision time mismatch')
                saved=np.asarray(ref['layout']); fallback=not np.array_equal(target.sum(axis=0),saved.sum(axis=0)); base=saved if fallback else target
                label='warmup'; scores=[]; count=0; elapsed=0.
                if sim.in_window(sim.now):
                    started=time.perf_counter(); _,rates=sim.adjuster.forecast(sim)
                    alternatives=list(structured_candidates(sim,base,rng,rates))[:2]
                    alternatives += [(f'swaps_{n}',swaps(base,sim.sc.fw,sim.sc.ecc,n,rng)) for n in (2,5,10)]
                    options=[('base',base)]; seen={base.tobytes()}
                    for name,x in alternatives:
                        if x is None or x.tobytes() in seen: continue
                        if (x<0).any() or not np.array_equal(x.sum(axis=0),saved.sum(axis=0)) or (x@sim.sc.fw>sim.sc.ecc+1e-9).any(): raise ValueError('invalid candidate')
                        seen.add(x.tobytes()); options.append((name,x))
                    horizon=min(30.,sim.duration-sim.now); period=min(sim.now,sim.adjuster.horizon)
                    past=sim.adjuster.past_arrivals(sim)
                    fc=[(t+i*period,w,n) for i in range(1,math.ceil(horizon/period)+1) for t,w,n in past if sim.now<=t+i*period<sim.now+horizon]
                    scores=clone_scores(sim,[x for _,x in options],horizon,fc=fc)
                    if len(scores)!=len(options) or not np.isfinite(scores).all(): raise ValueError('forecast failed')
                    index=min(range(len(scores)),key=lambda k:(scores[k],k)); label,chosen=options[index]; count=len(options); elapsed=time.perf_counter()-started
                else: chosen=saved
                decisions.append({'time':sim.now,'choice':label,'count_fallback':fallback,'forecast_count':count,'scores':scores,'wall_s':elapsed})
            layouts.append({'time':sim.now,'layout':chosen.tolist()}); return chosen
        result=one(('frozen7',app,seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
        sim=state['sim']; sim.check_invariants()
        if len(layouts)!=len(sim.adjuster.log): raise ValueError('layout count mismatch')
        result.update(arrival_hash=hashlib.sha256(json.dumps(sim.sc.arrivals,separators=(',',':')).encode()).hexdigest(),traffic=state['traffic'],decisions=decisions)
        return result,layouts
    try:
        base,reference=simulate(False)
        trial,layouts=simulate(True)
        for k in ('arrival_hash','n_arrived','capacity_model','capacity_total','rho_effective','n_nodes'):
            if base[k]!=trial[k]: raise ValueError('scenario mismatch '+k)
        if len(reference)!=len(layouts): raise ValueError('decision count mismatch')
        for a,b in zip(reference,layouts):
            if a['time']!=b['time'] or not np.array_equal(np.asarray(a['layout']).sum(axis=0),np.asarray(b['layout']).sum(axis=0)): raise ValueError('counts/timing mismatch')
        return {'app':app,'seed':seed,'base':base,'search':trial,'reference_layouts':reference,'search_layouts':layouts}
    finally: CURRENT=None; Sim._track_transfer=ORIGINAL

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('app'); p.add_argument('seed',type=int); a=p.parse_args()
    print('RESULT_JSON='+json.dumps(run(a.app,a.seed)),flush=True)
