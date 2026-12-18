"""Live, masked Graph--Set D3QN scorer for F7's existing route callbacks."""
from __future__ import annotations

from collections import Counter, defaultdict
from time import perf_counter

import numpy as np
import torch

from .modrl_d3qn import (CANDIDATE_FEATURES, EDGE_FEATURES, FUNCTION_FEATURES,
                         NODE_FEATURES, NODE_FUNCTION_FEATURES, TASK_FEATURES,
                         D3QNTransition, ObservationNormalizer,
                         RouterObservation, freeze_observation)
from .solution import BUSY, COLD, IDLE


TASK_UNREADY, TASK_TRANSFERRING, TASK_QUEUED, TASK_RUNNING, TASK_COMPLETE = range(5)
TASK_STATUS = (TASK_UNREADY, TASK_TRANSFERRING, TASK_QUEUED,
               TASK_RUNNING, TASK_COMPLETE)


def _log_count(x):
    return float(np.log1p(max(0.0, float(x))))


def _request_plan(request, planned_plan=None):
    plan = planned_plan if planned_plan is not None else getattr(request, "plan", None)
    return plan


def _plan_node(plan, task: int) -> int:
    if plan is None:
        return -1
    if isinstance(plan, dict):
        return int(plan.get(int(task), -1))
    return int(plan[task]) if 0 <= task < len(plan) else -1


def _static_runtime_features(sim, wf):
    """Return immutable scenario/workflow features cached for this Sim.

    Only topology and static profile values are cached. Queue, task progress,
    placements, transfers, reservations, and candidate features are rebuilt at
    every callback from the same live state as before.
    """
    cache = sim.__dict__.setdefault("_modrl_gs_static_feature_cache", {})
    key = id(wf)
    value = cache.get(key)
    if value is not None and value[0] is wf:
        return value[1]

    n_nodes, n_functions = int(sim.N), int(sim.F)
    hosts = np.asarray(sim.net.hosts, dtype=np.int64)
    if hosts.shape != (n_nodes,):
        raise RuntimeError("HOST-1 host map does not match simulator nodes")
    host_equal = hosts[:, None] == hosts[None, :]

    indegree = np.zeros(n_functions, dtype=np.float32)
    outdegree = np.zeros(n_functions, dtype=np.float32)
    for graph in sim.sc.workflows:
        for child in range(graph.n):
            for parent in graph.parents[child]:
                fp, fc = int(graph.ft[parent]), int(graph.ft[child])
                if 0 <= fp < n_functions and 0 <= fc < n_functions:
                    outdegree[fp] += 1.0
                    indegree[fc] += 1.0
    function_features = np.asarray([
        [_log_count(sim.exec_time[f]), _log_count(sim.cold_start[f]),
         float(sim.sc.fw[f]), float(indegree[f]), float(outdegree[f]), 0.0, 0.0]
        for f in range(n_functions)
    ], dtype=np.float32)
    edge_rows = tuple(
        (int(parent), int(child), float(wf.ss[(parent, child)]))
        for parent in range(wf.n) for child in wf.children[parent])
    task_siblings = []
    for task, parents in enumerate(wf.parents):
        siblings = set()
        for parent in parents:
            siblings.update(wf.children[parent])
        siblings.discard(task)
        task_siblings.append(tuple(sorted(map(int, siblings))))

    static = {
        "hosts": hosts,
        "host_equal": host_equal,
        "function_features": function_features,
        "edge_rows": edge_rows,
        "task_siblings": tuple(task_siblings),
        "task_functions": np.asarray(wf.ft, dtype=np.int64),
    }
    cache[key] = (wf, static)
    return static


def build_runtime_observation(sim, *, request, task_id: int, candidates,
                              router=None, planned_plan=None) -> RouterObservation:
    """Construct only observable, decision-time features for one route action."""
    if request is None:
        raise ValueError("online Graph--Set routing requires the current request")
    wf = request.wf
    task_id = int(task_id)
    if not 0 <= task_id < wf.n:
        raise ValueError("current task index is outside the workflow DAG")
    if not candidates:
        raise ValueError("cannot build an observation with no eligible node")
    n_nodes, n_functions = int(sim.N), int(sim.F)
    plan = _request_plan(request, planned_plan)
    if plan is None:
        raise RuntimeError("route callback did not expose its provisional plan")
    if getattr(sim.net, "hosts", None) is None:
        raise RuntimeError("the registered Graph--Set router requires HOST-1 host labels")
    static = _static_runtime_features(sim, wf)
    hosts = static["hosts"]
    host_equal = static["host_equal"]
    edge_rows = static["edge_rows"]
    function_features = static["function_features"].copy()

    # Task status and observed service locations are simulator-maintained;
    # they are read before any action for this callback is applied.
    status = np.asarray(getattr(request, "task_status",
                                [TASK_UNREADY] * wf.n), dtype=np.int64).copy()
    if status.shape != (wf.n,):
        raise RuntimeError("request task-status vector has the wrong length")
    running_age = np.zeros(wf.n, dtype=np.float32)
    if getattr(request, "task_actual_node", None) is not None:
        actual_nodes = np.asarray(request.task_actual_node, dtype=np.int64)
    else:
        actual_nodes = np.full(wf.n, -1, dtype=np.int64)

    reservations = getattr(router, "_reservations", {}) if router is not None else {}
    queued_nodes = getattr(request, "task_queue_node", None)
    starts = getattr(request, "task_start_time", None)
    current_locations = {}
    for task, task_state in enumerate(status):
        node = -1
        if task_state == TASK_RUNNING:
            node = int(actual_nodes[task])
            if starts is not None and starts[task] >= 0:
                running_age[task] = max(0.0, float(sim.now - starts[task]))
        elif task_state == TASK_QUEUED and queued_nodes is not None:
            node = int(queued_nodes[task])
        if 0 <= node < n_nodes:
            current_locations[task] = node
    reservation_locations = {}
    for key, row in reservations.items():
        if (isinstance(key, tuple) and len(key) == 3 and key[0] == "enqueue" and
                0 <= int(row[1]) < n_nodes):
            reservation_locations[(int(key[1]), int(key[2]))] = int(row[1])
    # Compact DAG-progress features: one-hot status, observed execution age,
    # remaining-parent fraction, sibling completion, parent completion, and
    # current request age. Request age is observable and relevant to the
    # tail-excess reward; absolute wall-clock time is deliberately excluded.
    # Absolute host labels are intentionally excluded; locality is relational.
    task_features = np.zeros((wf.n, TASK_FEATURES), dtype=np.float32)
    planned_nodes = np.asarray([_plan_node(plan, t) for t in range(wf.n)],
                               dtype=np.int64)
    for task in range(wf.n):
        known = current_locations.get(task)
        if known is not None:
            planned_nodes[task] = int(known)
        reserved = reservation_locations.get((int(request.id), task))
        if reserved is not None:
            planned_nodes[task] = int(reserved)
    for task in range(wf.n):
        s = int(status[task])
        if s not in TASK_STATUS:
            s = TASK_UNREADY
        task_features[task, s] = 1.0
        task_features[task, 5] = _log_count(running_age[task])
        parents = wf.parents[task]
        pending = int(request.pending[task]) if hasattr(request, "pending") else len(parents)
        total_inputs = max(1, len(parents))
        task_features[task, 6] = min(1.0, max(0.0, pending / total_inputs))
        siblings = static["task_siblings"][task]
        task_features[task, 7] = (sum(status[x] == TASK_COMPLETE for x in siblings) / len(siblings)
                                   if siblings else 0.0)
        task_features[task, 8] = (sum(status[p] == TASK_COMPLETE for p in parents) / len(parents)
                                  if parents else 1.0)
        task_features[task, 9] = _log_count(max(0.0, float(sim.now - request.t_arr)))

    edge_index_rows, edge_feature_rows = [], []
    for parent, child, size in edge_rows:
        src_node = (int(actual_nodes[parent]) if 0 <= int(actual_nodes[parent]) < n_nodes else
                    int(planned_nodes[parent]) if parent < len(planned_nodes) else -1)
        dst_node = int(planned_nodes[child]) if child < len(planned_nodes) else -1
        valid = 0 <= src_node < n_nodes and 0 <= dst_node < n_nodes
        same_host = float(valid and hosts[src_node] == hosts[dst_node])
        transfer_s = (float(sim.net.stt(size, src_node, dst_node)) if valid else 0.0)
        edge_index_rows.append((parent, child))
        edge_feature_rows.append([_log_count(size), _log_count(transfer_s), same_host,
                                  float(status[parent] == TASK_COMPLETE)])
    if edge_index_rows:
        edge_index = np.asarray(edge_index_rows, dtype=np.int64).T
        edge_features = np.asarray(edge_feature_rows, dtype=np.float32)
    else:
        edge_index = np.empty((2, 0), dtype=np.int64)
        edge_features = np.empty((0, EDGE_FEATURES), dtype=np.float32)

    unfinished = np.zeros((n_functions, n_nodes), dtype=np.float32)
    near_ready = np.zeros_like(unfinished)
    running_by_fn_node = np.zeros_like(unfinished)
    unfinished_age_sum = np.zeros_like(unfinished)
    unfinished_age_count = np.zeros_like(unfinished)
    unfinished_age_max = np.zeros_like(unfinished)
    unassigned = np.zeros(n_functions, dtype=np.float32)
    unassigned_age_sum = np.zeros(n_functions, dtype=np.float32)
    unassigned_age_max = np.zeros(n_functions, dtype=np.float32)
    active_requests = getattr(sim, "active_requests", None)
    if active_requests is None:
        all_requests = (request,)
    elif int(request.id) in active_requests:
        all_requests = tuple(active_requests.values())
    else:
        all_requests = (*active_requests.values(), request)

    # Flatten active task state once, then aggregate with NumPy's indexed
    # operations. The old nested Python loop revisited every unfinished task
    # for every routing decision; at MapReduce load this grew with the number
    # of simultaneous requests. The calculation below preserves request and
    # task order for float32 age accumulation and keeps the same masks and
    # node-resolution precedence (plan -> running/queued location -> pending
    # enqueue reservation).
    function_parts, status_parts, pending_parts = [], [], []
    node_parts, age_parts = [], []
    offsets, request_lengths = {}, {}
    offset = 0
    for req in all_requests:
        req_plan = plan if req.id == request.id else getattr(req, "plan", None)
        task_count = int(req.wf.n)
        req_status = np.asarray(getattr(
            req, "task_status", [TASK_UNREADY] * task_count), dtype=np.int64)
        if req_status.shape != (task_count,):
            fitted = np.full(task_count, TASK_UNREADY, dtype=np.int64)
            fitted[:min(task_count, req_status.size)] = req_status.reshape(-1)[:task_count]
            req_status = fitted
        req_functions = np.asarray(req.wf.ft, dtype=np.int64)
        if req_functions.shape != (task_count,):
            raise RuntimeError("workflow task-function vector has the wrong length")
        if isinstance(req_plan, dict):
            req_nodes = np.asarray([_plan_node(req_plan, task)
                                    for task in range(task_count)], dtype=np.int64)
        elif req_plan is None:
            req_nodes = np.full(task_count, -1, dtype=np.int64)
        else:
            candidate_nodes = np.asarray(req_plan, dtype=np.int64)
            if candidate_nodes.shape == (task_count,):
                req_nodes = candidate_nodes.copy()
            else:
                req_nodes = np.asarray([_plan_node(req_plan, task)
                                        for task in range(task_count)], dtype=np.int64)
        req_actual = getattr(req, "task_actual_node", None)
        req_queued = getattr(req, "task_queue_node", None)
        if req_actual is None:
            actual_nodes_for_req = np.full(task_count, -1, dtype=np.int64)
        else:
            actual_nodes_for_req = np.asarray(req_actual, dtype=np.int64).reshape(-1)
            if actual_nodes_for_req.size != task_count:
                fitted = np.full(task_count, -1, dtype=np.int64)
                fitted[:min(task_count, actual_nodes_for_req.size)] = \
                    actual_nodes_for_req[:task_count]
                actual_nodes_for_req = fitted
        if req_queued is None:
            queued_nodes_for_req = np.full(task_count, -1, dtype=np.int64)
        else:
            queued_nodes_for_req = np.asarray(req_queued, dtype=np.int64).reshape(-1)
            if queued_nodes_for_req.size != task_count:
                fitted = np.full(task_count, -1, dtype=np.int64)
                fitted[:min(task_count, queued_nodes_for_req.size)] = \
                    queued_nodes_for_req[:task_count]
                queued_nodes_for_req = fitted
        running_mask = req_status == TASK_RUNNING
        actual_valid = (actual_nodes_for_req >= 0) & (actual_nodes_for_req < n_nodes)
        req_nodes[running_mask & actual_valid] = actual_nodes_for_req[running_mask & actual_valid]
        queued_mask = req_status == TASK_QUEUED
        queued_valid = (queued_nodes_for_req >= 0) & (queued_nodes_for_req < n_nodes)
        req_nodes[queued_mask & queued_valid] = queued_nodes_for_req[queued_mask & queued_valid]

        request_age = _log_count(max(0.0, float(sim.now - req.t_arr)))
        if hasattr(req, "pending"):
            req_pending = np.asarray(req.pending, dtype=np.int64).reshape(-1)
            if req_pending.size != task_count:
                fitted = np.fromiter((len(req.wf.parents[task])
                                      for task in range(task_count)), dtype=np.int64,
                                     count=task_count)
                fitted[:min(task_count, req_pending.size)] = req_pending[:task_count]
                req_pending = fitted
        else:
            req_pending = np.fromiter((len(req.wf.parents[task])
                                       for task in range(task_count)), dtype=np.int64,
                                      count=task_count)
        function_parts.append(req_functions)
        status_parts.append(req_status)
        pending_parts.append(req_pending)
        node_parts.append(req_nodes)
        # Preserve the original scalar's float64 value until each addition to
        # the float32 aggregate. Rounding each request age to float32 first
        # changes accumulated mean-age features by a few ULPs.
        age_parts.append(np.full(task_count, request_age, dtype=np.float64))
        offsets[int(req.id)] = offset
        request_lengths[int(req.id)] = task_count
        offset += task_count

    all_functions = np.concatenate(function_parts)
    all_status = np.concatenate(status_parts)
    all_pending = np.concatenate(pending_parts)
    all_nodes = np.concatenate(node_parts)
    all_ages = np.concatenate(age_parts)
    # Enqueue reservations override the planned location for every affected
    # task, matching the prior per-task lookup exactly.
    for (request_id, task), node in reservation_locations.items():
        start = offsets.get(int(request_id))
        if start is not None and 0 <= int(task) < request_lengths[int(request_id)]:
            all_nodes[start + int(task)] = int(node)

    unfinished_mask = all_status != TASK_COMPLETE
    valid_node = (all_nodes >= 0) & (all_nodes < n_nodes)
    assigned_mask = unfinished_mask & valid_node
    unassigned_mask = unfinished_mask & ~valid_node
    flat_index = all_functions[assigned_mask] * n_nodes + all_nodes[assigned_mask]
    n_cells = n_functions * n_nodes
    unfinished[:] = np.bincount(flat_index, minlength=n_cells).reshape(
        n_functions, n_nodes).astype(np.float32)
    unfinished_age_count[:] = unfinished
    age_sum_flat = unfinished_age_sum.reshape(-1)
    age_max_flat = unfinished_age_max.reshape(-1)
    np.add.at(age_sum_flat, flat_index, all_ages[assigned_mask])
    np.maximum.at(age_max_flat, flat_index, all_ages[assigned_mask])
    near_mask = assigned_mask & (all_pending <= 1)
    near_index = all_functions[near_mask] * n_nodes + all_nodes[near_mask]
    near_ready[:] = np.bincount(near_index, minlength=n_cells).reshape(
        n_functions, n_nodes).astype(np.float32)
    running_mask = assigned_mask & (all_status == TASK_RUNNING)
    running_index = all_functions[running_mask] * n_nodes + all_nodes[running_mask]
    running_by_fn_node[:] = np.bincount(running_index, minlength=n_cells).reshape(
        n_functions, n_nodes).astype(np.float32)
    unassigned[:] = np.bincount(all_functions[unassigned_mask],
                                minlength=n_functions).astype(np.float32)
    np.add.at(unassigned_age_sum, all_functions[unassigned_mask],
              all_ages[unassigned_mask])
    np.maximum.at(unassigned_age_max, all_functions[unassigned_mask],
                  all_ages[unassigned_mask])

    for function in range(n_functions):
        count = float(unassigned[function])
        if count:
            function_features[function, 5] = _log_count(
                unassigned_age_sum[function] / count)
            function_features[function, 6] = unassigned_age_max[function]

    reservations = getattr(router, "_reservations", {}) if router is not None else {}
    temporary = getattr(router, "_temporary", ()) if router is not None else ()
    incoming = np.zeros((n_functions, n_nodes), dtype=np.float32)
    earliest = np.full((n_functions, n_nodes), np.inf, dtype=np.float32)
    for row in reservations.values():
        f, node, eta = int(row[0]), int(row[1]), float(row[2])
        if 0 <= f < n_functions and 0 <= node < n_nodes:
            incoming[f, node] += 1.0
            earliest[f, node] = min(earliest[f, node], max(0.0, eta - float(sim.now)))
    for f, node, eta in temporary:
        f, node = int(f), int(node)
        if 0 <= f < n_functions and 0 <= node < n_nodes:
            incoming[f, node] += 1.0
            earliest[f, node] = min(earliest[f, node], max(0.0, float(eta) - float(sim.now)))

    # Count replica states in one pass over the containers. The former code
    # rescanned every container on a node once per function to calculate
    # `converting_in`; under a busy MapReduce trace that made feature building
    # O(functions × containers) at every route callback. These are integer
    # counts, so the one-pass accumulation is exactly equivalent to the old
    # sums and does not change any observation field.
    replica_counts = np.zeros((n_nodes, n_functions, 5), dtype=np.int64)
    (COUNT_IDLE, COUNT_BUSY, COUNT_COLD,
     COUNT_CONVERTING_OUT, COUNT_CONVERTING_IN) = range(5)
    for node in range(n_nodes):
        for source_function, instances in enumerate(sim.inst[node]):
            for instance in instances:
                target_function = instance.swap_to
                if target_function is not None:
                    replica_counts[node, source_function, COUNT_CONVERTING_OUT] += 1
                    target_function = int(target_function)
                    if 0 <= target_function < n_functions:
                        replica_counts[node, target_function, COUNT_CONVERTING_IN] += 1
                elif instance.state == IDLE and instance.run is None:
                    replica_counts[node, source_function, COUNT_IDLE] += 1
                elif instance.state == BUSY:
                    replica_counts[node, source_function, COUNT_BUSY] += 1
                elif instance.state == COLD:
                    replica_counts[node, source_function, COUNT_COLD] += 1

    node_function_features = np.zeros((n_nodes, n_functions, NODE_FUNCTION_FEATURES), dtype=np.float32)
    node_features = np.zeros((n_nodes, NODE_FEATURES), dtype=np.float32)
    for node in range(n_nodes):
        ecc = max(float(sim.sc.ecc[node]), 1e-9)
        esc = max(float(sim.esc[node]), 1e-9)
        node_features[node] = [
            max(0.0, float(sim.sc.ecc[node] - sim.weighted_used(node))) / ecc,
            max(0.0, float(sim.esc[node] - sim.storage_used[node])) / esc,
        ]
        for function in range(n_functions):
            idle = int(replica_counts[node, function, COUNT_IDLE])
            busy = int(replica_counts[node, function, COUNT_BUSY])
            cold = int(replica_counts[node, function, COUNT_COLD])
            converting_out = int(replica_counts[
                node, function, COUNT_CONVERTING_OUT])
            converting_in = int(replica_counts[
                node, function, COUNT_CONVERTING_IN])
            qsize = len(sim.queue[node][function])
            eta = earliest[function, node]
            node_function_features[node, function] = [
                _log_count(qsize), _log_count(incoming[function, node]),
                _log_count(0.0 if not np.isfinite(eta) else eta),
                _log_count(sim.cnt[function, node]), _log_count(idle),
                _log_count(busy), _log_count(cold),
                _log_count(unfinished[function, node]),
                _log_count(near_ready[function, node] + running_by_fn_node[function, node]),
                _log_count(converting_in), _log_count(converting_out),
                _log_count(unassigned[function]),
                (unfinished_age_sum[function, node] /
                 max(1.0, unfinished_age_count[function, node])),
                unfinished_age_max[function, node],
            ]

    candidate_features = np.zeros((n_nodes, CANDIDATE_FEATURES), dtype=np.float32)
    finish = np.zeros(n_nodes, dtype=np.float32)
    transfer = np.zeros(n_nodes, dtype=np.float32)
    action_mask = np.zeros(n_nodes, dtype=np.bool_)
    min_finish = min(float(row["projected_finish_s"]) for row in candidates)
    for row in candidates:
        node = int(row["node"])
        if not 0 <= node < n_nodes or action_mask[node]:
            raise RuntimeError("candidate list contains invalid or duplicate node IDs")
        action_mask[node] = True
        finish[node] = float(row["projected_finish_s"])
        transfer[node] = float(row["transfer_s"])
        incoming_edges = [(int(actual_nodes[parent]) if actual_nodes[parent] >= 0 else
                           current_locations.get(parent,
                               reservation_locations.get((int(request.id), parent),
                                                         _plan_node(plan, parent))),
                           float(wf.ss[(parent, task_id)]))
                          for parent in wf.parents[task_id]]
        if not wf.parents[task_id]:
            incoming_edges = [(int(request.origin), float(wf.input_size))]
        input_mb = sum(size for _, size in incoming_edges)
        local_input_mb = sum(size for source_node, size in incoming_edges
                             if 0 <= source_node < n_nodes and
                             hosts[source_node] == hosts[node])
        outgoing_cross_mb = 0.0
        outgoing_transfer_s = 0.0
        for child in wf.children[task_id]:
            destination = int(planned_nodes[child])
            if 0 <= destination < n_nodes:
                size = float(wf.ss[(task_id, child)])
                if hosts[node] != hosts[destination]:
                    outgoing_cross_mb += size
                outgoing_transfer_s += float(sim.net.stt(size, node, destination))
        candidate_features[node] = [
            _log_count(row["queue_now"]),
            _log_count(row["inflight_before_input_ready"]),
            _log_count(row["projected_wait_s"]),
            _log_count(float(row["transfer_s"]) * 1000.0),
            _log_count(float(row["input_ready_s"]) - float(sim.now)),
            _log_count(float(row["projected_finish_s"]) - float(sim.now)),
            _log_count(float(row["service_finish_if_queued_now_s"]) - float(sim.now)),
            0.0 if input_mb <= 0 else float(local_input_mb / input_mb),
            _log_count(outgoing_cross_mb),
            _log_count(outgoing_transfer_s * 1000.0),
        ]
    finish = np.where(action_mask, np.maximum(0.0, finish - min_finish), 0.0).astype(np.float32)

    return RouterObservation(
        task_features=task_features,
        task_functions=static["task_functions"],
        function_features=function_features,
        edge_index=edge_index,
        edge_features=edge_features,
        node_function_features=node_function_features,
        node_features=node_features,
        same_host=host_equal,
        candidate_features=candidate_features,
        projected_finish_s=finish,
        transfer_s=transfer,
        action_mask=action_mask,
        task_index=task_id,
    )


class ModRLGraphSetScorer:
    """Score eligible nodes and collect event-driven transitions when enabled."""

    name = "modrl_graph_set_d3qn"
    requires_live_state = True

    def __init__(self, model, *, training=False, epsilon=None, seed=0,
                 replay=None, tail_reward=None, normalizer=None,
                 max_episode_transitions=None, fit_normalizer=False,
                 episode_replay_sample_size=None,
                 zero_head_fastpath=False,
                 zero_head_equivalence_audit_decisions=0):
        if training and (epsilon is None or replay is None or tail_reward is None or
                         normalizer is None or not normalizer.frozen or
                         max_episode_transitions is None or
                         int(max_episode_transitions) < 1):
            raise ValueError(
                "training scorer requires epsilon, replay, tail reward, a frozen "
                "normalizer, and a positive episode-transition limit")
        if normalizer is not None and not normalizer.frozen:
            if not fit_normalizer or training:
                raise ValueError("scorer normalizer must be frozen before policy use")
        if fit_normalizer and (normalizer is None or normalizer.frozen or training):
            raise ValueError("normalizer collection requires an unfrozen normalizer outside training")
        if epsilon is not None and not 0 <= float(epsilon) <= 1:
            raise ValueError("epsilon must be in [0, 1]")
        self.model = model
        self.training = bool(training)
        self.zero_head_fastpath = bool(zero_head_fastpath)
        self.zero_head_equivalence_audit_decisions = int(
            zero_head_equivalence_audit_decisions)
        if self.zero_head_equivalence_audit_decisions < 0:
            raise ValueError("equivalence audit decision count must be nonnegative")
        self.zero_head_equivalence_audit_checked = 0
        self.zero_head_equivalence_max_residual_spread = 0.0
        if self.zero_head_fastpath or self.zero_head_equivalence_audit_decisions:
            if self.training:
                raise ValueError("zero-head verification is inference-only")
            head = getattr(model, "advantage_head", None)
            linear = ([] if head is None else
                      [layer for layer in head.modules()
                       if isinstance(layer, torch.nn.Linear)])
            if not linear:
                raise ValueError("zero-head fast path requires a dueling advantage head")
            final = linear[-1]
            if (torch.count_nonzero(final.weight).item() != 0 or
                    torch.count_nonzero(final.bias).item() != 0):
                raise ValueError("zero-head verification requires an exactly zero advantage head")
        self.epsilon = None if epsilon is None else float(epsilon)
        self.rng = np.random.default_rng(int(seed))
        self.replay = replay
        self.tail_reward = tail_reward
        self.normalizer: ObservationNormalizer | None = normalizer
        self.fit_normalizer = bool(fit_normalizer)
        self.max_episode_transitions = (None if max_episode_transitions is None else
                                        int(max_episode_transitions))
        self.episode_replay_sample_size = (
            None if episode_replay_sample_size is None else
            int(episode_replay_sample_size))
        if (self.episode_replay_sample_size is not None and
                (not self.training or self.episode_replay_sample_size < 1)):
            raise ValueError(
                "episode replay sampling requires training and a positive sample size")
        # A separate generator ensures replay sampling cannot change the
        # epsilon-greedy action stream when bounded episode sampling is enabled.
        self.episode_replay_rng = np.random.default_rng(int(seed) ^ 0x5EED5EED)
        self.active_transition = None
        self.episode_transitions = []
        self.episode_transition_count = 0
        self.episode_status = "not-started"
        self.episode_usable = True
        self.episode_discard_reason = None
        self.run_closed = False
        self.root_plan_failures = 0
        self.transition_limit_failures = 0
        self.decisions = 0
        self.calls_by_kind = Counter()
        self.timing_ms = defaultdict(list)
        self.last_scoring = None
        self.no_fallback = True
        self.model.eval()
        torch.set_num_threads(1)

    def rank_state(self, sim, function, source, candidates, decision_time, *,
                   request=None, task_id=None, decision_kind=None,
                   planned_plan=None, router=None):
        if not candidates:
            raise ValueError("Graph--Set D3QN received an empty action set")
        if request is None or task_id is None:
            raise RuntimeError("router callback omitted request/task context")
        if self.training and self.run_closed:
            raise RuntimeError("training scorer must be reset before the next simulator run")
        scorer_start = perf_counter()
        if self.zero_head_fastpath:
            # With an exactly zero dueling advantage head, every eligible
            # action receives the same state value. The learned ordering is
            # therefore exactly the completion-time prior, followed by the
            # router's deterministic transfer/node tie-break. `candidates`
            # are already feasible and carry these exact unrounded values.
            chosen = min(candidates, key=lambda row: (
                float(row["projected_finish_s"]),
                float(row["transfer_s"]), int(row["node"])))
            elapsed_ms = (perf_counter() - scorer_start) * 1000.0
            self.decisions += 1
            self.calls_by_kind[str(decision_kind)] += 1
            self.timing_ms["zero_head_exact_shortcut"].append(elapsed_ms)
            eligible = sorted(int(row["node"]) for row in candidates)
            self.last_scoring = {
                "score_kind": "exact-zero-head-analytic-ordering",
                "chosen_node": int(chosen["node"]),
                "exploratory": False,
                "mask_nodes": eligible,
                "analytic_prior_finish_offset_s": {
                    int(row["node"]): float(row["projected_finish_s"])
                    for row in candidates},
            }
            return int(chosen["node"])
        feature_start = perf_counter()
        raw_obs = build_runtime_observation(
            sim, request=request, task_id=int(task_id), candidates=candidates,
            router=router, planned_plan=planned_plan)
        if self.fit_normalizer:
            self.normalizer.update(raw_obs)
        obs = (raw_obs if self.normalizer is None else
               self.normalizer.transform(raw_obs) if self.normalizer.frozen else raw_obs)
        feature_ms = (perf_counter() - feature_start) * 1000.0
        tensor_start = perf_counter()
        # The observation owns fresh arrays and forward passes never mutate
        # them. Avoid a second full copy on inference; replay transitions still
        # take explicit owned copies in freeze_observation().
        tensors = obs.tensors(copy_arrays=False)
        tensor_ms = (perf_counter() - tensor_start) * 1000.0
        self.model.eval()
        with torch.inference_mode():
            q, parts = self.model(tensors, return_parts=True)
        eligible = np.flatnonzero(obs.action_mask)
        q_np = q.cpu().numpy()
        candidate_by_node = {int(row["node"]): row for row in candidates}
        choice_start = perf_counter()
        # Node IDs are deterministic tie-breaks only; they are never input
        # features to the learned score.
        chosen = min(map(int, eligible), key=lambda node: (
            -float(q_np[node]),
            float(candidate_by_node[node]["projected_finish_s"]),
            float(candidate_by_node[node]["transfer_s"]), int(node)))
        if (self.zero_head_equivalence_audit_checked <
                self.zero_head_equivalence_audit_decisions):
            prior = -(obs.projected_finish_s[eligible] -
                      float(obs.projected_finish_s[eligible].min())) / float(
                          self.model.analytic_scale_s)
            residual = q_np[eligible].astype(np.float64) - prior.astype(np.float64)
            spread = float(residual.max() - residual.min()) if len(residual) else 0.0
            scale = max(1.0, float(np.max(np.abs(q_np[eligible]))))
            if spread > 2e-6 * scale:
                raise RuntimeError(
                    "zero-head full-forward scores are not a shared value plus "
                    f"the analytic prior (residual spread {spread:g})")
            analytic_choice = min(map(int, eligible), key=lambda node: (
                float(candidate_by_node[node]["projected_finish_s"]),
                float(candidate_by_node[node]["transfer_s"]), int(node)))
            if chosen != analytic_choice:
                raise RuntimeError(
                    "full-forward and exact zero-head shortcut disagree on the "
                    f"same state: {chosen} != {analytic_choice}")
            self.zero_head_equivalence_audit_checked += 1
            self.zero_head_equivalence_max_residual_spread = max(
                self.zero_head_equivalence_max_residual_spread, spread)
        explore = bool(self.training and self.rng.random() < self.epsilon)
        if explore:
            chosen = int(self.rng.choice(eligible))
        choice_ms = (perf_counter() - choice_start) * 1000.0
        if self.training and self.episode_usable:
            self._close_previous(obs, float(decision_time))
            if self.episode_usable:
                self.tail_reward.start_transition(float(decision_time))
                self.active_transition = {
                    "observation": obs, "action_node": int(chosen),
                    "start_s": float(decision_time), "kind": str(decision_kind),
                }
        self.decisions += 1
        self.calls_by_kind[str(decision_kind)] += 1
        self.timing_ms["feature_construction"].append(feature_ms)
        self.timing_ms["tensor_construction"].append(tensor_ms)
        self.timing_ms["graph_encoding"].append(float(parts["graph_ms"]))
        self.timing_ms["set_encoding"].append(float(parts["set_ms"]))
        self.timing_ms["q_construction"].append(float(parts["action_ms"]))
        self.timing_ms["action_selection"].append(choice_ms)
        self.timing_ms["total_scorer"].append((perf_counter() - scorer_start) * 1000.0)
        self.last_scoring = {
            "q_by_node": {int(k): float(q_np[k]) for k in eligible},
            "chosen_node": int(chosen), "exploratory": explore,
            "mask_nodes": eligible.tolist(),
            "analytic_prior_finish_offset_s": {
                int(k): float(obs.projected_finish_s[k]) for k in eligible},
        }
        return int(chosen)

    def _close_previous(self, next_obs: RouterObservation, now: float):
        if self.active_transition is None or not self.episode_usable:
            return
        reward, elapsed = self.tail_reward.close_transition(now)
        current = self.active_transition
        self._store_transition(D3QNTransition(
            observation=freeze_observation(current["observation"]),
            action_node=int(current["action_node"]), reward=float(reward),
            elapsed_s=float(elapsed), next_observation=freeze_observation(next_obs),
            terminal=False))
        self.active_transition = None

    def _store_transition(self, transition):
        if not self.episode_usable:
            return
        if (self.max_episode_transitions is not None and
                self.episode_transition_count >= self.max_episode_transitions):
            self.episode_usable = False
            self.episode_discard_reason = "episode-transition-limit"
            self.transition_limit_failures += 1
            self.episode_transitions.clear()
            self.active_transition = None
            return
        self.episode_transition_count += 1
        sample_size = self.episode_replay_sample_size
        if sample_size is None or len(self.episode_transitions) < sample_size:
            self.episode_transitions.append(transition)
            return
        # Algorithm R: sample uniformly from the entire episode so a long run
        # does not leave only its final decisions in the bounded replay ring.
        # Observations, masks, rewards and online decisions are unchanged.
        replace = int(self.episode_replay_rng.integers(0, self.episode_transition_count))
        if replace < sample_size:
            self.episode_transitions[replace] = transition

    def root_plan_failed(self):
        """Exclude actions from an incomplete multi-root plan that was never applied."""
        if not self.training or not self.episode_usable:
            return
        self.episode_usable = False
        self.episode_discard_reason = "incomplete-root-plan"
        self.root_plan_failures += 1
        self.episode_transitions.clear()
        self.active_transition = None

    def reset_episode(self):
        """Prepare this training policy for a new Sim whose request IDs restart."""
        if self.tail_reward is None:
            raise RuntimeError("only a training scorer has episode reward state")
        if self.active_transition is not None:
            raise RuntimeError("cannot reset an episode before end_run closes it")
        self.tail_reward.reset()
        self.episode_transitions.clear()
        self.episode_transition_count = 0
        self.episode_status = "not-started"
        self.episode_usable = True
        self.episode_discard_reason = None
        self.run_closed = False

    def event_started(self, sim, time_s, seq, kind, a, b, c):
        if self.training:
            self.tail_reward.advance(float(time_s))

    def workflow_arrived(self, sim, request):
        if self.training:
            self.tail_reward.arrived(
                int(request.id), int(request.wf.id), float(request.t_arr),
                cohort=bool(sim.in_window(request.t_arr)))

    def workflow_completed(self, sim, request):
        if self.training:
            self.tail_reward.completed(int(request.id))

    def end_run(self, sim, *, truncated: bool):
        if not self.training:
            return
        if self.run_closed:
            raise RuntimeError("training scorer received duplicate end_run")
        terminal_time = float(sim.t_end)
        reward, elapsed = self.tail_reward.close_transition(terminal_time)
        complete = (not truncated and int(sim.n_unfinished) == 0 and
                    self.tail_reward.cohort_size > 0 and
                    self.tail_reward.unfinished_cohort_size == 0 and
                    self.episode_usable)
        if self.active_transition is not None and self.episode_usable:
            current = self.active_transition
            self._store_transition(D3QNTransition(
                observation=freeze_observation(current["observation"]),
                action_node=int(current["action_node"]), reward=float(reward),
                elapsed_s=float(elapsed), next_observation=None, terminal=True))
            self.active_transition = None
        if self.episode_discard_reason is not None:
            self.episode_status = self.episode_discard_reason
        elif self.tail_reward.cohort_size == 0:
            self.episode_status = "empty-cohort"
        else:
            self.episode_status = "complete" if complete else "truncated"
        if complete:
            for transition in self.episode_transitions:
                self.replay.add(transition)
        # A truncated episode is excluded in full, rather than leaking partial
        # trajectories into the replay buffer.
        self.episode_transitions.clear()
        self.active_transition = None
        self.run_closed = True

    def stats(self):
        def summarize(values):
            x = np.asarray(values, dtype=float)
            return {"n": int(len(x)), "mean_ms": float(x.mean()) if len(x) else 0.0,
                    "p95_ms": float(np.percentile(x, 95)) if len(x) else 0.0}
        return {"name": self.name, "decisions": self.decisions,
                "zero_head_fastpath": self.zero_head_fastpath,
                "zero_head_equivalence_audit": {
                    "requested": self.zero_head_equivalence_audit_decisions,
                    "checked": self.zero_head_equivalence_audit_checked,
                    "max_residual_spread": self.zero_head_equivalence_max_residual_spread,
                    "complete": (self.zero_head_equivalence_audit_checked ==
                                 self.zero_head_equivalence_audit_decisions)},
                "calls_by_kind": dict(self.calls_by_kind),
                "timing": {key: summarize(value) for key, value in self.timing_ms.items()},
                "episode_status": self.episode_status,
                "episode_transitions_seen": self.episode_transition_count,
                "episode_transitions_retained": len(self.episode_transitions),
                "episode_discard_reason": self.episode_discard_reason,
                "root_plan_failures": self.root_plan_failures,
                "transition_limit_failures": self.transition_limit_failures,
                "tail_excess_seconds": (None if self.tail_reward is None else
                                         float(self.tail_reward.unweighted_tail_excess_s)),
                "transitions_added": len(self.replay) if self.replay is not None else 0,
                "f7_router_fallback": False}
