"""Decision-time observable placement data. No future service times or event times."""
import numpy as np
from dfps.solution import BUSY, COLD, IDLE


def snapshot(sim):
    n,f=sim.N,sim.F
    replicas=np.zeros((n,f,4),dtype=int)
    elapsed=np.zeros((n,f));cold_remaining=np.zeros((n,f))
    for node,row in enumerate(sim.inst):
        for function,instances in enumerate(row):
            for ins in instances:
                if ins.swap_to is not None:
                    replicas[node,function,3]+=1
                else:
                    replicas[node,function,{IDLE:0,BUSY:1,COLD:2}[ins.state]]+=1
                if ins.state==BUSY and ins.run is not None:
                    elapsed[node,function]+=max(0.,sim.now-ins.run.t_start)
                if ins.state==COLD:
                    # Cold startup is deterministic and warm_at is known when started.
                    cold_remaining[node,function]+=max(0.,ins.warm_at-sim.now)
    pending=np.zeros((n,f),int)
    for node,items in enumerate(sim.pending_add):
        for function in items:pending[node,function]+=1
    # state events correspond to transfers already sent. One task can have
    # multiple parent transfers. Count distinct tasks and their separate inputs.
    # Inspect identities and current assigned destinations only. Never read or
    # output event timestamps or the future completion/warm events.
    inflight={}; pieces=np.zeros((n,f),int)
    for event in sim.events:
        kind=event[2]
        if kind=='state':
            req,task=event[3],event[4]
            if req is None or req.plan is None:continue
            node=int(req.plan[task]);function=int(req.wf.ft[task]);key=(int(req.id),int(task))
            pieces[node,function]+=1
            inflight[key]=(node,function,'state')
        elif kind=='enqueue':
            run=event[3]
            if run is None:continue
            node=int(event[4]);function=int(run.f);key=(int(run.req.id),int(run.task))
            inflight[key]=(node,function,'enqueue')
    tasks=np.zeros((n,f),int)
    for node,function,kind in inflight.values():tasks[node,function]+=1
    return dict(time=float(sim.now),queues=[[len(q) for q in row] for row in sim.queue],
                replica_idle=replicas[:,:,0].tolist(),replica_busy=replicas[:,:,1].tolist(),
                replica_cold=replicas[:,:,2].tolist(),replica_leaving=replicas[:,:,3].tolist(),
                busy_elapsed_s=elapsed.tolist(),cold_remaining_s=cold_remaining.tolist(),
                pending_add=pending.tolist(),incoming_distinct_tasks=tasks.tolist(),
                incoming_state_pieces=pieces.tolist(),incoming_tasks_detail=[{'request_id':r,'task':t,'node':v[0],'function':v[1],'kind':v[2]} for (r,t),v in sorted(inflight.items())])
