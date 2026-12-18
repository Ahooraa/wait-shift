"""Compare saved matched branches and native 60-second forecasts. No simulation."""
import hashlib
import json

import numpy as np

from dfps.balanced_exchange_scorer import estimate
from dfps.observed_exchange_scorer import estimate as previous
from testbed.diag.coverage_placement_preflight import ROOT, read, write
from testbed.diag.run_coverage_placement import verify, result_path, require
from testbed.diag.run_placement_availability import OUT as CAP, CASES, check

OUT = ROOT / 'output/data-analysis/balanced-exchange'


def verify_freeze():
    for line in (OUT / 'freeze.sha256').read_text().splitlines():
        h, path = line.split(maxsplit=1)
        require(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == h,
                'Changed frozen input: ' + path)


def prediction(p, actual, actual_queue, initial_queue, starts):
    queue = p['queue']
    actual_net = actual_queue - initial_queue + actual
    predicted_net = queue - initial_queue + starts
    def wape(pred, truth):
        den = np.abs(truth).sum()
        return float(100 * np.abs(pred - truth).sum() / den) if den else None
    return dict(starts=float(starts.sum()), queue=float(queue.sum()),
                start_wape_pct=wape(starts, actual),
                queue_l1=float(np.abs(queue - actual_queue).sum()),
                net_queue_entries_wape_pct=wape(predicted_net, actual_net),
                predicted_net_entries=float(predicted_net.sum()),
                actual_net_entries=float(actual_net.sum()),
                starts_by_function=starts.sum(0).tolist(),
                queue_by_function=queue.sum(0).tolist(),
                net_entries_by_function=predicted_net.sum(0).tolist(),
                net_entries_actual_by_function=actual_net.sum(0).tolist(),
                starts_by_node=starts.tolist(), queue_by_node=queue.tolist())


def main():
    verify_freeze()
    check()
    rows = []
    for c in verify()['cases']:
        a = c['case']
        if a['seed'] != CASES.get(a['app']):
            continue
        cap = read(CAP / (a['app'] + '.json'))
        require(cap['parity'] and cap['case']['decision'] == a['decision'], 'Capture mismatch')
        obs = read(ROOT / a['path'])['bank']['observation']
        av = cap['decision']
        native = c['native']
        x = c['layouts'][native]
        actual = np.asarray(cap['actual_starts'], float)
        aq = np.asarray(cap['end']['queues'], float)
        q0 = np.asarray(obs['queues'], float)
        old = previous(obs, x, c['counts'], av)
        old_starts = np.maximum(0., old['starts'] - np.asarray(av['replica_busy']))
        metrics = {'previous': prediction(old, actual, aq, q0, old_starts)}
        choices = {}
        for label, debit in [('accounting_no_debit', False), ('balanced', True)]:
            p = estimate(obs, x, c['counts'], av, debit_known=debit)
            metrics[label] = prediction(p, actual, aq, q0, p['starts'])
            if debit:
                metrics[label]['debited_by_function'] = p['debited'].tolist()
                metrics[label]['incoming_by_function'] = np.asarray(av['incoming_distinct_tasks']).sum(0).tolist()
            scores = [estimate(obs, c['layouts'][k], c['counts'], av, debit_known=debit)['cost']
                      for k in c['picks']]
            choices[label] = c['picks'][int(np.argmin(scores))]
        old_scores = [previous(obs, c['layouts'][k], c['counts'], av)['cost'] for k in c['picks']]
        choices['previous'] = c['picks'][int(np.argmin(old_scores))]
        ref = read(result_path(c, native))
        require(ref['freeze'] == hashlib.sha256(
            (ROOT / 'output/data-analysis/coverage-placement/stage4/freeze.json').read_bytes()
        ).hexdigest(), 'Reference freeze changed')
        results = {}
        for label, key in choices.items():
            r = read(result_path(c, key))
            require(r['freeze'] == ref['freeze'] and r['hashes'] == ref['hashes']
                    and r['initial_layout_sha256'] == ref['initial_layout_sha256']
                    and r['metrics']['n_completed'] == ref['metrics']['n_completed']
                    and r['metrics']['n_unfinished'] == 0, 'Unmatched candidate')
            results[label] = dict(layout=key, same_as_f7=key == native,
                                  p99=r['metrics']['p99_makespan'],
                                  delta_pct=100 * (r['metrics']['p99_makespan'] / ref['metrics']['p99_makespan'] - 1),
                                  moves=r['metrics']['n_moved'],
                                  mb_per_completion=r['resources']['cross_host_mb'] / r['metrics']['n_completed'])
        rows.append(dict(app=a['app'], seed=a['seed'], decision=a['decision'],
                         trace_row=a['trace_row'], f7_p99=ref['metrics']['p99_makespan'],
                         f7_moves=ref['metrics']['n_moved'], completed=ref['metrics']['n_completed'],
                         actual_starts=float(actual.sum()), actual_queue=float(aq.sum()),
                         initial_queue=float(q0.sum()), forecasts=metrics, choices=results))
    require(len(rows) == 4, 'Expected one captured state per workload')
    write(OUT / 'results.json', dict(scope='four consumed states, one per workload; one callback changed',
                                     rows=rows))
    for r in rows:
        print(r['app'], 'F7', r['f7_p99'], 'actual queue', r['actual_queue'])
        for label, f in r['forecasts'].items():
            print(' ', label, 'start WAPE', round(f['start_wape_pct'], 2),
                  'queue', round(f['queue'], 2), 'queue L1', round(f['queue_l1'], 2),
                  'net entries WAPE', round(f['net_queue_entries_wape_pct'], 2),
                  'P99 change', round(r['choices'][label]['delta_pct'], 3))


if __name__ == '__main__':
    main()
