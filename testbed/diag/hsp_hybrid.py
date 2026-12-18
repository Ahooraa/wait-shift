"""Evaluate a two-candidate shortlist with forecast verification."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import Counter
from itertools import product
import gzip
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.o3s import clone_scores
from testbed.diag.hsp_candidate_features import APPS, ROOT, fit, proxies, read
from testbed.diag.hsp_closed_loop import ForecastSearch, candidates, scenario, worker, write_report
from testbed.diag.hsp_explore import HORIZON, forecast
from testbed.diag.hsp_fresh_features import SEEDS
from testbed.sim_sweep import one

OUT = ROOT / "hsp-hybrid"


def shortlist(predict, row, layouts):
    base = layouts[0]
    baseline = proxies(row, base)
    features = []
    for layout in layouts[1:]:
        delta = np.abs(layout - base)
        features.append([delta.sum(), np.count_nonzero(delta), delta.max(),
                         *((baseline - proxies(row, layout)) / np.maximum(1., baseline))])
    if not features:
        return [0]
    return [0, *(1 + np.argsort(-predict(np.asarray(features)), kind="stable")[:2])]


def state(sim, rates):
    return {
        "queues": [[len(q) for q in row] for row in sim.queue],
        "functions": [[f.exec_time] for f in sim.sc.functions],
        "network": {"hops": sim.sc.network.h},
        "workflows": [dict(functions=w.ft, edges=[(u, v, size) for (u, v), size in w.ss.items()], rate=rate)
                      for w, rate in zip(sim.sc.workflows, rates)],
    }


class Hybrid:
    def __init__(self, predict, seed):
        self.predict = predict
        self.rng = np.random.default_rng(seed + 5800)
        self.times = []
        self.choices = Counter()
        self.calls = 0

    def __call__(self, sim, target):
        start = perf_counter()
        _, rates = sim.adjuster.forecast(sim)
        options = candidates(sim, target, self.rng, rates)
        ids = shortlist(self.predict, state(sim, rates), [x for _, x in options])
        arrivals = forecast(sim)
        if len(ids) > 1:
            scores = clone_scores(sim, (options[i][1] for i in ids), HORIZON, fc=arrivals)
            if not np.isfinite(scores).all():
                raise ValueError("Non-finite shortlist cost")
            self.calls += len(ids)
            key, layout = options[ids[int(np.argmin(scores))]]
        else:
            key, layout = options[0]
        self.choices[key] += 1
        self.times.append((perf_counter() - start) * 1000)
        return layout


def predictor():
    paths = [ROOT / "hsp-adaptive-rank" / f"{a}.s{s}.jsonl.gz" for a,s in product(APPS,(203,204))]
    paths += sorted((ROOT / "hsp-mixed-rank").glob("*.s207.*.jsonl.gz"))
    return fit(list(read(paths)), 6)


def run(app, seed, arm):
    path = OUT / f"{app}.s{seed}.{arm}.json"
    if path.exists():
        return json.loads(path.read_text())
    policy = {"full": lambda: ForecastSearch(seed), "hybrid": lambda: Hybrid(predictor(), seed),
              "f6": lambda: None}[arm]()
    result = one(scenario(app, seed), placement_policy=policy)
    result["arm"] = arm
    if policy is not None:
        result["search"] = dict(median_ms=float(np.median(policy.times)), choices=dict(policy.choices))
    if arm == "hybrid":
        result["search"]["clone_calls"] = policy.calls
    write_report(path, result)
    return result


def offline():
    predict = predictor()
    gains = []
    calls = full_calls = 0
    for app, seed in product(APPS, SEEDS):
        with gzip.open(ROOT / "hsp-fresh-features" / f"{app}.s{seed}.fallback.jsonl.gz", "rt") as stream:
            for row in map(json.loads, stream):
                bank = row["rollouts"]
                if not bank:
                    continue
                costs = np.array([b["request_seconds"] for b in bank])
                ids = shortlist(predict, row, [np.array(b["layout"]) for b in bank])
                gains.append((costs[0] - np.array([costs[ids].min(), costs.min()])) / max(1., costs[0]))
                calls += len(ids) if len(ids) > 1 else 0
                full_calls += len(bank) if len(bank) > 1 else 0
    hybrid, full = 100 * np.mean(gains, axis=0)
    return dict(lists=len(gains), hybrid_gain_pct=float(hybrid), full_gain_pct=float(full),
                clone_calls=calls, full_clone_calls=full_calls)


def main():
    OUT.mkdir(exist_ok=True)
    first = offline()
    write_report(OUT / "offline.json", first)
    print(first, flush=True)
    runs = {}
    with ProcessPoolExecutor(6) as pool:
        specs = list(product(APPS, SEEDS, ("full", "hybrid", "f6")))
        jobs = {pool.submit(worker, run, *spec): spec for spec in specs}
        for task in as_completed(jobs):
            key = jobs[task]
            runs[key] = task.result()
            print(key, runs[key]["p99_makespan"], flush=True)
    cells = []
    for app, seed in product(APPS, SEEDS):
        cell = {arm: runs[app, seed, arm] for arm in ("f6", "hybrid", "full")}
        if len({r["n_arrived"] for r in cell.values()}) != 1:
            raise ValueError("Paired arrivals differ")
        cells.append(cell)
    write_report(OUT / "report.json", dict(offline=first, cells=cells))


if __name__ == "__main__":
    main()
