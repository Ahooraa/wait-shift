"""Small paired replay study of equal-size, function-specific exchanges."""
import argparse
import hashlib
import itertools
import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

import numpy as np

from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_near_boundary as near
from testbed.diag import placement_search_probe as search
from testbed.diag.mover_history import MoverHistory

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'results/host-network/outcome-window-study'
SOURCE = BASE / 'mover-history-study-v1'
OUT = BASE / 'matched-exchanges-v1'
FILES = ('testbed/diag/matched_exchange_study.py', 'testbed/diag/host1_outcome_labels.py',
         'testbed/diag/placement_near_boundary.py', 'testbed/diag/placement_search_probe.py',
         'testbed/diag/mover_history.py', 'dfps/sim.py', 'dfps/o3s.py', 'dfps/block_sa_value.py')


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, data):
    near.atomic_json(path, data)


def features(obs, layout):
    base = np.asarray(obs['target_layout'], float)
    q = np.asarray(obs['queues'], float)
    fn = np.asarray(obs['functions'], float)
    busy = np.zeros_like(base)
    idle = np.zeros_like(base)
    for n, items in enumerate(obs['containers']):
        for f, state, *_ in items:
            busy[n, f] += state == 2
            idle[n, f] += state == 0
    removed = np.maximum(base - layout, 0)
    added = np.maximum(layout - base, 0)
    moves = np.zeros_like(base)
    hist = obs.get('mover_history', {})
    for m in hist.get('moves', []):
        assert obs['time'] - hist['horizon_s'] <= m['time'] <= obs['time']
        moves[m['destination'], m['function']] += 1
    work = q * fn[:, 0]
    return dict(busy_removed=float(np.maximum(removed-idle, 0).sum()),
                queued_donor=float((removed * work / np.maximum(base, 1)).sum()),
                recent_donor=float((removed * moves / np.maximum(base, 1)).sum()),
                queue_pressure=float((work / np.maximum(layout, 1)).sum()),
                added_queue=float((added * work / np.maximum(base, 1)).sum()))


def generate(bank, seed):
    base = np.asarray(bank['target'], int)
    cur = np.asarray(bank['current'], int)
    weights = np.asarray(bank['provenance']['weights'], float)
    cap = np.asarray(bank['observation']['capacity'], float)
    swaps = []
    for i, j in itertools.combinations(range(len(base)), 2):
        for f in np.flatnonzero(base[i]):
            for g in np.flatnonzero(base[j]):
                if f == g:
                    continue
                x = base.copy()
                x[i, f] -= 1
                x[j, g] -= 1
                x[i, g] += 1
                x[j, f] += 1
                if np.all(x @ weights <= cap + 1e-8):
                    swaps.append((i, j, int(f), int(g)))
    rng = np.random.default_rng(20261217 + seed)
    pool = {}
    seen = set()
    for _ in range(12000):
        if len(swaps) < 2:
            break
        a, b = [swaps[int(k)] for k in rng.integers(len(swaps), size=2)]
        if len({a[0], a[1], b[0], b[1]}) != 4:
            continue
        x = base.copy()
        for i, j, f, g in (a, b):
            x[i, f] -= 1
            x[j, g] -= 1
            x[i, g] += 1
            x[j, f] += 1
        key = x.tobytes()
        if key in seen:
            continue
        seen.add(key)
        search.validate_candidate(x, base, cur, weights, cap)
        assert np.abs(x-base).sum() == 8
        size = int(np.abs(x-cur).sum())
        pool.setdefault(size, []).append((x, [a, b]))
    viable = [k for k, v in pool.items() if len(v) >= 3]
    if not viable:
        return None
    size = min(viable, key=lambda k: (abs(k-int(np.abs(base-cur).sum())), k))
    choices = pool[size]
    # Spread the decision-time exposure values, with deterministic tie breaking.
    choices.sort(key=lambda t: (tuple(features(bank['observation'], t[0])[k]
                                      for k in ('busy_removed', 'queued_donor', 'recent_donor')),
                               t[0].tobytes()))
    positions = [0, (len(choices)-1)//2, len(choices)-1]
    return dict(current_change=size, f7_current_change=int(np.abs(base-cur).sum()),
                feasible_pool=len(choices),
                candidates=[dict(layout=choices[i][0].tolist(), swaps=choices[i][1],
                                 features=features(bank['observation'], choices[i][0]))
                            for i in positions])


def reserve():
    path = OUT / 'registration.json'
    if path.exists():
        raise ValueError('Registration already exists')
    source = read(SOURCE / 'registration.json')
    windows = []
    for demand in ('low', 'medium', 'high'):
        group = sorted((w for w in source['windows'] if w['demand'] == demand),
                       key=lambda w: w['seed'])
        windows.extend(group[:2])
    if len(windows) != 6 or len({w['row'] for w in windows}) != 6:
        raise ValueError('Expected six distinct source rows')
    states = []
    for w in windows:
        p = SOURCE / 'banks' / f"s{w['seed']}.json"
        data = read(p)
        plan = generate(data['bank'], w['seed'])
        states.append(dict(window=w, source_sha256=sha(p), plan=plan))
    save(path, dict(states=states, code_sha256={f: sha(ROOT/f) for f in FILES},
                    selection='first two seed IDs per demand in saved mover study; no outcome selection',
                    generation='two disjoint feasible 1-for-1 swaps from F7, 12000 seeded proposals; '
                    'three exposure-spread candidates with identical absolute change from current; '
                    'choose size closest to F7, ties smaller',
                    outcomes='full-run arrival-to-completion P99; wins <= 0.98 F7, harms >= 1.05, catastrophic >= 1.20',
                    comparisons='within-state equal-size alternatives; fixed scores lower is safer; '
                    'busy_removed, queued_donor, recent_donor, queue_pressure, negative added_queue',
                    provenance='consumed development rows; exploratory, historical provenance limited',
                    budget='at most 6 F7 parity and 18 alternative replays; no training'))
    print(path, flush=True)


def verify():
    reg = read(OUT / 'registration.json')
    for f, h in reg['code_sha256'].items():
        if sha(ROOT/f) != h:
            raise ValueError('Changed code ' + f)
    for s in reg['states']:
        p = SOURCE / 'banks' / f"s{s['window']['seed']}.json"
        if sha(p) != s['source_sha256']:
            raise ValueError('Changed source ' + str(p))
    return reg


def run(item):
    w, plan = item['window'], item['plan']
    if plan is None:
        return 'no feasible match'
    seed = w['seed']
    src = read(SOURCE / 'banks' / f's{seed}.json')
    bank, ref = src['bank'], src['records'][0]
    path = OUT / 'banks' / f's{seed}.json'
    if path.exists():
        return str(path)
    original_init, original_observe = old.init_sim, old.observed_state

    def init(*args, **kwargs):
        sim, adj = original_init(*args, **kwargs)
        hist = MoverHistory()
        hist.attach(sim, adj)
        sim._matched_history = hist
        return sim, adj

    def observe(sim, *args, **kwargs):
        result = original_observe(sim, *args, **kwargs)
        result['mover_history'] = sim._matched_history.snapshot(sim)
        return result

    layouts = [bank['target']] + [c['layout'] for c in plan['candidates']]
    records = []
    started = time.process_time()
    with patch.object(old, 'init_sim', init), patch.object(old, 'observed_state', observe):
        for i, layout in enumerate(layouts):
            r = near.replay_candidate('660.map-reduce', seed, w['demand'], w['decision'], bank, layout, i)
            if r['hashes'] != ref['hashes']:
                raise ValueError(f'Unmatched cohort or draws seed {seed} candidate {i}')
            if i == 0 and (r['metrics']['event_hash'] != ref['event_hash'] or
                           r['p99_s'] != ref['p99_s']):
                raise ValueError(f'F7 parity failure seed {seed}')
            records.append({k: r[k] for k in ('candidate_id', 'p99_s', 'hashes', 'wall_s', 'metrics')})
            save(OUT / 'partial' / f's{seed}.json', dict(window=w, records=records))
    save(path, dict(window=w, records=records, cpu_s=time.process_time()-started))
    return str(path)


def summarize():
    reg = verify()
    rows, pairs = [], []
    for item in reg['states']:
        w, plan = item['window'], item['plan']
        path = OUT / 'banks' / f"s{w['seed']}.json"
        if not path.exists():
            rows.append(dict(row=w['row'], status='missing' if plan else 'no feasible match'))
            continue
        d = read(path)
        base = d['records'][0]['p99_s']
        ratios = np.array([r['p99_s']/base for r in d['records'][1:]])
        for i, (c, ratio) in enumerate(zip(plan['candidates'], ratios), 1):
            rows.append(dict(row=w['row'], candidate=i, f7_s=base, p99_s=ratio*base,
                             ratio=ratio, **c['features']))
        for i, j in itertools.combinations(range(len(ratios)), 2):
            if abs(ratios[i]-ratios[j]) < .02:
                continue
            lo, hi = (i, j) if ratios[i] < ratios[j] else (j, i)
            low, high = plan['candidates'][lo]['features'], plan['candidates'][hi]['features']
            for name in low:
                # More added queue capacity is hypothesized beneficial.
                sign = -1 if name == 'added_queue' else 1
                delta = sign * (high[name] - low[name])
                pairs.append(dict(row=w['row'], low=lo+1, high=hi+1, signal=name,
                                  correct=float(delta > 1e-9)+.5*float(abs(delta) <= 1e-9),
                                  strict_win=ratios[lo] <= .98 and ratios[hi] >= 1.2))
    import pandas as pd
    OUT.mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT/'outcomes.csv', index=False)
    frame = pd.DataFrame(pairs)
    frame.to_csv(OUT/'pairs.csv', index=False)
    if len(frame):
        summary = frame.groupby(['signal', 'strict_win']).agg(
            accuracy=('correct', 'mean'), pairs=('correct', 'size'), rows=('row', 'nunique')).reset_index()
        summary.to_csv(OUT/'ranking.csv', index=False)
        print(summary.to_string(index=False), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=('reserve', 'collect', 'summary'))
    parser.add_argument('--workers', type=int, default=3)
    args = parser.parse_args()
    if args.stage == 'reserve':
        reserve()
    elif args.stage == 'summary':
        summarize()
    else:
        reg = verify()
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for future in as_completed([pool.submit(run, s) for s in reg['states']]):
                print(future.result(), flush=True)


if __name__ == '__main__':
    main()
