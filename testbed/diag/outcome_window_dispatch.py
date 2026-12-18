"""Run window-separated outcome collection with one process per trajectory."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
from testbed.diag.outcome_window_replay import DECISIONS, MANIFEST, OUT, parity, run_state
from testbed.diag.host1_outcome_labels import APPS


def job(app, window):
    root=OUT/window['split'];root.mkdir(parents=True,exist_ok=True)
    refpath=root/f'{app}.s{window["seed"]}.reference.json'
    if refpath.exists():reference=json.loads(refpath.read_text())
    else:
        reference=parity(app,window)
        tmp=refpath.with_suffix('.tmp');tmp.write_text(json.dumps(reference,indent=2));tmp.replace(refpath)
    for decision in DECISIONS:
        dest=root/f'{app}.s{window["seed"]}.d{decision}.json'
        if not dest.exists():run_state(app,window,decision,dest,reference)
    return {'app':app,'seed':window['seed'],'split':window['split'],'status':'complete'}


def main():
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=6);p.add_argument('--split',choices=['training','validation'],default='training');p.add_argument('--limit',type=int,default=0);args=p.parse_args()
    manifest=json.loads(MANIFEST.read_text());windows=[w for w in manifest['windows'] if w['split']==args.split]
    jobs=[(a,w) for w in windows for a in APPS]
    expected_jobs=len(jobs)
    if args.limit:jobs=jobs[:args.limit]
    OUT.mkdir(parents=True,exist_ok=True); errors=[]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures={pool.submit(job,a,w):(a,w['seed']) for a,w in jobs}
        for f in as_completed(futures):
            try:r=f.result();print(json.dumps(r),flush=True)
            except Exception as e:
                app,seed=futures[f];errors.append({'app':app,'seed':seed,'error':str(e)});print(json.dumps(errors[-1]),flush=True)
                for pending in futures:
                    pending.cancel()
                break
    status={'split':args.split,'jobs':len(jobs),'expected_jobs':expected_jobs,'failed':errors,'status':'failed' if errors else ('complete' if len(jobs)==expected_jobs else 'partial')}
    (OUT/f'{args.split}-status.json').write_text(json.dumps(status,indent=2));print(json.dumps(status),flush=True)
    if errors:sys.exit(1)

if __name__=='__main__':main()
