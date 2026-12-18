"""Independent, explicit task-to-container actions for online placement."""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
import heapq
import math
import time

import numpy as np

from .ondemand import OInstance, ORun, OnDemandSim
from .solution import BUSY, COLD, IDLE, Sol


@dataclass(frozen=True)
class PlacementAction:
    """One online action; ids identify resources that the decision reserves."""

    kind: str
    node: int | None = None
    container_id: int | None = None
    victim_ids: tuple[int, ...] = ()


class QueueTransferActionPolicy:
    """Score feasible container actions by predicted finish time and input transfer.

    All score terms are seconds. Recycle actions include an estimate of queued
    work displaced from the evicted function. The policy does not call F7.
    """

    mode = "ready"
    name = "Q+T-explicit-actions"
    _ORDER = {"use_idle": 0, "queue_existing": 1, "create_free": 2, "recycle_idle": 3}

    def __init__(self, decision_observer=None):
        self.sim = None
        self.n_decisions = 0
        self.action_counts = Counter()
        self.decision_ms = []
        self.decision_observer = decision_observer
        self.last_decision = None

    def attach(self, sim):
        self.sim = sim

    def on_task_done(self, sim, run):
        return None

    def _existing_score(self, sim, f, k, transfer, ahead, sol):
        service = sol.service_estimate(f, k, ahead)
        score = max(transfer, service)
        queue_wait = max(0.0, service - float(sim.exec_time[f]) - transfer)
        return score, service, queue_wait, 0.0

    def _after_choice(self, sim, f, k):
        return None

    @staticmethod
    def _transfer(sim, r, t, k):
        wf = r.wf
        if not wf.parents[t]:
            return sim.net.stt(wf.input_size, r.origin, k)
        return sum(sim.net.stt(wf.ss[(p, t)], r.plan[p], k) for p in wf.parents[t])

    @staticmethod
    def _free_weight(sim, k):
        return float(sim.ecc[k]) - float(np.dot(sim.sc.fw, sim.cnt[:, k]))

    @staticmethod
    def _idle_recyclable(sim, k, f):
        rows = []
        for g in range(sim.F):
            if g == f:
                continue
            for order, ins in enumerate(sim.inst[k][g]):
                if ins.state == IDLE and ins.run is None and id(ins) not in sim._action_pins:
                    # List order is stable across identical runs; object addresses are not.
                    rows.append((ins.last, ins.f, order, ins))
        return [row[3] for row in sorted(rows, key=lambda row: row[:3])]

    @staticmethod
    def _target_instance(sim, f, k):
        rows = [i for i in sim.inst[k][f] if i.state in (BUSY, COLD, IDLE)]
        if not rows:
            return None
        free_idle = [i for i in rows if i.state == IDLE and id(i) not in sim._action_pins]
        if free_idle:
            rows = free_idle
        def available(ins):
            if ins.state == IDLE:
                return sim.now
            return float(ins.warm_at if ins.state == COLD else ins.busy_until)
        order = {id(ins): j for j, ins in enumerate(sim.inst[k][f])}
        return min(rows, key=lambda ins: (available(ins), order[id(ins)]))

    @staticmethod
    def _victims_to_fit(sim, k, f):
        need = float(sim.sc.fw[f]) - QueueTransferActionPolicy._free_weight(sim, k)
        if need <= 1e-9:
            return ()
        chosen, freed = [], 0.0
        for ins in QueueTransferActionPolicy._idle_recyclable(sim, k, f):
            chosen.append(ins)
            freed += float(sim.sc.fw[ins.f])
            if freed >= need - 1e-9:
                return tuple(chosen)
        return ()

    @staticmethod
    def _victim_penalty(sim, k, victims):
        lost = Counter(ins.f for ins in victims)
        penalty = 0.0
        for g, n_lost in lost.items():
            qwork = float(sim.qcnt[g, k]) * float(sim.exec_time[g])
            remaining = max(0, int(sim.cnt[g].sum()) - n_lost)
            penalty += qwork / max(1, remaining)
        return penalty

    def _choose_action_plain(self, sim, r, t, start):
        """Original no-observer path, kept byte-for-byte in its decisions."""
        wf, f = r.wf, int(r.wf.ft[t])
        need_storage = float(wf.input_total(t))
        sol = Sol(sim)
        candidates = []
        for k in range(sim.N):
            if float(sim.esc[k] - sim.storage_used[k]) < need_storage - 1e-9:
                continue
            transfer = self._transfer(sim, r, t, k)
            instances = sim.inst[k][f]
            ahead = int(sim.qcnt[f, k]) + int(sim._action_pending[f, k])
            if instances:
                target = self._target_instance(sim, f, k)
                score, service, _, _ = self._existing_score(sim, f, k, transfer, ahead, sol)
                has_unpinned_idle = any(i.state == IDLE and i.run is None and id(i) not in sim._action_pins
                                        for i in instances)
                kind = "use_idle" if has_unpinned_idle else "queue_existing"
                candidates.append((score, transfer, self._ORDER[kind], k,
                                   PlacementAction(kind, k, id(target))))

            free = self._free_weight(sim, k)
            if free >= float(sim.sc.fw[f]) - 1e-9:
                score = max(transfer, float(sim.cold_start[f])) + float(sim.exec_time[f])
                candidates.append((score, transfer, self._ORDER["create_free"], k,
                                   PlacementAction("create_free", k)))
            else:
                victims = self._victims_to_fit(sim, k, f)
                if victims:
                    penalty = self._victim_penalty(sim, k, victims)
                    score = max(transfer, float(sim.cold_start[f])) + float(sim.exec_time[f]) + penalty
                    candidates.append((score, transfer, self._ORDER["recycle_idle"], k,
                                       PlacementAction("recycle_idle", k, None,
                                                       tuple(id(ins) for ins in victims))))

        self.n_decisions += 1
        self.decision_ms.append((time.perf_counter() - start) * 1e3)
        if not candidates:
            self.action_counts["wait"] += 1
            return PlacementAction("wait")
        action = min(candidates, key=lambda x: x[:4])[4]
        self.action_counts[action.kind] += 1
        self._after_choice(sim, f, int(action.node))
        return action

    def choose_action(self, sim, r, t):
        start = time.perf_counter()
        observer = self.decision_observer
        if observer is None:
            return self._choose_action_plain(sim, r, t, start)
        wf, f = r.wf, int(r.wf.ft[t])
        need_storage = float(wf.input_total(t))
        sol = Sol(sim)
        candidates = []
        node_rows = []
        candidate_rows = []
        for k in range(sim.N):
            storage_free = float(sim.esc[k] - sim.storage_used[k])
            free = self._free_weight(sim, k)
            instances = sim.inst[k][f]
            idle_f = sum(i.state == IDLE and i.run is None and id(i) not in sim._action_pins
                         for i in instances)
            cold_f = sum(i.state == COLD for i in instances)
            busy_f = sum(i.state == BUSY for i in instances)
            recyclable = self._idle_recyclable(sim, k, f) if observer is not None else ()
            recyclable_counts = Counter(int(i.f) for i in recyclable)
            node_row = None
            if observer is not None:
                node_row = {
                    "node": int(k), "storage_free_mb": storage_free,
                    "storage_required_mb": need_storage,
                    "weighted_free": float(free), "weighted_required": float(sim.sc.fw[f]),
                    "function_replicas": int(len(instances)), "idle_replicas": int(idle_f),
                    "cold_replicas": int(cold_f), "busy_replicas": int(busy_f),
                    "queued_same_function": int(sim.qcnt[f, k]),
                    "reserved_same_function": int(sim._action_pending[f, k]),
                    "recyclable_idle_counts_by_function": dict(recyclable_counts),
                    "recyclable_idle_weight": float(sum(float(sim.sc.fw[g]) * n
                                                          for g, n in recyclable_counts.items())),
                }
                node_rows.append(node_row)
            if storage_free < need_storage - 1e-9:
                if node_row is not None:
                    node_row["rejection"] = "input_storage"
                continue
            transfer = self._transfer(sim, r, t, k)
            ahead = int(sim.qcnt[f, k]) + int(sim._action_pending[f, k])
            if instances:
                target = self._target_instance(sim, f, k)
                score, service, queue_wait, arrivals = self._existing_score(
                    sim, f, k, transfer, ahead, sol)
                has_unpinned_idle = idle_f > 0
                kind = "use_idle" if has_unpinned_idle else "queue_existing"
                candidates.append((score, transfer, self._ORDER[kind], k,
                                   PlacementAction(kind, k, id(target))))
                if candidate_rows is not None:
                    candidate_rows.append({
                        "kind": kind, "node": int(k),
                        "predicted_finish_s": float(score),
                        "transfer_s": float(transfer), "service_estimate_s": float(service),
                        "predicted_queue_wait_s": float(queue_wait),
                        "projected_arrivals_during_transfer": float(arrivals),
                        "execution_estimate_s": float(sim.exec_time[f]),
                    })

            if free >= float(sim.sc.fw[f]) - 1e-9:
                score = max(transfer, float(sim.cold_start[f])) + float(sim.exec_time[f])
                candidates.append((score, transfer, self._ORDER["create_free"], k,
                                   PlacementAction("create_free", k)))
                if candidate_rows is not None:
                    candidate_rows.append({
                        "kind": "create_free", "node": int(k),
                        "predicted_finish_s": float(score), "transfer_s": float(transfer),
                        "cold_start_s": float(sim.cold_start[f]),
                        "predicted_queue_wait_s": 0.0,
                        "execution_estimate_s": float(sim.exec_time[f]), "recycle_penalty_s": 0.0,
                        "projected_arrivals_during_transfer": 0.0,
                    })
            else:
                victims = self._victims_to_fit(sim, k, f)
                if victims:
                    penalty = self._victim_penalty(sim, k, victims)
                    score = max(transfer, float(sim.cold_start[f])) + float(sim.exec_time[f]) + penalty
                    candidates.append((score, transfer, self._ORDER["recycle_idle"], k,
                                       PlacementAction("recycle_idle", k, None,
                                                       tuple(id(ins) for ins in victims))))
                    if candidate_rows is not None:
                        candidate_rows.append({
                            "kind": "recycle_idle", "node": int(k),
                            "predicted_finish_s": float(score), "transfer_s": float(transfer),
                            "cold_start_s": float(sim.cold_start[f]),
                            "predicted_queue_wait_s": 0.0,
                            "execution_estimate_s": float(sim.exec_time[f]),
                            "recycle_penalty_s": float(penalty),
                            "projected_arrivals_during_transfer": 0.0,
                            "victim_function_counts": dict(Counter(int(i.f) for i in victims)),
                        })
                elif node_row is not None:
                    node_row["rejection"] = "weighted_capacity_no_recyclable_idle_fit"
            if node_row is not None and "rejection" not in node_row:
                node_row["rejection"] = None

        self.n_decisions += 1
        self.decision_ms.append((time.perf_counter() - start) * 1e3)
        if not candidates:
            self.action_counts["wait"] += 1
            action = PlacementAction("wait")
            choice = {"function": f, "time": float(sim.now),
                      "request_id": int(r.id), "task_id": int(t),
                      "selected": {"kind": "wait", "node": None,
                                   "predicted_finish_s": None},
                      "nodes": node_rows, "candidates": candidate_rows}
            self.last_decision = choice
            if observer is not None:
                observer(sim, r, t, choice)
            return action
        best = min(candidates, key=lambda x: x[:4])
        action = best[4]
        self.action_counts[action.kind] += 1
        self._after_choice(sim, f, int(action.node))
        choice = {"function": f, "time": float(sim.now),
                  "request_id": int(r.id), "task_id": int(t),
                  "selected": {"kind": action.kind, "node": int(action.node),
                               "predicted_finish_s": float(best[0])},
                  "nodes": node_rows, "candidates": candidate_rows}
        self.last_decision = choice
        if observer is not None:
            observer(sim, r, t, choice)
        return action

    def stats(self):
        a = np.asarray(self.decision_ms, dtype=float)
        return {
            "decisions": int(self.n_decisions),
            "actions": dict(self.action_counts),
            "decision_ms_mean": float(a.mean()) if a.size else 0.0,
            "decision_ms_p95": float(np.percentile(a, 95)) if a.size else 0.0,
            "decision_ms_max": float(a.max()) if a.size else 0.0,
        }


class ProjectedCompletionActionPolicy(QueueTransferActionPolicy):
    """Past-only queue projection through the task's input-transfer interval.

    Recent committed choices estimate node/function arrivals. The projected
    queue is replayed from current instance availability through those arrivals;
    the candidate task joins only once all parallel input transfers complete.
    """

    name = "Q+T-projected-completion"

    def __init__(self, decision_observer=None, history_window_s=60.0):
        super().__init__(decision_observer=decision_observer)
        self.history_window_s = float(history_window_s)
        if self.history_window_s <= 0:
            raise ValueError("history_window_s must be positive")
        self._placed_at = defaultdict(deque)

    @staticmethod
    def _transfer(sim, r, t, k):
        """Input readiness is the last of parallel input-state transfers."""
        wf = r.wf
        if not wf.parents[t]:
            return sim.net.stt(wf.input_size, r.origin, k)
        return max((sim.net.stt(wf.ss[(p, t)], r.plan[p], k)
                    for p in wf.parents[t]), default=0.0)

    def _existing_score(self, sim, f, k, transfer, ahead, sol):
        mu = float(sim.exec_time[f])
        available = [float(x[0]) for x in sim.live_availability(f, k)]
        if not available:
            return float("inf"), float("inf"), float("inf"), 0.0
        heapq.heapify(available)
        for _ in range(int(ahead)):
            heapq.heappush(available, heapq.heappop(available) + mu)

        history = self._placed_at[(int(f), int(k))]
        cutoff = float(sim.now) - self.history_window_s
        while history and history[0] < cutoff:
            history.popleft()
        denom = min(self.history_window_s, max(1.0, float(sim.now)))
        rate = len(history) / denom
        expected = rate * max(0.0, float(transfer))
        if expected > 0.0:
            n_virtual = int(math.ceil(expected))
            for j in range(n_virtual):
                work_fraction = min(1.0, expected - j)
                if work_fraction <= 0.0:
                    continue
                arrival_t = float(transfer) * (j + 0.5) / n_virtual
                free_at = heapq.heappop(available)
                heapq.heappush(available, max(free_at, arrival_t) + mu * work_fraction)

        start = max(float(transfer), heapq.heappop(available))
        finish = start + mu
        return finish, finish, max(0.0, start - float(transfer)), expected

    def _after_choice(self, sim, f, k):
        self._placed_at[(int(f), int(k))].append(float(sim.now))

    def stats(self):
        out = super().stats()
        out["history_window_s"] = self.history_window_s
        return out


class ActionOnDemandSim(OnDemandSim):
    """On-demand simulator that executes policy-selected actions explicitly.

    The existing OnDemandSim remains untouched for all prior baselines. Chosen
    resources are pinned from decision time through task start so concurrent
    state transfers cannot invalidate a create, recycle, or idle-use decision.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._action_pins = {}       # container id -> set of (request id, task id)
        self._action_order = {}      # container id -> FIFO action owners
        self._action_for_task = {}   # (request id, task id) -> instance
        self._action_node_for_task = {}
        self._action_pending = np.zeros((self.F, self.N), dtype=int)

    def _pin(self, ins, key):
        self._action_pins.setdefault(id(ins), set()).add(key)
        order = self._action_order.setdefault(id(ins), [])
        if key not in order:
            order.append(key)

    def _unpin(self, ins, key):
        owners = self._action_pins.get(id(ins))
        if owners is not None:
            owners.discard(key)
            if not owners:
                self._action_pins.pop(id(ins), None)
        order = self._action_order.get(id(ins))
        if order is not None:
            if key in order:
                order.remove(key)
            if not order:
                self._action_order.pop(id(ins), None)

    def _decide(self, r, t):
        action = self.policy.choose_action(self, r, t)
        if not isinstance(action, PlacementAction):
            raise TypeError("action policy must return PlacementAction")
        if action.kind == "wait":
            return False
        k = int(action.node)
        if not 0 <= k < self.N:
            raise ValueError(f"invalid action node {k}")
        wf, f, key = r.wf, int(r.wf.ft[t]), (int(r.id), int(t))
        need_storage = float(wf.input_total(t))
        if float(self.esc[k] - self.storage_used[k]) < need_storage - 1e-9:
            raise RuntimeError("policy selected an action without input-storage capacity")
        ins = self._commit_action(action, f, k, key)
        r.plan[t], r.dec[t] = k, action
        self._action_node_for_task[key] = k
        if ins is not None:
            self._action_for_task[key] = ins
            self._pin(ins, key)
            self._action_pending[f, k] += 1
        self.storage_used[k] += need_storage
        if not wf.parents[t]:
            srcs = [(r.origin, wf.input_size)]
        else:
            srcs = [(r.plan[p], wf.ss[(p, t)]) for p in wf.parents[t]]
        for node, size in srcs:
            self._at(self.now + self._stt(size, node, k), "state", r, t)
        return True

    def _commit_action(self, action, f, k, key):
        if action.kind == "queue_existing":
            if not self.inst[k][f]:
                raise RuntimeError("queue_existing requires a resident replica")
            ins = next((i for i in self.inst[k][f] if id(i) == action.container_id), None)
            if ins is None:
                raise RuntimeError("queue action's selected replica disappeared")
            return ins
        if action.kind == "use_idle":
            ins = next((i for i in self.inst[k][f] if id(i) == action.container_id and
                        i.state == IDLE and i.run is None), None)
            if ins is None:
                raise RuntimeError("use_idle requires the selected idle replica")
            return ins
        if action.kind == "create_free":
            if float(self.ecc[k]) - float(np.dot(self.sc.fw, self.cnt[:, k])) < float(self.sc.fw[f]) - 1e-9:
                raise RuntimeError("create_free action does not fit weighted capacity")
            return self._create_reserved(f, k)
        if action.kind == "recycle_idle":
            victims = []
            ids = set(action.victim_ids)
            for g in range(self.F):
                for i in self.inst[k][g]:
                    if id(i) in ids:
                        victims.append(i)
            if len(victims) != len(ids) or any(i.state != IDLE or i.run is not None or i.f == f for i in victims):
                raise RuntimeError("recycle_idle action's victims are not recyclable")
            freed = sum(float(self.sc.fw[i.f]) for i in victims)
            current_free = float(self.ecc[k]) - float(np.dot(self.sc.fw, self.cnt[:, k]))
            if current_free + freed < float(self.sc.fw[f]) - 1e-9:
                raise RuntimeError("recycle_idle action does not free enough weighted capacity")
            for i in victims:
                self.inst[k][i.f].remove(i)
                self.idle[i.f, k] -= 1
                self.cnt[i.f, k] -= 1
                self.tot[k] -= 1
                self.n_recycled += 1
            return self._create_reserved(f, k)
        raise ValueError(f"unknown placement action {action.kind!r}")

    def _create_reserved(self, f, k):
        ins = OInstance(f, k, COLD, self.now + self.cold_start[f])
        self.inst[k][f].append(ins)
        self.cnt[f, k] += 1
        self.tot[k] += 1
        self.cold_starts_total += 1
        if self.in_window(self.now):
            self.cold_starts += 1
        self._at(ins.warm_at, "warm", ins, ins.token)
        return ins

    def _ev_state(self, r, task, c):
        r.pending[task] -= 1
        if r.pending[task] == 0:
            run = ORun(r, task, r.plan[task])
            run.t_ready, run.dec = r.tready[task], r.dec.get(task)
            run.t_enq = self.now
            self.nq[run.node].append(run)
            self.qcnt[run.f, run.node] += 1
            self._try_node(run.node)

    def _acquire(self, k, run):
        action = run.dec
        if not isinstance(action, PlacementAction):
            return super()._acquire(k, run)
        key = (int(run.req.id), int(run.task))
        ins = self._action_for_task.get(key)
        if ins is not None:
            if ins not in self.inst[k][run.f]:
                raise RuntimeError("reserved action container moved before task start")
            order = self._action_order.get(id(ins), [])
            if order and order[0] != key:
                return False
            if ins.state == IDLE and ins.run is None:
                self._action_for_task.pop(key, None)
                self._unpin(ins, key)
                self._action_pending[run.f, k] -= 1
                self._action_node_for_task.pop(key, None)
                self.idle[run.f, k] -= 1
                self.occ[k] += 1
                self.occf[run.f, k] += 1
                self._start(ins, run)
                return None
            if ins.state == COLD and ins.run is None:
                self._action_for_task.pop(key, None)
                self._unpin(ins, key)
                self._action_pending[run.f, k] -= 1
                self._action_node_for_task.pop(key, None)
                ins.run = run
                self.occ[k] += 1
                self.occf[run.f, k] += 1
                return None
            # A queue-existing action waits for its pinned busy replica; other
            # action waits until earlier decisions queued against the same
            # container have had their turn. This also covers a selected idle
            # replica whose input state arrives after a later decision's input.
            return False
        if action.kind == "queue_existing":
            ins = next((i for i in self.inst[k][run.f]
                        if i.state == IDLE and i.run is None and id(i) not in self._action_pins), None)
            if ins is not None:
                self.idle[run.f, k] -= 1
                self.occ[k] += 1
                self.occf[run.f, k] += 1
                self._start(ins, run)
                return None
            ins = next((i for i in self.inst[k][run.f]
                        if i.state == COLD and i.run is None and id(i) not in self._action_pins), None)
            if ins is not None:
                ins.run = run
                self.occ[k] += 1
                self.occf[run.f, k] += 1
                return None
            return False
        raise RuntimeError(f"action {action.kind!r} lost its reserved container")

    def _evict_choice(self, k, exclude=None):
        best, bkey = None, None
        for g in np.flatnonzero(self.idle[:, k]):
            if g == exclude:
                continue
            for ins in self.inst[k][g]:
                if ins.state == IDLE and ins.run is None and id(ins) not in self._action_pins:
                    key = (ins.last,) if self.evict_score is None else (float(self.evict_score[g]), ins.last)
                    if bkey is None or key < bkey:
                        best, bkey = ins, key
        return best

    def _ev_warm(self, ins, token, c):
        super()._ev_warm(ins, token, c)
        if self.waiting or self.wait_tasks:
            self._retry_waiting()

    def results(self):
        out = super().results()
        out["action_policy"] = self.policy.stats()
        out["action_pins_at_end"] = len(self._action_pins)
        return out
