"""Deterministic completion-time router for F7-managed replicas.

This replaces only root and existing single-parent late-binding destination
choices. F7 keeps sizing, placement/re-layout, request moving and lifecycle.
The score is a compact past-only estimate, not an oracle: count current queued
work and tracked in-flight tasks that will be ready by the candidate's input
arrival, evaluate the queue with the shared list-scheduling service estimate,
and do not let the projected start precede input readiness.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import hashlib
import json
from time import perf_counter
from pathlib import Path

import numpy as np

from .dispatchers import transfer_only
from .graph_set_router import (
    BOUNDED_CORRECTION_FEATURES, HierarchicalGraphSetCorrectionRanker,
    HierarchicalGraphSetOutcomeRanker,
    bounded_correction_candidate_rows, choose_bounded_finish_row,
    feasible_destinations, graph_inputs, rank_direct_outcome_rows,
    score_bounded_candidate_set, score_direct_outcome_candidate_set,
)
from .root_routing import queue_aware_roots
from .solution import BUSY, COLD, IDLE, Sol


FROZEN_INFERENCE_RULE = (
    "minimize the mean of predicted log mean and P99 ratios over all feasible "
    "candidates; ties by deterministic completion-time score, transfer, then "
    "node; no F7 route-score fallback"
)
FROZEN_CANDIDATE_FEATURES = [
    "normalized_node_index", "log1p_queue_now",
    "log1p_inflight_before_input_ready", "log1p_projected_wait_s",
    "log1p_transfer_ms", "log1p_input_ready_delay_s",
    "log1p_projected_finish_offset_s", "log1p_service_finish_offset_s",
]
FROZEN_FUNCTION_FEATURES = [
    "mean_exec_s", "cold_start_s", "CAP-W2_weight", "indegree", "outdegree",
]


def _root_plan_free_storage(sim, request, plan):
    """Return storage left after reserving the provisional non-root plan.

    The simulator has not committed any part of the current request's plan to
    ``storage_used`` yet. Root reservations must therefore be added only as
    the root decisions are made; crediting the provisional root destination
    here would count that storage twice and could admit an over-capacity plan.
    """
    free = np.asarray(sim.esc - sim.storage_used, dtype=float).copy()
    roots = set(map(int, request.wf.roots))
    for task, node in plan.items():
        task, node = int(task), int(node)
        if task in roots:
            continue
        if not 0 <= node < sim.N:
            raise RuntimeError("provisional plan contains an invalid node")
        free[node] -= float(request.wf.input_total(task))
    return free


def completion_candidate_features(candidate, decision_time, n_nodes):
    """Eight past-only features for one destination in a completion-time state.

    Feature order: normalized node index, log queue count, log in-flight count,
    log projected queue wait, log transfer milliseconds, log input-ready delay,
    log projected finish offset, and log queued-service finish offset.
    """
    now = float(decision_time)
    positive = lambda x: np.log1p(max(0.0, float(x)))
    return np.asarray([
        int(candidate["node"]) / max(1, int(n_nodes) - 1),
        positive(candidate["queue_now"]),
        positive(candidate["inflight_before_input_ready"]),
        positive(candidate["projected_wait_s"]),
        positive(float(candidate["transfer_s"]) * 1000.0),
        positive(float(candidate["input_ready_s"]) - now),
        positive(float(candidate["projected_finish_s"]) - now),
        positive(float(candidate["service_finish_if_queued_now_s"]) - now),
    ], dtype=np.float32)


class GraphSetCompletionScorer:
    """Load the frozen Graph–Set score model and rank a complete action set."""

    def __init__(self, scenario, checkpoint, metadata):
        import torch
        from .graph_set_router import GraphSetRouteRanker, graph_inputs

        self.torch = torch
        self.checkpoint = Path(checkpoint)
        self.metadata_path = Path(metadata)
        self.metadata = json.loads(self.metadata_path.read_text())
        h = hashlib.sha256(self.checkpoint.read_bytes()).hexdigest()
        if h != self.metadata.get("checkpoint_sha256"):
            raise RuntimeError("Graph–Set checkpoint checksum mismatch")
        if (self.metadata.get("training_only") is not True or
                self.metadata.get("evaluation_manifest_opened") is not False):
            raise RuntimeError("checkpoint metadata does not certify a training-only fit")
        architecture = self.metadata["architecture"]
        if (architecture.get("class") != "GraphSetRouteRanker" or
                architecture.get("outputs") != ["log_mean_ratio", "log_p99_ratio",
                                                 "joint_win_logit"]):
            raise RuntimeError("checkpoint architecture or output order is not registered")
        if self.metadata.get("inference_rule") != FROZEN_INFERENCE_RULE:
            raise RuntimeError("checkpoint inference rule differs from the frozen rule")
        if self.metadata.get("candidate_feature_order") != FROZEN_CANDIDATE_FEATURES:
            raise RuntimeError("checkpoint candidate feature order differs from the frozen rule")
        if self.metadata.get("function_feature_order") != FROZEN_FUNCTION_FEATURES:
            raise RuntimeError("checkpoint function feature order differs from the frozen rule")
        self.model = GraphSetRouteRanker(width=int(architecture["width"]))
        state = torch.load(self.checkpoint, map_location="cpu", weights_only=True)
        self.model.load_state_dict(state)
        self.model.eval()
        torch.set_num_threads(1)

        norm = self.metadata["normalization"]
        self.function_mean = torch.as_tensor(norm["function_mean"], dtype=torch.float32)
        self.function_std = torch.as_tensor(norm["function_std"], dtype=torch.float32)
        self.candidate_mean = np.asarray(norm["candidate_mean"], dtype=np.float32)
        self.candidate_std = np.asarray(norm["candidate_std"], dtype=np.float32)
        if (self.function_mean.shape != (5,) or self.function_std.shape != (5,) or
                self.candidate_mean.shape != (8,) or self.candidate_std.shape != (8,) or
                not torch.isfinite(self.function_mean).all() or
                not torch.isfinite(self.function_std).all() or
                not np.isfinite(self.candidate_mean).all() or
                not np.isfinite(self.candidate_std).all() or
                (self.function_std <= 0).any() or (self.candidate_std <= 0).any()):
            raise RuntimeError("checkpoint normalization parameters are invalid")
        functions, edges = graph_inputs(scenario)
        functions = (functions - self.function_mean) / self.function_std
        with torch.inference_mode():
            self.encoded = self.model.encode_functions(functions, edges)
        self.calls = 0
        self.inference_ms = []

    def rank(self, function, candidates, decision_time, n_nodes):
        if not candidates:
            raise RuntimeError("learned router received an empty feasible action set")
        started = perf_counter()
        raw = np.stack([completion_candidate_features(c, decision_time, n_nodes)
                        for c in candidates])
        features = (raw - self.candidate_mean) / self.candidate_std
        tensor = self.torch.as_tensor(features, dtype=self.torch.float32)
        with self.torch.inference_mode():
            scores = self.model.score_encoded(self.encoded, int(function), tensor).cpu().numpy()
        if scores.shape != (len(candidates), 3) or not np.isfinite(scores).all():
            raise RuntimeError("Graph–Set router produced invalid candidate scores")
        elapsed_ms = (perf_counter() - started) * 1000.0
        self.calls += 1
        self.inference_ms.append(elapsed_ms)
        rank = sorted(range(len(candidates)), key=lambda i: (
            float(0.5 * (scores[i, 0] + scores[i, 1])),
            float(candidates[i]["projected_finish_s"]),
            float(candidates[i]["transfer_s"]), int(candidates[i]["node"])))
        return int(candidates[rank[0]]["node"])

    def stats(self):
        x = np.asarray(self.inference_ms, dtype=float)
        return {"calls": self.calls,
                "inference_ms_mean": float(x.mean()) if len(x) else 0.0,
                "inference_ms_p95": float(np.percentile(x, 95)) if len(x) else 0.0,
                "checkpoint_sha256": self.metadata["checkpoint_sha256"]}


class GraphSetBoundedCorrectionScorer:
    """Hierarchical Graph–Set cost correction over projected finish times."""

    def __init__(self, scenario, checkpoint, metadata):
        import torch

        self.torch = torch
        self.checkpoint = Path(checkpoint)
        self.metadata_path = Path(metadata)
        self.metadata = json.loads(self.metadata_path.read_text())
        digest = hashlib.sha256(self.checkpoint.read_bytes()).hexdigest()
        if digest != self.metadata.get("checkpoint_sha256"):
            raise RuntimeError("bounded-correction checkpoint checksum mismatch")
        if (self.metadata.get("training_only") is not True or
                self.metadata.get("evaluation_manifest_opened") is not False):
            raise RuntimeError("checkpoint metadata is not certified training-only")
        arch = self.metadata.get("architecture", {})
        if (arch.get("class") != "HierarchicalGraphSetCorrectionRanker" or
                arch.get("outputs") != ["raw_bounded_finish_correction"] or
                arch.get("candidate_dim") != len(BOUNDED_CORRECTION_FEATURES)):
            raise RuntimeError("bounded-correction architecture metadata mismatch")
        self.bound_s = float(self.metadata["correction_bound_s"])
        if not np.isfinite(self.bound_s) or self.bound_s <= 0:
            raise RuntimeError("invalid bounded-correction scale")
        self.candidate_mean = np.asarray(
            self.metadata["normalization"]["candidate_mean"], dtype=np.float32)
        self.candidate_std = np.asarray(
            self.metadata["normalization"]["candidate_std"], dtype=np.float32)
        self.function_mean = np.asarray(
            self.metadata["normalization"]["function_mean"], dtype=np.float32)
        self.function_std = np.asarray(
            self.metadata["normalization"]["function_std"], dtype=np.float32)
        if (self.candidate_mean.shape != (len(BOUNDED_CORRECTION_FEATURES),) or
                self.candidate_std.shape != self.candidate_mean.shape or
                self.function_mean.shape != (5,) or self.function_std.shape != (5,) or
                not np.isfinite(self.candidate_mean).all() or
                not np.isfinite(self.candidate_std).all() or
                not np.isfinite(self.function_mean).all() or
                not np.isfinite(self.function_std).all() or
                (self.candidate_std <= 0).any() or (self.function_std <= 0).any()):
            raise RuntimeError("invalid bounded-correction normalization")
        self.model = HierarchicalGraphSetCorrectionRanker(
            width=int(arch["width"]), candidate_dim=int(arch["candidate_dim"]))
        self.model.load_state_dict(torch.load(
            self.checkpoint, map_location="cpu", weights_only=True))
        self.model.eval()
        torch.set_num_threads(1)
        functions, edges = graph_inputs(scenario)
        functions = (functions.numpy() - self.function_mean) / self.function_std
        with torch.inference_mode():
            self.encoded = self.model.encode_functions(
                torch.as_tensor(functions, dtype=torch.float32), edges)
        self.calls = 0
        self.inference_ms = []
        self.last_scoring = None

    @staticmethod
    def _node_state(sim, function, node):
        instances = sim.inst[int(node)][int(function)]
        idle = sum(i.state == IDLE and i.run is None for i in instances)
        busy = sum(i.state == BUSY for i in instances)
        cold = sum(i.state == COLD for i in instances)
        return {
            "replicas": int(sim.cnt[int(function), int(node)]),
            "idle": int(idle), "busy": int(busy), "cold": int(cold),
            "free_weight": max(0.0, float(sim.sc.ecc[int(node)] -
                                           sim.weighted_used(int(node)))),
            "free_storage_mb": max(0.0, float(sim.esc[int(node)] -
                                               sim.storage_used[int(node)])),
        }

    @staticmethod
    def _seconds_to_actions(sim, now):
        adjuster = getattr(sim, "adjuster", None)
        period = float(getattr(adjuster, "period", 4.0))
        epoch = float(getattr(adjuster, "epoch", 60.0))
        rem = float(now) % period if period > 0 else 0.0
        to_move = (period - rem) % period if period > 0 else 0.0
        next_dec = float(getattr(adjuster, "next_dec", now + epoch))
        return max(0.0, to_move), max(0.0, next_dec - float(now))

    @classmethod
    def candidate_rows_from_sim(cls, sim, function, source, candidates,
                                decision_time, router=None):
        """Build bounded-correction inputs from a live simulator decision state.

        This is shared by inference and training-trace capture. The complete
        feasible candidate set is retained; no candidate is removed here.
        """
        hosts = getattr(sim.net, "hosts", None)
        if hosts is None:
            raise RuntimeError("bounded Graph–Set router requires HOST-1")
        host_by_node = {int(k): int(hosts[k]) for k in range(sim.N)}
        nodes = sorted({int(c["node"]) for c in candidates})
        state_by_node = {k: cls._node_state(sim, function, k) for k in nodes}
        host_queue = {}
        for host in set(host_by_node.values()):
            host_queue[host] = sum(
                len(sim.queue[k][int(function)]) for k in range(sim.N)
                if host_by_node[k] == host)
        if router is None:
            router = getattr(sim, "router_policy", None)
        reservations = getattr(router, "_reservations", {})
        temporary = getattr(router, "_temporary", ())
        host_inflight = {}
        for candidate in candidates:
            node = int(candidate["node"])
            host = host_by_node[node]
            ready = float(candidate["input_ready_s"])
            count = sum(1 for item in reservations.values()
                        if int(item[0]) == int(function)
                        and host_by_node[int(item[1])] == host
                        and float(item[2]) <= ready + 1e-12)
            count += sum(1 for f, k, eta in temporary
                         if int(f) == int(function) and host_by_node[int(k)] == host
                         and float(eta) <= ready + 1e-12)
            host_inflight[node] = count
        to_move, to_relayout = cls._seconds_to_actions(sim, decision_time)
        rows = bounded_correction_candidate_rows(
            candidates, source_node=source, host_by_node=host_by_node,
            state_by_node=state_by_node, host_queue=host_queue,
            host_inflight=host_inflight, now_s=decision_time,
            seconds_to_move=to_move, seconds_to_relayout=to_relayout)
        return rows

    def rank_state(self, sim, function, source, candidates, decision_time, **_context):
        """Build live features through the shared path and return one feasible node."""
        from time import perf_counter

        if not candidates:
            raise RuntimeError("bounded Graph–Set scorer received an empty action set")
        started = perf_counter()
        rows = self.candidate_rows_from_sim(
            sim, function, source, candidates, decision_time)
        corrections = score_bounded_candidate_set(
            self.model, self.encoded, int(function), rows, self.bound_s,
            self.candidate_mean, self.candidate_std)
        chosen = choose_bounded_finish_row(rows, corrections, self.bound_s)
        corrected = [float(x) for x in
                     (np.asarray([r["projected_finish_s"] for r in rows]) +
                      np.clip(corrections, -self.bound_s, self.bound_s))]
        self.last_scoring = {
            "rows": rows, "corrections_s": corrections.tolist(),
            "corrected_finish_s": corrected, "chosen_node": int(chosen),
            "correction_bound_s": self.bound_s,
        }
        self.calls += 1
        self.inference_ms.append((perf_counter() - started) * 1000.0)
        return int(chosen)

    def stats(self):
        x = np.asarray(self.inference_ms, dtype=float)
        return {"calls": self.calls,
                "inference_ms_mean": float(x.mean()) if len(x) else 0.0,
                "inference_ms_p95": float(np.percentile(x, 95)) if len(x) else 0.0,
                "correction_bound_s": self.bound_s,
                "checkpoint_sha256": self.metadata["checkpoint_sha256"]}


class GraphSetDirectOutcomeScorer:
    """Use Graph–Set to rank destinations by predicted joint outcome utility."""

    name = "graph_set_direct_outcome"

    def __init__(self, scenario, checkpoint, metadata):
        import torch

        self.torch = torch
        self.checkpoint = Path(checkpoint)
        self.metadata_path = Path(metadata)
        self.metadata = json.loads(self.metadata_path.read_text())
        digest = hashlib.sha256(self.checkpoint.read_bytes()).hexdigest()
        if digest != self.metadata.get("checkpoint_sha256"):
            raise RuntimeError("direct-outcome checkpoint checksum mismatch")
        if (self.metadata.get("training_only") is not True or
                self.metadata.get("evaluation_manifest_opened") is not False):
            raise RuntimeError("direct-outcome checkpoint is not certified training-only")
        arch = self.metadata.get("architecture", {})
        if (arch.get("class") != "HierarchicalGraphSetOutcomeRanker" or
                arch.get("outputs") != ["joint_log_outcome_utility"] or
                arch.get("candidate_dim") != len(BOUNDED_CORRECTION_FEATURES)):
            raise RuntimeError("direct-outcome architecture metadata mismatch")
        if self.metadata.get("candidate_features") != list(BOUNDED_CORRECTION_FEATURES):
            raise RuntimeError("direct-outcome feature order differs from frozen metadata")
        if self.metadata.get("runtime_rule") != (
                "minimize predicted joint log outcome utility; ties by projected finish, "
                "transfer seconds, then node index; no F7 route-score fallback"):
            raise RuntimeError("direct-outcome runtime rule metadata mismatch")
        norm = self.metadata.get("normalization", {})
        self.candidate_mean = np.asarray(norm.get("candidate_mean"), dtype=np.float32)
        self.candidate_std = np.asarray(norm.get("candidate_std"), dtype=np.float32)
        self.function_mean = np.asarray(norm.get("function_mean"), dtype=np.float32)
        self.function_std = np.asarray(norm.get("function_std"), dtype=np.float32)
        if (self.candidate_mean.shape != (len(BOUNDED_CORRECTION_FEATURES),) or
                self.candidate_std.shape != self.candidate_mean.shape or
                self.function_mean.shape != (5,) or self.function_std.shape != (5,) or
                not np.isfinite(self.candidate_mean).all() or
                not np.isfinite(self.candidate_std).all() or
                not np.isfinite(self.function_mean).all() or
                not np.isfinite(self.function_std).all() or
                (self.candidate_std <= 0).any() or (self.function_std <= 0).any()):
            raise RuntimeError("invalid direct-outcome normalization")
        self.model = HierarchicalGraphSetOutcomeRanker(
            width=int(arch["width"]), candidate_dim=int(arch["candidate_dim"]))
        self.model.load_state_dict(torch.load(
            self.checkpoint, map_location="cpu", weights_only=True))
        self.model.eval()
        torch.set_num_threads(1)
        functions, edges = graph_inputs(scenario)
        functions = (functions.numpy() - self.function_mean) / self.function_std
        with torch.inference_mode():
            self.encoded = self.model.encode_functions(
                torch.as_tensor(functions, dtype=torch.float32), edges)
        self.calls = 0
        self.inference_ms = []
        self.last_scoring = None

    def rank_state(self, sim, function, source, candidates, decision_time, **_context):
        if not candidates:
            raise RuntimeError("direct-outcome scorer received an empty action set")
        started = perf_counter()
        rows = GraphSetBoundedCorrectionScorer.candidate_rows_from_sim(
            sim, function, source, candidates, decision_time)
        scores = score_direct_outcome_candidate_set(
            self.model, self.encoded, int(function), rows,
            self.candidate_mean, self.candidate_std)
        order = rank_direct_outcome_rows(rows, scores)
        chosen = int(rows[order[0]]["node"])
        self.last_scoring = {
            "rows": rows, "predicted_joint_utility": scores.tolist(),
            "chosen_node": chosen,
        }
        self.calls += 1
        self.inference_ms.append((perf_counter() - started) * 1000.0)
        return chosen

    def stats(self):
        x = np.asarray(self.inference_ms, dtype=float)
        return {"name": self.name, "calls": self.calls,
                "inference_ms_mean": float(x.mean()) if len(x) else 0.0,
                "inference_ms_p95": float(np.percentile(x, 95)) if len(x) else 0.0,
                "checkpoint_sha256": self.metadata["checkpoint_sha256"],
                "fallback_to_f7": False}


class CompletionTimeRouter:
    """Queue/transfer completion-time rule with an event-tracked inflight set."""

    name = "projected_completion_time"

    def __init__(self, *, on_decision=None, include_f7_candidate=False,
                 forced_decision=None, forced_node=None, learned_scorer=None):
        self.on_decision = on_decision
        self.include_f7_candidate = bool(include_f7_candidate)
        self.learned_scorer = learned_scorer
        self.requires_live_state = bool(
            learned_scorer is not None and
            getattr(learned_scorer, "requires_live_state", False))
        self.forced_decision = None if forced_decision is None else dict(forced_decision)
        self.forced_node = None if forced_node is None else int(forced_node)
        if (self.forced_decision is None) != (self.forced_node is None):
            raise ValueError("forced_decision and forced_node must be provided together")
        # A training-only counterfactual may force one exact, prefix-verified
        # decision while the learned scorer controls every other decision.
        # The target check in _choose prevents the forced route from being
        # applied at any other state; ordinary learned routing remains active.
        if self.learned_scorer is not None and self.include_f7_candidate:
            raise ValueError("offline F7 action collection is training-only")
        self.forced_applied = 0
        self.forced_reference_choice = None
        self.sim = None
        self.decisions = Counter()
        self.no_destination = Counter()
        self.decision_ms = defaultdict(list)
        self.predicted_wait_s = defaultdict(list)
        self.predicted_transfer_s = defaultdict(list)
        self._chosen_prediction = {}  # (request id, task) -> projected queue wait at route decision
        self.prediction_observations = []
        self._state_events = {}       # (request id, task) -> {event seq: (ETA, node)}
        self._reservations = {}       # key -> (function, node, ready ETA, event seq, kind)
        self._temporary = []          # sibling roots/children scored in one decision call

    def _add_reservation(self, key, function, node, ready_at, seq, kind):
        self._reservations[key] = (int(function), int(node), float(ready_at),
                                   int(seq), str(kind))

    def event_scheduled(self, sim, time_s, seq, kind, a, b, c):
        """Observe scheduled input/enqueue events without adding simulator events."""
        if kind == "state":
            req, task = a, int(b)
            key = (int(req.id), task)
            entries = self._state_events.setdefault(key, {})
            entries[int(seq)] = (float(time_s), int(req.plan[task]))
            pending = int(req.pending[task])
            if pending > 0 and len(entries) >= pending:
                self._add_reservation(("state", *key), req.wf.ft[task],
                                      req.plan[task], max(x[0] for x in entries.values()),
                                      seq, "state")
            else:
                self._reservations.pop(("state", *key), None)
        elif kind == "enqueue":
            run, node = a, int(b)
            key = ("enqueue", int(run.req.id), int(run.task))
            self._add_reservation(key, run.f, node, time_s, seq, "enqueue")
        scorer_hook = getattr(self.learned_scorer, "event_scheduled", None)
        if scorer_hook is not None:
            scorer_hook(sim, time_s, seq, kind, a, b, c)

    def event_started(self, sim, time_s, seq, kind, a, b, c):
        """Remove only the reservation belonging to the consumed event."""
        scorer_hook = getattr(self.learned_scorer, "event_started", None)
        if scorer_hook is not None:
            scorer_hook(sim, time_s, seq, kind, a, b, c)
        if kind == "state":
            req, task = a, int(b)
            key = (int(req.id), task)
            entries = self._state_events.get(key)
            if not entries or int(seq) not in entries:
                return
            entries.pop(int(seq), None)
            remaining = int(req.pending[task]) - 1  # _ev_state decrements after this callback
            reservation_key = ("state", *key)
            if remaining <= 0:
                self._reservations.pop(reservation_key, None)
                self._state_events.pop(key, None)
            elif len(entries) >= remaining:
                self._add_reservation(reservation_key, req.wf.ft[task],
                                      req.plan[task], max(x[0] for x in entries.values()),
                                      seq, "state")
            else:
                self._reservations.pop(reservation_key, None)
                if not entries:
                    self._state_events.pop(key, None)
        elif kind == "enqueue":
            run = a
            key = ("enqueue", int(run.req.id), int(run.task))
            item = self._reservations.get(key)
            if item is not None and item[3] == int(seq):
                self._reservations.pop(key, None)

    def _inflight_before(self, function, node, ready_at):
        rows = [item for item in self._reservations.values()
                if item[0] == int(function) and item[1] == int(node)
                and item[2] <= float(ready_at) + 1e-12]
        rows.extend((int(f), int(k), float(eta), -1, "temporary")
                    for f, k, eta in self._temporary
                    if int(f) == int(function) and int(k) == int(node)
                    and float(eta) <= float(ready_at) + 1e-12)
        return rows

    def _score(self, sim, function, node, source, transfer_size, sol):
        transfer = float(sim.net.stt(float(transfer_size), int(source), int(node)))
        input_ready = float(sim.now) + transfer
        inbound = self._inflight_before(function, node, input_ready)
        queued = len(sim.queue[node][function])
        ahead = queued + len(inbound)
        service_finish_now = float(sol.service_estimate(function, node, ahead))
        mean_service = float(sim.exec_time[function])
        # service_estimate includes this task after `ahead` tasks. Offset its
        # implied start to input readiness, preventing a transfer from making
        # a task appear runnable before its input exists.
        projected_start = max(input_ready, sim.now + service_finish_now - mean_service)
        projected_finish = projected_start + mean_service
        wait_at_ready = max(0.0, projected_start - input_ready)
        return (projected_finish, transfer, int(node)), {
            "node": int(node), "queue_now": int(queued),
            "inflight_before_input_ready": len(inbound),
            "input_ready_s": input_ready,
            "transfer_s": transfer, "projected_wait_s": wait_at_ready,
            "projected_finish_s": projected_finish,
            "service_finish_if_queued_now_s": sim.now + service_finish_now,
        }

    def _choose(self, sim, function, candidates, source, transfer_size, *,
                storage_size, old_node=None, decision_kind="root",
                request_id=None, task_id=None, arrival_time_s=None,
                f7_candidate_node=None, request=None, planned_plan=None):
        start = perf_counter()
        nodes = feasible_destinations(sim, function, candidates,
                                      size=storage_size, old_node=old_node,
                                      reserved_storage=storage_size if old_node is not None else 0.0)
        if not nodes:
            self.no_destination[decision_kind] += 1
            self.decision_ms[decision_kind].append((perf_counter() - start) * 1000.0)
            return None
        sol = Sol(sim)
        scored = [self._score(sim, function, node, source, transfer_size, sol)
                  for node in nodes]
        scored.sort(key=lambda item: item[0])
        chosen = scored[0][1]
        if self.learned_scorer is not None:
            if hasattr(self.learned_scorer, "rank_state"):
                chosen_node = self.learned_scorer.rank_state(
                    sim, function, source, [item[1] for item in scored],
                    float(sim.now), request=request, task_id=task_id,
                    decision_kind=decision_kind, planned_plan=planned_plan,
                    router=self)
            else:
                chosen_node = self.learned_scorer.rank(
                    function, [item[1] for item in scored], float(sim.now), sim.N)
            matches = [item[1] for item in scored if int(item[1]["node"]) == chosen_node]
            if not matches:
                raise RuntimeError("Graph–Set router selected a node outside the feasible set")
            chosen = matches[0]
        event_hash = getattr(sim, "_hash", None)
        event_prefix = "" if event_hash is None else event_hash.hexdigest()
        eligible_nodes = [int(item[1]["node"]) for item in scored]
        if self.forced_decision is not None:
            target = self.forced_decision
            matches = (decision_kind == target.get("kind") and
                       int(request_id) == int(target.get("request")) and
                       int(task_id) == int(target.get("task")))
            if matches:
                checks = {
                    "time_s": float(sim.now) == float(target["time_s"]),
                    "event_prefix_sha256": event_prefix == target["event_prefix_sha256"],
                    "candidate_nodes": eligible_nodes == list(map(int, target["candidate_nodes"])),
                }
                if not all(checks.values()):
                    failed = [name for name, ok in checks.items() if not ok]
                    raise RuntimeError("target route state changed: " + ", ".join(failed))
                # The timestamp, event prefix and feasible set define the
                # paired decision state. Keep the projected-finish winner as
                # a diagnostic; a tiny score-order change must not block a
                # counterfactual route at an otherwise identical state.
                reference_node = int(scored[0][1]["node"])
                expected_reference = int(target["completion_node"])
                self.forced_reference_choice = {
                    "expected_node": expected_reference,
                    "observed_node": reference_node,
                    "mismatch": reference_node != expected_reference,
                }
                matches_forced = [item[1] for item in scored
                                  if int(item[1]["node"]) == self.forced_node]
                if not matches_forced:
                    raise RuntimeError("forced node is not feasible at the matched decision")
                chosen = matches_forced[0]
                self.forced_applied += 1
        self.decisions[decision_kind] += 1
        self.predicted_wait_s[decision_kind].append(chosen["projected_wait_s"])
        self.predicted_transfer_s[decision_kind].append(chosen["transfer_s"])
        self.decision_ms[decision_kind].append((perf_counter() - start) * 1000.0)
        if self.on_decision is not None:
            self.on_decision({
                "kind": decision_kind, "request": request_id, "task": task_id,
                "time_s": float(sim.now),
                "arrival_time_s": (None if arrival_time_s is None else
                                   float(arrival_time_s)),
                "event_prefix_sha256": event_prefix,
                "candidate_nodes": eligible_nodes,
                "function": int(function),
                "source": int(source), "chosen_node": int(chosen["node"]),
                "completion_node": int(scored[0][1]["node"]),
                "f7_candidate_node": (None if f7_candidate_node is None else
                                      int(f7_candidate_node)),
                "chosen": chosen,
                "candidates": [item[1] for item in scored],
                "learned_scoring": (None if self.learned_scorer is None else
                                    getattr(self.learned_scorer, "last_scoring", None)),
            })
        if request_id is not None and task_id is not None:
            self._chosen_prediction[(int(request_id), int(task_id))] = float(
                chosen["projected_wait_s"])
        return int(chosen["node"]), chosen

    def task_started(self, sim, ins, run):
        """Match the latest route prediction with observed enqueue-to-start wait."""
        key = (int(run.req.id), int(run.task))
        predicted = self._chosen_prediction.pop(key, None)
        if predicted is None or not sim.in_window(run.req.t_arr):
            return
        observed = max(0.0, float(sim.now) - float(run.t_enq))
        self.prediction_observations.append({
            "predicted_wait_s": float(predicted),
            "observed_wait_s": observed,
            "error_s": observed - float(predicted),
        })

    def workflow_arrived(self, sim, request):
        callback = getattr(self.learned_scorer, "workflow_arrived", None)
        if callback is not None:
            callback(sim, request)

    def workflow_completed(self, sim, request):
        callback = getattr(self.learned_scorer, "workflow_completed", None)
        if callback is not None:
            callback(sim, request)

    def end_run(self, sim, *, truncated):
        callback = getattr(self.learned_scorer, "end_run", None)
        if callback is not None:
            callback(sim, truncated=bool(truncated))

    @staticmethod
    def _wait_summary(values):
        if not values:
            return {"n": 0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0}
        return {"n": len(values), "mean": float(np.mean(values)),
                "p50": float(np.percentile(values, 50)),
                "p95": float(np.percentile(values, 95)),
                "p99": float(np.percentile(values, 99))}

    def prediction_wait_stats(self):
        rows = self.prediction_observations
        predicted = [row["predicted_wait_s"] for row in rows]
        observed = [row["observed_wait_s"] for row in rows]
        errors = [row["error_s"] for row in rows]
        return {"matched_tasks": len(rows),
                "predicted_wait_s": self._wait_summary(predicted),
                "observed_enqueue_to_start_s": self._wait_summary(observed),
                "observed_minus_predicted_s": self._wait_summary(errors),
                "definition": "actual sim.now - run.t_enq at task start; t_enq resets after mover enqueue"}

    def roots(self, sim, request):
        """Replace every root destination; keep the existing non-root plan."""
        plan = transfer_only(sim, request)
        if plan is None:
            return None
        wf = request.wf
        f7_plan = (queue_aware_roots(sim, request)
                   if self.include_f7_candidate else None)
        free = _root_plan_free_storage(sim, request, plan)
        local = []
        self._temporary = local
        try:
            for task in wf.roots:
                function = int(wf.ft[task])
                storage_size = float(wf.input_total(task))
                eligible = np.flatnonzero((sim.cnt[function] > 0) &
                                          (free >= storage_size - 1e-9))
                picked = self._choose(
                    sim, function, eligible, request.origin, wf.input_size,
                    storage_size=storage_size, decision_kind="root",
                    request_id=int(request.id), task_id=int(task),
                    arrival_time_s=float(request.t_arr),
                    f7_candidate_node=(None if f7_plan is None else f7_plan.get(task)),
                    request=request, planned_plan=plan)
                if picked is None:
                    failed = getattr(self.learned_scorer, "root_plan_failed", None)
                    if failed is not None:
                        failed()
                    return None
                node, score = picked
                plan[task] = node
                free[node] -= storage_size
                local.append((function, node, score["input_ready_s"]))
        finally:
            self._temporary = []
        return plan

    def late_bind(self, sim, request, workflow, parent_task, source):
        """Replace F7's single-parent destination choice at the same event."""
        local = []
        sent = Counter()
        self._temporary = local
        try:
            for child in workflow.children[parent_task]:
                if len(workflow.parents[child]) != 1:
                    continue
                function = int(workflow.ft[child])
                storage_size = float(workflow.input_total(child))
                old = int(request.plan[child])
                transfer_size = float(workflow.ss[(parent_task, child)])
                eligible = feasible_destinations(
                    sim, function, range(sim.N), size=storage_size,
                    old_node=old, reserved_storage=storage_size)
                f7_node = (self._f7_late_bind_choice(
                    sim, function, eligible, source, transfer_size, sent)
                    if self.include_f7_candidate and eligible else None)
                picked = self._choose(
                    sim, function, eligible, source, transfer_size,
                    storage_size=storage_size, old_node=old,
                    decision_kind="late_bind", request_id=int(request.id),
                    task_id=int(child), arrival_time_s=float(request.t_arr),
                    f7_candidate_node=f7_node, request=request,
                    planned_plan=request.plan)
                if picked is None:
                    # Explicit no-op, counted above; no F7 scoring is invoked.
                    continue
                node, score = picked
                sent[(function, node)] += 1
                local.append((function, node, score["input_ready_s"]))
                if node != old:
                    sim.storage_used[old] -= storage_size
                    sim.storage_used[node] += storage_size
                    request.plan[child] = node
        finally:
            self._temporary = []

    @staticmethod
    def _f7_late_bind_choice(sim, function, eligible, source, transfer_size, sent):
        """Pure reproduction of F7's current late-bind score for training labels."""
        counts = sim.cnt[function].tolist()
        execution = float(sim.exec_time[function])
        best, best_score, best_transfer = int(eligible[0]), float("inf"), float("inf")
        for node in map(int, eligible):
            count = counts[node]
            if count <= 0:
                continue
            idle = sim._late_idle[node][function]
            queued = len(sim.queue[node][function]) + sent.get((function, node), 0)
            wait = (0.0 if idle > queued else
                    (queued + 1 - idle) * execution / count)
            transfer = float(sim.net.stt(transfer_size, source, node))
            score = transfer + wait
            if (score < best_score - 1e-12 or
                    (abs(score - best_score) <= 1e-12 and
                     transfer < best_transfer - 1e-12)):
                best, best_score, best_transfer = node, score, transfer
        return int(best)

    def stats(self):
        def summary(values):
            if not values:
                return {"mean": 0.0, "p95": 0.0}
            return {"mean": float(np.mean(values)),
                    "p95": float(np.percentile(values, 95))}
        return {
            "name": self.name,
            "decisions": dict(self.decisions),
            "no_destination": dict(self.no_destination),
            "decision_ms": {kind: summary(v) for kind, v in self.decision_ms.items()},
            "predicted_wait_s": {kind: summary(v) for kind, v in self.predicted_wait_s.items()},
            "predicted_transfer_s": {kind: summary(v) for kind, v in self.predicted_transfer_s.items()},
            "predicted_vs_observed_queue_wait": self.prediction_wait_stats(),
            "learned_scorer": (None if self.learned_scorer is None else
                               self.learned_scorer.stats()),
            "forced_reference_choice": self.forced_reference_choice,
            "inflight_reservations_remaining": len(self._reservations),
        }


class QueueWaitObserver:
    """Read-only enqueue-to-start wait summary for any router arm."""

    def __init__(self):
        self.waits_s = []

    def task_started(self, sim, ins, run):
        if sim.in_window(run.req.t_arr):
            self.waits_s.append(max(0.0, float(sim.now) - float(run.t_enq)))

    def stats(self):
        return CompletionTimeRouter._wait_summary(self.waits_s)
