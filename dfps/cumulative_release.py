"""Frozen development policy: bounded, time-limited warm-replica releases at F7 re-layouts.

Registration: knowledge/synthesis/f7-cumulative-release-policy.md.
Only observed state and F7's own past-only rate estimate are used.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .solution import IDLE


@dataclass(frozen=True)
class Hold:
    ceiling: int
    expires: float


class CumulativeRelease:
    takes_rates = True

    def __init__(self, budget=12, per_callback=4, retention_s=180.0):
        self.budget = int(budget)
        self.per_callback = int(per_callback)
        self.retention_s = float(retention_s)
        self.holds: dict[tuple[int, int], Hold] = {}
        self.log: list[dict] = []
        self.peak_holds = 0
        self.safety_exits = 0
        self.expiries = 0

    @staticmethod
    def _need(rate, mean_service):
        return max(1, math.ceil(max(0.0, float(rate)) * float(mean_service) / 0.8 - 1e-12))

    @staticmethod
    def _queued(sim, f):
        return sum(len(sim.queue[k][f]) for k in range(sim.N))

    @staticmethod
    def _idle_removable(sim, k, f):
        if f in sim.pending_add[k]:
            return False
        if any(ins.swap_to is not None for row in sim.inst[k] for ins in row if ins.swap_to == f):
            return False
        if any(ins.swap_to is not None for ins in sim.inst[k][f]):
            return False
        return any(ins.state == IDLE and ins.run is None for ins in sim.inst[k][f])

    def __call__(self, sim, proposal, wf_rate, lam_f):
        raw = np.asarray(proposal, dtype=int)
        target = raw.copy()
        now = float(sim.now)
        rates = np.asarray(lam_f, dtype=float)
        mean = np.asarray(sim.exec_time, dtype=float)
        need = np.array([self._need(rates[f], mean[f]) for f in range(sim.F)], dtype=int)
        exits = []
        suppressed = []
        for key, hold in list(self.holds.items()):
            k, f = key
            cause = ("expired" if now + 1e-9 >= hold.expires else
                     "pressure" if self._queued(sim, f) or int(raw[:, f].sum()) <= need[f] else None)
            if cause:
                del self.holds[key]
                exits.append((k, f, cause))
                if cause == "expired":
                    self.expiries += 1
                else:
                    self.safety_exits += 1
                continue
            target[k, f] = min(int(target[k, f]), hold.ceiling)
            if target[k, f] < raw[k, f]:
                suppressed.append((k, f))
        selected = []
        remaining = min(self.per_callback, max(0, self.budget - len(self.holds)))
        for _ in range(remaining):
            options = []
            for k in range(sim.N):
                for f in range(sim.F):
                    if (k, f) in self.holds or target[k, f] != sim.cnt[f, k] or target[k, f] < 1:
                        continue
                    if self._queued(sim, f) or not self._idle_removable(sim, k, f):
                        continue
                    after = int(target[:, f].sum()) - 1
                    if after < need[f] + 1:
                        continue
                    options.append((-(after - need[f]), -float(sim.sc.fw[f]), k, f))
            if not options:
                break
            _, _, k, f = min(options)
            ceiling = int(target[k, f]) - 1
            target[k, f] = ceiling
            self.holds[(k, f)] = Hold(ceiling, now + self.retention_s)
            selected.append((k, f))
        assert len(self.holds) <= self.budget
        assert (target >= 0).all() and (target.sum(axis=0) >= 1).all()
        assert (target @ sim.sc.fw <= sim.sc.ecc + 1e-9).all()
        self.peak_holds = max(self.peak_holds, len(self.holds))
        self.log.append(dict(t=now, selected=selected, suppressed=suppressed, exits=exits,
                             active=len(self.holds), target_changed=not np.array_equal(target, raw)))
        return target
