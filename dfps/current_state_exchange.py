"""Causal current-state features for count-matched placement candidates.

No demand estimates, future events, F7 target layout or outcome fields enter
these features. Feature units are deliberately explicit for interpretation.
"""
import numpy as np

FEATURES = ('busy_donor_nominal_s', 'downstream_queue_work_s',
            'lost_node_function_pairs', 'lost_host_function_pairs',
            'replica_moves', 'changed_fraction')


def features(obs, layouts):
    cur = np.asarray(obs['current_layout'], float)
    q = np.asarray(obs['queues'], float)
    fn = np.asarray(obs['functions'], float)
    host = np.asarray(obs['node_to_machine'])
    x = np.asarray(layouts, float)
    if x.ndim != 3 or x.shape[1:] != cur.shape or q.shape != cur.shape:
        raise ValueError('Invalid placement feature shapes')
    busy = np.zeros_like(cur)
    for node, tokens in enumerate(obs['containers']):
        for f, state, _, swap_to in tokens:
            if state == 2 and swap_to is None:
                busy[node, int(f)] += 1
    busy = np.minimum(busy, cur)
    # F7 removes idle and cold instances before busy instances.
    removed = np.maximum(0., cur[None] - x)
    busy_removed = np.maximum(0., removed - (cur - busy)[None])
    # A downstream function appears as an edge destination in a workflow.
    downstream = np.zeros(cur.shape[1], bool)
    for wf in obs['workflows']:
        for _, v, _ in wf['edges']:
            downstream[int(wf['functions'][v])] = True
    displaced_fraction = removed / np.maximum(cur[None], 1.)
    downstream_work = (displaced_fraction * q[None] * fn[None, None, :, 0]
                       * downstream[None, None, :]).sum((1, 2))
    lost_node = ((cur > 0)[None] & (x == 0)).sum((1, 2))
    host_cur = np.array([cur[host == h].sum(0) for h in np.unique(host)])
    host_x = np.stack([x[:, host == h].sum(1) for h in np.unique(host)], axis=1)
    lost_host = ((host_cur > 0)[None] & (host_x == 0)).sum((1, 2))
    retained = np.minimum(x, cur[None]).sum((1, 2))
    moves = np.minimum(x.sum(1), cur.sum(0)[None]).sum(1) - retained
    change = np.abs(x - cur[None]).sum((1, 2)) / max(float(cur.sum()), 1.)
    return np.column_stack(((busy_removed * fn[None, None, :, 0]).sum((1, 2)),
                            downstream_work, lost_node, lost_host, moves, change))


def fit_ridge(groups, alpha=1.):
    """Equal weight per state, centered within state, standardized on train."""
    xs, ys, weights = [], [], []
    for x, y in groups:
        x, y = np.asarray(x, float), np.asarray(y, float)
        if len(x) != len(y) or len(y) < 2 or (y <= 0).any():
            raise ValueError('Invalid training group')
        xs.append(x - x.mean(0))
        log_y = np.log(y)
        ys.append(log_y - log_y.mean())
        weights.extend([1. / len(x)] * len(x))
    x, y, w = np.concatenate(xs), np.concatenate(ys), np.asarray(weights)
    scale = np.sqrt((w[:, None] * x**2).sum(0) / w.sum())
    scale[scale < 1e-12] = 1.
    z = x / scale
    beta = np.linalg.solve(z.T @ (w[:, None] * z) + alpha * np.eye(z.shape[1]),
                           z.T @ (w * y))
    return dict(scale=scale, beta=beta, coefficients=beta / scale)


def predict(model, x):
    x = np.asarray(x, float)
    return ((x - x.mean(0)) / model['scale']) @ model['beta']
