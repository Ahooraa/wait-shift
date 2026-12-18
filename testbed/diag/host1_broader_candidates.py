"""Count-preserving exchange candidates with an explicit reconfiguration budget."""
import argparse
import json
import signal
import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import host1_outcome_labels as labels
from testbed.diag.interval_observer import IntervalObserver, observe

OUT = ROOT / 'results/host-network/broader-candidates'
SOURCE = ROOT / 'results/host-network/f7-forecast-pilot'


def generate(bank):
    obs = bank['observation']
    target = np.asarray(bank['target'], dtype=int)
    weights = np.asarray([f[2] for f in obs['functions']])
    capacity = np.asarray(obs['capacity'])
    hosts = np.asarray(obs['node_to_machine'])
    queues = np.asarray(obs['queues'])
    rates = [(w['functions'][u], w['functions'][v], float(w['rate']) * float(size))
             for w in obs['workflows'] for u, v, size in w['edges']]
    def score(x, mode):
        if mode == 'queue':
            return float(np.sum(queues / np.maximum(x, 1)))
        total = 0.
        for f, g, rate in rates:
            p, q = x[:, f] / x[:, f].sum(), x[:, g] / x[:, g].sum()
            cost = np.where(hosts[:, None] == hosts[None, :], .06, 1.)
            np.fill_diagonal(cost, 0.)
            total += rate * np.sum(p[:, None] * q[None, :] * cost)
        return float(total)
    result = [{'id': 0, 'sources': ['f7'], 'layout': target.tolist()}]
    for mode in ('queue', 'locality'):
        x = target.copy()
        for _ in range(2):
            best = None
            for a in range(x.shape[0]):
                for b in range(a + 1, x.shape[0]):
                    for f in range(x.shape[1]):
                        for g in range(x.shape[1]):
                            if f == g or x[a, f] == 0 or x[b, g] == 0:
                                continue
                            y = x.copy(); y[a, f] -= 1; y[b, g] -= 1; y[a, g] += 1; y[b, f] += 1
                            if (y @ weights > capacity + 1e-9).any() or any(np.array_equal(y, z['layout']) for z in result):
                                continue
                            item = (score(y, mode), a, b, f, g)
                            if best is None or item < best[0]:
                                best = (item, y)
            if best is None:
                break
            x = best[1]
            if not any(np.array_equal(x, z['layout']) for z in result):
                result.append({'id': len(result), 'sources': [mode], 'layout': x.tolist()})
    return result


def main():
    p = argparse.ArgumentParser(); p.add_argument('--app', required=True); p.add_argument('--seed', type=int, required=True)
    a = p.parse_args(); signal.alarm(2700); OUT.mkdir(parents=True, exist_ok=True)
    old = json.loads((SOURCE / f'observable-{a.app}-s{a.seed}-medium-d2.json').read_text())
    bank = old['bank']; target = np.asarray(bank['target']); candidates = generate(bank)
    print(f'{a.app} {a.seed}: {len(bank["candidates"])} old, {len(candidates)} new layouts', flush=True)
    original_init = labels.init_sim
    outcomes = []
    for candidate in candidates:
        holder = {}
        def init(*args, **kwargs):
            sim, adj = original_init(*args, **kwargs)
            obs = IntervalObserver(sim, bank['observation']['time'], bank['observation']['time'] + 60.)
            holder['obs'] = obs
            run = sim.run
            def measured():
                with observe(obs): return run()
            sim.run = measured
            return sim, adj
        def check(x, proposed, current, weights, capacity):
            if not np.array_equal(x.sum(0), proposed.sum(0)) or (x @ weights > capacity + 1e-9).any() or (x < 0).any():
                raise ValueError('infeasible candidate')
            if int(np.maximum(x - proposed, 0).sum()) > 4:
                raise ValueError('exchange budget exceeded')
        with patch.object(labels, 'init_sim', init), patch.object(labels, 'check_layout', check):
            row = labels.simulate_candidate(a.app, a.seed, 'medium', bank, candidate)
        row['interval'] = holder['obs'].result()
        if not row['eligible_for_training']:
            raise ValueError('incomplete run')
        if candidate['id'] == 0 and row['metrics']['event_hash'] != old['outcomes'][0]['metrics']['event_hash']:
            raise ValueError('F7 control mismatch')
        outcomes.append(row)
        print(f'candidate {candidate["id"]} complete', flush=True)
    dest = OUT / f'{a.app}-s{a.seed}.json'
    dest.write_text(json.dumps({'bank': bank, 'candidates': candidates, 'outcomes': outcomes}, allow_nan=False))
    print('saved', dest, flush=True)


if __name__ == '__main__': main()
