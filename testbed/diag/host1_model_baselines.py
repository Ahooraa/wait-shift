"""Run independent baselines on the model's matched HOST-1 scenarios."""
import argparse
import hashlib
import json
import signal
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import controller_check
from testbed.diag.host1_outcome_labels import make_scenario, digest_arrivals, WARMUP, DURATION

OUT = ROOT / 'results/host-network/model-baselines'
CONTROL = ROOT / 'results/host-network/complete-layout-evaluation'


def run(app, seed, arm):
    signal.alarm(2700)
    sc, sampler, initial = make_scenario(app, seed, 'medium')
    builder, _, _ = controller_check.systems(arm)
    sim, _ = builder(sc, initial, seed, warmup=WARMUP.get(app, 60.),
                     duration=DURATION.get(app, 960.), exec_sampler=sampler)
    sim.track_res = True
    control = json.loads((CONTROL / f'{app}-s{seed}-graph_set-online-fill.json').read_text())
    arrival_hash = digest_arrivals(sim)
    if arrival_hash != control['arrival_hash']:
        raise ValueError('arrival hash differs from model')
    result = sim.run()
    sim.check_invariants()
    keys = ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan',
            'p50_makespan', 'p99_makespan', 'cold_starts', 'n_moved', 'resources')
    return {'app': app, 'seed': seed, 'arm': arm, 'arrival_hash': arrival_hash,
            'trace_row': sc.meta['trace_row'], 'trace_offset': sc.meta['trace_offset_min'],
            'checkpoint_sha256': hashlib.sha256((ROOT / 'results/rl_policy.pt').read_bytes()).hexdigest() if arm == 'rl' else None,
            'metrics': {k: result.get(k) for k in keys},
            'health': sim.policy.stats() if arm == 'clu' else None}


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--app', required=True); p.add_argument('--seed', type=int, required=True)
    p.add_argument('--arm', choices=('heu', 'clu', 'rl'), required=True); a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f'{a.app}-s{a.seed}-{a.arm}.json'
    if path.exists(): raise SystemExit('refusing overwrite')
    record = run(a.app, a.seed, a.arm)
    tmp = path.with_suffix('.part'); tmp.write_text(json.dumps(record, allow_nan=False)); tmp.replace(path)
    print('saved', path, flush=True)
