"""HOST-1 joint producer-consumer placement headroom; F7 remains control."""
import argparse,collections,hashlib,json,math,sys,time
from pathlib import Path
from unittest.mock import patch
import numpy as np
from scipy.optimize import Bounds,LinearConstraint,milp
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps import o3s
from dfps.sim import Sim
from dfps.root_routing import queue_aware_roots
from testbed.sim_sweep import one
PROFILE='testbed/network_profiles/host1-lan-120.json'


def allocate(base,capacity,weights,pair):
    nodes,functions=base.shape;width=base.size;counts=base.sum(axis=0);indices=np.arange(width).reshape(base.shape)
    centi=np.rint(100*weights)
    if not np.allclose(centi,100*weights,rtol=0,atol=1e-8):raise ValueError('expected rounded CAP-W2')
    nv=2*width+nodes;rows=np.zeros((functions+3*nodes+width,nv))
    for f in range(functions):rows[f,indices[:,f]]=1.
    for n in range(nodes):rows[functions+n,indices[n]]=centi
    start=functions+nodes;rows[start:start+width,:width]=np.eye(width);rows[start:start+width,width:2*width]=-np.eye(width);start+=width
    for side,f in enumerate(pair):
        for n in range(nodes):rows[start+side*nodes+n,2*width+n]=counts[f];rows[start+side*nodes+n,indices[n,f]]=-1.
    limits=np.tile(counts,(nodes,1))
    for f in pair:limits[:,f]=np.maximum(base[:,f],np.ceil(1.5*counts[f]*capacity/capacity.sum()).astype(int))
    penalty=np.full(base.shape,.10);penalty[:,list(pair)]=.01
    coeff=np.r_[np.zeros(width),penalty.ravel(),np.full(nodes,-min(counts[list(pair)]))]
    sol=milp(coeff,integrality=np.r_[np.ones(width),np.zeros(width+nodes)],bounds=Bounds(np.zeros(nv),np.r_[limits.ravel(),limits.ravel(),np.ones(nodes)]),constraints=LinearConstraint(rows,np.r_[counts,np.full(3*nodes+width,-np.inf)],np.r_[counts,100*capacity,base.ravel(),np.zeros(2*nodes)]),options={'time_limit':.25,'node_limit':64})
    if sol.status!=0 or sol.x is None:return base,int(sol.status),True
    raw=sol.x[:width].reshape(base.shape);x=np.rint(raw).astype(int)
    if (x<0).any() or (x>limits).any() or not np.array_equal(x.sum(axis=0),counts) or (x@weights>capacity+1e-9).any() or not np.allclose(x,raw,rtol=0,atol=1e-5):raise ValueError('invalid solver output')
    return x,int(sol.status),False


def run(app,seed):
    reference=[]
    def simulate(mode):
        layouts=[];simbox=[];traffic=collections.defaultdict(float);decisions=[];additions=[];track=Sim._track_transfer;score=o3s._score_clone
        def observe_transfer(sim,kind,a):
            if simbox and sim is simbox[0]:
                xl=sim.__dict__.get('_xl',[]);ent=xl[-1:] if kind=='state' and xl else (xl[-len(a.sizes):] if kind=='enqueue' and xl and hasattr(a,'sizes') and a.sizes and len(xl)>=len(a.sizes) else [])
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
                saved=np.asarray(ref['layout']);fallback=not np.array_equal(target.sum(axis=0),saved.sum(axis=0));base=saved if fallback else target
                chosen=saved if not sim.in_window(sim.now) else base
                row={'time':float(sim.now),'fallback':bool(fallback),'choice':'warmup' if not sim.in_window(sim.now) else 'base','scores':[],'solver':[],'wall_s':0.}
                if sim.in_window(sim.now):
                    begin=time.perf_counter();names=sim.sc.meta['function_names']; prefix=app+'/'
                    pairs=[('decode_analyse',(names.index(prefix+'decode'),names.index(prefix+'analyse')))] if app=='650.vid' else [('split_map',(names.index(prefix+'split'),names.index(prefix+'map'))),('map_shuffle',(names.index(prefix+'map'),names.index(prefix+'shuffle')))]
                    options=[('base',base)];seen={base.tobytes()}
                    for label,pair in pairs:
                        x,status,failed=allocate(base,sim.sc.ecc,sim.sc.fw,pair);row['solver'].append({'pair':label,'status':status,'fallback':failed})
                        if x.tobytes() not in seen:seen.add(x.tobytes());options.append((label,x))
                    horizon=min(60.,sim.duration-sim.now);period=min(sim.now,sim.adjuster.horizon);past=sim.adjuster.past_arrivals(sim)
                    fc=[(t+i*period,w,n) for i in range(1,math.ceil(horizon/period)+1) for t,w,n in past if sim.now<=t+i*period<sim.now+horizon]; moved=[]
                    def cross_score(clone,*args,**kwargs):
                        before=getattr(clone,'_tr_cross_host_mb',0.);area=score(clone,*args,**kwargs);moved.append(getattr(clone,'_tr_cross_host_mb',0.)-before);return area
                    with patch.object(o3s,'_score_clone',cross_score):areas=o3s.clone_scores(sim,[x for _,x in options],horizon,fc=fc)
                    if len(areas)!=len(options) or len(moved)!=len(options) or not np.isfinite([areas,moved]).all():raise ValueError('forecast incomplete')
                    if mode=='latency':best=min(range(len(options)),key=lambda i:(areas[i],i))
                    else:
                        eligible=[i for i in range(1,len(options)) if areas[i]<=1.02*areas[0]+1e-9 and moved[i]<moved[0]-1e-9]
                        best=min(eligible,key=lambda i:(moved[i],areas[i],i)) if eligible else 0
                    row['choice'],chosen=options[best];row['scores']=[{'name':options[i][0],'area':float(areas[i]),'cross_mb':float(moved[i])} for i in range(len(options))];row['wall_s']=time.perf_counter()-begin
                decisions.append(row)
            additions.append(int(np.maximum(chosen-sim.cnt.T,0).sum()))
            layouts.append({'time':float(sim.now),'layout':chosen.tolist()});return chosen
        with patch.object(Sim,'_track_transfer',observe_transfer):result=one(('frozen7',app,seed,10,'memory',None,300.,None,1.,'HOST-1',PROFILE),placement_policy=place)
        sim=simbox[0];sim.check_invariants()
        if len(layouts)!=len(sim.adjuster.log):raise ValueError('missing layout decisions')
        result.update(arrival_hash=hashlib.sha256(json.dumps(sim.sc.arrivals,separators=(',',':')).encode()).hexdigest(),traffic=dict(traffic),decisions=decisions,replica_additions_total=sum(additions),replica_additions_in_window=sum(a for a,l in zip(additions,layouts) if sim.warmup<=l['time']<sim.duration),cold_starts_total=int(sim.cold_starts_total))
        for k in ('same_host','cross_host'):
            val=traffic.get('handoff_'+k,0)+traffic.get('relocation_'+k,0)
            if abs(val-result['resources'][k+'_mb'])>1e-6*max(1,val):raise ValueError('traffic mismatch '+k)
        return result,layouts
    baseline,reference=simulate('f7');arms={'f7':baseline}
    for mode in ('latency','locality'):
        trial,edited=simulate(mode)
        for k in ('arrival_hash','n_arrived','capacity_model','capacity_total','rho_effective','n_nodes'):
            if trial[k]!=baseline[k]:raise ValueError('scenario mismatch '+k)
        if len(reference)!=len(edited):raise ValueError('schedule mismatch')
        for a,b in zip(reference,edited):
            if a['time']!=b['time'] or not np.array_equal(np.asarray(a['layout']).sum(axis=0),np.asarray(b['layout']).sum(axis=0)):raise ValueError('replica mismatch')
        arms[mode]=trial
    return {'app':app,'seed':seed,'arms':arms}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('app',choices=('650.vid','660.map-reduce'));p.add_argument('seed',type=int);a=p.parse_args();print('RESULT_JSON='+json.dumps(run(a.app,a.seed)),flush=True)
