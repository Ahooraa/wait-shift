"""Inventory earlier balanced/coordinated MapReduce replays as separate evidence."""
from collections import Counter
import numpy as np
from dfps.block_sa_value import state_arrays
from dfps.coverage_placement import coverage_features
from testbed.diag.coverage_placement_preflight import ROOT, OUT, read, write
from testbed.diag.independent_placement import reconcile

BASE = ROOT / 'results/host-network/outcome-window-study/coordinated-exchange-v1/banks'


def main():
    rows = []
    for path in sorted(BASE.glob('s*.json')):
        data = read(path)
        bank = data['bank']
        state = state_arrays(bank['observation'])
        native = np.asarray(bank['target'], dtype=int)
        cur, _, cap, fn = state[:4]
        anchor = reconcile(cur, native.sum(0), fn[:, 2], cap)
        reference = data['balanced'][0]
        if not np.array_equal(reference['layout'], native):
            raise ValueError(f'Native reference mismatch: {path}')
        for family in ('balanced', 'coordinated'):
            for r in data[family]:
                if r['hashes'] != reference['hashes']:
                    raise ValueError(f'Unmatched replay: {path}')
                x = np.asarray(r['layout'], dtype=int)
                if not np.array_equal(x.sum(0), native.sum(0)) or (x @ fn[:, 2] > cap + 1e-8).any():
                    raise ValueError(f'Invalid counts or capacity: {path}')
                f = coverage_features(state, x, anchor)
                delta = 100 * (r['p99_s'] / reference['p99_s'] - 1)
                rows.append(dict(seed=data['window']['seed'], trace_row=data['window']['trace_row'],
                     demand=data['window']['demand'], family=family,
                     p99_s=r['p99_s'], f7_s=reference['p99_s'], delta_pct=delta,
                     distance_from_current=float(np.abs(x-cur).sum()),
                     distance_from_native=float(np.abs(x-native).sum()),
                     node_loss=float(f['node_loss'][0]), host_loss=float(f['host_loss'][0]),
                     churn=float(f['churn'][0])))
    # Shared control is present in the balanced family only.
    summary = {}
    for family in ('balanced', 'coordinated'):
        r = [x for x in rows if x['family'] == family and x['distance_from_native'] > 0]
        summary[family] = dict(candidates=len(r), source_rows=len({x['trace_row'] for x in r}),
            wins=sum(x['delta_pct'] <= -2 for x in r), harms=sum(x['delta_pct'] >= 2 for x in r),
            severe_harms=sum(x['delta_pct'] >= 10 for x in r))
    write(OUT/'supplemental-audit.json', dict(summary=summary, records=rows,
          scope='MapReduce only; source-row reuse and candidate dependence. Separate from count-matched CV.'))
    print(summary)


if __name__ == '__main__':
    main()
