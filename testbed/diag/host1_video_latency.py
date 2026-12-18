"""Attribute Video makespans to observed critical-path intervals under saved layouts."""
import argparse,json,sys,collections
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.sim_sweep import one
PROFILE='testbed/network_profiles/host1-lan-120.json'

def run(seed,arm):
    saved=json.loads((ROOT/f'results/host-network/placement-headroom/650.vid.s{seed}.json').read_text())
    expected=saved[arm]; layouts=saved['reference_layouts' if arm=='base' else 'search_layouts']; idx=0
    records={}; context=[]; original_at=Sim._at; original_done=Sim._ev_done
    def place(sim,target):
        nonlocal idx
        row=layouts[idx];idx+=1
        if row['time']!=sim.now:raise ValueError('layout mismatch')
        return np.asarray(row['layout'])
    def at(sim,t,kind,a=None,b=None,c=None):
        if kind=='state' and a is not None and sim.in_window(a.t_arr):
            r=a; task=int(b); parents=r.wf.parents[task]
            parent=None if not parents else (context[-1][1] if context and context[-1][0]==r.id else None)
            if parents and parent not in parents: raise ValueError('unknown state producer')
            xl=sim.__dict__.get('_xl',[])
            if not xl:raise ValueError('missing transfer record')
            src,dst,mb=xl[-1]; cls='same_node' if src==dst else ('same_host' if sim.net.hosts[src]==sim.net.hosts[dst] else 'cross_host')
            rec=records.setdefault(r.id,{'arrival':float(r.t_arr),'states':{},'tasks':{},'completion':None})
            rec['states'].setdefault(task,[]).append({'parent':parent,'send':float(sim.now),'arrival':float(t),'category':cls,'mb':float(mb)})
        return original_at(sim,t,kind,a,b,c)
    def done(sim,ins,token,c):
        run=ins.run
        if run is None or ins.token!=token:return original_done(sim,ins,token,c)
        r=run.req; task=run.task
        if sim.in_window(r.t_arr):
            rec=records.setdefault(r.id,{'arrival':float(r.t_arr),'states':{},'tasks':{},'completion':None})
            rec['tasks'][task]={'start':float(run.t_start),'end':float(sim.now),'first_enqueue':float(run.t_first),'moves':int(run.n_moves)}
            if r.left==1:rec['completion']=float(sim.now)
        context.append((r.id,task))
        try:return original_done(sim,ins,token,c)
        finally:context.pop()
    with patch.object(Sim,'_at',at),patch.object(Sim,'_ev_done',done):
        result=one(('frozen7','650.vid',seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
    for k in ('event_hash','avg_makespan','p50_makespan','p99_makespan','n_arrived','n_completed','n_unfinished'):
        if result[k]!=expected[k]:raise ValueError('replay mismatch '+k)
    if idx!=len(layouts):raise ValueError('missing layouts')
    output=[]
    for rid,r in records.items():
        if r['completion'] is None:continue
        if set(r['tasks'])!={0,1,2,3}:raise ValueError('missing task')
        critical=3; comps={'planning_s':0.,'transfer_s':0.,'ready_to_start_s':0.,'execution_s':0.}; cats=collections.Counter(); path=[]
        while True:
            task=r['tasks'][critical]; states=r['states'][critical]
            last=max(states,key=lambda z:z['arrival']); ready=last['arrival']
            if ready>task['start']+1e-8:raise ValueError('input arrives after execution')
            comps['transfer_s']+=last['arrival']-last['send']; comps['ready_to_start_s']+=task['start']-ready; comps['execution_s']+=task['end']-task['start'];cats[last['category']]+=1;path.append(critical)
            if last['parent'] is None:
                comps['planning_s']+=last['send']-r['arrival'];break
            parent=last['parent']
            if abs(r['tasks'][parent]['end']-last['send'])>1e-7:raise ValueError('producer timestamp mismatch')
            critical=parent
        makespan=r['completion']-r['arrival']; error=sum(comps.values())-makespan
        if abs(error)>1e-6:raise ValueError('critical path does not reconstruct makespan')
        output.append({'id':rid,'makespan_s':makespan,**comps,'path':path,'path_transfer_categories':dict(cats),'tasks':r['tasks'],'states':r['states']})
    if len(output)!=result['n_completed']:raise ValueError('completed cohort mismatch')
    return {'seed':seed,'arm':arm,'event_hash':result['event_hash'],'n_completed':result['n_completed'],'requests':output}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('seed',type=int);p.add_argument('arm',choices=('base','search'));a=p.parse_args()
    out=ROOT/'results/host-network/video-latency-diagnostic';out.mkdir(parents=True,exist_ok=True)
    data=run(a.seed,a.arm);(out/f's{a.seed}.{a.arm}.json').write_text(json.dumps(data));print('finished',a.seed,a.arm,'requests',len(data['requests']),flush=True)
