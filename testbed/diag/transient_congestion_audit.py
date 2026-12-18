"""Audit forecast errors by request cohort using saved native outcomes."""
import gzip
import json

import numpy as np

from testbed.diag import transient_congestion as tc
from testbed.diag import rank_saved_readiness_layouts as r


def audit(path, bank, source):
    with gzip.open(path) as stream:
        cap = json.load(stream)
    snap = cap['decisions'][0]
    now = snap['time_s']
    x = source['observation']['current_layout']
    samples = [v for v in cap['samples'] if now < v['time_s'] < now+60]
    pred = tc.project(source['observation'], snap, x, [v['time_s']-now for v in samples])
    active = {v['request_id']:v for v in snap['progress']['requests']}
    actual = {(e['request_id'],e['task_id']):e['ready_time']-now
              for e in cap['readiness_events'] if e['request_id'] in active
              and active[e['request_id']]['pending'][e['task_id']] > 0
              and now <= e['ready_time'] < now+60}
    common = actual.keys() & pred['events'].keys()
    errors = [abs(pred['events'][k][0]-actual[k]) for k in common]
    q = np.asarray([s['queues'] for s in samples])
    pq = pred['sampled']
    actual_by_time = q.sum((1,2))
    pred_by_time = pq.sum((1,2))
    return dict(case=bank['case'], active=len(active), actual_active_ready=len(actual),
        predicted_active_ready=len(pred['events']), matched=len(common),
        missing=len(actual.keys()-pred['events'].keys()),
        extra=len(pred['events'].keys()-actual.keys()),
        matched_ready_mae_s=float(np.mean(errors)) if errors else None,
        matched_ready_p95_s=float(np.percentile(errors,95)) if errors else None,
        queue_actual_peak=float(actual_by_time.max()), queue_predicted_peak=float(pred_by_time.max()),
        queue_actual_sum=float(q.sum()), queue_predicted_sum=float(pq.sum()),
        queue_node_function_wape_pct=tc.metric(pq,q)['wape_pct'],
        samples=[dict(t=s['time_s']-now, observed=float(a), predicted=float(p))
                 for s,a,p in zip(samples,actual_by_time,pred_by_time)])


def main():
    r.write(tc.OUT/'queue-audit.json', [audit(*v[:2], v[3]) for v in tc.load_cases()])


if __name__ == '__main__':
    main()
