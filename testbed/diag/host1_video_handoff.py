"""Replay saved HOST-1 Video layouts and observe producer handoffs and waits."""
import argparse,collections,json,sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from dfps.solution import BUSY
from testbed.sim_sweep import one
PROFILE='testbed/network_profiles/host1-lan-120.json'

def run(seed,arm):
    saved=json.loads((ROOT/f'results/host-network/placement-headroom/650.vid.s{seed}.json').read_text())
    expected=saved[arm]; layouts=saved['reference_layouts' if arm=='base' else 'search_layouts']; index=0; edges=[]; starts={}; simbox=[]
    def place(sim,target):
        nonlocal index
        if not simbox: simbox.append(sim)
        item=layouts[index]; index+=1
        if item['time']!=sim.now: raise ValueError('layout time differs')
        return np.asarray(item['layout'])
    done=Sim._ev_done; start=Sim._start
    def observed_done(sim,ins,token,c):
        run=ins.run
        if run is None or ins.token!=token: return done(sim,ins,token,c)
        r,wf,parent,producer=run.req,run.req.wf,run.task,ins.node
        pending=[]
        if sim.in_window(sim.now):
            for child in wf.children[parent]:
                f=wf.ft[child]; old=int(r.plan[child]); size=wf.input_total(child)
                count=int(sim.cnt[f,producer]); idle=int(sim._late_idle[producer][f]); queued=len(sim.queue[producer][f])
                free=float(sim.esc[producer]-sim.storage_used[producer]+(size if producer==old else 0.))
                if count<=0: local='no_replica'
                elif free<size-1e-9: local='no_storage'
                elif idle>queued: local='idle_available'
                elif idle>0: local='idle_but_queued'
                elif any(i.state==BUSY for i in sim.inst[producer][f] if i.swap_to is None): local='busy'
                else: local='not_ready'
                pending.append(dict(req=r.id,parent=parent,child=child,source_f=int(wf.ft[parent]),target_f=int(f),producer=int(producer),local_state=local,
                                    input_mb=float(wf.ss[(parent,child)]),idle=idle,queued=queued,join=len(wf.parents[child])>1))
        ret=done(sim,ins,token,c)
        for x in pending:
            dest=int(r.plan[x['child']]); x['selected']=dest
            x['route']='same_node' if dest==producer else ('same_host' if sim.net.hosts[dest]==sim.net.hosts[producer] else 'cross_host')
            edges.append(x)
        return ret
    def observed_start(sim,ins,run):
        if run.t_first is not None:
            starts[(run.req.id,run.task)]={'wait_s':float(sim.now-run.t_first),'actual_node':int(ins.node),'moves':int(run.n_moves)}
        return start(sim,ins,run)
    with patch.object(Sim,'_ev_done',observed_done),patch.object(Sim,'_start',observed_start):
        result=one(('frozen7','650.vid',seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
    if index!=len(layouts): raise ValueError('missing layout decisions')
    for k in ('event_hash','avg_makespan','p50_makespan','p99_makespan','n_arrived','n_completed','n_unfinished'):
        if result[k]!=expected[k]: raise ValueError('replay mismatch '+k)
    for x in edges:
        match=starts.get((x['req'],x['child']))
        if match is None: raise ValueError('consumer did not start')
        x.update(match)
    groups={}
    for parent,child in ((0,1),(0,2),(1,3),(2,3)):
        a=[x for x in edges if x['parent']==parent and x['child']==child]
        waits=np.array([x['wait_s'] for x in a]); routes=collections.Counter(x['route'] for x in a); local=collections.Counter(x['local_state'] for x in a)
        remote=collections.Counter(x['local_state'] for x in a if x['route']!='same_node')
        mb=collections.defaultdict(float)
        for x in a: mb[x['route']]+=x['input_mb']
        groups[f'{parent}->{child}']={'n':len(a),'routes':dict(routes),'route_mb':dict(mb),'local_state':dict(local),'remote_local_state':dict(remote),'mean_wait_s':float(waits.mean()) if len(waits) else None,'p95_wait_s':float(np.percentile(waits,95)) if len(waits) else None,'p99_wait_s':float(np.percentile(waits,99)) if len(waits) else None,'moved':sum(x['moves']>0 for x in a),'actual_diff_selected':sum(x['actual_node']!=x['selected'] for x in a)}
    return {'seed':seed,'arm':arm,'result':{k:result[k] for k in ('event_hash','avg_makespan','p50_makespan','p99_makespan','n_completed')},'edges':groups,'observations':edges}

if __name__=='__main__':
 p=argparse.ArgumentParser(); p.add_argument('seed',type=int);p.add_argument('arm',choices=('base','search'));a=p.parse_args()
 out=ROOT/'results/host-network/video-handoff-diagnostic';out.mkdir(parents=True,exist_ok=True)
 result=run(a.seed,a.arm); (out/f's{a.seed}.{a.arm}.json').write_text(json.dumps(result,indent=1)); print('finished',a.seed,a.arm,flush=True)
