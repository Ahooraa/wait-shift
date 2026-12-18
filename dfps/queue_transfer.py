"""Simple on-demand, task-ready queue-plus-transfer dispatcher for diagnostics."""
from __future__ import annotations

import numpy as np

from .solution import Sol, IDLE


class QueueTransferPolicy:
    """Choose each ready task's node by estimated service completion plus input transfer.

    Container creation and recycling are left to OnDemandSim. A node is considered
    immediately eligible if it already has the function or can fit it using free
    weighted capacity and currently idle containers of other functions.
    """

    mode = "ready"
    name = "Q+T-on-demand"

    def __init__(self):
        self.sim = None
        self.n_decisions = 0
        self.no_feasible = 0
        self.decision_ms = []
        self.blocked_since = {}
        self.deferral_s = {}

    def attach(self, sim):
        self.sim = sim

    def on_task_done(self, sim, run):
        """Satisfy the on-demand policy callback; dispatch decisions are stateless."""
        return None

    def _can_provision_now(self, sim, k, f):
        weights = sim.sc.fw
        used = float(np.dot(sim.cnt[:, k], weights))
        free = float(sim.ecc[k]) - used
        if getattr(sim, "_late_idle", None) is not None:
            idle = np.asarray(sim._late_idle, dtype=int).T
        else:
            idle = sim.idle
        reclaimable = float(np.dot(weights, idle[:, k])) - float(weights[f] * idle[f, k])
        return free + reclaimable >= float(weights[f]) - 1e-9

    @staticmethod
    def _transfer(sim, r, t, k):
        wf = r.wf
        if not wf.parents[t]:
            return sim.net.stt(wf.input_size, r.origin, k)
        return sum(sim.net.stt(wf.ss[(p, t)], r.plan[p], k) for p in wf.parents[t])

    def choose(self, sim, r, t):
        import time
        t0 = time.perf_counter()
        key = (int(r.id), int(t))
        wf, f = r.wf, int(r.wf.ft[t])
        need = float(wf.input_total(t))
        free_storage = sim.esc - sim.storage_used
        candidates = []
        sol = Sol(sim)
        for k in range(sim.N):
            if free_storage[k] < need - 1e-9:
                continue
            has_function = sim.cnt[f, k] > 0
            if not has_function and not self._can_provision_now(sim, k, f):
                continue
            ahead = sum(1 for run in sim.nq[k] if run.f == f)
            if has_function:
                service = sol.service_estimate(f, k, ahead)
            else:
                # No instance exists yet: allow the standard lifecycle to create
                # it now; account for its measured cold start and queued work.
                service = (float(sim.cold_start[f]) +
                           float(sim.exec_time[f]) * (ahead + 1))
            transfer = self._transfer(sim, r, t, k)
            candidates.append((service + transfer, transfer, k))
        self.n_decisions += 1
        self.decision_ms.append((time.perf_counter() - t0) * 1e3)
        if not candidates:
            self.no_feasible += 1
            self.blocked_since.setdefault(key, float(sim.now))
            return None
        if key in self.blocked_since:
            self.deferral_s[key] = max(0.0, float(sim.now) - self.blocked_since.pop(key))
        return min(candidates)[2]


def headroom_snapshot(sim, function, chosen_node, input_mb):
    """Describe idle replicas and present/future capacity at first enqueue."""
    f, chosen = int(function), int(chosen_node)
    weights = np.asarray(sim.sc.fw, dtype=float)
    idle = (np.asarray(sim._late_idle, dtype=int).T
            if getattr(sim, "_late_idle", None) is not None
            else np.asarray(sim.idle, dtype=int))
    free_storage = np.asarray(sim.esc - sim.storage_used, dtype=float)
    free_storage[chosen] += float(input_mb)  # a reroute would release this reservation
    storage_ok = free_storage >= float(input_mb) - 1e-9
    replicas = np.asarray(sim.cnt[f] > 0) & storage_ok
    idle_replicas_mask = (idle[f] > 0) & replicas
    idle_alternatives_mask = idle_replicas_mask.copy()
    idle_alternatives_mask[chosen] = False
    used = weights @ np.asarray(sim.cnt, dtype=float)
    free_weight = np.asarray(sim.sc.ecc, dtype=float) - used
    reclaimable = weights @ idle - weights[f] * idle[f]
    provisionable_mask = storage_ok & (free_weight + reclaimable >= weights[f] - 1e-9)
    possible_after_busy_mask = storage_ok & (np.asarray(sim.sc.ecc, dtype=float) >= weights[f] - 1e-9)
    eligible_replicas = np.flatnonzero(replicas).astype(int).tolist()
    idle_replicas = np.flatnonzero(idle_replicas_mask).astype(int).tolist()
    idle_alternatives = np.flatnonzero(idle_alternatives_mask).astype(int).tolist()
    provision_now = np.flatnonzero(provisionable_mask).astype(int).tolist()
    possible_after_busy = np.flatnonzero(possible_after_busy_mask).astype(int).tolist()
    if idle_alternatives:
        category = "idle_feasible_alternative"
    elif eligible_replicas:
        category = "replica_exists_but_busy_or_cold"
    elif provision_now:
        category = "can_create_or_recycle_now"
    elif possible_after_busy:
        category = "temporarily_capacity_blocked"
    else:
        category = "storage_or_capacity_blocked"
    return {
        "category": category,
        "eligible_replica_nodes": eligible_replicas,
        "idle_replica_nodes": idle_replicas,
        "idle_alternative_nodes": idle_alternatives,
        "provisionable_now_nodes": provision_now,
        "possible_after_busy_nodes": possible_after_busy,
        "local_idle": chosen in idle_replicas,
    }
