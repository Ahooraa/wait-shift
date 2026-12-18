"""Reproduce the nine selected MapReduce branches, then change shuffle planning only."""
import argparse
import gzip
import json
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

import numpy as np

from dfps.dispatchers import _transfer
from testbed.diag import congestion_branch_trace as trace
from testbed.diag.mover_history import MoverHistory

src = trace.study.source
OUT = src.BASE / 'shuffle-routing-diagnostic-v1'
PROTOCOL = src.ROOT / 'knowledge/synthesis/shuffle-routing-diagnostic.md'
F, JOIN, MAPS = 2, 4, (1, 2, 3)


def choose(s, wf, plan, assigned):
    """Use only the current plan and live counts. Include each outstanding join once."""
    free = s.esc - s.storage_used
    for task, node in plan.items():
        if task != JOIN:
            free[node] -= wf.input_total(task)
    ks = np.flatnonzero((s.cnt[F] > 0) & (free >= wf.input_total(JOIN) - 1e-9))
    if not len(ks):
        return plan[JOIN]
    transfer = _transfer(s, ks, [(plan[p], wf.ss[p, JOIN]) for p in MAPS])
    def score(i):
        k = int(ks[i])
        n = s.cnt[F, k]
        busy = n - s._late_idle[k][F]
        return (transfer[i] + s.exec_time[F]*(assigned[k]+busy+1)/n, k != plan[JOIN], k)
    return int(ks[min(range(len(ks)), key=score)])


class Observer:
    def __init__(self, sim, corrected):
        self.sim = sim
        self.corrected = corrected
        self.active = False
        self.assigned = [0]*sim.N
        self.tasks = {}
        self.layouts = []
        self.pending = {}
        self.map_moves = 0
        self.attach()

    def attach(self):
        s = self.sim
        assert s.late_bind and not s.join_bind and s.dispatcher.__name__ == 'queue_aware_roots'
        wf = s.sc.workflows[0]
        assert list(wf.parents[JOIN]) == list(MAPS) and wf.ft[JOIN] == F
        dispatch, bind, enqueue = s.dispatcher, s._late_bind, s._enqueue
        start, move, apply = s._start, s.relocate, s.apply_placement

        def plan(sim, req):
            result = dispatch(sim, req)
            if result is None:
                return None
            initial = result[JOIN]
            if self.active and self.corrected:
                result[JOIN] = choose(s, req.wf, result, self.assigned)
            k = result[JOIN]
            assert req.id not in self.tasks
            self.tasks[req.id] = dict(plan_t=s.now, arrival=req.t_arr, original=initial, plan=k,
                maps=[result[t] for t in MAPS], actual_maps=[None]*3,
                count=int(s.cnt[F,k]), outstanding=self.assigned[k], queue=len(s.queue[k][F]),
                late=[], moves=[], enqueues=[])
            self.pending[req.id] = k
            self.assigned[k] += 1
            return result

        def late(req, wf, task, node):
            before = [req.plan[t] for t in wf.children[task]]
            result = bind(req, wf, task, node)
            for t, original in zip(wf.children[task], before):
                if (t in MAPS or t == JOIN) and req.plan[t] != original:
                    self.tasks[req.id]['late'].append((s.now, t, original, req.plan[t]))
                    assert t != JOIN, 'join behavior changed'
            return result

        def enq(run, node):
            if run.task == JOIN:
                assert self.pending[run.req.id] == node
                self.tasks[run.req.id]['enqueues'].append(
                    (s.now, node, len(s.queue[node][F]), int(s.cnt[F,node]),
                     sum(v[F] for k,v in enumerate(s._late_idle) if k != node), s._late_idle[node][F]))
            return enqueue(run, node)

        def relocate(run, dest):
            if run.task in MAPS:
                self.map_moves += 1
            if run.task == JOIN:
                k = run.node
                assert self.pending[run.req.id] == k
                self.tasks[run.req.id]['moves'].append((s.now, k, dest, len(s.queue[k][F]),
                    len(s.queue[dest][F]), s._matched_history._applying_mover))
                self.assigned[k] -= 1
                self.assigned[dest] += 1
                self.pending[run.req.id] = dest
            return move(run, dest)

        def started(ins, run):
            if run.task in MAPS:
                self.tasks[run.req.id]['actual_maps'][run.task-1] = ins.node
            if run.task == JOIN:
                assert self.pending.pop(run.req.id) == ins.node
                self.assigned[ins.node] -= 1
                assert self.assigned[ins.node] >= 0
                self.tasks[run.req.id].update(start=s.now, node=ins.node, first=run.t_first,
                    n_moves=run.n_moves, replicas=int(s.cnt[F, ins.node]))
            return start(ins, run)

        def placement(x):
            self.layouts.append((s.now, np.asarray(x)[:,F].tolist()))
            return apply(x)

        s.dispatcher, s._late_bind, s._enqueue = plan, late, enq
        s._start, s.relocate, s.apply_placement = started, relocate, placement


def branch(state, i, arm, stamp):
    w = state['window']
    row, seed = w['row'], w['seed']
    key = f'{arm}-{row}-{i}'
    dest = OUT / (key+'.json')
    detail = OUT / (key+'.jsonl.gz')
    if dest.exists():
        saved = src.read(dest)
        assert saved['stamp'] == stamp and src.sha(detail) == saved['detail_hash']
        return key, saved['p99']
    bank = src.read(src.SOURCE/f'banks/s{seed}.json')['bank']
    ref = src.read(trace.study.OUT/f's{seed}.json')['records'][i]
    init0, obs0 = trace.old.init_sim, trace.old.observed_state
    observer = None

    def init(*args, **kwargs):
        nonlocal observer
        sim, adj = init0(*args, **kwargs)
        hist = MoverHistory()
        hist.attach(sim, adj)
        sim._matched_history = hist
        observer = Observer(sim, arm == 'corrected')
        return sim, adj

    def observe(sim, *args, **kwargs):
        result = obs0(sim, *args, **kwargs)
        result['mover_history'] = sim._matched_history.snapshot(sim)
        assert not observer.active and sim.now == bank['observation']['time'] == 192.
        observer.active = True
        return result

    cpu = time.process_time()
    with patch.object(trace.old, 'init_sim', init), patch.object(trace.old, 'observed_state', observe):
        result = trace.near.replay_candidate('660.map-reduce', seed, w['demand'], w['decision'],
                                             bank, state['layouts'][i], i)
    assert observer.active and result['hashes'] == ref['hashes']
    assert not observer.pending and not any(observer.assigned)
    m = result['metrics']
    if arm == 'native':
        assert result['p99_s'] == ref['p99_s'] and m['event_hash'] == ref['metrics']['event_hash']
        assert m['n_moved'] == ref['metrics']['n_moved']
    s = observer.sim
    for req, t, latency, _ in s.request_log:
        d = observer.tasks[req]
        assert t == d['arrival'] and len(d['moves']) == d['n_moves']
        assert None not in d['actual_maps']
        d['latency'] = latency
    with gzip.open(detail, 'wt', compresslevel=2) as f:
        for req, d in observer.tasks.items():
            f.write(json.dumps(dict(id=req, **d), default=int, separators=(',',':'))+'\n')
    src.save(dest, dict(stamp=stamp, hashes=result['hashes'], metrics=m, p99=result['p99_s'],
        detail_hash=src.sha(detail), wall=result['wall_s'], cpu=time.process_time()-cpu,
        layouts=observer.layouts, map_moves=observer.map_moves,
        shuffle_moves=sum(len(t['moves']) for t in observer.tasks.values()),
        cross_host_mb=float(getattr(s, '_tr_cross_host_mb', 0))))
    return key, result['p99_s']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=['freeze','native','corrected'])
    parser.add_argument('--workers', type=int, default=3)
    args = parser.parse_args()
    states = trace.verify()['states']
    manifest = OUT/'freeze.json'
    files = [Path(__file__), trace.OUT/'registration-amended.json', src.ROOT/'dfps/dispatchers.py',
             src.ROOT/'dfps/root_routing.py', src.ROOT/'dfps/sim.py']
    jobs = [(s, i) for s in states for i in trace.CHOICES[s['window']['row']]]
    for s in states:
        seed = s['window']['seed']
        files.extend([src.SOURCE/f'banks/s{seed}.json',trace.study.OUT/f's{seed}.json'])
    hashes = {str(f.relative_to(src.ROOT)):src.sha(f) for f in files}
    if args.stage == 'freeze':
        OUT.mkdir(exist_ok=False)
        src.save(manifest, dict(files=hashes, protocol=PROTOCOL.read_text(), choices=trace.CHOICES))
        return
    reg = src.read(manifest)
    assert reg['files'] == hashes and PROTOCOL.read_text().startswith(reg['protocol'])
    stamp = src.sha(manifest)
    if args.stage == 'corrected':
        for s, i in jobs:
            if not (OUT/f"native-{s['window']['row']}-{i}.json").exists():
                raise RuntimeError("Complete all native replays first")
            branch(s, i, "native", stamp)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for future in as_completed([pool.submit(branch, s, i, args.stage, stamp) for s,i in jobs]):
            print(future.result(), flush=True)


if __name__ == '__main__':
    main()
