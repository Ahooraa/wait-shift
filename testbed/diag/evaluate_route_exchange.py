"""Evaluate frozen independent route-proxy scores and captured task histories."""
import gzip,hashlib,json
import numpy as np
from dfps.route_exchange_scorer import estimate
from testbed.diag.coverage_placement_preflight import ROOT,read,write
from testbed.diag.run_coverage_placement import verify,result_path,FREEZE,require
from testbed.diag.evaluate_exchange_scorer import check_freeze

DEST=ROOT/'output/data-analysis/route-exchange-scorer'; TRACE=ROOT/'output/data-analysis/coverage-placement/mechanism-stage1'

def check():
 for line in (DEST/'freeze.sha256').read_text().splitlines():
  h,p=line.split(maxsplit=1);require(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,'changed frozen input')
 check_freeze()

def main():
 check();spec=verify();prior=read(ROOT/'output/data-analysis/exchange-scorer/results.json'); prior_by={(r['app'],r['seed'],r['decision']):r for r in prior['rows']};fr=hashlib.sha256(FREEZE.read_bytes()).hexdigest();rows=[];cal=[]
 manifest=read(TRACE/'manifest.json');bycase={(c['app'],c['seed']):c for c in manifest['cases']}
 for c in spec['cases']:
  a=c['case'];src=read(ROOT/a['path']);obs=src['bank']['observation']; picks=c['picks'];ys=[c['layouts'][k] for k in picks]
  forecasts=[estimate(obs,y,c['counts']) for y in ys]; choice=int(np.argmin([f['cost'] for f in forecasts])); native=read(result_path(c,c['native']))
  def get(k):
   z=read(result_path(c,k));m=z['metrics'];n=native['metrics'];require(z['freeze']==fr and z['hashes']==native['hashes'] and z['initial_layout_sha256']==native['initial_layout_sha256'] and m['n_unfinished']==0 and m['n_completed']==n['n_completed'],'unmatched outcome')
   return dict(layout=k,p99_s=m['p99_makespan'],pct=100*(m['p99_makespan']/n['p99_makespan']-1),moves=m['n_moved'],completed=m['n_completed'],cross_host_mb_per_completion=z['resources']['cross_host_mb']/m['n_completed'])
  require(native['metrics']['event_hash']==src['outcomes'][0]['metrics']['event_hash'],'native parity')
  arms={n:get(k) for n,k in [('f7',c['native']),('route',picks[choice]),('old_simple',c['simple']),('previous_scorer',prior_by[(a['app'],a['seed'],a['decision'])]['arms']['new_simple']['layout'])]}
  rows.append(dict(**a,selected_index=choice,arms=arms))
  tc=bycase.get((a['app'],a['seed']))
  if tc:
   for k in tc['keys']:
    y=c['layouts'][k];pred=estimate(obs,y,c['counts']);name=f"{a['app']}.s{a['seed']}.{k[:12]}";meta=read(TRACE/(name+'.json'));when=obs['time'];snap=min(meta['snapshots'],key=lambda t:abs(t['t']-(when+60)))
    require(abs(snap['t']-(when+60))<1e-6,'missing next callback')
    actual=np.zeros_like(pred['starts']); fns=obs['workflows'][0]['functions']
    with gzip.open(TRACE/(name+'.tasks.gz'),'rt') as f:
     for line in f:
      rid,wf,task,plan,node,first,start,end,moves=json.loads(line)
      if start is not None and when<=start<when+60:actual[node,fns[task]]+=1
    busy=np.zeros_like(actual)
    for i,items in enumerate(obs['containers']):
     for f,state,_,_ in items:busy[i,int(f)]+=state==2
    corrected=np.maximum(pred['starts']-busy,0.)
    observedq=np.asarray(snap['queues']);cal.append(dict(app=a['app'],seed=a['seed'],layout=k,actual_starts=actual.sum(0).tolist(),predicted_starts=corrected.sum(0).tolist(),start_abs_error=float(abs(corrected.sum(0)-actual.sum(0)).sum()),start_observed_total=float(actual.sum()),actual_end_queue=float(observedq.sum()),predicted_end_queue=float(pred['queue'].sum()),queue_abs_error=float(abs(pred['queue']-observedq).sum())))
 summary={}
 for app in sorted({r['app'] for r in rows}):
  rr=[r for r in rows if r['app']==app];summary[app]={}
  for name in ('route','old_simple','previous_scorer'):
   vals=np.array([r['arms'][name]['pct'] for r in rr]);summary[app][name]=dict(states=len(rr),geomean_pct=float(100*np.expm1(np.mean(np.log1p(vals/100)))),wins=int(sum(vals<=-2)),harms=int(sum(vals>=2)),same_as_f7=sum(r['arms'][name]['layout']==r['arms']['f7']['layout'] for r in rr))
 write(DEST/'results.json',dict(scope='exploratory consumed one-decision replay',summary=summary,rows=rows,calibration=cal));print(json.dumps(dict(summary=summary,calibration=cal),indent=2))
if __name__=='__main__':main()
