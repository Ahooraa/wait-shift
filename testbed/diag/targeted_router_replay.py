"""Training-only zero-head parity and targeted MapReduce counterfactuals."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.projected_router import CompletionTimeRouter, GraphSetBoundedCorrectionScorer
from dfps.graph_set_router import HierarchicalGraphSetCorrectionRanker, graph_inputs
from testbed.diag import mapreduce_route_opportunity as replay
from testbed.diag.bounded_router_training import build_sim

OUT = ROOT / 'results/host-network/completion-time-router-v2/training/targeted-router-replay'


class ZeroScorer(GraphSetBoundedCorrectionScorer):
    def __init__(self, scenario):
        torch.set_num_threads(1)
        torch.manual_seed(1307)
        self.model = HierarchicalGraphSetCorrectionRanker().eval()
        torch.nn.init.zeros_(self.model.output[-1].weight)
        torch.nn.init.zeros_(self.model.output[-1].bias)
        functions, edges = graph_inputs(scenario)
        with torch.inference_mode():
            self.encoded = self.model.encode_functions(functions, edges)
        import numpy as np
        self.candidate_mean = np.zeros(20, dtype=np.float32)
        self.candidate_std = np.ones(20, dtype=np.float32)
        self.bound_s = 1.0
        self.calls = 0
        self.inference_ms = []
        self.last_scoring = None


def collect(seed):
    sc, sampler, initial, _ = replay.scenario_for(replay.APP, seed)
    sim = build_sim(sc, initial, seed, sampler)
    counts, selected = Counter(), {}

    def observe(row):
        if not 60 <= row['time_s'] < 960 or row['kind'] != 'late_bind':
            return
        candidates = row['candidates']
        counts['all_late_binding'] += 1
        if len(candidates) < 2:
            return
        counts['multiple_destinations'] += 1
        first, second = candidates[:2]
        wait = first['projected_wait_s']
        gap = second['projected_finish_s'] - first['projected_finish_s']
        incoming = first['inflight_before_input_ready'] != second['inflight_before_input_ready']
        locality = abs(first['transfer_s'] - second['transfer_s']) >= 1e-6
        categories = []
        if wait >= 0.05:
            categories.append('congested')
        if gap <= 0.05 and (incoming or locality):
            categories.append('near_tie')
        if wait <= 1e-9:
            categories.append('immediate')
        for category in categories:
            counts[category] += 1
            if category in selected or any(x['request'] == row['request'] for x in selected.values()):
                continue
            state = {k: row[k] for k in ('kind', 'request', 'task', 'time_s',
                     'event_prefix_sha256', 'candidate_nodes', 'completion_node')}
            state.update(seed=seed, category=category, candidates=candidates,
                         half=category,
                         state_id=f'{seed}.{category}.r{row["request"]}.t{row["task"]}')
            selected[category] = state

    router = CompletionTimeRouter(on_decision=observe)
    sim.dispatcher, sim.router_policy = router.roots, router
    raw = sim.run()
    sim.check_invariants()
    expected = json.loads((replay.STAGE1 / f'{replay.APP}.s{seed}.completion-time.json').read_text())
    if raw['event_hash'] != replay.event_hash_of(expected):
        raise RuntimeError('state selection replay differs from reference')
    return {'seed': seed, 'counts': dict(counts), 'states': list(selected.values()),
            'event_hash': raw['event_hash']}


def parity(seed):
    sc, sampler, initial, _ = replay.scenario_for(replay.APP, seed)
    sim = build_sim(sc, initial, seed, sampler)
    scorer = ZeroScorer(sc)
    decisions = Counter()
    def observe(row):
        decisions['total'] += 1
        decisions['different'] += row['chosen_node'] != row['completion_node']
    router = CompletionTimeRouter(learned_scorer=scorer, on_decision=observe)
    sim.dispatcher, sim.router_policy = router.roots, router
    raw = sim.run()
    sim.check_invariants()
    reference = json.loads((replay.STAGE1 / f'{replay.APP}.s{seed}.completion-time.json').read_text())
    keys = ('avg_makespan', 'p50_makespan', 'p99_makespan', 'n_arrived', 'n_completed', 'n_unfinished', 'event_hash')
    equal = {key: raw.get(key) == reference['metrics'].get(key) for key in keys}
    result = {'seed': seed, 'decisions': dict(decisions), 'metric_equal': equal,
              'complete': raw['n_arrived'] == raw['n_completed'] and not raw['n_unfinished'],
              'scorer_calls': scorer.calls,
              'inference_ms_mean': sum(scorer.inference_ms) / len(scorer.inference_ms) if scorer.inference_ms else 0.0}
    if decisions['different'] or not all(equal.values()) or not result['complete']:
        raise RuntimeError(f'zero-head parity failed: {result}')
    return result


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    mode, seed_text = sys.argv[1:]
    seed = int(seed_text)
    if seed not in replay.SEEDS:
        raise ValueError('only registered training seeds are allowed')
    if mode == 'collect':
        result = collect(seed)
    elif mode == 'parity':
        result = parity(seed)
    elif mode == 'replay':
        data = json.loads((OUT / f'collect.s{seed}.json').read_text())
        result = []
        for state in data['states']:
            state.setdefault('half', state['category'])
            control = replay.run_cell(seed, [state])
            candidates = state['candidates'][1:3]
            for candidate in candidates:
                node = int(candidate['node'])
                alternative = replay.run_cell(seed, [state], force_state=state, force_node=node)
                result.append({'state': state, 'node': node,
                               'control': control['state_results'][state['state_id']],
                               'alternative': alternative['state_results'][state['state_id']]})
                replay.atomic(OUT / f'partial.s{seed}.json', result)
    else:
        raise ValueError(mode)
    replay.atomic(OUT / f'{mode}.s{seed}.json', result)
    print(json.dumps({'mode': mode, 'seed': seed, 'status': 'finished'}), flush=True)


if __name__ == '__main__':
    main()
