"""Saved Stage 4 banks only. Rank first, then join the archived outcomes."""
import argparse
import json
from pathlib import Path

import numpy as np

from dfps import balanced_exchange_scorer as fluid
from dfps.coverage_placement import validate_layout
from testbed.diag import diagnose_readiness_ranking as diag
from testbed.diag import rank_saved_readiness_layouts as r
from testbed.diag.run_coverage_placement import verify, require

OUT = r.OUT.parent / 'packing-critical-path'
DISCOVERY = {161, 118}
RULES = ('f7', 'packing', 'area', 'path', 'combined')
PROTOCOL = 'e7c15bba57aa36fa36fff3b1ff027d04c40d3b7da2534bd59a31a6d91ee69d3b'


def availability(obs):
    cur = np.asarray(obs['current_layout'])
    busy = np.zeros_like(cur)
    actual = np.zeros_like(cur)
    for n, items in enumerate(obs['containers']):
        for f, state, _, swap in items:
            require(state in (0, 2) and swap is None, 'Unexpected cold/pending replica')
            actual[n, f] += 1
            busy[n, f] += state == 2
    require(np.array_equal(actual, cur), 'Counts mismatch')
    return dict(replica_busy=busy, **{k: np.zeros_like(cur) for k in (
        'incoming_distinct_tasks', 'replica_cold', 'cold_remaining_s', 'pending_add')})


def throughput(counts, wf, mu):
    visits = np.bincount(wf['functions'], minlength=len(mu))
    active = visits > 0
    return float(np.min(np.asarray(counts)[active] / (mu[active] * visits[active])))


def critical_path(obs, x, busy, series):
    """Price a small batch of representative DAGs, never modifying the fluid forecast."""
    wf, = obs['workflows']
    mu, cold = np.asarray(obs['functions']).T[:2]
    cur = np.asarray(obs['current_layout'])
    origins = np.sum(obs['arrival_history_4s'], axis=0)
    require(origins.sum() > 0, 'No origin observations')
    nodes = np.flatnonzero(origins)
    times = np.arange(len(series)) * fluid.STEP
    arrival = np.repeat(times, len(nodes))
    source = np.tile(nodes, len(times))
    net = obs['network']
    hops = np.asarray(net['hops'])
    prop, bw = net['propagation_s'], net['bandwidth_mb_s']
    # As in the fluid forecast, relocate orphaned waiters by replica share.
    q0 = np.asarray(obs['queues'], float).copy()
    stranded = np.where(x == 0, q0, 0)
    q0 += x * (stranded.sum(0) / x.sum(0)) - stranded
    queues = np.stack([q0, *series])
    new = np.maximum(0, x-cur)
    held = np.minimum(x, busy)
    donor_delay = np.maximum(busy-x, 0) @ mu
    parents = [[] for _ in wf['functions']]
    for u, v, size in wf['edges']:
        require(u < v, 'Expected topological order')
        parents[v].append((u, size))
    ends, destinations, siblings = [], [], {}
    for task, f in enumerate(wf['functions']):
        ks = np.flatnonzero(x[:, f])
        require(len(ks) > 0, 'Missing function')
        inputs = [(ends[p], destinations[p], size) for p, size in parents[task]]
        if not inputs:
            inputs = [(arrival, source, wf['input_mb'])]
        ready = np.maximum.reduce([
            t[:, None] + hops[src[:, None], ks] * (prop + size/bw)
            for t, src, size in inputs])
        bin_id = np.minimum((ready / fluid.STEP).astype(int), len(series))
        q = queues[bin_id, ks, f].copy()
        family = (tuple(sorted(p for p, _ in parents[task])), f)
        # A sibling already mapped to a node reserves a slot until it finishes.
        reserved = np.zeros_like(ready)
        for other in siblings.get(family, ()):
            reserved += ((destinations[other][:, None] == ks) &
                         (ends[other][:, None] > ready) &
                         ((ends[other][:, None] - mu[f]) <= ready))
        num = x[ks, f]
        remaining = np.maximum(0., mu[f]-ready)
        startup = np.maximum(0., donor_delay[ks] + cold[f]-ready)
        blocked = held[ks, f]*(remaining > 0) + new[ks, f]*(startup > 0)
        work = held[ks, f]*remaining + new[ks, f]*startup
        delay = np.where(q + blocked + reserved < num, 0.,
                         (work + (q + reserved)*mu[f]) / num)
        finish = ready + delay + mu[f]
        choice = np.argmin(finish, axis=1)
        destinations.append(ks[choice])
        ends.append(finish[np.arange(len(choice)), choice])
        siblings.setdefault(family, []).append(task)
    durations = np.maximum.reduce(ends) - arrival
    return float(np.average(durations, weights=origins[source]))


def order(item, rule):
    packing = (-round(item['throughput'], 10), -sum(item['preview']))
    path = (round(item['path'], 10),)
    return {'f7': (), 'packing': packing, 'area': (round(item['area'], 10),),
            'path': path, 'combined': packing + path}[rule]


def pick(scores, native, rule):
    return min(scores, key=lambda k: (order(scores[k], rule), k != native, k))


def rank_case(c):
    a = c['case']
    bank = r.read(r.ROOT / a['path'])['bank']
    require(bank['provenance']['split'] == 'training' and
            int(bank['provenance']['trace_row']) == a['trace_row'], 'Source mismatch')
    obs = bank['observation']
    wf, = obs['workflows']
    fn = np.asarray(obs['functions'])
    av = availability(obs)
    ctx = diag.allocator(a, bank)
    sc, _ = ctx
    require(r.hashlib.sha256(json.dumps(sc.arrivals, separators=(',', ':')).encode()).hexdigest()
            == bank['arrival_hash'], 'Stream mismatch')
    now = obs['time']
    # Physically discard future arrivals before any allocator calls.
    sc.arrivals = [e for e in sc.arrivals if e[0] < now]
    history = np.bincount([e[2] for e in sc.arrivals if e[0] >= now-30], minlength=len(sc.ecc))
    np.testing.assert_array_equal(history, np.sum(obs['arrival_history_4s'], axis=0))
    native = c['native']
    base = np.asarray(bank['target'])
    require(r.layout_hash(base) == native and bank['current'] == obs['current_layout'], 'Wrong state')
    diag.allocation(ctx, bank['current'], now, base)
    scores = {}
    for key, layout in c['layouts'].items():
        x = np.asarray(layout)
        require(r.layout_hash(x) == key and validate_layout(
            x, c['counts'], fn[:, 2], np.asarray(obs['capacity'])), 'Invalid candidate')
        info = diag.allocation(ctx, layout, now)
        preview = info['realized']
        p = fluid.estimate(obs, x, c['counts'], av)
        require(np.allclose(p['rates'].sum(0), fn[:, 3]), 'Routed rates differ')
        scores[key] = dict(relocations=int(np.maximum(x-base, 0).sum()), preview=preview,
                           throughput=throughput(preview, wf, fn[:, 0]), area=p['cost'],
                           path=critical_path(obs, x, av['replica_busy'], p['series']))
    return dict(case=a, native=native, scores=scores)


def rank():
    require(r.sha(OUT/'protocol.md') == PROTOCOL, 'Protocol changed')
    rows = [rank_case(c) for c in verify()['cases']]
    r.write(OUT/'ranks.json', dict(protocol=PROTOCOL, archive=r.sha(r.FREEZE),
            scorer=r.sha(Path(__file__)), fluid=r.sha(Path(fluid.__file__)), rows=rows))


def attach(row):
    a, n = row['case'], row['native']
    ref = diag.saved_cell(a, n)
    source = r.read(r.ROOT/a['path'])
    require(ref['metrics']['event_hash'] == source['outcomes'][0]['metrics']['event_hash'],
            'Native parity failure')
    y = {}
    for k in row['scores']:
        cell = diag.saved_cell(a, k)
        m = cell['metrics']
        require(cell['hashes'] == ref['hashes'] and
                cell['initial_layout_sha256'] == ref['initial_layout_sha256'] and
                m['n_arrived'] == m['n_completed'] == cell['hashes']['cohort_size'],
                'Unmatched branches')
        y[k] = m['p99_makespan']
    return y


def comparison(row, y, limit):
    n = row['native']
    scores = {k: v for k, v in row['scores'].items() if v['relocations'] <= limit}
    delta = {k: 100*(y[k]/y[n]-1) for k in scores}
    choices = {name: pick(scores, n, name) for name in RULES}
    choices['best'] = min(scores, key=lambda k: (y[k], k != n, k))
    flags = {}
    for name in ('packing', 'path', 'area', 'combined', 'changed_counts'):
        def flagged(k):
            if name == 'changed_counts':
                return scores[k]['preview'] != scores[n]['preview']
            return order(scores[k], name) < order(scores[n], name)
        selected = [k for k in scores if flagged(k)]
        flags[name] = dict(better=len(selected), wins=sum(delta[k] <= -2 for k in selected),
                           harms=sum(delta[k] >= 2 for k in selected),
                           missed=sum(d <= -2 and k not in selected for k, d in delta.items()))
    return dict(case=row['case'], count=len(scores), flags=flags,
                arms={name: dict(key=k, p99=y[k], delta=delta[k]) for name,k in choices.items()})


def summary(rows):
    groups = {}
    for app in r.APPS:
        rr = [x for x in rows if x['case']['app'] == app]
        arms = {}
        for name in (*RULES, 'best'):
            a = [x['arms'][name] for x in rr]
            d = np.array([v['delta'] for v in a])
            wins = {x['case']['trace_row'] for x in rr if x['arms'][name]['delta'] <= -2}
            gm = float(100*np.expm1(np.mean(np.log1p(d/100))))
            arms[name] = dict(gm_pct=gm, wins=int(sum(d <= -2)), win_rows=len(wins),
                              harms=int(sum(d >= 2)), large_harms=int(sum(d >= 5)),
                              switches=sum(v['key'] != x['arms']['f7']['key'] for x,v in zip(rr,a)),
                              recurrence=bool(len(wins) >= 2 and max(d) < 2 and gm < 0))
        flags = {name: {metric:sum(x['flags'][name][metric] for x in rr)
                        for metric in rr[0]['flags'][name]} for name in rr[0]['flags']}
        groups[app] = dict(states=len(rr), rows=len({x['case']['trace_row'] for x in rr}),
                           choices=sum(x['count'] > 1 for x in rr),
                           alternatives=sum(x['count']-1 for x in rr), arms=arms, flags=flags)
    return groups


def evaluate():
    data = r.read(OUT/'ranks.json')
    require(data['protocol'] == r.sha(OUT/'protocol.md') == PROTOCOL and
            data['scorer'] == r.sha(Path(__file__)) and data['archive'] == r.sha(r.FREEZE)
            and data['fluid'] == r.sha(Path(fluid.__file__)), 'Stale scores')
    cells = [(x, attach(x)) for x in data['rows']]
    result = {}
    for label, limit in [('two', 2), ('full', np.inf)]:
        rows = [comparison(x, y, limit) for x, y in cells]
        other = [x for x in rows if x['case']['trace_row'] not in DISCOVERY]
        result[label] = dict(rows=rows, all=summary(rows), remaining=summary(other),
                             excluded=[x for x in rows if x not in other])
    r.write(OUT/'results.json', result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['rank', 'evaluate'])
    args = parser.parse_args()
    (rank if args.stage == 'rank' else evaluate)()
