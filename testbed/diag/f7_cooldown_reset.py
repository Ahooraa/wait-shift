"""Registered descriptive reset-vs-existing cooldown follow-up."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import signal

import numpy as np

from testbed.diag import f7_relayout_retention as base
from testbed.diag import f7_accepted_conversion_replay as accepted

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results/host-network/f7-cooldown-reset-v1'
SOURCES = ('testbed/diag/f7_cooldown_reset.py', 'testbed/diag/f7_relayout_retention.py',
           'testbed/diag/f7_conversion_replication.py', 'testbed/diag/conversion_capture_policy.py',
           'testbed/diag/conversion_recorder.py', 'testbed/diag/f7_donor_swap.py',
           'testbed/diag/f7_node_join_capacity.py', 'testbed/diag/f7_node_join_bottleneck_v1.py',
           'testbed/diag/f7_workflow_donor.py', 'testbed/controller_check.py', 'testbed/frozen_live.py',
           'dfps/sim.py', 'dfps/o3s.py', 'dfps/network.py', 'dfps/controllers.py',
           'dfps/dispatchers.py', 'dfps/queueing.py', 'dfps/solution.py', 'dfps/matching.py',
           'testbed/sebs_scenario.py', 'testbed/sebs_profiles.json', 'config/assumptions.yaml',
           'testbed/network_profiles/host1-lan-120.json', 'data/traces_cache/F1_dev_top200_devsel.npy',
           'results/host-network/f7-conversion-replays-v1/trace-reservation.json',
           'knowledge/synthesis/f7-relayout-retention-replay.md')
SEEDS = (2207, 2209, 2211)


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def freeze():
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / 'freeze.json'
    if path.exists() or list(OUT.glob('s*.json.gz')):
        raise RuntimeError('refusing to overwrite an existing study')
    path.write_text(json.dumps({'seeds': SEEDS, 'hashes': hashes(), 'frozen_before_runs': True}, indent=2)+'\n')


def verify_freeze():
    x = json.loads((OUT / 'freeze.json').read_text())
    if not x['frozen_before_runs'] or x['hashes'] != hashes() or tuple(x['seeds']) != SEEDS:
        raise RuntimeError('registered code or inputs changed')


def run(seed, mode):
    verify_freeze()
    if seed not in SEEDS or mode not in ('release', 'retain'):
        raise ValueError('outside registered cells')
    path = OUT / f's{seed}.{mode}.json.gz'
    if path.exists():
        raise FileExistsError(path)
    def timeout(*_):
        raise TimeoutError('45-minute registered limit')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(2700)
    try:
        value = base.run(seed, mode, reset_cooldown=True)
    finally:
        signal.alarm(0)
    tmp = path.with_suffix('.tmp')
    with gzip.open(tmp, 'wt') as stream:
        json.dump(value, stream, separators=(',', ':'), allow_nan=False)
    tmp.replace(path)
    print(f'completed {seed} {mode}; resets {len(value["audit"]["cooldown_resets"])}', flush=True)


def report():
    verify_freeze()
    rows = []
    for seed in SEEDS:
        for mode in ('release', 'retain'):
            old_path = base.OUT / f's{seed}.{mode}.json.gz'
            new_path = OUT / f's{seed}.{mode}.json.gz'
            with gzip.open(old_path, 'rt') as stream:
                old = json.load(stream)
            with gzip.open(new_path, 'rt') as stream:
                new = json.load(stream)
            a, b = old['result'], new['result']
            for k in ('trace_row', 'trace_offset_min', 'arrivals_hash', 'initial_layout_hash'):
                if a['scenario'][k] != b['scenario'][k]:
                    raise ValueError('mismatched scenario ' + k)
            if a['service_draw_hash'] != b['service_draw_hash']:
                raise ValueError('mismatched service draws')
            am, bm = a['metrics'], b['metrics']
            ar, br = accepted._request_map(old), accepted._request_map(new)
            if ar.keys() != br.keys() or any(ar[i][0] != br[i][0] for i in ar):
                raise ValueError('mismatched request cohorts')
            if any(m['n_unfinished'] or m['n_completed'] != m['n_arrived'] or m['n_completed'] != len(ar)
                   for m in (am, bm)):
                raise ValueError('incomplete cohort')
            delta = np.asarray([br[i][1]-ar[i][1] for i in ar])
            def metrics(row):
                m=row['metrics']; res=row['resources']
                return {'mean':m['avg_makespan'], 'p50':m['p50_makespan'], 'p99':m['p99_makespan'],
                        'completed':m['n_completed'], 'moves':m['n_moved'],
                        'cross_host_mb_per_workflow':res['cross_host_mb']/m['n_completed'],
                        'function_queue_wait':row['function_queue_wait']}
            rows.append({'seed':seed,'mode':mode,'existing':metrics(a),'reset':metrics(b),
                'helped':int((delta < -1e-9).sum()),'harmed':int((delta > 1e-9).sum()),
                'ties':int((abs(delta) <= 1e-9).sum()),'largest_loss_s':max(0.,float(delta.max())),
                'intervention_same':old['audit']['intervention']==new['audit']['intervention'],
                'old_intervention':old['audit']['intervention'], 'new_intervention':new['audit']['intervention'],
                'resets':new['audit']['cooldown_resets'],
                'conversions':b['donor_policy']['successful_swaps']})
    path=OUT/'report.json'
    if path.exists(): raise FileExistsError(path)
    path.write_text(json.dumps(rows,indent=2,allow_nan=False)+'\n')
    print(json.dumps([{k:r[k] for k in ('seed','mode','helped','harmed','largest_loss_s','intervention_same')}
                      | {'old_p99':r['existing']['p99'],'new_p99':r['reset']['p99'],'resets':len(r['resets'])}
                      for r in rows],indent=2))


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=('freeze','run','report'))
    ap.add_argument('--seed',type=int)
    ap.add_argument('--mode',choices=('release','retain'))
    a=ap.parse_args()
    if a.action=='freeze': freeze()
    elif a.action=='report': report()
    else: run(a.seed,a.mode)


if __name__ == '__main__': main()
