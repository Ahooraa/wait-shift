"""Descriptive matched workflow and reset-timeline analysis; no counterfactual claims."""
import collections
import gzip
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'results/host-network/f7-cooldown-reset-fresh-v1'
DEST = ROOT / 'output/data-analysis/f7-fresh-reset-inspection.json'
FT = (3, 0, 0, 0, 2, 1, 1, 1, 1, 1)


def load(seed, arm):
    with gzip.open(SOURCE / f's{seed}.{arm}.json.gz', 'rt') as stream:
        return json.load(stream)


def request_map(value):
    return {int(x[0]): (float(x[1]), float(x[2])) for x in value['request_log']}


def run(seed):
    a, b = load(seed, 'existing'), load(seed, 'reset')
    reqs = [request_map(x) for x in (a, b)]
    if reqs[0].keys() != reqs[1].keys(): raise RuntimeError('unmatched requests')
    task_maps = []
    for arm in (a,b):
        by_req = collections.defaultdict(dict)
        for row in arm['task_trace']:
            by_req[int(row[0])][int(row[2])] = row
        task_maps.append(by_req)
    ids = list(reqs[0])
    diffs = {i:reqs[1][i][1]-reqs[0][i][1] for i in ids}
    def example(i):
        info=[]
        for j in (0,1):
            rows=task_maps[j][i]
            if len(rows)!=10: raise RuntimeError('missing task')
            waits=collections.defaultdict(float)
            for task,row in rows.items(): waits[FT[task]] += max(0.,row[6]-row[5])
            info.append({'makespan_s':reqs[j][i][1], 'task_wait_sum_s':dict(waits),
                         'shuffle_node':int(rows[4][4]), 'shuffle_first_s':float(rows[4][5]),
                         'shuffle_start_s':float(rows[4][6]), 'shuffle_end_s':float(rows[4][7]),
                         'split_end_s':float(rows[0][7]), 'last_reduce_end_s':max(float(rows[t][7]) for t in range(5,10)),
                         'total_moves':sum(int(x[8]) for x in rows.values())})
        return {'request_id':i,'arrival_s':reqs[0][i][0],'delta_s':diffs[i],'existing':info[0],'reset':info[1]}
    intervals=[]
    for start in range(60,960,60):
        subset=[i for i in ids if start<=reqs[0][i][0]<start+60]
        if not subset: continue
        x=np.array([reqs[0][i][1] for i in subset]);y=np.array([reqs[1][i][1] for i in subset])
        intervals.append({'start_s':start,'n':len(subset),'p99_existing':float(np.percentile(x,99)),
            'p99_reset':float(np.percentile(y,99)),'mean_delta_s':float(np.mean(y-x)),
            'helped':int(((y-x)<-1e-9).sum()),'harmed':int(((y-x)>1e-9).sum())})
    reset_events=[]
    for e in b['audit']['cooldown_resets']:
        t,node=e['time_s'],e['node'];last=e['last_conversion_s']
        converts=[x for x in b['result']['donor_policy']['successful_swaps']
                  if x['node']==node and x['target_function']==2 and t-1e-9<=x['time_s']<t+60]
        conversion=converts[0] if converts else None
        subset=[i for i in ids if t<=reqs[0][i][0]<t+60]
        x=np.array([reqs[0][i][1] for i in subset]);y=np.array([reqs[1][i][1] for i in subset])
        reset_events.append({'time_s':t,'node':node,'prior_conversion_age_s':t-last,
          'next_conversion':None if conversion is None else {'time_s':conversion['time_s'],
             'donor_function':conversion['donor_function'],'target_queue':conversion['join_queue_len'],
             'before_old_cooldown_expired':conversion['time_s'] < last+60-1e-9},
          'window_n':len(subset),'window_p99_existing':float(np.percentile(x,99)) if len(x) else None,
          'window_p99_reset':float(np.percentile(y,99)) if len(y) else None,
          'window_mean_delta_s':float((y-x).mean()) if len(x) else None})
    top_help=sorted(ids,key=lambda i:diffs[i])[:3]
    top_harm=sorted(ids,key=lambda i:diffs[i],reverse=True)[:3]
    return {'seed':seed,'intervals':intervals,'reset_events':reset_events,
            'largest_help':[example(i) for i in top_help], 'largest_harm':[example(i) for i in top_harm]}


def main():
    rows=[]
    for seed in (2300,2302,2303,2305):
        rows.append(run(seed)); print('analyzed',seed,flush=True)
    DEST.write_text(json.dumps(rows,indent=2,allow_nan=False)+'\n')
    print(DEST,flush=True)


if __name__ == '__main__': main()
