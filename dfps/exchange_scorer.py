"""Deterministic decision-time scorer for count-matched placement candidates."""
import numpy as np
from dfps.coverage_placement import validate_layout


def score_layouts(obs, layouts, counts):
    """Return a cost proxy in nominal work-seconds, lower is better.

    Queue and busy occupancy are observed at the callback. Arrival rates and
    service times are nominal. No future arrival or service draw is used.
    """
    cur = np.asarray(obs['current_layout'], dtype=float)
    q = np.asarray(obs['queues'], dtype=float)
    fn = np.asarray(obs['functions'], dtype=float)
    hosts = np.asarray(obs['node_to_machine'])
    x = np.asarray(layouts, dtype=float)
    counts = np.asarray(counts)
    if x.ndim != 3 or q.shape != cur.shape or not len(x):
        raise ValueError('invalid shapes')
    for y in x:
        if not validate_layout(y, counts, fn[:, 2], np.asarray(obs['capacity'])):
            raise ValueError('infeasible candidate')
    busy = np.zeros_like(cur)
    for node, tokens in enumerate(obs['containers']):
        for f, state, _, _ in tokens:
            busy[node, int(f)] += int(state == 2)
    # Approximate future work over one 60-second layout interval. The rate is
    # distributed according to existing replicas, a limited routing proxy.
    incoming = 60. * fn[:, 3][None, :] * cur / np.maximum(cur.sum(0), 1.)
    work = (q + incoming + busy) * fn[:, 0][None, :]
    # DAG rates weight downstream pressure. A stage appearing repeatedly in a
    # DAG contributes once per edge, capped by its own estimated work.
    edges = np.zeros((cur.shape[1], cur.shape[1]))
    for wf in obs['workflows']:
        for u, v, _ in wf['edges']:
            f, g = wf['functions'][u], wf['functions'][v]
            edges[f, g] += wf['rate']
    downstream_weight = edges.sum(axis=0) / np.maximum(fn[:, 3], 1e-12)
    downstream_weight = np.clip(downstream_weight, 0., 1.)
    cost = []
    for y in x:
        # Capacity on the same host is a partial substitute for local copies.
        host_cap = np.array([y[hosts == h].sum(0) for h in hosts])
        alternate = np.maximum(0., host_cap - y)
        capacity = y + .5 * alternate
        # Newly added replicas incur one cold start each. Busy replicas being
        # removed create a delay before replacement can finish.
        donor_excess = np.maximum(0., busy - y)
        transition = np.maximum(0., y-cur) * fn[:, 1] + donor_excess * fn[:, 0]
        load_cost = work / np.maximum(capacity, 0.5)
        downstream = (load_cost * downstream_weight[None, :]).sum()
        cost.append(float(load_cost.sum() + downstream + transition.sum()))
    return np.asarray(cost)


def select_layout(obs, layouts, counts):
    """Ties select the first layout, which the caller must set to its anchor."""
    scores = score_layouts(obs, layouts, counts)
    return int(np.argmin(scores))
