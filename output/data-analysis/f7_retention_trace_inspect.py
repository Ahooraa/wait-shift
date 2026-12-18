import gzip,json,numpy as np,collections
from pathlib import Path
P=Path('results/host-network/f7-relayout-retention-v1')
for seed in (2209,2207,2211):
 print('\nSEED',seed,flush=True)
 vals=[]
 for mode in ('release','retain'):
  with gzip.open(P/f's{seed}.{mode}.json.gz','rt') as f: r=json.load(f)
  req={int(x[0]):(float(x[1]),float(x[2])) for x in r['request_log']}
  tasks=collections.defaultdict(dict)
  for x in r['task_trace']: tasks[x[0]][x[2]]=x
  moves=collections.defaultdict(list)
  for x in r['task_moves']: moves[(x[0],x[1])].append(x)
  transfers=collections.defaultdict(list)
  for x in r['transfers']: transfers[(x['request_id'],x['task'])].append(x)
  vals.append((r,req,tasks,moves,transfers))
 a,b=vals; t=a[0]['audit']['intervention']['time_s']; node=a[0]['audit']['intervention']['node']; donor=a[0]['audit']['intervention']['donor']
 print('event',t,node,'donor',donor,'nextlayouts',[(v[0]['mode'],[(round(x['time_s'],1),x['layout_node_by_function'][node]) for x in v[0]['result']['layout_snapshots'] if t<=x['time_s']<=t+180]) for v in vals],flush=True)
 ids=sorted(a[1]); delta={i:b[1][i][1]-a[1][i][1] for i in ids};
 for lo,hi in ((-10000,0),(0,60),(60,120),(120,180),(180,10000)):
  sub=[i for i in ids if lo<=a[1][i][0]-t<hi]
  if sub:
   x=np.array([a[1][i][1] for i in sub]); y=np.array([b[1][i][1] for i in sub]);d=y-x
   print('arrivals_relative',lo,hi,'n',len(sub),'mean',round(float(x.mean()),4),round(float(y.mean()),4),'p99',round(float(np.percentile(x,99)),4),round(float(np.percentile(y,99)),4),'winloss',int((d< -1e-8).sum()),int((d>1e-8).sum()),flush=True)
 for sel,label in [(sorted(ids,key=lambda i:delta[i])[:5],'largest_help'),(sorted(ids,key=lambda i:delta[i],reverse=True)[:5],'largest_harm')]:
  print(label,flush=True)
  for i in sel:
   rows=[]
   for v in vals:
    r,req,tasks,moves,transfers=v; tt=tasks[i]; q=collections.defaultdict(float); service=collections.defaultdict(float); mv=0; trans=0
    for task,x in tt.items():
     f=([3,0,0,0,2,1,1,1,1,1])[task]; q[f]+=max(0,x[6]-x[5]);service[f]+=x[7]-x[6];mv+=len(moves[(i,task)]);trans+=sum(e['end_s']-e['start_s'] for e in transfers[(i,task)])
    rows.append({'ms':round(req[i][1],3),'queue':{k:round(z,3) for k,z in q.items()},'exec':round(sum(service.values()),3),'moves':mv,'transfer_sum':round(trans,3),'shuffle_node':tt[4][4],'shuffle_start':round(tt[4][6]-t,3),'reduce_last':round(max(tt[j][7] for j in range(5,10))-t,3)})
   print('id',i,'arrival_rel',round(a[1][i][0]-t,3),'delta',round(delta[i],3),rows,flush=True)
 for f in (0,1,2,3):
  out=[]
  for v in vals:
   waits=[]
   for i in ids:
    for task,x in v[2][i].items():
     if ([3,0,0,0,2,1,1,1,1,1])[task]==f and t<=x[5]<t+60:waits.append(x[6]-x[5])
   z=np.array(waits);out.append((len(z),round(float(z.mean()),4) if len(z) else None,round(float(np.percentile(z,99)),4) if len(z) else None))
  print('function first_interval',f,out,flush=True)
