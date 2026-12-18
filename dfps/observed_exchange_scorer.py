"""Past-only fluid approximation for independent, count-matched layouts."""
import numpy as np
from dfps.coverage_placement import validate_layout

HORIZON=60.0
STEP=4.0

def estimate(obs, layout, counts, availability):
    x=np.asarray(layout,dtype=float);cur=np.asarray(obs['current_layout'],float)
    q=np.asarray(obs['queues'],float).copy();fn=np.asarray(obs['functions'],float)
    cap=np.asarray(obs['capacity'],float);hosts=np.asarray(obs['node_to_machine'])
    if not validate_layout(x,counts,fn[:,2],cap):raise ValueError('infeasible layout')
    busy=np.zeros_like(cur)
    for i,items in enumerate(obs['containers']):
        for f,state,_,_ in items:busy[i,int(f)]+=state==2
    # All three bins cover 30 seconds in the archived recorder, not 12.
    origins=np.asarray(obs['arrival_history_4s'],float).sum(axis=0)
    if origins.sum()==0:origins=np.ones(len(x))
    origins=origins/origins.sum()
    same=(hosts[:,None]==hosts[None,:])
    hops=np.asarray(obs['network']['hops'],float)
    # Fixed routing affinity with a queue-sensitive congestion penalty.
    # This is an approximation, not the actual F7 decision procedure.
    def distribute(source, f, size, backlog):
        avail=x[:,f]; valid=avail>0
        if not valid.any():return np.zeros(len(x))
        bw=max(float(obs['network']['bandwidth_mb_s']),1e-9)
        transfer=size*(1+np.maximum(hops[source],0))/bw
        transfer=np.where(same[source], transfer*.5, transfer)
        delay=transfer + backlog[:,f]*fn[f,0]/np.maximum(avail,1.)
        scale=max(float(fn[f,0]),.01)
        w=np.where(valid,avail/(1.+delay/scale),0.)
        return w/max(w.sum(),1e-12)
    # Estimate node demand from origin and upstream completion locations.
    rates=np.zeros_like(cur)
    for wf in obs['workflows']:
        fns=wf['functions']; parents=[[] for _ in fns];children=[[] for _ in fns]
        for u,v,mb in wf['edges']:parents[v].append((u,mb));children[u].append(v)
        pending=set(range(len(fns)));dist={}
        while pending:
            ready=[t for t in sorted(pending) if all(u in dist for u,_ in parents[t])]
            if not ready:raise ValueError('cyclic workflow')
            for t in ready:
                f=fns[t]; sources=origins if not parents[t] else sum(dist[u] for u,_ in parents[t])/len(parents[t])
                size=wf.get('input_mb',0.) if not parents[t] else sum(mb for _,mb in parents[t])/len(parents[t])
                d=sum((sources[i]*distribute(i,f,size,q) for i in range(len(x))),start=np.zeros(len(x)))
                dist[t]=d;rates[:,f]+=wf['rate']*d;pending.remove(t)
    # Already-sent tasks are counted once at their current assigned destination.
    q += np.asarray(availability['incoming_distinct_tasks'],float)
    # Reroute stranded waiters to feasible candidate nodes using the same proxy.
    for node,f in zip(*np.where((q>0)&(x==0)),strict=True):
        amount=q[node,f];q[node,f]=0.
        q[:,f]+=amount*distribute(node,f,0.,q)
    # Nominal current busy work remains ahead of existing waiters. Added
    # replicas start cold; removed busy replicas remain occupied until done.
    busy=np.asarray(availability['replica_busy'],float)
    cold=np.asarray(availability['replica_cold'],float)
    remaining=np.asarray(availability['cold_remaining_s'],float)
    pending=np.asarray(availability['pending_add'],float)
    q+=np.minimum(busy,x)
    starts=np.zeros_like(q);cost=0.; series=[]
    removed_busy=np.maximum(0.,busy-x)
    delay_per_node=(removed_busy*fn[:,0]).sum(1)
    for t in np.arange(0.,HORIZON,STEP):
        ready=x.copy()
        if t==0:
            ready=np.minimum(x,cur)+np.maximum(x-cur,0)*np.clip((STEP-fn[:,1])/STEP,0.,1.)
            ready-=np.minimum(x,cold)*np.clip(remaining/np.maximum(cold,1.)/STEP,0.,1.)
            ready-=np.minimum(x,pending)
            added=np.maximum(x-cur,0)
            ready=np.maximum(0.,ready-added*np.minimum(1.,delay_per_node[:,None]/STEP))
        q+=rates*STEP
        serve=np.minimum(q,ready*STEP/np.maximum(fn[:,0],1e-9))
        q-=serve;starts+=serve;cost+=float(q.sum())*STEP
        series.append(q.copy())
    return dict(cost=cost+float(q.sum())*HORIZON, queue=q, starts=starts, rates=rates, series=series)


def score_layouts(obs,layouts,counts,availability):
    return np.array([estimate(obs,x,counts,availability)['cost'] for x in layouts])
