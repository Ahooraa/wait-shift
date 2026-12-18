import json,sys,argparse
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path('/home/ahoora/DFPS-implementation'); sys.path.insert(0,str(ROOT))
from dfps.sim import Sim, COLD
from testbed.diag import hsp_sensitivity as hs
OUT=ROOT/'results/host-network/transformer-sensitivity/stable-queue-allocator-globalcap/trace'; OUT.mkdir(parents=True,exist_ok=True)
CAP={}; ORIG_RUN=Sim.run; ORIG_ENQ=Sim._enqueue; ORIG_START=Sim._start; ORIG_RELOC=Sim.relocate; ORIG_TRACK=Sim._track_transfer; ORIG_PLAN=Sim._plan; ORIG_NEW=Sim._new_instance; ORIG_CONVERT=Sim._convert

def key(run): return (int(run.req.id),int(run.task))
def close_episode(sim,k):
    ep=sim._diag_open.pop(k,None)
    if ep is not None:
        ep['end']=float(sim.now); ep['queue_s']=max(0.,ep['end']-ep['start'])
        sim._diag_task[k]['episodes'].append(ep)

def plan(self,r):
    self._diag_origin[int(r.id)]=int(r.origin)
    return ORIG_PLAN(self,r)
def enqueue(self,run,k):
    result=ORIG_ENQ(self,run,k)
    if run in self.queue[int(k)][int(run.f)]:
        kk=key(run); self._diag_task[kk]
        self._diag_open[kk]={'node':int(k),'function':int(run.f),'start':float(self.now)}
    return result
def start(self,ins,run):
    close_episode(self,key(run))
    return ORIG_START(self,ins,run)
def relocate(self,run,k_new):
    kk=key(run); close_episode(self,kk); old=int(run.node); new=int(k_new)
    mb=float(sum(run.sizes)); delay=float(self.move_cost*sum(self._stt(s,old,new) for s in run.sizes))
    self._diag_task[kk]['move_delay_s']+=delay
    self._diag_task[kk]['moves'].append({'time':float(self.now),'from':old,'to':new,'mb':mb,'cross_host':bool(self.net.hosts is not None and self.net.hosts[old]!=self.net.hosts[new]),'delay_s':delay})
    return ORIG_RELOC(self,run,k_new)
def new_instance(self,k,f):
    self._diag_cold_intervals[(int(k),int(f))].append((float(self.now),float(self.now)+float(self.cold_start[f])))
    return ORIG_NEW(self,k,f)
def convert(self,ins,g):
    self._diag_cold_intervals[(int(ins.node),int(g))].append((float(self.now),float(self.now)+float(self.cold_start[g])))
    return ORIG_CONVERT(self,ins,g)
def track(self,kind,a):
    xl=list(self.__dict__.get('_xl',[])); ent=[]
    if kind=='state' and xl: ent=xl[-1:]
    elif kind=='enqueue' and xl and hasattr(a,'sizes') and len(xl)>=len(a.sizes): ent=xl[-len(a.sizes):]
    if ent and self.in_window(self.now) and self.net.hosts is not None:
        row=self._diag_transfer[int(float(self.now)//60)*60]
        for src,dst,mb in ent:
            cat='same_node' if src==dst else ('same_host' if self.net.hosts[src]==self.net.hosts[dst] else 'cross_host')
            row[cat]+=float(mb)
    return ORIG_TRACK(self,kind,a)
def traced_run(self):
    self.trace={'tasks':[],'reqs':[]}; self._diag_open={}; self._diag_task=defaultdict(lambda:{'episodes':[],'move_delay_s':0.,'moves':[]})
    self._diag_origin={}; self._diag_cold_intervals=defaultdict(list); self._diag_transfer=defaultdict(lambda:{'same_node':0.,'same_host':0.,'cross_host':0.})
    result=ORIG_RUN(self)
    out={'result':result,'trace':self.trace,'origin':self._diag_origin,'queue_tasks':dict(self._diag_task),
         'cold_intervals':dict(self._diag_cold_intervals),'transfers_by_minute':dict(self._diag_transfer)}
    out['requests']=build_requests(self,out)
    CAP['last']=out
    return result

def cold_overlap(episodes, intervals):
    merged=[]
    for a,b in sorted(intervals):
        if b<=a: continue
        if not merged or a>merged[-1][1]: merged.append([a,b])
        else: merged[-1][1]=max(merged[-1][1],b)
    total=0.
    for ep in episodes:
        for a,b in merged:
            total+=max(0.,min(ep['end'],b)-max(ep['start'],a))
    return total

def build_requests(simdata,diag):
    sim=simdata; task_groups=defaultdict(dict)
    for row in sim.trace['tasks']: task_groups[int(row[0])][int(row[2])]=row
    wf_by_id={w.id:w for w in sim.sc.workflows}; rows=[]
    for rid,wid,arr,done in sim.trace['reqs']:
        rid=int(rid); wf=wf_by_id[wid]; T=task_groups[rid]
        if len(T)!=wf.n: continue
        # Recreate the realized critical path by latest parent-input arrival.
        t=max(T,key=lambda x:T[x][7]); chain=[]
        while True:
            chain.append(t); row=T[t]
            if not wf.parents[t]: break
            t=max(wf.parents[t],key=lambda u:T[u][7]+sim.net.stt(wf.ss[(u,t)],T[u][4],row[3]))
        q=cold=move=ex=transfer=0.
        for t in chain:
            row=T[t]; z=diag['queue_tasks'].get((rid,t),{'episodes':[],'move_delay_s':0.,'moves':[]})
            q+=sum(ep['queue_s'] for ep in z['episodes']); move+=z['move_delay_s']; ex+=row[7]-row[6]
            ints=diag['cold_intervals'].get((int(row[4]),int(wf.ft[t])),[])
            cold+=cold_overlap(z['episodes'],ints)
            if not wf.parents[t]: transfer+=row[5]-float(arr)
            else:
                p=max(wf.parents[t],key=lambda u:T[u][7]+sim.net.stt(wf.ss[(u,t)],T[u][4],row[3]))
                transfer+=row[5]-T[p][7]
        cross=samehost=samenode=0.; origin=diag['origin'][rid]
        for t in wf.roots:
            sz=float(wf.input_size); dst=int(T[t][3]); src=origin
            if src==dst: samenode+=sz
            elif sim.net.hosts[src]==sim.net.hosts[dst]: samehost+=sz
            else: cross+=sz
        for (u,v),sz in wf.ss.items():
            src=int(T[u][4]); dst=int(T[v][3]); sz=float(sz)
            if src==dst: samenode+=sz
            elif sim.net.hosts[src]==sim.net.hosts[dst]: samehost+=sz
            else: cross+=sz
        moves=[m for t in range(wf.n) for m in diag['queue_tasks'].get((rid,t),{}).get('moves',[])]
        move_cross=sum(m['mb'] for m in moves if m['cross_host']); move_local=sum(m['mb'] for m in moves if not m['cross_host'])
        rows.append({'request_id':rid,'arrival_s':float(arr),'makespan_s':float(done-arr),'critical_path_tasks':chain,
                     'critical_queue_wait_s':q,'critical_cold_overlap_s':cold,'critical_relocation_transfer_s':move,
                     'critical_input_transfer_s':transfer,'critical_execution_s':ex,'cross_host_input_mb':cross,
                     'same_host_input_mb':samehost,'same_node_input_mb':samenode,'relocation_cross_host_mb':move_cross,
                     'relocation_same_host_mb':move_local})
    return rows

cases=[('680.excamera',447,40),('680.excamera',448,40)]
plain={}
for app,seed,nodes in cases:
    ident=f'{app}.s{seed}.n{nodes}.graph_set_stable'
    print('PLAIN',ident,flush=True)
    result=hs.one(app,seed,'nodes',f'n{nodes}',nodes,.5,0.,None,'graph_set_stable',out=OUT/'plain')
    f7=json.loads((ROOT/f'results/host-network/transformer-sensitivity/nodes/n{nodes}/{app}.s{seed}.f7.json').read_text())
    for field in ('arrival_hash','initial_layout_sha256','scenario','checkpoint_sha256'):
        if result[field] != f7[field]:
            raise RuntimeError(f'F7 pairing mismatch {ident}: {field}')
    plain[ident]=result
with patch.object(Sim,'run',traced_run),patch.object(Sim,'_enqueue',enqueue),patch.object(Sim,'_start',start),patch.object(Sim,'relocate',relocate),patch.object(Sim,'_track_transfer',track),patch.object(Sim,'_plan',plan),patch.object(Sim,'_new_instance',new_instance),patch.object(Sim,'_convert',convert):
 for app,seed,nodes in cases:
   arm='graph_set_stable'; ident=f'{app}.s{seed}.n{nodes}.{arm}'
   print('TRACE',ident,flush=True)
   simout=hs.one(app,seed,'nodes',f'n{nodes}',nodes,.5,0.,None,arm,out=OUT/'instrumented')
   diag=CAP['last']; reference=plain[ident]
   if diag['result']['event_hash']!=reference['metrics']['event_hash'] or simout['metrics']!=reference['metrics']:
    raise RuntimeError(f'trace instrumentation changed the run {ident}')
   diag.update({'app':app,'seed':seed,'nodes':nodes,'arm':arm,'event_hash_verified':True})
   req=diag['requests']; vals=np.array([r['makespan_s'] for r in req]); p99=float(np.percentile(vals,99)); tail=[r for r in req if r['makespan_s']>=p99]
   mean=lambda xs,k:float(np.mean([r[k] for r in xs])) if xs else 0.
   summary={'id':ident,'requests':len(req),'event_hash_verified':True,'mean_makespan_s':float(vals.mean()),'p99_makespan_s':p99,'tail_n':len(tail),
    'all_mean_queue_s':mean(req,'critical_queue_wait_s'),'tail_mean_queue_s':mean(tail,'critical_queue_wait_s'),
    'all_mean_cold_overlap_s':mean(req,'critical_cold_overlap_s'),'tail_mean_cold_overlap_s':mean(tail,'critical_cold_overlap_s'),
    'all_mean_input_transfer_s':mean(req,'critical_input_transfer_s'),'tail_mean_input_transfer_s':mean(tail,'critical_input_transfer_s'),
    'all_mean_relocation_transfer_s':mean(req,'critical_relocation_transfer_s'),'tail_mean_relocation_transfer_s':mean(tail,'critical_relocation_transfer_s'),
    'all_mean_execution_s':mean(req,'critical_execution_s'),'tail_mean_execution_s':mean(tail,'critical_execution_s'),
    'cross_host_request_input_mb':sum(r['cross_host_input_mb'] for r in req),'cross_host_relocation_mb':sum(r['relocation_cross_host_mb'] for r in req),
    'interval_cross_host_mb':sum(v['cross_host'] for v in diag['transfers_by_minute'].values()),'cold_starts':diag['result']['cold_starts'],
    'moved':diag['result']['n_moved'],'transfer_by_minute':diag['transfers_by_minute']}
   clean=dict(diag); clean['queue_tasks']={f'{k[0]}:{k[1]}':v for k,v in diag['queue_tasks'].items()}; clean['cold_intervals']={f'{k[0]}:{k[1]}':v for k,v in diag['cold_intervals'].items()}
   (OUT/f'{ident}.json').write_text(json.dumps(clean,indent=1,allow_nan=False)); (OUT/f'{ident}.summary.json').write_text(json.dumps(summary,indent=2))
   print('DONE',json.dumps(summary,sort_keys=True),flush=True)
