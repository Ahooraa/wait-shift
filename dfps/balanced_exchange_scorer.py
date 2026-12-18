"""Causal fluid forecast for count-matched layouts.

The steady-state DAG forecast includes work already on its way to a queue.
Debit known in-flight tasks from that forecast, by function, before adding
them at their currently assigned nodes. This is a conservative accounting
approximation: the aggregate forecast has no task identities.
"""
import numpy as np

from dfps.coverage_placement import validate_layout

HORIZON = 60.0
STEP = 4.0


def forecast_rates(obs, layout, queues):
    """Same route proxy as the previous scorer, without in-flight additions."""
    x = np.asarray(layout, float)
    fn = np.asarray(obs['functions'], float)
    queues = np.asarray(queues, float)
    hosts = np.asarray(obs['node_to_machine'])
    same = hosts[:, None] == hosts[None, :]
    hops = np.asarray(obs['network']['hops'], float)
    origins = np.asarray(obs['arrival_history_4s'], float).sum(axis=0)
    if origins.sum() == 0:
        origins = np.ones(len(x))
    origins = origins / origins.sum()
    bw = max(float(obs['network']['bandwidth_mb_s']), 1e-9)

    def distribute(source, f, size):
        avail = x[:, f]
        transfer = size * (1 + np.maximum(hops[source], 0)) / bw
        transfer = np.where(same[source], transfer * .5, transfer)
        delay = transfer + queues[:, f] * fn[f, 0] / np.maximum(avail, 1.)
        w = np.where(avail > 0, avail / (1 + delay / max(fn[f, 0], .01)), 0.)
        return w / max(w.sum(), 1e-12)

    rates = np.zeros_like(x)
    for wf in obs['workflows']:
        fns = wf['functions']
        parents = [[] for _ in fns]
        for u, v, mb in wf['edges']:
            parents[v].append((u, mb))
        pending, dist = set(range(len(fns))), {}
        while pending:
            ready = [t for t in sorted(pending) if all(u in dist for u, _ in parents[t])]
            if not ready:
                raise ValueError('cyclic workflow')
            for t in ready:
                f = fns[t]
                sources = origins if not parents[t] else sum(dist[u] for u, _ in parents[t]) / len(parents[t])
                size = wf.get('input_mb', 0.) if not parents[t] else sum(mb for _, mb in parents[t]) / len(parents[t])
                d = sum((sources[i] * distribute(i, f, size) for i in range(len(x))),
                        start=np.zeros(len(x)))
                dist[t] = d
                rates[:, f] += wf['rate'] * d
                pending.remove(t)
    return rates


def debit_inflight(rates, incoming, horizon=HORIZON, step=STEP):
    """Return residual forecast counts per time bin and debited counts per function.

    Debit earliest forecast bins first, proportionally across predicted nodes.
    Incoming tasks enter the queue in bin zero at their assigned node. The
    debit is capped at the forecast for that function over the horizon.
    """
    rates = np.asarray(rates, float)
    incoming = np.asarray(incoming, float)
    if (rates.shape != incoming.shape or (rates < 0).any() or (incoming < 0).any()
            or horizon <= 0 or step <= 0):
        raise ValueError('invalid demand')
    widths = np.minimum(step, horizon - np.arange(0., horizon, step))
    bins = widths[:, None, None] * rates[None]
    left = incoming.sum(axis=0).copy()
    removed = np.zeros_like(left)
    for b in bins:
        totals = b.sum(axis=0)
        take = np.minimum(left, totals)
        b *= 1 - np.divide(take, totals, out=np.zeros_like(take), where=totals > 0)[None, :]
        left -= take
        removed += take
    return bins, removed


def estimate(obs, layout, counts, availability, *, debit_known=True):
    x = np.asarray(layout, float)
    cur = np.asarray(obs['current_layout'], float)
    q = np.asarray(obs['queues'], float).copy()
    fn = np.asarray(obs['functions'], float)
    if not validate_layout(x, counts, fn[:, 2], np.asarray(obs['capacity'])):
        raise ValueError('infeasible layout')
    incoming = np.asarray(availability['incoming_distinct_tasks'], float).copy()
    busy = np.asarray(availability['replica_busy'], float)
    cold = np.asarray(availability['replica_cold'], float)
    cold_s = np.asarray(availability['cold_remaining_s'], float)
    pending = np.asarray(availability['pending_add'], float)
    if any(a.shape != x.shape or not np.isfinite(a).all() or (a < 0).any()
           for a in (q, incoming, busy, cold, cold_s, pending)):
        raise ValueError('invalid availability')
    rates = forecast_rates(obs, x, q)
    if debit_known:
        bins, debited = debit_inflight(rates, incoming)
    else:
        bins = np.broadcast_to(STEP * rates, (int(HORIZON / STEP), *rates.shape)).copy()
        debited = np.zeros(rates.shape[1])

    # Known arrivals are separate from newly forecast work. A candidate may
    # remove their assigned function. Use the same approximate routing proxy
    # for stranded tasks and waiters, weighted by candidate replica counts.
    q += incoming
    stranded = np.argwhere((q > 0) & (x == 0))
    for node, f in stranded:
        amount = q[node, f]
        q[node, f] = 0.
        q[:, f] += amount * x[:, f] / x[:, f].sum()

    # Busy work occupies servers; it is never counted as a waiting task or a
    # new start. Newly installed replicas wait for cold start. A removed busy
    # donor can delay its replacement. All timing is nominal, never sampled.
    retained = np.minimum(cur, x)
    added = np.maximum(0., x - cur)
    retained_busy = np.minimum(busy, retained)
    removed_busy = np.maximum(0., busy - retained)
    node_delay = (removed_busy * fn[:, 0]).sum(axis=1)
    # Pending additions are already in the logical layout. Assume they become
    # available after the node's nominal busy-removal delay plus startup.
    pending_n = np.minimum(pending, x)
    retained_cold = np.minimum(cold, np.maximum(0., retained - retained_busy))
    warm_retained = np.maximum(0., retained - retained_busy - retained_cold - pending_n)
    starts = np.zeros_like(q)
    cost, series = 0., []
    for j, t in enumerate(np.arange(0., HORIZON, STEP)):
        dt = min(STEP, HORIZON - t)
        # Integral of available replica-seconds over this bin. Nominal
        # residual service is a mean-duration approximation.
        def available_after(delay):
            return np.clip((t + dt - delay) / dt, 0., 1.)

        free = warm_retained.copy()
        free += retained_busy * available_after(fn[:, 0])[None, :]
        mean_cold = np.divide(cold_s, cold, out=np.zeros_like(cold_s), where=cold > 0)
        free += retained_cold * available_after(mean_cold)
        delay_new = node_delay[:, None] + fn[None, :, 1]
        free += added * available_after(delay_new)
        free += pending_n * available_after(delay_new)
        q += bins[j]
        served = np.minimum(q, free * dt / np.maximum(fn[:, 0], 1e-9))
        q -= served
        starts += served
        cost += float(q.sum()) * dt
        series.append(q.copy())
    return dict(cost=cost + float(q.sum()) * HORIZON, queue=q, starts=starts,
                rates=rates, debited=debited, forecast_new=bins, series=series)


def score_layouts(obs, layouts, counts, availability):
    return np.array([estimate(obs, x, counts, availability)['cost'] for x in layouts])
