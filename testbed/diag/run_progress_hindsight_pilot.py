"""One hindsight placement continuation per verified consumed workload.

Uses native-F7 readiness destinations as privileged labels. They describe the
native trajectory, and can become stale after the first changed placement.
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
from testbed.diag.forecast_headroom_allocator import ForecastPlacementPolicy
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes
from testbed.diag.run_coverage_placement import verify

OUT = ROOT / 'output/data-analysis/placement-hindsight-pilot'


def run(app):
    check = read(CAPTURES / (app + '.json'))
    capture = CAPTURES / (app + '.json.gz')
    if not all(check['checks'].values()) or hashlib.sha256(capture.read_bytes()).hexdigest() != check['capture_sha256']:
        raise ValueError('Unverified capture')
    a = check['case']
    with gzip.open(capture, 'rt') as stream:
        events = json.load(stream)['readiness_events']
    bank = read(ROOT / a['path'])['bank']
    if bank['provenance']['split'] != 'training':
        raise ValueError('Only consumed training scenarios allowed')
    _, _, make, init, sims, draws = _track_context(app, a['seed'], a['demand'], bank)

    def setup(app, seed, level):
        sim, adj = init(app, seed, level)
        adj.placement_policy = ForecastPlacementPolicy('hindsight', None, events, horizon=60.)
        holder.append(adj.placement_policy)
        return sim, adj

    holder = []
    start = time.monotonic()
    with patch.object(native, 'make_scenario', make), patch.object(native, 'init_sim', setup):
        sim, adj = native.init_sim(app, a['seed'], a['demand'])
        result = sim.run()
    sim.check_invariants()
    hashes = _finish_hashes(sim, draws)
    ref = check['native']
    parity = {k: hashes[k] == ref['hashes'][k] for k in hashes}
    parity['complete'] = result['n_unfinished'] == 0 and result['n_completed'] == ref['completed']
    eligible = all(parity.values())
    decisions = holder[0].decisions
    base = ref['p99']
    p99 = float(result['p99_makespan'])
    row = dict(app=app, seed=a['seed'], trace_row=a['trace_row'], demand=a['demand'],
               f7_p99_s=base, hindsight_p99_s=p99,
               improvement_pct=100*(base-p99)/base if eligible else None,
               parity=parity, eligible=eligible, completed=result['n_completed'],
               moves=result['n_moved'], f7_moves=ref['moves'],
               resources=result.get('resources'),
               eligible_decisions=sum(d['eligible'] for d in decisions),
               changed_proposals=sum(d['eligible'] and not np.array_equal(d['target'], d['layout']) for d in decisions),
               wall_s=time.monotonic()-start,
               limitation='Native-F7 future readiness is a fixed oracle proxy; later states can diverge.')
    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / (app + '.json'), row)
    print(app, 'eligible', eligible, 'P99', base, p99, 'gain %', row['improvement_pct'], flush=True)
    if not eligible:
        raise ValueError('Incomplete or unmatched hindsight continuation')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('app', choices=CASES)
    run(parser.parse_args().app)
