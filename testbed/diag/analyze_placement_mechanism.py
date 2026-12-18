"""Summarize paired traces by request and task without relying on post-decision data as inputs."""
import gzip,json
from collections import defaultdict
from pathlib import Path
import numpy as np
from testbed.diag.coverage_placement_preflight import OUT,read,write
D=OUT/'mechanism-stage1'

def lines(path):
    with gzip.open(path,'rt') as f:
        for line in f: yield json.loads(line)

def path(case,key,kind):return D/f"{case['app']}.s{case['seed']}.{key[:12]}.{kind}"

def load(case,key,callback):
    req={int(r):float(end-arr) for r,_,arr,end in lines(path(case,key,'requests.gz'))}
    tasks=defaultdict(lambda:defaultdict(lambda:[0.,0,0]))
    for rid,wf,task,plan,node,first,start,end,moves in lines(path(case,key,'tasks.gz')):
        if start is None or first is None or end<callback: continue
        d=tasks[int(rid)][str(task)];d[0]+=max(0.,start-first);d[1]+=1;d[2]+=moves
    return req,tasks

def tail_location(case,key,tail,callback):
    groups=defaultdict(lambda:[0,0.])
    tail=set(tail)
    for rid,wf,task,plan,node,first,start,end,moves in lines(path(case,key,'tasks.gz')):
        if rid not in tail or first is None or start is None or end<callback: continue
        period='next_interval' if first < callback+60 else 'later'
        row=groups[f'{task}:{node}:{period}'];row[0]+=1;row[1]+=max(0.,start-first)
    return dict(groups)

def main():
    m=read(D/'manifest.json'); result=[]
    for c in m['cases']:
        if not path(c,c['keys'][0],'json').exists(): continue
        callback=read(path(c,c['keys'][0],'json'))['case']['decision']
        base_meta=read(path(c,c['keys'][0],'json')); cbank=read(Path(base_meta['case']['path']))['bank']; when=cbank['observation']['time']
        br,bt=load(c,c['keys'][0],when); cutoff=float(np.quantile(list(br.values()),.99))
        for k in c['keys'][1:]:
            if not path(c,k,'json').exists(): continue
            ar,at=load(c,k,when)
            assert br.keys()==ar.keys()
            ids=list(br);diff=np.array([ar[i]-br[i] for i in ids]); tail=[i for i in ids if br[i]>cutoff or ar[i]>cutoff]
            stage={}
            for i in tail:
                for f in set(bt[i])|set(at[i]):
                    x=bt[i][f];y=at[i][f]; z=stage.setdefault(f,[0.,0.,0,0]);z[0]+=x[0];z[1]+=y[0];z[2]+=x[1];z[3]+=y[1]
            meta=read(path(c,k,'json'))
            result.append(dict(app=c['app'],seed=c['seed'],branch=k[:12],base_p99=base_meta['metrics']['p99_makespan'],p99=meta['metrics']['p99_makespan'],cutoff=cutoff,helped=int((diff < -1e-6).sum()),harmed=int((diff > 1e-6).sum()),new_tail=sum(br[i]<=cutoff and ar[i]>cutoff for i in ids),left_tail=sum(br[i]>cutoff and ar[i]<=cutoff for i in ids),worst_loss_s=float(diff.max()),tail_workflows=len(tail),tail_stage_wait_s=stage, tail_node_wait_base=tail_location(c,c['keys'][0],tail,when), tail_node_wait_alt=tail_location(c,k,tail,when)))
    write(D/'paired-summary.json',result)
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
