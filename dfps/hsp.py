"""Hierarchical workflow/network attention and container-set attention for placement."""
import torch
from torch import nn
from torch.nn import functional as F


class Attention(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.attention = nn.MultiheadAttention(width, 4, batch_first=True)
        self.norm = nn.LayerNorm(width)
        self.ff = nn.Sequential(nn.Linear(width, 2 * width), nn.GELU(), nn.Linear(2 * width, width))
        self.out = nn.LayerNorm(width)

    def forward(self, query, memory, *, bias=None, padding=None):
        result, _ = self.attention(query, memory, memory, attn_mask=bias,
                                   key_padding_mask=padding, need_weights=False)
        state = self.norm(query + result)
        return self.out(state + self.ff(state))


class PlacementModel(nn.Module):
    def __init__(self, width=64):
        super().__init__()
        self.function = nn.Linear(5, width)
        self.node = nn.Linear(3, width)
        self.container = nn.Linear(8, width)
        self.function_graph = Attention(width)
        self.network_graph = Attention(width)
        self.machine_pool = Attention(width)
        self.machine_broadcast = Attention(width)
        self.cross = Attention(width)
        self.inducing = nn.Parameter(torch.randn(8, width) * 0.1)
        self.pool = nn.Parameter(torch.randn(1, width) * 0.1)
        self.empty = nn.Parameter(torch.zeros(width))
        self.set_blocks = nn.ModuleList(nn.ModuleList((Attention(width), Attention(width))) for _ in range(2))
        self.set_pool = Attention(width)
        self.fuse = nn.Linear(2 * width, width)
        self.query = nn.Sequential(nn.Linear(width + 2, width), nn.GELU(), nn.Linear(width, width))
        self.key = nn.Linear(width, width)
        self.local = nn.Sequential(nn.Linear(3, width), nn.GELU(), nn.Linear(width, 1))
        self.scale = width ** -0.5

    def encode(self, sample, sparse_graph_k=None, sparse_graph_neighbors=None):
        fn, nodes, groups, hops, relations, tokens, padding = sample
        f = self.function(fn)[None]
        f = self.function_graph(f, f, bias=relations)
        n = self.node(nodes)[None]
        if sparse_graph_k is None or sparse_graph_k >= n.shape[1]:
            n = self.network_graph(n, n, bias=-hops)
        else:
            # Keep the existing trained attention weights, but attend only to
            # each node's K nearest nodes (including itself).
            nnodes=n.shape[1]; k=max(1,min(int(sparse_graph_k),nnodes))
            ids = (sparse_graph_neighbors if sparse_graph_neighbors is not None else
                   torch.topk(hops, k=k, dim=-1, largest=False, sorted=True).indices)
            if ids.shape != (nnodes, k):
                raise ValueError('Sparse graph neighbor index shape is invalid')
            memory=n[0][ids]
            query=n[0,:,None,:]
            bias=(-hops.gather(1,ids))[:,None,:].expand(nnodes,4,k).reshape(nnodes*4,1,k)
            result,_=self.network_graph.attention(query.reshape(nnodes,1,-1),
                memory.reshape(nnodes,k,-1),memory.reshape(nnodes,k,-1),
                attn_mask=bias,need_weights=False)
            state=self.network_graph.norm(query.reshape(nnodes,1,-1)+result)
            n=self.network_graph.out(state+self.network_graph.ff(state)).reshape(1,nnodes,-1)
        mask = groups.unique()[:, None] == groups[None, :]
        pooled = (mask.float() @ n[0]) / mask.sum(dim=1, keepdim=True)
        machine = self.machine_pool(pooled[None], n, bias=torch.zeros_like(mask, dtype=n.dtype).masked_fill(~mask, -torch.inf))
        n = self.machine_broadcast(n, machine, bias=torch.zeros_like(mask.T, dtype=n.dtype).masked_fill(~mask.T, -torch.inf))
        n = self.cross(n, f)[0]

        state = self.container(tokens)
        state = torch.cat((state, self.empty.expand(len(state), 1, -1)), dim=1)
        padding = F.pad(padding, (0, 1), value=False)
        inducing = self.inducing.expand(len(state), -1, -1)
        for pool, broadcast in self.set_blocks:
            landmarks = pool(inducing, state, padding=padding)
            state = broadcast(state, landmarks)
        summary = self.set_pool(self.pool.expand(len(state), -1, -1), state, padding=padding)[:, 0]
        gate = torch.sigmoid(self.fuse(torch.cat((n, summary), dim=-1)))
        return f[0], self.key(gate * n + (1 - gate) * summary)

    def logits(self, encoded, function, delta, outstanding, local, mask):
        functions, keys = encoded
        query = self.query(torch.cat((functions[function], delta[:, None], outstanding[:, None]), dim=-1))
        scores = query @ keys.T * self.scale + self.local(local).squeeze(-1)
        return scores.masked_fill(~mask, -torch.inf)


class CompleteLayoutScores(nn.Module):
    """Score each function and node from the hierarchical and set encoders."""

    def __init__(self, width=64):
        super().__init__()
        self.encoder = PlacementModel(width)
        self.head = nn.Sequential(nn.Linear(2 * width + 1, width), nn.GELU(), nn.Linear(width, 1))

    def forward(self, sample, current, sparse_graph_k=None, sparse_graph_neighbors=None):
        functions, nodes = self.encoder.encode(sample, sparse_graph_k=sparse_graph_k,
                                               sparse_graph_neighbors=sparse_graph_neighbors)
        nf, nnodes = functions.shape[0], nodes.shape[0]
        if current.shape != (nnodes, nf):
            raise ValueError('Current layout shape does not match encoded state')
        f = functions[None, :, :].expand(nnodes, nf, -1)
        n = nodes[:, None, :].expand(nnodes, nf, -1)
        return self.head(torch.cat((f, n, torch.log1p(current)[..., None]), dim=-1)).squeeze(-1)


class CandidatePlacementScorer(nn.Module):
    """Predict mean seconds, P99 seconds and cross-host MB per arrival for each layout."""

    OUTPUTS = ("mean_makespan_s", "p99_makespan_s", "cross_host_mb_per_arrival")

    def __init__(self, width=64):
        super().__init__()
        self.encoder = PlacementModel(width)
        self.history = nn.Linear(3, width)
        self.candidate = nn.Sequential(nn.Linear(2 * width + 3, width), nn.GELU(),
                                       nn.Linear(width, width))
        self.interaction = Attention(width)
        self.pool_token = nn.Parameter(torch.zeros(1, 1, width))
        self.pool = Attention(width)
        self.output = nn.Sequential(nn.Linear(width, width), nn.GELU(), nn.Linear(width, 3))

    def forward(self, sample):
        graph_state, history, candidates = sample
        functions, nodes = self.encoder.encode(graph_state)
        if (history.shape != (nodes.shape[0], 3) or candidates.ndim != 4
                or candidates.shape[1:] != (nodes.shape[0], functions.shape[0], 3)):
            raise ValueError("Candidate or history shape does not match the graph")
        batch, n_nodes, n_functions, _ = candidates.shape
        nodes_with_history = nodes + self.history(history)
        node_features = nodes_with_history[None, :, None, :].expand(batch, n_nodes, n_functions, -1)
        function_features = functions[None, None, :, :].expand(batch, n_nodes, n_functions, -1)
        states = self.candidate(torch.cat((node_features, function_features, candidates), dim=-1))
        states = states.reshape(batch, n_nodes * n_functions, -1)
        states = self.interaction(states, states)
        pooled = self.pool(self.pool_token.expand(batch, -1, -1), states)[:, 0]
        return self.output(pooled)
