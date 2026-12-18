"""F7 per-request critical-path and enqueue-capacity diagnosis."""
import argparse
import json
import math
import signal
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import init_sim, digest_arrivals

OUT = ROOT / 'results/host-network/f7-bottleneck'


def run(app, seed, level):
    signal.alarm(2700)
    sim, adj = init_sim(app, seed, level)
    rows, context = {}, []
    at0, done0, enqueue0 = Sim._at, Sim._ev_done, Sim._enqueue
    def row(r):
        return rows.setdefault(r.id, {'arrival': float(r.t_arr), 'states': {}, 'tasks': {}, 'enqueue': {}, 'completion': None})
    def at(s, t, kind, a=None, b=None, c=None):
        if s is sim and kind == 'state' and a is not None and s.in_window(a.t_arr):
            parents = a.wf.parents[b]
            parent = None if not parents else (context[-1][1] if context and context[-1][0] == a.id else None)
            if parents and parent not in parents:
                raise ValueError('unknown producer')
            xl = s.__dict__.get('_xl', [])
            if not xl: raise ValueError('missing transfer record')
            src, dst, mb = xl[-1]
            category = 'same_node' if src == dst else ('same_host' if s.net.hosts[src] == s.net.hosts[dst] else 'cross_host')
            row(a)['states'].setdefault(int(b), []).append({'parent': parent, 'send': float(s.now), 'arrival': float(t), 'category': category, 'mb': float(mb)})
        return at0(s, t, kind, a, b, c)
    def enqueue(s, run, k):
        if s is sim and s.in_window(run.req.t_arr) and run.t_first is None and s.cnt[run.f, k] > 0:
            options = []
            for node in range(s.N):
                if node == k or s.cnt[run.f, node] <= 0: continue
                idle = s._late_idle[node][run.f]
                if idle > len(s.queue[node][run.f]) and s.esc[node] - s.storage_used[node] >= run.total - 1e-9:
                    options.append(int(node))
            row(run.req)['enqueue'][int(run.task)] = {'node': int(k), 'idle_alternative': bool(options),
                'idle_global': int(sum(max(0, s._late_idle[n][run.f] - len(s.queue[n][run.f])) for n in range(s.N)))}
        return enqueue0(s, run, k)
    def done(s, ins, token, c):
        run = ins.run
        if s is not sim or run is None or ins.token != token: return done0(s, ins, token, c)
        r, task = run.req, int(run.task)
        if s.in_window(r.t_arr):
            rec = row(r)
            rec['tasks'][task] = {'start': float(run.t_start), 'end': float(s.now), 'first_enqueue': float(run.t_first), 'moves': int(run.n_moves), 'function': int(run.f)}
            if r.left == 1: rec['completion'] = float(s.now)
        context.append((r.id, task))
        try: return done0(s, ins, token, c)
        finally: context.pop()
    with patch.object(Sim, '_at', at), patch.object(Sim, '_ev_done', done), patch.object(Sim, '_enqueue', enqueue):
        result = sim.run()
    sim.check_invariants()
    if result['n_unfinished'] or result['n_completed'] != result['n_arrived']:
        raise ValueError('incomplete requests')
    output = []
    for rid, r in rows.items():
        if r['completion'] is None: continue
        task = max(r['tasks'], key=lambda t: r['tasks'][t]['end'])
        comps = {'pre_root': 0., 'transfer': 0., 'wait': 0., 'execution': 0.}
        categories = {'same_node': 0., 'same_host': 0., 'cross_host': 0.}
        path = []
        while True:
            info = r['tasks'][task]
            last = max(r['states'][task], key=lambda x: x['arrival'])
            if last['arrival'] > info['start'] + 1e-7: raise ValueError('input after execution')
            transfer = last['arrival'] - last['send']
            comps['transfer'] += transfer; categories[last['category']] += transfer
            comps['wait'] += info['start'] - last['arrival']; comps['execution'] += info['end'] - info['start']
            en = r['enqueue'].get(task, {})
            path.append({'task': task, 'function': info['function'], 'wait': info['start'] - last['arrival'], **en})
            if last['parent'] is None:
                comps['pre_root'] += last['send'] - r['arrival']; break
            if abs(r['tasks'][last['parent']]['end'] - last['send']) > 1e-7: raise ValueError('producer time mismatch')
            task = last['parent']
        makespan = r['completion'] - r['arrival']
        if abs(sum(comps.values()) - makespan) > 1e-6: raise ValueError('critical path mismatch')
        output.append({'id': rid, 'makespan': makespan, 'components': comps, 'transfer_categories': categories, 'path': path})
    if len(output) != result['n_completed']: raise ValueError('request count mismatch')
    def summary(records):
        n = len(records)
        return {'n': n, 'makespan_mean': float(np.mean([r['makespan'] for r in records])),
            'components_mean': {k: float(np.mean([r['components'][k] for r in records])) for k in ('pre_root', 'transfer', 'wait', 'execution')},
            'transfer_mean': {k: float(np.mean([r['transfer_categories'][k] for r in records])) for k in ('same_node', 'same_host', 'cross_host')},
            'wait_with_idle_alternative_s_mean': float(np.mean([sum(t['wait'] for t in r['path'] if t.get('idle_alternative')) for r in records])),
            'wait_no_global_idle_s_mean': float(np.mean([sum(t['wait'] for t in r['path'] if t.get('idle_global') == 0) for r in records]))}
    slow = sorted(output, key=lambda r: (-r['makespan'], r['id']))[:max(1, math.ceil(.01 * len(output)))]
    data = {'app': app, 'seed': seed, 'level': level, 'arrival_hash': digest_arrivals(sim),
            'trace_row': sim.sc.meta['trace_row'], 'trace_offset': sim.sc.meta['trace_offset_min'],
            'rho_effective': sim.sc.meta['rho_effective'], 'rho_peak': sim.sc.meta['rho_peak'],
            'metrics': {k: result[k] for k in ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p99_makespan')},
            'all': summary(output), 'slowest_1pct': summary(slow), 'requests': output}
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f'{app}-s{seed}-{level}.json'
    if dest.exists(): raise ValueError('refuse overwrite')
    dest.write_text(json.dumps(data, allow_nan=False)); print('saved', dest, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--app', required=True); p.add_argument('--seed', type=int, required=True); p.add_argument('--level', required=True)
    a = p.parse_args(); run(a.app, a.seed, a.level)
