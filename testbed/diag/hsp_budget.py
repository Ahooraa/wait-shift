"""Run one registered two-second HSP forecast-search diagnostic cell."""
import argparse
from collections import Counter
from pathlib import Path
from time import perf_counter

import numpy as np

from dfps.o3s import clone_scores
from testbed.diag.hsp_closed_loop import candidates, scenario, worker, write_report
from testbed.diag.hsp_explore import HORIZON, forecast
from testbed.sim_sweep import one

APPS = ("690.ml", "660.map-reduce")
SEEDS = (209, 210)
BUDGET_S = 2.0


class BudgetedSearch:
    def __init__(self, seed, horizon=HORIZON):
        self.horizon = horizon
        self.rng = np.random.default_rng(seed + 5800)
        self.decisions = []

    def __call__(self, sim, target):
        start = perf_counter()
        deadline = start + BUDGET_S
        _, rates = sim.adjuster.forecast(sim)
        options = candidates(sim, target, self.rng, rates)
        available = len(options) if len(options) > 1 else 0
        scores = []
        if available and perf_counter() < deadline:
            arrivals = forecast(sim)
            if self.horizon < HORIZON:
                arrivals = [event for event in arrivals if event[0] < sim.now + self.horizon]
            scores = clone_scores(sim, (layout for _, layout in options), self.horizon,
                                  fc=arrivals, deadline=deadline)
        if not np.isfinite(scores).all():
            raise ValueError("Non-finite forecast score")
        selected = int(np.argmin(scores)) if scores else 0
        kind, layout = options[selected]
        elapsed = perf_counter() - start
        self.decisions.append(dict(t=sim.now, elapsed_s=elapsed, choice=kind, available=available,
                                   completed=len(scores), f6_verified=bool(scores),
                                   overshoot_s=max(0.0, elapsed - BUDGET_S)))
        return layout


def run(app, seed, out, horizon=HORIZON):
    policy = BudgetedSearch(seed, horizon)
    result = one(scenario(app, seed), placement_policy=policy)
    decisions = policy.decisions
    times = [d["elapsed_s"] for d in decisions]
    if not times:
        raise ValueError("No placement decisions recorded")
    arm = "budget2" if horizon == HORIZON else f"budget2-h{horizon}"
    result.update(arm=arm, horizon_s=horizon, budget_s=BUDGET_S, decisions=decisions, search=dict(
        choices=dict(Counter(d["choice"] for d in decisions)),
        completed=sum(d["completed"] for d in decisions),
        available=sum(d["available"] for d in decisions),
        median_ms=float(np.median(times) * 1000),
        p95_ms=float(np.percentile(times, 95) * 1000),
        max_ms=max(times) * 1000,
        over_budget=sum(d["overshoot_s"] > 0 for d in decisions),
        f6_unverified=sum(d["available"] > 0 and not d["f6_verified"] for d in decisions),
    ))
    out.mkdir(parents=True, exist_ok=True)
    write_report(out / f"{app}.s{seed}.{arm}.json", result)
    print(app, seed, result["p99_makespan"], result["search"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", choices=APPS)
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("--horizon", type=int, choices=(10, HORIZON), default=HORIZON)
    parser.add_argument("--out", type=Path, default=Path("results/hsp-budget2"))
    args = parser.parse_args()
    worker(run, args.app, args.seed, args.out, args.horizon)
