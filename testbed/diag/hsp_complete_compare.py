"""Matched online-sizing comparison of F7, greedy and graph/set placement."""
import argparse
import hashlib
import json
import signal
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CompleteLayoutScores
from dfps.o3s import sizing_counts
from dfps.sim import Sim
from testbed.diag.host1_independent_layout import greedy_layout
from testbed.diag.host1_outcome_labels import init_sim, digest_arrivals
from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

OUT = ROOT / 'results/host-network/complete-layout-evaluation'
CHECKPOINT = ROOT / 'results/host-network/complete-layout-training/model.pt'


def fill_leftover(sim, proposed, counts):
    """Apply one deterministic capacity-fill rule to any feasible proposal."""
    allocation = np.asarray(proposed, dtype=int).copy()
    free = sim.sc.ecc - allocation @ sim.sc.fw
    while True:
        eligible = np.flatnonzero(sim.sc.fw <= free.max() + 1e-9)
        if not len(eligible):
            return allocation
        shortfall = (counts - allocation.sum(axis=0)) / np.maximum(counts, 1)
        f = min(map(int, eligible), key=lambda i: (-shortfall[i], -sim.sc.fw[i], i))
        nodes = np.flatnonzero(free >= sim.sc.fw[f] - 1e-9)
        node = int(nodes[np.argmax(free[nodes])])
        allocation[node, f] += 1
        free[node] -= sim.sc.fw[f]


def run(app, seed, arm, matched_counts=False, online_fill=False, unified_fill=False,
        packing_repair=False, reconcile_counts=False, sim_init=None,
        allow_incomplete=False, stable_allocator=False,
        cache_reconciliation_matrix=False, milp_free_reconcile=False):
    signal.alarm(2700)
    torch.set_num_threads(1)
    sim, adj = (sim_init or init_sim)(app, seed, 'medium')
    initial_layout_hash = hashlib.sha256(np.asarray(sim.cnt.T, dtype=np.int64).tobytes()).hexdigest()
    if unified_fill:
        if arm != 'f7' or not online_fill:
            raise ValueError('unified fill is the F7 common-fill control')
        original_place_kwargs = adj.place_kwargs
        def place_without_internal_fill(s):
            kwargs = original_place_kwargs(s)
            if kwargs and kwargs.get('qaware'):
                kwargs['fill_leftover'] = False
            return kwargs
        adj.place_kwargs = place_without_internal_fill
    decisions, applied = [], []
    schedule = (json.loads((OUT / f'{app}-s{seed}-f7.json').read_text())['applied']
                if matched_counts else None)
    def counts_at(s):
        index = len(decisions)
        if index >= len(schedule) or abs(s.now - schedule[index]['time']) > 1e-8:
            raise ValueError('Recorded count schedule mismatch')
        return schedule[index]['counts']
    model = None
    topology_prepare_s = 0.0
    reconciliation_prepare_s = 0.0
    if arm in ('graph_set', 'graph_set_plain', 'graph_set_stable',
               'graph_set_stable_bounded', 'graph_set_stable_observable',
               'graph_set_stable_fallback', 'graph_set_stable_joint',
               'graph_set_stable_exchange_model', 'graph_set_stable_exchange_heuristic',
               'graph_set_stable_exchange_model_sparsepair',
               'graph_set_stable_exchange_model_sparsegraph',
               'graph_set_stable_exchange_model_sparseboth'):
        stable_allocator = stable_allocator or arm.startswith('graph_set_stable_')
        model = CompleteLayoutScores()
        model.load_state_dict(torch.load(CHECKPOINT, map_location='cpu', weights_only=True)['model'])
        model = CompleteLayoutAllocator(model, retain_locality=online_fill and (arm == 'graph_set' or arm.startswith('graph_set_stable')),
                                       max_repair_moves=2 if packing_repair else 0,
                                       repair_state_budget=500,
                                       reconcile_counts=reconcile_counts or stable_allocator,
                                       deterministic_reconcile=stable_allocator,
                                       milp_free_reconcile=milp_free_reconcile,
                                       stable_queue=stable_allocator,
                                       global_repair_budget=stable_allocator or arm.startswith('graph_set_stable_'),
                                       improve_fallback=arm.endswith('_fallback'),
                                       joint_objective=arm.endswith('_joint'),
                                       exchange_rank=('transformer' if arm.endswith('_exchange_model') else
                                                      'transformer' if '_exchange_model_' in arm else
                                                      'heuristic' if arm.endswith('_exchange_heuristic') else None),
                                       sparse_graph_k=(4 if arm.endswith(('_sparsegraph', '_sparseboth')) else None),
                                       exchange_topk=(4 if arm.endswith(('_sparsepair', '_sparseboth')) else None))
        if arm.startswith('graph_set_stable_'):
            model.stable_queue = True
        if schedule is not None: model.count_provider = counts_at
        topology_prepare_s = model.prepare_topology(sim)
        if cache_reconciliation_matrix and not milp_free_reconcile:
            reconciliation_prepare_s = model.prepare_reconciliation(sim)
    def allocate(s):
        start = time.perf_counter()
        fallback = False
        if model is not None:
            result = model(s)
            allocator_detail = dict(model.decisions[-1])
            fallback = allocator_detail['fallback']
            requested = allocator_detail['requested']
            fill_counts = allocator_detail.get('feasible_counts', requested)
        else:
            allocator_detail = {}
            _, rates = s.adjuster.forecast(s)
            rates_f = np.zeros(s.F)
            for workflow, rate in zip(s.sc.workflows, rates):
                for f in workflow.ft: rates_f[f] += rate
            requested = (np.asarray(counts_at(s)) if schedule is not None else
                         sizing_counts(s.sc, rates_f * s.exec_time, s.adjuster.util_cap,
                                       bool(s.adjuster.churn.get('elastic'))))
            try:
                result, _ = greedy_layout(s, requested)
            except ValueError:
                result = s.cnt.T.copy()
                fallback = True
            fill_counts = requested
        if online_fill:
            result = fill_leftover(s, result, np.asarray(fill_counts))
        decisions.append({'time': float(s.now), 'elapsed_s': time.perf_counter() - start,
                          'requested': np.asarray(requested).tolist(),
                          'feasible_counts': np.asarray(fill_counts).tolist(), 'fallback': fallback,
                          'allocator_detail': allocator_detail,
                          'proposed': result.tolist()})
        return result
    if arm != 'f7':
        adj.standalone_allocator = allocate
    elif online_fill:
        def f7_fill(s, target):
            _, rates = s.adjuster.forecast(s)
            rates_f = np.zeros(s.F)
            for workflow, rate in zip(s.sc.workflows, rates):
                for f in workflow.ft: rates_f[f] += rate
            counts = sizing_counts(s.sc, rates_f * s.exec_time, s.adjuster.util_cap,
                                   bool(s.adjuster.churn.get('elastic')))
            return fill_leftover(s, target, counts)
        adj.placement_policy = f7_fill
    original_adjust = Sim._ev_adjust
    def adjust(s, *args):
        before = len(s.adjuster.log)
        result = original_adjust(s, *args)
        if len(s.adjuster.log) > before:
            applied.append({'time': float(s.now), 'counts': s.cnt.sum(axis=1).tolist(),
                            'layout': s.cnt.T.tolist(), 'n_applied': int(s.adjuster.log[-1]['n_applied'])})
        return result
    with patch.object(Sim, '_ev_adjust', adjust): result = sim.run()
    sim.check_invariants()
    if not allow_incomplete and (result['n_unfinished'] or result['n_arrived'] != result['n_completed']):
        raise ValueError('Incomplete measured requests')
    if arm != 'f7' and len(decisions) != len(applied): raise ValueError('Decision count mismatch')
    keys = ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan',
            'p99_makespan', 'cold_starts', 'n_moved', 'resources')
    return {'app': app, 'seed': seed, 'arm': arm, 'arrival_hash': digest_arrivals(sim),
            'initial_layout_sha256': initial_layout_hash,
            'topology_prepare_s': topology_prepare_s,
            'reconciliation_prepare_s': reconciliation_prepare_s,
            'scenario': {k: sim.sc.meta.get(k) for k in ('capacity_model', 'rho', 'rho_effective',
                         'rho_peak', 'peak_tasks_per_s', 'ne', 'duration_s', 'network_model',
                         'trace_row', 'trace_offset_min', 'peak_scale')},
            'p99_is_lower_bound': bool(result['n_unfinished']),
            'checkpoint_sha256': hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest(),
            'metrics': {k: result[k] for k in keys}, 'decisions': decisions, 'applied': applied,
            'greedy_stats': sim.__dict__.get('_greedy_layout_stats', {})}


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--app', required=True); p.add_argument('--seed', type=int, required=True)
    p.add_argument('--arm', choices=('f7', 'greedy', 'graph_set', 'graph_set_plain',
                                     'graph_set_stable', 'graph_set_stable_bounded',
                                     'graph_set_stable_observable', 'graph_set_stable_fallback',
                                     'graph_set_stable_joint'), required=True)
    p.add_argument('--matched-counts', action='store_true')
    p.add_argument('--online-fill', action='store_true')
    p.add_argument('--unified-fill', action='store_true')
    p.add_argument('--packing-repair', action='store_true')
    p.add_argument('--reconcile-counts', action='store_true')
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    suffix = ('-reconciled-repair-online-fill' if a.reconcile_counts and a.packing_repair and a.online_fill else
              '-reconciled-online-fill' if a.reconcile_counts and a.online_fill else
              '-repairx-online-fill' if a.packing_repair and a.online_fill else
              '-repair' if a.packing_repair else
              '-unified-fill' if a.unified_fill else
              '-matched' if a.matched_counts else '-online-fill' if a.online_fill else '')
    path = OUT / f'{a.app}-s{a.seed}-{a.arm}{suffix}.json'
    if path.exists(): raise ValueError('refusing to overwrite')
    data = run(a.app, a.seed, a.arm, matched_counts=a.matched_counts, online_fill=a.online_fill,
               unified_fill=a.unified_fill, packing_repair=a.packing_repair,
               reconcile_counts=a.reconcile_counts)
    path.write_text(json.dumps(data, allow_nan=False))
    print('saved', path, flush=True)
