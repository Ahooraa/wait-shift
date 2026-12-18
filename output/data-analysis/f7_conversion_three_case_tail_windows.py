"""Describe arrival bins and shuffle execution-node waits for paired tail cohorts."""
import collections
import gzip
import json
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'results/host-network/f7-conversion-simple-scorer-v1'
OUT=ROOT/'results/host-network/f7-conversion-three-case-diagnosis-v1'


def load(path):
    with gzip.open(path,'rt') as f:return json.load(f)


def main():
    result=[]
    for seed in (2384,2385,2386):
        a=load(SRC/f's{seed}'/'capture.json.gz');b=load(OUT/f's{seed}.forced-branch.json.gz')
        A={int(x[0]):x for x in a['request_log']};B={int(x[0]):x for x in b['request_log']}
        if A.keys()!=B.keys():raise RuntimeError('cohort mismatch')
        ak=np.percentile([x[2] for x in A.values()],99);bk=np.percentile([x[2] for x in B.values()],99)
        cohorts={'keep_tail':{i for i in A if A[i][2]>=ak},'convert_tail':{i for i in B if B[i][2]>=bk}}
        for name,ids in cohorts.items():
            bins=collections.Counter(int(A[i][1]//30)*30 for i in ids)
            row={'seed':seed,'cohort':name,'arrival_bins_30s':dict(sorted(bins.items())), 'shuffle':{}}
            for label,obj in (('keep',a),('convert',b)):
                per_node=collections.defaultdict(list)
                for task in obj['task_trace']:
                    if int(task[0]) in ids and int(task[2])==4:
                        per_node[int(task[4])].append(float(task[6])-float(task[5]))
                row['shuffle'][label]={str(k):{'count':len(v),'mean_queue_to_start_s':float(np.mean(v))}
                                       for k,v in sorted(per_node.items())}
            result.append(row)
    (OUT/'tail-windows.json').write_text(json.dumps(result,indent=2)+'\n')
    print(OUT/'tail-windows.json')


if __name__=='__main__':main()
