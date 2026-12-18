"""Train on forecast labels and evaluate a frozen HSP reranker in full F6 runs."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
from itertools import product
import json
from pathlib import Path
import signal
import sys
from time import perf_counter

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.hsp import PlacementModel
from dfps.o3s import clone_scores
from testbed.diag.hsp_explore import (HORIZON, TIMES, RewardSelector, fit, forecast, repack,
                                     structured_candidates, swaps, timeout)
from testbed.diag.hsp_imitation import features, load, tensor
from testbed.diag.hsp_record import Recorder, snapshot
from testbed.sebs_scenario import PEAK_TASKS_CAP
from testbed.sim_sweep import one

APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
TRAIN = (103, 104)
VALIDATE = (203, 204)


def scenario(app, seed):
    return "frozen6", app, seed, 10, "memory", 0.5, PEAK_TASKS_CAP, None


def candidates(sim, f6, rng, rates):
    weights, capacity = sim.sc.fw, sim.sc.ecc
    options = [("f6", f6)]
    trials = [("repack", repack(f6, weights, capacity, rng))]
    trials.extend((f"swap{n}", swaps(f6, weights, capacity, n, rng)) for n in (2, 5, 10))
    trials.append(next(structured_candidates(sim, f6, rng, rates)))
    for key, layout in trials:
        if layout is None or any(np.array_equal(layout, option) for _, option in options):
            continue
        if (not np.array_equal(layout.sum(axis=0), f6.sum(axis=0)) or (layout < 0).any()
                or (layout @ weights > capacity + 1e-9).any()):
            raise ValueError("Infeasible selector candidate")
        options.append((key, layout))
    return options


def demonstration(output, app, seed):
    path = output / f"{app}.s{seed}.jsonl.gz"
    if path.exists():
        return path
    rng = np.random.default_rng(seed + 5800)

    def labels(sim, target):
        if sim.now not in TIMES:
            return []
        _, rates = sim.adjuster.forecast(sim)
        arrival_forecast = forecast(sim)
        options = candidates(sim, target, rng, rates)
        costs = clone_scores(sim, (x for _, x in options), HORIZON, fc=arrival_forecast)
        return [dict(kind=key, layout=x.tolist(), request_seconds=cost)
                for (key, x), cost in zip(options, costs, strict=True)]

    part = path.with_suffix(".part")
    with gzip.open(part, "wt") as stream:
        one(scenario(app, seed), placement_recorder=Recorder(stream, score=labels))
    with gzip.open(part, "rt") as stream:
        if sum(bool(json.loads(line)["rollouts"]) for line in stream) != len(TIMES):
            raise ValueError("Missing scored demonstration snapshots")
    part.replace(path)
    return path


class Selector:
    def __init__(self, model, seed, observe=None):
        self.model = model
        self.rng = np.random.default_rng(seed + 5800)
        self.choices = Counter()
        self.times = []
        self.observe = observe

    @torch.no_grad()
    def __call__(self, sim, target):
        start = perf_counter()
        _, rates = sim.adjuster.forecast(sim)
        options = candidates(sim, target, self.rng, rates)
        if len(options) > 1:
            function_rates = np.zeros(len(sim.sc.functions))
            for workflow, rate in zip(sim.sc.workflows, rates):
                np.add.at(function_rates, workflow.ft, rate)
            row = snapshot(sim, sim.cnt.T, target, rates, function_rates)
            scores = self.model(features(row), tensor([layout - target for _, layout in options]))
            if not torch.isfinite(scores).all():
                raise ValueError("Non-finite selector scores")
            chosen = int(scores.argmax())
        else:
            scores = torch.zeros(1)
            chosen = 0
        if self.observe is not None:
            self.observe(sim, options, scores, chosen)
        key, layout = options[chosen]
        self.times.append((perf_counter() - start) * 1000)
        self.choices[key] += 1
        return layout


class ForecastSearch:
    def __init__(self, seed, record=None):
        self.rng = np.random.default_rng(seed + 5800)
        self.choices = Counter()
        self.times = []
        self.record = record

    def __call__(self, sim, target):
        start = perf_counter()
        _, rates = sim.adjuster.forecast(sim)
        options = candidates(sim, target, self.rng, rates)
        if len(options) > 1:
            arrivals = forecast(sim)
            scores = clone_scores(sim, (layout for _, layout in options), HORIZON, fc=arrivals)
            if not np.isfinite(scores).all():
                raise ValueError("Non-finite forecast score")
            choice = int(np.argmin(scores))
        else:
            choice = 0
            scores = None
        if self.record is not None:
            self.record(sim, target, rates, options, scores)
        key, layout = options[choice]
        self.choices[key] += 1
        self.times.append((perf_counter() - start) * 1000)
        return layout


def validation(output, app, seed, arm):
    path = output / f"{app}.s{seed}.{arm}.json"
    if path.exists():
        return json.loads(path.read_text())
    policy = None
    if arm == "selector":
        torch.set_num_threads(1)
        model = RewardSelector(PlacementModel())
        model.load_state_dict(torch.load(output / "selector.pt", weights_only=True))
        policy = Selector(model.eval(), seed)
    elif arm == "forecast_search":
        policy = ForecastSearch(seed)
    row = one(scenario(app, seed), placement_policy=policy)
    row["arm"] = arm
    if policy is not None:
        if not policy.times:
            raise ValueError("Selector never ran")
        row["selector"] = {"choices": dict(policy.choices), "extra_median_ms": float(np.median(policy.times))}
    write_report(path, row)
    return row


def worker(fn, *args):
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(30 * 60)
    try:
        return fn(*args)
    finally:
        signal.alarm(0)


def write_report(path, row):
    part = path.with_suffix(".part")
    part.write_text(json.dumps(row, indent=2, allow_nan=False))
    part.replace(path)


def search(output, controls, workers):
    rows = []
    with ProcessPoolExecutor(workers) as pool:
        tasks = [pool.submit(worker, validation, output, app, seed, "forecast_search")
                 for app, seed in product(APPS, VALIDATE)]
        for task in as_completed(tasks):
            row = task.result()
            rows.append(row)
            print(f"Completed {row['app']} s{row['seed']} search P99={row['p99_makespan']:.3f}", flush=True)
    ratios = []
    pairs = []
    for test in sorted(rows, key=lambda row: (row["app"], row["seed"])):
        base = json.loads((controls / f"{test['app']}.s{test['seed']}.f6.json").read_text())
        for key in ("n_arrived", "rho_effective", "capacity_model", "peak_tasks_cap", "n_nodes"):
            if base[key] != test[key]:
                raise ValueError(f"Paired controls differ on {key}")
        ratios.append([test[key] / base[key] for key in ("p99_makespan", "avg_makespan")])
        pairs.append(dict(f6=base, search=test))
    p99, mean = np.exp(np.log(ratios).mean(axis=0))
    write_report(output / "report.json", dict(p99_ratio=float(p99), mean_ratio=float(mean), pairs=pairs))



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("imitation", type=Path, nargs="?")
    parser.add_argument("--forecast-search-vs", type=Path, help="Run direct forecast search against existing F6 controls")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if (args.imitation is None) == (args.forecast_search_vs is None):
        parser.error("Choose an imitation checkpoint or --forecast-search-vs")
    if args.forecast_search_vs and args.forecast_search_vs.resolve() == args.output.resolve():
        parser.error("Use a separate output folder for the forecast search")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.forecast_search_vs:
        search(args.output, args.forecast_search_vs, args.workers)
        return
    with ProcessPoolExecutor(args.workers) as pool:
        work = [pool.submit(worker, demonstration, args.output, app, seed) for app, seed in product(APPS, TRAIN)]
        for task in as_completed(work):
            print(f"Recorded {task.result().name}", flush=True)
    train_data = []
    for task in work:
        train_data.extend(load(task.result()))
    model, _, losses = fit(train_data, args.imitation)
    torch.save(model.state_dict(), args.output / "selector.pt")
    print(f"Frozen selector after {len(train_data)} snapshots", flush=True)

    # Spawn a fresh process pool after PyTorch has trained in the parent.
    import multiprocessing
    with ProcessPoolExecutor(args.workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        work = [pool.submit(worker, validation, args.output, app, seed, arm)
                for app, seed, arm in product(APPS, VALIDATE, ("f6", "selector"))]
        rows = {}
        for task in as_completed(work):
            row = task.result()
            rows[row["app"], row["seed"], row["arm"]] = row
            print(f"Completed {row['app']} s{row['seed']} {row['arm']} P99={row['p99_makespan']:.3f}", flush=True)
    ratios = []
    for app, seed in product(APPS, VALIDATE):
        base, test = [rows[app, seed, arm] for arm in ("f6", "selector")]
        if base["n_arrived"] != test["n_arrived"]:
            raise ValueError("Validation arms received different arrivals")
        ratios.append([test[key] / base[key] for key in ("p99_makespan", "avg_makespan")])
    p99, mean = np.exp(np.log(ratios).mean(axis=0))
    write_report(args.output / "report.json", dict(p99_ratio=float(p99), mean_ratio=float(mean), training_snapshots=len(train_data),
                 scored_training_snapshots=sum(bool(row["rollouts"]) for row, _, _ in train_data),
                 reward_loss=losses, validation=list(rows.values())))


if __name__ == "__main__":
    main()
