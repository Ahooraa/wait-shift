"""Reconstruct three consumed conversion branches and trace downstream effects."""
from __future__ import annotations

import argparse
import gzip
import json
import signal
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/'testbed'))
from testbed.diag import f7_conversion_simple_scorer as original
from testbed.diag import conversion_replay_checks as checks
from testbed.diag import f7_conversion_replication as study
from testbed.diag import f7_donor_swap as donor

OUT=ROOT/'results/host-network/f7-conversion-three-case-diagnosis-v1'
CASES={2384:'0:rejected',2385:'1:rejected',2386:'1:rejected'}


def reqmap(value):
    out={int(r[0]):(float(r[1]),float(r[2])) for r in value['request_log']}
    if len(out)!=len(value['request_log']):raise RuntimeError('duplicate request IDs')
    return out


def run(seed):
    if seed not in CASES:raise ValueError('case not registered')
    original.verify(); OUT.mkdir(parents=True,exist_ok=True)
    folder=original.OUT/f's{seed}'; target=OUT/f's{seed}.analysis.json'
    if target.exists():raise FileExistsError(target)
    with gzip.open(folder/'capture.json.gz','rt') as f: base=json.load(f)
    d=base['study_samples'][CASES[seed]]
    if d['native_action']!='keep':raise RuntimeError('expected native keep')
    expected=json.loads((folder/f"{CASES[seed].replace(':','-')}.summary.json").read_text())
    signal.signal(signal.SIGALRM,lambda *_: (_ for _ in ()).throw(TimeoutError('45 minute cell limit')))
    signal.alarm(2700)
    try: branch=original.run_instrumented(seed,d,d['donor'])
    finally:signal.alarm(0)
    checks.check_replay(study.comparable(base,d),study.comparable(branch,branch['replayed_decision'],forced=True))
    keep,convert=reqmap(base),reqmap(branch)
    if keep.keys()!=convert.keys() or any(keep[i][0]!=convert[i][0] for i in keep):raise RuntimeError('request cohort mismatch')
    kp=float(np.percentile([x[1] for x in keep.values()],99)); cp=float(np.percentile([x[1] for x in convert.values()],99))
    delta={i:convert[i][1]-keep[i][1] for i in keep}
    for label,actual in [('keep_p99_s',kp),('convert_p99_s',cp),('workflow_wins',sum(x < -1e-12 for x in delta.values())),
                         ('workflow_losses',sum(x > 1e-12 for x in delta.values())),
                         ('largest_loss_s',max(0.,max(delta.values())))]:
        if abs(actual-expected[label])>1e-9:raise RuntimeError(f'stored result mismatch: {label}')
    sc,_,_=donor.scenario(seed); ft=sc.workflows[0].ft
    tails={'keep_tail':{i for i in keep if keep[i][1]>=kp},'convert_tail':{i for i in convert if convert[i][1]>=cp}}
    task_index=[]
    for value in (base,branch):
        m={(int(t[0]),int(t[2])):t for t in value['task_trace']}
        if len(m)!=len(value['task_trace']):raise RuntimeError('duplicate task IDs')
        task_index.append(m)
    if task_index[0].keys()!=task_index[1].keys():raise RuntimeError('task cohort mismatch')
    cohorts={}
    for name,ids in tails.items():
        st={}
        for arm,index in zip(('keep','convert'),task_index):
            vals=defaultdict(list); nodes=defaultdict(Counter)
            for (rid,t),row in index.items():
                if rid not in ids:continue
                f=int(ft[t]);vals[f].append(max(0.,float(row[6])-float(row[5])));nodes[f][int(row[4])]+=1
            st[arm]={str(f):{'n':len(v),'mean_queue_to_start_s':float(np.mean(v)),
                            'p99_queue_to_start_s':float(np.percentile(v,99)),'execution_nodes':dict(nodes[f])}
                     for f,v in vals.items()}
        diffs=[delta[i] for i in ids]
        cohorts[name]={'n':len(ids),'wins':sum(x < -1e-12 for x in diffs),'losses':sum(x > 1e-12 for x in diffs),
                       'mean_convert_minus_keep_s':float(np.mean(diffs)),'stages':st}
    t=float(d['time_s']); node=int(d['node']); f=int(d['target_function']); df=int(d['donor'])
    fields=('time_s','node','donor_function','target_function','queued_join_request_id','join_queue_len')
    sequences={}; layouts={}
    for arm,value in (('keep',base),('convert',branch)):
        swaps=value['result']['donor_policy']['successful_swaps']
        sequences[arm]=[{k:x.get(k) for k in fields} for x in swaps if float(x['time_s'])>=t-1e-8]
        layouts[arm]=[{'time_s':x['time_s'],'local_node_counts':x['layout_node_by_function'][node]}
                      for x in value['result']['layout_snapshots'] if float(x['time_s'])>t+1e-8][:3]
    full={'seed':seed,'stratum':CASES[seed],'decision':{k:d[k] for k in ('ordinal','time_s','node','donor','target_function','seconds_to_relayout','predicted_gain_s','features')},
          'keep_p99_s':kp,'convert_p99_s':cp,'keep_n':len(keep),
          'tail_overlap':len(tails['keep_tail']&tails['convert_tail']), 'cohorts':cohorts,
          'sequences':sequences,'next_layouts':layouts,
          'moves':{'keep':base['result']['metrics']['n_moved'],'convert':branch['result']['metrics']['n_moved']},
          'cross_host_mb':{'keep':base['result']['resources']['cross_host_mb'],'convert':branch['result']['resources']['cross_host_mb']},
          'integrity':'frozen inputs, prefix, state, keyed draws, full cohorts, forced action and original results matched'}
    with gzip.open(OUT/f's{seed}.forced-branch.json.gz','xt') as stream:json.dump(branch,stream,default=study.json_default,separators=(',',':'),allow_nan=False)
    target.write_text(json.dumps(full,indent=2,default=study.json_default,allow_nan=False)+'\n')
    print('completed',seed,'keep/convert p99',kp,cp,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seed',type=int,required=True);run(p.parse_args().seed)
