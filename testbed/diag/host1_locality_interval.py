"""Reproduce first 60s after a registered placement, recording cross-host events."""
import json, sys
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ProcessPoolExecutor, as_completed
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import simulate_candidate,digest_arrivals

DATA=ROOT/'results/host-network/joint-candidate-pilot'; BASE=ROOT/'results/host-network/outcome-labels/cells'; OUT=ROOT/'results/host-network/locality-target-development/intervals'
class StopInterval(Exception): pass

def one(job):
    key,cid,layout=job; app, ss, level=key.rsplit('.',2); seed=int(ss[1:]); path=OUT/f'{key}.c{cid}.json'
    if path.exists(): return str(path)
    bank=json.loads((BASE/f'{key}.json').read_text()); assert digest_bank(bank)
    values={'initial_mb':0.,'measured_mb':0.,'events':0}; at=Sim._track_transfer; adjust=Sim._ev_adjust
    def track(sim,kind,a):
        xl=sim.__dict__.get('_xl',[]); ent=[]
        if kind=='state' and xl: ent=xl[-1:]
        elif kind=='enqueue' and xl and hasattr(a,'sizes') and len(xl)>=len(a.sizes): ent=xl[-len(a.sizes):]
        if 12 <= sim.now < 72:
            mb=sum(float(m) for u,v,m in ent if sim.net.hosts[u]!=sim.net.hosts[v])
            values['initial_mb']+=mb; values['events']+=len(ent)
            if sim.now>=60: values['measured_mb']+=mb
        return at(sim,kind,a)
    def stop(sim,a,b,c):
        if sim.now>=72:
            if digest_arrivals(sim)!=bank['arrival_hash']: raise ValueError('arrival hash mismatch')
            raise StopInterval
        return adjust(sim,a,b,c)
    with patch.object(Sim,'_track_transfer',track),patch.object(Sim,'_ev_adjust',stop):
        try: simulate_candidate(app,seed,level,bank,{'id':cid,'layout':layout})
        except StopInterval: pass
        else: raise ValueError('did not reach interval boundary')
    values.update(condition=key,candidate_id=cid,arrival_hash=bank['arrival_hash'],decision_hash=bank['decision_hash'])
    path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(values));tmp.replace(path)
    return str(path)

def digest_bank(bank): return bool(bank['arrival_hash'] and bank['decision_hash'])

def main():
    manifest=json.loads((DATA/'manifest.json').read_text()); jobs=[]
    for c in manifest['conditions']:
        inp=json.loads((DATA/c['files']['inputs']['path']).read_text())
        jobs.extend((c['id'],x['id'],x['layout']) for x in inp['candidates'])
    with ProcessPoolExecutor(max_workers=4) as pool:
        for n,f in enumerate(as_completed([pool.submit(one,j) for j in jobs]),1):
            print(n,'/',len(jobs),f.result(),flush=True)
if __name__=='__main__':main()
