"""Independent complete-layout heuristic with an F7 count-schedule control."""
import argparse
import json
import signal
import sys
import time
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.host1_outcome_labels import init_sim, digest_arrivals

OUT = ROOT / 'results/host-network/independent-layout'


def greedy_layout(sim, counts):
    """Construct a feasible layout greedily; use the exact solver if packing fails."""
    started = time.perf_counter()
    nodes, functions = sim.N, sim.F
    current = sim.cnt.T.copy()
    past = sim.adjuster.past_arrivals(sim)
    origin = np.bincount([int(a[2]) for a in past], minlength=nodes).astype(float)
    origin = (origin + 1.) / (origin.sum() + nodes)
    queues = np.array([[len(q) for q in row] for row in sim.queue], dtype=float)
    affinity = sim.net.h.T @ origin
    demand = sim.sc.ecc[:, None] * (1. + queues)
    desired = demand / demand.sum(axis=0) * counts[None, :]
    x = np.zeros((nodes, functions), dtype=int)
    remaining = np.asarray(sim.sc.ecc, dtype=float).copy()
    stats = sim.__dict__.setdefault('_greedy_layout_stats', {'calls': 0, 'fallbacks': 0})
    stats['calls'] += 1
    for f in sorted(range(functions), key=lambda i: (-sim.sc.fw[i], i)):
        for _ in range(int(counts[f])):
            feasible = np.flatnonzero(remaining >= sim.sc.fw[f] - 1e-9)
            if not len(feasible):
                stats['fallbacks'] += 1
                result, _ = layout(sim, counts)
                return result, time.perf_counter() - started
            old = x[feasible, f]
            marginal = (np.abs(old + 1 - desired[feasible, f]) - np.abs(old - desired[feasible, f])
                        + .05 * (np.abs(old + 1 - current[feasible, f]) - np.abs(old - current[feasible, f]))
                        + .02 * affinity[feasible])
            k = int(feasible[np.argmin(marginal)])
            x[k, f] += 1
            remaining[k] -= sim.sc.fw[f]
    if not np.array_equal(x.sum(axis=0), counts) or (x @ sim.sc.fw > sim.sc.ecc + 1e-8).any():
        raise ValueError('invalid greedy layout')
    return x, time.perf_counter() - started


def layout(sim, counts):
    """Allocate all replicas without reading F7's target allocation."""
    total_start = time.perf_counter()
    nodes, functions = sim.N, sim.F
    width, current = nodes * functions, sim.cnt.T.copy()
    past = sim.adjuster.past_arrivals(sim)
    origin = np.bincount([int(a[2]) for a in past], minlength=nodes).astype(float)
    origin = (origin + 1.) / (origin.sum() + nodes)
    queues = np.array([[len(q) for q in row] for row in sim.queue], dtype=float)
    affinity = sim.net.h.T @ origin
    cache = sim.__dict__.setdefault('_independent_layout_cache', {})
    stats = sim.__dict__.setdefault('_independent_layout_cache_stats', {'hits': 0, 'misses': 0})
    key = (np.asarray(counts).tobytes(), current.tobytes(), queues.tobytes(), affinity.tobytes(),
           np.asarray(sim.sc.fw).tobytes(), np.asarray(sim.sc.ecc).tobytes())
    if key in cache:
        stats['hits'] += 1
        return cache[key].copy(), time.perf_counter() - total_start
    stats['misses'] += 1
    desired = np.empty((nodes, functions))
    for f in range(functions):
        # Distribute a function's replicas according to node capacity and
        # observed queued work; use one pseudo-count to avoid zero demand.
        demand = sim.sc.ecc * (1. + queues[:, f])
        desired[:, f] = counts[f] * demand / demand.sum()
    rows, low, high = [], [], []
    def add(row, lo, hi): rows.append(row); low.append(lo); high.append(hi)
    for f in range(functions):
        r = np.zeros(3 * width); r[np.arange(nodes) * functions + f] = 1; add(r, counts[f], counts[f])
    for k in range(nodes):
        r = np.zeros(3 * width); r[k * functions:(k + 1) * functions] = sim.sc.fw; add(r, -np.inf, sim.sc.ecc[k])
    for i in range(width):
        for j, target in ((width + i, desired.ravel()[i]), (2 * width + i, current.ravel()[i])):
            r = np.zeros(3 * width); r[i] = 1; r[j] = -1; add(r, -np.inf, target)
            r = np.zeros(3 * width); r[i] = -1; r[j] = -1; add(r, -np.inf, -target)
    objective = np.r_[np.repeat(affinity, functions) * .02, np.ones(width), np.full(width, .05)]
    upper = np.r_[np.tile(counts, nodes), np.full(2 * width, counts.sum() + 1.)]
    result = milp(objective, integrality=np.r_[np.ones(width), np.zeros(2 * width)],
                  bounds=Bounds(np.zeros(3 * width), upper),
                  constraints=LinearConstraint(np.asarray(rows), low, high), options={'time_limit': 10.})
    if result.status != 0 or result.x is None: raise ValueError(f'allocator failed: {result.message}')
    x = np.rint(result.x[:width]).astype(int).reshape(nodes, functions)
    if (x < 0).any() or not np.array_equal(x.sum(0), counts) or (x @ sim.sc.fw > sim.sc.ecc + 1e-8).any():
        raise ValueError('invalid independent layout')
    cache[key] = x.copy()
    return x, time.perf_counter() - total_start


def run(app, seed):
    signal.alarm(2700)
    baseline, adj = init_sim(app, seed, 'medium')
    schedule = []
    def record(s, current, target, *unused):
        schedule.append({'time': float(s.now), 'counts': target.sum(0).tolist()})
    adj.placement_recorder = record
    ref = baseline.run(); baseline.check_invariants()
    reference_hash = digest_arrivals(baseline)
    if ref['n_unfinished'] or ref['n_arrived'] != ref['n_completed']: raise ValueError('incomplete F7')
    sim, adj2 = init_sim(app, seed, 'medium')
    index, decisions = 0, []
    def policy(s, unused_target):
        nonlocal index
        if index >= len(schedule) or abs(s.now - schedule[index]['time']) > 1e-8: raise ValueError('schedule mismatch')
        counts = np.asarray(schedule[index]['counts'], dtype=int); index += 1
        x, elapsed = layout(s, counts)
        decisions.append({'time': float(s.now), 'counts': counts.tolist(), 'solver_s': elapsed,
                          'added': int(np.maximum(x - s.cnt.T, 0).sum()), 'removed': int(np.maximum(s.cnt.T - x, 0).sum())})
        return x
    adj2.placement_policy = policy
    res = sim.run(); sim.check_invariants()
    if index != len(schedule) or digest_arrivals(sim) != reference_hash or res['n_unfinished'] or res['n_arrived'] != res['n_completed']:
        raise ValueError('incomplete or mismatched run')
    keys = ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan', 'cold_starts', 'n_moved', 'resources')
    return {'app': app, 'seed': seed, 'arrival_hash': reference_hash, 'schedule': schedule,
            'f7': {k: ref[k] for k in keys}, 'independent': {k: res[k] for k in keys}, 'decisions': decisions,
            'trace_row': sim.sc.meta['trace_row'], 'trace_offset': sim.sc.meta['trace_offset_min']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--app', required=True); parser.add_argument('--seed', type=int, required=True); args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True); path = OUT / f'{args.app}-s{args.seed}.json'
    if path.exists(): raise SystemExit('refusing to overwrite')
    data = run(args.app, args.seed); path.write_text(json.dumps(data, allow_nan=False)); print('saved', path, flush=True)
