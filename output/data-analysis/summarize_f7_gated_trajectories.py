"""Summarize matched training captures; no tuning or future-derived input features."""
import gzip
import json
import math
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import f7_donor_swap as donor
OUT = ROOT / 'results/host-network/f7-gated-trajectory-v1'


def load(seed, arm):
    with gzip.open(OUT / f's{seed}.{arm}.json.gz', 'rt') as f:
        return json.load(f)


def summarize(seed):
    a, b = load(seed, 'f7'), load(seed, 'gate')
    for key in ('scenario', 'service_draw_hash', 'service_draw_count'):
        if a['result'][key] != b['result'][key]:
            raise RuntimeError(f'{seed} matched arms differ: {key}')
    requests = [{int(r[0]): r for r in x['request_log']} for x in (a, b)]
    if requests[0].keys() != requests[1].keys():
        raise RuntimeError(f'{seed} completed cohorts differ')
    if any(requests[0][i][1] != requests[1][i][1] for i in requests[0]):
        raise RuntimeError(f'{seed} arrival mismatch')
    threshold = float(np.percentile([float(r[2]) for r in requests[0].values()], 99))
    tail = {i for i, r in requests[0].items() if r[2] >= threshold}
    scenario, _, _ = donor.scenario(seed)
    workflows = {int(w.id): w for w in scenario.workflows}
    stages = {}
    for label, x in [('f7', a), ('gate', b)]:
        tasks = [t for t in x['task_trace'] if int(t[0]) in tail]
        function_times = defaultdict(list)
        node_counts = Counter()
        function_nodes = defaultdict(Counter)
        for t in tasks:
            # trace fields: request, workflow, task, planned node, execution node,
            # first enqueue, execution start, finish, pre-start move count.
            function = int(workflows[int(t[1])].ft[int(t[2])])
            function_times[function].append(max(0.0, float(t[6])-float(t[5])))
            node_counts[int(t[4])] += 1
            function_nodes[function][int(t[4])] += 1
        stages[label] = {'function_mean_queue_to_start_s': {str(k): statistics.mean(v) for k,v in function_times.items()},
                         'function_execution_node_counts': {str(k):dict(v) for k,v in function_nodes.items()},
                         'execution_node_task_counts': dict(sorted(node_counts.items())),
                         'tail_requests': len(tail)}
    swaps = b['accepted_observable']
    relayouts = b['result']['relayouts']
    arrivals = sorted(float(r[1]) for r in requests[0].values())
    # Descriptive reference: 30s bins in each run, classified after the fact.
    bins = Counter(int((t-60)//30) for t in arrivals)
    burst_bins = {k for k in bins if bins[k] >= 10 and bins[k] >= 1.5*bins.get(k-1,0) and bins.get(k-1,0)>0}
    tail_times = [float(requests[0][i][1]) for i in tail]
    within_conversion = sum(any(0 <= t - float(s['time_s']) < 60 for s in swaps) for t in tail_times)
    before_relayout = sum(any(0 <= float(s['t']) - t < 10 for s in relayouts) for t in tail_times)
    paired = [float(requests[1][i][2])-float(requests[0][i][2]) for i in tail]
    ma, mb = a['result']['metrics'], b['result']['metrics']
    return {'seed':seed, 'completed':len(requests[0]), 'f7_p99_s':ma['p99_makespan'], 'gate_p99_s':mb['p99_makespan'],
            'p99_delta_s':mb['p99_makespan']-ma['p99_makespan'], 'f7_moves':ma['n_moved'], 'gate_moves':mb['n_moved'],
            'f7_cross_host_mb_per_completed':a['result']['resources']['cross_host_mb']/len(requests[0]),
            'gate_cross_host_mb_per_completed':b['result']['resources']['cross_host_mb']/len(requests[0]),
            'tail_threshold_s':threshold, 'tail_count':len(tail),
            'tail_workflow_mean_gate_minus_f7_s':statistics.mean(paired),
            'tail_in_burst_bins':sum(int((t-60)//30) in burst_bins for t in tail_times),
            'tail_within_60s_after_any_conversion':within_conversion,
            'tail_arrived_under_10s_before_relayout':before_relayout,
            'descriptive_burst_bins':sorted(burst_bins), 'stages':stages,
            'conversions':swaps, 'relayouts':relayouts,
            'all_function_waits':{'f7':a['result']['function_queue_wait'], 'gate':b['result']['function_queue_wait']}}


def main():
    manifest = json.loads((OUT/'trace-reservation.json').read_text())
    rows = [summarize(r['seed']) for r in manifest['training']]
    target = OUT / 'trajectory-summary.json'
    target.write_text(json.dumps({'study':'f7-gated-trajectory-v1', 'rows':rows}, indent=2)+'\n')
    print(target)


if __name__ == '__main__':
    main()
