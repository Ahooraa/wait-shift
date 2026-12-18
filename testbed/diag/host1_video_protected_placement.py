"""Repeat producer-aware test with decode-preserving small replica changes."""
import argparse,json,sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from testbed.diag import host1_video_producer_placement as study

def run(seed):
    generated=[]
    def protected_exchange(target,weights,capacity,utility):
        if target.shape[1]!=3: raise ValueError('expected Video functions analyse, decode, summarize')
        x=target.copy(); changes=0; moves=[]; free0=capacity-x@weights; feasible0=0; improving0=0
        for src in range(len(x)):
            for dst in range(len(x)):
                if src==dst or x[src,0]<=0:continue
                feasible=any(free0[dst]>=weights[0]-n*weights[2]-1e-9 and free0[src]>=n*weights[2]-weights[0]-1e-9 for n in range(min(int(x[dst,2]),int(np.ceil(weights[0]/weights[2])))+1))
                if feasible:
                    feasible0+=1
                    improving0+=int(utility[dst,0]>utility[src,0]+1e-12)
        for _ in range(3):
            free=capacity-x@weights; choices=[]
            for src in range(len(x)):
                if x[src,0]<=0:continue
                for dst in range(len(x)):
                    gain=float(utility[dst,0]-utility[src,0])
                    if src==dst or gain<=1e-12:continue
                    for n in range(min(int(x[dst,2]),int(np.ceil(weights[0]/weights[2])))+1):
                        if free[dst]>=weights[0]-n*weights[2]-1e-9 and free[src]>=n*weights[2]-weights[0]-1e-9:
                            choices.append((-gain,src,dst,n))
            if not choices:break
            _,src,dst,n=min(choices)
            x[src,0]-=1;x[dst,0]+=1
            if n:x[dst,2]-=n;x[src,2]+=n
            changes+=1;moves.append({'source':int(src),'destination':int(dst),'summarize_moved':int(n)})
        if not np.array_equal(x[:,1],target[:,1]) or not np.array_equal(x.sum(axis=0),target.sum(axis=0)) or (x<0).any() or (x@weights>capacity+1e-9).any():raise ValueError('protected placement invalid')
        generated.append({'changes':changes,'moves':moves,'feasible_pairs':feasible0,'improving_pairs':improving0})
        return x
    with patch.object(study,'exchange',protected_exchange):out=study.run(seed,force_reference_base=True)
    prev=json.loads((ROOT/f'results/host-network/video-producer-placement/s{seed}.json').read_text())
    for arm in ('f7','reroute'):
        for k in ('event_hash','avg_makespan','p99_makespan','n_completed'):
            if out['arms'][arm][k]!=prev['arms'][arm][k]:raise ValueError('control mismatch '+arm+' '+k)
    out['generator_audit']={'calls':generated,'max_moves':max((r['changes'] for r in generated),default=0)}
    return out

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('seed',type=int);a=p.parse_args()
 print('RESULT_JSON='+json.dumps(run(a.seed)),flush=True)
