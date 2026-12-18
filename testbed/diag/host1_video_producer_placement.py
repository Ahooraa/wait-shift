"""HOST-1 count-matched producer-aware placement plus idle rerouting."""
import argparse,collections,hashlib,json,math,sys,time
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from dfps import o3s
from dfps.root_routing import queue_aware_roots
from testbed.diag.hsp_explore import exchange
from testbed.sim_sweep import one
PROFILE='testbed/network_profiles/host1-lan-120.json'

def run(seed, *, force_reference_base=False):
    reference=[]
    def simulate(mode):
        layouts=[];simbox=[];history=[];actions=[];traffic=collections.defaultdict(float);decisions=[];requests={}
        enqueue=Sim._enqueue; done=Sim._ev_done; track=Sim._track_transfer; score=o3s._score_clone
        def redirect(sim,run,k):
            seen=sim.__dict__.setdefault('_locality_reroute_seen',set()); key=(run.req.id,run.task)
            if mode=='f7' or run.task not in (0,1,2) or not sim.in_window(run.req.t_arr) or run.t_first is not None or key in seen or sim.cnt[run.f,k]<=0:
                return enqueue(sim,run,k)
            seen.add(key); f=run.f; idle=int(sim._late_idle[k][f]); queued=len(sim.queue[k][f]); count=int(sim.cnt[f,k])
            if idle>queued:return enqueue(sim,run,k)
            best=None
            for n in range(sim.N):
                if n==k or sim.cnt[f,n]<=0 or sim._late_idle[n][f]<=len(sim.queue[n][f]) or sim.esc[n]-sim.storage_used[n]<run.total-1e-9:continue
                option=(sim.move_cost*sum(sim.net.stt(size,k,n) for size in run.sizes),n)
                if best is None or option<best:best=option
            if best is None or best[0]>=(queued+1-idle)*float(sim.exec_time[f])/count-1e-12:return enqueue(sim,run,k)
            if simbox and sim is simbox[0]: actions.append({'req':run.req.id,'task':run.task,'mb':float(run.total),'delay_s':float(best[0]),'cross_host':bool(sim.net.hosts[k]!=sim.net.hosts[best[1]])})
            sim.relocate(run,best[1])
        def observe_done(sim,ins,token,c):
            run=ins.run
            if run is not None and ins.token==token and simbox and sim is simbox[0]:
                if run.task==0:history.append((float(sim.now),int(ins.node)))
                if run.req.left==1 and sim.in_window(run.req.t_arr):requests[run.req.id]=float(sim.now-run.req.t_arr)
            return done(sim,ins,token,c)
        def observe_transfer(sim,kind,a):
            if simbox and sim is simbox[0]:
                xl=sim.__dict__.get('_xl',[])
                ent=xl[-1:] if kind=='state' and xl else (xl[-len(a.sizes):] if kind=='enqueue' and xl and hasattr(a,'sizes') and a.sizes and len(xl)>=len(a.sizes) else [])
                if ent and sim.in_window(sim.now):
                    for i,j,mb in ent:
                        typ='same_node' if i==j else ('same_host' if sim.net.hosts[i]==sim.net.hosts[j] else 'cross_host')
                        traffic[('relocation_' if kind=='enqueue' else 'handoff_')+typ]+=mb
            return track(sim,kind,a)
        def place(sim,target):
            if not simbox:simbox.append(sim)
            if sim.dispatcher is not queue_aware_roots:raise ValueError('router differs')
            chosen=target
            if mode!='f7':
                ref=reference[len(layouts)]
                if ref['time']!=sim.now:raise ValueError('decision mismatch')
                saved=np.asarray(ref['layout']); fallback=not np.array_equal(target.sum(axis=0),saved.sum(axis=0));base=saved if fallback or force_reference_base else target
                chosen=saved if mode=='reroute' or not sim.in_window(sim.now) else base
                row={'time':float(sim.now),'fallback':bool(fallback),'reference_override':bool(force_reference_base and not np.array_equal(target,saved)),'choice':'warmup' if not sim.in_window(sim.now) else 'base','scores':[],'wall_s':0.}
                if mode=='placement_reroute' and sim.in_window(sim.now):
                    begin=time.perf_counter(); origin=np.zeros(sim.N)
                    for t,n in history:
                        if sim.now-60<=t<sim.now:origin[n]+=1
                    if origin.sum()>0:
                        origin/=origin.sum();host=np.array([sum(origin[sim.net.hosts==sim.net.hosts[k]]) for k in range(sim.N)]); queue=np.array([len(sim.queue[k][0]) for k in range(sim.N)],dtype=float);pressure=queue/np.maximum(1,base[:,0]);pressure/=max(1.,pressure.max())
                        options=[('base',base)];seen={base.tobytes()}
                        for label,mix in (('node',origin),('host',host),('balanced',.6*origin+.4*host+.3*pressure)):
                            utility=np.zeros_like(base,dtype=float);utility[:,0]=mix; x=exchange(base,sim.sc.fw,sim.sc.ecc,utility)
                            if (x<0).any() or not np.array_equal(x.sum(axis=0),saved.sum(axis=0)) or (x@sim.sc.fw>sim.sc.ecc+1e-9).any():raise ValueError('invalid candidate')
                            if x.tobytes() not in seen:seen.add(x.tobytes());options.append((label,x))
                        horizon=min(60.,sim.duration-sim.now); period=min(sim.now,sim.adjuster.horizon);past=sim.adjuster.past_arrivals(sim)
                        fc=[(t+i*period,w,n) for i in range(1,math.ceil(horizon/period)+1) for t,w,n in past if sim.now<=t+i*period<sim.now+horizon];moved=[]
                        def cross_score(clone,*args,**kwargs):
                            before=getattr(clone,'_tr_cross_host_mb',0.);area=score(clone,*args,**kwargs);moved.append(getattr(clone,'_tr_cross_host_mb',0.)-before);return area
                        with patch.object(o3s,'_score_clone',cross_score):areas=o3s.clone_scores(sim,[x for _,x in options],horizon,fc=fc)
                        if len(areas)!=len(options) or len(moved)!=len(options) or not np.isfinite([areas,moved]).all():raise ValueError('forecast incomplete')
                        viable=[i for i in range(1,len(options)) if areas[i]<=1.02*areas[0]+1e-9 and moved[i]<moved[0]-1e-9]
                        if viable:
                            best=min(viable,key=lambda i:(moved[i],areas[i],i));row['choice'],chosen=options[best]
                        row['scores']=[{'name':options[i][0],'area':float(areas[i]),'cross_mb':float(moved[i])} for i in range(len(options))]
                    row['wall_s']=time.perf_counter()-begin
                decisions.append(row)
            layouts.append({'time':float(sim.now),'layout':chosen.tolist()});return chosen
        with patch.object(Sim,'_enqueue',redirect),patch.object(Sim,'_ev_done',observe_done),patch.object(Sim,'_track_transfer',observe_transfer):
            result=one(('frozen7','650.vid',seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
        sim=simbox[0];sim.check_invariants()
        if len(layouts)!=len(sim.adjuster.log) or len(requests)!=result['n_completed']:raise ValueError('incomplete run')
        result.update(arrival_hash=hashlib.sha256(json.dumps(sim.sc.arrivals,separators=(',',':')).encode()).hexdigest(),traffic=dict(traffic),actions=actions,decisions=decisions,requests=requests)
        for k in ('same_host','cross_host'):
            val=traffic.get('handoff_'+k,0)+traffic.get('relocation_'+k,0)
            if abs(val-result['resources'][k+'_mb'])>1e-6*max(1,val):raise ValueError('traffic mismatch '+k)
        return result,layouts
    base,reference=simulate('f7');out={'f7':base}
    for mode in ('reroute','placement_reroute'):
        trial,edited=simulate(mode)
        for k in ('arrival_hash','n_arrived','capacity_model','capacity_total','rho_effective','n_nodes'):
            if trial[k]!=base[k]:raise ValueError('scenario mismatch '+k)
        if len(reference)!=len(edited):raise ValueError('schedule mismatch')
        for a,b in zip(reference,edited):
            if a['time']!=b['time'] or not np.array_equal(np.asarray(a['layout']).sum(axis=0),np.asarray(b['layout']).sum(axis=0)):raise ValueError('replica mismatch')
        if set(trial['requests'])!=set(base['requests']):raise ValueError('request cohort mismatch')
        out[mode]=trial
    if seed in (271,272):
        expected=json.loads((ROOT/f'results/host-network/placement-headroom/650.vid.s{seed}.json').read_text())['base']
        for k in ('event_hash','avg_makespan','p99_makespan'):
            if base[k]!=expected[k]:raise ValueError('baseline mismatch '+k)
    return {'seed':seed,'arms':out}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('seed',type=int);a=p.parse_args()
 print('RESULT_JSON='+json.dumps(run(a.seed)),flush=True)
