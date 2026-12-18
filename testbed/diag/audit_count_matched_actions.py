"""Audit feasible action coverage on saved ML F7 layouts."""
import csv
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.count_matched_actions import apply, enumerate_actions
from testbed.diag.hsp_count_matched_ml import build_sim


def main():
    output = ROOT / 'output/data-analysis/count-matched-actions.csv'
    rows = []
    for condition, cap in [('cap05', 300.), ('uncap05', 0.)]:
        for seed in (447, 448):
            path = ROOT / f'results/host-network/transformer-sensitivity/load/{condition}/690.ml.s{seed}.f7.json'
            data = json.loads(path.read_text())
            sim, _ = build_sim(seed, 10, .5, cap, None)
            for state in data['applied']:
                x = np.asarray(state['layout'], dtype=int)
                actions = enumerate_actions(x, sim.sc.fw, sim.sc.ecc)
                for action in actions:
                    y = apply(x, sim.sc.fw, sim.sc.ecc, action)
                    assert np.array_equal(y.sum(axis=0), x.sum(axis=0))
                    assert (y @ sim.sc.fw <= sim.sc.ecc + 1e-9).all()
                rows.append(dict(condition=condition, seed=seed, time=state['time'],
                                 actions=len(actions), moves=sum(a.kind == 'move' for a in actions),
                                 swaps=sum(a.kind == 'swap' for a in actions)))
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for key in sorted({(r['condition'], r['seed']) for r in rows}):
        group = [r for r in rows if (r['condition'], r['seed']) == key]
        print(*key, 'states', len(group), 'actions min/max', min(r['actions'] for r in group), max(r['actions'] for r in group),
              'states with alternatives', sum(r['actions'] > 1 for r in group))
    print('saved', output)


if __name__ == '__main__':
    main()
