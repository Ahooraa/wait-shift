"""Charge an extra input move to an idle eligible replica before first enqueue."""
import argparse,collections,json,sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.sim_sweep import one
PROFILE='testbed/network_profiles/host1-lan-120.json'

def run(seed,arm,intervene):
    saved=json.loads((ROOT/f'results/host-network/placement-headroom/650.vid.s{seed}.json').read_text())
    expected=saved[arm];layouts=saved['reference_layouts' if arm=='base' else 'search_layouts'];idx=0; seen=set(); actions=[]; completed={}; stats=collections.Counter()
    def place(sim,target):
        nonlocal idx
        row=layouts[idx];idx+=1
        if row['time']!=sim.now:raise ValueError('layout mismatch')
        return np.asarray(row['layout'])
    enq=Sim._enqueue; done=Sim._ev_done
    def maybe_redirect(sim,run,k):
        key=(run.req.id,run.task)
        if not intervene or run.task not in (0,1,2) or not sim.in_window(run.req.t_arr) or run.t_first is not None or key in seen or sim.cnt[run.f,k]<=0:
            return enq(sim,run,k)
        seen.add(key); f=run.f; idle=int(sim._late_idle[k][f]); queued=len(sim.queue[k][f]); count=int(sim.cnt[f,k])
        if idle>queued:
            stats['destination_idle']+=1
            return enq(sim,run,k)
        stats['destination_would_wait']+=1; best=None
        for node in range(sim.N):
            if node==k or sim.cnt[f,node]<=0 or sim._late_idle[node][f]<=len(sim.queue[node][f]):continue
            if sim.esc[node]-sim.storage_used[node]<run.total-1e-9:continue
            delay=sim.move_cost*sum(sim.net.stt(size,k,node) for size in run.sizes)
            option=(delay,node)
            if best is None or option<best: best=option
        if best is None:
            stats['no_idle_alternative']+=1
            return enq(sim,run,k)
        stats['idle_alternative']+=1; predicted=(queued+1-idle)*float(sim.exec_time[f])/count
        if best[0]>=predicted-1e-12:
            stats['transfer_not_worth_estimated_wait']+=1
            return enq(sim,run,k)
        delay,node=best; stats['redirected']+=1
        actions.append({'req':run.req.id,'task':run.task,'time':float(sim.now),'source':int(k),'destination':int(node),'extra_transfer_s':float(delay),'input_mb':float(run.total),'estimated_wait_s':float(predicted),'same_host':bool(sim.net.hosts[k]==sim.net.hosts[node])})
        sim.relocate(run,node)
    def record_done(sim,ins,token,c):
        run=ins.run
        if run is not None and ins.token==token and run.req.left==1 and sim.in_window(run.req.t_arr): completed[run.req.id]=float(sim.now-run.req.t_arr)
        return done(sim,ins,token,c)
    with patch.object(Sim,'_enqueue',maybe_redirect),patch.object(Sim,'_ev_done',record_done):
        result=one(('frozen7','650.vid',seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
    if idx!=len(layouts):raise ValueError('layout count mismatch')
    if not intervene:
        for k in ('event_hash','avg_makespan','p50_makespan','p99_makespan','n_arrived','n_completed','n_unfinished'):
            if result[k]!=expected[k]:raise ValueError('baseline replay mismatch '+k)
    if len(completed)!=result['n_completed']:raise ValueError('request count mismatch')
    return {'result':result,'stats':dict(stats),'actions':actions,'requests':completed}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('seed',type=int);p.add_argument('arm',choices=('base','search'));a=p.parse_args()
 base=run(a.seed,a.arm,False); trial=run(a.seed,a.arm,True)
 if set(base['requests'])!=set(trial['requests']):raise ValueError('completed request cohorts differ')
 out=ROOT/'results/host-network/video-reroute-counterfactual';out.mkdir(parents=True,exist_ok=True)
 (out/f's{a.seed}.{a.arm}.json').write_text(json.dumps({'seed':a.seed,'arm':a.arm,'base':base,'trial':trial},indent=1));print('finished',a.seed,a.arm,'redirected',len(trial['actions']),flush=True)
