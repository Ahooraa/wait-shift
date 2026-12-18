import gzip,json,sys
from testbed.diag import f7_relayout_retention as r
from testbed.diag import conversion_capture_policy as p
rows=[]; original=p._has_target_pending
def observed(sim, f):
 val=original(sim,f)
 if 855<=sim.now<865 and f==2:
  caller=sys._getframe(1); loc=caller.f_locals; node=int(loc['k'])
  if node==6:
   state=loc['state']; last=state['last_by_node_target'].get((node,int(f)))
   rows.append({'time':float(sim.now),'target':int(f),'node':node,'pending':bool(val),'last':last,'elapsed':None if last is None else float(sim.now-last),'queue':len(sim.queue[node][f]),'counts':sim.cnt[:,node].tolist()})
 return val
p._has_target_pending=observed
try: result=r.run(2209,'retain')
finally: p._has_target_pending=original
with gzip.open('results/host-network/f7-relayout-retention-v1/s2209.retain.json.gz','rt') as f: prior=json.load(f)
a=result['result']; b=prior['result'];
for k in ('event_hash','n_completed','n_arrived','n_unfinished','p99_makespan','avg_makespan'):
 if a['metrics'][k]!=b['metrics'][k]:raise ValueError('replay differs '+k)
if a['service_draw_hash']!=b['service_draw_hash']:raise ValueError('service draws differ')
print('parity exact; node 6 attempts',len(rows),'pending',sum(x['pending'] for x in rows),'cooldown_blocked',sum(not x['pending'] and x['elapsed'] is not None and x['elapsed']<60-1e-9 for x in rows),flush=True)
print('first',rows[:6],flush=True)
print('near 859',min(rows,key=lambda x:abs(x['time']-859.008)) if rows else None,flush=True)
