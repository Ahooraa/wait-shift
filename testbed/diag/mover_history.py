"""Capture pre-decision mover and queue observations without changing decisions."""
from collections import deque


class MoverHistory:
    def __init__(self, horizon_s=60.0):
        if horizon_s <= 0:
            raise ValueError('horizon_s must be positive')
        self.horizon_s = float(horizon_s)
        self.samples = deque()
        self.moves = deque()
        self._pending = None
        self._applying_mover = False
        self.total_moves = 0

    def _trim(self, now):
        cutoff = now - self.horizon_s
        while self.samples and self.samples[0]['time'] < cutoff:
            self.samples.popleft()
        while self.moves and self.moves[0]['time'] < cutoff:
            self.moves.popleft()

    def sample(self, sim):
        now = float(sim.now)
        self._trim(now)
        self.samples.append({'time': now, 'queues': [[len(q) for q in node] for node in sim.queue]})

    def attach(self, sim, adjuster):
        """Record queue depths at mover callbacks and actual applied relocations."""
        original_step = adjuster.rebalance_step
        original_relocate = sim.relocate
        original_apply = sim.apply_solution
        def step(current, *args, **kwargs):
            self.sample(current)
            result = original_step(current, *args, **kwargs)
            self._pending = result
            return result
        def apply(solution):
            self._applying_mover = solution is self._pending and solution is not None
            try:
                return original_apply(solution)
            finally:
                self._applying_mover = False
                self._pending = None
        def relocate(run, destination, *args, **kwargs):
            source, function, previous = int(run.node), int(run.f), int(run.n_moves)
            result = original_relocate(run, destination, *args, **kwargs)
            if self._applying_mover and source != int(destination):
                self.total_moves += 1
                self.moves.append({'time': float(sim.now), 'function': function, 'source': source,
                                   'destination': int(destination), 'repeat': previous > 0})
            return result
        adjuster.rebalance_step = step
        sim.apply_solution = apply
        sim.relocate = relocate

    def snapshot(self, sim):
        self._trim(float(sim.now))
        return {'horizon_s': self.horizon_s, 'time': float(sim.now),
                'queue_samples': list(self.samples), 'moves': list(self.moves),
                'sampling': 'mover callbacks; actual applied relocations'}
