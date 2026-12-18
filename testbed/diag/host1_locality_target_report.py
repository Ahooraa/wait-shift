"""Summarise held-out locality target predictions without treating pairs as samples."""
import hashlib,json,sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from testbed.diag.host1_locality_scorers import load
OUT=ROOT/'results/host-network/locality-target-development'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 rows={r['meta']['id']:r for r in load()};summary={};details=[]
 for mode in ('relative','mixed','initial'):
  for model in ('graph_set','feature_ridge'):
   for app in ('all','650.vid','660.map-reduce'):
    scores=[];sels=[];differences=[]; signs=[];pairs=[]; initial_signs=[]; interval_full=[]
    for seed in (421,422,423):
     for r in json.loads((OUT/f'{mode}-{seed}.json').read_text()):
      if r['model']!=model or (app!='all' and r['app']!=app):continue
      p=np.asarray(r['predictions']);truth=np.asarray(r['actual_target']); initial=np.asarray(r['initial_delta_mb_s']);base=rows[r['condition']]['baseline']; n=len(p)
      if mode=='initial':
       actual=truth[:,0];estimate=p[:,0]; abs_err=np.abs(estimate[1:]-actual[1:]);
      else:
       actual=truth[:,2];estimate=p[:,2];abs_err=np.abs(estimate[1:]-actual[1:]);sels.append(r['selection'])
       for a,b in zip(initial[1:],actual[1:]):
        if abs(a)>1e-9 and abs(b)>1e-9: interval_full.append(bool(np.sign(a)==np.sign(b)))
      for a,b in zip(estimate[1:],actual[1:]):
       if abs(b)>1e-9: signs.append(bool(np.sign(a)==np.sign(b)))
      for a,b in zip(estimate[1:],initial[1:]):
       if abs(b)>1e-9: initial_signs.append(bool(np.sign(a)==np.sign(b)))
      for a in range(n):
       for b in range(a+1,n):
        if abs(actual[a]-actual[b])>1e-9:pairs.append(bool((estimate[a]-estimate[b])*(actual[a]-actual[b])>0))
      scores.extend(abs_err.tolist());
      if mode=='mixed':
       errors=np.abs(p[1:,3]-truth[1:,3]);differences.extend(errors.tolist())
      if app=='all':details.append(r)
    val={'candidates':len(scores),'mae_target':float(np.mean(scores)),'sign_correct':sum(signs),'sign_total':len(signs),
         'pair_correct':sum(pairs),'pair_total':len(pairs),'prediction_vs_initial_sign_correct':sum(initial_signs),'prediction_vs_initial_sign_total':len(initial_signs),
         'initial_vs_full_sign_correct':sum(interval_full),'initial_vs_full_sign_total':len(interval_full)}
    if mode=='mixed':val['absolute_mb_per_request_mae']=float(np.mean(differences))
    if sels:val.update(selected=sum(s['selected_id']!=0 for s in sels),safe_saving=sum(s['safe_saving'] for s in sels),unsafe=sum(s['unsafe'] for s in sels),traffic_increase=sum(s['traffic_increase'] for s in sels),mean_selected_delta=np.mean([s['selected_actual_delta'] for s in sels],axis=0).tolist())
    summary[f'{mode}:{model}:{app}']=val
 out={'summary':summary,'predictions':details,'pilot_manifest_sha256':sha(ROOT/'results/host-network/joint-candidate-pilot/manifest.json'),
      'interval_sha256':{p.name:sha(p) for p in sorted((OUT/'intervals').glob('*.json'))},'sources_sha256':{p.name:sha(p) for p in [Path(__file__),ROOT/'testbed/diag/host1_locality_targets.py',ROOT/'testbed/diag/host1_locality_interval.py']},
      'interval':'[12,72) scheduled cross-host MB including warm-up; [60,72) also recorded','formal_evaluation':False}
 assert len(out['interval_sha256'])==64
 (OUT/'report.json').write_text(json.dumps(out,indent=2,allow_nan=False));print(json.dumps(summary,indent=2))
if __name__=='__main__':main()
