"""Bounded, count-matched placement proposals using decision-time inputs only.

Matrices are node x function. No native target placement is accepted here.
The caller supplies the externally requested, feasible replica count vector.
"""
import numpy as np

from dfps.block_sa_value import state_arrays, candidate_arrays


def validate_layout(x, counts, weights, capacity):
    x = np.asarray(x)
    return (x.shape == (len(capacity), len(counts)) and np.isfinite(x).all()
            and (x >= 0).all() and np.equal(x, np.rint(x)).all()
            and np.array_equal(x.sum(0), counts) and (x.sum(0) >= 1).all()
            and (x @ weights <= capacity + 1e-8).all())


def coverage_features(state, layouts, anchor):
    """Online proxies. Lost coverage is weighted by observable local queues and
    rate apportioned to current replicas. Host loss is measured separately.
    """
    cur, q, cap, fn, *_ = state
    mask = state[6]
    x = np.asarray(layouts, dtype=float)
    if x.ndim == 2:
        x = x[None]
    # Function rate is the past-only sizing estimate, not future arrivals.
    demand = q + cur / np.maximum(cur.sum(0), 1)[None, :] * fn[:, 3][None, :] * fn[:, 0][None, :]
    denom = max(float(demand.sum()), 1e-9)
    lost_node = ((cur > 0)[None] & (x == 0)) * demand[None]
    host_cur = mask @ cur
    host_x = np.einsum('ij,bjf->bif', mask, x)
    lost_host = ((host_cur > 0)[None] & (host_x == 0)) * demand[None]
    # Distinguish loss of queue-serving capacity from loss of the last copy.
    pressure = (demand[None] / np.maximum(x, 1)).sum((1, 2)) / denom
    queue_pressure = (q[None] * fn[None, None, :, 0] / (1 + x)).sum((1, 2))
    _, linear = candidate_arrays(state, x)
    anchor = np.asarray(anchor)
    anchor_node = (((anchor > 0)[None] & (x == 0)) * demand[None]).sum((1, 2)) / denom
    anchor_host = (((mask @ anchor > 0)[None] & (host_x == 0)) * demand[None]).sum((1, 2)) / denom
    retained = np.minimum(x, cur[None]).sum((1, 2))
    moves = np.minimum(x.sum(1), cur.sum(0)[None]).sum(1) - retained
    return dict(anchor_node_loss=anchor_node, anchor_host_loss=anchor_host,
                node_loss=lost_node.sum((1, 2)) / denom,
                host_loss=lost_host.sum((1, 2)) / denom,
                queue_loss=(((cur > 0)[None] & (x == 0)) * q[None]).sum((1, 2)),
                pressure=pressure, queue_pressure=queue_pressure,
                cross=linear[:, 2], churn=moves,
                anchor_churn=np.abs(x - np.asarray(anchor)[None]).sum((1, 2)) / 2)


def coverage_score(state, layouts, anchor):
    """Fixed dimensionless heuristic, lower is better. Coefficients are design
    constants, not fitted on replay outcomes. Ties prefer the anchor.
    """
    f = coverage_features(state, layouts, anchor)
    return (f['pressure'] + 2 * f['node_loss'] + 2 * f['host_loss']
            + f['cross'] / max(float(state[4].sum()), 1e-9)
            + 0.05 * f['churn'] / max(float(state[0].sum()), 1.))


def generate(state, anchor, *, budget=64, attempts=4096, seed=0):
    """Deterministic bounded independent bank of feasible single, pair and
    three-node block exchanges. The attempt cap bounds work even on tight nodes.
    No F7 target layout or outcome enters generation.
    """
    cur, q, cap, fn = state[:4]
    anchor = np.asarray(anchor)
    weights = fn[:, 2]
    counts = anchor.sum(0)
    if budget < 1 or attempts < 0 or not validate_layout(anchor, counts, weights, cap):
        raise ValueError('Invalid anchor or budget')
    anchor = anchor.astype(int)
    rng = np.random.default_rng(seed)
    n, f = anchor.shape
    # Proposal weights use only the saved state. Random exploration remains
    # available even when queues are empty or the directed proposal is infeasible.
    demand = q + cur / np.maximum(cur.sum(0), 1)[None, :] * fn[:, 3] * fn[:, 0]
    host_affinity = state[6] @ anchor @ state[5]
    bank = [anchor.copy()]
    seen = {anchor.tobytes()}
    families = ['anchor']
    # Parents come from the bank, allowing coordinated changes over several steps.
    # Rotate operation types so the first feasible type cannot consume the budget.
    for attempt in range(attempts):
        if len(bank) >= budget or n < 2:
            break
        kind = attempt % 3
        base = bank[0] if rng.random() < .65 else bank[int(rng.integers(len(bank)))]
        size = min(n, 3 if kind == 2 else 2)
        if kind == 2 and size < 3:
            continue
        directed = rng.random() < .5
        if directed:
            # Prefer a source with pressure or a communicating neighbor, then
            # sample other nodes independently. Capacity is checked below.
            node_weight = (demand * (base > 0)).sum(1) + 1.
            nodes = rng.choice(n, size=size, replace=False, p=node_weight/node_weight.sum())
        else:
            nodes = rng.choice(n, size=size, replace=False)
        x = base.copy()
        if kind == 0:
            i, j = nodes
            available = np.flatnonzero(base[i] > 0)
            if not len(available):
                continue
            if directed:
                pref = demand[i, available] + host_affinity[j, available] + 1.
                a = int(rng.choice(available, p=pref/pref.sum()))
            else:
                a = int(rng.choice(available))
            amount = int(rng.integers(1, min(int(base[i, a]), 4) + 1))
            x[i, a] -= amount
            x[j, a] += amount
        elif kind == 1:
            i, j = nodes
            ai, aj = np.flatnonzero(base[i] > 0), np.flatnonzero(base[j] > 0)
            if not len(ai) or not len(aj):
                continue
            if directed:
                wi = demand[i, ai] + host_affinity[j, ai] + 1.
                wj = demand[j, aj] + host_affinity[i, aj] + 1.
                a, b = int(rng.choice(ai, p=wi/wi.sum())), int(rng.choice(aj, p=wj/wj.sum()))
            else:
                a, b = int(rng.choice(ai)), int(rng.choice(aj))
            if a == b:
                continue
            amount = int(rng.integers(1, min(int(base[i,a]), int(base[j,b]), 4) + 1))
            x[i,a] -= amount; x[j,a] += amount
            x[j,b] -= amount; x[i,b] += amount
        else:
            assignments = [np.flatnonzero(base[i] > 0) for i in nodes]
            if any(not len(a) for a in assignments):
                continue
            funcs = [int(rng.choice(a)) for a in assignments]
            if len(set(funcs)) < 3:
                continue
            for k, (i, a) in enumerate(zip(nodes, funcs, strict=True)):
                x[i,a] -= 1
                x[nodes[(k+1) % 3],a] += 1
        key = x.tobytes()
        if key in seen or not validate_layout(x, counts, weights, cap):
            continue
        seen.add(key)
        bank.append(x)
        families.append(('relocate', 'exchange', 'cycle')[kind])
    return np.stack(bank), families


def select_diverse(state, layouts, families, anchor, *, k=12):
    """Select by fixed scores, then structural diversity. Never reads outcomes."""
    if k < 1 or len(layouts) != len(families):
        raise ValueError('Invalid selection request')
    scores = coverage_score(state, layouts, anchor)
    chosen = [0]
    best = int(scores.argmin())
    if k > 1 and best != 0:
        chosen.append(best)
    # Include the previous pressure/locality heuristic as a comparable action.
    _, linear = candidate_arrays(state, layouts)
    simple = int(np.argmin(linear[:, 5] + linear[:, 2] / 120.))
    if len(chosen) < k and simple not in chosen:
        chosen.append(simple)
    # Reserve one slot per available operation, in increasing score order.
    for family in ('relocate', 'exchange', 'cycle'):
        if len(chosen) >= k:
            break
        pool = [i for i, t in enumerate(families) if t == family and i not in chosen]
        if pool:
            chosen.append(min(pool, key=lambda i: (scores[i], i)))
    scale = max(float(state[0].sum()), 1.)
    while len(chosen) < min(k, len(layouts)):
        remaining = [i for i in range(len(layouts)) if i not in chosen]
        def priority(i):
            distance = min(np.abs(layouts[i] - layouts[j]).sum() for j in chosen) / (2 * scale)
            return (scores[i] - 0.1 * distance, i)
        chosen.append(min(remaining, key=priority))
    return np.asarray(chosen, dtype=int)


def propose(obs, counts, *, budget=64, k=12, attempts=4096, seed=0):
    """Generate an independent bank from observable state and external counts."""
    from testbed.diag.independent_placement import reconcile
    state = state_arrays(obs)
    cur, _, cap, fn = state[:4]
    anchor = reconcile(cur, counts, fn[:, 2], cap)
    if not np.array_equal(anchor.sum(0), counts):
        raise ValueError('Requested count vector cannot be packed exactly')
    layouts, families = generate(state, anchor, budget=budget, attempts=attempts, seed=seed)
    picks = select_diverse(state, layouts, families, anchor, k=k)
    scores = coverage_score(state, layouts[picks], anchor)
    # Anchor wins exact ties. Keep the candidate bank independent of native placements.
    choice = int(picks[int(scores.argmin())])
    return dict(anchor=anchor, layouts=layouts, families=families, picks=picks, choice=choice)


class CoveragePlacement:
    """Optional standalone allocator hook, with the same external sizing as F7.

    It does not call native placement. Only the simulator's past-only forecast,
    current layout and queues, static DAGs and host map enter its decisions.
    """
    def __init__(self, *, budget=64, k=12, attempts=4096, seed=0):
        self.options = dict(budget=budget, k=k, attempts=attempts, seed=seed)
        self.decisions = []

    def __call__(self, sim):
        from dfps.o3s import sizing_counts
        from types import SimpleNamespace
        adj, sc = sim.adjuster, sim.sc
        if (not adj.blind or adj.future == "rate" or adj.cand_mode != "nosim" or adj.hold
                or any(adj.churn.get(k) for k in ("shrink_hold_s", "shrink_delay", "cap",
                                                 "min_frac", "min_backlog", "relayout_delay"))):
            raise ValueError("Expected unmodified past-only sizing and application")
        _, rates = adj.forecast(sim)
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
        requested = sizing_counts(SimpleNamespace(ecc=sc.ecc, fw=sc.fw),
                                  fn_rates * np.array([f.exec_time for f in sc.functions]),
                                  adj.util_cap, bool(adj.churn.get("elastic")))
        from testbed.diag.independent_placement import reconcile
        # The sizing request can be impossible to pack node by node. Reconcile
        # it without consulting native placement and expose any shortfall.
        anchor = reconcile(sim.cnt.T, requested, np.asarray(sc.fw), np.asarray(sc.ecc))
        realized = anchor.sum(0)
        result = propose(obs, realized, **self.options)
        self.decisions.append(dict(time=float(sim.now), requested=requested.tolist(),
                                   counts=realized.tolist(), shortfall=(requested-realized).tolist(),
                                   bank_size=len(result['layouts']), picks=result['picks'].tolist(),
                                   choice=result['choice']))
        return result['layouts'][result['choice']].copy()
