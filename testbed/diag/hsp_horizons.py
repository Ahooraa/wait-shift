"""Compare shorter forecasts on the saved ML and MapReduce candidate lists."""
import argparse
import gzip
import json
from pathlib import Path
from time import perf_counter

import numpy as np

from dfps.o3s import clone_scores
from testbed.diag.hsp_budget import APPS, BUDGET_S, SEEDS
from testbed.diag.hsp_closed_loop import candidates, scenario, worker, write_report
from testbed.diag.hsp_explore import HORIZON, forecast
from testbed.sim_sweep import one

HORIZONS = (10, 20)
SOURCE = Path("results/hsp-fresh-features")


def run(app, seed, out):
    with gzip.open(SOURCE / f"{app}.s{seed}.fallback.jsonl.gz", "rt") as stream:
        expected = list(map(json.loads, stream))
    saved = json.loads((SOURCE / f"{app}.s{seed}.fallback.summary.json").read_text())
    rng = np.random.default_rng(seed + 5800)
    rows = []

    def record(sim, current, target, *_):
        i = len(rows)
        row = expected[i]
        start = perf_counter()
        _, rates = sim.adjuster.forecast(sim)
        options = candidates(sim, target, rng, rates)
        upcoming = forecast(sim)
        prep_s = perf_counter() - start
        reference = row["rollouts"]
        if (sim.now != row["time"] or current.tolist() != row["current_layout"]
                or [(key, x.tolist()) for key, x in options] != [(r["kind"], r["layout"]) for r in reference]):
            raise ValueError(f"Candidate list changed at {app}, {seed}, {sim.now}")
        layouts = [x for _, x in options]
        costs = [r["request_seconds"] for r in reference]
        results = {}
        for horizon in (HORIZONS if i % 2 == 0 else HORIZONS[::-1]):
            start = perf_counter()
            arrivals = [event for event in upcoming if event[0] < sim.now + horizon]
            scores = clone_scores(sim, layouts, horizon, fc=arrivals)
            full_s = perf_counter() - start + prep_s
            start = perf_counter()
            arrivals = [event for event in upcoming if event[0] < sim.now + horizon]
            limited = clone_scores(sim, layouts, horizon, fc=arrivals, deadline=start + BUDGET_S - prep_s)
            budget_s = perf_counter() - start + prep_s
            if limited != scores[:len(limited)] or not np.isfinite(scores).all():
                raise ValueError("Short-horizon score mismatch")
            results[horizon] = dict(scores=scores, winner=int(np.argmin(scores)), full_s=full_s,
                                    budget_winner=int(np.argmin(limited)) if limited else 0,
                                    budget_count=len(limited), budget_s=budget_s)
        if i in (0, len(expected) - 1) and clone_scores(sim, layouts, HORIZON, fc=upcoming) != costs:
            raise ValueError(f"Reference scores changed at {app}, {seed}, {sim.now}")
        rows.append(dict(time=sim.now, layouts=[key for key, _ in options], reference=costs, results=results))
        if len(rows) % 4 == 0:
            print(app, seed, f"{len(rows)}/{len(expected)} lists", flush=True)

    result = one(scenario(app, seed), placement_recorder=record)
    if len(rows) != len(expected) or result["event_hash"] != saved["result"]["event_hash"]:
        raise ValueError("Source trajectory changed")
    out.mkdir(parents=True, exist_ok=True)
    write_report(out / f"{app}.s{seed}.json", dict(app=app, seed=seed, event_hash=result["event_hash"], lists=rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", choices=APPS)
    parser.add_argument("seed", type=int, choices=SEEDS)
    parser.add_argument("--out", type=Path, default=Path("results/hsp-horizons"))
    args = parser.parse_args()
    worker(run, args.app, args.seed, args.out)
