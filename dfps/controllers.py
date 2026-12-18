"""Simple heuristics for the headroom study (plan faas-edge-adaptation, Task 9). Each one is the "does a cheap rule already
capture the headroom?" check of one direction; none has a cost model, forecast or guarantee on purpose.

* D1  RateChangeTrigger        : re-run the DFPS annealing step only when the per-function request rate changed by more than
                                 `threshold` (relative L1 change) since the last re-plan (|d lambda| / lambda >= 0.3).
* D2  QueueThresholdAdmission  : reject a request when the number of requests in the system exceeds `theta` x total slots.
* D3  affinity_greedy_placement: instance counts proportional to expected load; instances placed greedily next to the
                                 functions they exchange the most data with (state size x request rate).
"""
from __future__ import annotations

import numpy as np


class RateChangeTrigger:
    """Adjuster wrapper (D1 heuristic). `inner` is a SimulatedAnnealing (B*); the trigger is evaluated every `check_s` seconds."""

    def __init__(self, inner, threshold=0.3, check_s=1.0):
        self.inner, self.threshold, self.next_interval = inner, float(threshold), float(check_s)
        self.ref = None
        self.n_triggered = 0

    def _rates(self, sim):
        return sim.lam.sum(axis=1).copy()                    # per-function request rate (all nodes)

    def run(self, sim):
        cur = self._rates(sim)
        if self.ref is None:                                 # first observation: becomes the reference, nothing to compare to
            self.ref = cur
            return None
        tot = max(float(self.ref.sum()), 1e-9)
        change = float(np.abs(cur - self.ref).sum()) / tot
        if change < self.threshold:
            return None
        self.ref = cur
        self.n_triggered += 1
        return self.inner.run(sim)


class QueueThresholdAdmission:
    """Admission callable (D2 heuristic): admit iff requests in system <= theta x total container slots."""

    def __init__(self, theta=2.0):
        self.theta = float(theta)

    def __call__(self, sim, req):
        return (sim.active + len(sim.waiting)) <= self.theta * float(sim.sc.ecc.sum())


def expected_workflow_rates(sc):
    """Requests per second of every workflow: from the scenario's per-application rates, else from the arrival list."""
    if "per_app_rate" in sc.meta:
        return np.array(sc.meta["per_app_rate"], dtype=float)
    dur = max(a[0] for a in sc.arrivals) if sc.arrivals else 1.0
    cnt = np.zeros(len(sc.workflows))
    for _, w, _ in sc.arrivals:
        cnt[w] += 1
    return cnt / dur


def proportional_counts(demand, S, floor=None, fw=None):
    """Instance counts: >= floor (default 1) each, remaining (fw-weighted) budget S proportional to demand (largest
    remainder). fw (default all-ones, in S's units) is each function's per-instance weight -- 2026-10-27,
    problem-scope.md S2/S10 ("D2 fitting rule"): None/all-ones reproduces the original integer-slot algorithm
    exactly (verified: 0 mismatches across 30k randomised trials against the pre-fw version). A single descending-
    remainder pass can under-fill a heterogeneous budget (a function's weight may not fit even when a later,
    cheaper one's would), so the top-up loops until nothing more fits rather than taking exactly `S - sum(floor)`
    slots as the uniform-weight case safely can."""
    F = len(demand)
    fw = np.ones(F) if fw is None else np.asarray(fw, dtype=float)
    n_f = np.ones(F, dtype=int) if floor is None else np.maximum(1, np.asarray(floor, dtype=int))
    used = float((n_f * fw).sum())
    left = S - used
    if left < -1e-9:
        raise ValueError("fewer container slots than required instances")
    demand = np.asarray(demand, dtype=float)
    # the budget is in capacity units, so it is shared in proportion to the CAPACITY each function needs (busy containers x
    # container weight), not to its busy-container count: 2026-11-02 fix, found when ours lost its edge at 85% load on CAP-W1
    # (sharing by count gave heavy functions fewer containers than their load needs: 11 of 30 functions above 95% utilisation,
    # utilisation correlated +0.99 with the weight). With fw all ones the two are identical.
    cap_demand = demand * fw
    share = (cap_demand / cap_demand.sum() * left) if cap_demand.sum() > 0 else np.full(F, left / F)
    extra = np.floor(np.maximum(share, 0.0) / fw).astype(int)
    n_f = n_f + extra
    used = float((n_f * fw).sum())
    frac = np.where(fw > 0, share / fw - extra, -np.inf)
    while True:
        progressed = False
        for f in np.argsort(-frac):
            if S - used >= fw[f] - 1e-9:
                n_f[f] += 1
                used += fw[f]
                frac[f] -= 1.0
                progressed = True
            if S - used < fw.min() - 1e-9:
                break
        if not progressed or S - used < fw.min() - 1e-9:
            break
    return n_f


def _uniform_only(fn):
    """Placement rules written for one slot per container (2026-11-02 audit, knowledge/synthesis/heterogeneous-container-sizes.md):
    on a scenario with unequal container sizes (sc.fw not all ones) they would silently overfill nodes, so they refuse instead."""
    import functools

    @functools.wraps(fn)
    def wrapper(sc, *a, **k):
        if not np.allclose(sc.fw, 1.0):
            raise NotImplementedError(f"{fn.__name__} assumes equal container sizes; use queue_aware_placement (weight-aware)")
        return fn(sc, *a, **k)
    return wrapper


def origin_weights(arrivals, ne):
    """Share of requests arriving at each node, from an observed window of arrivals (no look-ahead)."""
    w = np.zeros(int(ne))
    for a in arrivals:
        w[a[2]] += 1.0
    return w / w.sum() if w.sum() else np.full(int(ne), 1.0 / int(ne))


@_uniform_only
def affinity_placement_v2(sc, rates=None, counts=None, cur=None, keep_weight=0.0, origin_weight=0.0, epoch=60.0,
                          o_w=None, softmin=1):
    """Placement with an explicit cost in seconds per second (2026-10-23). Same greedy shape as
    `affinity_greedy_placement`, but the cost a candidate node pays is

        (a) state transfer between tasks   sum_g aff[f,g] / bw * hops(k -> nearest node holding g)
      + (b) state transfer from origins    origin_weight * sum_w r_w * input_size / bw * E_origin[hops(origin -> k)]
      - (c) cold start avoided by reuse    keep_weight * cold_start[f] / epoch, if an instance of f is already on k

    (a) is the published rule, rescaled to seconds (it divides by bandwidth; the paper's epd is 0). (b) and (c) are new:
    (b) because origin->root edges carry 24-32% of the expected transfer cost and the old rule never saw them, and (c)
    because the old rule rebuilt the layout from scratch, converting 2-6x more containers than the target counts require.
    Both are in the same unit as (a), so the weights are interpretable: 1.0 trades one second of transfer for one second
    of cold start amortised over the epoch. `softmin` > 1 averages the hops to the nearest `softmin` instances of g,
    which breaks the near-ties that appear once a function sits on many nodes."""
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    mu = np.array([f.exec_time for f in sc.functions])
    cs = np.array([f.cold_start for f in sc.functions])
    bw, epd = sc.network.bw, sc.network.epd
    h = sc.network.h.astype(float)
    demand = np.zeros(F)
    aff = np.zeros((F, F))
    ocost = np.zeros((F, N))
    for w, r in zip(sc.workflows, rates):
        for t in range(w.n):
            demand[w.ft[t]] += r * mu[w.ft[t]]
        for (u, v), size in w.ss.items():
            a, b = w.ft[u], w.ft[v]
            if a != b:
                aff[a, b] += r * size
                aff[b, a] += r * size
        if origin_weight and o_w is not None:
            for t in w.roots:
                ocost[w.ft[t]] += r * (epd + w.input_size / bw) * (np.asarray(o_w, dtype=float) @ h)
    S = int(sc.ecc.sum())
    n_f = np.asarray(counts, dtype=int) if counts is not None else proportional_counts(demand, S)
    assert n_f.sum() == S and (n_f >= 1).all()
    cur = None if cur is None else np.asarray(cur, dtype=int)
    X = np.zeros((N, F), dtype=int)
    free = sc.ecc.astype(int).copy()
    placed = np.zeros((N, F), dtype=int)
    for f in np.argsort(-aff.sum(axis=1)):                   # most data-connected functions first
        base = origin_weight * ocost[f] if origin_weight else np.zeros(N)
        partners = [(g, aff[f, g] / bw) for g in range(F) if aff[f, g] > 0]
        for _ in range(int(n_f[f])):
            cost = base.copy()
            for g, wgt in partners:
                nodes_g = np.flatnonzero(placed[:, g])
                if nodes_g.size == 0:
                    continue
                d = h[:, nodes_g]
                if softmin > 1 and nodes_g.size > 1:
                    m = min(int(softmin), nodes_g.size)
                    cost += wgt * np.sort(d, axis=1)[:, :m].mean(axis=1)
                else:
                    cost += wgt * d.min(axis=1)
            if keep_weight and cur is not None:
                cost -= keep_weight * (cs[f] / float(epoch)) * (cur[:, f] > X[:, f])
            eps = 1e-6 * (1.0 + float(np.abs(cost).max()))   # tie-break: spread copies, then prefer roomy nodes
            cost = cost + eps * X[:, f] - 1e-3 * eps * free
            cost[free <= 0] = np.inf
            k = int(np.argmin(cost))
            X[k, f] += 1
            placed[k, f] += 1
            free[k] -= 1
    assert (X.sum(axis=1) == sc.ecc).all() and (X.sum(axis=0) == n_f).all()
    return X


def _placement_costs(sc, rates, origin_weight, o_w):
    """Per-function affinity weights and the origin->root cost per node, both in seconds per second.
    Returns (demand, aff/bw, ocost[F, N])."""
    N, F = sc.network.ne, len(sc.functions)
    mu = np.array([f.exec_time for f in sc.functions])
    bw, epd, h = sc.network.bw, sc.network.epd, sc.network.h.astype(float)
    demand, aff, ocost = np.zeros(F), np.zeros((F, F)), np.zeros((F, N))
    oh = (np.asarray(o_w, dtype=float) @ h) if (origin_weight and o_w is not None) else None
    for w, r in zip(sc.workflows, rates):
        for t in range(w.n):
            demand[w.ft[t]] += r * mu[w.ft[t]]
        for (u, v), size in w.ss.items():
            a, b = w.ft[u], w.ft[v]
            if a != b:
                aff[a, b] += r * size
                aff[b, a] += r * size
        if oh is not None:
            for t in w.roots:
                ocost[w.ft[t]] += r * (epd + w.input_size / bw) * oh
    return demand, aff / bw, ocost


@_uniform_only
def transport_placement(sc, rates=None, counts=None, cur=None, keep_weight=1.0, origin_weight=1.0, epoch=60.0,
                        o_w=None, iters=2):
    """Placement as a min-cost transportation problem (2026-10-23), replacing the sequential greedy of
    `affinity_greedy_placement`.

    Cost of putting one container of function f on node k, in seconds per second:
        A[k, f] = sum_g aff[f, g] / bw * hops(k -> nearest node holding g)        state transfer between tasks
                + origin_weight * sum_w r_w * input_size / bw * E_o[hops(o -> k)]  state transfer from request origins
    and a container that REUSES an instance of f already on k pays `keep_weight * cold_start[f] / epoch` less, because it
    starts no container. Minimising sum_k,f A[k, f] X[k, f] - (reuse discount) subject to row sums = ecc_k and column sums =
    `counts` is a transportation problem (the reuse discount is a concave piecewise-linear term, so it splits into a cheap
    arc of capacity cur[k, f] and a full-price arc); its LP relaxation is integral for integral supplies, so HiGHS returns an
    integral optimum directly.

    Why not the greedy: measured on live re-layouts, the greedy leaves 98% of its decisions tied between several nodes (mean
    30 of 80) and converts 2-6x more containers than the target counts require, because it fills every slot in affinity order
    and cannot see that a slot it takes is one another function needed to keep. `hops(k -> nearest g)` is evaluated against a
    reference layout (the current one on the first pass, then the previous solution), which fixes the cost matrix; `iters`
    passes let the partner positions settle."""
    from scipy.optimize import linprog
    from scipy.sparse import coo_matrix
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    demand, affw, ocost = _placement_costs(sc, rates, origin_weight, o_w)
    S = int(sc.ecc.sum())
    n_f = np.asarray(counts, dtype=int) if counts is not None else proportional_counts(demand, S)
    assert n_f.sum() == S and (n_f >= 1).all()
    h = sc.network.h.astype(float)
    cs = np.array([f.cold_start for f in sc.functions])
    ecc = sc.ecc.astype(int)
    cur = np.zeros((N, F), dtype=int) if cur is None else np.asarray(cur, dtype=int)
    disc = keep_weight * cs / float(epoch) if keep_weight else np.zeros(F)
    keep_cap = np.minimum(cur, n_f[None, :]).astype(float)                 # reuse at most what is already there

    rows, cols, vals, beq = [], [], [], []
    for k in range(N):                                                     # every slot of every node is filled (D-7)
        for f in range(F):
            for off in (0, N * F):
                rows.append(k)
                cols.append(off + k * F + f)
                vals.append(1.0)
        beq.append(float(ecc[k]))
    for f in range(F):                                                     # the counts the sizing rule asked for
        for k in range(N):
            for off in (0, N * F):
                rows.append(N + f)
                cols.append(off + k * F + f)
                vals.append(1.0)
        beq.append(float(n_f[f]))
    Aeq = coo_matrix((vals, (rows, cols)), shape=(N + F, 2 * N * F))
    b_eq = np.array(beq)
    ub = np.concatenate([keep_cap.reshape(-1), np.full(N * F, np.inf)])
    bounds = list(zip(np.zeros(2 * N * F), ub))

    ref = cur if cur.any() else None
    X = None
    for _ in range(max(1, int(iters))):
        A = np.tile(origin_weight * ocost.T if origin_weight else np.zeros((N, F)), 1)
        A = A.astype(float).copy()
        for f in range(F):
            for g in np.flatnonzero(affw[f] > 0):
                hosts = np.flatnonzero(ref[:, g]) if ref is not None else np.arange(N)
                if hosts.size:
                    A[:, f] += affw[f, g] * h[:, hosts].min(axis=1)
        c = np.concatenate([(A - disc[None, :]).reshape(-1), A.reshape(-1)])
        res = linprog(c, A_eq=Aeq, b_eq=b_eq, bounds=bounds, method="highs")
        if not res.success:                                                # fall back rather than fail a run
            return affinity_placement_v2(sc, rates=rates, counts=n_f, cur=cur, keep_weight=keep_weight,
                                         origin_weight=origin_weight, epoch=epoch, o_w=o_w)
        X = np.rint(res.x[:N * F] + res.x[N * F:]).reshape(N, F).astype(int)
        ref = X
    assert (X.sum(axis=1) == ecc).all() and (X.sum(axis=0) == n_f).all()
    return X


def _edge_phi(sc, w, floor):
    """Critical-path weight of every edge of workflow w (V5 of the 1 Nov 2026 placement experiment): 1 - slack / CP, floored.
    Slack = CP - (longest path through the edge), from mean run times only (no transfers, no queueing). Tasks are in topological
    order. A chain has zero slack everywhere, so every weight is exactly 1.0."""
    mu = [sc.functions[f].exec_time for f in w.ft]
    n = w.n
    ef = [0.0] * n
    for t in range(n):
        ef[t] = mu[t] + max((ef[u] for u in w.parents[t]), default=0.0)
    cp = max(ef)
    lp = [0.0] * n
    for t in range(n - 1, -1, -1):
        lp[t] = mu[t] + max((lp[c] for c in w.children[t]), default=0.0)
    return {(u, v): max(floor, 1.0 - (cp - (ef[u] + lp[v])) / cp) if cp > 0 else 1.0 for (u, v) in w.ss}


def _add_structure(aff, sc, w, r, struct):
    """Extra pulls between function types from the shape of workflow w (1 Nov 2026 placement experiment); `struct` keys:
    path2 = gamma: a -> b -> c adds gamma * r * min(s_ab, s_bc) between a and c (two-hop partners);
    join  = gamma: two parents a, b of one task add gamma * r * min(s_a, s_b) between a and b (join cohesion);
    fork  = gamma: two children b, c of one task add gamma * r * min(s_b, s_c) between b and c (fork cohesion).
    Every pull is symmetric and only between different function types, like the direct-edge term."""
    def put(x, y, wt):
        if x != y and wt > 0:
            aff[x, y] += wt
            aff[y, x] += wt
    g2, gj, gf = struct.get("path2", 0.0), struct.get("join", 0.0), struct.get("fork", 0.0)
    for v in range(w.n):
        pa, ch = w.parents[v], w.children[v]
        if g2:
            for u in pa:
                for x in ch:
                    put(w.ft[u], w.ft[x], g2 * r * min(w.ss[(u, v)], w.ss[(v, x)]))
        if gj and len(pa) > 1:
            for i, u1 in enumerate(pa):
                for u2 in pa[i + 1:]:
                    put(w.ft[u1], w.ft[u2], gj * r * min(w.ss[(u1, v)], w.ss[(u2, v)]))
        if gf and len(ch) > 1:
            for i, c1 in enumerate(ch):
                for c2 in ch[i + 1:]:
                    put(w.ft[c1], w.ft[c2], gf * r * min(w.ss[(v, c1)], w.ss[(v, c2)]))


def function_state_size(sc, rates=None):
    """Rate-weighted mean size (MB) of the states each function sends or receives, request input included for roots (V1 of the
    1 Nov 2026 placement experiment). Functions that touch no state fall back to the cluster-wide mean."""
    F = len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    num, den = np.zeros(F), np.zeros(F)
    for w, r in zip(sc.workflows, rates):
        for (u, v), s in w.ss.items():
            for t in (u, v):
                num[w.ft[t]] += r * s
                den[w.ft[t]] += r
        for t in w.roots:
            num[w.ft[t]] += r * w.input_size
            den[w.ft[t]] += r
    ss = [s for w in sc.workflows for s in w.ss.values()]
    mean = float(np.mean(ss)) if ss else 30.0
    return np.where(den > 0, num / np.maximum(den, 1e-12), mean)


def demand_points(sc, rates, cur, o_w=None, origin_weight=1.0, affinity=True, struct=None):
    """Per function, the weighted demand points its containers have to be close to, in MB/s of state that must travel.

    For function f: every node holding a workflow partner g, carrying aff[f, g] of state per second (spread over g's hosts),
    plus -- for a root task -- the request origins, carrying the workflow's input volume per second. This turns placement into
    a weighted k-median: f's containers are facilities, and what a layout costs is sum over demand points of
    weight x hops(demand point -> NEAREST container of f). Partner positions are read from the reference layout `cur`.
    `affinity=False` (diagnostic, 2026-10-25): drop the workflow-partner term, keep only the origin term -- placement no
    longer pulls a function toward its producers/consumers, only toward where requests start. Used to test whether the
    locality term matters for P99 as data size grows (data-oblivious placement that still respects capacity).
    `struct` (1 Nov 2026 placement experiment, default None = the frozen controller, bit-identical): dict of workflow-shape
    additions. Keys path2 / join / fork = gamma (see `_add_structure`), cp = floor (multiply each direct edge by its critical-path
    weight, see `_edge_phi`). They only change the function-to-function pulls, never the origin term.
    Returns dem[F, N] in MB/s."""
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    cur = np.asarray(cur, dtype=int)
    aff = np.zeros((F, F))
    dem = np.zeros((F, N))
    cp_floor = None if not struct else struct.get("cp")
    for w, r in zip(sc.workflows, rates):
        if affinity:
            phi = _edge_phi(sc, w, cp_floor) if cp_floor is not None else None
            for (u, v), size in w.ss.items():
                a, b = w.ft[u], w.ft[v]
                if a != b:
                    wt = r * size if phi is None else r * size * phi[(u, v)]
                    aff[a, b] += wt
                    aff[b, a] += wt
            if struct:
                _add_structure(aff, sc, w, r, struct)
        if origin_weight and o_w is not None:
            for t in w.roots:
                dem[w.ft[t]] += origin_weight * r * w.input_size * np.asarray(o_w, dtype=float)
    for f in range(F):
        for g in np.flatnonzero(aff[f] > 0):
            hosts = np.flatnonzero(cur[:, g])
            if hosts.size:
                dem[f, hosts] += aff[f, g] / hosts.size
    return dem


def _cover_gain(dem_f, h, cur_min):
    """Reduction in sum_d dem_f[d] * nearest-hop(d) if a container of f were added to each node (vectorised over nodes)."""
    return (dem_f[:, None] * np.maximum(0.0, cur_min[:, None] - h)).sum(axis=0)


def _place_incremental(cur, n_f, fw, ecc, dem, busy, mu, t_hop_f, W, B, fill_leftover):
    """The greedy of `queue_aware_placement` (transfer term, weighted containers) with the same objective and the same choice at every step, up to
    floating-point ties (PL-4, 8 Nov 2026). Where the original spends its time, and what replaces it:
      - S_d = sum_n c_n W_dn and T_d = sum_n c_n B_dn are kept and updated in O(D) after each placement, instead of the dense O(K N D) product;
      - a function is priced only at the hosts where one of its containers fits (K_f), not at every host with any free space. Most hosts hold a fragment too
        small for the container, and hosts only lose room while containers are being added;
      - each function's best (gain, host) is cached: after a placement only the placed function and those whose best host was that one are looked at again;
      - the leftover-fill stage shares all of this (the original re-priced all F functions after every placement).
    Lazy evaluation is deliberately not used: the gains are not diminishing here (they are mostly negative and rise towards zero as a function gains containers),
    so a stale gain is not an upper bound. W and B are symmetric, so their rows serve as the columns the original read."""
    N, F = W.shape[0], fw.size
    pre, sums = {}, {}

    def prep(f):
        q = pre.get(f)
        if q is None:
            w = dem[f] if dem[f].sum() > 0 else np.ones(N)
            r = (busy[f] / mu[f]) * w / w.sum()
            active = np.flatnonzero(r > 0)
            q = pre[f] = (r, W, B) if active.size >= 0.7 * N else (r[active], W[:, active], B[:, active])     # zero-weight points add nothing to a sum
        return q

    def bump(f, k, sign):
        s = sums.get(f)
        if s is not None:
            _, Wh, Bh = prep(f)
            s[0] += sign * Wh[k]
            s[1] += sign * Bh[k]

    def price(f, c, idx, sign):
        ra, Wh, Bh = prep(f)
        if f not in sums:
            sums[f] = [c @ Wh, c @ Bh]
        S, T = sums[f]
        new = ((T[None, :] + sign * Bh[idx]) / np.maximum(S[None, :] + sign * Wh[idx], 1e-12) * ra[None, :]).sum(axis=1) * t_hop_f[f]
        return new, float((T / np.maximum(S, 1e-12) * ra).sum()) * t_hop_f[f]

    X = cur.copy()
    for f in np.flatnonzero(cur.sum(axis=0) > n_f):                     # shrink: give up the container whose loss is smallest
        f = int(f)
        c = X[:, f].astype(float)
        for _ in range(int(c.sum() - n_f[f])):
            if c.sum() <= 1:
                break
            hosts = np.flatnonzero(c > 0)
            k = int(hosts[int(np.argmin(price(f, c, hosts, -1.0)[0]))])
            X[k, f] -= 1
            c[k] -= 1.0
            bump(f, k, -1.0)
    free = ecc - X @ fw
    need = n_f - X.sum(axis=0)
    gv, gk = {}, {}
    bestg, bestk = np.full(F, -np.inf), np.zeros(F, dtype=int)

    def reprice(f):
        idx = np.flatnonzero(free >= fw[f] - 1e-9)
        gk[f] = idx
        if idx.size == 0:
            gv[f] = np.zeros(0)
            return
        new, base = price(f, X[:, f].astype(float), idx, 1.0)
        gv[f] = (base - new) if X[:, f].sum() > 0 else -new

    def refresh(f):
        bestg[f] = -np.inf
        if need[f] > 0:
            idx, g = gk[f], gv[f]
            ok = free[idx] >= fw[f] - 1e-9
            if ok.any():
                j = int(np.argmax(np.where(ok, g, -np.inf)))
                bestg[f], bestk[f] = g[j], idx[j]

    def place(f, k):
        X[k, f] += 1
        free[k] -= fw[f]
        need[f] -= 1
        bump(f, k, 1.0)

    for f in np.flatnonzero(need > 0):
        reprice(int(f))
        refresh(int(f))
    while need.sum() > 0:
        bf = int(np.argmax(bestg))
        if bestg[bf] == -np.inf:                                        # nothing fits anywhere (fragmentation), as in the original
            f0 = int(np.flatnonzero(need > 0)[np.argmax(need[need > 0])])
            if X[:, f0].sum() > 0:
                need[f0] = 0
                refresh(f0)
                continue
            donors = [(fw[g], k, g) for k in range(N) for g in np.flatnonzero(X[k]) if X[:, g].sum() > 1 and free[k] + fw[g] >= fw[f0] - 1e-9]
            if not donors:
                raise ValueError("no feasible layout: a function with no instance fits nowhere")
            _, k, g = min(donors)
            X[k, g] -= 1
            free[k] += fw[g]
            bump(int(g), k, -1.0)
            place(f0, k)
            for f in np.flatnonzero(need > 0):                          # a host gained room: the feasible sets are out of date
                reprice(int(f))
                refresh(int(f))
            refresh(f0)
            continue
        bk = int(bestk[bf])
        place(bf, bk)
        if need[bf] > 0:
            reprice(bf)
        refresh(bf)
        for f in np.flatnonzero((bestk == bk) & (bestg > -np.inf)):
            refresh(int(f))
    if fill_leftover:                                                   # counts cannot tile every node exactly: keep adding the best-gain container that fits
        need[:] = 1
        for f in range(F):
            reprice(f)
            refresh(f)
        while True:
            bf = int(np.argmax(bestg))
            if bestg[bf] == -np.inf:
                break
            bk = int(bestk[bf])
            place(bf, bk)
            need[bf] = 1
            reprice(bf)
            refresh(bf)
            for f in np.flatnonzero((bestk == bk) & (bestg > -np.inf)):
                refresh(int(f))
    assert (X @ fw <= ecc + 1e-9).all() and (X.sum(axis=0) >= 1).all()
    return X


class _HopFactor:
    """Exact factorisation of the hop matrix for fast pricing (9 Nov 2026): h[u, x] = c_u + H[class u, class x] + c_x for all pairs except a listed set, which is corrected.
    Read off the matrix alone, so it holds on any network; how much it saves depends on how compressible the network is. Pricing one function at K hosts over D demand points
    costs about D*M + Q*C + exceptions instead of K*D (M = hop levels per offset, C = classes, Q = distinct (class, offset) pairs among the candidates)."""
    KAPPA, BM = 1.0, 4000.0                                             # direct pricing below KAPPA x the estimated cost; the far field as a dense product above BM entries

    def __init__(self, h, tau=1.0):
        h = np.asarray(h, dtype=np.intp)
        N = h.shape[0]
        order = np.argsort(-(h == 1).sum(axis=1), kind="stable")
        best = None
        for m in sorted({max(2, N // 32), max(2, N // 16), max(2, N // 8), max(2, N // 4)}):    # landmarks: the best-connected nodes
            f = self._factor(h, order[:m])
            cost = f["C"] ** 2 + f["nk"].size
            if best is None or cost < best[0]:
                best = (cost, f)
        self.__dict__.update(best[1])
        cm, Hx = int(self.c.max()), int(self.H.max())
        self.N, self.h, self.cm, self.M = N, h, cm, cm + Hx + 1
        Lv = max(cm + self.M, int(h.max()) + 1, int(self.fl.max(initial=0)) + 1)
        lv = np.arange(Lv, dtype=float)
        self.wl, self.bl = np.exp(-lv / float(tau)), np.exp(-lv / float(tau)) * lv
        off = np.arange(cm + 1)[:, None] + np.arange(self.M)[None, :]
        self.wc, self.bc, self.WH, self.BH = self.wl[off], self.bl[off], self.wl[self.H], self.bl[self.H]
        self.Vs = [int(v) for v in np.unique(self.H)]
        self.MV = [(self.H == v).astype(float) for v in self.Vs]
        self.mark, self.remap = np.zeros((cm + 1) * self.C, dtype=bool), np.zeros((cm + 1) * self.C, dtype=np.intp)

    @staticmethod
    def _factor(h, L):
        c = h[:, L].min(axis=1)
        _, cls = np.unique(h[:, L] - c[:, None], axis=0, return_inverse=True)
        cls = np.asarray(cls).ravel()
        C = int(cls.max()) + 1
        res = h - c[:, None] - c[None, :]
        lo, V = int(res.min()), int(res.max() - res.min()) + 1
        cnt = np.bincount(((cls[:, None] * C + cls[None, :]) * V + (res - lo)).ravel(), minlength=C * C * V).reshape(C, C, V)
        H = np.maximum(cnt.argmax(axis=2) + lo, 0)
        fl = c[:, None] + H[cls[:, None], cls[None, :]] + c[None, :]
        nk, nd = np.nonzero(h != fl)
        return dict(c=c, cls=cls, C=C, H=H, nk=nk, nd=nd, fl=fl[nk, nd], hl=h[nk, nd])

    def info(self, act, ra):
        """Per-function tables: demand points grouped by class."""
        cl = self.cls[act]
        perm = np.argsort(cl, kind="stable")
        cp = cl[perm]
        starts = np.flatnonzero(np.r_[True, cp[1:] != cp[:-1]]) if cp.size else np.zeros(0, dtype=np.intp)
        cq, cd = cp[starts], self.c[act][perm]
        pos = np.full(self.N, -1)
        pos[act] = np.arange(act.size)
        keep = pos[self.nd] >= 0
        return dict(perm=perm, starts=starts, cq=cq, cd=cd, WL=self.wc[cd], BL=self.bc[cd], ra=ra[perm], Hc=self.H[:, cq], WHc=self.WH[:, cq], BHc=self.BH[:, cq], Cp=cq.size, D=act.size,
                    nk=self.nk[keep], j=pos[self.nd[keep]], hl=self.hl[keep], fl=self.fl[keep], ex=int(keep.sum()))

    def first_sums(self, c, act, I, W, B):
        """S_d, T_d from the factorisation."""
        h_ = np.flatnonzero(c)
        if h_.size * I["D"] <= self.KAPPA * (self.C * I["Cp"] + I["D"] + I["ex"]):
            return c[h_] @ W[h_][:, act], c[h_] @ B[h_][:, act]
        cn, cls = self.c[h_], self.cls[h_]
        y = c[h_] * self.wl[cn]
        Y, Z = np.bincount(cls, weights=y, minlength=self.C), np.bincount(cls, weights=y * cn, minlength=self.C)
        Ph, Ps = Y @ I["WHc"], Z @ I["WHc"] + Y @ I["BHc"]
        n = np.diff(np.r_[I["starts"], I["D"]])
        Phd, Psd, wd = np.repeat(Ph, n), np.repeat(Ps, n), self.wl[I["cd"]]
        S, T = np.empty(I["D"]), np.empty(I["D"])
        S[I["perm"]], T[I["perm"]] = wd * Phd, wd * (Psd + I["cd"] * Phd)
        m = c[I["nk"]] > 0
        if m.any():
            cc = c[I["nk"][m]]
            S += np.bincount(I["j"][m], weights=cc * (self.wl[I["hl"][m]] - self.wl[I["fl"][m]]), minlength=I["D"])
            T += np.bincount(I["j"][m], weights=cc * (self.bl[I["hl"][m]] - self.bl[I["fl"][m]]), minlength=I["D"])
        return S, T

    def price(self, S, T, ra, act, I, idx, sign, W, B):
        """sum_d r_d (T_d +- B_kd) / (S_d +- W_kd) for every candidate k."""
        Kn, D = idx.size, I["D"]
        if Kn * D <= self.KAPPA * (D * self.M + Kn * I["Cp"] + I["ex"]):
            ix = np.ix_(idx, act)
            return ((T[None, :] + sign * B[ix]) / np.maximum(S[None, :] + sign * W[ix], 1e-12) * ra[None, :]).sum(axis=1)
        g = (T[I["perm"]][:, None] + sign * I["BL"]) / np.maximum(S[I["perm"]][:, None] + sign * I["WL"], 1e-12) * I["ra"][:, None]
        A = np.add.reduceat(g, I["starts"], axis=0)
        w = self.cm + 1
        code = self.cls[idx] * w + self.c[idx]
        self.mark[code] = True
        u = np.flatnonzero(self.mark)
        self.mark[u] = False
        self.remap[u] = np.arange(u.size)
        if u.size * I["Cp"] >= self.BM:
            up, ux = u // w, u % w
            pu = up[np.r_[True, up[1:] != up[:-1]]]
            xs = np.flatnonzero(np.bincount(ux, minlength=w))
            Af = np.zeros((self.C, self.M))
            Af[I["cq"]] = A
            Fm = np.zeros((pu.size, xs.size))
            for mv, v in zip(self.MV, self.Vs):
                Fm += mv[pu] @ Af[:, xs + v]
            far = Fm[np.searchsorted(pu, up), np.searchsorted(xs, ux)]
        else:
            far = A[np.arange(I["Cp"])[None, :], (u % w)[:, None] + I["Hc"][u // w]].sum(axis=1)
        new = far[self.remap[code]]
        if I["ex"]:
            cm = np.zeros(self.N, dtype=bool)
            cm[idx] = True
            m = cm[I["nk"]]
            if m.any():
                nk, j, hl, fl = I["nk"][m], I["j"][m], I["hl"][m], I["fl"][m]
                v = ((T[j] + sign * self.bl[hl]) / np.maximum(S[j] + sign * self.wl[hl], 1e-12) - (T[j] + sign * self.bl[fl]) / np.maximum(S[j] + sign * self.wl[fl], 1e-12)) * ra[j]
                new = new + np.bincount(nk, weights=v, minlength=self.N)[idx]
        return new


def _place_shortfall(cur, n_f, fw, ecc, dem, busy, mu, t_hop_f, W, B, fill_leftover, h, fac=None, passes=0, rmin=2, actions=None):
    """Shortfall-first fill (PL-5, 9 Nov 2026): the same host score as PL-4, but the next container goes to the function furthest below its target (missing / target; ties to the larger
    container) instead of the best gain across all functions, and leftover space follows the same rule. PL-4's order left the unmet capacity on a few functions.
    passes = 0: one container per pricing (PL-5). passes = R (PL-5p): R passes over the functions, each priced once per pass and placing missing / (passes left) containers
    at the best hosts at least rmin hops apart; decisions inside a batch do not see each other. `fac` (_HopFactor) only changes how prices are computed."""
    N, F = W.shape[0], fw.size
    pre, sums = {}, {}

    def prep(f):
        q = pre.get(f)
        if q is None:
            w = dem[f] if dem[f].sum() > 0 else np.ones(N)
            r = (busy[f] / mu[f]) * w / w.sum()
            a = np.flatnonzero(r > 0)
            q = pre[f] = (r[a], a, fac.info(a, r[a]) if fac is not None else None)
        return q

    def get(f, c):
        s = sums.get(f)
        if s is None:
            _, a, I = prep(f)
            if fac is not None:
                s = list(fac.first_sums(c, a, I, W, B))
            else:
                h_ = np.flatnonzero(c)
                s = [c[h_] @ W[h_][:, a], c[h_] @ B[h_][:, a]]
            sums[f] = s
        return s

    def bump(f, k, sign):
        s = sums.get(f)
        if s is not None:
            a = pre[f][1]
            s[0] += sign * W[k, a]
            s[1] += sign * B[k, a]

    def price(f, c, idx, sign):
        ra, a, I = prep(f)
        S, T = get(f, c)
        if fac is not None:
            new = fac.price(S, T, ra, a, I, idx, sign, W, B) * t_hop_f[f]
        else:
            ix = np.ix_(idx, a)
            new = ((T[None, :] + sign * B[ix]) / np.maximum(S[None, :] + sign * W[ix], 1e-12) * ra[None, :]).sum(axis=1) * t_hop_f[f]
        return new, float((T / np.maximum(S, 1e-12) * ra).sum()) * t_hop_f[f]

    def pick(g, idx, q, rm):
        out = []
        for j in np.argsort(-g, kind="stable"):
            k = int(idx[j])
            if rm and out and h[k, out].min() < rm:
                continue
            out.append(k)
            if len(out) >= q:
                break
        return out

    X = cur.copy()
    for f in np.flatnonzero(cur.sum(axis=0) > n_f):                     # shrink: smallest loss first
        f = int(f)
        c = X[:, f].astype(float)
        left = int(c.sum() - n_f[f])
        pl = passes if passes else left
        while left > 0 and c.sum() > 1:
            hosts = np.flatnonzero(c > 0)
            q = min(int(np.ceil(left / max(pl, 1))) if passes else 1, int(c.sum()) - 1, left)
            new, _ = price(f, c, hosts, -1.0)
            for k in pick(-new, hosts, q, rmin if passes else 0):
                X[k, f] -= 1
                if actions is not None:
                    actions.append((-1, f, k))
                c[k] -= 1.0
                bump(f, k, -1.0)
                left -= 1
            pl = max(pl - 1, 1)
    free = ecc - X @ fw
    need = n_f - X.sum(axis=0)
    stuck = np.zeros(F, dtype=bool)

    def place(f, k):
        X[k, f] += 1
        if actions is not None:
            actions.append((1, f, k))
        free[k] -= fw[f]
        need[f] -= 1
        bump(f, k, 1.0)

    def step(f, q, rm):
        if need[f] <= 0 or stuck[f]:
            return 0
        idx = np.flatnonzero(free >= fw[f] - 1e-9)
        if idx.size == 0:
            if X[:, f].sum() > 0:
                stuck[f] = True
                return 0
            donors = [(fw[g], k, g) for k in range(N) for g in np.flatnonzero(X[k]) if X[:, g].sum() > 1 and free[k] + fw[g] >= fw[f] - 1e-9]
            if not donors:
                raise ValueError("no feasible layout: a function with no instance fits nowhere")
            _, k, g = min(donors)
            X[k, g] -= 1
            if actions is not None:
                actions.append((-1, int(g), int(k)))
            free[k] += fw[g]
            bump(int(g), k, -1.0)
            place(f, k)
            return 1
        have = X[:, f].sum() > 0
        new, base = price(f, X[:, f].astype(float), idx, 1.0)
        hs = pick((base - new) if have else -new, idx, q, rm)
        for k in hs:
            place(f, k)
        return len(hs)

    def order_now():
        return np.lexsort((-fw, -np.where(n_f > 0, need / np.maximum(n_f, 1), 0.0)))

    if passes == 0:
        while True:
            act = (need > 0) & ~stuck
            if not act.any():
                break
            step(int(np.lexsort((-np.where(act, fw, -1.0), -np.where(act, need / np.maximum(n_f, 1), -1.0)))[0]), 1, 0)
    else:
        for r in range(passes, 0, -1):
            for f in order_now():
                if need[f] > 0:
                    step(int(f), int(np.ceil(need[f] / r)), rmin)
        while ((need > 0) & ~stuck).any():                              # what the spacing rule left over
            got = 0
            for f in order_now():
                if need[f] > 0 and not stuck[f]:
                    got += step(int(f), int(need[f]), 0)
            if got == 0:
                stuck[need > 0] = True
    if fill_leftover:                                                   # what is left goes to whoever is furthest below target and still fits
        while True:
            ok = fw <= free.max() + 1e-9
            if not ok.any():
                break
            ratio = (n_f - X.sum(axis=0)) / np.maximum(n_f, 1)
            f = int(np.lexsort((-np.where(ok, fw, -1.0), -np.where(ok, ratio, -np.inf)))[0])
            idx = np.flatnonzero(free >= fw[f] - 1e-9)
            new, base = price(f, X[:, f].astype(float), idx, 1.0)
            need[f] = 1
            place(f, int(idx[int(np.argmax(base - new))]))
    assert (X @ fw <= ecc + 1e-9).all() and (X.sum(axis=0) >= 1).all()
    return X


def queue_aware_placement(sc, rates=None, counts=None, cur=None, o_w=None, origin_weight=1.0, busy=None, tau=1.0,
                          queue_term=True, util_clip=0.97, affinity=True, struct=None, size_aware=False, fill_leftover=True, fast_cost=False, lazy=False, thin=0, incr=False,
                          fill=None, fill_passes=0, actions=None):
    """Capacity- and queue-aware incremental placement (2026-10-23): the k-median of `kmedian_placement` with a cost that
    knows containers have finite capacity.

    Why: k-median counts only the distance to the NEAREST container, so a function's demand is assumed to be served for free
    wherever it is closest. Measured in the simulator that objective does not predict P99 -- the binding constraint is queued
    state and dispatch flexibility, and a layout that is better on distance alone was 22.5% worse until the request moves were
    unlimited. This version prices both.

    Model for one function f with container counts c[n] on nodes n, demand points d (the same ones `demand_points` builds) and
    request rate r_d of f arriving at each (r_d = busy_f / mu_f, split by the demand-point weights):
      routing   a request at d goes to node n with probability p_dn = c_n exp(-hops_dn / tau) / sum_m c_m exp(-hops_dm / tau)
                (a smooth stand-in for the dispatcher: nearer and bigger nodes attract more, nothing is ever 'free')
      transfer  sum_d r_d sum_n p_dn hops_dn t_hop            seconds of state transfer per second
      queueing  sum_n lam_n mu_f u_n / (1 - u_n),  u_n = lam_n mu_f / c_n   M/M/1 per container, seconds of waiting per second
    (with p proportional to c_n the utilisation is the same on every container of a node, and independent of c_n).
    The layout cost is transfer + queueing, in seconds per second, for every function, so gains are comparable across
    functions. Growth picks the (function, node) pair with the largest cost reduction; shrinking removes the container whose
    loss is smallest; containers that need not move stay where they are (the incremental construction of the k-median).
    `queue_term=False` keeps the soft routing but drops the waiting term (ablation: isolates what the queue model adds).
    `struct` (workflow-shape additions to the demand points, see `demand_points`) and `size_aware` (seconds per hop from each
    function's own state sizes instead of the cluster-wide mean) are the 1 Nov 2026 placement-experiment options; both default
    off, which reproduces the frozen controller bit for bit."""
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    mu = np.array([f.exec_time for f in sc.functions])
    h = sc.network.h.astype(float)
    ecc = sc.ecc.astype(int)
    S = int(ecc.sum())
    fw = np.asarray(sc.fw, dtype=float)
    hetero = not np.allclose(fw, 1.0)                     # container sizes differ (2026-11-02): capacity is a weighted knapsack
    if counts is None:
        dm = np.zeros(F)
        for w, r in zip(sc.workflows, rates):
            for t in range(w.n):
                dm[w.ft[t]] += r * mu[w.ft[t]]
        counts = proportional_counts(dm, S, fw=fw if hetero else None)
    n_f = np.asarray(counts, dtype=int)
    assert (float(n_f @ fw) <= S + 1e-9 if hetero else n_f.sum() <= S) and (n_f >= 1).all()
    cur = np.zeros((N, F), dtype=int) if cur is None else np.asarray(cur, dtype=int)
    ref = cur if cur.any() else np.ones((N, F), dtype=int)
    dem = demand_points(sc, rates, ref, o_w=o_w, origin_weight=origin_weight, affinity=affinity, struct=struct)
    busy = (0.8 * n_f.astype(float)) if busy is None else np.asarray(busy, dtype=float)
    ss = [s for w in sc.workflows for s in w.ss.values()]
    t_hop = sc.network.epd + (float(np.mean(ss)) if ss else 30.0) / sc.network.bw       # seconds per hop for a typical state
    if size_aware:                                                                       # V1: each function's own state sizes
        t_hop_f = sc.network.epd + function_state_size(sc, rates) / sc.network.bw
    else:
        t_hop_f = np.full(F, t_hop)
    W = np.exp(-h / float(tau))                                                         # [N, N] attraction between nodes
    B = W * h
    if incr and hetero and not queue_term and not lazy and not thin:                    # PL-4: same greedy and objective, see _place_incremental
        assert np.array_equal(h, h.T)
        if fill == "shortfall":                                         # PL-5 / PL-5p: different decisions from PL-4, see _place_shortfall
            fac = None
            if N >= 400:                                                # the factorised pricing is slower than direct pricing on small networks
                fac = getattr(sc.network, "_hop_factor", None)
                if fac is None or fac.N != N:
                    fac = sc.network._hop_factor = _HopFactor(h, tau)
            return _place_shortfall(cur, n_f, fw, ecc, dem, busy, mu, t_hop_f, W, B, fill_leftover, h.astype(np.intp), fac=fac, passes=int(fill_passes), actions=actions)
        if actions is None:
            return _place_incremental(cur, n_f, fw, ecc, dem, busy, mu, t_hop_f, W, B, fill_leftover)
    if actions is not None:
        raise ValueError("Placement recording requires weighted PL-5")

    def share(f):
        """r_d for function f: requests per second arriving at each node (zeros where nothing pulls f)."""
        w = dem[f].copy()
        if w.sum() <= 0:
            w = np.ones(N)                                                              # no partner, no root: uniform demand
        return (busy[f] / mu[f]) * w / w.sum()

    def costs(f, c, delta):
        """Cost of f's layout c + delta[k] for every candidate k (delta: [K, N] one-hot additions/removals). Returns [K]."""
        r = share(f)
        active = np.flatnonzero(r > 0)
        ra, Wa, Ba = r[active], W[active], B[active]                                    # [D], [D, N], [D, N]
        cc = c[None, :] + delta                                                         # [K, N]
        Sd = cc @ Wa.T                                                                  # [K, D] sum_n c'_n W_dn
        Sd = np.maximum(Sd, 1e-12)
        transfer = ((cc @ Ba.T) / Sd * ra[None, :]).sum(axis=1) * t_hop_f[f]            # [K]
        if not queue_term:
            return transfer
        T = (1.0 / Sd) * ra[None, :] @ Wa                                               # [K, N] sum_d r_d W_dn / S'_d
        u = mu[f] * T                                                                   # utilisation per container, [K, N]
        lam = cc * T                                                                    # requests per second to node n
        uc = np.minimum(u, util_clip)
        wait = mu[f] * uc / (1.0 - uc) + 100.0 * mu[f] * np.maximum(0.0, u - util_clip)  # M/M/1 wait, steep beyond the clip
        return transfer + (lam * wait).sum(axis=1)

    pre = {}

    def prep(f):
        q = pre.get(f)
        if q is None:
            r = share(f)
            active = np.flatnonzero(r > 0)
            ra = r[active]
            if thin and active.size > thin:                             # second approximation (7 Nov 2026): the `thin` heaviest demand points only, same total pull
                top = np.sort(np.argpartition(-ra, thin - 1)[:thin])
                ra, active = ra[top] * (ra.sum() / ra[top].sum()), active[top]
            q = pre[f] = (ra, W[active], B[active])
        return q

    def cost_now(f, Sb, Tb):
        return float((Tb / np.maximum(Sb, 1e-12) * prep(f)[0]).sum() * t_hop_f[f])

    def cost_one(f, Sb, Tb, k, sign):
        ra, Wa, Ba = prep(f)
        return float(((Tb + sign * Ba[:, k]) / np.maximum(Sb + sign * Wa[:, k], 1e-12) * ra).sum() * t_hop_f[f])

    # lazy (7 Nov 2026): keep each candidate's last gain and re-price only the candidate about to be accepted, O(D) instead of O(K D) per container.
    # Exact only if a candidate's gain never rises when another container of the function is placed; not guaranteed here, so decisions may differ.
    lazy_on = lazy and fast_cost and not queue_term and hetero

    def score(f, c, idx=None, sign=0.0):
        """Cost of f's layout c with one container added (sign +1) or removed (-1) at each node in idx; idx None = the layout c itself.
        fast_cost (7 Nov 2026, transfer term only): a one-container change shifts each demand point's two sums by one known term, so every
        candidate is priced from a shared base in O(K D) after one O(N D) base, instead of one dense O(K N D) product; the formula is the same."""
        if not (fast_cost and not queue_term):
            if idx is None:
                return costs(f, c, np.zeros((1, N)))
            delta = np.zeros((len(idx), N))
            delta[np.arange(len(idx)), idx] = sign
            return costs(f, c, delta)
        ra, Wa, Ba = prep(f)
        Sb, Tb = Wa @ c, Ba @ c                                         # [D]
        if idx is None:
            return np.array([(Tb / np.maximum(Sb, 1e-12) * ra).sum() * t_hop_f[f]])
        Sd = np.maximum(Sb[None, :] + sign * Wa[:, idx].T, 1e-12)       # [K, D]
        Td = Tb[None, :] + sign * Ba[:, idx].T
        return (Td / Sd * ra[None, :]).sum(axis=1) * t_hop_f[f]

    X = cur.copy()
    for f in np.flatnonzero(cur.sum(axis=0) > n_f):                 # shrink: give up the container whose loss is smallest
        for _ in range(int(X[:, f].sum() - n_f[f])):
            hosts = np.flatnonzero(X[:, f] > 0)
            if X[:, f].sum() <= 1:
                break
            if lazy_on:
                break
            cost = score(f, X[:, f].astype(float), hosts, -1.0)
            X[hosts[int(np.argmin(cost))], f] -= 1
        if lazy_on and X[:, f].sum() > n_f[f]:
            c = X[:, f].astype(float)
            ra, Wa, Ba = prep(f)
            Sb, Tb = Wa @ c, Ba @ c
            hosts = np.flatnonzero(c > 0)
            loss, stamp, ver = np.full(N, np.inf), np.full(N, -1), 0
            loss[hosts] = score(f, c, hosts, -1.0) - cost_now(f, Sb, Tb)
            stamp[hosts] = 0
            for _ in range(int(c.sum() - n_f[f])):
                if c.sum() <= 1:
                    break
                base = cost_now(f, Sb, Tb)
                while True:
                    k = int(np.argmin(loss))
                    if stamp[k] == ver:
                        break
                    loss[k], stamp[k] = cost_one(f, Sb, Tb, k, -1.0) - base, ver
                X[k, f] -= 1
                c[k] -= 1.0
                Sb, Tb = Sb - Wa[:, k], Tb - Ba[:, k]
                ver += 1
                if c[k] <= 0:
                    loss[k] = np.inf
    free = (ecc - X @ fw) if hetero else ecc - X.sum(axis=1)
    need = n_f - X.sum(axis=0)
    assert (free >= -1e-9).all() and (hetero or need.sum() <= free.sum())

    gains, dirty = {}, set(np.flatnonzero(need > 0).tolist())
    if lazy_on:
        lg, lstamp, lver, lsum = {}, {}, {}, {}

        def full(f):
            c = X[:, f].astype(float)
            ra, Wa, Ba = prep(f)
            lsum[f] = (Wa @ c, Ba @ c)
            avail = np.flatnonzero(free > 1e-9)
            g = np.full(N, -np.inf)
            new = score(f, c, avail, 1.0)
            g[avail] = (cost_now(f, *lsum[f]) - new) if c.sum() > 0 else -new
            lg[f], lver[f], lstamp[f] = g, 0, np.zeros(N, dtype=int)

        for f in np.flatnonzero(need > 0):
            full(int(f))
        bestg, bestk = np.full(F, -np.inf), np.zeros(F, dtype=int)

        def refresh(f):                                                  # best feasible candidate of f; only changes at a re-pricing, or when its best node loses room
            if need[f] <= 0:
                bestg[f] = -np.inf
                return
            v = lg[f].copy()
            v[free < fw[f] - 1e-9] = -np.inf
            j = int(np.argmax(v))
            bestg[f], bestk[f] = v[j], j

        for f in np.flatnonzero(need > 0):
            refresh(int(f))
        while need.sum() > 0:
            bf = int(np.argmax(bestg))                                   # the first function holding the largest gain, as the scan it replaces
            room_up = False
            if bestg[bf] == -np.inf:                                     # as in the exact loop below: nothing fits anywhere
                f0 = int(np.flatnonzero(need > 0)[np.argmax(need[need > 0])])
                if X[:, f0].sum() > 0:
                    need[f0] = 0
                    refresh(f0)
                    continue
                donors = [(fw[g], k, g) for k in range(N) for g in np.flatnonzero(X[k]) if X[:, g].sum() > 1 and free[k] + fw[g] >= fw[f0] - 1e-9]
                if not donors:
                    raise ValueError("no feasible layout: a function with no instance fits nowhere")
                _, k, g = min(donors)
                X[k, g] -= 1
                free[k] += fw[g]
                if int(g) in lg:
                    full(int(g))
                bf, bk, room_up = f0, k, True
            else:
                bk = int(bestk[bf])
                if lstamp[bf][bk] != lver[bf]:                           # stale: re-price this one candidate, then choose again
                    Sb, Tb = lsum[bf]
                    new = cost_one(bf, Sb, Tb, bk, 1.0)
                    lg[bf][bk] = (cost_now(bf, Sb, Tb) - new) if X[:, bf].sum() > 0 else -new
                    lstamp[bf][bk] = lver[bf]
                    refresh(bf)
                    continue
            X[bk, bf] += 1
            free[bk] -= fw[bf]
            need[bf] -= 1
            _, Wa, Ba = prep(bf)
            lsum[bf] = (lsum[bf][0] + Wa[:, bk], lsum[bf][1] + Ba[:, bk])
            lver[bf] += 1
            if room_up:
                for f in np.flatnonzero(need > 0):
                    refresh(int(f))
            else:
                refresh(bf)
                for f in np.flatnonzero((bestk == bk) & (bestg > -np.inf)):
                    refresh(int(f))
    while need.sum() > 0:
        avail = np.flatnonzero(free > 1e-9) if hetero else np.flatnonzero(free > 0)
        for f in list(dirty):
            c = X[:, f].astype(float)
            base = score(f, c)[0] if c.sum() > 0 else None
            new = score(f, c, avail, 1.0)
            g = np.full(N, -np.inf)
            g[avail] = (base - new) if base is not None else -new
            gains[f] = g
        dirty.clear()
        best, bf, bk = -np.inf, None, None
        for f in np.flatnonzero(need > 0):
            g = gains[int(f)].copy()
            g[(free < fw[int(f)] - 1e-9) if hetero else (free <= 0)] = -np.inf   # a container of f must FIT, not just find a free slot
            k = int(np.argmax(g))
            if g[k] > best:
                best, bf, bk = float(g[k]), int(f), k
        if bf is None and hetero:
            # nothing fits anywhere (fragmentation: the free capacity is spread in pieces smaller than any needed container)
            f0 = int(np.flatnonzero(need > 0)[np.argmax(need[need > 0])])
            if X[:, f0].sum() > 0:
                need[f0] = 0                                  # f0 keeps the instances it has; the sizing rule's extra ones are dropped
                continue
            donors = [(fw[g], k, g) for k in range(N) for g in np.flatnonzero(X[k]) if X[:, g].sum() > 1 and free[k] + fw[g] >= fw[f0] - 1e-9]
            if not donors:
                raise ValueError("no feasible layout: a function with no instance fits nowhere")
            _, k, g = min(donors)                             # evict the lightest donor that frees enough room
            X[k, g] -= 1
            free[k] += fw[g]
            bf, bk = f0, k
        elif bf is None:
            bf = int(np.flatnonzero(need > 0)[0])
            bk = int(avail[0])
        X[bk, bf] += 1
        free[bk] -= fw[bf] if hetero else 1
        need[bf] -= 1
        if need[bf] > 0:
            dirty.add(bf)
    if hetero:
        # D-7 for unequal sizes: keep adding the best-gain container that FITS until none does. The sizing rule's counts cannot
        # tile every node exactly (the leftover on a node is smaller than any container the rule still wanted), so the counts
        # are a floor and the leftover goes where it reduces cost most.
        # fill_leftover=False (6 Nov 2026, FaaSPR-setting experiment, elastic arm only): the counts are the answer and memory beyond
        # them stays empty; the default True is the fixed-budget behaviour of every earlier run, unchanged.
        while fill_leftover:
            fit = np.flatnonzero(free >= fw.min() - 1e-9)
            if fit.size == 0:
                break
            best, bf, bk = -np.inf, None, None
            for f in range(F):
                ks = fit[free[fit] >= fw[f] - 1e-9]
                if ks.size == 0:
                    continue
                c = X[:, f].astype(float)
                new = score(f, c, ks, 1.0)
                g = (score(f, c)[0] - new) if c.sum() > 0 else -new
                j = int(np.argmax(g))
                if g[j] > best:
                    best, bf, bk = float(g[j]), f, int(ks[j])
            if bf is None:
                break
            X[bk, bf] += 1
            free[bk] -= fw[bf]
        assert (X @ fw <= ecc + 1e-9).all() and (X.sum(axis=0) >= 1).all()
    else:
        assert (X.sum(axis=1) <= ecc).all() and (X.sum(axis=0) == n_f).all()
    return X


def placement_cost(sc, X, rates=None, o_w=None, origin_weight=1.0, busy=None, tau=1.0, queue_term=True, util_clip=0.97,
                   affinity=True):
    """Score an arbitrary layout X [N, F] with `queue_aware_placement`'s own cost formula (transfer + queueing, seconds per
    second, summed over functions), without constructing anything (diagnostic calibration, 2026-10-25). Same preamble as
    queue_aware_placement, duplicated rather than shared so that function is never at risk from this diagnostic helper."""
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    mu = np.array([f.exec_time for f in sc.functions])
    h = sc.network.h.astype(float)
    X = np.asarray(X, dtype=int)
    ref = X if X.any() else np.ones((N, F), dtype=int)
    dem = demand_points(sc, rates, ref, o_w=o_w, origin_weight=origin_weight, affinity=affinity)
    n_f = X.sum(axis=0)
    busy = (0.8 * n_f.astype(float)) if busy is None else np.asarray(busy, dtype=float)
    ss = [s for w in sc.workflows for s in w.ss.values()]
    t_hop = sc.network.epd + (float(np.mean(ss)) if ss else 30.0) / sc.network.bw
    W = np.exp(-h / float(tau))
    B = W * h
    total = 0.0
    for f in range(F):
        w = dem[f].copy()
        if w.sum() <= 0:
            w = np.ones(N)
        r = (busy[f] / mu[f]) * w / w.sum()
        active = np.flatnonzero(r > 0)
        if active.size == 0:
            continue
        ra, Wa, Ba = r[active], W[active], B[active]
        c = X[:, f].astype(float)
        Sd = np.maximum(c[None, :] @ Wa.T, 1e-12)
        transfer = float(((c[None, :] @ Ba.T) / Sd * ra[None, :]).sum()) * t_hop
        cost = transfer
        if queue_term:
            T = (1.0 / Sd) * ra[None, :] @ Wa
            u = mu[f] * T
            lam = c[None, :] * T
            uc = np.minimum(u, util_clip)
            wait = mu[f] * uc / (1.0 - uc) + 100.0 * mu[f] * np.maximum(0.0, u - util_clip)
            cost += float((lam * wait).sum())
        total += cost
    return total


def _nearest_two(h, hosts):
    """(hops to the nearest host, hops to the nearest host other than the closest one) for every node."""
    d = np.sort(h[:, hosts], axis=1)
    big = h.max() + 1.0
    return d[:, 0], (d[:, 1] if d.shape[1] > 1 else np.full(d.shape[0], big))


def _two_opt(sc, X, dem, h, epoch, max_swaps, cap=None):
    """Improvement pass: exchange a container of f on node k for one on node j (and a container of g the other way, so every
    node keeps its slot count and every function keeps the count the sizing rule set). A swap is applied only while the
    state-transfer seconds per second it saves exceed the cold-start seconds it costs, amortised over the epoch -- so the
    layout keeps improving exactly as long as improving is cheaper than the churn it causes, with no tuning knob."""
    bw = sc.network.bw
    cs = np.array([f.cold_start for f in sc.functions])
    F = X.shape[1]
    swaps = 0
    for _ in range(int(max_swaps)):
        cand = None
        state = {}
        for f in range(F):
            hosts = np.flatnonzero(X[:, f])
            if hosts.size == 0:
                continue
            near, near2 = _nearest_two(h, hosts)
            gain = _cover_gain(dem[f], h, near)
            gain[hosts] = -np.inf                                  # already covered from there
            if cap is not None:
                gain[X[:, f] >= cap[f]] = -np.inf
            loss = {int(k): float((dem[f] * (np.where(h[:, k] <= near, np.minimum(near2, h[:, k]), near) - near)).sum())
                    if X[k, f] == 1 else 0.0 for k in hosts}       # a duplicate is free to move
            state[f] = (gain, loss)
        for f in range(F):
            if f not in state:
                continue
            gain_f, loss_f = state[f]
            j = int(np.argmax(gain_f))
            if not np.isfinite(gain_f[j]) or gain_f[j] <= 0:
                continue
            k = min(loss_f, key=loss_f.get)                        # the instance of f that is least useful where it is
            if k == j:
                continue
            for g in range(F):                                     # something must come back from j to k
                if g == f or g not in state or X[j, g] == 0:
                    continue
                gain_g, loss_g = state[g]
                if not np.isfinite(gain_g[k]):
                    continue
                net = (gain_f[j] - loss_f[k] + max(0.0, gain_g[k]) - loss_g.get(int(j), 0.0)) / bw
                price = (cs[f] + cs[g]) / float(epoch)
                if net > price and (cand is None or net - price > cand[0]):
                    cand = (net - price, f, g, int(k), int(j))
        if cand is None:
            break
        _, f, g, k, j = cand
        X[k, f] -= 1
        X[j, f] += 1
        X[j, g] -= 1
        X[k, g] += 1
        swaps += 1
    return swaps


@_uniform_only
def kmedian_placement(sc, rates=None, counts=None, cur=None, o_w=None, origin_weight=1.0, incremental=True,
                      improve=0, epoch=60.0, spread_cap=None):
    """Re-layout as an incremental weighted k-median (2026-10-23), replacing `affinity_greedy_placement`.

    Each function's containers are facilities; `demand_points` gives what they must be near (partners' nodes weighted by the
    state volume per second between the functions, and the request origins weighted by input volume for root tasks). A
    container is placed where it most reduces sum over demand points of weight x hops to the nearest container of that
    function -- a marginal-coverage greedy, the standard heuristic for this objective.

    `incremental` (the default) changes only what the new counts require: a function that shrinks gives up its least useful
    instances (duplicates on one node first -- a second copy costs nothing in coverage), a function that grows takes the
    freed slots that buy the most coverage, and every other container stays where it is. The number of conversions is then the
    smallest the counts allow, which is 2-6x fewer than rebuilding the layout from scratch.

    Why this and not the published rule: that rule scores a node by the hops to the nearest instance of each partner, which
    saturates once a partner sits on many nodes -- measured on live re-layouts, 98% of its decisions were tied between
    several nodes (mean 30 of 80) and the tie-break placed the container. Marginal coverage gain does not saturate: it falls
    to zero exactly where another instance already covers the demand. Why not a transportation/assignment formulation: the
    cost is a minimum over a function's containers, not a sum over them, so linearising it per container makes every
    container chase the same central nodes (measured: 2-3x worse transfer cost, see `transport_placement`)."""
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    mu = np.array([f.exec_time for f in sc.functions])
    h = sc.network.h.astype(float)
    ecc = sc.ecc.astype(int)
    S = int(ecc.sum())
    if counts is None:
        demand = np.zeros(F)
        for w, r in zip(sc.workflows, rates):
            for t in range(w.n):
                demand[w.ft[t]] += r * mu[w.ft[t]]
        counts = proportional_counts(demand, S)
    n_f = np.asarray(counts, dtype=int)
    assert n_f.sum() <= S and (n_f >= 1).all()                   # elastic capacity: fewer containers than slots is allowed
    cur = np.zeros((N, F), dtype=int) if cur is None else np.asarray(cur, dtype=int)
    ref = cur if cur.any() else np.ones((N, F), dtype=int)       # no layout yet: partners assumed everywhere
    dem = demand_points(sc, rates, ref, o_w=o_w, origin_weight=origin_weight)

    if incremental and cur.any():
        X = cur.copy()
        for f in np.flatnonzero(cur.sum(axis=0) > n_f):          # shrink: give up the least useful instances
            hosts = list(np.flatnonzero(X[:, f]))
            for _ in range(int(X[:, f].sum() - n_f[f])):
                dup = [k for k in hosts if X[k, f] > 1]
                if dup:                                           # a duplicate costs nothing in coverage
                    X[max(dup, key=lambda k: X[k, f]), f] -= 1
                    continue
                best = None
                for k in hosts:
                    if X[k, f] <= 0 or X[:, f].sum() <= 1:
                        continue
                    rest = [j for j in hosts if j != k and X[j, f] > 0]
                    if not rest:
                        continue
                    loss = float((dem[f] * (h[:, rest].min(axis=1) - h[:, hosts].min(axis=1))).sum())
                    if best is None or loss < best[0]:
                        best = (loss, k)
                if best is None:
                    break
                X[best[1], f] -= 1
                hosts = list(np.flatnonzero(X[:, f]))
    else:
        X = np.zeros((N, F), dtype=int)
        seed_free = ecc.copy()                                    # from scratch: one seed each, then marginal gain below
        for f in np.argsort(-dem.sum(axis=1)):                    # busiest demand first, and only onto a node with a free slot
            g = _cover_gain(dem[f], h, np.full(N, h.max() + 1.0))
            g[seed_free <= 0] = -np.inf
            k = int(np.argmax(g))
            X[k, f] += 1
            seed_free[k] -= 1
    free = ecc - X.sum(axis=1)
    need = n_f - X.sum(axis=0)
    assert (free >= 0).all() and need.sum() <= free.sum()

    big = h.max() + 1.0
    # spread_cap: at most this many containers of one function on one node. Pure coverage concentrates a function on the few
    # nodes nearest its partners, which exhausts those nodes' state storage and leaves the dispatcher no alternative host --
    # measured at 85% load: requests parked (0 -> 15 per run) and P99 38% worse despite a third of the cold starts.
    cap = None if spread_cap is None else np.maximum(1, np.asarray(spread_cap, dtype=int) * np.ones(F, dtype=int))
    gains, dirty = {}, set(np.flatnonzero(need > 0).tolist())
    while need.sum() > 0:
        avail = free > 0
        for f in list(dirty):
            hosts = np.flatnonzero(X[:, f])
            cur_min = h[:, hosts].min(axis=1) if hosts.size else np.full(N, big)
            g = _cover_gain(dem[f], h, cur_min)
            if cap is not None:
                g[X[:, f] >= cap[f]] = -np.inf
            g[~avail] = -np.inf
            gains[f] = g
        dirty.clear()
        best, bf, bk = -np.inf, None, None
        for f in np.flatnonzero(need > 0):
            g = gains[int(f)]
            g[~avail] = -np.inf
            if cap is not None:
                g[X[:, f] >= cap[f]] = -np.inf
            k = int(np.argmax(g))
            if g[k] > best:
                best, bf, bk = float(g[k]), int(f), k
        if bf is None:                                            # no gain anywhere (or the cap blocks every free node)
            bf = int(np.flatnonzero(need > 0)[0])
            ok = avail & ((X[:, bf] < cap[bf]) if cap is not None else True)
            bk = int(np.flatnonzero(ok if ok.any() else avail)[0])
        X[bk, bf] += 1
        free[bk] -= 1
        need[bf] -= 1
        dirty.add(bf)
        if need[bf] > 0:
            dirty.add(bf)
    if improve:
        _two_opt(sc, X, dem, h, epoch, improve, cap=cap)
    assert (X.sum(axis=1) <= ecc).all() and (X.sum(axis=0) == n_f).all()
    return X


@_uniform_only
def affinity_greedy_placement(sc, rates=None, counts=None):
    """D3 heuristic placement X [N, F] (instances of function f on node k), filling every container slot (invariant D-7).
    counts: optional instance count per function (sum = total slots); default proportional to expected busy slots."""
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    mu = np.array([f.exec_time for f in sc.functions])
    demand = np.zeros(F)                                     # expected busy slots per function
    aff = np.zeros((F, F))                                   # state volume per second between function types
    for w, r in zip(sc.workflows, rates):
        for t in range(w.n):
            demand[w.ft[t]] += r * mu[w.ft[t]]
        for (u, v), size in w.ss.items():
            a, b = w.ft[u], w.ft[v]
            if a != b:
                aff[a, b] += r * size
                aff[b, a] += r * size
    S = int(sc.ecc.sum())
    if counts is not None:
        n_f = np.asarray(counts, dtype=int)
        assert n_f.sum() == S and (n_f >= 1).all()
    else:
        n_f = proportional_counts(demand, S)
    X = np.zeros((N, F), dtype=int)
    free = sc.ecc.astype(int).copy()
    h = sc.network.h.astype(float)
    order = np.argsort(-aff.sum(axis=1))                     # most data-connected functions first
    placed = np.zeros((N, F), dtype=int)
    for f in order:
        for _ in range(int(n_f[f])):
            cost = np.zeros(N)
            for g in range(F):
                if aff[f, g] <= 0 or placed[:, g].sum() == 0:
                    continue
                nodes_g = np.flatnonzero(placed[:, g])
                cost += aff[f, g] * h[:, nodes_g].min(axis=1)
            cost = cost + 1e-6 * X[:, f] - 1e-9 * free      # tie-break: spread copies, prefer roomy nodes
            cost[free <= 0] = np.inf
            k = int(np.argmin(cost))
            X[k, f] += 1
            placed[k, f] += 1
            free[k] -= 1
    assert (X.sum(axis=1) == sc.ecc).all() and (X.sum(axis=0) == n_f).all()
    return X


class RecordingAdmission:
    """Wraps an admission callable (None = admit all) and logs (id, t, load, admitted) per arrival, load = requests in system
    / total container slots at the arrival instant (used by the D2 oracle O2H to find where a pass had slack)."""

    def __init__(self, inner=None):
        self.inner, self.log = inner, []

    def __call__(self, sim, req):
        ok = True if self.inner is None else bool(self.inner(sim, req))
        self.log.append((req.id, sim.now, (sim.active + len(sim.waiting)) / float(sim.sc.ecc.sum()), ok))
        return ok


class RejectSet:
    """Admission callable for the D2 oracle O2: reject exactly the request ids in `ids` (request ids are assigned in arrival
    order before the admission test, so they are stable across re-runs of the same scenario)."""

    def __init__(self, ids):
        self.ids = set(ids)

    def __call__(self, sim, req):
        return req.id not in self.ids


@_uniform_only
def faaspr_placement(sc, rates=None, counts=None, cur=None, hg_limit=4, aggre=1e-3, rng=None):
    """FaaSPR's placement (Jia et al., IEEE/ACM ToN 2025, Sec. IV: horizontal and vertical grouping + migration-minimizing placing),
    ported to our model (2026-10-24). Returns X [N, F] filling every slot.

    Kept from the paper: workflows are placed one after another in random order; per workflow, functions are merged into vertical
    groups greedily along the critical path (largest transfer edge first) while a feasible placement exists; every vertical group is
    cut into at most min(min_f n_f / hg_limit, #servers) horizontal groups of near-equal size (hg_limit = 4), and each horizontal
    group goes to the server with the highest priority = sum over its functions of (live instances reusable there / group share) x
    cold-start time + saved transfer to neighbouring functions already placed there (random routing assumed) + a tiny aggregation
    bonus for servers already holding the function. `cur` is the live layout (the paper's last placement).
    Adaptations: (1) the instance counts are given (our sizing) and split over the workflows that use a function in proportion to
    rate x occurrences (the paper's functions belong to one workflow); (2) a group must fit the server's free slots (the paper uses
    memory); (3) if the strict placement of a workflow is infeasible, groups are split in halves until they fit, so the layout
    always fills the slot budget exactly, as our invariant requires; (4) switch/foreach control logic is not modelled; (5) minimum-
    replication floor (2026-10-26): a function with >= 2 instances is kept on >= 2 hosts. FaaSPR's grouping can consolidate a
    function onto a single host when its per-workflow share is small (hgroups() clamps to >= 1 horizontal group); our model's
    explicit per-node input-state storage budget (A-23) has no counterpart in the paper (their routing LP only constrains
    execution-rate capacity), so a single saturated host leaves the router's repair step (FaaSPRRouter, dfps/dispatchers.py) with
    zero fallback candidates -- confirmed empirically (output/data-analysis/faaspr_both_diag.py): a single-host function sat at
    -10 to -19 units of free storage continuously, deadlocking repair outright. This is an adaptation, not a correction to
    FaaSPR's algorithm -- it gives the ported placement the headroom a larger cluster (the paper's 8 workers) would have
    incidentally. A function with exactly 1 instance total cannot be split and stays on 1 host; (6) formula audit (2026-10-26,
    checked against the paper's own Algorithm 1/2 pseudocode and Sec. IV-A/B text): the cold-start reuse ratio uses the
    horizontal group's ACTUAL instance share (`reuse/c` with c = this group's real count, since principle (i)'s split is only
    approximately even) rather than the paper's idealised `hg_num*reuse_num/f.num` (which assumes an exactly even split) --
    identical when the split is even, differing only at the margin when a function's count does not divide evenly by hg_num;
    (7) the inter-group transmission-saving term's edge weight uses a flat, network-average hop count (`hop = mean pairwise
    hops`) rather than a pair-specific cost, since priority scoring must estimate the saving before knowing which other
    specific server hosts the rest of a neighbouring function's instances -- the paper gives no explicit edge-weight formula
    (only "based on the average data size of the last 1000 invocations"), so this follows our own network cost model
    (epd + size/bw) rather than contradicting a stated one."""
    rng = np.random.default_rng(0) if rng is None else rng
    N, F = sc.network.ne, len(sc.functions)
    S = int(sc.ecc.sum())
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    n_f = np.asarray(counts, dtype=int)
    assert n_f.sum() == S and (n_f >= 1).all()
    cur = np.zeros((F, N), dtype=int) if cur is None else np.asarray(cur, dtype=int).T      # callers pass [N, F] (sim.cnt.T)
    cold = np.array([f.cold_start for f in sc.functions])
    mu = np.array([f.exec_time for f in sc.functions])
    hop = float(sc.network.h.mean())
    bw, epd = sc.network.bw, sc.network.epd
    W = len(sc.workflows)
    # 1. split each function's instances over the workflows that use it
    share = np.zeros((W, F))
    for w, (wf, r) in enumerate(zip(sc.workflows, rates)):
        for t in range(wf.n):
            share[w, wf.ft[t]] += max(r, 1e-9)
    nw = np.zeros((W, F), dtype=int)
    for f in range(F):
        s = share[:, f]
        if s.sum() <= 0:
            continue
        q = n_f[f] * s / s.sum()
        base = np.floor(q).astype(int)
        for w in np.argsort(-(q - base))[: n_f[f] - base.sum()]:
            base[w] += 1
        nw[:, f] = base
    placed = np.zeros((F, N), dtype=int)              # all workflows so far
    free = sc.ecc.astype(int).copy()

    def split(parts):
        """Cut a {function: count} dict in two halves (counts kept exact); None if it is a single instance."""
        a, b = {}, {}
        for f, c in parts.items():
            a[f] = (c + 1) // 2
            if c - a[f] > 0:
                b[f] = c - a[f]
        if not b:
            ks = list(parts)
            if len(ks) < 2:
                return None
            a, b = {ks[0]: parts[ks[0]]}, {k: parts[k] for k in ks[1:]}
        return a, b

    def priority(parts, P, nw_w, edge_w, free_loc):
        p = np.zeros(N)
        for f, c in parts.items():
            reuse = np.minimum(np.maximum(cur[f] - placed[f] - P[f], 0), c)
            p += reuse / c * cold[f]
            for g, wgt in edge_w.get(f, ()):
                if g not in parts and nw_w[g] > 0:
                    p += P[g] / nw_w[g] * wgt
            p += (placed[f] + P[f]) * aggre
        p[free_loc < sum(parts.values())] = -np.inf
        return p

    def hgroups(vg, nw_w):
        fs = [f for f in vg if nw_w[f] > 0]
        if not fs:
            return []
        hn = max(1, min(min(nw_w[f] // hg_limit for f in fs), N))
        out = []
        for i in range(hn):
            part = {f: nw_w[f] // hn + (1 if i < nw_w[f] % hn else 0) for f in fs}
            part = {f: c for f, c in part.items() if c > 0}
            if part:
                out.append(part)
        return out

    def place_wf(vgroups, nw_w, edge_w, strict):
        P = np.zeros((F, N), dtype=int)
        fr = free.copy()
        for vg in vgroups:
            todo = hgroups(vg, nw_w)
            while todo:
                parts = todo.pop(0)
                pr = priority(parts, P, nw_w, edge_w, fr)
                if np.isfinite(pr).any():
                    j = int(np.argmax(pr))
                elif strict:
                    return None
                else:
                    halves = split(parts)
                    if halves is None:
                        j = int(np.argmax(fr))                                   # one instance: any server with a free slot
                        assert fr[j] > 0
                    else:
                        todo = [halves[0], halves[1]] + todo
                        continue
                for f, c in parts.items():
                    P[f, j] += c
                fr[j] -= sum(parts.values())
        return P

    for w in [int(x) for x in rng.permutation(W)]:
        wf = sc.workflows[w]
        nw_w = nw[w]
        if nw_w.sum() == 0:
            continue
        edge_w = {}
        for (u, v), size in wf.ss.items():
            a, b = wf.ft[u], wf.ft[v]
            if a != b:
                wgt = (epd + size / bw) * hop
                edge_w.setdefault(a, []).append((b, wgt))
                edge_w.setdefault(b, []).append((a, wgt))
        fns = sorted({wf.ft[t] for t in range(wf.n) if nw_w[wf.ft[t]] > 0})
        vg_of = {f: i for i, f in enumerate(fns)}                                # vertical group id per function

        def crit_edges():
            fin = [0.0] * wf.n
            pred = [None] * wf.n
            for t in range(wf.n):
                best, bp = 0.0, None
                for u in wf.parents[t]:
                    c = fin[u] + (0.0 if vg_of.get(wf.ft[u]) == vg_of.get(wf.ft[t]) else (epd + wf.ss[(u, t)] / bw) * hop)
                    if c > best:
                        best, bp = c, u
                fin[t] = best + mu[wf.ft[t]]
                pred[t] = bp
            t = int(np.argmax(fin))
            es = []
            while pred[t] is not None:
                u = pred[t]
                if vg_of.get(wf.ft[u]) is not None and vg_of.get(wf.ft[t]) is not None and vg_of[wf.ft[u]] != vg_of[wf.ft[t]]:
                    es.append(((epd + wf.ss[(u, t)] / bw) * hop, wf.ft[u], wf.ft[t]))
                t = u
            return sorted(es, reverse=True)

        def groups():
            g = {}
            for f in fns:
                g.setdefault(vg_of[f], []).append(f)
            return list(g.values())

        merged = True
        while merged:
            merged = False
            for _, a, b in crit_edges():
                saved = dict(vg_of)
                old_b = vg_of[b]
                for f in fns:
                    if vg_of[f] == old_b:
                        vg_of[f] = vg_of[a]
                if place_wf(groups(), nw_w, edge_w, True) is not None:
                    merged = True
                    break
                vg_of.clear()
                vg_of.update(saved)
        P = place_wf(groups(), nw_w, edge_w, True)
        if P is None:
            P = place_wf(groups(), nw_w, edge_w, False)
        placed += P
        free -= P.sum(axis=0)
    # functions that no workflow uses still get at least one container from our sizing (FaaSPR would deploy none): place them
    # where a live instance can be reused, else on the server with the most free slots
    for f in range(F):
        for _ in range(int(n_f[f] - placed[f].sum())):
            cand = np.flatnonzero((free > 0) & (cur[f] - placed[f] > 0))
            j = int(cand[np.argmax(free[cand])]) if cand.size else int(np.argmax(free))
            placed[f, j] += 1
            free[j] -= 1
    assert (free == 0).all() and (placed.sum(axis=1) == n_f).all()
    # 5. minimum-replication floor: every slot is filled, so giving f a second host means swapping one slot with some other
    # function g's instance there. Prefer the (g, j2) pair where g keeps the most hosts elsewhere afterwards (least disrupted).
    for f in range(F):
        hosts_f = np.flatnonzero(placed[f] > 0)
        if hosts_f.size != 1 or placed[f].sum() < 2:
            continue
        src = int(hosts_f[0])
        best = None
        for j2 in range(N):
            if j2 == src:
                continue
            for g in np.flatnonzero(placed[:, j2] > 0):
                g = int(g)
                remaining_hosts = int((placed[g] > 0).sum()) - (1 if placed[g, j2] == 1 else 0)
                if best is None or remaining_hosts > best[0]:
                    best = (remaining_hosts, g, j2)
        if best is not None:
            _, g, j2 = best
            placed[f, src] -= 1
            placed[f, j2] += 1
            placed[g, j2] -= 1
            placed[g, src] += 1
    assert (placed.sum(axis=1) == n_f).all() and (placed >= 0).all()
    return placed.T.copy()


FAASPR_W_DIAG = {"calls": 0, "shortfall": 0, "lost_functions": 0}      # instances that fitted nowhere (fragmentation), per process


def faaspr_placement_w(sc, rates=None, counts=None, cur=None, hg_limit=4, aggre=1e-3, rng=None):
    """FaaSPR's placement for the weighted (CAP-W1) capacity model, "FP-2" (5 Nov 2026). Jia et al., IEEE/ACM ToN 2025, Sec. IV,
Algorithms 1 and 2. Returns X [N, F] with a weighted capacity sum(X[k] * fw) <= ecc[k]; slots may stay empty (the platform's own
scaler decides the counts, FaaSPR does not fill the cluster).

Differences from `faaspr_placement` (the equal-slot port used up to 4 Nov): (1) capacity is in sc.fw units, as the paper's
memory-based resources (a horizontal group needs sum(f.resource * f.num_in_group) <= free memory of the server); (2) the counts need
not sum to the slot budget; (3) no minimum-replication floor (that was an adaptation to a storage deadlock seen under CAP-U);
(4) an instance that fits nowhere is skipped and counted in FAASPR_W_DIAG["shortfall"], never forced.
Kept adaptations, as in the equal-slot port: counts split over the workflows that use a function in proportion to rate x
occurrences (the paper's functions belong to one workflow); switch/foreach control logic not modelled; edge weight uses the
network-mean hop count (the paper only says "average data size of the last 1000 invocations"); cold-start reuse ratio uses the
group's actual share."""
    rng = np.random.default_rng(0) if rng is None else rng
    N, F = sc.network.ne, len(sc.functions)
    rates = expected_workflow_rates(sc) if rates is None else np.asarray(rates, dtype=float)
    n_f = np.asarray(counts, dtype=int)
    fw = np.asarray(sc.fw, dtype=float)
    assert (n_f >= 1).all() and float(n_f @ fw) <= float(sc.ecc.sum()) + 1e-6
    shortfall = []
    cur = np.zeros((F, N), dtype=int) if cur is None else np.asarray(cur, dtype=int).T      # callers pass [N, F] (sim.cnt.T)
    cold = np.array([f.cold_start for f in sc.functions])
    mu = np.array([f.exec_time for f in sc.functions])
    hop = float(sc.network.h.mean())
    bw, epd = sc.network.bw, sc.network.epd
    W = len(sc.workflows)
    # 1. split each function's instances over the workflows that use it
    share = np.zeros((W, F))
    for w, (wf, r) in enumerate(zip(sc.workflows, rates)):
        for t in range(wf.n):
            share[w, wf.ft[t]] += max(r, 1e-9)
    nw = np.zeros((W, F), dtype=int)
    for f in range(F):
        s = share[:, f]
        if s.sum() <= 0:
            continue
        q = n_f[f] * s / s.sum()
        base = np.floor(q).astype(int)
        for w in np.argsort(-(q - base))[: n_f[f] - base.sum()]:
            base[w] += 1
        nw[:, f] = base
    placed = np.zeros((F, N), dtype=int)              # all workflows so far
    free = sc.ecc.astype(float).copy()

    def split(parts):
        """Cut a {function: count} dict in two halves (counts kept exact); None if it is a single instance."""
        a, b = {}, {}
        for f, c in parts.items():
            a[f] = (c + 1) // 2
            if c - a[f] > 0:
                b[f] = c - a[f]
        if not b:
            ks = list(parts)
            if len(ks) < 2:
                return None
            a, b = {ks[0]: parts[ks[0]]}, {k: parts[k] for k in ks[1:]}
        return a, b

    def priority(parts, P, nw_w, edge_w, free_loc):
        p = np.zeros(N)
        for f, c in parts.items():
            reuse = np.minimum(np.maximum(cur[f] - placed[f] - P[f], 0), c)
            p += reuse / c * cold[f]
            for g, wgt in edge_w.get(f, ()):
                if g not in parts and nw_w[g] > 0:
                    p += P[g] / nw_w[g] * wgt
            p += (placed[f] + P[f]) * aggre
        p[free_loc < sum(fw[f] * c for f, c in parts.items()) - 1e-9] = -np.inf
        return p

    def hgroups(vg, nw_w):
        fs = [f for f in vg if nw_w[f] > 0]
        if not fs:
            return []
        hn = max(1, min(min(nw_w[f] // hg_limit for f in fs), N))
        out = []
        for i in range(hn):
            part = {f: nw_w[f] // hn + (1 if i < nw_w[f] % hn else 0) for f in fs}
            part = {f: c for f, c in part.items() if c > 0}
            if part:
                out.append(part)
        return out

    def place_wf(vgroups, nw_w, edge_w, strict):
        P = np.zeros((F, N), dtype=int)
        fr = free.copy()
        for vg in vgroups:
            todo = hgroups(vg, nw_w)
            while todo:
                parts = todo.pop(0)
                pr = priority(parts, P, nw_w, edge_w, fr)
                if np.isfinite(pr).any():
                    j = int(np.argmax(pr))
                elif strict:
                    return None
                else:
                    halves = split(parts)
                    if halves is None:
                        j = int(np.argmax(fr))                                   # one instance: any server with room for it
                        if fr[j] < sum(fw[f] * c for f, c in parts.items()) - 1e-9:
                            shortfall.extend(f for f, c in parts.items() for _ in range(c))
                            continue
                    else:
                        todo = [halves[0], halves[1]] + todo
                        continue
                for f, c in parts.items():
                    P[f, j] += c
                fr[j] -= sum(fw[f] * c for f, c in parts.items())
        return P

    for w in [int(x) for x in rng.permutation(W)]:
        wf = sc.workflows[w]
        nw_w = nw[w]
        if nw_w.sum() == 0:
            continue
        edge_w = {}
        for (u, v), size in wf.ss.items():
            a, b = wf.ft[u], wf.ft[v]
            if a != b:
                wgt = (epd + size / bw) * hop
                edge_w.setdefault(a, []).append((b, wgt))
                edge_w.setdefault(b, []).append((a, wgt))
        fns = sorted({wf.ft[t] for t in range(wf.n) if nw_w[wf.ft[t]] > 0})
        vg_of = {f: i for i, f in enumerate(fns)}                                # vertical group id per function

        def crit_edges():
            fin = [0.0] * wf.n
            pred = [None] * wf.n
            for t in range(wf.n):
                best, bp = 0.0, None
                for u in wf.parents[t]:
                    c = fin[u] + (0.0 if vg_of.get(wf.ft[u]) == vg_of.get(wf.ft[t]) else (epd + wf.ss[(u, t)] / bw) * hop)
                    if c > best:
                        best, bp = c, u
                fin[t] = best + mu[wf.ft[t]]
                pred[t] = bp
            t = int(np.argmax(fin))
            es = []
            while pred[t] is not None:
                u = pred[t]
                if vg_of.get(wf.ft[u]) is not None and vg_of.get(wf.ft[t]) is not None and vg_of[wf.ft[u]] != vg_of[wf.ft[t]]:
                    es.append(((epd + wf.ss[(u, t)] / bw) * hop, wf.ft[u], wf.ft[t]))
                t = u
            return sorted(es, reverse=True)

        def groups():
            g = {}
            for f in fns:
                g.setdefault(vg_of[f], []).append(f)
            return list(g.values())

        merged = True
        while merged:
            merged = False
            for _, a, b in crit_edges():
                saved = dict(vg_of)
                old_b = vg_of[b]
                for f in fns:
                    if vg_of[f] == old_b:
                        vg_of[f] = vg_of[a]
                if place_wf(groups(), nw_w, edge_w, True) is not None:
                    merged = True
                    break
                vg_of.clear()
                vg_of.update(saved)
        P = place_wf(groups(), nw_w, edge_w, True)
        if P is None:
            P = place_wf(groups(), nw_w, edge_w, False)
        placed += P
        free -= (P * fw[:, None]).sum(axis=0)
    # functions that no workflow uses still get their instances: where a live one can be reused, else the server with most room
    for f in range(F):
        for _ in range(int(n_f[f] - placed[f].sum())):
            cand = np.flatnonzero((free >= fw[f] - 1e-9) & (cur[f] - placed[f] > 0))
            if cand.size:
                j = int(cand[np.argmax(free[cand])])
            else:
                j = int(np.argmax(free))
                if free[j] < fw[f] - 1e-9:
                    shortfall.append(f)
                    continue
            placed[f, j] += 1
            free[j] -= fw[f]
    # simulator invariant: every function keeps at least one instance. A function whose only instance fitted nowhere (fragmentation)
    # takes the room of one instance of a function that has several (the paper's platform would fail the placement and retry)
    for f in range(F):
        if placed[f].sum() > 0:
            continue
        best = None
        for g in range(F):
            if g == f or placed[g].sum() <= 1:
                continue
            for j in np.flatnonzero(placed[g] > 0):
                if free[j] + fw[g] >= fw[f] - 1e-9:
                    key = (placed[g].sum(), -fw[g])
                    if best is None or key > best[0]:
                        best = (key, g, int(j))
        if best is not None:
            _, g, j = best
            placed[g, j] -= 1
            free[j] += fw[g]
            placed[f, j] += 1
            free[j] -= fw[f]
            FAASPR_W_DIAG["rescued"] = FAASPR_W_DIAG.get("rescued", 0) + 1
        else:
            # held-out run, 5 Nov 2026 (8 of 24 cases crashed here): the heaviest function (weight 3.27 against a median 1.41) fits on no node
            # even after one eviction. Evict several instances on ONE node: the node needing the fewest evictions (then the least weight),
            # taking instances of the most-replicated functions first and never a function's last instance. Only reached where the single-
            # eviction rule above found nothing, so every run that rescued before is unchanged.
            tot = placed.sum(axis=1).astype(int)
            best2 = None
            for j in range(placed.shape[1]):
                need = fw[f] - free[j]
                evict, got, left = [], 0.0, tot.copy()
                for g in sorted((g for g in range(F) if g != f and placed[g, j] > 0), key=lambda g: (-left[g], -fw[g])):
                    while got < need - 1e-9 and placed[g, j] - evict.count(g) > 0 and left[g] > 1:
                        evict.append(g)
                        got += fw[g]
                        left[g] -= 1
                    if got >= need - 1e-9:
                        break
                if got >= need - 1e-9:
                    key = (len(evict), float(sum(fw[g] for g in evict)))
                    if best2 is None or key < best2[0]:
                        best2 = (key, int(j), list(evict))
            if best2 is not None:
                _, j, evict = best2
                for g in evict:
                    placed[g, j] -= 1
                    free[j] += fw[g]
                placed[f, j] += 1
                free[j] -= fw[f]
                FAASPR_W_DIAG["rescued"] = FAASPR_W_DIAG.get("rescued", 0) + 1
                FAASPR_W_DIAG["rescued_multi"] = FAASPR_W_DIAG.get("rescued_multi", 0) + 1
                FAASPR_W_DIAG["evicted"] = FAASPR_W_DIAG.get("evicted", 0) + len(evict)
    FAASPR_W_DIAG["calls"] += 1
    FAASPR_W_DIAG["shortfall"] += len(shortfall)
    FAASPR_W_DIAG["lost_functions"] += int(sum(1 for f in range(F) if placed[f].sum() == 0))
    assert ((placed * fw[:, None]).sum(axis=0) <= sc.ecc + 1e-6).all() and (placed >= 0).all()
    return placed.T.copy()
