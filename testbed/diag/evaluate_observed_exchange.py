import hashlib
import numpy as np
from dfps.observed_exchange_scorer import estimate
from testbed.diag.coverage_placement_preflight import ROOT,read,write
from testbed.diag.run_coverage_placement import verify,result_path,FREEZE,require

OUT=ROOT/'output/data-analysis/observed-exchange'; CAP=ROOT/'output/data-analysis/placement-availability'
def main():
 for line in (OUT/'freeze.sha256').read_text().splitlines():
  h,p=line.split(maxsplit=1);require(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,'changed scorer')
 fr=hashlib.sha256(FREEZE.read_bytes()).hexdigest();rows=[]
 for c in verify()['cases']:
  a=c['case'];path=CAP/(a['app']+'.json')
  if not path.exists():continue
  cap=read(path)
  if cap['case']['seed']!=a['seed'] or cap['case']['decision']!=a['decision']:continue
  obs=read(ROOT/a['path'])['bank']['observation'];av=cap['decision']; keys=c['picks']; predictions=[estimate(obs,c['layouts'][k],c['counts'],av) for k in keys]; choice=int(np.argmin([p['cost'] for p in predictions]));native=read(result_path(c,c['native'])); selected=read(result_path(c,keys[choice]))
  require(selected['freeze']==fr and selected['hashes']==native['hashes'] and selected['initial_layout_sha256']==native['initial_layout_sha256'] and selected['metrics']['n_completed']==native['metrics']['n_completed'] and selected['metrics']['n_unfinished']==0,'unmatched')
  p=estimate(obs,c['layouts'][c['native']],c['counts'],av); busy=np.asarray(av['replica_busy']);starts=np.maximum(p['starts']-busy,0);actual=np.asarray(cap['actual_starts']);q=np.asarray(cap['end']['queues']);pq=p['queue'];bm=native['metrics'];sm=selected['metrics']
  rows.append(dict(app=a['app'],seed=a['seed'],selected=keys[choice],same_as_f7=keys[choice]==c['native'],f7_p99=bm['p99_makespan'],selected_p99=sm['p99_makespan'],delta_pct=100*(sm['p99_makespan']/bm['p99_makespan']-1),f7_moves=bm['n_moved'],selected_moves=sm['n_moved'],f7_mb_per_completion=native['resources']['cross_host_mb']/bm['n_completed'],selected_mb_per_completion=selected['resources']['cross_host_mb']/sm['n_completed'],completed=sm['n_completed'],start_wape_pct=float(100*abs(starts-actual).sum()/actual.sum()),actual_starts=int(actual.sum()),predicted_starts=float(starts.sum()),actual_queue=int(q.sum()),predicted_queue=float(pq.sum()),queue_l1=float(abs(pq-q).sum()),actual_starts_by_node=actual.tolist(),predicted_starts_by_node=starts.tolist(),actual_queue_by_node=q.tolist(),predicted_queue_by_node=pq.tolist()))
 require(len(rows)==4,'missing instrumented states');write(OUT/'results.json',dict(scope='consumed native states, one per workload',rows=rows));print('\n'.join(str({k:v for k,v in row.items() if not k.endswith('_by_node')}) for row in rows))
if __name__=='__main__':main()
