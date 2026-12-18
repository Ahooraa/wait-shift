"""Standalone graph/set score decoder for development experiments."""
import numpy as np
import torch
import time
import heapq
from itertools import combinations, combinations_with_replacement
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

from dfps.o3s import sizing_counts
from testbed.diag.hsp_imitation import features
from testbed.diag.hsp_record import snapshot


class CompleteLayoutAllocator:
    """Use an explicitly supplied trained model and F7's online sizing rule."""

    def __init__(self, model, retain_locality=False, max_repair_moves=2,
                 repair_state_budget=500, reconcile_counts=False,
                 deterministic_reconcile=False, stable_queue=False,
                 milp_free_reconcile=False,
                 queue_weight=0.5, retention_bonus=0.25,
                 global_repair_budget=False, improve_fallback=False,
                 joint_objective=False, exchange_rank=None,
                 sparse_graph_k=None, exchange_topk=None):
        self.model = model.eval()
        self.retain_locality = retain_locality
        self.reconcile_counts = bool(reconcile_counts)
        self.deterministic_reconcile = bool(deterministic_reconcile)
        self.milp_free_reconcile = bool(milp_free_reconcile)
        self.stable_queue = bool(stable_queue)
        self.queue_weight = float(queue_weight)
        self.retention_bonus = float(retention_bonus)
        self.global_repair_budget = bool(global_repair_budget)
        self.improve_fallback = bool(improve_fallback)
        self.joint_objective = bool(joint_objective)
        self.exchange_rank = exchange_rank
        self.sparse_graph_k = None if sparse_graph_k is None else int(sparse_graph_k)
        self.exchange_topk = None if exchange_topk is None else int(exchange_topk)
        self.max_repair_moves = int(max_repair_moves)
        self.repair_state_budget = int(repair_state_budget)
        self.decisions = []
        self._count_cache = {}
        self._reconcile_matrix_cache = {}
        self.cache_reconcile_matrix = False
        self._graph_neighbor_ids = None
        self._exchange_pairs = None
        self._transfer_cache = {}
        self.topology_prepare_s = 0.0

    def prepare_topology(self, sim):
        """Cache static graph neighbors, exchange pairs and transfer matrices."""
        started = time.perf_counter()
        n_nodes = int(sim.N)
        if self.exchange_rank is not None:
            if self.exchange_topk is None or self.exchange_topk >= n_nodes - 1:
                self._exchange_pairs = tuple(combinations(range(n_nodes), 2))
            else:
                k = max(1, self.exchange_topk)
                distances = np.asarray(sim.net.h, dtype=float)
                ids = np.arange(n_nodes)
                pairs = set()
                for i in range(n_nodes):
                    order = np.lexsort((ids, distances[i]))
                    nearest = [int(j) for j in order if int(j) != i][:k]
                    pairs.update((min(i, j), max(i, j)) for j in nearest)
                self._exchange_pairs = tuple(sorted(pairs))
            for workflow in sim.sc.workflows:
                for size in workflow.ss.values():
                    key = (id(sim.net), float(size))
                    if key not in self._transfer_cache:
                        self._transfer_cache[key] = sim.net.stt_matrix(float(size))
        if self.sparse_graph_k is not None:
            hops = torch.as_tensor(np.asarray(sim.net.h), dtype=torch.float32)
            k = max(1, min(self.sparse_graph_k, n_nodes))
            self._graph_neighbor_ids = torch.topk(
                hops, k=k, dim=-1, largest=False, sorted=True).indices
        self.topology_prepare_s = time.perf_counter() - started
        return self.topology_prepare_s

    @staticmethod
    def _build_reconcile_structure(capacities, weights):
        capacities = np.asarray(capacities, dtype=float)
        weights = np.asarray(weights, dtype=float)
        n_nodes, n_funcs = len(capacities), len(weights)
        n_vars = n_nodes * n_funcs
        started = time.perf_counter()
        matrix = lil_matrix((n_nodes + n_funcs, n_vars), dtype=float)
        for node in range(n_nodes):
            matrix[node, node * n_funcs:(node + 1) * n_funcs] = weights
        for f in range(n_funcs):
            matrix[n_nodes + f, f::n_funcs] = 1.0
        matrix = matrix.tocsr()
        lower = np.full(n_nodes + n_funcs, -np.inf)
        integrality = np.ones(n_vars, dtype=np.uint8)
        return {'matrix': matrix, 'lower': lower, 'integrality': integrality,
                'build_s': time.perf_counter() - started}

    def prepare_reconciliation(self, sim):
        """Build static MILP structure before timed placement decisions."""
        capacities = np.asarray(sim.sc.ecc, dtype=float)
        weights = np.asarray(sim.sc.fw, dtype=float)
        key = (tuple(np.round(capacities, 8)), tuple(np.round(weights, 8)))
        if key in self._reconcile_matrix_cache:
            self.cache_reconcile_matrix = True
            return 0.0
        structure = self._build_reconcile_structure(capacities, weights)
        self._reconcile_matrix_cache[key] = structure
        self.cache_reconcile_matrix = True
        return structure['build_s']

    @staticmethod
    def _pack_requested_direct(capacities, weights, requested):
        """Try bounded deterministic order search with one-item repair.

        For up to four function types, test every distinct function order. Each
        order uses best-fit placement; if a replica is blocked, a bounded
        one-item relocation may free a suitable node. Return the first full
        packing, preferring the usual largest-weight-first order.
        """
        cap = np.asarray(capacities, dtype=float)
        w = np.asarray(weights, dtype=float)
        req = np.asarray(requested, dtype=int)
        if (req < 0).any() or (w <= 0).any():
            return None
        import itertools

        preferred = tuple(sorted(range(len(w)), key=lambda j: (-w[j], j)))
        orders = [preferred]
        if len(w) <= 4:
            orders.extend(order for order in itertools.permutations(range(len(w)))
                          if order != preferred)
        else:
            # For larger workflows, add deterministic cyclic variants rather
            # than factorial search; the registered target here is four types.
            orders.extend(preferred[i:] + preferred[:i]
                          for i in range(1, len(preferred)))

        for order in orders:
            layout = np.zeros((len(cap), len(w)), dtype=int)
            free = cap.copy()
            repair_used = False
            repair_work = 0
            failed = False
            for f in order:
                for _ in range(int(req[f])):
                    feasible = np.flatnonzero(free >= w[f] - 1e-9)
                    if len(feasible):
                        node = min(map(int, feasible), key=lambda k: (free[k] - w[f], k))
                    else:
                        # One-replica repair: move a placed item from a blocked
                        # node to a different node, then place the pending item.
                        best = None
                        budget = 2048
                        for src in range(len(cap)):
                            for donor in range(len(w)):
                                if layout[src, donor] <= 0 or free[src] + w[donor] < w[f] - 1e-9:
                                    continue
                                for dst in range(len(cap)):
                                    if repair_work >= budget:
                                        break
                                    repair_work += 1
                                    if dst == src or free[dst] < w[donor] - 1e-9:
                                        continue
                                    rem_src = free[src] + w[donor] - w[f]
                                    rem_dst = free[dst] - w[donor]
                                    key = (rem_src * rem_src + rem_dst * rem_dst,
                                           src, donor, dst)
                                    if best is None or key < best[0]:
                                        best = (key, src, donor, dst)
                                if repair_work >= budget:
                                    break
                            if repair_work >= budget:
                                break
                        if best is None:
                            failed = True
                            break
                        _, src, donor, dst = best
                        layout[src, donor] -= 1
                        layout[dst, donor] += 1
                        free[src] += w[donor]
                        free[dst] -= w[donor]
                        node = src
                        repair_used = True
                    layout[node, f] += 1
                    free[node] -= w[f]
                if failed:
                    break
            if failed:
                continue
            if (not np.array_equal(layout.sum(axis=0), req) or
                    (layout @ w > cap + 1e-8).any()):
                raise RuntimeError('direct count packer produced an invalid layout')
            method = 'best-fit-order-search'
            if repair_used:
                method += '-with-one-move-repair'
            return layout, method
        return None

    @staticmethod
    def _pack_two_function_dp(capacities, weights, requested):
        """Pack two replica types exactly using per-node capacity patterns.

        For each cumulative count of type 1, retain the greatest feasible
        count of type 0. This is small when the two function counts are small
        relative to the number of replicas, and avoids an external solver.
        """
        cap = np.asarray(capacities, dtype=float)
        w = np.asarray(weights, dtype=float)
        req = np.asarray(requested, dtype=int)
        if len(w) != 2 or (req < 0).any() or (w <= 0).any():
            return None
        max_b_total = int(req[1])
        dp = np.full(max_b_total + 1, -1, dtype=int)
        dp[0] = 0
        parents = []
        for node_capacity in cap:
            next_dp = np.full_like(dp, -1)
            parent = {}
            max_b_node = min(max_b_total, int(np.floor((node_capacity + 1e-9) / w[1])))
            for prior_b in np.flatnonzero(dp >= 0):
                for add_b in range(min(max_b_node, max_b_total - int(prior_b)) + 1):
                    remaining = node_capacity - add_b * w[1]
                    add_a = min(int(req[0]), max(0, int(np.floor((remaining + 1e-9) / w[0]))))
                    total_b = int(prior_b) + add_b
                    total_a = min(int(req[0]), int(dp[prior_b]) + add_a)
                    if total_a > next_dp[total_b]:
                        next_dp[total_b] = total_a
                        parent[total_b] = (int(prior_b), add_b, add_a)
            parents.append(parent)
            dp = next_dp
        if dp[max_b_total] < int(req[0]):
            return None
        counts_b = [0] * len(cap)
        max_counts_a = [0] * len(cap)
        remaining_b = max_b_total
        for node in range(len(cap) - 1, -1, -1):
            if remaining_b not in parents[node]:
                return None
            prior_b, add_b, add_a = parents[node][remaining_b]
            counts_b[node] = add_b
            max_counts_a[node] = add_a
            remaining_b = prior_b
        layout = np.zeros((len(cap), 2), dtype=int)
        remaining_a = int(req[0])
        for node, max_a in enumerate(max_counts_a):
            add_a = min(remaining_a, max_a)
            layout[node] = (add_a, counts_b[node])
            remaining_a -= add_a
        if (remaining_a != 0 or not np.array_equal(layout.sum(axis=0), req) or
                (layout @ w > cap + 1e-8).any()):
            return None
        return layout

    @staticmethod
    def _pack_four_function_patterns(capacities, weights, requested):
        """Greedily assign feasible per-node four-function patterns.

        Each node gets the feasible replica combination closest to its
        proportional share of remaining demand, with capacity utilization as
        the primary tie-break. Try large-node-first and small-node-first once.
        This is a deterministic constructive heuristic, not an infeasibility
        proof; callers may continue to another direct method if it misses.
        """
        cap = np.asarray(capacities, dtype=float)
        w = np.asarray(weights, dtype=float)
        req = np.asarray(requested, dtype=int)
        if len(w) != 4 or (req < 0).any() or (w <= 0).any():
            return None

        for node_order in (np.argsort(-cap, kind='stable'), np.argsort(cap, kind='stable')):
            remaining = req.copy()
            layout = np.zeros((len(cap), 4), dtype=int)
            for pos, node in enumerate(node_order):
                nodes_left = len(cap) - pos
                remaining_capacity = float(cap[node_order[pos:]].sum())
                ideal = remaining * (float(cap[node]) / max(remaining_capacity, 1e-12))
                # Candidate counts near the proportional target plus the
                # endpoints give at most 5^4 patterns per node.
                choices = []
                for f in range(4):
                    max_count = min(int(remaining[f]),
                                    int(np.floor((float(cap[node]) + 1e-9) / w[f])))
                    center = int(round(float(ideal[f])))
                    choices.append(sorted({0, max_count,
                                           max(0, min(max_count, center - 1)),
                                           max(0, min(max_count, center)),
                                           max(0, min(max_count, center + 1))}))
                best_pattern = None
                best_key = None
                import itertools
                rem_cap = remaining_capacity - float(cap[node])
                for values in itertools.product(*choices):
                    used = float(np.dot(values, w))
                    if used > float(cap[node]) + 1e-8 or not any(values):
                        continue
                    left = remaining - np.asarray(values, dtype=int)
                    if (left < 0).any() or float(np.dot(left, w)) > rem_cap + 1e-8:
                        continue
                    key = (sum((values[f] - ideal[f]) ** 2 / (ideal[f] + 1.0)
                               for f in range(4)) +
                           0.02 * (float(cap[node]) - used) ** 2,
                           -used, tuple(values))
                    if best_key is None or key < best_key:
                        best_key, best_pattern = key, values
                if best_pattern is None:
                    continue
                pattern = np.asarray(best_pattern, dtype=int)
                layout[node] = pattern
                remaining -= pattern
            if not remaining.any() and np.all(layout @ w <= cap + 1e-8):
                return layout
        return None

    @classmethod
    def _reconcile_counts_milp_free(cls, capacities, weights, requested):
        """Pack directly, trimming counts deterministically if required."""
        started = time.perf_counter()
        cap = np.asarray(capacities, dtype=float)
        w = np.asarray(weights, dtype=float)
        req = np.asarray(requested, dtype=int)
        counts = req.copy()

        def pack(target, try_patterns=False):
            if try_patterns and len(w) == 4:
                patterned = cls._pack_four_function_patterns(cap, w, target)
                if patterned is not None:
                    return patterned, 'four-function-node-patterns'
            direct = cls._pack_requested_direct(cap, w, target)
            if direct is not None:
                return direct[0], direct[1]
            if len(w) == 2:
                layout = cls._pack_two_function_dp(cap, w, target)
                if layout is not None:
                    return layout, 'two-function-dp'
            return None, None

        while True:
            layout, method = pack(counts, try_patterns=np.array_equal(counts, req))
            if layout is not None:
                break
            reducible = [f for f in range(len(counts)) if counts[f] > 1]
            if not reducible:
                raise RuntimeError('MILP-free packer cannot fit one replica of every function')
            penalty = lambda f: (1.0 / max(int(req[f]), 1), int(f))
            fitting = []
            for f in reducible:
                trial = counts.copy()
                trial[f] -= 1
                candidate, candidate_method = pack(trial)
                if candidate is not None:
                    fitting.append((penalty(f), f, candidate, candidate_method))
            if fitting:
                _, f, layout, method = min(fitting, key=lambda x: x[0])
                counts[f] -= 1
                break
            f = min(reducible, key=penalty)
            counts[f] -= 1

        if (not np.array_equal(layout.sum(axis=0), counts) or
                (layout @ w > cap + 1e-8).any() or (counts > req).any()):
            raise RuntimeError('MILP-free reconciliation returned an invalid layout')
        info = {'solver': 'direct-pack-with-deterministic-count-trim',
                'packing_method': f'milp-free-{method}',
                'max_total': int(counts.sum()),
                'reduced': np.maximum(req - counts, 0).tolist(),
                'solver_status': None, 'solver_passes': 0, 'deterministic': True,
                'milp_used': False, 'milp_called': False, 'count_cache_hit': False,
                'trim_steps': int(np.maximum(req - counts, 0).sum()),
                'direct_pack_s': time.perf_counter() - started,
                'matrix_build_s': 0.0, 'dynamic_setup_s': 0.0, 'milp_s': 0.0,
                'validation_s': 0.0, 'reconcile_total_s': time.perf_counter() - started}
        return counts, layout, info

    def _repair_budget_remaining(self, states_used):
        if self.global_repair_budget:
            return max(0, self.repair_state_budget - int(states_used))
        return self.repair_state_budget


    @staticmethod
    def _exchange(layout, capacities, weights, queue_work, net, workflows, rates,
                  scores, current, rank, limit=32, steps=4, topk_nodes=None,
                  neighbor_pairs=None, transfer_cache=None, incremental=True):
        """Improve a feasible layout using ranked feasible replica exchanges."""
        profile = {'edge_setup_s': 0.0, 'objective_setup_s': 0.0,
                   'candidate_rank_s': 0.0, 'candidate_score_s': 0.0,
                   'accepted_update_s': 0.0, 'final_audit_s': 0.0}
        a = np.asarray(layout, dtype=int).copy()
        cap, w = np.asarray(capacities), np.asarray(weights)
        edge_setup_started = time.perf_counter()
        edges = []
        for wf, rate in zip(workflows, rates, strict=True):
            for (u, v), size in wf.ss.items():
                key = (id(net), float(size))
                matrix = (transfer_cache[key] if transfer_cache is not None and key in transfer_cache
                          else net.stt_matrix(float(size)))
                edges.append({'f': int(wf.ft[u]), 'g': int(wf.ft[v]),
                              'rate': float(rate), 'stt': matrix})
        profile['edge_setup_s'] = time.perf_counter() - edge_setup_started
        def terms(x):
            q = float(np.sum(queue_work / np.maximum(x, 1)))
            t = 0.0
            for edge in edges:
                f, g, rate, stt = edge['f'], edge['g'], edge['rate'], edge['stt']
                nf, ng = x[:, f].sum(), x[:, g].sum()
                if nf and ng: t += rate * float(x[:, f] @ stt @ x[:, g]) / (nf * ng)
            return q, t
        objective_setup_started = time.perf_counter()
        q0, t0 = terms(a); q0, t0 = max(q0, 1e-9), max(t0, 1e-9)
        def objective(x):
            q, t = terms(x)
            return .5*q/q0 + .5*t/t0 + .01*float(np.abs(x-current).sum())/max(1,int(x.sum()))
        before = objective(a); value = before; accepted=[]; checked=0
        n_nodes = len(cap)
        if neighbor_pairs is not None:
            pairs = neighbor_pairs
        elif topk_nodes is None or int(topk_nodes) >= n_nodes - 1:
            pairs = tuple(combinations(range(n_nodes), 2))
        else:
            k = max(1, int(topk_nodes)); distances = np.asarray(net.h, dtype=float)
            pairs_set = set(); node_ids = np.arange(n_nodes)
            for i in range(n_nodes):
                order = np.lexsort((node_ids, distances[i]))
                nearest = [int(j) for j in order if int(j) != i][:k]
                pairs_set.update((min(i, j), max(i, j)) for j in nearest)
            pairs = tuple(sorted(pairs_set))
        dense_pairs = n_nodes * (n_nodes - 1) // 2
        ranked_candidates = 0
        feasible_candidates = 0
        q_now, t_now = terms(a)
        change_now = float(np.abs(a-current).sum())
        total_replicas = max(1, int(a.sum()))
        edge_state = []
        if incremental:
            for edge in edges:
                f, g, stt = edge['f'], edge['g'], edge['stt']
                left = a[:, f] @ stt
                right = stt @ a[:, g]
                edge_state.append({'left': left, 'right': right,
                                   'numerator': float(left @ a[:, g])})
        profile['objective_setup_s'] = time.perf_counter() - objective_setup_started

        def changed_nodes(i, j, f, g):
            return {f: ((i, -1.0), (j, 1.0)),
                    g: ((j, -1.0), (i, 1.0))}

        def edge_numerator_delta(edge, state, deltas):
            fu, fv, stt = edge['f'], edge['g'], edge['stt']
            du, dv = deltas.get(fu, ()), deltas.get(fv, ())
            delta = sum(sign * state['right'][node] for node, sign in du)
            delta += sum(sign * state['left'][node] for node, sign in dv)
            delta += sum(su * sv * stt[i, j]
                         for i, su in du for j, sv in dv)
            return float(delta)

        for _ in range(steps):
            rank_started = time.perf_counter()
            free = cap - a @ w
            ranked=[]
            for i, j in pairs:
                for f in np.flatnonzero(a[i]):
                    for g in np.flatnonzero(a[j]):
                        if f == g or free[i]+w[f] < w[g]-1e-9 or free[j]+w[g] < w[f]-1e-9: continue
                        if rank == 'transformer':
                            priority = float(scores[j,f]+scores[i,g]-scores[i,f]-scores[j,g])
                        else:
                            priority = float(queue_work[j,f]-queue_work[i,f]+queue_work[i,g]-queue_work[j,g])
                        move=(i,j,int(f),int(g))
                        ranked.append((-priority,move))
            ranked_candidates += len(ranked)
            feasible_candidates = max(feasible_candidates, len(ranked))
            selected = heapq.nsmallest(limit, ranked)
            profile['candidate_rank_s'] += time.perf_counter() - rank_started
            best=None
            score_started = time.perf_counter()
            for _, (i,j,f,g) in selected:
                checked += 1
                if incremental:
                    deltas = changed_nodes(i, j, f, g)
                    dq = sum(float(queue_work[node, fn]) *
                             (1.0 / max(1, int(a[node, fn] + sign)) -
                              1.0 / max(1, int(a[node, fn])))
                             for fn, changes in deltas.items() for node, sign in changes)
                    dt = sum(edge['rate'] * edge_numerator_delta(edge, state, deltas) /
                             (float(a[:, edge['f']].sum()) * float(a[:, edge['g']].sum()))
                             for edge, state in zip(edges, edge_state, strict=True)
                             if a[:, edge['f']].sum() and a[:, edge['g']].sum())
                    dc = sum(abs(int(a[node, fn] + sign - current[node, fn])) -
                             abs(int(a[node, fn] - current[node, fn]))
                             for fn, changes in deltas.items() for node, sign in changes)
                    v = (.5 * (q_now + dq) / q0 + .5 * (t_now + dt) / t0 +
                         .01 * (change_now + dc) / total_replicas)
                    delta_info = (deltas, dq, dt, dc)
                else:
                    x=a.copy(); x[i,f]-=1; x[j,f]+=1; x[j,g]-=1; x[i,g]+=1
                    v=objective(x)
                    delta_info = x
                key=(v,i,j,f,g)
                if v < value-1e-12 and (best is None or key<best[0]): best=(key,delta_info)
            profile['candidate_score_s'] += time.perf_counter() - score_started
            if best is None: break
            value=best[0][0]; accepted.append(list(best[0][1:]))
            if incremental:
                update_started = time.perf_counter()
                deltas, dq, dt, dc = best[1]
                for edge, state in zip(edges, edge_state, strict=True):
                    fu, fv, stt = edge['f'], edge['g'], edge['stt']
                    du, dv = deltas.get(fu, ()), deltas.get(fv, ())
                    state['numerator'] += edge_numerator_delta(edge, state, deltas)
                    if du:
                        state['left'] += sum(sign * stt[node, :] for node, sign in du)
                    if dv:
                        state['right'] += sum(sign * stt[:, node] for node, sign in dv)
                for fn, changes in deltas.items():
                    for node, sign in changes:
                        a[node, fn] += int(sign)
                q_now += dq; t_now += dt; change_now += dc
                profile['accepted_update_s'] += time.perf_counter() - update_started
            else:
                a = best[1]
        audit_started = time.perf_counter()
        exact_after = objective(a)
        profile['final_audit_s'] = time.perf_counter() - audit_started
        return a, {'rank':rank,'before':before,'after':value,'checked':checked,
                   'accepted':accepted,'candidate_pairs':len(pairs),
                   'dense_candidate_pairs':dense_pairs,
                   'ranked_candidates_total':ranked_candidates,
                   'feasible_candidates_per_step_max':feasible_candidates,
                   'exchange_topk_nodes':topk_nodes, 'incremental_scoring':bool(incremental),
                   'incremental_score_error':abs(exact_after-value),
                   'profile_s':profile}

    @staticmethod
    def _queue_relief(work, replicas):
        """Normalized marginal queue-work reduction from one added replica."""
        work = np.asarray(work, dtype=float)
        replicas = np.asarray(replicas, dtype=float)
        relief = work / ((replicas + 1.0) * (replicas + 2.0))
        span = float(np.ptp(relief))
        if span > 1e-12:
            return (relief - float(relief.min())) / span
        return np.zeros_like(relief)

    @staticmethod
    def _improve_fallback(layout, capacities, weights, queue_work, net, workflows,
                          current, max_steps=64):
        """Improve a feasible count-preserving packing with bounded one-replica moves."""
        out = np.asarray(layout, dtype=int).copy()
        cap = np.asarray(capacities, dtype=float)
        w = np.asarray(weights, dtype=float)
        def objective(a):
            # Queue-work proxy plus expected dependency transfer cost.
            q = np.sum(np.asarray(queue_work) / np.maximum(a, 1.0))
            loc = 0.0
            for wf in workflows:
                for (u, v), size in wf.ss.items():
                    fu, fv = int(wf.ft[u]), int(wf.ft[v])
                    nu, nv = int(a[:, fu].sum()), int(a[:, fv].sum())
                    if nu and nv:
                        loc += float(size) * float(a[:, fu] @ net.h @ a[:, fv]) / (nu * nv)
            return float(q + loc)
        score = objective(out)
        for _ in range(max_steps):
            best = None
            for f in range(out.shape[1]):
                for src in np.flatnonzero(out[:, f] > 0):
                    for dst in range(out.shape[0]):
                        if dst == src or cap[dst] - float(out[dst] @ w) < w[f] - 1e-9:
                            continue
                        cand = out.copy(); cand[src, f] -= 1; cand[dst, f] += 1
                        value = objective(cand)
                        key = (value, f, int(src), dst)
                        if value < score - 1e-10 and (best is None or key < best[0]):
                            best = (key, cand)
            if best is None: break
            score, out = best[0][0], best[1]
        return out

    @staticmethod
    def _joint_refine(layout, capacities, weights, queue_work, net, workflows,
                      workflow_rates, max_steps=8, max_evaluations=256):
        """Count-preserving whole-layout search for queue work + HOST-1 transfer."""
        out = np.asarray(layout, dtype=int).copy()
        cap, w = np.asarray(capacities, float), np.asarray(weights, float)
        edges = []
        for wf, rate in zip(workflows, workflow_rates, strict=True):
            for (u, v), size in wf.ss.items():
                edges.append((int(wf.ft[u]), int(wf.ft[v]), float(rate),
                              net.stt_matrix(float(size))))
        def components(a):
            q = float(np.sum(queue_work / np.maximum(a, 1)))
            tr = 0.0
            for fu, fv, rate, stt in edges:
                cu, cv = int(a[:, fu].sum()), int(a[:, fv].sum())
                if cu and cv:
                    tr += rate * float((a[:, fu] / cu) @ stt @ (a[:, fv] / cv))
            return q, tr
        q0, t0 = components(out)
        q0, t0 = max(q0, 1e-12), max(t0, 1e-12)
        def objective(a):
            q, t = components(a)
            return .5 * q / q0 + .5 * t / t0
        value = objective(out)
        history = []
        evaluations = 0
        for _ in range(max_steps):
            best = None
            exhausted = False
            for f in range(out.shape[1]):
                for src in np.flatnonzero(out[:, f] > 0):
                    for dst in range(out.shape[0]):
                        if dst == src or cap[dst] - float(out[dst] @ w) < w[f] - 1e-9:
                            continue
                        if evaluations >= max_evaluations:
                            exhausted = True
                            break
                        candidate = out.copy(); candidate[src, f] -= 1; candidate[dst, f] += 1
                        evaluations += 1
                        score = objective(candidate)
                        key = (score, f, int(src), dst)
                        if score < value - 1e-12 and (best is None or key < best[0]):
                            best = (key, candidate)
                    if exhausted: break
                if exhausted: break
            if exhausted and best is None: break
            if best is None: break
            value, out = best[0][0], best[1]
            history.append({'objective': value, 'function': best[0][1],
                            'from': best[0][2], 'to': best[0][3]})
        return out, {'before': {'queue_work': q0, 'transfer_s': t0},
                     'after': dict(zip(('queue_work', 'transfer_s'), components(out))),
                     'normalized_objective': value, 'moves': history,
                     'evaluations': evaluations, 'evaluation_budget': max_evaluations}

    def _reconcile_counts(self, capacities, weights, requested):
        """Find the closest packable count vector, with a feasible node layout.

        Primary objective minimizes the total number of dropped replicas.
        Ties minimize normalized per-function shortfall. A cached exact
        integer solution is reused whenever sizing returns the same counts.
        """
        total_started = time.perf_counter()
        capacities = np.asarray(capacities, dtype=float)
        weights = np.asarray(weights, dtype=float)
        requested = np.asarray(requested, dtype=int)
        if self.milp_free_reconcile:
            return self._reconcile_counts_milp_free(capacities, weights, requested)
        key = (tuple(np.round(capacities, 8)), tuple(np.round(weights, 8)),
               tuple(requested.tolist()))
        count_lookup_started = time.perf_counter()
        if key in self._count_cache:
            counts, layout, info = self._count_cache[key]
            copied = dict(info)
            copied.update({'count_cache_hit': True,
                           'milp_called': False,
                           'count_lookup_s': time.perf_counter() - count_lookup_started,
                           'direct_pack_s': 0.0, 'matrix_build_s': 0.0, 'dynamic_setup_s': 0.0,
                           'milp_s': 0.0, 'validation_s': 0.0,
                           'cache_write_s': 0.0,
                           'reconcile_total_s': time.perf_counter() - total_started})
            return counts.copy(), layout.copy(), copied
        count_lookup_s = time.perf_counter() - count_lookup_started
        n_nodes, n_funcs = len(capacities), len(weights)
        n_vars = n_nodes * n_funcs
        direct_started = time.perf_counter()
        direct_result = self._pack_requested_direct(capacities, weights, requested)
        direct_pack_s = time.perf_counter() - direct_started
        direct_method = None if direct_result is None else direct_result[1]
        direct_layout = None if direct_result is None else direct_result[0]
        if direct_layout is None and len(weights) == 2:
            direct_started = time.perf_counter()
            direct_layout = self._pack_two_function_dp(capacities, weights, requested)
            direct_pack_s += time.perf_counter() - direct_started
            if direct_layout is not None:
                direct_method = 'two-function-dp'
        if direct_layout is not None:
            validation_started = time.perf_counter()
            counts = requested.copy()
            if (not np.array_equal(direct_layout.sum(axis=0), counts) or
                    (direct_layout @ weights > capacities + 1e-8).any()):
                raise RuntimeError('direct count packer failed reconciliation validation')
            info = {'solver': f'deterministic-{direct_method}',
                    'max_total': int(counts.sum()), 'reduced': [0] * n_funcs,
                    'solver_status': None, 'solver_passes': 0,
                    'deterministic': True,
                    'fulfilled_fraction_score': float(np.dot(1.0 / np.maximum(requested, 1), counts)),
                    'packing_method': f'direct-{direct_method}',
                    'milp_used': False, 'milp_called': False,
                    'count_cache_hit': False, 'count_lookup_s': count_lookup_s,
                    'direct_pack_s': direct_pack_s, 'matrix_build_s': 0.0,
                    'dynamic_setup_s': 0.0, 'milp_s': 0.0,
                    'validation_s': time.perf_counter() - validation_started}
            cache_started = time.perf_counter()
            self._count_cache[key] = (counts.copy(), direct_layout.copy(), dict(info))
            info['cache_write_s'] = time.perf_counter() - cache_started
            info['reconcile_total_s'] = time.perf_counter() - total_started
            self._count_cache[key] = (counts.copy(), direct_layout.copy(), dict(info))
            return counts, direct_layout, info
        matrix_key = (tuple(np.round(capacities, 8)), tuple(np.round(weights, 8)))
        matrix_build_s = 0.0
        if self.cache_reconcile_matrix and matrix_key in self._reconcile_matrix_cache:
            structure = self._reconcile_matrix_cache[matrix_key]
        else:
            structure = self._build_reconcile_structure(capacities, weights)
            matrix_build_s = structure['build_s']
            if self.cache_reconcile_matrix:
                self._reconcile_matrix_cache[matrix_key] = structure
        dynamic_started = time.perf_counter()
        upper = np.concatenate((capacities, requested.astype(float)))
        constraints = LinearConstraint(structure['matrix'], structure['lower'], upper)
        bounds = Bounds(np.zeros(n_vars), np.tile(requested, n_nodes))
        # One lexicographic MILP replaces three sequential solves. A gain of
        # one replica dominates the maximum possible fairness-score change;
        # among equal totals, maximize each function's fulfilled fraction.
        priority_by_function = 1.0 / np.maximum(requested, 1)
        priority = np.tile(priority_by_function, n_nodes)
        total_priority = float(n_funcs + 1)
        objective = -(total_priority + priority)
        dynamic_setup_s = time.perf_counter() - dynamic_started
        options = {} if self.deterministic_reconcile else {'time_limit': 2.0}
        solve_started = time.perf_counter()
        solved = milp(objective, integrality=structure['integrality'], bounds=bounds,
                      constraints=constraints, options=options)
        milp_s = time.perf_counter() - solve_started
        if solved.x is None:
            raise RuntimeError(f'count reconciliation found no feasible incumbent: {solved.message}')
        if self.deterministic_reconcile and solved.status != 0:
            raise RuntimeError(f'deterministic count reconciliation was not optimal: {solved.message}')
        validation_started = time.perf_counter()
        chosen = solved.x
        max_total = int(np.rint(chosen).sum())
        layout = np.rint(chosen).astype(int).reshape(n_nodes, n_funcs)
        counts = layout.sum(axis=0)
        if ((layout @ weights > capacities + 1e-8).any() or
                (counts > requested).any() or int(counts.sum()) != max_total):
            raise RuntimeError('count reconciliation returned an invalid packed layout')
        info = {'solver': 'scipy-highs-milp-single-pass', 'max_total': max_total,
                'reduced': np.maximum(requested - counts, 0).tolist(),
                'solver_status': int(solved.status), 'solver_passes': 1,
                'deterministic': self.deterministic_reconcile,
                'fulfilled_fraction_score': float(np.dot(priority_by_function, counts)),
                'packing_method': 'milp-fallback', 'milp_used': True,
                'milp_called': True, 'direct_pack_s': direct_pack_s,
                'count_cache_hit': False, 'count_lookup_s': count_lookup_s,
                'matrix_build_s': matrix_build_s, 'dynamic_setup_s': dynamic_setup_s,
                'milp_s': milp_s, 'validation_s': time.perf_counter() - validation_started}
        cache_started = time.perf_counter()
        self._count_cache[key] = (counts.copy(), layout.copy(), dict(info))
        info['cache_write_s'] = time.perf_counter() - cache_started
        info['reconcile_total_s'] = time.perf_counter() - total_started
        return counts, layout, info

    @staticmethod
    def _repair_one(allocation, free, target_f, weights, scores, *,
                    max_moves, state_budget):
        """Repack the target plus up to ``max_moves`` selected replicas.

        Selected replicas may be removed together and reinserted as a small
        bounded exchange. This handles fragmented layouts with no individually
        free destination. A fixed node-expansion budget bounds online work.
        """
        if max_moves <= 0 or state_budget <= 0:
            return None, 0
        n_nodes, n_funcs = allocation.shape
        capacities = allocation @ weights + free
        explored = 0
        # A repair must free enough room on the *target* node. The old search
        # enumerated every node/function pair first, so the budget was spent
        # long before it reached useful exchanges. Build candidates only from
        # nodes that can accept the blocked replica after the removal.
        candidates = []
        generated = 0
        target_nodes = sorted(range(n_nodes),
                              key=lambda k: (-float(scores[k, target_f]),
                                             max(0.0, float(weights[target_f] - free[k])), k))
        for target_node in target_nodes:
            local = [(int(f), target_node) for f in range(n_funcs)
                     for _ in range(int(allocation[target_node, f]))]
            need = max(0.0, float(weights[target_f] - free[target_node]))
            for n_remove in range(1, min(max_moves, len(local)) + 1):
                for indices in combinations_with_replacement(range(len(local)), n_remove):
                    if generated >= state_budget:
                        break
                    generated += 1
                    if any(indices.count(i) > allocation[target_node, local[i][0]]
                           for i in set(indices)):
                        continue
                    subset = tuple(local[i] for i in indices)
                    released = sum(float(weights[f]) for f, _ in subset)
                    if released + 1e-9 < need:
                        continue
                    # Prefer the fewest removals and the least valuable
                    # current placements; deterministic node/function ties.
                    penalty = sum(float(scores[node, f]) for f, node in subset)
                    candidates.append((n_remove, penalty, target_node, subset))
                if generated >= state_budget:
                    break
            if generated >= state_budget:
                break
        candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
        for _, _, target_node, subset in candidates:
                if generated + explored >= state_budget:
                    return None, generated + explored
                explored += 1
                base = allocation.copy()
                room = free.copy()
                for f, src in subset:
                    base[src, f] -= 1
                    room[src] += weights[f]
                pending = [(int(target_f), -1, True)] + [(f, src, False) for f, src in subset]
                if sum(weights[f] for f, _, _ in pending) > room.sum() + 1e-8:
                    continue
                # Put the largest pending replicas first to prune infeasible
                # branches early. The root target gets priority on equal size.
                pending.sort(key=lambda item: (-weights[item[0]], not item[2], item[0], item[1]))
                seen = set()

                def pack(index, layout, avail, destinations):
                    nonlocal explored
                    if index == len(pending):
                        moved = sum(dst != origin for (_, origin, is_target), dst
                                    in zip(pending, destinations) if not is_target)
                        if moved == 0 or moved > max_moves:
                            return None
                        if (layout @ weights > capacities + 1e-8).any():
                            return None
                        return layout, avail, moved, destinations
                    if generated + explored >= state_budget:
                        return None
                    state_key = (index, layout.tobytes(), tuple(destinations))
                    if state_key in seen:
                        return None
                    seen.add(state_key)
                    explored += 1
                    f, origin, _ = pending[index]
                    nodes = np.flatnonzero(avail >= weights[f] - 1e-9)
                    nodes = sorted(map(int, nodes), key=lambda node: (-float(scores[node, f]), node))
                    for node in nodes:
                        next_layout = layout.copy()
                        next_room = avail.copy()
                        next_layout[node, f] += 1
                        next_room[node] -= weights[f]
                        found = pack(index + 1, next_layout, next_room, destinations + (node,))
                        if found is not None:
                            return found
                    return None

                # Destination tracking is aligned with the sorted pending list.
                found = pack(0, base, room, ())
                if found is not None:
                    result, remaining, moved, destinations = found
                    target_index = next(i for i, item in enumerate(pending) if item[2])
                    node = int(destinations[target_index])
                    if node >= 0:
                        return (result, remaining, node, moved), generated + explored
        return None, generated + explored

    @torch.no_grad()
    def __call__(self, sim):
        _, workflow_rates = sim.adjuster.forecast(sim)
        function_rates = np.zeros(sim.F)
        for workflow, rate in zip(sim.sc.workflows, workflow_rates):
            for f in workflow.ft:
                function_rates[f] += rate
        demand = function_rates * sim.exec_time
        provider = getattr(self, 'count_provider', None)
        requested_counts = (np.asarray(provider(sim), dtype=int) if provider else
                            sizing_counts(sim.sc, demand, sim.adjuster.util_cap,
                                          bool(sim.adjuster.churn.get('elastic'))))
        current = sim.cnt.T.copy()
        reconcile_started = time.perf_counter()
        if self.reconcile_counts:
            counts, feasible_layout, count_info = self._reconcile_counts(
                sim.sc.ecc, sim.sc.fw, requested_counts)
        else:
            counts, feasible_layout = requested_counts.copy(), current.copy()
            count_info = {'solver': 'disabled', 'max_total': int(counts.sum()),
                          'reduced': [0] * sim.F, 'solver_status': None}
        reconcile_seconds = time.perf_counter() - reconcile_started
        snapshot_started = time.perf_counter()
        row = snapshot(sim, current, current, workflow_rates, function_rates)
        snapshot_seconds = time.perf_counter() - snapshot_started
        row['target_counts'] = counts.tolist()
        # busy_until is a simulated future outcome, so expose nominal work only.
        for node in row['containers']:
            for token in node:
                f, state = int(token[0]), int(token[1])
                token[2] = float(sim.exec_time[f] if state == 2 else sim.cold_start[f] if state == 1 else 0.)
        feature_started = time.perf_counter()
        sample = features(row)
        feature_seconds = time.perf_counter() - feature_started
        model_started = time.perf_counter()
        scores = self.model(sample, torch.as_tensor(current, dtype=torch.float32),
                            sparse_graph_k=self.sparse_graph_k,
                            sparse_graph_neighbors=self._graph_neighbor_ids).cpu().numpy()
        model_seconds = time.perf_counter() - model_started
        if scores.shape != current.shape or not np.isfinite(scores).all():
            raise ValueError('Invalid transformer scores')
        allocation = np.zeros_like(current)
        free = np.asarray(sim.sc.ecc, dtype=float).copy()
        model_scores = scores
        queue_work = None
        queue_work_seconds = 0.0
        if self.stable_queue:
            queue_work_started = time.perf_counter()
            # Current service backlog gives a marginal benefit to placing the
            # next replica where it can relieve more queued/running work.
            queue_work = np.zeros_like(current, dtype=float)
            for k in range(sim.N):
                for f in range(sim.F):
                    queue_work[k, f] = len(sim.queue[k][f]) * float(sim.exec_time[f])
                    # Do not read busy_until: it exposes the simulator's exact
                    # future completion time. Estimate each running job with
                    # the nominal service time available to the controller.
                    for ins in sim.inst[k][f]:
                        if ins.run is not None:
                            queue_work[k, f] += float(sim.exec_time[f])
            # Normalize the model's scale per function so queue relief and
            # retention have fixed, interpretable weights.
            lo = scores.min(axis=0, keepdims=True)
            span = scores.max(axis=0, keepdims=True) - lo
            model_scores = np.divide(scores - lo, span, out=np.zeros_like(scores), where=span > 1e-12)
            queue_work_seconds = time.perf_counter() - queue_work_started
        if self.exchange_rank is not None:
            start_layout = current if (np.array_equal(current.sum(axis=0), counts) and
                                        (current @ sim.sc.fw <= sim.sc.ecc + 1e-8).all()) else feasible_layout
            allocation, detail = self._exchange(start_layout, sim.sc.ecc, sim.sc.fw,
                queue_work, sim.net, sim.sc.workflows, workflow_rates, model_scores,
                current, self.exchange_rank, topk_nodes=self.exchange_topk,
                neighbor_pairs=self._exchange_pairs, transfer_cache=self._transfer_cache,
                incremental=True)
            if not np.array_equal(allocation.sum(axis=0), counts) or (allocation @ sim.sc.fw > sim.sc.ecc + 1e-8).any():
                raise RuntimeError('exchange produced invalid layout')
            self.decisions.append({'fallback': False, 'requested': requested_counts.tolist(),
                'feasible_counts': counts.tolist(), 'shortfall': count_info['reduced'],
                'count_reconciliation': count_info, 'reconcile_seconds': reconcile_seconds,
                'snapshot_seconds': snapshot_seconds, 'feature_seconds': feature_seconds,
                'model_seconds': model_seconds, 'queue_work_seconds': queue_work_seconds,
                'exchange': detail,
                'sparse_graph_k': self.sparse_graph_k,
                'topology_prepare_s': self.topology_prepare_s})
            return allocation
        if self.retain_locality:
            for f in range(sim.F):
                remaining = int(counts[f])
                keep_scores = model_scores[:, f].copy()
                if self.stable_queue:
                    relief = self._queue_relief(queue_work[:, f], current[:, f])
                    keep_scores += self.queue_weight * relief
                    keep_scores += self.retention_bonus * (current[:, f] > 0)
                for node in np.argsort(-keep_scores, kind='stable'):
                    kept = min(remaining, int(current[node, f]))
                    allocation[node, f] = kept
                    free[node] -= kept * sim.sc.fw[f]
                    remaining -= kept
            if (free < -1e-8).any():
                raise ValueError('retained allocation exceeds capacity')
        joint_detail = None
        repair_moves = 0
        repair_states = 0
        for f in sorted(range(sim.F), key=lambda i: (-sim.sc.fw[i], i)):
            for _ in range(int(counts[f] - allocation[:, f].sum())):
                feasible = np.flatnonzero(free >= sim.sc.fw[f] - 1e-9)
                if not len(feasible):
                    remaining_budget = self._repair_budget_remaining(repair_states)
                    if remaining_budget:
                        repaired, explored = self._repair_one(
                            allocation, free, f, np.asarray(sim.sc.fw, dtype=float),
                            scores, max_moves=self.max_repair_moves,
                            state_budget=remaining_budget)
                    else:
                        repaired, explored = None, 0
                    repair_states += explored
                    if repaired is None:
                        # The count solver's exact layout is a guaranteed
                        # feasible fallback; unlike returning the old layout,
                        # it still realizes the reconciled target counts.
                        fallback_layout = feasible_layout
                        if self.improve_fallback:
                            fallback_layout = self._improve_fallback(
                                feasible_layout, sim.sc.ecc, sim.sc.fw, queue_work,
                                sim.net, sim.sc.workflows, current)
                        fallback_joint = None
                        if self.joint_objective:
                            fallback_layout, fallback_joint = self._joint_refine(
                                fallback_layout, sim.sc.ecc, sim.sc.fw, queue_work,
                                sim.net, sim.sc.workflows, workflow_rates)
                        actual = fallback_layout.sum(axis=0).astype(int)
                        self.decisions.append({'fallback': True, 'requested': requested_counts.tolist(),
                                               'feasible_counts': counts.tolist(),
                                               'shortfall': count_info['reduced'],
                                               'repair_moves': repair_moves,
                                               'repair_states': repair_states,
                                               'repair_budget_scope': ('decision' if self.global_repair_budget else 'attempt'),
                                               'repair_state_budget': self.repair_state_budget,
                                               'joint_objective': fallback_joint,
                                               'target_shortfall': np.maximum(counts - actual, 0).tolist(),
                                               'fallback_reason': 'repair_budget_exhausted; used feasible reconciled layout',
                                               'count_reconciliation': count_info})
                        return fallback_layout if self.reconcile_counts else current
                    allocation, free, _, moved = repaired
                    repair_moves += moved
                    continue
                candidate_scores = model_scores[feasible, f].astype(float)
                if self.stable_queue:
                    m = allocation[feasible, f].astype(float)
                    relief = self._queue_relief(queue_work[feasible, f], m)
                    candidate_scores += self.queue_weight * relief
                    candidate_scores += self.retention_bonus * (current[feasible, f] > 0)
                if self.retain_locality:
                    span = np.ptp(candidate_scores)
                    candidate_scores = (candidate_scores - candidate_scores.min()) / span if span > 1e-12 else np.zeros_like(candidate_scores)
                    proximity = np.zeros(len(feasible))
                    for workflow in sim.sc.workflows:
                        for (u, v), size in workflow.ss.items():
                            fu, fv = int(workflow.ft[u]), int(workflow.ft[v])
                            other = fv if fu == f else fu if fv == f else None
                            if other is not None and allocation[:, other].sum():
                                proximity -= float(size) * (sim.net.h[feasible] @ allocation[:, other]) / allocation[:, other].sum()
                    pspan = np.ptp(proximity)
                    if pspan > 1e-12:
                        candidate_scores += .5 * (proximity - proximity.min()) / pspan
                node = int(feasible[np.argmax(candidate_scores)])
                allocation[node, f] += 1
                free[node] -= sim.sc.fw[f]
        if self.joint_objective:
            allocation, joint_detail = self._joint_refine(
                allocation, sim.sc.ecc, sim.sc.fw, queue_work, sim.net,
                sim.sc.workflows, workflow_rates)
        actual = allocation.sum(axis=0).astype(int)
        if (actual != counts).any() or (allocation < 0).any() or (allocation @ sim.sc.fw > sim.sc.ecc + 1e-8).any():
            self.decisions.append({'fallback': True, 'requested': requested_counts.tolist(),
                                   'feasible_counts': counts.tolist(),
                                   'shortfall': count_info['reduced'],
                                   'repair_moves': repair_moves, 'repair_states': repair_states,
                                   'repair_budget_scope': ('decision' if self.global_repair_budget else 'attempt'),
                                   'repair_state_budget': self.repair_state_budget,
                                   'joint_objective': joint_detail,
                                   'target_shortfall': np.maximum(counts - actual, 0).tolist(),
                                   'count_reconciliation': count_info,
                                   'validation_failed': True})
            return feasible_layout if self.reconcile_counts else current
        self.decisions.append({'fallback': False, 'requested': requested_counts.tolist(),
                               'feasible_counts': counts.tolist(),
                               'shortfall': count_info['reduced'],
                               'repair_moves': repair_moves, 'repair_states': repair_states,
                               'repair_budget_scope': ('decision' if self.global_repair_budget else 'attempt'),
                               'repair_state_budget': self.repair_state_budget,
                               'joint_objective': joint_detail,
                               'target_shortfall': [0] * sim.F,
                               'count_reconciliation': count_info})
        return allocation
