"""Saved-state-only feasibility and Stage 4 inventory. Never starts the simulator."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import time

import numpy as np
from dfps.block_sa_value import state_arrays
from dfps.coverage_placement import (
    coverage_features, coverage_score, propose, validate_layout,
)
from testbed.diag.congestion_placement_headroom import APPS, SOURCE, SPLIT

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/data-analysis/coverage-placement'
FIELDS = ('current_layout', 'node_to_machine', 'capacity', 'functions', 'queues', 'workflows', 'network')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n')


def inventory():
    windows = {int(w['seed']): w for w in read(SPLIT)['windows'] if w['split'] == 'training'}
    pool = {}
    for app in APPS:
        rows = []
        for seed, w in sorted(windows.items()):
            for decision in (4, 8, 12):
                path = SOURCE / f'{app}.s{seed}.d{decision}.json'
                if not path.exists():
                    continue
                bank = read(path)['bank']
                prov = bank['provenance']
                if (int(prov['trace_row']) != int(w['trace_row']) or
                    prov['split'] != 'training' or bank['decision_number'] != decision):
                    raise ValueError(f'Provenance mismatch: {path}')
                obs = {k: bank['observation'][k] for k in FIELDS}
                q = np.asarray(obs['queues'], dtype=float)
                cur = np.asarray(obs['current_layout'], dtype=float)
                mu = np.asarray(obs['functions'], dtype=float)[:, 0]
                pressure = float((q * mu).sum() / max(float((cur.sum(0) * mu).sum()), 1e-9))
                rows.append(dict(app=app, seed=seed, decision=decision, trace_row=int(w['trace_row']),
                                 demand=w['demand'], pressure=pressure, path=str(path.relative_to(ROOT))))
        pool[app] = rows
    return pool


def select(pool):
    """Metadata-only, deterministic. Distinct rows within each workload.
    Use the highest-pressure callback per row, then split positive pressures
    at their per-workload median. Never fill missing strata with other strata.
    """
    selected, info = [], {}
    for app, rows in pool.items():
        by_row = {}
        for r in sorted(rows, key=lambda a: (-a['pressure'], a['seed'], a['decision'])):
            by_row.setdefault(r['trace_row'], r)
        reps = list(by_row.values())
        positive = [r['pressure'] for r in reps if r['pressure'] > 0]
        median = float(np.median(positive)) if positive else None
        strata = {'ordinary': [], 'moderate': [], 'high': []}
        for r in reps:
            label = ('ordinary' if r['pressure'] == 0 else
                     'moderate' if r['pressure'] <= median else 'high')
            strata[label].append(dict(**r, stratum=label))
        for label, limit in [('ordinary', 2), ('moderate', 3), ('high', 3)]:
            selected += sorted(strata[label], key=lambda r: (r['seed'], r['decision']))[:limit]
        info[app] = dict(callbacks=len(rows), source_rows=len(reps), positive_median=median,
                         eligible={k:len(v) for k,v in strata.items()},
                         selected={k:min(len(v), {'ordinary':2,'moderate':3,'high':3}[k])
                                   for k,v in strata.items()})
    return selected, info


def preflight():
    start = time.perf_counter()
    selected, info = select(inventory())
    rows, bundles = [], []
    for case in selected:
        path = ROOT / case['path']
        bank = read(path)['bank']
        obs = {k: bank['observation'][k] for k in FIELDS}
        counts = np.asarray(bank['target'], dtype=int).sum(0)
        state = state_arrays(obs)
        result = propose(obs, counts, seed=0)
        x, anchor, picks = result['layouts'], result['anchor'], result['picks']
        assert len(x) <= 64 and len(picks) <= 12
        assert len({a.tobytes() for a in x}) == len(x)
        assert all(validate_layout(a, counts, state[3][:, 2], state[2]) for a in x)
        assert len(set(picks)) == len(picks) and picks[0] == 0
        scores = coverage_score(state, x, anchor)
        feat = coverage_features(state, x, anchor)
        dist = np.abs(x - state[0]).sum((1,2))
        anchor_dist = np.abs(x - anchor).sum((1,2))
        # Count replica relocations after accounting for count changes.
        churn = feat['churn']
        rows.append(dict(**case, source_sha256=digest(path), bank_size=len(x), picks=len(picks),
                         families=dict(Counter(result['families'])),
                         current_l1_range=[float(dist.min()), float(dist.max())],
                         anchor_l1_range=[float(anchor_dist.min()), float(anchor_dist.max())],
                         move_range=[float(churn.min()), float(churn.max())],
                         chosen_index=result['choice'], counts=counts.tolist(),
                         score_range=[float(scores.min()), float(scores.max())]))
        bundles.append(dict(case=case, source_sha256=digest(path), counts=counts.tolist(),
                            anchor=anchor.tolist(), layouts=x[picks].tolist(),
                            original_indices=picks.tolist(), choice=result['choice'],
                            families=[result['families'][i] for i in picks],
                            scores=scores[picks].tolist()))
    write(OUT/'stage4-candidates.json', bundles)
    write(OUT/'preflight.json', dict(selection_rule=__doc__, inventory=info, states=rows,
          selected_states=len(rows), distinct_source_rows=len({r['trace_row'] for r in rows}),
          selected_candidate_count=sum(r['picks'] for r in rows),
          maximum_replays_including_native=sum(r['picks']+1 for r in rows),
          elapsed_s=time.perf_counter()-start,
          note='No simulation. Native may duplicate a selected layout. Rows are consumed and paired across workloads.'))
    print(json.dumps({k:v for k,v in read(OUT/'preflight.json').items() if k != 'states'}, indent=2))


if __name__ == '__main__':
    preflight()
