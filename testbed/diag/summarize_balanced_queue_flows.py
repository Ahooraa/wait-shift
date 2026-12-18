"""Compare saved diagnostic flows with the frozen forecast, using outcomes only for scoring."""
import numpy as np

from dfps.balanced_exchange_scorer import estimate
from testbed.diag.evaluate_balanced_exchange import OUT, verify_freeze
from testbed.diag.coverage_placement_preflight import ROOT, read, write
from testbed.diag.run_coverage_placement import verify, require
from testbed.diag.run_placement_availability import CASES


def main():
    verify_freeze()
    rows = []
    for c in verify()['cases']:
        a = c['case']
        if a['seed'] != CASES.get(a['app']):
            continue
        flow = read(OUT / ('flow-' + a['app'] + '.json'))
        require(flow['parity'] and flow['seed'] == a['seed'], 'Unmatched flow audit')
        obs = read(ROOT / a['path'])['bank']['observation']
        cap = read(ROOT / 'output/data-analysis/placement-availability' / (a['app'] + '.json'))
        p = estimate(obs, c['layouts'][c['native']], c['counts'], cap['decision'])
        actual = np.asarray(flow['counts']['first_enqueue'])
        starts = np.asarray(flow['counts']['starts'])
        require(np.array_equal(starts, cap['actual_starts']), 'Unmatched starts')
        # Forecasts describe steady-state stage flow. Actual first enqueue
        # includes only tasks that became ready during this interval.
        predicted = p['forecast_new'].sum(0) + np.asarray(cap['decision']['incoming_distinct_tasks'])
        fn = np.asarray(obs['functions'])
        comp = np.asarray(flow['counts']['completions']).sum(0)
        service = np.asarray(flow['counts']['completed_service_s']).sum(0)
        actual_roots = np.asarray(flow['arrivals'])
        expected_roots = np.array([w['rate'] * 60 for w in obs['workflows']])
        rows.append(dict(app=a['app'], seed=a['seed'],
                         actual_workflow_arrivals=actual_roots.tolist(),
                         expected_workflow_arrivals=expected_roots.tolist(),
                         first_enqueue_actual_by_function=actual.sum(0).tolist(),
                         first_enqueue_predicted_by_function=predicted.sum(0).tolist(),
                         first_enqueue_wape_pct=float(100 * abs(predicted - actual).sum() / actual.sum()),
                         first_enqueue_function_wape_pct=float(
                             100 * abs(predicted.sum(0) - actual.sum(0)).sum() / actual.sum()),
                         total_first_enqueue_actual=float(actual.sum()),
                         total_first_enqueue_predicted=float(predicted.sum()),
                         start_actual_by_function=starts.sum(0).tolist(),
                         start_predicted_by_function=p['starts'].sum(0).tolist(),
                         repeat_enqueues_by_function=np.asarray(flow['counts']['repeat_enqueue']).sum(0).tolist(),
                         actual_mean_completed_service_s=np.divide(service, comp, out=np.zeros_like(service), where=comp>0).tolist(),
                         nominal_service_s=fn[:, 0].tolist(),
                         debited_by_function=p['debited'].tolist()))
    require(len(rows) == 4, 'Incomplete flow audit')
    write(OUT / 'flow-summary.json', dict(scope='post-hoc native F7 diagnostics, 60s', rows=rows))
    for r in rows:
        print(r['app'], 'first enqueue actual / predicted',
              r['total_first_enqueue_actual'], round(r['total_first_enqueue_predicted'], 1),
              'node/function WAPE', round(r['first_enqueue_wape_pct'], 2))


if __name__ == '__main__':
    main()
