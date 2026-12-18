"""Fresh-trace matched replay of a fixed bank of feasible placement actions."""
import hashlib
import json
from pathlib import Path
import signal
import sys
import time
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.count_matched_actions import enumerate_actions, apply
from dfps.sim import Sim
from testbed.diag import host1_outcome_labels as base

OUT = ROOT / 'results/host-network/count-matched-action-replay'
APP, LEVEL = '690.ml', 'medium'


class Captured(Exception):
    pass


def capture(seed, meta):
    sim, adj = base.init_sim(APP, seed, LEVEL)
    initial = hashlib.sha256(np.asarray(sim.cnt.T, dtype=np.int64).tobytes()).hexdigest()
    if (sim.sc.meta['trace_row'], sim.sc.meta['trace_offset_min']) != (meta['trace_row'], meta['trace_offset_min']):
        raise ValueError('reserved trace mismatch')
    bank = {}
    seen = 0
    def recorder(s, cur, target, wr, fr, actions):
        nonlocal seen
        seen += 1
        if s.now < s.warmup:
            return
        base.validate_actions(cur, target, actions, s.sc.fw, s.sc.ecc)
        available = enumerate_actions(target, s.sc.fw, s.sc.ecc)
        selected = [available[0]]
        missing = []
        for kind in ('move', 'swap'):
            subset = [a for a in available if a.kind == kind]
            if not subset:
                missing.append(kind)
            else:
                selected.extend([subset[0], subset[len(subset)//2]])
        choices, seen_layouts = [], set()
        for action in selected:
            layout = apply(target, s.sc.fw, s.sc.ecc, action)
            if layout.tobytes() in seen_layouts:
                continue
            seen_layouts.add(layout.tobytes())
            choices.append({'id': len(choices), 'action': vars(action), 'layout': layout.tolist()})
        bank.update(observation=base.observed_state(s, cur, target, wr, fr),
                    current=cur.tolist(), target=target.tolist(), decision_number=seen,
                    decision_hash=s._hash.hexdigest(), candidates=choices,
                    decision_time=float(s.now), available=len(available), missing=missing)
        raise Captured
    adj.placement_recorder = recorder
    try:
        sim.run()
    except Captured:
        pass
    if not bank:
        raise RuntimeError('no measured relayout')
    bank.update(arrival_hash=base.digest_arrivals(sim), initial_layout_sha256=initial,
                seed=seed, trace_row=meta['trace_row'], trace_offset_min=meta['trace_offset_min'])
    return bank


def validate(layout, target, current, weights, capacities):
    x = np.asarray(layout)
    if x.shape != target.shape or (x < 0).any() or not np.array_equal(x.sum(axis=0), target.sum(axis=0)) or (x @ weights > capacities + 1e-9).any():
        raise ValueError('infeasible or count-changing candidate')


def cell(meta):
    seed = int(meta['seed'])
    path = OUT / f's{seed}.verified.json'
    if path.exists():
        return json.loads(path.read_text())
    signal.alarm(2700)
    bank = capture(seed, meta)
    control, _ = base.init_sim(APP, seed, LEVEL)
    native = control.run()
    if base.digest_arrivals(control) != bank['arrival_hash']:
        raise ValueError('control arrivals differ')
    outcomes = []
    for candidate in bank['candidates']:
        signal.alarm(2700)
        applied = []
        original_apply = Sim.apply_placement
        def capture_apply(s, layout, *args, **kwargs):
            if abs(s.now - bank['decision_time']) < 1e-9:
                applied.append(np.asarray(layout, dtype=int).tolist())
            return original_apply(s, layout, *args, **kwargs)
        with patch.object(Sim, 'apply_placement', capture_apply):
            result = base.simulate_candidate(APP, seed, LEVEL, bank, candidate, layout_validator=validate)
        changed = not np.array_equal(np.asarray(bank['current']), np.asarray(candidate['layout']))
        if changed and (len(applied) != 1 or applied[0] != candidate['layout']):
            raise ValueError(f'proposed layout not applied exactly: action {candidate["id"]}')
        if not changed and applied:
            raise ValueError('unexpected layout application on no-change action')
        result['applied_layouts_at_decision'] = applied
        m = result['metrics']
        if not result['eligible_for_training']:
            raise ValueError('incomplete workflow cohort')
        if candidate['id'] == 0:
            for key in ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan', 'n_moved'):
                if m[key] != native[key]:
                    raise ValueError(f'native control parity failed: {key}')
        elif m['n_arrived'] != outcomes[0]['metrics']['n_arrived'] or m['n_completed'] != outcomes[0]['metrics']['n_completed']:
            raise ValueError('cohort mismatch')
        result.pop('request_makespans_s', None)
        outcomes.append(result)
        print(f'seed {seed} action {candidate["id"]}/{len(bank["candidates"])-1}: p99={m["p99_makespan"]:.6f}', flush=True)
    data = {'bank': bank, 'native_event_hash': native['event_hash'], 'outcomes': outcomes}
    tmp = path.with_suffix('.tmp'); tmp.write_text(json.dumps(data, indent=1, allow_nan=False)); tmp.replace(path)
    signal.alarm(0)
    return data


def main():
    manifest = json.loads((OUT / 'trace-reservation.json').read_text())
    chosen = set(map(int, sys.argv[1:])) if len(sys.argv) > 1 else None
    for meta in manifest['stage4_replays']:
        if chosen is not None and meta['seed'] not in chosen:
            continue
        try:
            cell(meta)
        except Exception as exc:
            (OUT / f's{meta["seed"]}.failed.json').write_text(json.dumps({'error':repr(exc)}))
            print(f'FAILED seed {meta["seed"]}: {exc}', flush=True)
            raise
    print('ALL FOUR CELLS COMPLETE', flush=True)


if __name__ == '__main__':
    main()
