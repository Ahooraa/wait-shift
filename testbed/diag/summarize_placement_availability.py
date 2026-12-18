"""Summarize node/function predictions without using outcomes for decisions."""
import csv,json
import numpy as np
from testbed.diag.run_placement_availability import OUT,CASES,check
from testbed.diag.coverage_placement_preflight import read,write

def main():
 check();rows=[];summary=[]
 for app in CASES:
  p=OUT/(app+'.json')
  if not p.exists():continue
  d=read(p);assert d['parity'];true=np.asarray(d['actual_starts']);pred=np.asarray(d['predicted_starts']);q=np.asarray(d['end']['queues']);pq=np.asarray(d['predicted_queues']);inc=np.asarray(d['decision']['incoming_distinct_tasks']);busy=np.asarray(d['decision']['replica_busy'])
  for i in range(len(true)):
   for f in range(true.shape[1]):rows.append(dict(app=app,seed=d['case']['seed'],node=i,function=f,incoming_tasks=int(inc[i,f]),busy=int(busy[i,f]),actual_starts=int(true[i,f]),predicted_starts=float(pred[i,f]),start_error=float(pred[i,f]-true[i,f]),actual_end_queue=int(q[i,f]),predicted_end_queue=float(pq[i,f]),queue_error=float(pq[i,f]-q[i,f])))
  summary.append(dict(app=app,seed=d['case']['seed'],decision_time=d['decision']['time'],incoming_tasks=int(inc.sum()),incoming_pieces=sum(map(sum,d['decision']['incoming_state_pieces'])),actual_starts=int(true.sum()),predicted_starts=float(pred.sum()),start_wape_pct=float(100*abs(pred-true).sum()/true.sum()) if true.sum() else None,actual_queue=int(q.sum()),predicted_queue=float(pq.sum()),queue_wape_pct=float(100*abs(pq-q).sum()/q.sum()) if q.sum() else None,queue_l1=float(abs(pq-q).sum())))
 with (OUT/'function-node-errors.csv').open('w',newline='') as f:
  if rows:
   w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
 write(OUT/'summary.json',dict(scope='one consumed native state per workload',summary=summary));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
