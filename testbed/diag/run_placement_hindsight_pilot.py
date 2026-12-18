"""One-decision hindsight placement pilot on four consumed training scenarios.

Native reference labels are an oracle diagnostic and cannot be deployed online.
Only the selected callback changes; subsequent F7 decisions remain active.
"""
import argparse
import gzip
import hashlib
import json
import time
from unittest.mock import patch

import numpy as np

from testbed.diag import host1_outcome_labels as native
from testbed.diag.check_placement_progress_parity import CASES, OUT as CAPTURES
from testbed.diag.coverage_placement_preflight import ROOT, read, write
from testbed.diag.forecast_headroom_signals import hindsight_ready_forecast
from testbed.diag.forecast_headroom_allocator import allocate
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes

OUT = ROOT / 'output/data-analysis/placement-progress-hindsight-v1'


def run(app):
    check = read(CAPTURES / (app + '.json'))
    if not all(check['checks'].values()):
        raise ValueError('Native instrumentation parity failed')
    capture = CAPTURES / (app + '.json.gz')
    if hashlib.sha256(capture.read_bytes()).hexdigest() != check['capture_sha256']:
        raise ValueError('Capture changed')
    with gzip.open(capture, 'rt') as stream:
        labels = json.load(stream)['readiness_events']
    a = check['case']
    bank = read(ROOT / a['path'])['bank']
    if bank['provenance']['split'] != 'training':
        raise ValueError('Expected consumed training scenario')
    _, _, make, init, sims, draws = _track_context(app, a['seed'], a['demand'], bank)
    decision = {}
    started = time.monotonic()
    with patch.object(native, 'make_scenario', make), patch.object(native, 'init_sim', init):
        sim, adj = native.init_sim(app, a['seed'], a['demand'])
        count = 0
        def record(s, current, target, wf_rate, fn_rate, actions):
            nonlocal count
            count += 1
            if count == a['decision']:
                if s._hash.hexdigest() != bank['decision_hash']:
                    raise ValueError('Decision prefix changed')
                if not np.array_equal(target, bank['target']):
                    raise ValueError('Native target changed')
        def policy(s, target, wf_rate, fn_rate):
            if count != a['decision']:
                return target
            ready = hindsight_ready_forecast(labels, s.now, 60., s.N, s.F)
            queued = np.array([[len(q) for q in row] for row in s.queue], dtype=float)
            layout, info = allocate(s.cnt.T.copy(), target, s.sc.fw, s.sc.ecc,
                                    ready + queued, s.exec_time, s.cold_start)
            decision.update(time_s=float(s.now), ready_tasks=float(ready.sum()),
                            queued_tasks=float(queued.sum()),
                            changed=bool(not np.array_equal(layout, target)),
                            replica_assignment_l1=int(abs(layout-target).sum()), solver=info)
            return layout
        policy.takes_rates = True
        adj.placement_recorder, adj.placement_policy = record, policy
        result = sim.run()
    sim.check_invariants()
    hashes = _finish_hashes(sims[0], draws)
    ref = check['native']
    parity = {k: hashes[k] == ref['hashes'][k] for k in ('arrival_hash', 'cohort_hash')}
    parity['complete'] = result['n_unfinished'] == 0 and result['n_arrived'] == result['n_completed']
    # A changed policy can start tasks in a different order. Check shared keyed
    # durations by identity against the native sampler, not event order.
    parity['keyed_draws'] = hashes['service_draw_hash'] == ref['hashes']['service_draw_hash']
    if not decision or not all(parity.values()):
        raise ValueError(f'Incomplete matched branch: {parity}')
    base = float(ref['p99'])
    p99 = float(result['p99_makespan'])
    row = dict(case=a, parity=parity, f7_p99_s=base, hindsight_p99_s=p99,
               delta_pct=100*(p99/base-1), decision=decision, moves=result['n_moved'],
               f7_moves=ref['moves'], wall_s=time.monotonic()-started,
               scope='one callback; native-F7 future readiness plus current queues')
    write(OUT / (app + '.json'), row)
    print(app, 'F7', base, 'hindsight', p99, 'change %', row['delta_pct'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', choices=CASES)
    run(parser.parse_args().app)
