"""Saved-only grouped evaluation of current-state placement features.

The progress-based forecast is deliberately blocked when active DAG snapshots
are absent. Archived outcomes are used only as labels, never as features.
"""
import hashlib
import time

import numpy as np

from dfps.current_state_exchange import FEATURES, features, fit_ridge, predict
from testbed.diag.coverage_placement_preflight import ROOT, read, write
from testbed.diag.run_coverage_placement import verify, result_path, require, layout_hash, FREEZE

OUT = ROOT / 'output/data-analysis/placement-scorer-two-tests'
DIAG = ROOT / 'output/data-analysis/exchange-scorer/component-diagnosis.json'


def main():
    wall, cpu = time.perf_counter(), time.process_time()
    for line in (OUT / 'freeze.sha256').read_text().splitlines():
        h, path = line.split(maxsplit=1)
        require(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == h, 'Changed input: ' + path)
    spec = verify()
    diag = read(DIAG)
    prior = {(r['app'], r['seed'], r['decision']): r for r in diag['rows']}
    require(len(spec['cases']) == 29 and len(prior) == 29, 'Unexpected state scope')
    groups, rows, wins, bias = [], [], [], []
    missing_progress = []
    freeze = hashlib.sha256(FREEZE.read_bytes()).hexdigest()

    for c in spec['cases']:
        a = c['case']
        key = (a['app'], a['seed'], a['decision'])
        bank = read(ROOT / a['path'])['bank']
        obs = bank['observation']
        require(bank['provenance']['split'] == 'training'
                and int(bank['provenance']['trace_row']) == a['trace_row'], 'Wrong source')
        # A queue and static DAG cannot reconstruct which upstream tasks are
        # completed/running at this instant. No outcome logs enter features.
        if not all(k in obs for k in ('active_requests', 'completed_tasks', 'ready_delays')):
            missing_progress.append(dict(app=a['app'], seed=a['seed'], decision=a['decision']))
        picks = c['picks']
        layouts = np.asarray([c['layouts'][k] for k in picks])
        x = features(obs, layouts)
        base = read(result_path(c, c['native']))
        y = []
        for k, layout in zip(picks, layouts, strict=True):
            r = read(result_path(c, k))
            require(r['freeze'] == freeze and r['hashes'] == base['hashes']
                    and r['initial_layout_sha256'] == base['initial_layout_sha256']
                    and r['metrics']['n_unfinished'] == 0
                    and r['metrics']['n_completed'] == base['metrics']['n_completed']
                    and layout_hash(layout) == k, 'Unmatched archived branch')
            y.append(r['metrics']['p99_makespan'])
        y = np.asarray(y, float)
        native = float(base['metrics']['p99_makespan'])
        b = prior[key]
        require(np.allclose(y, b['p99'], rtol=0, atol=1e-12)
                and native == b['native_p99'], 'Diagnostic labels differ')
        best = int(y.argmin())
        if y[best] <= .98 * native:
            wins.append(dict(app=a['app'], seed=a['seed'], decision=a['decision'],
                             trace_row=a['trace_row'], best_pct=float(100*(y[best]/native-1))))
            cur = np.asarray(obs['current_layout'], float)
            fn = np.asarray(obs['functions'], float)
            host = np.asarray(obs['node_to_machine'])
            incoming = 60 * fn[:, 3][None, :] * cur / np.maximum(cur.sum(0), 1)[None, :]
            def incoming_cost(z):
                z = np.asarray(z)
                h = np.array([z[host == v].sum(0) for v in host])
                cap = np.maximum(z + .5 * np.maximum(0, h-z), .5)
                return float((incoming * fn[:, 0] / cap).sum())
            good_cost = b['components'][best]['incoming']
            sel_cost = b['components'][b['selected']]['incoming']
            bias.append(dict(app=a['app'], seed=a['seed'], decision=a['decision'],
                             best_minus_selected=good_cost-sel_cost,
                             best_minus_current=good_cost-incoming_cost(cur)))
        groups.append((x, y))
        rows.append(dict(app=a['app'], seed=a['seed'], decision=a['decision'],
                         trace_row=a['trace_row'], f7_p99=native, picks=picks,
                         candidate_p99=y.tolist(), features=x.tolist(),
                         best_index=best, native_in_shortlist=c['native'] in picks,
                         previous_simple_p99=float(y[b['selected']])))

    require(len(wins) == 10 and len(missing_progress) == 29, 'Stage 0 scope changed')
    trace_rows = sorted({r['trace_row'] for r in rows})
    full = fit_ridge(groups)
    for i, row in enumerate(rows):
        train = [g for r, g in zip(rows, groups, strict=True) if r['trace_row'] != row['trace_row']]
        model = fit_ridge(train)
        score = predict(model, groups[i][0])
        choice = int(score.argmin())
        apparent = int(predict(full, groups[i][0]).argmin())
        y = groups[i][1]
        row.update(held_out_index=choice, held_out_p99=float(y[choice]),
                   held_out_delta_pct=float(100*(y[choice]/row['f7_p99']-1)),
                   apparent_index=apparent, apparent_p99=float(y[apparent]),
                   held_out_scores=score.tolist())
    def summary(selected):
        delta = np.array([100*(r['held_out_p99']/r['f7_p99']-1) for r in selected])
        return dict(states=len(selected), source_rows=len({r['trace_row'] for r in selected}),
                    wins=int((delta <= -2).sum()), harms=int((delta >= 5).sum()),
                    geomean_pct=float(100*np.expm1(np.log1p(delta/100).mean())))
    per_app = {app: summary([r for r in rows if r['app'] == app])
               for app in sorted({r['app'] for r in rows})}
    total = summary(rows)
    result = dict(scope='consumed, leave-one-source-row-out; one callback per state',
                  stage0=dict(states=29, source_rows=len(trace_rows), branches=sum(len(c['layouts']) for c in spec['cases']),
                              shortlist_branches=sum(len(c['picks']) for c in spec['cases']),
                              known_wins=wins, incoming_bias=bias, missing_progress=missing_progress,
                              prior_readiness_wape_pct=dict(mapreduce=16.68, excamera=32.68),
                              prior_start_wape_pct=dict(mapreduce=35.658851117455576, video=22.91072040755103,
                                                        ml=.5476490037154961, excamera=29.480867850010476)),
                  h_a=dict(status='BLOCKED', reason='No active DAG progress or matched readiness labels at all 29 callbacks',
                           structural_term='(i) retained in design; no H-A scoring possible'),
                  h_b=dict(features=FEATURES, alpha=1., full_fit_coefficients=full['coefficients'].tolist(),
                           held_out=total, per_workload=per_app,
                           passed=total['wins'] >= 1 and total['harms'] == 0),
                  rows=rows, wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu)
    write(OUT/'results.json', result)
    print('H-A BLOCKED; H-B', result['h_b']['passed'], total, 'coefficients', full['coefficients'])
    print(per_app, 'CPU seconds', result['cpu_s'])


if __name__ == '__main__':
    main()
