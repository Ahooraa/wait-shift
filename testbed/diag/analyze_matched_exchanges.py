"""Analyze the frozen exchange replays with fixed scores and prior-row rankers."""
import csv
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np

from testbed.diag import matched_exchange_study as study

ROOT = study.ROOT
OUT = study.OUT
spec = importlib.util.spec_from_file_location(
    'previous', ROOT / 'output/data-analysis/placement-exchange-ranking.py')
previous = importlib.util.module_from_spec(spec)
spec.loader.exec_module(previous)


def main():
    reg = study.verify()
    protocol = study.read(OUT / 'analysis-protocol.json')
    if protocol['script_sha256'] != study.sha(Path(__file__)):
        raise ValueError('Analysis changed after freezing')
    train = [s for s in previous.collect() if s['bank'] == 'train']
    models = [previous.fit(train, i, 0) for i in range(3)]
    outcomes, comparisons = [], []
    for item in reg['states']:
        w, plan = item['window'], item['plan']
        path = OUT / 'banks' / f"s{w['seed']}.json"
        if plan is None or not path.exists():
            outcomes.append(dict(row=w['row'], status='no match' if plan is None else 'missing'))
            continue
        data = study.read(path)
        source = study.read(study.SOURCE / 'banks' / path.name)
        obs = source['bank']['observation']
        layouts = np.asarray([source['bank']['target']] + [c['layout'] for c in plan['candidates']])
        assert len(set(np.abs(layouts[1:] - obs['current_layout']).sum((1, 2)))) == 1
        records = data['records']
        assert len(records) == len(layouts)
        assert all(r['hashes'] == source['records'][0]['hashes'] for r in records)
        p99 = np.array([r['p99_s'] for r in records])
        ratio = p99 / p99[0]
        xs = previous.descriptors(obs, layouts)
        score = {}
        for i, fitted in enumerate(models):
            if fitted is not None:
                scale, model = fitted
                # Higher score means a preferred layout.
                score[['aggregate', 'function', 'node_function'][i]] = (
                    scale.transform(xs[i] - xs[i][0]) @ model.coef_[0])
        x = previous.mod.prior.linear_features(obs, layouts)
        ridge = previous.mod.read(previous.mod.BASE / 'models/ridge.json')
        score['ridge'] = -((x - ridge['mean']) / ridge['std']) @ np.asarray(ridge['beta'])
        for i in range(1, len(layouts)):
            outcomes.append(dict(row=w['row'], seed=w['seed'], candidate=i, status='complete',
                                 f7_s=p99[0], p99_s=p99[i], ratio=ratio[i],
                                 change=int(np.abs(layouts[i] - obs['current_layout']).sum())))
        for i, j in itertools.combinations(range(1, len(layouts)), 2):
            lo, hi = sorted((i, j), key=lambda k: ratio[k])
            gap = ratio[hi] - ratio[lo]
            for name, values in score.items():
                margin = float(values[lo] - values[hi])
                comparisons.append(dict(row=w['row'], signal=name, lower=lo, higher=hi,
                    gap=gap, strict=bool(ratio[lo] <= .98 and ratio[hi] >= 1.20),
                    correct=float(margin > 1e-9) + .5 * float(abs(margin) <= 1e-9)))
    import pandas as pd
    OUT.mkdir(exist_ok=True)
    pd.DataFrame(outcomes).to_csv(OUT/'outcomes.csv', index=False)
    pairs = pd.DataFrame(comparisons)
    pairs.to_csv(OUT/'ranking-pairs.csv', index=False)
    if len(pairs):
        for label, sub in [('gap_at_least_2pp', pairs[pairs.gap >= .02]),
                           ('win_vs_catastrophe', pairs[pairs.strict])]:
            summary = sub.groupby(['signal', 'row']).correct.mean().groupby('signal').agg(
                accuracy='mean', rows='count').reset_index()
            summary['pairs'] = summary.signal.map(sub.groupby('signal').size())
            summary.to_csv(OUT / f'{label}.csv', index=False)
            print(label, summary.to_string(index=False), flush=True)


if __name__ == '__main__':
    main()
