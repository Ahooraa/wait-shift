"""Frozen fresh-development comparison of F7 and the cooldown-reset rule."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import signal

import numpy as np

from testbed import sebs_scenario
from testbed.diag import f7_cooldown_reset as previous
from testbed.diag import f7_conversion_replication as study
from testbed.diag import f7_relayout_retention as base
from testbed.diag import f7_accepted_conversion_replay as accepted
from testbed.diag import reserve_f7_node_join_bottleneck_v1 as metadata
from testbed.diag import audit_conversion_trace_metadata as audit

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results/host-network/f7-cooldown-reset-fresh-v1'
REG = 'knowledge/synthesis/f7-cooldown-reset-fresh.md'
SEED_COUNT = 6
ARMS = ('f7', 'existing', 'reset')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reserve():
    if OUT.exists():
        raise FileExistsError(OUT)
    seeds, windows = set(), set()
    files = 0
    roots = (ROOT / 'results', Path.home() / 'testbed-results')
    for root in roots:
        for directory, _, names in os.walk(root):
            for name in names:
                if not name.endswith(('.json', '.json.gz', '.jsonl', '.jsonl.gz')):
                    continue
                path = Path(directory) / name
                match = audit.FILENAME_SEED.search(name)
                if match: seeds.add(int(match.group(1)))
                try:
                    opener = gzip.open if name.endswith('.gz') else open
                    with opener(path, 'rb') as handle: prefix = handle.read(65536).decode('utf-8', 'replace')
                    for field in ('seed',):
                        value = metadata.field(prefix, field)
                        if value is not None: seeds.add(int(value))
                    row, offset = metadata.field(prefix, 'trace_row'), metadata.field(prefix, 'trace_offset_min')
                    if row is not None and offset is not None: windows.add((int(row),float(offset)))
                    if any(s in name.lower() for s in ('reservation', 'manifest')) and name.endswith('.json'):
                        metadata.collect_manifest_metadata(json.loads(path.read_text()), seeds, windows)
                    files += 1
                except (OSError, ValueError, UnicodeError) as exc:
                    raise RuntimeError(f'metadata scan failed: {path}: {exc}') from exc
    selected=[]
    for seed in range(2300, 100000):
        if seed in seeds or seed in {7,8,9,10}: continue
        try: _, row, offset, ptm = sebs_scenario.azure_series(seed, 16)
        except RuntimeError: continue
        if any(row == oldrow and abs(offset-oldoffset)<60 for oldrow,oldoffset in windows): continue
        selected.append({'seed':seed,'trace_row':int(row),'trace_offset_min':int(offset),
                         'trace_span_min':16,'trace_peak_to_mean':float(ptm)})
        seeds.add(seed); windows.add((int(row),float(offset)))
        if len(selected)==SEED_COUNT: break
    if len(selected)!=SEED_COUNT: raise RuntimeError('not enough unused windows')
    OUT.mkdir(parents=True,exist_ok=False)
    (OUT/'trace-reservation.json').write_text(json.dumps({'study':'f7-cooldown-reset-fresh-v1',
       'metadata_only':True,'training':selected,'validation':[], 'roots_scanned':[str(x) for x in roots],
       'files_scanned':files,'same_row_gap_min':60,'held_out_excluded':[7,8,9,10]},indent=2)+'\n')
    print('reserved',[(x['seed'],x['trace_row'],x['trace_offset_min']) for x in selected],flush=True)


def audit_metadata():
    original = audit.RESERVATION
    audit.RESERVATION = OUT/'trace-reservation.json'
    try: audit.main()
    finally: audit.RESERVATION = original
    result=json.loads((OUT/'historical-metadata-audit.json').read_text())
    if result['failures'] or result['confirmed_conflicts']:
        raise RuntimeError('historical metadata audit found failures or conflicts')


def source_hashes():
    paths = set(previous.SOURCES) | {REG, 'testbed/diag/f7_cooldown_fresh.py',
          'testbed/diag/audit_conversion_trace_metadata.py',
          'testbed/diag/reserve_f7_node_join_bottleneck_v1.py',
          str((OUT/'trace-reservation.json').relative_to(ROOT)),
          str((OUT/'historical-metadata-audit.json').relative_to(ROOT))}
    return {str(p):sha(ROOT/p) for p in sorted(paths)}


def freeze():
    path=OUT/'freeze.json'
    if path.exists() or list(OUT.glob('s*.json.gz')): raise RuntimeError('study already frozen or started')
    x=json.loads((OUT/'historical-metadata-audit.json').read_text())
    if x['failures'] or x['confirmed_conflicts']: raise RuntimeError('metadata audit failed')
    path.write_text(json.dumps({'frozen_before_outcomes':True,'hashes':source_hashes()},indent=2)+'\n')


def verify():
    x=json.loads((OUT/'freeze.json').read_text())
    if not x['frozen_before_outcomes'] or x['hashes']!=source_hashes(): raise RuntimeError('frozen inputs changed')


def run(seed,arm):
    verify()
    reservation=json.loads((OUT/'trace-reservation.json').read_text())
    if seed not in [x['seed'] for x in reservation['training']] or arm not in ARMS:
        raise ValueError('outside registered cells')
    target=OUT/f's{seed}.{arm}.json.gz'
    if target.exists(): raise FileExistsError(target)
    prior=study.reservation
    study.reservation=lambda:reservation
    def timeout(*_): raise TimeoutError('45-minute limit')
    signal.signal(signal.SIGALRM,timeout); signal.alarm(2700)
    try:
        value=study.run_reference(seed,'f7') if arm=='f7' else base.run(seed,'release',reset_cooldown=(arm=='reset'))
    finally:
        signal.alarm(0);study.reservation=prior
    tmp=target.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as stream: json.dump(value,stream,separators=(',',':'),allow_nan=False)
    tmp.replace(target)
    m=value['result']['metrics']
    print(f'done {seed} {arm} completed={m["n_completed"]}/{m["n_arrived"]} p99={m["p99_makespan"]:.4f}',flush=True)


def report():
    verify(); reservation=json.loads((OUT/'trace-reservation.json').read_text()); rows=[]; failures=[]
    for entry in reservation['training']:
        seed=entry['seed']; arms={}
        for arm in ARMS:
            path=OUT/f's{seed}.{arm}.json.gz'
            if not path.exists(): failures.append({'seed':seed,'arm':arm,'error':'missing result'});continue
            with gzip.open(path,'rt') as stream: arms[arm]=json.load(stream)
        if len(arms)!=len(ARMS): continue
        ref=arms['f7']['result']; refids=accepted._request_map(arms['f7'])
        for arm,value in arms.items():
            r=value['result'];m=r['metrics'];ids=accepted._request_map(value)
            if any(ref['scenario'][k]!=r['scenario'][k] for k in ('trace_row','trace_offset_min','arrivals_hash','initial_layout_hash')) or ref['service_draw_hash']!=r['service_draw_hash'] or refids.keys()!=ids.keys() or any(refids[i][0]!=ids[i][0] for i in refids) or m['n_unfinished'] or m['n_completed']!=m['n_arrived'] or m['n_completed']!=len(ids):
                failures.append({'seed':seed,'arm':arm,'error':'scenario, duration, cohort or completeness mismatch'})
        old,new=arms['existing'],arms['reset']; om=accepted._request_map(old);nm=accepted._request_map(new)
        if om.keys()!=nm.keys():continue
        delta=np.array([nm[i][1]-om[i][1] for i in om]);
        def compact(value):
            x=value['result'];m=x['metrics'];return {'mean_s':m['avg_makespan'],'p50_s':m['p50_makespan'],
              'p99_s':m['p99_makespan'],'completed':m['n_completed'],'arrived':m['n_arrived'],
              'moves':m['n_moved'],'cross_host_mb_per_workflow':x['resources']['cross_host_mb']/m['n_completed'],
              'function_queue_wait':x['function_queue_wait'],
              'conversion_count':len((x.get('donor_policy') or {}).get('successful_swaps',[])),
              'reset_count':len(value.get('audit',{}).get('cooldown_resets',[]))}
        rows.append({'seed':seed,**{arm:compact(v) for arm,v in arms.items()},
                     'helped':int((delta < -1e-9).sum()),'harmed':int((delta > 1e-9).sum()),
                     'ties':int((abs(delta)<=1e-9).sum()),'largest_loss_s':max(0.,float(delta.max()))})
    rel=[(r['reset']['p99_s']/r['existing']['p99_s']-1)*100 for r in rows]
    gate={'mean_relative_p99_change_pct':float(np.mean(rel)) if rel else None,
          'improved_traces':sum(v<0 for v in rel),'worst_relative_increase_pct':max(rel) if rel else None,
          'passed':bool(len(rows)==SEED_COUNT and not failures and np.mean(rel)<=-1 and sum(v<0 for v in rel)>=4 and max(rel)<=5)}
    path=OUT/'report.json'
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps({'rows':rows,'failures':failures,'gate':gate},indent=2,allow_nan=False)+'\n')
    print(json.dumps({'rows':rows,'failures':failures,'gate':gate},indent=2),flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=('reserve','audit','freeze','run','report'))
    ap.add_argument('--seed',type=int);ap.add_argument('--arm',choices=ARMS);a=ap.parse_args()
    if a.action=='reserve': reserve()
    elif a.action=='audit': audit_metadata()
    elif a.action=='freeze': freeze()
    elif a.action=='report': report()
    else: run(a.seed,a.arm)


if __name__=='__main__':main()
