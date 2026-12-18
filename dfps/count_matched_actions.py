"""Deterministic count-preserving placement actions on a feasible layout."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Action:
    kind: str
    source: int = -1
    destination: int = -1
    function: int = -1
    exchange_function: int = -1


def apply(layout, weights, capacities, action):
    """Apply one action and reject invalid counts, indices, and capacity."""
    raw = np.asarray(layout)
    w, cap = np.asarray(weights, float), np.asarray(capacities, float)
    if raw.ndim != 2 or not np.isfinite(raw).all() or not np.equal(raw, np.floor(raw)).all():
        raise ValueError('layout must contain integer counts')
    x = raw.astype(int, copy=True)
    n, f = x.shape
    if w.shape != (f,) or cap.shape != (n,) or not np.isfinite(w).all() or not np.isfinite(cap).all() or (w <= 0).any() or (cap < 0).any() or (x < 0).any() or (x @ w > cap + 1e-9).any():
        raise ValueError('invalid layout or resources')
    if action.kind == 'keep':
        return x
    s, d, fn = action.source, action.destination, action.function
    if not (0 <= s < n and 0 <= d < n and s != d and 0 <= fn < f and x[s, fn] > 0):
        raise ValueError('invalid move')
    x[s, fn] -= 1
    x[d, fn] += 1
    if action.kind == 'swap':
        g = action.exchange_function
        if not (0 <= g < f and g != fn and x[d, g] > 0):
            raise ValueError('invalid exchange')
        x[d, g] -= 1
        x[s, g] += 1
    elif action.kind != 'move':
        raise ValueError('unknown action')
    if (x @ w > cap + 1e-9).any():
        raise ValueError('capacity exceeded')
    return x


def enumerate_actions(layout, weights, capacities):
    """Return unique feasible actions with keep first and stable ordering."""
    x = apply(layout, weights, capacities, Action('keep'))
    n, f = x.shape
    result = [Action('keep')]
    seen = {x.tobytes()}
    for s in range(n):
        for d in range(n):
            if s == d:
                continue
            for fn in range(f):
                if not x[s, fn]:
                    continue
                for a in [Action('move', s, d, fn)] + [Action('swap', s, d, fn, g) for g in range(f) if g != fn and x[d, g]]:
                    try:
                        y = apply(x, weights, capacities, a)
                    except ValueError:
                        continue
                    key = y.tobytes()
                    if key not in seen:
                        seen.add(key)
                        result.append(a)
    return result
