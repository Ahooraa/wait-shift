"""Extend the frozen outcome-window evaluation with native baseline systems."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import controller_check
from testbed.diag import host1_outcome_labels as old
from testbed.diag.outcome_window_replay import MANIFEST, OUT

DEST = ROOT / 'results/host-network/seven-controller-v1'
PROTO = ROOT / 'knowledge/synthesis/seven-controller-comparison.md'
BASELINES = ('heu', 'clu', 'rl', 'bstar')


class CompletedRequests(dict):
    """Track in-window completions for both provisioned and on-demand simulators."""
    def __init__(self):
        super().__init__()
        self.ids = set()

    def pop(self, key, default=None):
        if key in self:
            if key in self.ids:
                raise ValueError('Duplicate completion')
            self.ids.add(key)
        return super().pop(key, default)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def windows():
    return [w for w in json.loads(MANIFEST.read_text())['windows']
            if w['split'] == 'final_development_evaluation']


def artifacts():
    paths = [*sorted((ROOT/'dfps').glob('*.py')),
             *sorted((ROOT/'testbed').glob('*.py')),
             *sorted((ROOT/'testbed/diag').glob('*.py')),
             ROOT/'experiments/run.py', ROOT/'results/rl_policy.pt',
             ROOT/'config/assumptions.yaml', ROOT/'testbed/sebs_profiles.json',
             ROOT/'testbed/network_profiles/host1-lan-120.json',
             ROOT/'data/traces_cache/F1_dev_top200_devsel.npy',
             ROOT/'output/data-analysis/frozen2.py', MANIFEST, PROTO,
             OUT/'models/graph-set.pt', OUT/'models/ridge.json', OUT/'models/freeze.json',
             *sorted((OUT/'evaluation').glob('*.json'))]
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def freeze():
    DEST.mkdir(parents=True, exist_ok=True)
    target = DEST/'freeze.json'
    if target.exists():
        raise FileExistsError(target)
    for w in windows():
        for app in old.APPS:
            ref = json.loads((OUT/'evaluation'/f"{app}.s{w['seed']}.f7.json").read_text())
            for arm in ('graph', 'ridge'):
                other = json.loads((OUT/'evaluation'/f"{app}.s{w['seed']}.{arm}.json").read_text())
                if any(other[k] != ref[k] for k in ('arrival_hash', 'cohort_hash')):
                    raise ValueError('Existing comparison is not matched')
    target.write_text(json.dumps({'artifacts': artifacts(), 'windows': windows(),
                                 'baselines': BASELINES}, indent=2)+'\n')


def cell(app, w, arm):
    import torch
    torch.set_num_threads(1)
    frozen = json.loads((DEST/'freeze.json').read_text())
    if artifacts() != frozen['artifacts']:
        raise ValueError('Frozen inputs changed')
    path = DEST/f"{app}.s{w['seed']}.{arm}.json"
    if path.exists():
        return path.name
    sc, sampler, initial = old.make_scenario(app, w['seed'], w['demand'], trace_window=w)
    builder = controller_check.systems(arm)[0]
    sim, _ = builder(sc, initial, w['seed'], warmup=old.WARMUP.get(app, 60.),
                     duration=old.DURATION.get(app, 960.), exec_sampler=sampler,
                     record_requests=True)
    sim.win = CompletedRequests()
    sim.track_res = True
    arrival = old.digest_arrivals(sim)
    started = time.perf_counter()
    m = sim.run()
    sim.check_invariants()
    ids = sorted(sim.win.ids)
    cohort = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
    ref = json.loads((OUT/'evaluation'/f"{app}.s{w['seed']}.f7.json").read_text())
    if (arrival != ref['arrival_hash'] or cohort != ref['cohort_hash']
        or m['n_arrived'] != m['n_completed'] or m['n_unfinished']
        or len(ids) != m['n_completed']):
        raise ValueError('Arrival or completion cohort mismatch')
    keys = ('n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan',
            'p99_makespan','n_moved','cold_starts')
    result = dict(app=app, seed=w['seed'], arm=arm, arrival_hash=arrival,
                  cohort_hash=cohort, event_hash=m['event_hash'],
                  wall_s=time.perf_counter()-started, metrics={k:m.get(k) for k in keys},
                  cross_host_mb=m['resources']['cross_host_mb'])
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    tmp.replace(path)
    return path.name


def batch(workers):
    jobs = [(a,w,b) for a in old.APPS for w in windows() for b in BASELINES
            if not (DEST/f"{a}.s{w['seed']}.{b}.json").exists()]
    errors = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(cell,*j):j for j in jobs}
        for f in as_completed(futures):
            try: print('complete', f.result(), flush=True)
            except Exception as exc:
                errors.append((futures[f][0], futures[f][1]['seed'], futures[f][2], repr(exc)))
                print('failed', errors[-1], flush=True)
    if errors: raise SystemExit(1)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('command', choices=('freeze','batch'))
    p.add_argument('--workers', type=int, default=4)
    args = p.parse_args()
    if args.command == 'freeze': freeze()
    else: batch(args.workers)
