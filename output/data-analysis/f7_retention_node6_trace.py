import gzip,json,numpy as np,collections
from pathlib import Path
root=Path('results/host-network/f7-relayout-retention-v1'); runs={}
for mode in ('release','retain'):
 with gzip.open(root/f's2209.{mode}.json.gz','rt') as f:runs[mode]=json.load(f)
for mode,r in runs.items():
 print('\nMODE',mode,flush=True)
 rows=[x for x in r['task_trace'] if x[2]==4 and x[4]==6]
 print('tracked shuffle',len(rows),'moved',sum(x[8]>0 for x in rows))
 print('conversion_events',[(round(x['time_s'],2),x['node'],x['donor_function'],x['target_function']) for x in r['result']['donor_policy']['successful_swaps'] if 780<=x['time_s']<=880])
 print('bin start enqueued0 started0 endwaiting0 total_enqueue started waiting moved')
 for t in range(830,881,5):
  q0=[x for x in rows if x[8]==0 and x[5]<=t<x[6]]
  qa=[x for x in rows if x[8]==0 and t<=x[5]<t+5]
  sa=[x for x in rows if x[8]==0 and t<=x[6]<t+5]
  qend=[x for x in rows if x[8]==0 and x[5]<=t+5<x[6]]
  mv=sum(1 for x in rows if x[8]>0 and t<=x[6]<t+5)
  print(t,len(qa),len(sa),len(qend),len(q0),mv)
 for i in [29495,29489,29509]:
  row=next(x for x in rows if x[0]==i)
  print('workflow',i,'task',row,'inputs',[(z['kind'],round(z['start_s'],4),round(z['end_s'],4),z['states']) for z in r['transfers'] if z['request_id']==i and z['task']==4],flush=True)
# paired shuffle decisions at node six near burst
A,B=runs['release'],runs['retain']; a={x[0]:x for x in A['task_trace'] if x[2]==4};b={x[0]:x for x in B['task_trace'] if x[2]==4}
ids=[i for i in a if 856<=a[i][5]<870 and i in b]; c=collections.Counter((a[i][4],b[i][4]) for i in ids)
print('\nmatched shuffle first-ready 856-870 n',len(ids),'node-to-node counts',sorted(c.items(), key=lambda x:-x[1])[:20]);print('node6 route both',c[(6,6)],'to6',sum(v for (x,y),v in c.items() if y==6 and x!=6),'from6',sum(v for (x,y),v in c.items() if x==6 and y!=6),flush=True)
