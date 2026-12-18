"""Trace actual scheduled workflow handoffs for two matched Video layouts."""
import collections,json,sys
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import simulate_candidate
BASE=ROOT/'results/host-network/outcome-labels/cells/650.vid.s422.high.json';PILOT=ROOT/'results/host-network/joint-candidate-pilot/650.vid.s422.high.json';OUT=ROOT/'results/host-network/video-422-edge-trace'

def run(cid):
 bank=json.loads(BASE.read_text());pilot=json.loads(PILOT.read_text());cand=bank['candidates'][0] if cid==0 else next(x for x in pilot['candidates'] if x['id']==cid);ref=pilot['f7_outcome'] if cid==0 else next(x for x in pilot['outcomes'] if x['candidate_id']==cid)
 track0,done0,start0=Sim._track_transfer,Sim._ev_done,Sim._start
 context=[]; events=[]; transfers=[]; starts={}
 def done(s,ins,token,c):
  r=ins.run.req;wf=r.wf;parent=ins.run.task
  if s.join_bind:raise ValueError('join binding requires separate transfer attribution')
  context.append({'req':r.id,'wf':wf,'parent':parent,'children':list(wf.children[parent]),'index':0})
  try:return done0(s,ins,token,c)
  finally:
   x=context.pop()
   if x['index']!=len(x['children']):raise ValueError('handoff tracking differs from workflow')
 def track(s,kind,a):
  xl=s.__dict__.get('_xl',[]);ent=xl[-1:] if kind=='state' and xl else xl[-len(a.sizes):] if kind=='enqueue' and xl and hasattr(a,'sizes') and len(a.sizes) and len(xl)>=len(a.sizes) else []
  edge=None
  if kind=='state' and context:
   ctx=context[-1]
   if a.id!=ctx['req'] or ctx['index']>=len(ctx['children']):raise ValueError('handoff context mismatch')
   child=ctx['children'][ctx['index']];ctx['index']+=1;edge=(ctx['parent'],child,ctx['wf'])
  if 60<=s.now<960:
   for u,v,mb in ent:
    h1,h2=int(s.net.hosts[u]),int(s.net.hosts[v]);local='same_node' if u==v else 'same_host' if h1==h2 else 'cross_host';cat='relocation' if kind=='enqueue' else 'handoff' if edge is not None else 'root_input'
    transfers.append((cat,local,float(mb)))
    if edge:
     parent,child,wf=edge;assert np.isclose(mb,wf.ss[(parent,child)])
     events.append({'req':int(a.id),'t':float(s.now),'parent_task':int(parent),'child_task':int(child),'producer_f':int(wf.ft[parent]),'consumer_f':int(wf.ft[child]),'src_node':int(u),'dst_node':int(v),'src_host':h1,'dst_host':h2,'locality':local,'mb':float(mb),'transfer_s':float(s.net.stt(mb,u,v))})
  return track0(s,kind,a)
 def start(s,ins,run):
  if run.t_first is not None:starts[(int(run.req.id),int(run.task))]=(float(s.now-run.t_first),int(ins.node),int(run.n_moves))
  return start0(s,ins,run)
 with patch.object(Sim,'_ev_done',done),patch.object(Sim,'_track_transfer',track),patch.object(Sim,'_start',start):res=simulate_candidate('650.vid',422,'high',bank,cand)
 for k in ('event_hash','n_completed','n_arrived','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
  if res['metrics'][k]!=ref['metrics'][k]:raise ValueError(f'outcome mismatch {k}')
 totals=collections.defaultdict(float)
 for cat,local,mb in transfers:totals[(cat,local)]+=mb
 for local in ('same_host','cross_host'):
  if not np.isclose(sum(v for (cat,l),v in totals.items() if l==local),res['resources'][local+'_mb'],rtol=1e-8,atol=1e-7):raise ValueError('traffic reconciliation failed '+local)
 missing=0
 for e in events:
  value=starts.get((e['req'],e['child_task']));missing+=int(value is None)
  if value:e['wait_s'],e['actual_node'],e['moves']=value
 if missing:raise ValueError(f'{missing} missing consumer starts')
 out={'candidate_id':cid,'arrival_hash':bank['arrival_hash'],'metrics':res['metrics'],'resources':res['resources'],'same_node_handoff_mb':res['same_node_handoff_mb'],'totals':{f'{a}:{b}':v for (a,b),v in totals.items()},'events':events}
 OUT.mkdir(parents=True,exist_ok=True);dest=OUT/f'c{cid}.json';dest.write_text(json.dumps(out,allow_nan=False));return dest.name
if __name__=='__main__':
 with ProcessPoolExecutor(max_workers=2) as pool:
  for f in as_completed([pool.submit(run,i) for i in (0,4)]):print('completed',f.result(),flush=True)
