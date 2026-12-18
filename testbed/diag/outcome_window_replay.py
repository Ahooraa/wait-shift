"""Matched, window-explicit replays for the outcome-supervised placement study."""
import argparse
import hashlib
import json
import signal
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import host1_outcome_labels as old
from testbed.diag.host1_joint_retention import check_layout

MANIFEST = ROOT / 'output/data-analysis/outcome-supervised-layout-v2/split-manifest.json'
OUT = ROOT / 'results/host-network/outcome-window-study'
DECISIONS = (1, 4, 8, 12)
EXPECTED_TIMES = (12., 192., 432., 672.)


def run_state(app, window, decision, output, reference=None):
    seed, level = window['seed'], window['demand']
    original_scenario, original_init = old.make_scenario, old.init_sim
    sims = []
    applied = []
    def scenario(a, s, l, **kw):
        if (a, s, l) != (app, seed, level):
            raise ValueError('Scenario differs from reservation')
        return original_scenario(a, s, l, trace_window=window)
    def init(a, s, l):
        sim, adj = original_init(a, s, l)
        sim.record_requests = True
        sims.append(sim)
        original_decide = adj.decide
        def checked_decide(s):
            value = original_decide(s)
            applied.append({'time': float(s.now), 'counts': s.cnt.sum(axis=1).tolist()})
            return value
        adj.decide = checked_decide
        return sim, adj
    signal.alarm(2700)
    with patch.object(old, 'make_scenario', scenario), patch.object(old, 'init_sim', init):
        bank = old.collect_bank(app, seed, level, decision_number=decision)
        bank['provenance']['split'] = window.get('split', 'engineering')
        expected = EXPECTED_TIMES[DECISIONS.index(decision)]
        if not np.isclose(bank['observation']['time'], expected):
            raise ValueError('Unexpected callback time')
        current, target = np.asarray(bank['current']), np.asarray(bank['target'])
        for cand in bank['candidates']:
            check_layout(np.asarray(cand['layout']), target, current,
                         sims[-1].sc.fw, sims[-1].sc.ecc)
        outputs = []
        for cand in bank['candidates']:
            applied.clear()
            started = time.process_time()
            result = old.simulate_candidate(app, seed, level, bank, cand)
            result['cpu_s'] = time.process_time() - started
            sim = sims[-1]
            chosen = [a for a in applied if np.isclose(a['time'], expected)]
            if len(chosen) != 1:
                raise ValueError('Missing applied layout at selected decision')
            result['applied_counts'] = chosen[0]['counts']
            ids = sorted(row[0] for row in sim.request_log)
            result['completed_ids_sha256'] = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
            result.pop('request_makespans_s', None)
            if not result['eligible_for_training']:
                raise ValueError('Incomplete cohort')
            outputs.append(result)
            print(f'{app} s{seed} t{expected:g} candidate {cand["id"]} complete', flush=True)
        if len({x['completed_ids_sha256'] for x in outputs}) != 1:
            raise ValueError('Completed request identities differ')
        if any(x['applied_counts'] != outputs[0]['applied_counts'] for x in outputs):
            raise ValueError('Candidate applied counts differ from native F7')
        if reference is not None:
            baseline = outputs[0]
            if baseline['metrics']['event_hash'] != reference['event_hash'] or baseline['completed_ids_sha256'] != reference['cohort_hash']:
                raise ValueError('F7 branch does not reproduce the native full run')
            for key, value in reference['metrics'].items():
                if baseline['metrics'].get(key) != value:
                    raise ValueError(f'Native reference differs: {key}')
        data = dict(schema=1, bank=bank, outcomes=outputs)
        output.parent.mkdir(parents=True, exist_ok=True)
        temp = output.with_suffix('.tmp')
        temp.write_text(json.dumps(data, allow_nan=False))
        temp.replace(output)
    signal.alarm(0)
    return data


def parity(app, window):
    seed, level = window['seed'], window['demand']
    original_scenario = old.make_scenario
    original_init = old.init_sim
    sims = []
    def scenario(a, s, l, **kw):
        return original_scenario(a, s, l, trace_window=window)
    def init(a, s, l):
        sim, adj = original_init(a, s, l)
        sim.record_requests = True
        sims.append(sim)
        return sim, adj
    with patch.object(old, 'make_scenario', scenario), patch.object(old, 'init_sim', init):
        sim, adj = old.init_sim(app, seed, level)
        native = sim.run()
        arrivals = old.digest_arrivals(sim)
        ids = sorted(row[0] for row in sim.request_log)
        bank = old.collect_bank(app, seed, level, decision_number=1)
        forced = old.simulate_candidate(app, seed, level, bank, bank['candidates'][0])
        forced_ids = sorted(row[0] for row in sims[-1].request_log)
    metrics = forced['metrics']
    for key in ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan', 'n_moved', 'cold_starts'):
        if native.get(key) != metrics.get(key):
            raise ValueError(f'Native F7 parity mismatch: {key}: {native.get(key)} != {metrics.get(key)}')
    if arrivals != bank['arrival_hash'] or ids != forced_ids or len(ids) != metrics['n_completed']:
        raise ValueError('Native arrival or cohort mismatch')
    keys = ('n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan', 'n_moved', 'cold_starts')
    return {'event_hash': native['event_hash'], 'arrival_hash': arrivals,
            'cohort_hash': hashlib.sha256(json.dumps(ids).encode()).hexdigest(),
            'metrics': {k: native[k] for k in keys}, 'completed': len(ids),
            'p99_s': native['p99_makespan'], 'candidates': len(bank['candidates'])}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--app', choices=old.APPS, default='660.map-reduce')
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--decision', type=int, choices=DECISIONS, default=1)
    p.add_argument('--parity-consumed', action='store_true')
    args = p.parse_args()
    if args.parity_consumed:
        if args.seed != 11001:
            raise ValueError('Only the registered consumed engineering seed is allowed')
        window = {'seed': 11001, 'demand': 'medium', 'trace_row': 128, 'trace_offset_min': 2007}
        print(json.dumps(parity(args.app, window), indent=2))
        return
    manifest = json.loads(MANIFEST.read_text())
    window = next(w for w in manifest['windows'] if w['seed'] == args.seed)
    if window['split'] == 'final_development_evaluation':
        raise ValueError('Evaluation split is closed until model freeze')
    output = OUT / window['split'] / f'{args.app}.s{args.seed}.d{args.decision}.json'
    run_state(args.app, window, args.decision, output)


if __name__ == '__main__':
    main()
