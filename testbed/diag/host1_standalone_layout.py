"""Compare F7 and a standalone allocator using recorded applied F7 counts."""
import argparse
import json
import signal
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import init_sim, digest_arrivals
from testbed.diag.host1_independent_layout import layout, greedy_layout

OUT = ROOT / 'results/host-network/standalone-layout'
REFERENCE = ROOT / 'results/host-network/independent-layout'


def run(app, seed, use_greedy=False):
    signal.alarm(2700)
    snapshots = []
    original = Sim._ev_adjust
    active = [None]
    def adjust(s, *args):
        if s is not active[0]: return original(s, *args)
        before = len(s.adjuster.log)
        result = original(s, *args)
        if len(s.adjuster.log) > before:
            snapshots.append({'time': float(s.now), 'layout': s.cnt.T.tolist(),
                              'n_applied': int(s.adjuster.log[-1]['n_applied'])})
        return result
    with patch.object(Sim, '_ev_adjust', adjust):
        base, adj = init_sim(app, seed, 'medium'); active[0] = base
        ref = base.run(); base.check_invariants(); schedule = snapshots.copy(); snapshots.clear()
        stored = json.loads((REFERENCE / f'{app}-s{seed}.json').read_text())
        if ref['event_hash'] != stored['f7']['event_hash'] or digest_arrivals(base) != stored['arrival_hash']:
            raise ValueError('saved F7 control mismatch')
        sim, adj = init_sim(app, seed, 'medium'); active[0] = sim
        decisions = []
        def allocate(s):
            i = len(decisions)
            if i >= len(schedule) or abs(s.now - schedule[i]['time']) > 1e-8: raise ValueError('decision time mismatch')
            counts = np.asarray(schedule[i]['layout'], dtype=int).sum(axis=0)
            x, elapsed = (greedy_layout if use_greedy else layout)(s, counts)
            decisions.append({'time': float(s.now), 'requested': x.tolist(), 'counts': counts.tolist(), 'solver_s': elapsed})
            return x
        adj.standalone_allocator = allocate
        res = sim.run(); sim.check_invariants()
    if len(schedule) != len(decisions) or len(snapshots) != len(schedule) or digest_arrivals(sim) != digest_arrivals(base):
        raise ValueError('schedule or arrival mismatch')
    for item, actual in zip(decisions, snapshots):
        mat = np.asarray(actual['layout'])
        if not np.array_equal(mat.sum(axis=0), item['counts']) or (mat @ sim.sc.fw > sim.sc.ecc + 1e-9).any():
            raise ValueError('applied counts or capacity mismatch')
        item['actual'] = actual['layout']; item['n_applied'] = actual['n_applied']
        item['requested_equals_actual'] = np.array_equal(mat, item['requested'])
    if any(x['n_unfinished'] or x['n_arrived'] != x['n_completed'] for x in (ref, res)):
        raise ValueError('incomplete run')
    keys = ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan', 'cold_starts', 'n_moved', 'resources')
    return {'app': app, 'seed': seed, 'arrival_hash': digest_arrivals(base), 'f7': {k: ref[k] for k in keys},
            'standalone': {k: res[k] for k in keys}, 'f7_applied': schedule, 'decisions': decisions,
            'cache_stats': sim.__dict__.get('_independent_layout_cache_stats', {}),
            'greedy_stats': sim.__dict__.get('_greedy_layout_stats', {})}


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--app', required=True); p.add_argument('--seed', type=int, required=True); p.add_argument('--verify-cache', action='store_true'); p.add_argument('--greedy', action='store_true'); a = p.parse_args()
    output = OUT / 'greedy' if a.greedy else OUT / 'cache-check' if a.verify_cache else OUT
    output.mkdir(parents=True, exist_ok=True); path = output / f'{a.app}-s{a.seed}.json'
    if path.exists(): raise SystemExit('refusing overwrite')
    result = run(a.app, a.seed, use_greedy=a.greedy)
    if a.verify_cache:
        previous = json.loads((OUT / f'{a.app}-s{a.seed}.json').read_text())
        if result['arrival_hash'] != previous['arrival_hash'] or result['standalone'] != previous['standalone']:
            raise ValueError('cache changed simulation outcome')
        for old, new in zip(previous['decisions'], result['decisions'], strict=True):
            if any(old[k] != new[k] for k in ('time', 'requested', 'actual', 'counts', 'n_applied')):
                raise ValueError('cache changed a decision')
    path.write_text(json.dumps(result, allow_nan=False)); print('saved', path, flush=True)
