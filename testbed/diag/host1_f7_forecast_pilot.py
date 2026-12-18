"""Paired F7 past-only forecast and full-run Video placement pilot."""
import json
import argparse
import heapq
import math
import signal
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps import o3s
from dfps.sim import BUSY
from testbed.sebs_scenario import CrnSampler
from dfps.root_routing import queue_aware_roots
from testbed.diag.host1_outcome_labels import collect_bank, init_sim, simulate_candidate, digest_arrivals
from testbed.diag import host1_outcome_labels as labels
from testbed.diag.interval_observer import IntervalObserver, observe

OUT = ROOT / 'results/host-network/f7-forecast-pilot'
SEED = 427


def main():
    global SEED
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', type=int, default=427)
    parser.add_argument('--observable-service', action='store_true')
    parser.add_argument('--app', default='650.vid', choices=('650.vid', '660.map-reduce'))
    parser.add_argument('--decision', type=int, default=1)
    parser.add_argument('--level', choices=('low', 'medium', 'high'), default='high')
    args = parser.parse_args()
    SEED = args.seed
    signal.alarm(2700)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{'observable' if args.observable_service else 'interval'}-{args.app}-s{SEED}-{args.level}-d{args.decision}.json"
    if path.exists():
        raise SystemExit('Refusing to overwrite pilot')
    bank = collect_bank(args.app, SEED, args.level, decision_number=args.decision)
    (OUT / f'bank-{args.app}-s{SEED}-d{args.decision}.json').write_text(json.dumps(bank, allow_nan=False))
    print(f"Captured {len(bank['candidates'])} layouts", flush=True)
    sim, adj = init_sim(args.app, SEED, args.level)
    forecasts = []
    captured = False
    seen = 0
    original = o3s._score_clone

    def record(s, current, target, wf_rate, fn_rate, actions):
        nonlocal captured, seen
        seen += 1
        if seen != args.decision:
            return
        if captured:
            return
        captured = True
        if s.dispatcher is not queue_aware_roots or not s.late_bind or s._hash.hexdigest() != bank['decision_hash']:
            raise ValueError('F7 starting state mismatch')
        if not np.array_equal(current, bank['current']) or not np.array_equal(target, bank['target']):
            raise ValueError('F7 layouts differ')
        now = s.now
        period = min(now, 30.)
        past = [x for x in s.sc.arrivals if now - period <= x[0] < now]
        if not past:
            raise ValueError('No past arrivals to forecast')
        fc = [(t + n * period, w, k) for n in range(1, math.ceil(60 / period) + 2)
              for t, w, k in past if now <= t + n * period < now + 60]
        for cand in bank['candidates']:
            def measured(c, *args, **kwargs):
                if c.dispatcher is not queue_aware_roots or not c.late_bind:
                    raise ValueError('Clone routing differs from F7')
                if args_observable:
                    sampler = c.exec_sampler
                    c.exec_sampler = CrnSampler(sampler.q, SEED + 900000)
                    changes = {}
                    for node in c.inst:
                        for group in node:
                            for instance in group:
                                if instance.state != BUSY or instance.run is None:
                                    continue
                                elapsed = max(0., c.now - instance.run.t_start)
                                possible = sampler.q[instance.f]
                                possible = possible[possible > elapsed]
                                residual = max(.001, float(np.median(possible)) - elapsed) if len(possible) else .001
                                instance.busy_until = c.now + residual
                                changes[id(instance)] = instance.busy_until
                    c.events = [(changes[id(a)] if kind == 'done' and id(a) in changes and b == a.token else t, seq, kind, a, b, cc)
                                for t, seq, kind, a, b, cc in c.events]
                    heapq.heapify(c.events)
                initial = {k: float(getattr(c, k, 0.)) for k in ('_tr_cross_host_mb', '_tr_same_host_mb', '_tr_reloc_mb')}
                observer = IntervalObserver(c, now, now + 60.)
                with observe(observer):
                    score = original(c, *args, **kwargs)
                forecasts.append({'candidate_id': cand['id'], 'request_seconds': score,
                    'interval': observer.result(),
                    **{k: float(getattr(c, k, 0.)) - v for k, v in initial.items()}})
                return score
            args_observable = args.observable_service
            with patch.object(o3s, '_score_clone', measured):
                o3s.clone_score(s, np.asarray(cand['layout']), 60, fc=fc, run_adjuster=True)
        print('Forecasts complete', flush=True)

    adj.placement_recorder = record
    control = sim.run()
    sim.check_invariants()
    if not captured or digest_arrivals(sim) != bank['arrival_hash']:
        raise ValueError('Control arrival mismatch')
    outcomes = []
    for candidate in bank['candidates']:
        holder = {}
        def observed_init(*args, **kwargs):
            s, a = init_sim(*args, **kwargs)
            obs = IntervalObserver(s, bank['observation']['time'], bank['observation']['time'] + 60.)
            holder['obs'] = obs
            run = s.run
            def measured_run():
                with observe(obs):
                    return run()
            s.run = measured_run
            return s, a
        with patch.object(labels, 'init_sim', observed_init):
            row = simulate_candidate(args.app, SEED, args.level, bank, candidate)
        row['interval'] = holder['obs'].result()
        if not row['eligible_for_training']:
            raise ValueError('Incomplete candidate')
        if candidate['id'] == 0 and any(row['metrics'][k] != control[k] for k in ('event_hash', 'n_arrived', 'n_completed', 'avg_makespan', 'p99_makespan')):
            raise ValueError('F7 control mismatch')
        outcomes.append(row)
        print(f"Full run {candidate['id']} complete", flush=True)
    path.write_text(json.dumps({'bank': bank, 'forecasts': forecasts, 'outcomes': outcomes}, allow_nan=False))
    print(f'Saved {path}', flush=True)


if __name__ == '__main__':
    main()
