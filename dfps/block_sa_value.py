"""Reduced, decision-time-only layout value model and matched linear features."""
import math

import numpy as np
import torch
from torch import nn

SCHEMA = "block-sa-reduced-v1"


def state_arrays(obs):
    """Deliberately ignore target_layout/target_counts and all outcome fields."""
    current = np.asarray(obs["current_layout"], dtype=float)
    n, f = current.shape
    hosts = np.asarray(obs["node_to_machine"], dtype=int)
    cap = np.asarray(obs["capacity"], dtype=float)
    functions = np.asarray(obs["functions"], dtype=float)
    queues = np.asarray(obs["queues"], dtype=float)
    edges = np.zeros((f, f), dtype=float)
    for wf in obs["workflows"]:
        for u, v, size in wf["edges"]:
            edges[wf["functions"][u], wf["functions"][v]] += float(size) * float(wf["rate"])
    affinity = edges + edges.T
    occupied = current @ functions[:, 2]
    node = np.column_stack((cap, cap - occupied, queues.sum(1),
                            current.sum(1), np.bincount(hosts)[hosts]))
    fn = np.column_stack((functions, current.sum(0), queues.sum(0),
                          edges.sum(0), edges.sum(1)))
    # Host identity is represented by membership, with no arbitrary host ID.
    host_mask = (hosts[:, None] == hosts[None, :]).astype(float)
    hops = np.asarray(obs["network"]["hops"], dtype=float)
    return current, queues, cap, functions, edges, affinity, host_mask, hops, node, fn


def candidate_arrays(state, layouts):
    current, q, cap, functions, edges, affinity, host_mask, *_ = state
    x = np.asarray(layouts, dtype=float)
    if x.ndim == 2:
        x = x[None]
    if x.shape[1:] != current.shape or not np.isfinite(x).all():
        raise ValueError("Invalid candidate shape or values")
    total = x.sum(1)
    fractions = x / np.maximum(total[:, None, :], 1)
    same = np.einsum("bif,ij,bjg->bfg", fractions, host_mask, fractions)
    cross = (edges[None] * (1 - same)).sum((1, 2))
    free = cap[None] - x @ functions[:, 2]
    delta = x - current[None]
    # Local assignment, changes, queue pressure and host-level affinity.
    host_x = np.einsum("ij,bjf->bif", host_mask, x)
    connected = np.einsum("bif,fg->big", host_x, affinity)
    connected /= np.maximum(affinity.sum(0)[None, None, :], 1e-8)
    local = np.stack((x, delta, np.abs(delta), np.broadcast_to(q, x.shape),
                      connected, np.broadcast_to(free[:, :, None], x.shape)), axis=-1)
    pressure = q * functions[:, 0][None]
    linear = np.column_stack((np.abs(delta).sum((1, 2)), (delta != 0).sum((1, 2)),
        cross, free.min(1), free.std(1), (pressure[None] / (1 + x)).sum((1, 2)),
        (pressure[None] * (x == 0)).sum((1, 2)), (x * current).sum((1, 2)),
        (x * q[None]).sum((1, 2)), (free < 1).sum(1)))
    return local, linear


def signed_log(x):
    return np.sign(x) * np.log1p(np.abs(x))


def tensors(state, layouts):
    local, linear = candidate_arrays(state, layouts)
    current, q, cap, functions, edges, affinity, mask, hops, node, fn = state
    def tensor(x):
        return torch.as_tensor(np.asarray(x), dtype=torch.float32)
    return (tensor(signed_log(node)), tensor(signed_log(fn)), tensor(signed_log(edges)),
            tensor(mask), tensor(hops), tensor(signed_log(local)), tensor(signed_log(linear)))


class BlockValue(nn.Module):
    """Function attention, host pooling, then attention over candidate assignments."""
    def __init__(self, width=64):
        super().__init__()
        self.node = nn.Linear(5, width)
        self.function = nn.Linear(8, width)
        self.local = nn.Linear(6, width)
        self.graph = nn.MultiheadAttention(width, 4, batch_first=True)
        self.norm = nn.LayerNorm(width)
        self.host = nn.Linear(2 * width, width)
        self.set = nn.TransformerEncoderLayer(width, 4, 2 * width, dropout=0.,
                                              activation="gelu", batch_first=True)
        self.query = nn.Parameter(torch.zeros(1, 1, width))
        self.pool = nn.MultiheadAttention(width, 4, batch_first=True)
        self.out = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, width),
                                 nn.GELU(), nn.Linear(width, 1))

    def forward(self, inputs):
        node, fn, edges, mask, hops, local, _ = inputs
        f = self.function(fn)[None]
        z, _ = self.graph(f, f, f, attn_mask=edges, need_weights=False)
        f = self.norm(f + z)[0]
        n = self.node(node)
        host = (mask @ n) / mask.sum(1, keepdim=True)
        n = self.host(torch.cat((n, host), -1))
        z = self.local(local) + n[None, :, None, :] + f[None, None, :, :]
        z = self.set(z.flatten(1, 2))
        pooled, _ = self.pool(self.query.expand(len(z), -1, -1), z, z, need_weights=False)
        return self.out(pooled[:, 0]).squeeze(-1)
