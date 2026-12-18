"""Reconcile per-request routes with paired full-run outcomes, without simulation."""
import gzip
import json
from collections import Counter
import numpy as np
from dfps.queueing import fst
from testbed.diag.shuffle_routing_diagnostic import OUT, src, trace

WINDOW = {8: (492, 7), 14: (672, 6), 15: (432, 8)}


def summarize(row, candidate, arm):
    key = f'{arm}-{row}-{candidate}'
    meta = src.read(OUT/(key+'.json'))
    data = OUT/(key+'.jsonl.gz')
    assert src.sha(data) == meta['detail_hash']
    assert meta['stamp'] == src.sha(OUT/'freeze.json')
    with gzip.open(data, 'rt') as f:
        tasks = [json.loads(line) for line in f]
    measured = {t['id']:t['latency'] for t in tasks if 'latency' in t}
    assert len(measured) == meta['metrics']['n_completed']
    assert np.isclose(np.percentile(list(measured.values()),99), meta['p99'], atol=1e-10)
    assert sum(len(t['moves']) for t in tasks) == meta['shuffle_moves']
    assert all(t['plan']==t['enqueues'][0][1] for t in tasks)
    first, hot = WINDOW[row]
    times = list(range(192, 960, 60))
    bins = {t:dict() for t in times}
    for t in times:
        sizes = [x for when,x in meta['layouts'] if when <= t][-1]
        for k, count in enumerate(sizes):
            bins[t][k] = Counter(replicas=count, total=sum(sizes))
    def bucket(t, k):
        return bins[192+60*int((t-192)//60)][k]
    for r in tasks:
        if 192 <= r['plan_t'] < 960:
            v = bucket(r['plan_t'], r['plan'])
            v['plans'] += 1
            v['map_redirects'] += len(r['late'])
            v['any_redirect'] += int(bool(r['late']))
            v['planned_with_queue'] += int(bool(r['queue']))
            v['revised'] += int(r['original'] != r['plan'])
        for index, (t,k,q,count,other_idle,idle) in enumerate(r['enqueues']):
            if 192 <= t < 960:
                v = bucket(t,k)
                v['first_enqueues' if not index else 'requeues'] += 1
                v['max_q_before_enqueue'] = max(v['max_q_before_enqueue'], q)
                if count and not idle and other_idle:
                    v['wait_with_other_idle'] += 1
        for t,k,j,_,_,mover in r['moves']:
            if 192 <= t < 960:
                bucket(t,k)['mover_out' if mover else 'reroute_out'] += 1
                bucket(t,j)['moves_in'] += 1
        if 192 <= r['start'] < 960:
            v = bucket(r['start'], r['node'])
            v['starts'] += 1
            v['total_prestart_wait'] += r['start']-r['first']
    # Compare planned and realized parent locations only after the simulation.
    seed = {8:25002,14:25004,15:25005}[row]
    obs = src.read(src.SOURCE / f'banks/s{seed}.json')['bank']['observation']
    net = obs['network']
    h = np.asarray(net['hops'])
    peers = [k for k,v in bins[first].items() if v['replicas'] and k!=hot]
    targeted = [r for r in tasks if first <= r['plan_t'] < first+60 and r['plan']==hot]
    if targeted and peers:
        for field in ['maps', 'actual_maps']:
            costs = h[[r[field] for r in targeted]].sum(axis=1)
            diff = (costs[:,peers].min(axis=1)-costs[:,hot])*(net['propagation_s']+.001/net['bandwidth_mb_s'])
            bins[first][hot][field+'_strictly_closer'] = int(sum(diff>1e-12))
            bins[first][hot][field+'_mean_advantage_us'] = float(diff.mean()*1e6)
        bins[first][hot]['same_planned_map_node'] = sum(len(set(r['maps']))==1 for r in targeted)
        bins[first][hot]['same_actual_map_node'] = sum(len(set(r['actual_maps']))==1 for r in targeted)
    plans = sum(v['plans'] for v in bins[first].values())
    # Post-hoc tie audit. Reconstruct the simulator's one-second FST cache on
    # row 15. Rolling five buckets then zeroing the newest leaves four closed
    # seconds, still divided by five. Equality here checks behavior, not intent.
    seconds = []
    if row == 15 and candidate == 1:
        by_second = Counter((int(r['plan_t']),r['plan']) for r in tasks)
        enqueues = Counter((int(t),k) for r in tasks for t,k,*_ in r['enqueues'])
        for t in range(first, first+60):
            est = {}
            for k, v in bins[first].items():
                if v['replicas']:
                    rate = sum(enqueues[u,k] for u in range(t-4,t))/5
                    if arm == 'native':
                        assert rate * obs['functions'][2][0] < v['replicas']
                    est[k] = fst(rate,obs['functions'][2][0],v['replicas'])
            seconds.append(dict(t=t,plans={k:by_second[t,k] for k in est},
                                tie_choice=min(est,key=est.get), estimates=est))
        if arm == 'native':
            assert all(r['maps']==[7,7,7] for r in tasks if first <= r['plan_t'] < first+60)
            assert h[7,2] == h[7,8]
            assert sum(v['plans'][v['tie_choice']] for v in seconds)==plans
    cohort = [r for r in tasks if first <= r['arrival'] < first+60]
    hot_bin = bins[first][hot]
    assert plans
    if candidate == trace.CHOICES[row][-1] and arm == 'native':
        assert hot_bin['replicas'] == 1
    stats = dict(seconds=seconds, p99=meta['p99'], moves=meta['metrics']['n_moved'], shuffle_moves=meta['shuffle_moves'],
                 cross_host_mb_per_completion=meta['cross_host_mb']/len(measured),
                 mean_wait=float(np.mean([r['start']-r['first'] for r in tasks if 'latency' in r])),
                 window=first, node=hot, plans=plans, focus=hot_bin,
                 window_moves=sum(len(r['moves']) for r in cohort),
                 window_wait=float(np.mean([r['start']-r['first'] for r in cohort])),
                 window_redirects=sum(len(r['late']) for r in cohort),
                 window_n=len(cohort), revised=sum(r['plan']!=r['original'] for r in tasks))
    return stats, bins, measured, meta


def main():
    out = {}
    recovered = kept = regressed = 0
    for row, choices in trace.CHOICES.items():
        for i, candidate in enumerate(choices):
            a, bins_a, before, ref = summarize(row,candidate,'native')
            b, bins_b, after, exp = summarize(row,candidate,'corrected')
            assert ref['hashes']==exp['hashes'] and before.keys()==after.keys()
            if i==0:
                f7 = a['p99']
                hashes = ref['hashes']
            assert hashes == ref['hashes']
            delta = b['p99']/a['p99']-1
            vs_f7 = b['p99']/f7-1
            losses = np.array([after[k]-before[k] for k in before])
            recovered += int(i==2 and delta<=-.05)
            kept += int(i==1 and vs_f7<=-.02)
            regressed += int(delta>.05)
            out[f'{row}-{candidate}'] = dict(native=a, corrected=b, native_bins=bins_a, corrected_bins=bins_b,
                p99_change=delta, vs_f7=vs_f7, n=len(before), worse=int(sum(losses>1e-9)),
                better=int(sum(losses< -1e-9)), worst_loss_s=float(losses.max()),
                shuffle_layouts_equal=ref['layouts']==exp['layouts'])
            print(row,candidate,*(round(x,5) for x in [a['p99'],b['p99'],delta,vs_f7]),
                  a['moves'],b['moves'],round(losses.max(),3),ref['layouts']==exp['layouts'])
    gate = dict(recovered=recovered,kept=kept,regressions=regressed,
                passed=recovered>=2 and kept>=2 and regressed==0)
    print(gate)
    src.save(OUT/'report.json',dict(gate=gate,branches=out))


if __name__ == '__main__':
    main()
