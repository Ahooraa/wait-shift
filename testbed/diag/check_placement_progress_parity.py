"""Verify progress instrumentation against native F7 on four consumed states.

Each workload uses its previously inspected Stage 4 training scenario. No
hindsight policy or alternative placement is run. Output is written per case.
"""
import argparse
import gzip
import hashlib
import json
from contextlib import nullcontext
import time
from unittest.mock import patch

import numpy as np

from testbed.diag import host1_outcome_labels as native
from testbed.diag.coverage_placement_preflight import ROOT, read, write
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes
from testbed.diag.placement_progress_instrumentation import observe_placement_progress
from testbed.diag.run_coverage_placement import verify, result_path

CASES = {'660.map-reduce': 12123, '650.vid': 12114, '690.ml': 12131,
         '680.excamera': 12108}
OUT = ROOT / 'output/data-analysis/placement-progress-parity'


def run(app):
    case = next(c for c in verify()['cases'] if c['case']['app'] == app
                and c['case']['seed'] == CASES[app])
    a = case['case']
    bank = read(ROOT / a['path'])['bank']
    reference = read(result_path(case, case['native']))
    if bank['provenance']['split'] != 'training':
        raise ValueError('Only consumed training states are permitted')
    OUT.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    results = []
    observation = None
    for instrument in (False, True):
        _, _, make, init, sims, draws = _track_context(app, a['seed'], a['demand'], bank)
        with patch.object(native, 'make_scenario', make), patch.object(native, 'init_sim', init):
            sim, adj = native.init_sim(app, a['seed'], a['demand'])
            count = 0
            prefix = None
            def record(s, current, target, wf_rate, fn_rate, actions):
                nonlocal count, prefix
                count += 1
                if count == a['decision']:
                    prefix = s._hash.hexdigest()
                    if instrument:
                        observer.decision()
            adj.placement_recorder = record
            with observe_placement_progress(sim) if instrument else nullcontext() as observer:
                metrics = sim.run()
                if instrument:
                    observer.before_event(sim.duration)
                    observation = dict(samples=observer.samples, decisions=observer.decisions,
                                       readiness_events=observer.workflow.ready_events)
                    expected = observer.workflow.n_expected_tasks
            sim.check_invariants()
            results.append(dict(hashes=_finish_hashes(sim, draws), prefix=prefix,
                                event_hash=metrics['event_hash'], p99=metrics['p99_makespan'],
                                completed=metrics['n_completed'], unfinished=metrics['n_unfinished'],
                                moves=metrics['n_moved']))
    checks = dict(native_parity=results[0] == results[1],
                  archived_hashes=results[1]['hashes'] == reference['hashes'],
                  archived_prefix=results[1]['prefix'] == bank['decision_hash'],
                  archived_p99=results[1]['p99'] == reference['metrics']['p99_makespan'],
                  readiness_coverage=expected == len(observation['readiness_events']),
                  decision_captured=len(observation['decisions']) == 1,
                  samples_present=bool(observation['samples']))
    path = OUT / (app + '.json.gz')
    with gzip.open(path, 'wt', encoding='utf-8') as stream:
        json.dump(observation, stream, separators=(',', ':'), allow_nan=False)
    write(OUT / (app + '.json'), dict(case=a, checks=checks, native=results[0],
          observed=results[1], expected_readiness=expected,
          observed_readiness=len(observation['readiness_events']),
          samples=len(observation['samples']), capture_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
          wall_s=time.monotonic()-started))
    print(app, checks, 'seconds', round(time.monotonic()-started, 1), flush=True)
    if not all(checks.values()):
        raise RuntimeError('Parity or capture coverage failed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', choices=CASES)
    run(parser.parse_args().app)
