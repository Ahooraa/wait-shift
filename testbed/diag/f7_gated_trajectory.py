"""Frozen, training-only F7/gated trajectory capture with arm-specific parity."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'testbed'))
from testbed.diag import conversion_recorder, f7_conversion_replication as capture
from testbed.diag import f7_donor_swap as donor, f7_node_join_bottleneck_v1 as gate

OUT = ROOT / 'results/host-network/f7-gated-trajectory-v1'
PROTOCOL = ROOT / 'knowledge/synthesis/f7-gated-trajectory-capture.md'
RESERVATION = OUT / 'trace-reservation.json'
FREEZE = OUT / 'freeze.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_paths():
    return sorted(set(gate.SOURCE_FILES) | {
        'testbed/diag/f7_gated_trajectory.py', 'testbed/diag/conversion_recorder.py',
        'testbed/diag/conversion_capture_policy.py', 'testbed/diag/conversion_replay_checks.py',
        'testbed/diag/f7_conversion_replication.py', 'testbed/diag/reserve_f7_paired_location.py',
        'testbed/diag/reserve_f7_node_join_bottleneck_v1.py', str(PROTOCOL.relative_to(ROOT))})


def freeze():
    if FREEZE.exists() or list(OUT.glob('*.json.gz')):
        raise RuntimeError('existing freeze or outcomes; refusing to overwrite')
    manifest = json.loads(RESERVATION.read_text())
    if not manifest['metadata_only'] or len(manifest['training']) != 4:
        raise RuntimeError('invalid reservation')
    payload = {'protocol_sha256': sha(PROTOCOL), 'reservation_sha256': sha(RESERVATION),
               'sources': {p: sha(ROOT / p) for p in source_paths()}, 'created_before_runs': True}
    FREEZE.write_text(json.dumps(payload, indent=2) + '\n')


def verify():
    f = json.loads(FREEZE.read_text())
    if not f['created_before_runs'] or f['protocol_sha256'] != sha(PROTOCOL) or f['reservation_sha256'] != sha(RESERVATION):
        raise RuntimeError('protocol or reservation changed')
    if any(sha(ROOT / name) != expected for name, expected in f['sources'].items()):
        raise RuntimeError('frozen source changed')


class AcceptedRecorder(conversion_recorder.Recorder):
    """Record compact observable features at every gate-accepted conversion."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.accepted = []

    def __call__(self, sim, node, function, run, policy_state, scored):
        filtered, force = super().__call__(sim, node, function, run, policy_state, scored)
        if filtered and filtered[0]['gain_work_s'] > gate.EPS:
            best = filtered[0]
            inflight = {(int(item['request_id']), int(item['task']))
                        for records in sim._observable_inflight.values() for item in records}
            counts = {int(function): {'incoming': 0, 'unfinished_upstream': 0},
                      int(best['donor_function']): {'incoming': 0, 'unfinished_upstream': 0}}
            for request_id, row in sim._active_workflow_tasks.items():
                req = row['req']
                if req.plan is None:
                    continue
                for task in row['not_started']:
                    f = int(req.wf.ft[int(task)])
                    assigned = int(row.get('assigned', {}).get(int(task), req.plan[int(task)]))
                    if f not in counts or assigned != node:
                        continue
                    if (int(request_id), int(task)) in inflight:
                        counts[f]['incoming'] += 1
                    elif req.wf.parents[int(task)] and int(req.pending[int(task)]) > 0:
                        counts[f]['unfinished_upstream'] += 1
            self.accepted.append({'time_s': float(sim.now), 'node': int(node),
                'target_function': int(function), 'donor_function': int(best['donor_function']),
                'request_id': int(run.req.id), 'task': int(run.task),
                'time_to_relayout_s': max(0.0, float(sim.adjuster.next_dec - sim.now)),
                'target_queue': len(sim.queue[node][function]),
                'donor_queue': len(sim.queue[node][int(best['donor_function'])]),
                'target_work_s': best['target_work_s'], 'donor_work_s': best['donor_work_s'],
                'target_unstarted_tasks': best['target_unstarted_tasks'],
                'donor_unstarted_tasks': best['donor_unstarted_tasks'],
                'target_replicas': best['target_replicas_before'],
                'donor_replicas': best['donor_replicas_before'],
                'target_incoming': counts[int(function)]['incoming'],
                'donor_incoming': counts[int(best['donor_function'])]['incoming'],
                'target_unfinished_upstream': counts[int(function)]['unfinished_upstream'],
                'donor_unfinished_upstream': counts[int(best['donor_function'])]['unfinished_upstream'],
                'gain_work_s': best['gain_work_s']})
        return filtered, force


def run(seed, arm):
    verify()
    row = next((x for x in json.loads(RESERVATION.read_text())['training'] if x['seed'] == seed), None)
    if row is None or arm not in ('f7', 'gate'):
        raise ValueError('unreserved seed or unknown arm')
    path = OUT / f's{seed}.{arm}.json.gz'
    if path.exists():
        raise FileExistsError(path)
    status = OUT / f's{seed}.{arm}.status.json'
    status.write_text(json.dumps({'state': 'running', 'seed': seed, 'arm': arm}) + '\n')
    original_scenario = donor.scenario
    original_recorder = capture.conversion_recorder.Recorder
    original_attach = capture.attach_trace
    old_out = donor.OUT
    holder = {}

    def scenario(requested):
        sc, sampler, initial = original_scenario(requested)
        if requested != seed or (int(sc.meta['trace_row']), int(sc.meta['trace_offset_min'])) != (row['trace_row'], row['trace_offset_min']):
            raise RuntimeError('trace mismatch')
        return sc, sampler, initial

    def record(*args, **kwargs):
        holder['recorder'] = AcceptedRecorder(*args, **kwargs)
        return holder['recorder']

    def attach(sim):
        transfers = original_attach(sim)
        events = holder['queue_events'] = []
        enqueue, relocate = sim._enqueue, sim.relocate
        def traced_enqueue(run, node):
            if sim.in_window(run.req.t_arr):
                events.append(('enqueue_attempt', int(run.req.id), int(run.task), int(run.f),
                               float(sim.now), int(node)))
            return enqueue(run, node)
        def traced_relocate(run, node):
            if sim.in_window(run.req.t_arr):
                events.append(('relocate', int(run.req.id), int(run.task), int(run.f),
                               float(sim.now), int(run.node), int(node)))
            return relocate(run, node)
        sim._enqueue, sim.relocate = traced_enqueue, traced_relocate
        return transfers

    def timeout(_sig, _frame):
        raise TimeoutError('45 minute cell limit')

    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(2700)
    donor.scenario = scenario
    donor.OUT = OUT
    started = time.monotonic()
    try:
        reference = donor.run_arm(seed, 'f7') if arm == 'f7' else gate._run_bottleneck_predictor(seed)
        capture.attach_trace = attach
        if arm == 'f7':
            captured = capture.run_reference(seed, 'f7', pilot=True)
            accepted = []
        else:
            capture.conversion_recorder.Recorder = record
            captured = capture.run_instrumented(seed, pilot=True)
            accepted = holder['recorder'].accepted
        a, b = reference, captured['result']
        for key in ('scenario', 'service_draw_hash', 'service_draw_count'):
            if a[key] != b[key]:
                raise RuntimeError(f'parity mismatch: {key}')
        for key in ('event_hash', 'n_arrived', 'n_completed', 'n_unfinished', 'avg_makespan', 'p50_makespan', 'p99_makespan'):
            if a['metrics'][key] != b['metrics'][key]:
                raise RuntimeError(f'parity mismatch: metrics.{key}')
        ids = [int(x[0]) for x in captured['request_log']]
        if len(set(ids)) != len(ids) or len(ids) != a['metrics']['n_completed'] or a['metrics']['n_unfinished']:
            raise RuntimeError('incomplete or duplicate measured cohort')
        if arm == 'gate' and len(accepted) != len(b['donor_policy']['successful_swaps']):
            raise RuntimeError('accepted conversion capture count mismatch')
        captured.update(study='f7-gated-trajectory-v1', seed=seed, arm=arm,
                        freeze_sha256=sha(FREEZE), accepted_observable=accepted,
                        queue_events=holder['queue_events'],
                        uninstrumented_parity=True, wall_s=time.monotonic()-started)
        tmp = path.with_suffix('.gz.tmp')
        with gzip.open(tmp, 'wt') as stream:
            json.dump(captured, stream, default=capture.json_default, allow_nan=False, separators=(',', ':'))
        tmp.replace(path)
        status.write_text(json.dumps({'state':'complete','seed':seed,'arm':arm,'wall_s':captured['wall_s']})+'\n')
        print(f'complete {seed} {arm}', flush=True)
    except BaseException as exc:
        status.write_text(json.dumps({'state':'failed','seed':seed,'arm':arm,'error':str(exc)})+'\n')
        raise
    finally:
        signal.alarm(0)
        donor.scenario = original_scenario
        donor.OUT = old_out
        capture.conversion_recorder.Recorder = original_recorder
        capture.attach_trace = original_attach


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('freeze'); sub.add_parser('verify')
    cell = sub.add_parser('run'); cell.add_argument('--seed', type=int, required=True); cell.add_argument('--arm', choices=('f7','gate'), required=True)
    args = parser.parse_args()
    if args.command == 'freeze': freeze()
    elif args.command == 'verify': verify(); print('freeze valid')
    else: run(args.seed, args.arm)


if __name__ == '__main__':
    main()
