"""Small, dependency-light scenario builder for the frozen router evaluation."""
from __future__ import annotations

import hashlib
import json

import numpy as np

from dfps import traces
from dfps.nsga2 import PlacementProblem
from testbed import sebs_scenario

PROFILE = "testbed/network_profiles/host1-lan-120.json"
APPS = ("690.ml", "660.map-reduce")


def scenario(app, seed):
    if app not in APPS:
        raise ValueError(f"unsupported registered application: {app}")
    duration = 960.0
    sc, sampler = sebs_scenario.build(
        seed, rho=0.5, ne=10, duration_s=duration, apps=[app], arrivals="azure",
        weights="memory", peak_tasks_cap=0.0, network_model="HOST-1",
        network_profile=PROFILE)
    rate = np.asarray(sc.meta["rate_series"], dtype=float)
    sc.arrivals = traces.thin_arrivals(
        rate[None, :], 60.0, duration, 10, np.random.default_rng(seed + 94000))
    sc.meta.update(rho=0.5, rho_nominal=0.5,
                   rate_series=rate.tolist(), peak_tasks_cap=None,
                   n_arrivals=len(sc.arrivals))
    initial = PlacementProblem(
        sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]), fw=sc.fw
    ).random(np.random.default_rng(seed))
    return sc, sampler, initial


def digest_arrivals(sc):
    return hashlib.sha256(
        json.dumps(sc.arrivals, separators=(",", ":")).encode()).hexdigest()
