"""Graph–Set actor components for the bounded DRL router study."""
from __future__ import annotations

from time import perf_counter

import numpy as np
import torch
from torch import nn

from .graph_set_router import GraphSetRouteRanker, graph_inputs
from .projected_router import completion_candidate_features


class ZeroInitializedGraphSetScorer:
    """Graph–Set scorer whose zero correction preserves completion-time routes.

    This is the parity-gate initialization, not a trained policy. It executes
    the graph and candidate-set encoders, and its exactly-zero output head
    contributes no correction. The deterministic completion-time score,
    transfer tie break, and node tie break therefore decide every action.
    """

    def __init__(self, scenario, *, width: int = 32):
        self.model = GraphSetRouteRanker(width=width, candidate_dim=8, output_dim=3)
        output_layers = [m for m in self.model.output.modules()
                         if isinstance(m, nn.Linear)]
        if not output_layers:
            raise RuntimeError("Graph–Set model has no output layer to initialize")
        with torch.no_grad():
            output_layers[-1].weight.zero_()
            output_layers[-1].bias.zero_()
        self.model.eval()
        torch.set_num_threads(1)
        functions, edges = graph_inputs(scenario)
        with torch.inference_mode():
            self.encoded = self.model.encode_functions(functions, edges)
        self.calls = 0
        self.candidates_scored = 0
        self.max_abs_output = 0.0
        self.inference_ms = []

    def rank(self, function, candidates, decision_time, n_nodes):
        if not candidates:
            raise RuntimeError("Graph–Set scorer received no feasible destinations")
        started = perf_counter()
        x = np.stack([completion_candidate_features(c, decision_time, n_nodes)
                      for c in candidates])
        tensor = torch.as_tensor(x, dtype=torch.float32)
        with torch.inference_mode():
            output = self.model.score_encoded(self.encoded, int(function), tensor)
        scores = output.cpu().numpy()
        if scores.shape != (len(candidates), 3) or not np.isfinite(scores).all():
            raise RuntimeError("initialized Graph–Set model returned invalid scores")
        max_abs = float(np.abs(scores).max(initial=0.0))
        self.max_abs_output = max(self.max_abs_output, max_abs)
        if max_abs != 0.0:
            raise RuntimeError("zero-initialized Graph–Set correction is not exactly zero")
        self.calls += 1
        self.candidates_scored += len(candidates)
        self.inference_ms.append((perf_counter() - started) * 1000.0)
        # Match CompletionTimeRouter's primary score and deterministic tie-breaks.
        best = min(range(len(candidates)), key=lambda i: (
            float(candidates[i]["projected_finish_s"]),
            float(candidates[i]["transfer_s"]), int(candidates[i]["node"])
        ))
        return int(candidates[best]["node"])

    def stats(self):
        values = np.asarray(self.inference_ms, dtype=float)
        return {
            "calls": self.calls,
            "candidates_scored": self.candidates_scored,
            "max_abs_model_output": self.max_abs_output,
            "inference_ms_mean": float(values.mean()) if len(values) else 0.0,
            "inference_ms_p95": float(np.percentile(values, 95)) if len(values) else 0.0,
            "initialization": "all weights and bias of final Graph–Set output layer set to exactly zero",
        }


class GraphSetPPOScorer:
    """Graph–Set actor-critic scorer with a bounded finish-time correction.

    Greedy mode selects the minimum projected finish plus its learned
    correction. Sampling mode is used only while collecting policy-gradient
    rollouts. The underlying simulator router always chooses from the feasible
    candidate set; no F7 route fallback is provided.
    """

    def __init__(self, scenario, *, model=None, training=False, seed=0,
                 correction_bound_s=0.25, temperature_s=0.25,
                 max_samples=4096):
        if correction_bound_s <= 0 or temperature_s <= 0 or max_samples < 1:
            raise ValueError("invalid Graph–Set PPO scorer settings")
        self.torch = torch
        self.model = model or GraphSetRouteRanker(width=32, candidate_dim=8,
                                                  output_dim=2)
        self.correction_bound_s = float(correction_bound_s)
        self.temperature_s = float(temperature_s)
        self.training = bool(training)
        self.max_samples = int(max_samples)
        self.rng = np.random.default_rng(int(seed))
        self.torch_generator = torch.Generator(device="cpu")
        self.torch_generator.manual_seed(int(seed))
        self.model.eval()
        torch.set_num_threads(1)
        functions, edges = graph_inputs(scenario)
        self.functions = functions
        self.edges = edges
        with torch.inference_mode():
            self.encoded = self.model.encode_functions(functions, edges)
        self.calls = 0
        self.inference_ms = []
        self.decision_count = 0
        self.samples = []

    def _raw_features(self, candidates, decision_time, n_nodes):
        return np.stack([completion_candidate_features(c, decision_time, n_nodes)
                         for c in candidates])

    def _outputs(self, function, features):
        tensor = self.torch.as_tensor(features, dtype=self.torch.float32)
        with self.torch.inference_mode():
            out = self.model.score_encoded(self.encoded, int(function), tensor)
        if out.shape != (len(features), 2) or not self.torch.isfinite(out).all():
            raise RuntimeError("Graph–Set PPO actor returned invalid scores")
        correction = self.correction_bound_s * self.torch.tanh(out[:, 0])
        value = out[:, 1].mean()
        return correction, value

    def rank(self, function, candidates, decision_time, n_nodes):
        if not candidates:
            raise RuntimeError("Graph–Set PPO actor received no feasible destinations")
        started = perf_counter()
        features = self._raw_features(candidates, decision_time, n_nodes)
        correction, value = self._outputs(function, features)
        finishes = np.asarray([float(c["projected_finish_s"]) for c in candidates])
        transfers = np.asarray([float(c["transfer_s"]) for c in candidates])
        nodes = np.asarray([int(c["node"]) for c in candidates], dtype=int)
        base = -(finishes - finishes.min()) / self.temperature_s
        logits = base + correction.cpu().numpy() / self.temperature_s
        distribution = self.torch.distributions.Categorical(
            logits=self.torch.as_tensor(logits, dtype=self.torch.float32))
        if self.training:
            action = int(self.torch.multinomial(
                distribution.probs, 1, generator=self.torch_generator).item())
        else:
            corrected_finish = finishes - correction.cpu().numpy()
            action = min(range(len(candidates)), key=lambda i: (
                float(corrected_finish[i]), float(transfers[i]), int(nodes[i])))
        log_prob = float(distribution.log_prob(
            self.torch.tensor(action, dtype=self.torch.long)).item())
        elapsed = (perf_counter() - started) * 1000.0
        self.calls += 1
        self.inference_ms.append(elapsed)
        self.decision_count += 1
        if self.training and len(self.samples) < self.max_samples:
            self.samples.append({
                "function": int(function), "features": features.astype(np.float32),
                "finish_offsets": (finishes - finishes.min()).astype(np.float32),
                "transfers": transfers.astype(np.float32),
                "nodes": nodes.astype(np.int64), "action": action,
                "old_log_prob": log_prob, "old_value": float(value.item()),
            })
        elif self.training:
            # Deterministic reservoir sampling across the full measured run.
            slot = int(self.rng.integers(0, self.decision_count))
            if slot < self.max_samples:
                self.samples[slot] = {
                    "function": int(function), "features": features.astype(np.float32),
                    "finish_offsets": (finishes - finishes.min()).astype(np.float32),
                    "transfers": transfers.astype(np.float32),
                    "nodes": nodes.astype(np.int64), "action": action,
                    "old_log_prob": log_prob, "old_value": float(value.item()),
                }
        return int(nodes[action])

    def stats(self):
        values = np.asarray(self.inference_ms, dtype=float)
        return {"calls": int(self.calls), "sampled_states": len(self.samples),
                "inference_ms_mean": float(values.mean()) if len(values) else 0.0,
                "inference_ms_p95": float(np.percentile(values, 95)) if len(values) else 0.0,
                "correction_bound_s": self.correction_bound_s,
                "temperature_s": self.temperature_s,
                "mode": "stochastic-rollout" if self.training else "greedy-frozen"}


def ppo_group_update(model, optimizer, rollout_groups, *, clip=0.2,
                     entropy_weight=0.01, value_weight=0.5, epochs=8,
                     minibatch=64, seed=0):
    """One group-relative PPO update from same-seed full-episode rollouts."""
    if not rollout_groups:
        raise ValueError("PPO update needs at least one rollout group")
    rows = []
    for group in rollout_groups:
        episodes = group["episodes"]
        rewards = np.asarray([float(ep["reward"]) for ep in episodes], dtype=np.float32)
        scale = float(rewards.std())
        advantages = ((rewards - rewards.mean()) / max(scale, 1e-6)).astype(np.float32)
        graph_functions = group["graph_functions"]
        graph_edges = group["graph_edges"]
        for ep, advantage in zip(episodes, advantages):
            for sample in ep["samples"]:
                rows.append((sample, float(advantage), float(advantage),
                             graph_functions, graph_edges))
    if not rows:
        raise ValueError("PPO rollout group contains no sampled decisions")

    rng = np.random.default_rng(int(seed))
    history = []
    model.train()
    for _ in range(int(epochs)):
        order = rng.permutation(len(rows))
        epoch_losses = []
        for begin in range(0, len(order), int(minibatch)):
            batch = [rows[int(i)] for i in order[begin:begin + int(minibatch)]]
            by_graph = {}
            logps, entropies, values, advs, targets = [], [], [], [], []
            for sample, advantage, target, graph_functions, graph_edges in batch:
                key = (graph_functions.tobytes(), graph_edges.tobytes())
                encoded = by_graph.get(key)
                if encoded is None:
                    gf = torch.as_tensor(graph_functions, dtype=torch.float32)
                    ge = torch.as_tensor(graph_edges, dtype=torch.float32)
                    encoded = model.encode_functions(gf, ge)
                    by_graph[key] = encoded
                cand = torch.as_tensor(sample["features"], dtype=torch.float32)
                output = model.score_encoded(encoded, sample["function"], cand)
                correction = 0.25 * torch.tanh(output[:, 0])
                temperature = 0.25
                logits = -(torch.as_tensor(sample["finish_offsets"], dtype=torch.float32)
                           / temperature) + correction / temperature
                dist = torch.distributions.Categorical(logits=logits)
                logps.append(dist.log_prob(torch.tensor(sample["action"], dtype=torch.long)))
                entropies.append(dist.entropy())
                values.append(output[:, 1].mean())
                advs.append(torch.tensor(advantage, dtype=torch.float32))
                targets.append(torch.tensor(target, dtype=torch.float32))
            logps = torch.stack(logps)
            entropies = torch.stack(entropies)
            values = torch.stack(values)
            advs = torch.stack(advs)
            targets = torch.stack(targets)
            old = torch.as_tensor([x[0]["old_log_prob"] for x in batch], dtype=torch.float32)
            ratio = torch.exp(torch.clamp(logps - old, -20.0, 20.0))
            policy_loss = -torch.minimum(ratio * advs,
                                         torch.clamp(ratio, 1.0 - clip, 1.0 + clip) * advs).mean()
            value_loss = 0.5 * (values - targets).square().mean()
            loss = policy_loss + float(value_weight) * value_loss - float(entropy_weight) * entropies.mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 0.5)
            optimizer.step()
            epoch_losses.append(float(loss.detach()))
        history.append(float(np.mean(epoch_losses)))
    model.eval()
    return {"loss_by_epoch": history, "sampled_decisions": len(rows),
            "rollouts": sum(len(g["episodes"]) for g in rollout_groups)}
