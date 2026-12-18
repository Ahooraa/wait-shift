"""Run frozen cross-workflow cells, then their preregistered state replays."""
import gzip
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from testbed.diag import f7_cross_workflow_scorer as study


def main():
    study.verify()
    entries=json.loads((study.OUT/'trace-reservation.json').read_text())['training']
    order={'650.vid':0,'680.excamera':1,'660.map-reduce':2,'690.ml':3}
    entries.sort(key=lambda e:(order[e['app']],e['seed']))
    failures=[]
    def perform(job):
        seed,arm,slot=job
        suffix=f'{arm}{"" if slot is None else slot}'
        out=study.OUT/f's{seed}.{suffix}.json.gz'
        if out.exists():return job,'existing',0
        cmd=[sys.executable,'-m','testbed.diag.f7_cross_workflow_scorer','run','--seed',str(seed),'--arm',arm]
        if slot is not None:cmd+=['--slot',str(slot)]
        with (study.OUT/f's{seed}.{suffix}.log').open('w') as log:
            code=subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT).returncode
        return job,'finished',code
    def batch(jobs):
        with ThreadPoolExecutor(max_workers=3) as pool:
            for f in as_completed([pool.submit(perform,j) for j in jobs]):
                job,status,code=f.result();print(status,job,'exit',code,flush=True)
                if code:failures.append({'job':job,'exit':code})
    batch([(e['seed'],arm,None) for e in entries for arm in ('f7','existing','reset')])
    jobs=[]
    for e in entries:
        path=study.OUT/f's{e["seed"]}.existing.json.gz'
        if not path.exists():continue
        with gzip.open(path,'rt') as stream:x=json.load(stream)
        for slot in (0,1):
            if any((v['time_s']>=510.)==bool(slot) for v in x['events']):jobs.append((e['seed'],'replay',slot))
    print('selected replay cells',len(jobs),flush=True)
    batch(jobs)
    (study.OUT/'batch-status.json').write_text(json.dumps({'failures':failures,'replays_selected':len(jobs)},indent=2)+'\n')
    print('batch complete, failures',len(failures),flush=True)


if __name__=='__main__':main()
