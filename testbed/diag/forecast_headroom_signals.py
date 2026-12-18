"""Readiness-bin signals for the forecast-headroom study.

The primary error target is function-by-bin readiness. Host distributions are
diagnostic. These adapters retain the earlier 2-D node/function interface for
the placement allocator while the study runner consumes the full binned form.
"""

import numpy as np

from testbed.diag.readiness_forecast import (
    BIN_S,
    HORIZON_S,
    aggregate_readiness_events,
    rate_only_forecast,
    simple_readiness_forecast,
)


def simple_ready_bins(sim, observer, workflow_rates,
                      horizon=HORIZON_S, bin_s=BIN_S):
    """Return the decision-time forecast, including node/function/bin counts."""
    return simple_readiness_forecast(sim, observer, workflow_rates,
                                     horizon_s=horizon, bin_s=bin_s)


def simple_ready_forecast(sim, observer, workflow_rates,
                          horizon=HORIZON_S, bin_s=BIN_S):
    """Compatibility adapter: aggregate simple forecasts to node/function."""
    return simple_ready_bins(sim, observer, workflow_rates, horizon, bin_s)["node_bins"].sum(axis=0)


def hindsight_ready_bins(events, start, horizon, node_to_host, n_functions,
                         bin_s=BIN_S):
    """Return function/bin labels and native-F7 host/node distributions."""
    return aggregate_readiness_events(events, start, node_to_host, n_functions,
                                      horizon_s=horizon, bin_s=bin_s)


def hindsight_ready_forecast(events, start, horizon, n_nodes, n_functions,
                             bin_s=BIN_S):
    """Compatibility adapter: aggregate native-F7 labels to node/function."""
    labels = hindsight_ready_bins(events, start, horizon, np.arange(n_nodes),
                                  n_functions, bin_s)
    if labels["missing_destination"]:
        raise ValueError(f"Reference has {len(labels['missing_destination'])} ready tasks without destinations")
    return labels["node_bins"].sum(axis=0).astype(float)


def aggregate_ready_events(events, start, horizon, node_to_host, n_functions,
                           bin_s=BIN_S):
    """Legacy aggregate view plus the missing-host integrity list."""
    labels = hindsight_ready_bins(events, start, horizon, node_to_host,
                                  n_functions, bin_s)
    return labels["hosts"], labels["host_bins"].sum(axis=0), labels["missing_destination"]
