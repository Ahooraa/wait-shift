"""Run all registered 18 arms across the six v2 workload/seed cells."""
import json,os,subprocess,sys
from concurrent.futures import FIRST_COMPLETED,ThreadPoolExecutor,wait
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'results/host-network/f7-cumulative-release-v2/cells';RUN=ROOT/'testbed/diag/run_f7_cumulative_release_v2.py'
JOBS=[(app,seed) for app in ('690.ml','660.map-reduce') for seed in (5003,5005,5006)]
def one(job):
 app,seed=job;p=OUT/f'{app}.s{seed}.json';env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
 q=subprocess.run([sys.executable,str(RUN),'--app',app,'--seed',str(seed),'--out',str(p)],cwd=ROOT,env=env,text=True,capture_output=True,timeout=7200)
 (OUT/f'{app}.s{seed}.log').write_text(q.stdout+q.stderr)
 if q.returncode:raise RuntimeError(f'{job} failed: {q.stderr[-800:]}')
 d=json.loads(p.read_text());a=d['arms'];return app,seed,a['release12']['saving_fraction'],a['release24']['saving_fraction'],a['release24']['p99_ratio'],a['release24']['joint_pass']
def main():
 OUT.mkdir(parents=True,exist_ok=True)
 if any(OUT.iterdir()):raise RuntimeError(f'not empty: {OUT}')
 pilot=[('690.ml',5003),('660.map-reduce',5003)]
 with ThreadPoolExecutor(max_workers=2) as pool:
  active={pool.submit(one,j):j for j in pilot}
  for f,j in list(active.items()):
   print('PILOT',*f.result(),flush=True)
  active.clear()
  pending=iter([j for j in JOBS if j not in pilot])
  for _ in range(2):
   j=next(pending,None)
   if j:active[pool.submit(one,j)]=j
  while active:
   done,_=wait(active,return_when=FIRST_COMPLETED)
   for f in done:
    j=active.pop(f)
    try:print('DONE',*f.result(),flush=True)
    except Exception as e:
     print('FAILED',j,e,flush=True)
     for z in active:z.cancel()
     raise
    nxt=next(pending,None)
    if nxt:active[pool.submit(one,nxt)]=nxt
 print('ALL_DONE',flush=True)
if __name__=='__main__':main()
