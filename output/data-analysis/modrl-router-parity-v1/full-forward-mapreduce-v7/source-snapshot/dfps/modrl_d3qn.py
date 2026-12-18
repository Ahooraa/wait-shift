"""Core components for an event-driven Graph--Set Double-DQN router.

This module deliberately contains no experiment seeds, episode counts, reward
discount, or training loop defaults.  Those are study-registration choices;
the primitives below require them as explicit inputs.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import math
import os
from pathlib import Path
import tempfile
from time import perf_counter
from typing import Any

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F


FUNCTION_FEATURES = 7
TASK_FEATURES = 10
EDGE_FEATURES = 4
NODE_FUNCTION_FEATURES = 14
NODE_FEATURES = 2
CANDIDATE_FEATURES = 10


@dataclass(frozen=True)
class RouterObservation:
    """One variable-size, decision-time state with a node-indexed action mask."""

    task_features: np.ndarray
    task_functions: np.ndarray
    function_features: np.ndarray
    edge_index: np.ndarray
    edge_features: np.ndarray
    node_function_features: np.ndarray
    node_features: np.ndarray
    same_host: np.ndarray
    candidate_features: np.ndarray
    projected_finish_s: np.ndarray
    transfer_s: np.ndarray
    action_mask: np.ndarray
    task_index: int

    def __post_init__(self):
        arrays = (self.task_features, self.function_features, self.edge_features,
                  self.node_function_features, self.node_features,
                  self.candidate_features, self.projected_finish_s,
                  self.transfer_s)
        if any(not np.isfinite(np.asarray(value)).all() for value in arrays):
            raise ValueError("router observation contains a non-finite feature")
        if self.action_mask.dtype != np.bool_ or not self.action_mask.any():
            raise ValueError("router observation must have a nonempty boolean action mask")
        t = self.task_features.shape[0]
        n = self.node_features.shape[0]
        f = self.function_features.shape[0]
        if self.task_features.shape != (t, TASK_FEATURES):
            raise ValueError("invalid task feature shape")
        if self.task_functions.shape != (t,) or ((self.task_functions < 0) | (self.task_functions >= f)).any():
            raise ValueError("invalid task-to-function map")
        if self.function_features.shape != (f, FUNCTION_FEATURES):
            raise ValueError("invalid function feature shape")
        if self.edge_index.shape[0] != 2 or self.edge_index.shape[1] != self.edge_features.shape[0]:
            raise ValueError("edge index/features do not align")
        if self.edge_index.size and ((self.edge_index < 0).any() or
                                     (self.edge_index >= t).any()):
            raise ValueError("edge index references a nonexistent task")
        if self.edge_features.shape[1:] != (EDGE_FEATURES,):
            raise ValueError("invalid edge feature shape")
        if self.node_function_features.shape != (n, f, NODE_FUNCTION_FEATURES):
            raise ValueError("invalid per-node/per-function feature shape")
        if self.node_features.shape != (n, NODE_FEATURES):
            raise ValueError("invalid node feature shape")
        if self.same_host.shape != (n, n) or self.same_host.dtype != np.bool_:
            raise ValueError("invalid physical-host relation matrix")
        if self.candidate_features.shape != (n, CANDIDATE_FEATURES):
            raise ValueError("invalid candidate feature shape")
        if self.projected_finish_s.shape != (n,) or self.transfer_s.shape != (n,):
            raise ValueError("invalid candidate score vectors")
        if self.action_mask.shape != (n,) or not 0 <= self.task_index < t:
            raise ValueError("invalid action mask or current task index")
        if (self.projected_finish_s < 0).any() or (self.transfer_s < 0).any():
            raise ValueError("candidate finish offsets and transfers must be nonnegative")

    def tensors(self, device="cpu", *, copy_arrays=True) -> dict[str, torch.Tensor]:
        """Convert arrays to tensors, copying by default.

        Inference may safely use views because an observation owns fresh arrays
        and model forward passes do not mutate them. Training/replay keeps the
        default copy so tensors cannot alias a live simulator state.
        """
        def tensor(value, dtype):
            if copy_arrays:
                value = value.copy()
            return torch.as_tensor(value, dtype=dtype, device=device)

        return {
            "task_features": tensor(self.task_features, torch.float32),
            "task_functions": tensor(self.task_functions, torch.long),
            "function_features": tensor(self.function_features, torch.float32),
            "edge_index": tensor(self.edge_index, torch.long),
            "edge_features": tensor(self.edge_features, torch.float32),
            "node_function_features": tensor(self.node_function_features, torch.float32),
            "node_features": tensor(self.node_features, torch.float32),
            "same_host": tensor(self.same_host, torch.bool),
            "candidate_features": tensor(self.candidate_features, torch.float32),
            "projected_finish_s": tensor(self.projected_finish_s, torch.float32),
            "transfer_s": tensor(self.transfer_s, torch.float32),
            "action_mask": tensor(self.action_mask, torch.bool),
            "task_index": torch.tensor(int(self.task_index), dtype=torch.long, device=device),
        }


class ObservationNormalizer:
    """Training-only per-feature standardization for variable-size observations.

    Statistics pool tokens/rows within each feature family, never node IDs or
    action masks. Fit on training observations, freeze once, and share the
    frozen transform across the MLP/Graph--Set arms and later validation/test.
    """

    FEATURE_FIELDS = ("task_features", "function_features", "edge_features",
                      "node_function_features", "node_features",
                      "candidate_features")
    FEATURE_DIMS = {"task_features": TASK_FEATURES,
                    "function_features": FUNCTION_FEATURES,
                    "edge_features": EDGE_FEATURES,
                    "node_function_features": NODE_FUNCTION_FEATURES,
                    "node_features": NODE_FEATURES,
                    "candidate_features": CANDIDATE_FEATURES}

    def __init__(self):
        self._stats: dict[str, tuple[int, np.ndarray, np.ndarray]] = {}
        self._frozen: dict[str, tuple[np.ndarray, np.ndarray]] | None = None

    @property
    def frozen(self):
        return self._frozen is not None

    def update(self, observation: RouterObservation):
        if self.frozen:
            raise RuntimeError("cannot update a frozen observation normalizer")
        for key in self.FEATURE_FIELDS:
            rows = np.asarray(getattr(observation, key), dtype=np.float64).reshape(
                -1, getattr(observation, key).shape[-1])
            if not len(rows):
                continue
            count, mean, m2 = self._stats.get(
                key, (0, np.zeros(rows.shape[1], dtype=np.float64),
                      np.zeros(rows.shape[1], dtype=np.float64)))
            batch_count = len(rows)
            batch_mean = rows.mean(axis=0)
            batch_m2 = ((rows - batch_mean) ** 2).sum(axis=0)
            total = count + batch_count
            delta = batch_mean - mean
            merged_mean = mean + delta * (batch_count / total)
            merged_m2 = (m2 + batch_m2 + delta * delta *
                          (count * batch_count / total))
            self._stats[key] = (total, merged_mean, merged_m2)

    def freeze(self):
        if not self._stats:
            raise RuntimeError("cannot freeze a normalizer before training observations")
        frozen = {}
        for key in self.FEATURE_FIELDS:
            if key not in self._stats:
                raise RuntimeError(f"training observations contain no {key}")
            count, mean, m2 = self._stats[key]
            variance = np.maximum(0.0, m2 / max(1, count))
            std = np.sqrt(variance)
            std[std < 1e-8] = 1.0
            frozen[key] = (mean.astype(np.float32), std.astype(np.float32))
        self._frozen = frozen
        return self

    def transform(self, observation: RouterObservation) -> RouterObservation:
        if not self.frozen:
            raise RuntimeError("normalizer must be frozen before transforming states")
        values = dict(observation.__dict__)
        for key, (mean, std) in self._frozen.items():
            values[key] = ((np.asarray(values[key], dtype=np.float32) - mean) / std
                           ).astype(np.float32, copy=False)
        return RouterObservation(**values)

    def state_dict(self):
        if not self.frozen:
            raise RuntimeError("normalizer must be frozen before serialization")
        return {key: {"mean": mean.tolist(), "std": std.tolist(),
                      "rows": int(self._stats[key][0])}
                for key, (mean, std) in self._frozen.items()}

    @classmethod
    def from_state_dict(cls, state):
        obj = cls()
        if set(state) != set(cls.FEATURE_FIELDS):
            raise ValueError("normalizer state has an unexpected feature schema")
        frozen = {}
        for key in cls.FEATURE_FIELDS:
            mean = np.asarray(state[key]["mean"], dtype=np.float32)
            std = np.asarray(state[key]["std"], dtype=np.float32)
            rows = int(state[key].get("rows", 0))
            if (mean.shape != (cls.FEATURE_DIMS[key],) or std.shape != mean.shape or
                    not np.isfinite(mean).all() or not np.isfinite(std).all() or
                    (std <= 0).any() or rows <= 0):
                raise ValueError(f"invalid normalizer statistics for {key}")
            frozen[key] = (mean, std)
            obj._stats[key] = (rows, mean.astype(np.float64),
                               np.zeros_like(mean, dtype=np.float64))
        obj._frozen = frozen
        return obj


class _EdgeGraphLayer(nn.Module):
    """Dense attention with directed dependency and measured edge attributes."""

    def __init__(self, width: int, heads: int):
        super().__init__()
        if width % heads:
            raise ValueError("graph width must be divisible by head count")
        self.width, self.heads, self.head_width = width, heads, width // heads
        self.qkv = nn.Linear(width, 3 * width)
        self.relation_bias = nn.Embedding(4, heads)
        self.edge_bias = nn.Sequential(nn.Linear(EDGE_FEATURES, width // 2), nn.GELU(),
                                       nn.Linear(width // 2, heads))
        self.out = nn.Linear(width, width)
        self.norm1 = nn.LayerNorm(width)
        self.ff = nn.Sequential(nn.Linear(width, 2 * width), nn.GELU(),
                                nn.Linear(2 * width, width))
        self.norm2 = nn.LayerNorm(width)

    def forward(self, x, edge_index, edge_features):
        t, width = x.shape
        q, k, v = self.qkv(x).reshape(t, 3, self.heads, self.head_width).unbind(1)
        q, k, v = (z.permute(1, 0, 2) for z in (q, k, v))
        relation = torch.zeros((t, t), dtype=torch.long, device=x.device)
        pair_attr = x.new_zeros((t, t, EDGE_FEATURES))
        if edge_index.numel():
            src, dst = edge_index
            relation[src, dst] = torch.where(relation[src, dst] == 2, 3, 1)
            relation[dst, src] = torch.where(relation[dst, src] == 1, 3, 2)
            pair_attr[src, dst] = edge_features
            pair_attr[dst, src] = edge_features
        bias = self.relation_bias(relation).permute(2, 0, 1)
        edge_mask = relation > 0
        if edge_mask.any():
            values = self.edge_bias(pair_attr[edge_mask])
            edge_bias = x.new_zeros((self.heads, t, t))
            edge_bias[:, edge_mask] = values.transpose(0, 1)
            bias = bias + edge_bias
        logits = torch.matmul(q, k.transpose(-1, -2)) / math.sqrt(self.head_width)
        weights = torch.softmax(logits + bias, dim=-1)
        attended = torch.matmul(weights, v).permute(1, 0, 2).reshape(t, width)
        x = self.norm1(x + self.out(attended))
        return self.norm2(x + self.ff(x))


class _HostSetLayer(nn.Module):
    """Permutation-equivariant node attention with an explicit same-host bias."""

    def __init__(self, width: int, heads: int):
        super().__init__()
        if width % heads:
            raise ValueError("set width must be divisible by head count")
        self.heads, self.head_width = heads, width // heads
        self.qkv = nn.Linear(width, 3 * width)
        self.host_bias = nn.Embedding(2, heads)
        self.out = nn.Linear(width, width)
        self.norm1 = nn.LayerNorm(width)
        self.ff = nn.Sequential(nn.Linear(width, 2 * width), nn.GELU(),
                                nn.Linear(2 * width, width))
        self.norm2 = nn.LayerNorm(width)

    def forward(self, x, same_host):
        n, width = x.shape
        q, k, v = self.qkv(x).reshape(n, 3, self.heads, self.head_width).unbind(1)
        q, k, v = (z.permute(1, 0, 2) for z in (q, k, v))
        rel = self.host_bias(same_host.to(torch.long)).permute(2, 0, 1)
        score = torch.matmul(q, k.transpose(-1, -2)) / math.sqrt(self.head_width)
        attended = torch.matmul(torch.softmax(score + rel, dim=-1), v)
        attended = attended.permute(1, 0, 2).reshape(n, width)
        x = self.norm1(x + self.out(attended))
        return self.norm2(x + self.ff(x))


class GraphSetDuelingQ(nn.Module):
    """Graph encoder + set encoder + masked dueling Q values.

    The analytic completion-time prior is measured in reward units through an
    explicit seconds-per-reward-unit scale. The final learned advantage layer
    starts at exactly zero, so initial greedy decisions reduce to completion-
    time ranking, with transfer and node-ID deterministic tie breaks in the
    adapter.
    """

    def __init__(self, *, width: int, heads: int, graph_layers: int,
                 analytic_scale_s: float):
        super().__init__()
        if width < 4 or heads < 1 or width % heads or graph_layers < 1:
            raise ValueError("invalid Graph--Set architecture dimensions")
        if not math.isfinite(analytic_scale_s) or analytic_scale_s <= 0:
            raise ValueError("analytic_scale_s must be positive and finite")
        self.analytic_scale_s = float(analytic_scale_s)
        self.function_encoder = nn.Sequential(nn.Linear(FUNCTION_FEATURES, width), nn.GELU(),
                                              nn.Linear(width, width))
        self.task_encoder = nn.Sequential(nn.Linear(TASK_FEATURES, width), nn.GELU(),
                                          nn.Linear(width, width))
        self.graph_layers = nn.ModuleList(_EdgeGraphLayer(width, heads)
                                          for _ in range(graph_layers))
        self.workflow_context = nn.Sequential(nn.Linear(2 * width, width), nn.GELU(),
                                              nn.Linear(width, width))
        self.node_function_encoder = nn.Sequential(
            nn.Linear(NODE_FUNCTION_FEATURES, width), nn.GELU(), nn.Linear(width, width))
        self.function_set = nn.MultiheadAttention(width, heads, batch_first=True)
        self.node_encoder = nn.Sequential(
            nn.Linear(NODE_FEATURES + CANDIDATE_FEATURES + 2 * width, width),
            nn.GELU(), nn.Linear(width, width))
        self.node_set_layers = nn.ModuleList((_HostSetLayer(width, heads),
                                              _HostSetLayer(width, heads)))
        self.advantage_head = nn.Sequential(nn.Linear(width, width), nn.GELU(), nn.Linear(width, 1))
        self.value_head = nn.Sequential(nn.Linear(2 * width, width), nn.GELU(), nn.Linear(width, 1))
        self.zero_advantage_head()

    def zero_advantage_head(self):
        final = [m for m in self.advantage_head.modules() if isinstance(m, nn.Linear)][-1]
        with torch.no_grad():
            final.weight.zero_()
            final.bias.zero_()

    def forward(self, observation: dict[str, torch.Tensor], *, return_parts=False):
        start = perf_counter()
        ff = observation["function_features"]
        tf = observation["task_features"]
        tfunc = observation["task_functions"].long()
        function_tokens = self.function_encoder(ff)
        task_tokens = self.task_encoder(tf) + function_tokens[tfunc]
        for layer in self.graph_layers:
            task_tokens = layer(task_tokens, observation["edge_index"].long(),
                                observation["edge_features"])
        ti = int(observation["task_index"].item())
        graph = self.workflow_context(torch.cat((task_tokens[ti], task_tokens.mean(0)), dim=-1))
        graph_elapsed = (perf_counter() - start) * 1000.0

        node_start = perf_counter()
        nf = observation["node_function_features"]
        n, f, _ = nf.shape
        node_func_tokens = self.node_function_encoder(nf.reshape(n * f, -1)).reshape(n, f, -1)
        node_func_tokens = node_func_tokens + function_tokens[None, :, :]
        pooled_func, _ = self.function_set(node_func_tokens, node_func_tokens,
                                           node_func_tokens, need_weights=False)
        pooled_func = pooled_func.mean(1)
        graph_rows = graph.expand(n, -1)
        candidate = observation["candidate_features"]
        node_tokens = self.node_encoder(torch.cat((
            observation["node_features"], candidate, pooled_func, graph_rows), dim=-1))
        for layer in self.node_set_layers:
            node_tokens = layer(node_tokens, observation["same_host"])
        node_elapsed = (perf_counter() - node_start) * 1000.0

        action_start = perf_counter()
        mask = observation["action_mask"].bool()
        if not mask.any():
            raise ValueError("D3QN received an empty action mask")
        advantage = self.advantage_head(node_tokens).squeeze(-1)
        advantage = advantage.masked_fill(~mask, 0.0)
        centered = advantage - advantage[mask].mean()
        finish = observation["projected_finish_s"]
        prior = -(finish - finish[mask].min()) / self.analytic_scale_s
        value = self.value_head(torch.cat((graph, node_tokens[mask].mean(0)), dim=-1)).squeeze(-1)
        q = value + prior + centered
        # Invalid actions are excluded by every consumer; -inf also makes an
        # accidental unmasked argmax fail closed instead of selecting one.
        q = q.masked_fill(~mask, -torch.inf)
        action_elapsed = (perf_counter() - action_start) * 1000.0
        if return_parts:
            return q, {"graph_ms": graph_elapsed, "set_ms": node_elapsed,
                       "action_ms": action_elapsed}
        return q


class PaddedMLPDuelingQ(nn.Module):
    """Information-matched fixed-padding MLP control for the Graph--Set study."""

    def __init__(self, *, max_tasks: int, max_functions: int, max_nodes: int,
                 width: int, analytic_scale_s: float):
        super().__init__()
        if min(max_tasks, max_functions, max_nodes, width) <= 0:
            raise ValueError("padded MLP maxima and width must be positive")
        if analytic_scale_s <= 0 or not math.isfinite(analytic_scale_s):
            raise ValueError("analytic_scale_s must be positive and finite")
        self.max_tasks, self.max_functions, self.max_nodes = max_tasks, max_functions, max_nodes
        self.analytic_scale_s = float(analytic_scale_s)
        self.node_map = nn.Linear(NODE_FEATURES + NODE_FUNCTION_FEATURES + CANDIDATE_FEATURES, width)
        self.state_map = nn.Sequential(nn.Linear(
            max_tasks * (TASK_FEATURES + max_functions) + max_functions * FUNCTION_FEATURES +
            max_tasks * max_tasks * (EDGE_FEATURES + 1) +
            max_nodes * max_functions * NODE_FUNCTION_FEATURES +
            max_nodes * NODE_FEATURES + max_nodes * max_nodes + max_nodes + max_tasks,
            width), nn.GELU(), nn.Linear(width, width), nn.GELU())
        self.advantage = nn.Sequential(nn.Linear(2 * width, width), nn.GELU(), nn.Linear(width, 1))
        self.value = nn.Sequential(nn.Linear(width, width), nn.GELU(), nn.Linear(width, 1))
        final = [m for m in self.advantage.modules() if isinstance(m, nn.Linear)][-1]
        with torch.no_grad():
            final.weight.zero_()
            final.bias.zero_()

    def _pad(self, x, shape):
        out = x.new_zeros(shape)
        slices = tuple(slice(0, min(a, b)) for a, b in zip(x.shape, shape))
        out[slices] = x[slices]
        return out

    def forward(self, o, *, return_parts=False):
        started = perf_counter()
        t, f = o["task_features"], o["function_features"]
        n = o["node_features"].shape[0]
        if t.shape[0] > self.max_tasks or f.shape[0] > self.max_functions or n > self.max_nodes:
            raise ValueError("observation exceeds preregistered MLP padding bounds")
        task_fn = F.one_hot(o["task_functions"].long(), num_classes=self.max_functions).float()
        adj_attr = t.new_zeros((self.max_tasks, self.max_tasks, EDGE_FEATURES + 1))
        if o["edge_index"].numel():
            src, dst = o["edge_index"].long()
            adj_attr[src, dst, 0] = 1.0
            adj_attr[src, dst, 1:] = o["edge_features"]
        padded_task = self._pad(torch.cat((t, task_fn), dim=-1),
                                (self.max_tasks, TASK_FEATURES + self.max_functions))
        padded_function = self._pad(f, (self.max_functions, FUNCTION_FEATURES))
        padded_edges = adj_attr
        padded_nf = self._pad(o["node_function_features"],
                              (self.max_nodes, self.max_functions, NODE_FUNCTION_FEATURES))
        padded_nodes = self._pad(o["node_features"], (self.max_nodes, NODE_FEATURES))
        padded_hosts = self._pad(o["same_host"].float(), (self.max_nodes, self.max_nodes))
        padded_mask = self._pad(o["action_mask"].float(), (self.max_nodes,))
        current = t.new_zeros(self.max_tasks)
        current[int(o["task_index"].item())] = 1.0
        flat = torch.cat((padded_task.flatten(), padded_function.flatten(),
                          padded_edges.flatten(), padded_nf.flatten(),
                          padded_nodes.flatten(), padded_hosts.flatten(), padded_mask, current))
        state = self.state_map(flat)
        per_fn = o["node_function_features"].mean(1)
        local = self.node_map(torch.cat((o["node_features"], per_fn,
                                         o["candidate_features"]), dim=-1))
        adv = self.advantage(torch.cat((local, state.expand(n, -1)), dim=-1)).squeeze(-1)
        mask = o["action_mask"].bool()
        if not mask.any():
            raise ValueError("D3QN received an empty action mask")
        adv = adv.masked_fill(~mask, 0.0)
        adv = adv - adv[mask].mean()
        finish = o["projected_finish_s"]
        prior = -(finish - finish[mask].min()) / self.analytic_scale_s
        q = self.value(state).squeeze(-1) + prior + adv
        q = q.masked_fill(~mask, -torch.inf)
        if return_parts:
            return q, {"graph_ms": 0.0,
                       "set_ms": (perf_counter() - started) * 1000.0,
                       "action_ms": 0.0}
        return q


@dataclass
class D3QNTransition:
    observation: dict[str, np.ndarray]
    action_node: int
    reward: float
    elapsed_s: float
    next_observation: dict[str, np.ndarray] | None
    terminal: bool


def freeze_observation(observation: RouterObservation) -> dict[str, np.ndarray]:
    """Detached, owned CPU copies for replay/checkpoint integrity."""
    return {key: np.array(value, copy=True) for key, value in observation.__dict__.items()}


class PrioritizedReplay:
    """Array-backed proportional replay with priority and probability floors."""

    def __init__(self, capacity: int, *, alpha: float, priority_floor: float,
                 probability_floor: float, seed: int):
        if (capacity < 1 or not math.isfinite(alpha) or alpha < 0 or
                not math.isfinite(priority_floor) or priority_floor <= 0 or
                not math.isfinite(probability_floor) or
                probability_floor < 0 or probability_floor > 1.0 / capacity):
            raise ValueError("invalid prioritized replay configuration")
        self.capacity, self.alpha = int(capacity), float(alpha)
        self.priority_floor = float(priority_floor)
        self.probability_floor = float(probability_floor)
        self.rng = np.random.default_rng(int(seed))
        self.data: list[D3QNTransition | None] = [None] * self.capacity
        self.priorities = np.full(self.capacity, self.priority_floor, dtype=np.float64)
        self.next = 0
        self.size = 0

    def __len__(self):
        return self.size

    def add(self, transition: D3QNTransition):
        if transition.elapsed_s < 0 or not math.isfinite(transition.elapsed_s) or not math.isfinite(transition.reward):
            raise ValueError("invalid transition time/reward")
        if transition.terminal and transition.next_observation is not None:
            raise ValueError("terminal transition must not carry a next observation")
        self.data[self.next] = transition
        current = float(self.priorities[:self.size].max(initial=self.priority_floor))
        self.priorities[self.next] = max(self.priority_floor, current)
        self.next = (self.next + 1) % self.capacity
        self.size = min(self.capacity, self.size + 1)

    def sample(self, batch_size: int, *, beta: float):
        if (not 1 <= batch_size <= self.size or not math.isfinite(beta) or
                beta < 0):
            raise ValueError("invalid prioritized replay sample request")
        prob = self.probabilities()
        indices = self.rng.choice(self.size, size=int(batch_size), replace=True, p=prob)
        weights = (self.size * prob[indices]) ** (-float(beta))
        weights /= weights.max()
        samples = [self.data[int(i)] for i in indices]
        if any(x is None for x in samples):
            raise RuntimeError("replay buffer contains an empty sampled slot")
        return samples, indices, weights.astype(np.float32), prob[indices].astype(np.float64)

    def probabilities(self):
        """Return normalized probabilities with the registered absolute floor."""
        if self.size == 0:
            raise ValueError("cannot form replay probabilities for an empty buffer")
        raw = np.maximum(self.priorities[:self.size], self.priority_floor) ** self.alpha
        base = raw / raw.sum()
        floor = self.probability_floor
        if self.size * floor > 1.0 + 1e-12:
            raise RuntimeError("replay probability floor is infeasible at current size")
        probability = (1.0 - self.size * floor) * base + floor
        # Correct only floating-point summation drift; the formula's floor is
        # preserved to numerical precision and rechecked before returning.
        probability /= probability.sum()
        if (probability < floor - 1e-12).any():
            raise RuntimeError("replay sampling probability fell below its registered floor")
        return probability

    def update_priorities(self, indices, td_errors):
        for i, err in zip(indices, td_errors):
            raw = abs(float(err))
            if not math.isfinite(raw):
                raise ValueError("non-finite replay priority")
            value = max(self.priority_floor, raw)
            self.priorities[int(i)] = value


def transition_target(reward: float, elapsed_s: float, lambda_per_s: float,
                      next_q: float = 0.0, *, terminal: bool = False) -> float:
    """Elapsed-time Double-DQN bootstrap target using continuous discount."""
    if elapsed_s < 0 or lambda_per_s < 0 or not all(map(math.isfinite,
            (reward, elapsed_s, lambda_per_s, next_q))):
        raise ValueError("invalid transition target inputs")
    discount = math.exp(-lambda_per_s * elapsed_s)
    return float(reward) if terminal else float(reward) + discount * float(next_q)


def d3qn_update(online: nn.Module, target: nn.Module, optimizer,
                replay: PrioritizedReplay, *, batch_size: int, beta: float,
                lambda_per_s: float, gradient_clip: float):
    """One masked Double-DQN update over variable-size observations."""
    if batch_size < 1 or gradient_clip <= 0 or lambda_per_s < 0:
        raise ValueError("invalid D3QN update configuration")
    transitions, indices, weights, probs = replay.sample(batch_size, beta=beta)
    losses, td_errors = [], []
    online.train()
    target.eval()
    for transition, importance in zip(transitions, weights):
        obs = _tensor_observation(transition.observation)
        q_values = online(obs)
        action = int(transition.action_node)
        if not bool(obs["action_mask"][action]):
            raise RuntimeError("replay action is illegal under its stored mask")
        q_action = q_values[action]
        with torch.no_grad():
            next_q = 0.0
            if not transition.terminal:
                if transition.next_observation is None:
                    raise RuntimeError("nonterminal transition has no next state")
                nxt = _tensor_observation(transition.next_observation)
                next_mask = nxt["action_mask"].bool()
                if not next_mask.any():
                    raise RuntimeError("nonterminal transition has an empty next mask")
                next_online = online(nxt)
                next_action = int(torch.argmax(next_online.masked_fill(~next_mask, -torch.inf)).item())
                next_target = target(nxt)
                next_q = float(next_target[next_action].item())
            y = transition_target(transition.reward, transition.elapsed_s,
                                  lambda_per_s, next_q,
                                  terminal=transition.terminal)
            y_t = q_action.new_tensor(y)
        td = y_t - q_action
        losses.append(float(importance) * F.smooth_l1_loss(q_action, y_t))
        td_errors.append(float(td.detach().cpu()))
    loss = torch.stack(losses).mean()
    optimizer.zero_grad(set_to_none=True)
    loss.backward()
    grad_norm = float(torch.nn.utils.clip_grad_norm_(online.parameters(), gradient_clip).item())
    optimizer.step()
    replay.update_priorities(indices, td_errors)
    return {"loss": float(loss.detach().cpu()), "mean_abs_td": float(np.mean(np.abs(td_errors))),
            "gradient_norm_before_clip": grad_norm, "mean_sample_probability": float(probs.mean())}


def polyak_update(target: nn.Module, online: nn.Module, coefficient: float):
    """Explicit soft update; coefficient is frozen by the experiment registration."""
    if not 0.0 < coefficient <= 1.0:
        raise ValueError("target update coefficient must be in (0, 1]")
    with torch.no_grad():
        for p_target, p_online in zip(target.parameters(), online.parameters()):
            p_target.lerp_(p_online, float(coefficient))


def _tensor_observation(values: dict[str, Any], device="cpu") -> dict[str, torch.Tensor]:
    out = {}
    long_keys = {"task_functions", "edge_index", "task_index"}
    bool_keys = {"same_host", "action_mask"}
    for key, value in values.items():
        dtype = torch.long if key in long_keys else torch.bool if key in bool_keys else torch.float32
        out[key] = torch.as_tensor(value, dtype=dtype, device=device)
    return out


class TailExcessReward:
    """Exact event-time integral for unfinished cohort workflows above tau.

    The score is a training surrogate, not a P99 identity. Thresholds/scales
    and lambda must come from the frozen training protocol, never test rows.
    """

    def __init__(self, tau_by_workflow: dict[int, float],
                 scale_by_workflow: dict[int, float], *, lambda_per_s: float):
        self.tau = {int(k): float(v) for k, v in tau_by_workflow.items()}
        self.scale = {int(k): float(v) for k, v in scale_by_workflow.items()}
        if not self.tau or self.tau.keys() != self.scale.keys():
            raise ValueError("threshold and scale maps must cover the same workflows")
        if any(not math.isfinite(v) or v <= 0 for v in (*self.tau.values(), *self.scale.values())):
            raise ValueError("tail thresholds and scales must be positive and finite")
        if not math.isfinite(lambda_per_s) or lambda_per_s < 0:
            raise ValueError("lambda_per_s must be finite and nonnegative")
        self.lambda_per_s = float(lambda_per_s)
        self.cohort: dict[int, dict[str, Any]] = {}
        self.n_cohort = 0
        self.n_unfinished = 0
        self.crossings: list[tuple[float, int]] = []
        self.active_weight = 0.0
        self.active_count = 0
        self.last_time: float | None = None
        self.transition_start: float | None = None
        self.transition_reward = 0.0
        self.undiscounted_total = 0.0
        self.unweighted_tail_excess_s = 0.0

    def reset(self):
        """Clear one episode while preserving the frozen reward parameters."""
        self.cohort.clear()
        self.crossings.clear()
        self.n_cohort = self.n_unfinished = 0
        self.active_weight = 0.0
        self.active_count = 0
        self.last_time = None
        self.transition_start = None
        self.transition_reward = 0.0
        self.undiscounted_total = 0.0
        self.unweighted_tail_excess_s = 0.0

    def start_transition(self, now: float):
        self.advance(now)
        self.transition_start = float(now)
        self.transition_reward = 0.0

    def advance(self, now: float):
        now = float(now)
        if not math.isfinite(now):
            raise ValueError("non-finite reward time")
        if self.last_time is None:
            self.last_time = now
            return
        if now < self.last_time - 1e-12:
            raise ValueError("reward clock moved backwards")
        origin = self.transition_start if self.transition_start is not None else self.last_time
        t = self.last_time
        # Process all known threshold crossings inside the interval. This keeps
        # the integral exact even when the simulator has no event at a_i + tau.
        while self.crossings and self.crossings[0][0] <= now + 1e-12:
            cross, rid = self.crossings[0]
            if cross < t - 1e-12:
                import heapq
                heapq.heappop(self.crossings)
                row = self.cohort.get(rid)
                if row is not None and row["unfinished"] and not row["above"]:
                    row["above"] = True
                    self.active_weight += 1.0 / self.scale[row["workflow"]]
                    self.active_count += 1
                continue
            self._integrate_interval(t, cross, origin)
            t = cross
            import heapq
            heapq.heappop(self.crossings)
            row = self.cohort.get(rid)
            if row is not None and row["unfinished"] and not row["above"]:
                row["above"] = True
                self.active_weight += 1.0 / self.scale[row["workflow"]]
                self.active_count += 1
        self._integrate_interval(t, now, origin)
        self.last_time = now

    def _integrate_interval(self, start: float, end: float, origin: float):
        dt = max(0.0, end - start)
        if dt <= 0 or self.active_weight <= 0:
            return
        lam = self.lambda_per_s
        if lam == 0:
            area = dt
        else:
            area = math.exp(-lam * (start - origin)) * (-math.expm1(-lam * dt)) / lam
        self.transition_reward -= self.active_weight * area
        self.undiscounted_total += self.active_weight * dt
        self.unweighted_tail_excess_s += self.active_count * dt

    def arrived(self, request_id: int, workflow_id: int, arrival_s: float, *, cohort: bool):
        at = float(arrival_s)
        # Advance before inserting the new workflow. Besides preserving event
        # ordering, this starts the integral clock at the first accepted
        # arrival so threshold-crossing cost before the first route decision is
        # counted in the cohort total (but is not attributed to an action).
        self.advance(at)
        if not cohort:
            return
        wid = int(workflow_id)
        if wid not in self.tau:
            raise KeyError(f"no registered tail threshold for workflow {wid}")
        rid = int(request_id)
        if rid in self.cohort:
            raise ValueError("request entered the reward cohort twice")
        self.cohort[rid] = {"workflow": wid, "arrival": at,
                            "threshold_at": at + self.tau[wid],
                            "unfinished": True, "above": False}
        self.n_cohort += 1
        self.n_unfinished += 1
        import heapq
        heapq.heappush(self.crossings, (at + self.tau[wid], rid))

    def completed(self, request_id: int):
        row = self.cohort.get(int(request_id))
        if row is None or not row["unfinished"]:
            return
        if row["above"]:
            self.active_weight -= 1.0 / self.scale[row["workflow"]]
            self.active_count -= 1
            if self.active_weight < 1e-12:
                self.active_weight = 0.0
            if self.active_count < 0:
                raise RuntimeError("tail-reward active cohort count underflow")
        row["unfinished"] = False
        self.n_unfinished -= 1
        if self.n_unfinished < 0:
            raise RuntimeError("tail-reward unfinished cohort count underflow")
        # A queued threshold event checks for a missing ID and is therefore
        # safe to leave for lazy removal; completed request payloads need not
        # remain resident until the end of a long drain.
        self.cohort.pop(int(request_id), None)

    @property
    def cohort_size(self) -> int:
        return self.n_cohort

    @property
    def unfinished_cohort_size(self) -> int:
        return self.n_unfinished

    def close_transition(self, now: float):
        self.advance(now)
        reward = float(self.transition_reward)
        elapsed = 0.0 if self.transition_start is None else float(now - self.transition_start)
        self.transition_start = float(now)
        self.transition_reward = 0.0
        return reward, elapsed


def atomic_checkpoint(path: str | Path, model: nn.Module, metadata: dict[str, Any]):
    """Write detached CPU clones atomically and return the verified file hash."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    state = {key: value.detach().cpu().contiguous().clone()
             for key, value in model.state_dict().items()}
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp",
                                     dir=path.parent)
    os.close(fd)
    try:
        torch.save({"state_dict": state, "metadata": dict(metadata)}, temp_name)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    loaded = torch.load(path, map_location="cpu", weights_only=False)
    check = hashlib.sha256()
    for key, tensor in sorted(loaded["state_dict"].items()):
        value = tensor.detach().cpu().contiguous()
        check.update(key.encode())
        check.update(str(value.dtype).encode())
        check.update(value.numpy().tobytes())
    expected = hashlib.sha256()
    for key, tensor in sorted(state.items()):
        expected.update(key.encode())
        expected.update(str(tensor.dtype).encode())
        expected.update(tensor.numpy().tobytes())
    if check.hexdigest() != expected.hexdigest():
        raise RuntimeError("checkpoint save/load state hash mismatch")
    return digest
