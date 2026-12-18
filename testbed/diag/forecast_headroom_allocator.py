"""Frozen count-preserving allocator for the readiness forecast study.

This module accepts a decision-time node-by-function readiness forecast (or
the corresponding native-F7 hindsight label). It never captures traces or
launches simulations.
"""

import numpy as np

from testbed.diag.host1_joint_retention import (
    check_layout,
    solve_layout,
)
from testbed.diag.forecast_headroom_signals import (
    hindsight_ready_forecast,
    simple_ready_forecast,
)


def allocate(current, target, weights, capacity, demand, service_mean,
             cold_start):
    """Minimize the frozen linearized queue-work proxy plus startup.

    For ready-task counts ``D[n,f]`` and F7 proposal ``T[n,f]``, the proxy is
    ``sum(D[n,f] * mu[f] / (x[n,f] + 1))`` seconds. Its gradient at ``T`` gives
    the linear MILP coefficient ``-D[n,f] * mu[f] / (T[n,f] + 1)^2``. The
    HOST-1 transfer rates affect the route-aware readiness forecast and are
    used in the diagnostic host-distribution/traffic reports, but are not an
    extra fitted or hand-weighted term in this registered allocator objective.
    Newly added replicas pay their function's nominal cold-start time. Request
    moves remain fixed to F7 and are reported as outcomes.
    """
    current = np.asarray(current, dtype=int)
    target = np.asarray(target, dtype=int)
    demand = np.asarray(demand, dtype=float)
    if demand.shape != target.shape or not np.isfinite(demand).all() or (demand < 0).any():
        raise ValueError("Demand must be finite, nonnegative, and match the layout")
    if target.ndim != 2 or (target.sum(axis=0) < 1).any():
        raise ValueError("The target must retain at least one replica of every function")
    service_mean = np.asarray(service_mean, dtype=float)
    cold_start = np.asarray(cold_start, dtype=float)
    if (service_mean.shape != (target.shape[1],) or cold_start.shape != service_mean.shape
            or not np.isfinite(service_mean).all() or not np.isfinite(cold_start).all()
            or (service_mean <= 0).any() or (cold_start < 0).any()):
        raise ValueError("Service means and cold-start times must be finite function vectors")
    check_layout(target, target, current, weights, capacity)
    queue_benefit = (demand * service_mean[None, :]) / (target + 1.0) ** 2
    objective = -queue_benefit
    startup_cost = np.broadcast_to(cold_start[None, :], target.shape).copy()
    layout, info = solve_layout(current, target, weights, capacity, objective,
                                change_objective=startup_cost)
    check_layout(layout, target, current, weights, capacity)
    info["objective_definition"] = "linearized queue-work seconds + added-replica cold-start seconds"
    info["queue_proxy_seconds_before"] = float(np.sum(demand * service_mean[None, :] / (target + 1.0)))
    info["queue_proxy_seconds_after"] = float(np.sum(demand * service_mean[None, :] / (layout + 1.0)))
    return layout, info


class ForecastPlacementPolicy:
    """Apply the same frozen allocator to either forecast source."""

    takes_rates = True

    def __init__(self, mode, observer, reference_events=None, horizon=60.0):
        if mode not in ("simple", "hindsight"):
            raise ValueError("Unknown forecast mode")
        if mode == "hindsight" and reference_events is None:
            raise ValueError("Hindsight requires reference events")
        self.mode = mode
        self.observer = observer
        self.reference_events = reference_events
        self.horizon = horizon
        self.decisions = []

    def __call__(self, sim, target, workflow_rates, function_rates):
        eligible = (float(sim.warmup) <= float(sim.now) < float(sim.duration)
                    and float(sim.now) + float(self.horizon) <= float(sim.t_end) + 1e-9)
        if not eligible:
            self.decisions.append({"time": float(sim.now), "eligible": False,
                                   "layout": target.tolist(), "reason": "incomplete_forecast_horizon"})
            return target
        if self.mode == "simple":
            demand = simple_ready_forecast(sim, self.observer, workflow_rates, self.horizon)
        else:
            demand = hindsight_ready_forecast(self.reference_events, sim.now, self.horizon, sim.N, sim.F)
        layout, info = allocate(sim.cnt.T.copy(), target, sim.sc.fw, sim.sc.ecc,
                                demand, sim.exec_time, sim.cold_start)
        self.decisions.append({"time": float(sim.now), "eligible": True,
                               "demand": demand.tolist(),
                               "target": target.tolist(), "layout": layout.tolist(),
                               "solver": info})
        return layout
