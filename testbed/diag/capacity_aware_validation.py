"""Frozen synthetic development validation of capacity-aware join routing."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import time

import numpy as np
from dfps.dispatchers import _transfer
from dfps.nsga2 import PlacementProblem
from dfps.traces import thin_arrivals
from testbed import controller_check, sebs_scenario

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results/host-network/capacity-aware-validation-v1'
PROTOCOL = ROOT / 'knowledge/synthesis/capacity-aware-routing-validation.md'
APPS = ('660.map-reduce','690.ml','650.vid','680.excamera')
SEEDS = tuple(range(41001,41007))
PROFILE = str(ROOT / 'testbed/network_profiles/host1-lan-120.json')
DURATION, WARMUP, DECISION = 960., 60., 4


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',',':'), allow_nan=False).encode()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+'\n')
    tmp.replace(path)


def scenario(app, seed):
    idx = APPS.index(app)
    sc, sampler = sebs_scenario.build(seed, apps=[app], rho=.5 if (seed-41001)%2==0 else .9,
        ne=10, duration_s=DURATION, arrivals='poisson', weights='memory',
        network_model='HOST-1', network_profile=PROFILE)
    base = float(sc.meta['rate_per_s'])
    pattern = np.array([.5,1.5,1.,.75,1.25])
    pattern = pattern/pattern.mean()
    rates = base*np.resize(pattern, int(DURATION/60))
    rng = np.random.default_rng(np.random.SeedSequence([20261217,seed,idx,1]))
    sc.arrivals = thin_arrivals(rates[None,:],60.,DURATION,10,rng)
    initial = PlacementProblem(sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]),
                               fw=sc.fw).random(np.random.default_rng(seed))
    return sc, sampler, initial, float(rates.mean()*sc.meta['work_per_request_s'][0]/sc.ecc.sum())


def choose(s, wf, plan, task, assigned):
    f = int(wf.ft[task])
    free = s.esc - s.storage_used
    for t,k in plan.items():
        if t != task:
            free[k] -= wf.input_total(t)
    ks = np.flatnonzero((s.cnt[f]>0) & (free >= wf.input_total(task)-1e-9))
    if not len(ks):
        return plan[task]
    sources = [(plan[p],wf.ss[p,task]) for p in wf.parents[task]]
    transfer = _transfer(s,ks,sources)
    def score(i):
        k = int(ks[i])
        n = s.cnt[f,k]
        busy = n - s._late_idle[k][f]
        return (transfer[i]+s.exec_time[f]*(assigned.get((f,k),0)+busy+1)/n,
                k != plan[task], k)
    return int(ks[min(range(len(ks)), key=score)])


class Router:
    def __init__(self, s, enabled):
        self.assigned = {}
        self.pending = {}
        self.enabled = enabled
        self.changes = 0
        self.plans = 0
        dispatch, start, move = s.dispatcher, s._start, s.relocate
        assert s.late_bind and not s.join_bind and s._late_idle is not None
        def add(f,k,n):
            key = (f,k)
            self.assigned[key] = self.assigned.get(key,0)+n
            assert self.assigned[key]>=0
        def plan(sim, req):
            p = dispatch(sim,req)
            if p is None:
                return None
            # Reserve the other tasks before revising joins, then account for
            # each join once until it starts, including time spent in transit.
            for t in range(req.wf.n):
                if len(req.wf.parents[t]) < 2:
                    continue
                old = p[t]
                if self.enabled:
                    p[t] = choose(s,req.wf,p,t,self.assigned)
                self.plans += 1
                self.changes += int(old != p[t])
                f,k = int(req.wf.ft[t]),int(p[t])
                self.pending[req.id,t] = (f,k)
                add(f,k,1)
            return p
        def started(ins,run):
            key = (run.req.id,run.task)
            if key in self.pending:
                f,k = self.pending.pop(key)
                assert k==ins.node
                add(f,k,-1)
            return start(ins,run)
        def relocated(run,dest):
            key = (run.req.id,run.task)
            if key in self.pending:
                f,k = self.pending[key]
                assert k==run.node
                add(f,k,-1)
                add(f,int(dest),1)
                self.pending[key] = (f,int(dest))
            return move(run,dest)
        s.dispatcher, s._start, s.relocate = plan, started, relocated


def alternatives(s, target, current):
    """Enumerate feasible 1-for-1 exchanges and select two by DAG locality."""
    x = np.asarray(target,dtype=int)
    cur = np.asarray(current,dtype=int)
    weights, cap = s.sc.fw, s.sc.ecc
    edges = [(w.ft[u],w.ft[v],size) for w in s.sc.workflows for (u,v),size in w.ss.items()]
    h = np.asarray(s.net.h)
    def cost(y):
        share = y / y.sum(axis=0)
        return sum(float(v * (share[:,a] @ h @ share[:,b])) for a,b,v in edges)
    budget = int(abs(x-cur).sum())
    pool = []
    for a in range(s.N):
        for b in range(a+1,s.N):
            for f in np.flatnonzero(x[a]):
                for g in np.flatnonzero(x[b]):
                    if f==g:
                        continue
                    y = x.copy()
                    y[a,f]-=1; y[b,g]-=1
                    y[a,g]+=1; y[b,f]+=1
                    if np.any(y @ weights > cap+1e-8) or abs(y-cur).sum()>budget:
                        continue
                    pool.append((cost(y), y.tobytes(), y))
    pool.sort(key=lambda z:(z[0],z[1]))
    if not pool:
        return []
    chosen = [pool[0][2]]
    # Choose the next best locality candidate with a distinct physical-host assignment.
    hosts = np.asarray(s.net.hosts)
    first = np.stack([chosen[0][hosts==h].sum(0) for h in np.unique(hosts)])
    for _,_,y in pool[1:]:
        grouped = np.stack([y[hosts==h].sum(0) for h in np.unique(hosts)])
        if not np.array_equal(grouped,first):
            chosen.append(y)
            break
    return chosen


def run(app, seed, arm):
    sc, sampler, initial, load = scenario(app,seed)
    draws = []
    class Keyed:
        def for_run(self,f,r,t):
            v = float(sampler.for_run(f,r,t))
            draws.append((int(f),int(r),int(t),v))
            return v
    build,_,_ = controller_check.systems('frozen7')
    s, adj = build(sc,initial,seed,warmup=WARMUP,duration=DURATION,exec_sampler=Keyed(),
                   record_requests=True)
    s.track_res = True
    router = Router(s,arm!='native')
    count, record, applied = 0, {}, [False]
    def capture(sim, current, target, wf_rate, fn_rate, actions):
        nonlocal count
        count += 1
        if count != DECISION:
            return
        record.update(time=float(sim.now), prefix=sim._hash.hexdigest(), current=digest(current.tolist()),
                      target=digest(target.tolist()))
        if arm in ('corrected','alt1','alt2'):
            record['alternatives'] = [x.tolist() for x in alternatives(sim,target,current)]
    def place(sim,target):
        if count != DECISION or arm not in ('alt1','alt2'):
            return target
        choices = record['alternatives']
        idx = int(arm[-1])-1
        if idx < len(choices):
            applied[0] = True
            return np.asarray(choices[idx],dtype=int)
        return target
    adj.placement_recorder, adj.placement_policy = capture, place
    t0,cpu = time.perf_counter(),time.process_time()
    result = s.run()
    s.check_invariants()
    assert count>=DECISION and not router.pending and not any(router.assigned.values())
    assert result['n_arrived']==result['n_completed']>0 and result['n_unfinished']==0
    requests = sorted((int(r),float(t),float(lat)) for r,t,lat,_ in s.request_log)
    assert len(requests)==result['n_completed']
    # Sorting by identity makes draw hashes independent of execution order.
    draws.sort(key=lambda z:(z[1],z[2],z[0]))
    pairing = dict(arrivals=digest(sc.arrivals), initial=digest(initial.tolist()),
                   draws=digest(draws), cohort=digest([(r,t) for r,t,_ in requests]))
    metrics = {k:result[k] for k in ('n_arrived','n_completed','n_unfinished','p99_makespan',
               'avg_makespan','n_moved','cold_starts','event_hash')}
    metrics['cross_host_mb_per_completion'] = float(getattr(s,'_tr_cross_host_mb',0))/len(requests)
    lat_path = OUT / f'{app}.s{seed}.{arm}.npz'
    np.savez_compressed(lat_path, ids=np.asarray([r for r,_,_ in requests],dtype=np.int64),
                        lat=np.asarray([lat for _,_,lat in requests]))
    extra = {}
    if arm == 'corrected':
        native = np.load(OUT / f'{app}.s{seed}.native.npz')
        assert np.array_equal(native['ids'], [r for r,_,_ in requests])
        delta = np.asarray([lat for _,_,lat in requests])-native['lat']
        extra = dict(paired_faster=int(sum(delta < -1e-9)), paired_slower=int(sum(delta > 1e-9)),
                     worst_loss_s=float(delta.max()))
    return dict(**extra, applied=applied[0], app=app,seed=seed,arm=arm,load=load,metrics=metrics,decision=record,pairing=pairing,
                joins=router.plans,changed=router.changes,wall_s=time.perf_counter()-t0,
                cpu_s=time.process_time()-cpu,latencies=requests)


def frozen_files():
    names = ('dfps/sim.py','dfps/o3s.py','dfps/dispatchers.py','dfps/root_routing.py',
             'dfps/network.py','dfps/solution.py','dfps/traces.py','testbed/sebs_scenario.py',
             'testbed/sebs_profiles.json','testbed/frozen_live.py','testbed/controller_check.py',
             'testbed/network_profiles/host1-lan-120.json','testbed/diag/capacity_aware_report.py')
    return [Path(__file__).resolve(), PROTOCOL, *[ROOT / p for p in names]]


def freeze():
    if OUT.exists():
        raise FileExistsError(OUT)
    save(OUT/'freeze.json',dict(files={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                                       for p in frozen_files()}, apps=APPS,seeds=SEEDS,
                               arms=['native','corrected','alt1','alt2']))


def verify():
    reg = json.loads((OUT/'freeze.json').read_text())
    actual = {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in frozen_files()}
    assert reg['files']==actual
    return hashlib.sha256((OUT/'freeze.json').read_bytes()).hexdigest()


def job(app,seed,arm,stamp):
    path = OUT/f'{app}.s{seed}.{arm}.json'
    if path.exists():
        data = json.loads(path.read_text())
        assert data['stamp']==stamp
        return path.name
    data = run(app,seed,arm)
    data['stamp']=stamp
    save(path,data)
    return path.name


def main():
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['freeze','run','report'])
    p.add_argument('--workers',type=int,default=4)
    a=p.parse_args()
    if a.stage=='freeze':
        freeze()
        return
    stamp=verify()
    if a.stage=='report':
        from testbed.diag.capacity_aware_report import report
        report(OUT,APPS,SEEDS,stamp)
        return
    # Native and corrected first. Alternative branches are paired to corrected.
    for arms in (('native',),('corrected',),('alt1','alt2')):
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            jobs=[pool.submit(job,app,seed,arm,stamp) for app in APPS for seed in SEEDS for arm in arms]
            for f in as_completed(jobs):
                print(f.result(),flush=True)


if __name__=='__main__':
    main()
