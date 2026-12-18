"""Observe eligible idle replicas when Video tasks first enqueue on saved F7 layouts."""
import argparse,json,sys,math
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.sim_sweep import one
PROFILE='testbed/network_profiles/host1-lan-120.json'

def run(seed,arm):
    saved=json.loads((ROOT/f'results/host-network/placement-headroom/650.vid.s{seed}.json').read_text())
    expected=saved[arm];layouts=saved['reference_layouts' if arm=='base' else 'search_layouts'];idx=0
    previous=json.loads((ROOT/f'results/host-network/video-latency-diagnostic/s{seed}.{arm}.json').read_text())['requests']
    previous.sort(key=lambda x:x['makespan_s']); tail={r['id'] for r in previous[-math.ceil(.01*len(previous)): ]}; paths={r['id']:r['path'] for r in previous}; rows={}
    def place(sim,target):
        nonlocal idx
        row=layouts[idx];idx+=1
        if row['time']!=sim.now:raise ValueError('layout time mismatch')
        return np.asarray(row['layout'])
    enq=Sim._enqueue; start=Sim._start
    def observed_enqueue(sim,run,k):
        if run.t_first is None and sim.cnt[run.f,k]>0 and sim.in_window(run.req.t_arr) and run.task in (0,1,2):
            available=[]; nodes_with_containers=0
            for node in range(sim.N):
                f=run.f
                if sim.cnt[f,node]<=0:continue
                nodes_with_containers+=1
                free=sim.esc[node]-sim.storage_used[node]+(run.total if node==k else 0.)
                if free<run.total-1e-9:continue
                excess=max(0,int(sim._late_idle[node][f])-len(sim.queue[node][f]))
                if excess:available.append((node,excess))
            same=sum(n for node,n in available if node!=k and sim.net.hosts[node]==sim.net.hosts[k]); remote=sum(n for node,n in available if sim.net.hosts[node]!=sim.net.hosts[k]); here=sum(n for node,n in available if node==k)
            key=(run.req.id,run.task)
            rows[key]={'req':run.req.id,'task':run.task,'tail':run.req.id in tail,'critical':run.task in paths.get(run.req.id,[]),'destination':int(k),'replicas_here':int(sim.cnt[run.f,k]),'idle_here':int(sim._late_idle[k][run.f]),'queue_here':len(sim.queue[k][run.f]),'available_here':here,'available_other_same_host':same,'available_other_hosts':remote,'nodes_with_replicas':nodes_with_containers,'available_total':sum(n for _,n in available)}
        return enq(sim,run,k)
    def observed_start(sim,ins,run):
        key=(run.req.id,run.task)
        if key in rows:
            rows[key].update(wait_s=float(sim.now-run.t_first),actual_node=int(ins.node),moves=int(run.n_moves))
        return start(sim,ins,run)
    with patch.object(Sim,'_enqueue',observed_enqueue),patch.object(Sim,'_start',observed_start):
        result=one(('frozen7','650.vid',seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
    for k in ('event_hash','avg_makespan','p50_makespan','p99_makespan','n_arrived','n_completed','n_unfinished'):
        if result[k]!=expected[k]:raise ValueError('replay mismatch '+k)
    if idx!=len(layouts):raise ValueError('missing layout decisions')
    if any('wait_s' not in x for x in rows.values()):raise ValueError('missing start')
    return {'seed':seed,'arm':arm,'event_hash':result['event_hash'],'tail_requests':len(tail),'tasks':list(rows.values())}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('seed',type=int);p.add_argument('arm',choices=('base','search'));a=p.parse_args()
    out=ROOT/'results/host-network/video-idle-replicas';out.mkdir(parents=True,exist_ok=True)
    data=run(a.seed,a.arm);(out/f's{a.seed}.{a.arm}.json').write_text(json.dumps(data));print('finished',a.seed,a.arm,'tasks',len(data['tasks']),flush=True)
