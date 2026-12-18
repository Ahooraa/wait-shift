"""Registered matched F7 router development comparison; one process per cell."""
import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.f7_router_compare import RouterComparisonSim, alternate_roots
from testbed import controller_check, frozen_live
from testbed.diag.host1_routing_headroom import scenario
from testbed.diag.host1_outcome_labels import digest_arrivals

OUT = ROOT / 'results/host-network/f7-router-compare-v1'
APPS = ('690.ml', '660.map-reduce')
ARMS = ('f7', 'transfer', 'queue', 'service')


def atomic(path, value):
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    temp.replace(path)


def timeout(*_):
    raise TimeoutError('30-minute cell limit')


def run_cell(app, seed, arm, out=OUT):
    started = time.time()
    sc, sampler, x0 = scenario(app, seed)
    arrivals = digest_arrivals(type('ScenarioView', (), {'sc': sc})())
    kwargs = dict(arm='frozen7', warmup=60., duration=960., exec_sampler=sampler,
                  drain_factor=600./960.)
    if arm != 'f7': kwargs['sim_cls'] = RouterComparisonSim
    sim, _ = frozen_live.build(sc, x0, seed, **kwargs)
    if arm != 'f7':
        sim.router_rule = arm
        sim.router_ms = []
        sim.dispatcher = alternate_roots
    sim.track_res = True
    hb = out / 'heartbeats' / f'{app}.s{seed}.{arm}.log'
    hb.parent.mkdir(parents=True, exist_ok=True)
    hb.unlink(missing_ok=True)
    os.environ['DFPS_HEARTBEAT'] = str(hb)
    os.environ['DFPS_HEARTBEAT_EVERY'] = '30'
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(1800)
    try: raw = sim.run()
    finally: signal.alarm(0)
    sim.check_invariants()
    timing = getattr(sim, 'router_ms', [])
    return dict(study=out.name, app=app, seed=seed, arm=arm,
                trace_row=int(sc.meta['trace_row']), trace_offset_min=int(sc.meta['trace_offset_min']),
                arrival_hash=arrivals, initial_layout_hash=hashlib.sha256(x0.tobytes()).hexdigest(),
                duration_draws='CrnSampler.for_run(seed, request_id, task_id)',
                capacity_model=sc.meta['capacity_model'], network_model=sc.network.model,
                router_callbacks=len(timing), router_ms_p95=float(np.percentile(timing, 95)) if timing else None,
                resources=raw.get('resources'), **controller_check.pick(raw),
                sim_end_t=float(sim.now), wall_s=round(time.time()-started, 3))


def main():
    parser = argparse.ArgumentParser()
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument('--cell', nargs=3, metavar=('APP', 'SEED', 'ARM'))
    choice.add_argument('--all', action='store_true', help='run missing registered cells in separate processes')
    parser.add_argument('--repeat', action='store_true')
    args = parser.parse_args()
    reservation = json.loads((OUT/'seed-reservation.json').read_text())
    if args.all:
        if args.repeat: raise ValueError('--repeat requires --cell')
        jobs = [(app, seed, arm, False) for seed in reservation['seeds'] for app in APPS for arm in ARMS]
        jobs.insert(1, (APPS[0], reservation['seeds'][0], 'f7', True))
        for app, seed, arm, repeat in jobs:
            state_path = OUT/'progress.json'
            state = json.loads(state_path.read_text()) if state_path.exists() else {'finished': [], 'failures': [], 'current': None}
            if state['failures'] or state['current']: raise RuntimeError('study stopped or a cell is active')
            name = f'{app}.s{seed}.{arm}' + ('.repeat' if repeat else '')
            if name in state['finished']: continue
            cmd = [sys.executable, str(Path(__file__).resolve()), '--cell', app, str(seed), arm]
            if repeat: cmd.append('--repeat')
            env = dict(os.environ, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
            result = subprocess.run(cmd, cwd=ROOT, env=env)
            if result.returncode: raise RuntimeError(f'cell failed: {name}')
        return
    app, seed, arm = args.cell[0], int(args.cell[1]), args.cell[2]
    if app not in APPS or seed not in reservation['seeds'] or arm not in ARMS:
        raise ValueError('cell is outside registered design')
    if args.repeat and (app, seed, arm) != (APPS[0], reservation['seeds'][0], 'f7'):
        raise ValueError('repeat is not registered')
    name = f'{app}.s{seed}.{arm}' + ('.repeat' if args.repeat else '')
    target = OUT/(name+'.json')
    if target.exists(): raise RuntimeError('refusing to overwrite a result')
    progress_path = OUT/'progress.json'
    state = json.loads(progress_path.read_text()) if progress_path.exists() else {'finished': [], 'failures': [], 'current': None}
    if state['failures'] or state['current']: raise RuntimeError('study stopped or a cell is active')
    if args.repeat and not (OUT/f'{app}.s{seed}.f7.json').exists(): raise RuntimeError('missing original control')
    state['current'] = name
    atomic(progress_path, state)
    print('START', name, flush=True)
    try:
        result = run_cell(app, seed, arm)
        if result['n_unfinished'] or result['n_completed'] != result['n_arrived']:
            raise RuntimeError('incomplete cell')
        for previous in OUT.glob(f'{app}.s{seed}.*.json'):
            prev = json.loads(previous.read_text())
            if (prev['arrival_hash'], prev['initial_layout_hash']) != (result['arrival_hash'], result['initial_layout_hash']):
                raise RuntimeError('matched inputs differ')
        if args.repeat:
            orig = json.loads((OUT/f'{app}.s{seed}.f7.json').read_text())
            keys = ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan', 'resources', 'sim_end_t')
            if orig.get('event_hash') is None or any(result.get(k) != orig.get(k) for k in keys): raise RuntimeError('repeat mismatch')
        atomic(target, result)
        state['finished'].append(name)
    except Exception as exc:
        state['failures'].append({'cell': name, 'reason': repr(exc)})
        state['current'] = None
        atomic(progress_path, state)
        raise
    state['current'] = None
    state['complete'] = len(state['finished']) == 17
    atomic(progress_path, state)
    print('DONE', name, flush=True)


if __name__ == '__main__': main()
