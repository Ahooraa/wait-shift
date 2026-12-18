"""Shared event-time queue and transfer accounting for simulator diagnostics."""
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from dfps.sim import Sim


class IntervalObserver:
    def __init__(self, sim, start, end):
        if end <= start:
            raise ValueError('empty observation interval')
        self.sim, self.start, self.end = sim, float(start), float(end)
        names = [x.rsplit('/', 1)[-1] for x in sim.sc.meta['function_names']]
        self.ids = {name: i for i, name in enumerate(names)}
        self.last = self.start
        self.queue_area = {name: 0. for name in self.ids}
        self.queue_max = {name: 0 for name in self.ids}
        self.active_area = 0.
        self.mb = {'same_node': 0., 'same_host': 0., 'cross_host': 0., 'relocated': 0.}

    def tick(self, now):
        t = min(self.end, max(self.start, float(now)))
        if t < self.last:
            return
        self.active_area += self.sim.active * (t - self.last)
        for name, f in self.ids.items():
            count = sum(len(self.sim.queue[k][f]) for k in range(self.sim.N))
            self.queue_area[name] += count * (t - self.last)
            if self.start <= now < self.end:
                self.queue_max[name] = max(self.queue_max[name], count)
        self.last = t

    def transfers(self, kind, a):
        if not self.start <= self.sim.now < self.end:
            return
        xl = self.sim.__dict__.get('_xl', [])
        if kind == 'state' and xl:
            entries = xl[-1:]
        elif kind == 'enqueue' and getattr(a, 'sizes', None) and len(xl) >= len(a.sizes):
            entries = xl[-len(a.sizes):]
        else:
            entries = []
        for src, dst, size in entries:
            category = 'same_node' if src == dst else ('same_host' if self.sim.net.hosts[src] == self.sim.net.hosts[dst] else 'cross_host')
            self.mb[category] += size
            if kind == 'enqueue' and src != dst:
                self.mb['relocated'] += size

    def result(self):
        self.tick(self.end)
        return {'start': self.start, 'end': self.end, 'active_request_seconds': self.active_area, 'queue_mean': {k: v / (self.end - self.start) for k, v in self.queue_area.items()},
                'queue_max': self.queue_max.copy(), 'transfer_mb': self.mb.copy()}


@contextmanager
def observe(observer):
    """Observe one simulator without changing its scheduling or accounting."""
    with ExitStack() as stack:
        for name in dir(Sim):
            if not name.startswith('_ev_'):
                continue
            original = getattr(Sim, name)
            def event(sim, *args, _original=original):
                if sim is observer.sim:
                    observer.tick(sim.now)
                return _original(sim, *args)
            stack.enter_context(patch.object(Sim, name, event))
        original_track = Sim._track_transfer
        def track(sim, kind, a):
            if sim is observer.sim:
                observer.transfers(kind, a)
            return original_track(sim, kind, a)
        stack.enter_context(patch.object(Sim, '_track_transfer', track))
        yield observer
