"""Decision-time, 60-second readiness forecasts and F7-continuation labels.

Primary labels are task counts by function and 10-second readiness bin.
Physical-host distributions are retained as diagnostics. The simple predictor
uses only the live simulator state and the adjuster's past-only arrival window;
reference events are accepted only by the hindsight-label functions.
"""
from __future__ import annotations

import math

import numpy as np
from dfps.solution import IDLE

HORIZON_S = 60.0
BIN_S = 10.0


def _n_bins(horizon_s: float, bin_s: float) -> int:
    if not math.isfinite(horizon_s) or not math.isfinite(bin_s) or horizon_s <= 0 or bin_s <= 0:
        raise ValueError("Forecast horizon and bin size must be finite and positive")
    n = int(math.ceil(horizon_s / bin_s))
    if not math.isclose(n * bin_s, horizon_s, rel_tol=0.0, abs_tol=1e-9):
        raise ValueError("The frozen readiness horizon must contain whole bins")
    return n


def aggregate_readiness_events(events, start_s: float, node_to_host, n_functions: int,
                               horizon_s: float = HORIZON_S,
                               bin_s: float = BIN_S) -> dict:
    """Aggregate F7 continuation events into primary and diagnostic labels.

    Events in the half-open interval ``[start_s, start_s + horizon_s)`` count
    once in the bin containing their readiness time. Missing destinations do
    not erase a valid function/bin label; they are returned separately and
    make the host diagnostic incomplete.
    """
    n_bins = _n_bins(float(horizon_s), float(bin_s))
    hosts_by_node = np.asarray(node_to_host)
    if hosts_by_node.ndim != 1 or hosts_by_node.size == 0 or n_functions <= 0:
        raise ValueError("Expected a nonempty node-to-host map and positive function count")
    hosts = sorted(set(hosts_by_node.tolist()))
    host_index = {host: i for i, host in enumerate(hosts)}
    function_bins = np.zeros((n_bins, int(n_functions)), dtype=np.int64)
    node_bins = np.zeros((n_bins, len(hosts_by_node), int(n_functions)), dtype=np.int64)
    host_bins = np.zeros((n_bins, len(hosts), int(n_functions)), dtype=np.int64)
    seen = set()
    missing_destination = []
    end_s = float(start_s) + float(horizon_s)
    for event in events:
        ready_s = float(event["ready_time"])
        if not float(start_s) <= ready_s < end_s:
            continue
        key = (int(event["request_id"]), int(event["task_id"]))
        if key in seen:
            raise ValueError(f"Duplicate readiness label: {key}")
        seen.add(key)
        function = int(event["function"])
        if not 0 <= function < int(n_functions):
            raise ValueError(f"Invalid function ID in readiness event: {function}")
        bin_id = min(n_bins - 1, int((ready_s - float(start_s)) // float(bin_s)))
        function_bins[bin_id, function] += 1
        node = event.get("node")
        if node is None:
            missing_destination.append(key)
            continue
        node = int(node)
        if not 0 <= node < len(hosts_by_node):
            raise ValueError(f"Invalid node ID in readiness event: {node}")
        node_bins[bin_id, node, function] += 1
        host_bins[bin_id, host_index[hosts_by_node[node]], function] += 1
    return {"start_s": float(start_s), "horizon_s": float(horizon_s), "bin_s": float(bin_s),
            "hosts": hosts, "function_bins": function_bins,
            "node_bins": node_bins, "host_bins": host_bins,
            "missing_destination": missing_destination,
            "n_labeled_tasks": int(function_bins.sum())}


def _queue_wait(sim, function: int, node: int, arrival_eta_s: float = 0.0,
                queued_ahead: float = 0.0) -> float:
    """Approximate F7's queue-aware wait at a future task arrival time."""
    replicas = int(sim.cnt[function, node])
    if replicas <= 0:
        return math.inf
    idle_matrix = getattr(sim, "_late_idle", None)
    idle = (int(idle_matrix[node][function]) if idle_matrix is not None else
            sum(ins.state == IDLE and ins.run is None
                for ins in sim.inst[node][function]))
    queued = float(len(sim.queue[node][function])) + float(queued_ahead)
    wait_now = (0.0 if idle > queued else
                (queued + 1.0 - idle) * float(sim.exec_time[function]) / replicas)
    return max(0.0, wait_now - max(0.0, float(arrival_eta_s)))


def _topological_tasks(workflow) -> list[int]:
    """Return a deterministic topological order without assuming task IDs encode it."""
    remaining = set(range(workflow.n))
    complete = set()
    order = []
    while remaining:
        ready = sorted(task for task in remaining
                       if set(workflow.parents[task]).issubset(complete))
        if not ready:
            raise ValueError("Workflow dependency graph is cyclic or has invalid parent IDs")
        order.extend(ready)
        complete.update(ready)
        remaining.difference_update(ready)
    return order


def simple_readiness_forecast(sim, observer, workflow_rates,
                              horizon_s: float = HORIZON_S,
                              bin_s: float = BIN_S) -> dict:
    """Predict ready tasks using observable progress and F7-compatible routing.

    Current active DAGs are propagated in topological order using nominal
    service means, elapsed time for running work, current queues, and HOST-1
    transfer times. Single-parent destinations are projected with F7's
    queue-plus-transfer late-binding score; joins retain their planned node.
    Future roots use only F7's trailing past-only workflow rates and origin mix.
    Future downstream tasks use the last 256 observed arrival-to-readiness
    delays for each DAG task, or a nominal critical-path delay if none exists.
    Returned counts are fractional expectations where they represent future
    arrivals; active-DAG task predictions are integral.
    """
    n_bins = _n_bins(float(horizon_s), float(bin_s))
    rates = np.asarray(workflow_rates, dtype=float)
    if rates.shape != (len(sim.sc.workflows),) or not np.isfinite(rates).all() or (rates < 0).any():
        raise ValueError("Workflow rates must be finite, nonnegative, and match the scenario")
    snapshot = observer.snapshot(sim)
    node_bins = np.zeros((n_bins, sim.N, sim.F), dtype=float)
    unforecastable = []
    sent: dict[tuple[int, int], int] = {}

    def choose_single_parent_node(workflow, task, parent_node, parent_finish_eta,
                                  planned_node):
        function = int(workflow.ft[task])
        size = float(workflow.ss[(workflow.parents[task][0], task)])
        total = float(workflow.input_total(task))
        candidates = []
        for node in range(sim.N):
            count = int(sim.cnt[function, node])
            if count <= 0:
                continue
            free = float(sim.esc[node] - sim.storage_used[node])
            if node == planned_node:
                free += total
            if free < total - 1e-9:
                continue
            transfer = float(sim.net.stt(size, parent_node, node))
            ready_eta = float(parent_finish_eta) + transfer
            wait = _queue_wait(sim, function, node, ready_eta,
                               sent.get((function, node), 0))
            candidates.append((transfer + wait, transfer, node))
        return min(candidates)[2] if candidates else None

    now_s = float(sim.now)
    for request in snapshot["requests"]:
        workflow = sim.sc.workflows[int(request["workflow_id"])]
        plan = request["plan"]
        if plan is None:
            unforecastable.append((int(request["request_id"]), "unplanned_request"))
            continue
        completed = {int(k): v for k, v in request["completed"].items()}
        running = {int(k): v for k, v in request["running"].items()}
        queued = {int(k): v for k, v in request["queued"].items()}
        finish_eta: dict[int, float] = {}
        location: dict[int, int] = {}
        request_id = int(request["request_id"])
        for task in _topological_tasks(workflow):
            function = int(workflow.ft[task])
            if task in completed:
                finish_eta[task] = 0.0
                location[task] = int(completed[task]["node"])
                continue
            if task in running:
                elapsed = float(running[task]["elapsed_s"])
                finish_eta[task] = max(0.0, float(sim.exec_time[function]) - elapsed)
                location[task] = int(running[task]["node"])
                continue
            if task in queued:
                node = int(queued[task]["node"])
                # The live queue length already contains this task. Treat the
                # other queued work as ahead in the one-node projection.
                finish_eta[task] = (_queue_wait(sim, function, node, queued_ahead=-1.0)
                                    + float(sim.exec_time[function]))
                location[task] = node
                continue
            if int(request["pending"][task]) <= 0:
                # The task became ready before this snapshot but is currently
                # between queues, for example during a mover transfer. Don't
                # count it again; use its plan only to propagate an ETA.
                node = int(plan[task])
                finish_eta[task] = _queue_wait(sim, function, node) + float(sim.exec_time[function])
                location[task] = node
                continue
            parents = list(workflow.parents[task])
            if not parents:
                plan_time = request.get("plan_time")
                if plan_time is None:
                    unforecastable.append((request_id, f"root_plan_time_missing:{task}"))
                    continue
                node = int(plan[task])
                transfer = float(sim.net.stt(workflow.input_size, int(request["origin"]), node))
                ready_eta = max(0.0, float(plan_time) + transfer - now_s)
            else:
                if any(parent not in finish_eta or parent not in location for parent in parents):
                    unforecastable.append((request_id, f"parent_eta_missing:{task}"))
                    continue
                planned_node = int(plan[task])
                if len(parents) == 1:
                    node = choose_single_parent_node(
                        workflow, task, location[parents[0]], finish_eta[parents[0]], planned_node)
                    if node is None:
                        unforecastable.append((request_id, f"no_projected_node:{task}"))
                        continue
                    key = (int(workflow.ft[task]), int(node))
                else:
                    node = planned_node
                    if sim.cnt[int(workflow.ft[task]), node] <= 0:
                        unforecastable.append((request_id, f"join_plan_has_no_replica:{task}"))
                        continue
                ready_eta = max(
                    finish_eta[parent] + float(sim.net.stt(workflow.ss[(parent, task)],
                                                            location[parent], node))
                    for parent in parents
                )

            if 0.0 <= ready_eta < float(horizon_s):
                bin_id = min(n_bins - 1, int(ready_eta // float(bin_s)))
                node_bins[bin_id, node, function] += 1.0
            key = (function, int(node))
            wait_eta = _queue_wait(sim, function, int(node), ready_eta,
                                   sent.get(key, 0))
            if 0.0 <= ready_eta < float(horizon_s):
                sent[key] = sent.get(key, 0) + 1
            finish_eta[task] = ready_eta + wait_eta + float(sim.exec_time[function])
            location[task] = int(node)

    # Future root work: rate and origin mix are strictly past-only. Use the
    # same frozen queue-plus-transfer score for every projected arrival.
    past = sim.adjuster.past_arrivals(sim)
    if any(float(t) >= now_s for t, _, _ in past):
        raise ValueError("Arrival history contains a non-past sample")
    origin_counts = {}
    for _, workflow_id, origin in past:
        origin_counts.setdefault(int(workflow_id), {})
        origin_counts[int(workflow_id)][int(origin)] = origin_counts[int(workflow_id)].get(int(origin), 0) + 1
    for workflow_id, (workflow, rate) in enumerate(zip(sim.sc.workflows, rates)):
        origins = origin_counts.get(workflow_id, {})
        total_origins = sum(origins.values())
        if rate <= 0:
            continue
        if total_origins <= 0:
            unforecastable.append((-1, f"origin_history_missing:{workflow_id}"))
            continue
        for bin_id in range(n_bins):
            arrival_midpoint = bin_id * float(bin_s) + 0.5 * float(bin_s)
            for origin, origin_count in sorted(origins.items()):
                share = float(origin_count) / total_origins
                expected_requests = float(rate) * float(bin_s) * share
                for task in workflow.roots:
                    function = int(workflow.ft[task])
                    total_input = float(workflow.input_total(task))
                    feasible = []
                    for node in range(sim.N):
                        count = int(sim.cnt[function, node])
                        if count <= 0 or sim.esc[node] - sim.storage_used[node] < total_input - 1e-9:
                            continue
                        transfer = float(sim.net.stt(workflow.input_size, origin, node))
                        ready_eta = arrival_midpoint + transfer
                        wait = _queue_wait(sim, function, node, ready_eta,
                                           sent.get((function, node), 0))
                        feasible.append((wait + transfer, transfer, node))
                    if not feasible:
                        continue
                    _, transfer, node = min(feasible)
                    ready_eta = arrival_midpoint + transfer
                    if ready_eta < float(horizon_s):
                        ready_bin = min(n_bins - 1, int(ready_eta // float(bin_s)))
                        node_bins[ready_bin, node, function] += expected_requests
                    if ready_eta < float(horizon_s):
                        sent[(function, node)] = sent.get((function, node), 0) + expected_requests

        # Forecast descendants of future requests separately from tasks of
        # already-active requests. Arrival times are uniform under the past
        # rate; empirical delays are samples observed strictly before now.
        nominal = {}
        for task in _topological_tasks(workflow):
            parents = workflow.parents[task]
            nominal[task] = max((nominal[p] + float(sim.exec_time[workflow.ft[p]])
                                 for p in parents), default=0.0)
            if not parents:
                continue
            function = int(workflow.ft[task])
            delays = list(observer.ready_delays.get((workflow_id, task), ()))
            if not delays:
                delays = [nominal[task]]
                unforecastable.append((-1, f"nominal_delay_fallback:{workflow_id}:{task}"))
            replicas = np.asarray(sim.cnt[function], dtype=float)
            if replicas.sum() <= 0:
                unforecastable.append((-1, f"no_replica:{workflow_id}:{task}"))
                continue
            shares = replicas / replicas.sum()
            for bin_id in range(n_bins):
                lo, hi = bin_id * float(bin_s), (bin_id + 1) * float(bin_s)
                overlap = sum(max(0.0, min(float(horizon_s), hi - delay)
                                  - max(0.0, lo - delay)) for delay in delays)
                expected = float(rate) * overlap / len(delays)
                node_bins[bin_id, :, function] += expected * shares

    hosts = sorted(set(np.asarray(sim.net.hosts).tolist()))
    host_idx = {host: i for i, host in enumerate(hosts)}
    host_bins = np.zeros((n_bins, len(hosts), sim.F), dtype=float)
    for node, host in enumerate(sim.net.hosts):
        host_bins[:, host_idx[host], :] += node_bins[:, node, :]
    return {"start_s": now_s, "horizon_s": float(horizon_s), "bin_s": float(bin_s),
            "hosts": hosts, "node_bins": node_bins,
            "function_bins": node_bins.sum(axis=1), "host_bins": host_bins,
            "unforecastable": unforecastable,
            "arrival_history_end_s": now_s}


def rate_only_forecast(workflows, workflow_rates, n_functions: int,
                       horizon_s: float = HORIZON_S,
                       bin_s: float = BIN_S) -> np.ndarray:
    """Naive error comparator: repeat rates, spread DAG task multiplicities evenly."""
    n_bins = _n_bins(float(horizon_s), float(bin_s))
    rates = np.asarray(workflow_rates, dtype=float)
    if rates.shape != (len(workflows),) or not np.isfinite(rates).all() or (rates < 0).any():
        raise ValueError("Workflow rates must be finite, nonnegative, and match workflows")
    out = np.zeros((n_bins, int(n_functions)), dtype=float)
    for workflow, rate in zip(workflows, rates):
        multiplicity = np.bincount(np.asarray(workflow.ft, dtype=int), minlength=int(n_functions))
        out += float(rate) * float(bin_s) * multiplicity[None, :]
    return out


def forecast_error(prediction, actual) -> dict:
    """Return count MAE, WAPE and absolute error after strict shape checks."""
    pred = np.asarray(prediction, dtype=float)
    truth = np.asarray(actual, dtype=float)
    if pred.shape != truth.shape or not np.isfinite(pred).all() or not np.isfinite(truth).all():
        raise ValueError("Prediction and label arrays must be finite and have identical shapes")
    if (pred < 0).any() or (truth < 0).any():
        raise ValueError("Readiness counts cannot be negative")
    abs_error = np.abs(pred - truth)
    total_actual = float(truth.sum())
    return {"mae_tasks_per_bin_function": float(abs_error.mean()),
            "absolute_error_tasks": float(abs_error.sum()),
            "actual_tasks": total_actual,
            "wape": None if total_actual == 0 else float(abs_error.sum() / total_actual)}
