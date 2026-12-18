"""Exploratory audit of already replayed count-matched layouts. No simulation."""
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from dfps.block_sa_value import state_arrays, candidate_arrays
from dfps.coverage_placement import coverage_features, coverage_score
from testbed.diag import independent_placement_headroom as first
from testbed.diag import congestion_placement_headroom as second

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'output/data-analysis/coverage-placement'
BASE = ROOT / 'output/data-analysis'


def read(path):
    return json.loads(path.read_text())


def digest(x):
    return sha256(np.asarray(x, dtype=int).tobytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + '\n')


def collect():
    records = []
    states = []
    for study, module in [('independent', first), ('congestion', second)]:
        folder = BASE / ('independent-placement-headroom' if study == 'independent' else 'congestion-placement-headroom')
        cases = read(folder / 'freeze.json')['cases']
        for case in cases:
            bank = module.bank_only(case)
            layouts, indices, counts = module.selections(bank)
            state = state_arrays(bank['observation'])
            anchor = layouts[indices['anchor']]
            native = np.asarray(bank['target'], dtype=int)
            assert np.array_equal(native.sum(0), counts)
            stem = f"{case['app']}.s{case['seed']}" + (f".d{case['decision']}" if study == 'congestion' else '')
            arms = {}
            for arm in module.ARMS:
                result = read(folder / f'{stem}.{arm}.json')
                x = native if arm == 'native' else layouts[indices[arm]]
                if digest(x) != result['layout_sha256']:
                    raise ValueError(f'Layout reconstruction mismatch: {stem} {arm}')
                arms[arm] = (x, result)
            ref = arms['native'][1]
            simple = arms['simple'][1]
            seen = set()
            for arm, (x, result) in arms.items():
                if result['hashes'] != ref['hashes'] or result['counts'] != counts.tolist():
                    raise ValueError(f'Unmatched replay {stem} {arm}')
                key = digest(x)
                if key in seen:
                    # Identical layouts must have identical outcomes under matched replay.
                    previous = next(r for r in records if r['state'] == f'{study}:{stem}' and r['layout_sha256'] == key)
                    if abs(previous['p99_s'] - result['metrics']['p99_makespan']) > 1e-8:
                        raise ValueError(f'Identical layout with different outcome: {stem} {arm}')
                    previous['aliases'].append(arm)
                    continue
                seen.add(key)
                feats = coverage_features(state, x, anchor)
                _, linear = candidate_arrays(state, x)
                p99 = result['metrics']['p99_makespan']
                row = dict(state=f'{study}:{stem}', study=study, app=case['app'],
                           trace_row=case['trace_row'], seed=case['seed'],
                           demand=case['demand'], arm=arm, aliases=[arm], layout_sha256=key,
                           p99_s=p99, f7_s=ref['metrics']['p99_makespan'],
                           simple_s=simple['metrics']['p99_makespan'],
                           delta_pct=100*(p99/ref['metrics']['p99_makespan']-1),
                           coverage_score=float(coverage_score(state, x, anchor)[0]),
                           simple_score=float(linear[0, 5] + linear[0, 2]/120.),
                           distance_from_current=float(np.abs(x-state[0]).sum()),
                           distance_from_anchor=float(np.abs(x-anchor).sum()),
                           features={k:float(v[0]) for k,v in feats.items()})
                records.append(row)
            states.append(dict(state=f'{study}:{stem}', app=case['app'], trace_row=case['trace_row'],
                               demand=case['demand'], distinct_layouts=len(seen)))
    return records, states


def cv(records):
    # Compare features relative to the independent anchor, never the F7 proposal.
    # Outcomes use F7 as the retrospective reference only. Hold source rows out.
    by_state = {}
    for r in records:
        by_state.setdefault(r['state'], []).append(r)
    X, y, groups, deltas = [], [], [], []
    names = ['pressure', 'queue_pressure', 'cross', 'churn', 'anchor_churn',
             'node_loss', 'host_loss', 'queue_loss', 'anchor_node_loss', 'anchor_host_loss']
    for rows in by_state.values():
        anchor = next((r for r in rows if 'anchor' in r['aliases']), None)
        if anchor is None:
            raise ValueError('Missing independent anchor')
        for r in rows:
            if not any(a != 'native' for a in r['aliases']):
                continue
            X.append([r['features'][k]-anchor['features'][k] for k in names])
            y.append(r['delta_pct'] >= 2)
            groups.append(r['trace_row'])
            deltas.append(r['delta_pct'])
    X, y, groups, deltas = map(np.asarray, (X, y, groups, deltas))
    n = len(np.unique(groups))
    if n < 3 or len(np.unique(y)) < 2:
        return dict(n=len(y), source_rows=n, status='insufficient classes or groups')
    pred = np.full((len(y), 2), np.nan)
    accepted = np.zeros((len(y), 2), dtype=bool)
    for train, test in GroupKFold(n_splits=min(5, n)).split(X, y, groups):
        if len(np.unique(y[train])) < 2 or not (deltas[train] <= -2).any():
            continue
        for col, width in enumerate((5, len(names))):
            model = make_pipeline(StandardScaler(), LogisticRegression(C=1., class_weight='balanced', max_iter=1000))
            model.fit(X[train, :width], y[train])
            train_risk = model.predict_proba(X[train, :width])[:, 1]
            # Threshold chosen on training wins only, never on the held-out fold.
            threshold = np.quantile(train_risk[deltas[train] <= -2], .75, method='higher')
            pred[test, col] = model.predict_proba(X[test, :width])[:, 1]
            accepted[test, col] = pred[test, col] <= threshold
    good = np.isfinite(pred).all(1)
    if len(np.unique(y[good])) < 2:
        return dict(n=len(y), source_rows=n, scored=int(good.sum()), status='insufficient cross-validation classes')
    models = {}
    for col, name in enumerate(('without_coverage', 'with_coverage')):
        keep = accepted[good, col]
        wins = deltas[good] <= -2
        severe = deltas[good] >= 10
        models[name] = dict(auc=float(roc_auc_score(y[good], pred[good, col])),
                            retained_wins=int((keep & wins).sum()), wins=int(wins.sum()),
                            accepted_severe_harms=int((keep & severe).sum()),
                            severe_harms=int(severe.sum()),
                            win_retention=float((keep & wins).sum()/max(wins.sum(), 1)))
    return dict(n=len(y), source_rows=n, harms=int(y.sum()), scored=int(good.sum()),
                models=models, delta_auc=models['with_coverage']['auc']-models['without_coverage']['auc'],
                features=names, interpretation='Exploratory grouped out-of-fold harm classification; thresholds fitted on training wins; paired layouts are not independent.')

def selection_summary(records):
    by_state = {}
    for r in records:
        if any(a != 'native' for a in r['aliases']):
            by_state.setdefault(r['state'], []).append(r)
    result = {}
    for app in sorted({r['app'] for r in records}):
        rows = [v for v in by_state.values() if v[0]['app'] == app]
        report = {}
        for score in ('simple_score', 'coverage_score'):
            chosen = [min(v, key=lambda r: (r[score], r['arm'] != 'anchor', r['layout_sha256'])) for v in rows]
            d = np.array([r['delta_pct'] for r in chosen])
            report[score] = dict(states=len(d), wins=int((d <= -2).sum()),
                                 harms=int((d >= 2).sum()), severe_harms=int((d >= 10).sum()),
                                 geometric_change_pct=float(100*np.expm1(np.log1p(d/100).mean())))
        result[app] = report
    return result


def main():
    records, states = collect()
    summary = {}
    for app in sorted({s['app'] for s in states}):
        rows = [r for r in records if r['app'] == app and 'native' not in r['aliases']]
        summary[app] = dict(states=sum(s['app']==app for s in states),
                            distinct_non_native_layouts=len(rows),
                            wins=sum(r['delta_pct'] <= -2 for r in rows),
                            harms=sum(r['delta_pct'] >= 2 for r in rows),
                            severe_harms=sum(r['delta_pct'] >= 10 for r in rows),
                            cv=cv([r for r in records if r['app']==app]))
    write(OUT/'saved-audit.json', dict(summary=summary, selection=selection_summary(records), states=states, records=records,
          caveats=['Paired candidate outcomes are not independent; source-row grouped folds.',
                   'Only previously replayed layouts are labeled; exploratory, selected bank.',
                   'Repeated rows across workloads are not independent.',
                   'Coverage uses current-layout demand proxy; anchor is count-matched.']))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
