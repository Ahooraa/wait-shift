"""Reproduce the four consumed native branches and count actual queue flows.

Instrumentation is observational. The archived native event and draw hashes,
60-second start counts, and end queues must match before any result is saved.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import time
from unittest.mock import patch

import numpy as np

from dfps.coverage_placement import validate_layout
from testbed.diag import host1_outcome_labels as old
from testbed.diag.coverage_placement_preflight import ROOT, read, write
from testbed.diag.evaluate_balanced_exchange import OUT, verify_freeze
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes
from testbed.diag.run_coverage_placement import verify, result_path, require
from testbed.diag.run_placement_availability import OUT as CAP, CASES, check


def audit(app):
    check()
    verify_freeze()
    c = next(c for c in verify()['cases'] if c['case']['app'] == app
             and c['case']['seed'] == CASES[app])
    a = c['case']
    bank = read(ROOT / a['path'])['bank']
    ref = read(result_path(c, c['native']))
    saved = read(CAP / (app + '.json'))
    x = np.asarray(c['layouts'][c['native']], int)
    _, _, make, init, sims, draws = _track_context(app, a['seed'], a['demand'], bank)
    shape = x.shape
    counts = {k: np.zeros(shape) for k in ('first_enqueue', 'repeat_enqueue', 'starts',
                                          'completions', 'completed_service_s')}
    arrivals = np.zeros(len(bank['observation']['workflows']))
    holder = dict(decision=0, start=None, end=None)
    enqueue, start, done, arrive = old.Sim._enqueue, old.Sim._start, old.Sim._ev_done, old.Sim._ev_arrive

    def active(s):
        return holder['start'] is not None and holder['start'] <= s.now < holder['start'] + 60

    def setup(a_, seed, level):
        sim, adj = init(a_, seed, level)
        decide, run = adj.decide, adj.run
        def capture(s):
            holder['decision'] += 1
            if holder['decision'] == a['decision']:
                holder['start'] = s.now
                require(s._hash.hexdigest() == bank['decision_hash'], 'Prefix mismatch')
            return decide(s)
        def capture_end(s):
            if holder['start'] is not None and holder['end'] is None and s.now >= holder['start'] + 60 - 1e-8:
                holder['end'] = np.array([[len(q) for q in row] for row in s.queue])
            return run(s)
        adj.decide, adj.run = capture, capture_end
        return sim, adj

    def on_enqueue(s, run, k):
        if active(s) and s.cnt[run.f, k] > 0:
            label = 'first_enqueue' if run.t_first is None else 'repeat_enqueue'
            counts[label][int(k), int(run.f)] += 1
        return enqueue(s, run, k)

    def on_start(s, ins, run):
        if active(s):
            counts['starts'][int(ins.node), int(run.f)] += 1
        return start(s, ins, run)

    def on_done(s, ins, token, c_):
        if active(s) and ins.run is not None:
            i, f = int(ins.node), int(ins.f)
            counts['completions'][i, f] += 1
            counts['completed_service_s'][i, f] += s.now - ins.run.t_start
        return done(s, ins, token, c_)

    def on_arrive(s, wid, origin, c_):
        if active(s):
            arrivals[int(wid)] += 1
        return arrive(s, wid, origin, c_)

    wall, cpu = time.perf_counter(), time.process_time()
    with patch.object(old, 'make_scenario', make), patch.object(old, 'init_sim', setup), \
            patch.object(old.Sim, '_enqueue', on_enqueue), patch.object(old.Sim, '_start', on_start), \
            patch.object(old.Sim, '_ev_done', on_done), patch.object(old.Sim, '_ev_arrive', on_arrive):
        def validate(layout, target, current, weights, capacity):
            require(validate_layout(layout, c['counts'], weights, capacity), 'Invalid native layout')
        result = old.simulate_candidate(app, a['seed'], a['demand'], bank,
                                       dict(id=0, layout=x.tolist()), layout_validator=validate)
    require(_finish_hashes(sims[0], draws) == ref['hashes'], 'Draw or cohort mismatch')
    for k in ('event_hash', 'p99_makespan', 'n_completed', 'n_moved', 'cold_starts'):
        require(result['metrics'][k] == ref['metrics'][k], 'Native mismatch: ' + k)
    require(np.array_equal(counts['starts'], saved['actual_starts']), 'Start counts changed')
    require(np.array_equal(holder['end'], saved['end']['queues']), 'End queues changed')
    initial = np.asarray(bank['observation']['queues'])
    # Every removal from a queue is either a start or a move/forced reroute.
    removals = initial + counts['first_enqueue'] + counts['repeat_enqueue'] - counts['starts'] - holder['end']
    require((removals >= 0).all(), 'Queue conservation failed')
    result = dict(app=app, seed=a['seed'], decision=a['decision'], parity=True,
                  arrivals=arrivals.tolist(), inferred_queue_removals=removals.tolist(),
                  counts={k: v.tolist() for k, v in counts.items()},
                  wall_s=time.perf_counter()-wall, cpu_s=time.process_time()-cpu)
    write(OUT / ('flow-' + app + '.json'), result)
    return app, result['wall_s']


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--workers', type=int, default=3)
    args = p.parse_args()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(audit, app) for app in CASES if not (OUT / ('flow-' + app + '.json')).exists()]
        for job in as_completed(jobs):
            app, elapsed = job.result()
            print(app, 'parity passed', round(elapsed, 1), 'seconds', flush=True)


if __name__ == '__main__':
    main()
