"""Opt-in placement prototype. The external count request precedes any node choices."""
from itertools import combinations, product
from types import SimpleNamespace

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import csr_matrix, vstack

from dfps.block_sa_value import state_arrays, tensors
from dfps.o3s import sizing_counts


def integer_array(x):
    a = np.asarray(x, dtype=float)
    if not np.isfinite(a).all() or (a < 0).any() or (np.rint(a) != a).any():
        raise ValueError("Nonnegative integer counts required")
    return a.astype(int)


def _tight_pack(current, requested, w, cap):
    """Solve exact near-full packings as a multiple-choice knapsack, in integer centi-units."""
    n, f = current.shape
    # Enumerate the largest domain implicitly via the remaining capacity.
    last = int(np.argmax(np.minimum(requested, cap.max() // w)))
    other = [j for j in range(f) if j != last]
    bounds = np.minimum(requested[other], cap.max() // w[other])
    if np.prod(bounds + 1, dtype=float) > 40000:
        return None
    prefixes = np.array(list(product(*(range(k + 1) for k in bounds))), int)
    used = prefixes @ w[other]
    slack = cap.sum() - requested @ w
    for drops in range(min(2, int(requested.sum()) - f) + 1):
        # No one node can leave more free capacity than the whole cluster.
        unused = slack + drops * w.max()
        if unused < 0:
            continue
        pools = []
        for limit in cap:
            remaining = limit - used
            lo = np.maximum(0, -((unused - remaining) // w[last]))
            hi = np.minimum(requested[last], remaining // w[last])
            lengths = np.maximum(0, hi - lo + 1)
            if not lengths.sum():
                break
            if lengths.sum() > 6000:
                return None
            ids = np.repeat(np.arange(len(prefixes)), lengths)
            options = np.empty((len(ids), f), dtype=int)
            options[:, other] = prefixes[ids]
            options[:, last] = lo[ids] + np.arange(len(ids)) - (np.cumsum(lengths) - lengths)[ids]
            pools.append(options)
        if len(pools) < n:
            continue
        patterns = np.vstack(pools)
        nodes = np.repeat(np.arange(n), [len(pool) for pool in pools])
        m = len(nodes)
        groups = csr_matrix((np.ones(m), (nodes, np.arange(m))), shape=(n, m))
        matrix = vstack((groups, csr_matrix(patterns.T), csr_matrix(patterns.sum(1)[None])))
        total = requested.sum() - drops
        low = np.r_[np.ones(n), np.maximum(1, requested - drops), total]
        high = np.r_[np.ones(n), requested, total]
        cost = -np.minimum(current[nodes], patterns).sum(1)
        res = milp(cost, integrality=1, bounds=Bounds(0, 1),
                   constraints=LinearConstraint(matrix, low, high),
                   options={"presolve": False, "mip_rel_gap": 0., "node_limit": 10000})
        if res.status == 2:
            continue
        if not res.success or res.x is None:
            return None
        chosen = res.x > .5
        x = patterns[chosen]
        if (not np.array_equal(nodes[chosen], np.arange(n)) or x.sum() != total
                or (x.sum(0) < 1).any() or (x.sum(0) > requested).any() or (x @ w > cap).any()
                or abs(res.fun + np.minimum(current, x).sum()) > 1e-5):
            raise RuntimeError("Node patterns failed independent validation")
        return x
    return None


def reconcile(current, requested, weights, capacity):
    """Pack as many requested replicas as possible, then keep as many in place as possible."""
    current, requested = integer_array(current), integer_array(requested)
    w, cap = np.asarray(weights, float), np.asarray(capacity, float)
    n, f = current.shape
    if (not n or not f or w.shape != (f,) or requested.shape != (f,) or cap.shape != (n,)
            or (requested < 1).any() or not np.isfinite(w).all() or not np.isfinite(cap).all()
            or (w <= 0).any() or (current @ w > cap + 1e-9).any()):
        raise ValueError("Invalid sizing or capacity")
    if np.array_equal(requested, current.sum(0)):
        return current.copy()
    # The archived HOST-1 CAP-W2 scenarios have two-decimal resource weights.
    for values in (w, cap):
        if not np.allclose(values * 100, np.rint(values * 100), rtol=0, atol=1e-8):
            raise ValueError("Expected CAP-W2 resource units")
    units = np.rint(w * 100).astype(int)
    limits = np.rint(cap * 100).astype(int)
    if (units <= 0).any():
        raise ValueError("Invalid resource units")
    if limits.sum() - requested @ units <= units.max():
        exact = _tight_pack(current, requested, units, limits)
        if exact is not None:
            return exact
    # Variables are assignments x and retained replicas z <= min(current, x).
    m = current.size
    totals = np.tile(np.eye(f), (1, n))
    used = np.kron(np.eye(n), np.rint(w * 100))
    limits = np.vstack([np.c_[totals, np.zeros_like(totals)],
                        np.c_[used, np.zeros_like(used)],
                        np.c_[-np.eye(m), np.eye(m)]])
    lower = np.r_[np.ones(f), np.full(n + m, -np.inf)]
    upper = np.r_[requested, np.rint(cap * 100), np.zeros(m)]
    # One packed replica always outweighs the entire secondary objective.
    cost = -np.r_[np.full(m, current.sum() + 1), np.ones(m)]
    result = milp(cost, integrality=np.r_[np.ones(m), np.zeros(m)],
                  bounds=Bounds(0, np.r_[np.tile(requested, n), current.ravel()]),
                  constraints=LinearConstraint(limits, lower, upper),
                  options={"presolve": False, "mip_rel_gap": 0., "node_limit": 10000})
    if not result.success or result.x is None:
        raise RuntimeError(f"No verified count reconciliation: {result.message}")
    raw = result.x[:m].reshape(n, f)
    x = np.rint(raw).astype(int)
    obj = (current.sum() + 1) * x.sum() + np.minimum(current, x).sum()
    if (not np.allclose(x, raw, atol=1e-6, rtol=0) or (x < 0).any()
            or (x.sum(0) < 1).any() or (x.sum(0) > requested).any()
            or (x @ w > cap + 1e-9).any() or abs(result.fun + obj) > 1e-5):
        raise RuntimeError("Count reconciliation failed independent validation")
    return x


def neighbors(anchor, weights, capacity):
    """Enumerate the anchor, feasible single relocations and pairwise exchanges."""
    w, cap = np.asarray(weights), np.asarray(capacity)
    n, f = anchor.shape
    free = cap - anchor @ w
    layouts = [anchor]
    for i, j in combinations(range(n), 2):
        for a in range(-1, f):
            if a >= 0 and not anchor[i, a]:
                continue
            for b in range(-1, f):
                if a == b or (b >= 0 and not anchor[j, b]):
                    continue
                shift = (w[a] if a >= 0 else 0.) - (w[b] if b >= 0 else 0.)
                if shift > free[j] + 1e-9 or -shift > free[i] + 1e-9:
                    continue
                x = anchor.copy()
                if a >= 0:
                    x[i, a] -= 1
                    x[j, a] += 1
                if b >= 0:
                    x[j, b] -= 1
                    x[i, b] += 1
                layouts.append(x)
    return np.stack(layouts)


def graph_scores(models):
    """Adapt outcome-trained BlockValue models, never the F7-relative selector."""
    import torch

    ensemble = tuple(model.eval() for model in models)
    if not ensemble:
        raise ValueError("Expected at least one fitted value model")

    @torch.no_grad()
    def score(state, layouts):
        out = []
        for i in range(0, len(layouts), 64):
            inputs = tensors(state, layouts[i:i + 64])
            out.append(np.mean([m(inputs).cpu().numpy() for m in ensemble], axis=0))
        return np.concatenate(out)

    return score


def propose(obs, score, *, util_cap=.8, elastic=False):
    """Use only the current state and measured function rates. Return an audited bank."""
    state = state_arrays(obs)
    current, queues, cap, functions = state[:4]
    w = functions[:, 2]
    if (not np.isfinite(functions).all() or (functions < 0).any()
            or not np.isfinite(queues).all() or (queues < 0).any() or util_cap <= 0):
        raise ValueError("Invalid observable inputs")
    requested = sizing_counts(SimpleNamespace(ecc=cap, fw=w), functions[:, 3] * functions[:, 0],
                              util_cap, elastic)
    anchor = reconcile(current, requested, w, cap)
    layouts = neighbors(anchor, w, cap)
    counts = anchor.sum(0)
    if ((layouts < 0).any() or (layouts.sum(axis=1) != counts).any()
            or (layouts @ w > cap + 1e-9).any()):
        raise RuntimeError("Infeasible candidate")
    layouts.setflags(write=False)
    scores = np.asarray(score(state, layouts), dtype=float)
    if scores.shape != (len(layouts),) or not np.isfinite(scores).all():
        raise ValueError("Expected one finite score per layout")
    # Ties favor retaining the anchor, then deterministic enumeration order.
    choice = int(scores.argmin())
    return dict(requested=requested.tolist(), counts=counts.tolist(),
                shortfall=(requested - counts).tolist(), layouts=layouts.tolist(),
                scores=scores.tolist(), choice=choice)


class IndependentPlacement:
    """Assign to adj.standalone_allocator in the frozen7 runtime for engineering checks."""

    def __init__(self, score):
        self.score = score
        self.decisions = []

    def __call__(self, sim):
        adj = sim.adjuster
        if (not adj.blind or adj.cand_mode != "nosim" or adj.hold
                or any(adj.churn.get(k) for k in ("shrink_hold_s", "shrink_delay", "cap",
                                                 "min_frac", "min_backlog", "relayout_delay"))):
            raise ValueError("Expected past-only sizing and unmodified placement application")
        _, rates = adj.forecast(sim)
        sc = sim.sc
        fn_rates = np.zeros(len(sc.functions))
        workflows = []
        for wf, rate in zip(sc.workflows, rates, strict=True):
            np.add.at(fn_rates, np.asarray(wf.ft, dtype=int), rate)
            workflows.append(dict(functions=wf.ft, rate=rate,
                                  edges=[(u, v, size) for (u, v), size in wf.ss.items()]))
        obs = dict(current_layout=sim.cnt.T, capacity=sc.ecc, node_to_machine=sim.net.hosts,
                   network=dict(hops=sim.net.h), workflows=workflows,
                   functions=[[f.exec_time, f.cold_start, w, r]
                              for f, w, r in zip(sc.functions, sc.fw, fn_rates, strict=True)],
                   queues=[[len(q) for q in row] for row in sim.queue])
        result = propose(obs, self.score, util_cap=adj.util_cap,
                         elastic=bool(adj.churn.get("elastic")))
        self.decisions.append(dict(time=float(sim.now), **result))
        return np.asarray(result["layouts"][result["choice"]], dtype=int)
