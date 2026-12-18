"""Read-only DAG progress and time-binned resource observations for F7.

Samples describe the state immediately before events at a bin boundary.
Readiness events are outcome labels and must remain separate from snapshots.
"""
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import numpy as np

from dfps.sim import Sim
from dfps.solution import BUSY, COLD, IDLE
from testbed.diag.forecast_headroom_instrumentation import WorkflowObserver


class PlacementProgressObserver:
    def __init__(self, sim, bin_s=10.):
        if bin_s <= 0:
            raise ValueError('bin_s must be positive')
        self.sim = sim
        self.bin_s = float(bin_s)
        self.workflow = WorkflowObserver()
        self.samples = []
        self.decisions = []
        self.next_sample = float(sim.warmup)

    def _resources(self):
        s = self.sim
        queues = [[len(q) for q in row] for row in s.queue]
        counts = np.zeros((s.N, s.F, 3), dtype=int)
        for node, row in enumerate(s.inst):
            for f, instances in enumerate(row):
                for ins in instances:
                    counts[node, f, {IDLE: 0, BUSY: 1, COLD: 2}[ins.state]] += 1
        weights = np.asarray(s.sc.fw, float)
        capacity = np.asarray(s.sc.ecc, float)
        provisioned = counts.sum(2) @ weights
        busy = counts[:, :, 1] @ weights
        return dict(queues=queues, replicas_idle_busy_cold=counts.tolist(),
                    provisioned_capacity=provisioned.tolist(), busy_capacity=busy.tolist(),
                    node_capacity=capacity.tolist(),
                    busy_fraction=float(busy.sum() / capacity.sum()) if capacity.sum() else None)

    def before_event(self, time_s):
        # State still reflects the preceding event, including for skipped bins.
        while self.next_sample <= min(float(time_s), float(self.sim.duration)):
            self.samples.append(dict(time_s=self.next_sample, **self._resources()))
            self.next_sample += self.bin_s

    def decision(self):
        """Call at the placement callback before applying its action."""
        self.decisions.append(dict(time_s=float(self.sim.now),
                                   progress=self.workflow.snapshot(self.sim),
                                   **self._resources()))


@contextmanager
def observe_placement_progress(sim, bin_s=10.):
    observer = PlacementProgressObserver(sim, bin_s)
    observer.workflow.install(sim)
    with ExitStack() as stack:
        for name in dir(Sim):
            if not name.startswith('_ev_'):
                continue
            original = getattr(Sim, name)

            def wrapped(s, *args, _original=original):
                if s is sim:
                    observer.before_event(s.now)
                return _original(s, *args)

            stack.enter_context(patch.object(Sim, name, wrapped))
        # WorkflowObserver installs these two methods on the instance, which
        # take precedence over the class-level event wrappers above.
        for name in ('_ev_state', '_ev_done'):
            original = getattr(sim, name)

            def observed_event(*args, _original=original):
                observer.before_event(sim.now)
                return _original(*args)

            stack.enter_context(patch.object(sim, name, observed_event))
        yield observer
