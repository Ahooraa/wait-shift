"""Frozen six-case placement mechanism traces, using existing matched training states."""
import argparse, gzip, hashlib, json, os, time
from pathlib import Path
from unittest.mock import patch
import numpy as np
from dfps.solution import BUSY
from dfps.coverage_placement import validate_layout
from testbed.diag import host1_outcome_labels as old
from testbed.diag.coverage_placement_preflight import ROOT, OUT, read, write
from testbed.diag.run_coverage_placement import verify, result_path, layout_hash, require
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes

DEST=OUT/'mechanism-stage1'
CASES=[('660.map-reduce',12108),('660.map-reduce',12123),('660.map-reduce',12127),('690.ml',12131),('680.excamera',12108),('650.vid',12114)]

class Sink:
    def __init__(self, path):
        self.f=gzip.open(path,'wt',compresslevel=3)
    def append(self, value):
        self.f.write(json.dumps(value,separators=(',',':'))+'\n')
    def close(self): self.f.close()


def manifest():
    cases=[]
    for app,seed in CASES:
        c=next(c for c in verify()['cases'] if c['case']['app']==app and c['case']['seed']==seed)
        t=lambda k:read(result_path(c,k))['metrics']['p99_makespan']
        if app=='650.vid': alt=max(c['picks'], key=t)
        else: alt=min(c['picks'],key=t)
        # For the harmful MR case use the coverage selection rather than the best.
        if app=='660.map-reduce' and seed==12123: alt=c['coverage']
        keys=list(dict.fromkeys([c['native'],alt]+([c['coverage']] if app=='660.map-reduce' and seed==12108 else [])))
        cases.append(dict(app=app,seed=seed,decision=c['case']['decision'],keys=keys))
    return dict(purpose='exploratory attribution on consumed states',cases=cases,selection='native plus best saved candidate, except MR12123 coverage and Video worst; MR12108 also coverage', limitations='task wait uses first enqueue to execution start; snapshots at controller callbacks; outcomes descriptive')


def run(case,key):
    c=next(c for c in verify()['cases'] if c['case']['app']==case['app'] and c['case']['seed']==case['seed'])
    a=c['case']; bank=read(ROOT/a['path'])['bank']; x=np.asarray(c['layouts'][key],dtype=int)
    ref=read(result_path(c,key)); out=DEST/f"{a['app']}.s{a['seed']}.{key[:12]}"
    if Path(str(out)+'.json').exists(): return
    task=Sink(str(out)+'.tasks.gz.tmp'); req=Sink(str(out)+'.requests.gz.tmp'); move=Sink(str(out)+'.moves.gz.tmp')
    snapshots=[]; _,_,make,init,sims,draws=_track_context(a['app'],a['seed'],a['demand'],bank)
    def setup(app,seed,level):
        sim,adj=init(app,seed,level); sim.trace=None
        run0=adj.run
        def observe(s):
            if s.now >= bank['observation']['time']-1e-8:
                snapshots.append(dict(t=s.now,layout=s.cnt.T.tolist(),queues=[[len(q) for q in row] for row in s.queue],busy=[[sum(i.state==BUSY for i in inst) for inst in row] for row in s.inst]))
            return run0(s)
        adj.run=observe
        return sim,adj
    def validate(layout,target,cur,weights,capacity): require(validate_layout(layout,c['counts'],weights,capacity),'invalid layout')
    start=time.monotonic()
    trace={'tasks':task,'reqs':req,'moves':move}
    original_done=old.Sim._ev_done
    original_relocate=old.Sim.relocate
    def recorded_done(s,*args):
        previous=s.trace; s.trace=trace
        try: return original_done(s,*args)
        finally: s.trace=previous
    def recorded_relocate(s,*args):
        previous=s.trace; s.trace=trace
        try: return original_relocate(s,*args)
        finally: s.trace=previous
    try:
        with patch.object(old,'make_scenario',make),patch.object(old,'init_sim',setup),patch.object(old.Sim,'_ev_done',recorded_done),patch.object(old.Sim,'relocate',recorded_relocate):
            result=old.simulate_candidate(a['app'],a['seed'],a['demand'],bank,dict(id=0,layout=x.tolist()),layout_validator=validate)
        sim=sims[0]; hashes=_finish_hashes(sim,draws)
        require(hashes==ref['hashes'],'matching failed')
        for f in ('event_hash','p99_makespan','n_completed','n_moved','cold_starts'):
            require(result['metrics'][f]==ref['metrics'][f],f+' parity failed')
        for sink in (task,req,move):sink.close()
        for ext in ('tasks','requests','moves'):
            os.replace(str(out)+f'.{ext}.gz.tmp',str(out)+f'.{ext}.gz')
        write(Path(str(out)+'.json'),dict(case=a,layout=key,metrics=result['metrics'],hashes=hashes,snapshots=snapshots,elapsed_s=time.monotonic()-start,parity=True))
        print(a['app'],a['seed'],key[:12],round(time.monotonic()-start,1),flush=True)
    finally:
        for sink in (task,req,move):
            if not sink.f.closed:sink.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--freeze',action='store_true');p.add_argument('--run',action='store_true'); args=p.parse_args();DEST.mkdir(parents=True,exist_ok=True)
    f=DEST/'manifest.json'
    if args.freeze:
        require(not f.exists(),'manifest exists'); m=manifest();m['script_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest();write(f,m);print(json.dumps(m,indent=2))
    if args.run:
        m=read(f);require(m['script_sha256']==hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'script changed')
        for c in m['cases']:
            for k in c['keys']:run(c,k)
