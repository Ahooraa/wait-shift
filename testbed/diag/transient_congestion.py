"""Saved-state nominal service-slot projection for active workflow DAGs."""
import argparse
import gzip
import heapq
import json
from pathlib import Path

import numpy as np

from testbed.diag import diagnose_readiness_ranking as diag
from testbed.diag import packing_critical_path as previous
from testbed.diag import rank_saved_readiness_layouts as r

OUT = r.OUT.parent / 'transient-congestion'
PROTOCOL = '9db5625b2c2be93d5e5b9e703feb6eb095780d2bc82a3bef220884ce6514436a'


def project(obs, snapshot, layout, sample_times=()):
    x = np.asarray(layout, dtype=int)
    cur = np.asarray(obs['current_layout'], dtype=int)
    mu, cold = np.asarray(obs['functions'], float).T[:2]
    net = obs['network']
    hops = np.asarray(net['hops'])
    def transfer(size, a, b):
        return float(hops[a, b] * (net['propagation_s'] + size/net['bandwidth_mb_s']))

    # Capture elapsed running time from the snapshot, never sampled finish times.
    reqs = snapshot['progress']['requests']
    now = snapshot['time_s']
    occupied = [[[] for _ in mu] for _ in x]
    for req in reqs:
        wf = obs['workflows'][req['workflow_id']]
        for task, run in req['running'].items():
            f = wf['functions'][int(task)]
            occupied[run['node']][f].append(max(0., mu[f]-run['elapsed_s']))
    slots = []
    for n in range(len(x)):
        row = []
        for f in range(len(mu)):
            busy = sorted(occupied[n][f], reverse=True)
            retained = min(int(cur[n,f]), int(x[n,f]))
            kept_busy = busy[:retained]
            free = kept_busy + [0.] * (retained-len(kept_busy))
            # New replicas wait for nominal startup and any removed busy work.
            delay = max(busy[retained:], default=0.)
            free += [delay+cold[f]] * int(x[n,f]-retained)
            heapq.heapify(free)
            row.append(free)
        slots.append(row)

    ready_events, waits = {}, []
    events = []
    states = {}
    scheduled = set()
    for req in reqs:
        rid = req['request_id']
        wf = obs['workflows'][req['workflow_id']]
        functions = wf['functions']
        parents = [[] for _ in functions]
        children = [[] for _ in functions]
        for u,v,size in wf['edges']:
            parents[v].append((u,size))
            children[u].append(v)
        done = {int(t): (float(v['time'])-now, int(v['node']))
                for t,v in req['completed'].items()}
        running = {int(t): v for t,v in req['running'].items()}
        queued = {int(t): v for t,v in req['queued'].items()}
        states[rid] = (req, wf, parents, children, done, set(done) | set(running) | set(queued))
        for t,run in running.items():
            f = functions[t]
            heapq.heappush(events, (max(0.,mu[f]-run['elapsed_s']), 0, rid, t, run['node']))
        # Existing queues have priority over newly ready work. Their exact
        # F7 urgency order is unavailable in the saved queue snapshot.
        for t,v in queued.items():
            heapq.heappush(events, (0., 1, rid, t, v['node']))
        for t in range(len(functions)):
            if t not in done and t not in running and t not in queued:
                if all(p in done for p,_ in parents[t]):
                    scheduled.add((rid, t))
                    heapq.heappush(events, (0., 2, rid, t, -1))
    while events:
        time, kind, rid, task, node = heapq.heappop(events)
        req, wf, parents, children, done, known = states[rid]
        f = wf['functions'][task]
        if kind == 0:
            done[task] = (time, node)
            for child in children[task]:
                if child not in known and all(p in done for p,_ in parents[child]):
                    key = (rid, child)
                    if key not in scheduled:
                        scheduled.add(key)
                        heapq.heappush(events, (time, 2, rid, child, -1))
            continue
        if kind == 1:
            candidates = [node] if slots[node][f] else [n for n in range(len(x)) if slots[n][f]]
            arrival = np.full(len(x), time)
        else:
            candidates = [n for n in range(len(x)) if slots[n][f]]
            if parents[task]:
                arrival = np.array([max(time, max(done[p][0] + transfer(size, done[p][1], n)
                                      for p,size in parents[task])) for n in range(len(x))])
            else:
                arrival = np.array([max(time, (req['plan_time'] or now)-now +
                    transfer(wf['input_mb'], req['origin'], n)) for n in range(len(x))])
        if not candidates:
            raise ValueError('No feasible service slot')
        if kind == 2 and int(req['pending'][task]) <= 0:
            planned = req['plan'][task]
            if planned in candidates:
                candidates = [planned]
        node = min(candidates, key=lambda n: (max(arrival[n], slots[n][f][0])+mu[f], arrival[n], n))
        ready = float(arrival[node])
        free = heapq.heappop(slots[node][f])
        start = max(ready, free)
        end = start+mu[f]
        heapq.heappush(slots[node][f], end)
        waits.append((ready, start, node, f))
        if kind == 2 and int(req['pending'][task]) > 0 and ready < 60.:
            ready_events[rid, task] = (ready, node, f)
        heapq.heappush(events, (end, 0, rid, task, node))
    for req, wf, parents, children, done, known in states.values():
        if len(done) != len(wf['functions']):
            raise ValueError('Incomplete DAG projection')
    bins = np.zeros((6, len(x), len(mu)))
    for t, node, f in ready_events.values():
        bins[min(5, int(t//10)), node, f] += 1
    queue = np.zeros((6, len(x), len(mu)))
    sampled = np.zeros((len(sample_times), len(x), len(mu)))
    for ready, start, node, f in waits:
        for i, t in enumerate(sample_times):
            if ready <= t < start:
                sampled[i,node,f] += 1
        for i in range(6):
            queue[i,node,f] += max(0., min(start,(i+1)*10)-max(ready,i*10))/10
    mean = float(np.mean([max(t for t,_ in state[4].values()) for state in states.values()])) if states else 0.
    return dict(bins=bins, queue=queue, sampled=sampled, mean=mean, area=float(queue.sum()*10),
                events=ready_events)


def load_cases():
    banks = r.read(r.FREEZE)['cases']
    previous_rows = r.read(previous.OUT/'ranks.json')['rows']
    for path in sorted(r.CAPTURE.glob('*.json.gz')):
        check = r.read(path.with_suffix('').with_suffix('.json'))
        if not all(check['checks'].values()) or r.sha(path) != check['capture_sha256']:
            raise ValueError('Capture parity failed')
        a = check['case']
        bank = next(c for c in banks if c['case'] == a)
        prior = next(c for c in previous_rows if c['case'] == a)
        source = r.read(r.ROOT/a['path'])['bank']
        if source['provenance']['split'] != 'training':
            raise ValueError('Non-training state')
        yield path, bank, prior, source


def rank():
    if r.sha(OUT/'protocol.md') != PROTOCOL:
        raise ValueError('Protocol changed')
    rows = []
    for path, bank, prior, source in load_cases():
        with gzip.open(path) as stream:
            capture = json.load(stream)
        snap, = capture['decisions']
        obs = source['observation']
        if (snap['time_s'] != obs['time'] or snap['queues'] != obs['queues']
                or bank['native'] != prior['native'] or not np.array_equal(
                    bank['layouts'][bank['native']], obs['current_layout'])):
            raise ValueError('Snapshot does not match native state')
        now = snap['time_s']
        samples = [v for v in capture['samples'] if now < v['time_s'] < now+60]
        times = [v['time_s']-now for v in samples]
        scores = {}
        native = None
        for key in prior['scores']:
            x = np.asarray(bank['layouts'][key])
            if (r.layout_hash(x) != key or not np.array_equal(x.sum(0), bank['counts'])
                    or np.any(x @ np.asarray(obs['functions'])[:,2] > np.asarray(obs['capacity'])+1e-8)):
                raise ValueError('Infeasible candidate')
            pred = project(obs, snap, x, times if key == bank['native'] else ())
            scores[key] = dict(mean=pred['mean'], area=pred['area'],
                               preview=prior['scores'][key]['preview'],
                               throughput=prior['scores'][key]['throughput'],
                               relocations=prior['scores'][key]['relocations'])
            if key == bank['native']:
                native = dict(bins=pred['bins'].sum(1).tolist(),
                              sampled=pred['sampled'].tolist(), times=times)
        if native is None:
            raise ValueError('No native prediction')
        rows.append(dict(case=bank['case'], native=bank['native'], scores=scores,
                         native_prediction=native, capture_sha256=r.sha(path)))
    r.write(OUT/'ranks.json', dict(protocol=PROTOCOL, script=r.sha(Path(__file__)),
                                  archive=r.sha(r.FREEZE), rows=rows))


def metric(pred, actual):
    p, a = np.asarray(pred, float), np.asarray(actual, float)
    if p.shape != a.shape:
        raise ValueError('Label shape mismatch')
    return dict(wape_pct=float(100*np.abs(p-a).sum()/a.sum()) if a.sum() else None,
                mae=float(np.abs(p-a).mean()), actual=float(a.sum()), predicted=float(p.sum()))


def evaluate():
    data = r.read(OUT/'ranks.json')
    if (data['protocol'] != r.sha(OUT/'protocol.md') or data['script'] != r.sha(Path(__file__))
            or data['archive'] != r.sha(r.FREEZE)):
        raise ValueError('Frozen inputs changed')
    cases = {bank['case']['app']:(path, bank, source) for path,bank,_,source in load_cases()}
    rows = []
    for row in data['rows']:
        a = row['case']
        path, bank, source = cases[a['app']]
        if r.sha(path) != row['capture_sha256'] or a != bank['case']:
            raise ValueError('Capture mismatch')
        with gzip.open(path) as stream:
            cap = json.load(stream)
        snap = cap['decisions'][0]
        now = snap['time_s']
        requests = {q['request_id']:q for q in snap['progress']['requests']}
        nf = len(source['observation']['functions'])
        actual = np.zeros((6,nf))
        for event in cap['readiness_events']:
            t = event['ready_time']-now
            req = requests.get(event['request_id'])
            if (0 <= t < 60 and req is not None and
                    req['pending'][event['task_id']] > 0):
                actual[int(t//10),event['function']] += 1
        native = row['native_prediction']
        bins = np.asarray(native['bins'])
        uniform = np.broadcast_to(bins.sum(0)/6, bins.shape)
        times = set(native['times'])
        observed = [s['queues'] for s in cap['samples'] if s['time_s']-now in times]
        queues = metric(native['sampled'], observed)
        n = row['native']
        y = previous.attach(row)
        arms = {}
        for label, limit in [('two',2), ('full',float('inf'))]:
            keys = [k for k,s in row['scores'].items() if s['relocations'] <= limit]
            def order(k, rule):
                s = row['scores'][k]
                packing = (-round(s['throughput'],10), -sum(s['preview']))
                area = (round(s['area'],10),)
                mean = (round(s['mean'],10),)
                return (dict(packing=packing, area=area, mean=mean,
                             combined=packing+area, f7=(), best=(y[k],))[rule], k != n, k)
            arms[label] = {}
            for rule in ('f7','packing','area','mean','combined','best'):
                k = min(keys, key=lambda k:order(k,rule))
                arms[label][rule] = dict(key=k, p99_s=y[k], delta_pct=100*(y[k]/y[n]-1),
                                        switched=k != n)
        rows.append(dict(case=a, active_requests=len(requests), readiness=metric(bins,actual),
                         uniform=metric(uniform,actual), queue_snapshots=queues, arms=arms))
    r.write(OUT/'results.json', dict(scope='Exploratory, one consumed decision per workload',
                                    rows=rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['rank','evaluate'])
    args = parser.parse_args()
    (rank if args.stage == 'rank' else evaluate)()
