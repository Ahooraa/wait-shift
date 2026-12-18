"""Graph/set learned route selector for use with F7's non-router mechanisms.

The policy replaces only destination selection at F7's root and late-binding
decision points. F7 continues to own sizing, layouts, re-layouts, request moves,
and container lifecycle. This module never calls F7's route-choice functions.
"""
from __future__ import annotations

import numpy as np
import torch
from torch import nn

from .dispatchers import transfer_only
from .solution import IDLE


class _GraphBlock(nn.Module):
    def __init__(self, width=32, heads=4):
        super().__init__()
        self.heads = heads
        self.qkv = nn.Linear(width, 3 * width)
        self.relation = nn.Embedding(4, heads)
        self.proj = nn.Linear(width, width)
        self.norm1 = nn.LayerNorm(width)
        self.ff = nn.Sequential(nn.Linear(width, 2 * width), nn.GELU(),
                                 nn.Linear(2 * width, width))
        self.norm2 = nn.LayerNorm(width)

    def forward(self, x, edge):
        batch, n, width = x.shape
        q, k, v = self.qkv(x).chunk(3, dim=-1)
        dim = width // self.heads
        q = q.view(batch, n, self.heads, dim).transpose(1, 2)
        k = k.view(batch, n, self.heads, dim).transpose(1, 2)
        v = v.view(batch, n, self.heads, dim).transpose(1, 2)
        relation = torch.zeros((n, n), device=x.device, dtype=torch.long)
        relation[edge > 0] = 1
        relation[(edge > 0).T] = 2
        relation[(edge > 0) & (edge > 0).T] = 3
        bias = self.relation(relation).permute(2, 0, 1)[None]
        attn = torch.softmax(q @ k.transpose(-1, -2) / dim**0.5 + bias, dim=-1)
        z = (attn @ v).transpose(1, 2).reshape(batch, n, width)
        x = self.norm1(x + self.proj(z))
        return self.norm2(x + self.ff(x))


class GraphSetRouteRanker(nn.Module):
    """Score eligible nodes from a workflow graph and a candidate set.

    The defaults preserve the original three-output checkpoint shape. The
    bounded-correction router uses ``host_hierarchy=True`` to pool candidate
    nodes into physical-host tokens before the Set Transformer compares the
    complete feasible action set.
    """

    def __init__(self, width=32, candidate_dim=8, output_dim=3,
                 host_hierarchy=False):
        super().__init__()
        self.host_hierarchy = bool(host_hierarchy)
        self.function = nn.Sequential(nn.Linear(5, width), nn.GELU(),
                                      nn.Linear(width, width))
        self.graph = nn.ModuleList((_GraphBlock(width), _GraphBlock(width)))
        self.query = nn.Linear(width, width)
        self.candidate = nn.Sequential(nn.Linear(candidate_dim, width), nn.GELU(),
                                       nn.Linear(width, width))
        if self.host_hierarchy:
            self.host_attention = nn.MultiheadAttention(width, 4, batch_first=True)
            self.host_norm = nn.LayerNorm(width)
        self.set_attention = nn.MultiheadAttention(width, 4, batch_first=True)
        self.set_norm = nn.LayerNorm(width)
        self.pool = nn.Sequential(nn.Linear(width, width), nn.GELU())
        self.output = nn.Sequential(nn.Linear(3 * width, width), nn.GELU(),
                                    nn.Linear(width, output_dim))

    def forward(self, functions, edges, task_function, candidates,
                candidate_hosts=None):
        graph = self.encode_functions(functions, edges)
        return self.score_encoded(graph, task_function, candidates,
                                  candidate_hosts=candidate_hosts)

    def encode_functions(self, functions, edges):
        graph = self.function(functions[None])
        for block in self.graph:
            graph = block(graph, edges)
        return graph

    def score_encoded(self, graph, task_function, candidates, candidate_hosts=None):
        query = self.query(graph[0, task_function])
        cand = self.candidate(candidates[None])
        if self.host_hierarchy:
            if candidate_hosts is None or candidate_hosts.numel() != cand.shape[1]:
                raise ValueError("host-hierarchical scoring requires one host ID per candidate")
            _, inverse = torch.unique(candidate_hosts.to(torch.long), sorted=True,
                                      return_inverse=True)
            host_count = int(inverse.max().item()) + 1
            host_tokens = torch.stack([
                cand[0, inverse == h].mean(0) for h in range(host_count)
            ], dim=0)[None]
            host_context = self.host_attention(host_tokens, host_tokens, host_tokens,
                                               need_weights=False)[0]
            cand = self.host_norm(cand + host_context[:, inverse])
        cand = self.set_norm(cand + self.set_attention(cand, cand, cand,
                                                       need_weights=False)[0])
        pooled = self.pool(cand.mean(1))[0]
        query = query.expand(cand.shape[1], -1)
        pooled = pooled.expand(cand.shape[1], -1)
        return self.output(torch.cat((query, cand[0], pooled), dim=-1))


class HierarchicalGraphSetCorrectionRanker(GraphSetRouteRanker):
    """Graph Transformer + host hierarchy + Set Transformer correction head."""

    def __init__(self, width=16, candidate_dim=20):
        super().__init__(width=width, candidate_dim=candidate_dim, output_dim=1,
                         host_hierarchy=True)


class HierarchicalGraphSetOutcomeRanker(GraphSetRouteRanker):
    """Rank feasible routes directly by predicted joint full-run outcome."""

    def __init__(self, width=16, candidate_dim=20):
        super().__init__(width=width, candidate_dim=candidate_dim, output_dim=1,
                         host_hierarchy=True)


def graph_inputs(scenario):
    n = len(scenario.functions)
    edges = np.zeros((n, n), dtype=np.float32)
    for workflow in scenario.workflows:
        for (u, v), size in workflow.ss.items():
            edges[workflow.ft[u], workflow.ft[v]] += float(size)
    indegree = (edges > 0).sum(0)
    outdegree = (edges > 0).sum(1)
    functions = np.asarray([
        [f.exec_time, f.cold_start, float(scenario.fw[i]), indegree[i], outdegree[i]]
        for i, f in enumerate(scenario.functions)
    ], dtype=np.float32)
    return torch.as_tensor(functions), torch.as_tensor(edges)


def candidate_features(sim, function, source, size, nodes, assigned=None,
                       old_node=None, reserved_storage=0.0,
                       free_storage_by_node=None):
    """Return the eight trained, decision-time features in stable node order."""
    assigned = assigned or {}
    rows = []
    for node in sorted(map(int, nodes)):
        instances = sim.inst[node][function]
        idle = sum(i.state == IDLE and i.run is None for i in instances)
        busy_or_cold = len(instances) - idle
        queued = len(sim.queue[node][function]) + assigned.get((function, node), 0)
        free_weight = float(sim.sc.ecc[node] - sim.weighted_used(node))
        free_storage = (float(free_storage_by_node[node])
                        if free_storage_by_node is not None else
                        float(sim.esc[node] - sim.storage_used[node]))
        if free_storage_by_node is None and node == old_node:
            free_storage += float(reserved_storage)
        transfer = float(sim.net.stt(float(size), int(source), node))
        rows.append((node, [node / max(1, sim.N - 1), np.log1p(queued),
                            np.log1p(len(instances)), np.log1p(idle),
                            np.log1p(busy_or_cold), np.log1p(max(0., free_weight)),
                            np.log1p(max(0., free_storage)),
                            np.log1p(max(0., transfer) * 1000.)]))
    return rows


def feasible_destinations(sim, function, nodes=None, *, size=0.0, old_node=None,
                          reserved_storage=0.0, free_storage_by_node=None):
    """Shared F7-router eligibility mask, returned in stable node order.

    A destination must already host the function and have enough input-state
    storage. The old reservation is credited only to its current node.
    """
    if nodes is None:
        nodes = range(sim.N)
    out = []
    for node in sorted(map(int, nodes)):
        if int(sim.cnt[function, node]) <= 0:
            continue
        free = (float(free_storage_by_node[node])
                if free_storage_by_node is not None else
                float(sim.esc[node] - sim.storage_used[node]))
        if free_storage_by_node is None and node == old_node:
            free += float(reserved_storage)
        if free >= float(size) - 1e-9:
            out.append(node)
    return out


def score_candidate_rows(model, encoded_functions, function, rows):
    """The single inference path used by collection diagnostics and runtime."""
    if not rows:
        return np.empty((0, 3), dtype=float)
    features = torch.as_tensor([row[1] for row in rows], dtype=torch.float32)
    with torch.inference_mode():
        return model.score_encoded(encoded_functions, int(function), features).cpu().numpy()


def rank_candidate_rows(rows, scores, *, ranking="latency"):
    """Return candidate row indices using the deployed score and deterministic ties."""
    if ranking not in {"joint_win", "latency"}:
        raise ValueError("ranking must be 'joint_win' or 'latency'")
    if len(rows) != len(scores):
        raise ValueError("candidate rows and scores have different lengths")
    if ranking == "latency":
        key = lambda i: (float(0.5 * (scores[i, 0] + scores[i, 1])),
                         float(rows[i][1][7]), int(rows[i][0]))
    else:
        key = lambda i: (-float(scores[i, 2]),
                         float(rows[i][1][7]), int(rows[i][0]))
    return sorted(range(len(rows)), key=key)


def choose_candidate_row(rows, scores, *, ranking="latency"):
    """Shared deterministic choice helper; returns None only for an empty set."""
    order = rank_candidate_rows(rows, scores, ranking=ranking)
    return None if not order else int(rows[order[0]][0])


BOUNDED_CORRECTION_FEATURES = (
    "log1p_projected_finish_offset_s",
    "log1p_projected_wait_s",
    "log1p_transfer_ms",
    "log1p_input_ready_delay_s",
    "log1p_service_finish_offset_s",
    "log1p_queue_now",
    "log1p_inflight_before_input_ready",
    "log1p_replica_count",
    "log1p_idle_replica_count",
    "log1p_busy_replica_count",
    "log1p_cold_replica_count",
    "log1p_free_weight",
    "log1p_free_storage_mb",
    "same_logical_node_as_producer",
    "same_physical_host_different_node",
    "cross_physical_host",
    "log1p_host_queue_for_function",
    "log1p_host_inflight_for_function",
    "log1p_seconds_to_next_move_tick",
    "log1p_seconds_to_next_relayout_tick",
)


def bounded_correction_candidate_rows(candidates, *, source_node, host_by_node,
                                      state_by_node, host_queue,
                                      host_inflight, now_s,
                                      seconds_to_move, seconds_to_relayout):
    """Build the single candidate feature representation used by training/runtime.

    ``candidates`` are CompletionTimeRouter candidate dictionaries. Node and
    host IDs are grouping/tie-break metadata only and never enter the feature
    vector. ``state_by_node`` maps a node to replica and capacity counters.
    """
    now = float(now_s)
    source = int(source_node)
    source_host = int(host_by_node[source])
    positive = lambda x: float(np.log1p(max(0.0, float(x))))
    result = []
    for candidate in sorted(candidates, key=lambda x: int(x["node"])):
        node = int(candidate["node"])
        host = int(host_by_node[node])
        state = state_by_node[node]
        same_node = node == source
        same_host = host == source_host and not same_node
        transfer = float(candidate["transfer_s"])
        values = [
            positive(float(candidate["projected_finish_s"]) - now),
            positive(candidate["projected_wait_s"]),
            positive(transfer * 1000.0),
            positive(float(candidate["input_ready_s"]) - now),
            positive(float(candidate["service_finish_if_queued_now_s"]) - now),
            positive(candidate["queue_now"]),
            positive(candidate["inflight_before_input_ready"]),
            positive(state["replicas"]),
            positive(state["idle"]),
            positive(state["busy"]),
            positive(state["cold"]),
            positive(state["free_weight"]),
            positive(state["free_storage_mb"]),
            float(same_node), float(same_host),
            float(host != source_host),
            positive(host_queue.get(host, 0)),
            positive(host_inflight.get(node, host_inflight.get(host, 0))),
            positive(seconds_to_move), positive(seconds_to_relayout),
        ]
        result.append({"node": node, "host": host,
                       "features": values,
                       "projected_finish_s": float(candidate["projected_finish_s"]),
                       "transfer_s": transfer})
    return result


def bounded_finish_scores(rows, corrections_s, bound_s):
    """Shared deployment/training transform: projected finish + clipped correction."""
    if len(rows) != len(corrections_s):
        raise ValueError("candidate rows and corrections have different lengths")
    bound = float(bound_s)
    if not np.isfinite(bound) or bound <= 0:
        raise ValueError("correction bound must be finite and positive")
    corrections = np.clip(np.asarray(corrections_s, dtype=float), -bound, bound)
    if not np.isfinite(corrections).all():
        raise ValueError("candidate corrections must be finite")
    return np.asarray([float(row["projected_finish_s"]) for row in rows]) + corrections


def rank_bounded_finish_rows(rows, corrections_s, bound_s):
    """Shared deterministic ranking rule for the bounded-correction router."""
    scores = bounded_finish_scores(rows, corrections_s, bound_s)
    return sorted(range(len(rows)), key=lambda i: (
        float(scores[i]), float(rows[i]["projected_finish_s"]),
        float(rows[i]["transfer_s"]), int(rows[i]["node"])))


def choose_bounded_finish_row(rows, corrections_s, bound_s):
    order = rank_bounded_finish_rows(rows, corrections_s, bound_s)
    return None if not order else int(rows[order[0]]["node"])


def score_bounded_candidate_set(model, encoded_functions, task_function, rows,
                                correction_bound_s, candidate_mean,
                                candidate_std):
    """Shared candidate scoring path used by the offline fitter and runtime."""
    if not rows:
        return np.empty(0, dtype=float)
    features = np.asarray([row["features"] for row in rows], dtype=np.float32)
    mean = np.asarray(candidate_mean, dtype=np.float32)
    std = np.asarray(candidate_std, dtype=np.float32)
    if (features.ndim != 2 or features.shape[1] != len(BOUNDED_CORRECTION_FEATURES)
            or mean.shape != (features.shape[1],) or std.shape != mean.shape
            or not np.isfinite(features).all() or not np.isfinite(mean).all()
            or not np.isfinite(std).all() or (std <= 0).any()):
        raise ValueError("invalid bounded-correction candidate features/normalization")
    tensor = torch.as_tensor((features - mean) / std, dtype=torch.float32)
    hosts = torch.as_tensor([int(row["host"]) for row in rows], dtype=torch.long)
    with torch.inference_mode():
        raw = model.score_encoded(encoded_functions, int(task_function), tensor,
                                  candidate_hosts=hosts).squeeze(-1).cpu().numpy()
    if raw.shape != (len(rows),) or not np.isfinite(raw).all():
        raise RuntimeError("bounded-correction model returned invalid scores")
    corrections = float(correction_bound_s) * np.tanh(raw)
    return corrections


def score_direct_outcome_candidate_set(model, encoded_functions, task_function,
                                       rows, candidate_mean, candidate_std):
    """Predict the registered joint outcome for each feasible route candidate."""
    if not rows:
        return np.empty(0, dtype=float)
    features = np.asarray([row["features"] for row in rows], dtype=np.float32)
    mean = np.asarray(candidate_mean, dtype=np.float32)
    std = np.asarray(candidate_std, dtype=np.float32)
    width = len(BOUNDED_CORRECTION_FEATURES)
    if (features.ndim != 2 or features.shape[1] != width or mean.shape != (width,)
            or std.shape != mean.shape or not np.isfinite(features).all()
            or not np.isfinite(mean).all() or not np.isfinite(std).all()
            or (std <= 0).any()):
        raise ValueError("invalid direct-outcome candidate features/normalization")
    tensor = torch.as_tensor((features - mean) / std, dtype=torch.float32)
    hosts = torch.as_tensor([int(row["host"]) for row in rows], dtype=torch.long)
    with torch.inference_mode():
        scores = model.score_encoded(encoded_functions, int(task_function), tensor,
                                     candidate_hosts=hosts).squeeze(-1).cpu().numpy()
    if scores.shape != (len(rows),) or not np.isfinite(scores).all():
        raise RuntimeError("direct-outcome model returned invalid candidate scores")
    return scores


def rank_direct_outcome_rows(rows, scores):
    """Lowest predicted joint utility wins; stable operational tie-breaks follow."""
    if len(rows) != len(scores):
        raise ValueError("candidate rows and direct-outcome scores differ in length")
    if not np.isfinite(np.asarray(scores, dtype=float)).all():
        raise ValueError("direct-outcome scores must be finite")
    return sorted(range(len(rows)), key=lambda i: (
        float(scores[i]), float(rows[i]["projected_finish_s"]),
        float(rows[i]["transfer_s"]), int(rows[i]["node"])))


class GraphSetF7Router:
    """Direct learned choice among feasible F7-managed destinations; no F7 fallback."""

    name = "graph_set_f7_router"

    def __init__(self, model, functions, edges, *, record_seed=0,
                 record_limit=0, forced_decision=None, forced_node=None,
                 ranking="joint_win", on_decision=None):
        if ranking not in {"joint_win", "latency"}:
            raise ValueError("ranking must be 'joint_win' or 'latency'")
        self.model = model.eval()
        self.ranking = ranking
        self.on_decision = on_decision
        torch.set_num_threads(1)
        with torch.inference_mode():
            self.encoded_functions = self.model.encode_functions(functions, edges)
        self.decision_ms = []
        self.decisions = 0
        self.no_destination = 0
        self.record_seed = int(record_seed)
        self.record_limit = int(record_limit)
        self.forced_decision = forced_decision
        self.forced_node = None if forced_node is None else int(forced_node)
        self.forced_applied = 0
        self.records = {"root": [], "late_bind": []}
        self.seen = {"root": 0, "late_bind": 0}
        self._rng = np.random.default_rng(self.record_seed)

    @classmethod
    def from_checkpoint(cls, scenario, checkpoint, **kwargs):
        model = GraphSetRouteRanker()
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        model.load_state_dict(state)
        return cls(model, *graph_inputs(scenario), **kwargs)

    def _record_slot(self, kind):
        seen = self.seen[kind]
        self.seen[kind] += 1
        bucket = self.records[kind]
        if len(bucket) < self.record_limit:
            return len(bucket)
        slot = int(self._rng.integers(seen + 1))
        return slot if slot < self.record_limit else None

    def _choose(self, sim, function, nodes, source, size, assigned=None,
                old_node=None, reserved_storage=0.0,
                free_storage_by_node=None, decision_key=None):
        if not len(nodes):
            self.no_destination += 1
            return None
        import time
        started = time.perf_counter()
        nodes = feasible_destinations(sim, function, nodes, size=size,
                                      old_node=old_node,
                                      reserved_storage=reserved_storage,
                                      free_storage_by_node=free_storage_by_node)
        rows = candidate_features(sim, function, source, size, nodes, assigned,
                                  old_node, reserved_storage, free_storage_by_node)
        scores = score_candidate_rows(self.model, self.encoded_functions,
                                      function, rows)
        # V1 ranks on the joint-improvement logit. The closed-loop V2 scorer
        # ranks by predicted relative mean/P99 latency. Both choose an eligible
        # destination directly and never call the F7 router as a fallback.
        ranked = rank_candidate_rows(rows, scores, ranking=self.ranking)
        self.decision_ms.append((time.perf_counter() - started) * 1000.)
        self.decisions += 1
        chosen = rows[ranked[0]][0]
        if decision_key is not None and self.forced_decision == decision_key:
            eligible_nodes = {row[0] for row in rows}
            if self.forced_node not in eligible_nodes:
                raise ValueError(f"forced route {self.forced_node} is not eligible at {decision_key}")
            chosen = self.forced_node
            self.forced_applied += 1
        if self.on_decision is not None:
            self.on_decision({
                "kind": None if decision_key is None else decision_key[0],
                "request": None if decision_key is None else int(decision_key[1]),
                "task": None if decision_key is None else int(decision_key[2]),
                "time_s": float(sim.now), "function": int(function),
                "source_node": int(source), "input_size_mb": float(size),
                "chosen_node": int(chosen),
                "candidates": [{"node": int(node),
                                "features": [float(x) for x in values],
                                "outputs": [float(x) for x in scores[i]]}
                               for i, (node, values) in enumerate(rows)],
            })
        if decision_key is not None and self.record_limit > 0:
            kind = decision_key[0]
            slot = self._record_slot(kind)
            if slot is not None:
                row = {"kind": kind, "request": int(decision_key[1]),
                       "task": int(decision_key[2]), "time_s": float(sim.now),
                       "function": int(function), "source": int(source),
                       "input_size": float(size),
                       "candidates": [{"node": node, "features": values,
                                       "scores": [float(v) for v in scores[i]]}
                                      for i, (node, values) in enumerate(rows)],
                       "policy_node": int(chosen),
                       "model_node": int(rows[ranked[0]][0]),
                       "forced": self.forced_decision == decision_key}
                bucket = self.records[kind]
                if slot == len(bucket):
                    bucket.append(row)
                else:
                    bucket[slot] = row
        return chosen

    def roots(self, sim, request):
        """Use F7's unchanged non-root transfer-only plan, learn every root route."""
        plan = transfer_only(sim, request)
        if plan is None:
            return None
        wf = request.wf
        free = np.asarray(sim.esc - sim.storage_used, dtype=float).copy()
        roots = set(wf.roots)
        for task, node in plan.items():
            if task not in roots:
                free[node] -= wf.input_total(task)
        assigned = {}
        for task in wf.roots:
            function = wf.ft[task]
            size = wf.input_total(task)
            eligible = feasible_destinations(sim, function, range(sim.N),
                                             size=size,
                                             free_storage_by_node=free)
            node = self._choose(sim, function, eligible, request.origin, size, assigned,
                                free_storage_by_node=free,
                                decision_key=("root", int(request.id), int(task)))
            if node is None:
                return None
            plan[task] = node
            assigned[(function, node)] = assigned.get((function, node), 0) + 1
            free[node] -= size
        return plan

    def late_bind(self, sim, request, workflow, parent_task, source):
        """Replace F7's late-bind destination choice at the same completion event."""
        sent = {}
        for child in workflow.children[parent_task]:
            if len(workflow.parents[child]) != 1:
                continue
            function = workflow.ft[child]
            total_storage = workflow.input_total(child)
            old = int(request.plan[child])
            transfer_size = workflow.ss[(parent_task, child)]
            eligible = feasible_destinations(
                sim, function, range(sim.N), size=total_storage,
                old_node=old, reserved_storage=total_storage)
            node = self._choose(sim, function, eligible, source, transfer_size, sent,
                                old_node=old, reserved_storage=total_storage,
                                decision_key=("late_bind", int(request.id), int(child)))
            if node is None:
                # No legal destination: leave the existing reservation intact;
                # this is the simulator's capacity behavior, not an old-router call.
                continue
            sent[(function, node)] = sent.get((function, node), 0) + 1
            if node != old:
                sim.storage_used[old] -= total_storage
                sim.storage_used[node] += total_storage
                request.plan[child] = node

    def stats(self):
        return {"name": self.name, "decisions": self.decisions,
                "no_destination": self.no_destination,
                "decision_ms_mean": float(np.mean(self.decision_ms)) if self.decision_ms else 0.,
                "decision_ms_p95": float(np.percentile(self.decision_ms, 95)) if self.decision_ms else 0.}
