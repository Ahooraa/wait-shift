"""Development pilot for direct, capacity-masked placement exchanges."""
import argparse
from collections import Counter
from functools import lru_cache
import gzip
from itertools import product
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from dfps.hsp import PlacementModel
from dfps.o3s import clone_scores
from testbed.diag.hsp_closed_loop import scenario, worker, write_report
from testbed.diag.hsp_explore import forecast
from testbed.diag.hsp_imitation import features, tensor
from testbed.diag.hsp_record import snapshot
from testbed.sim_sweep import one

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/hsp-direct-edit"
APPS = ("690.ml", "660.map-reduce")
TRAIN = (209, 210)
TEST = (240, 241)
ARMS = ("f6", "verified_feature", "direct_feature", "direct_graph")
METRICS = ("avg_makespan", "p50_makespan", "p99_makespan")
IMITATION = ROOT / "results/hsp-exploration-pilot/expanded-imitation.pt"


@lru_cache
def exchange_indices(nodes, functions):
    return np.array([(i, j, f, g, n)
                     for i, j in product(range(nodes), repeat=2) if i < j
                     for f, g in product(range(functions), repeat=2) if f != g
                     for n in (1, 4)], dtype=int).reshape(-1, 5)


def exchanges(row):
    base = np.asarray(row["target_layout"])
    capacity = np.asarray(row["capacity"])
    weights = np.asarray(row["functions"])[:, 2]
    free = capacity - base @ weights
    indices = exchange_indices(*base.shape)
    i, j, f, g, n = indices.T
    increase = n * (weights[g] - weights[f])
    allowed = ((base[i, f] >= n) & (base[j, g] >= n)
               & (increase <= free[i] + 1e-9) & (-increase <= free[j] + 1e-9))
    return indices[allowed]


def local_features(row, edits):
    i, j, f, g, n = edits.T
    base = np.asarray(row["target_layout"])
    functions = np.asarray(row["functions"])
    queue = np.asarray(row["queues"]) * functions[:, 0]
    work = np.stack((queue[i, f], queue[i, g], queue[j, f], queue[j, g]), axis=1)
    previous = np.stack((base[i, f], base[i, g], base[j, f], base[j, g]), axis=1)
    proposed = previous + n[:, None] * np.array([-1, 1, 1, -1])
    before = work / (previous + 0.5)
    after = work / (proposed + 0.5)
    weights = functions[:, 2]
    free = np.asarray(row["capacity"]) - base @ weights
    increase = n * (weights[g] - weights[f])
    distance = np.asarray(row["network"]["hops"])[i, j]
    scalar = np.column_stack((n, distance, free[i] - increase, free[j] + increase,
                              weights[f], weights[g], functions[f, 3], functions[g, 3]))
    inputs = np.column_stack((work, previous, proposed, before, after, scalar))
    return tensor(np.log1p(np.maximum(inputs, 0))), (before - after).sum(axis=1)


def apply_edit(row, edit):
    base = np.asarray(row["target_layout"])
    i, j, f, g, n = edit
    layout = base.copy()
    layout[i, f] -= n
    layout[i, g] += n
    layout[j, f] += n
    layout[j, g] -= n
    if ((layout < 0).any() or not np.array_equal(layout.sum(axis=0), base.sum(axis=0))
            or (layout @ np.asarray(row["functions"])[:, 2] > np.asarray(row["capacity"]) + 1e-9).any()):
        raise ValueError("Infeasible direct edit")
    return layout


class EditModel(nn.Module):
    def __init__(self, graph):
        super().__init__()
        self.local = nn.Sequential(nn.Linear(28, 32), nn.GELU(), nn.Linear(32, 1))
        self.encoder = PlacementModel() if graph else None
        if graph:
            self.context = nn.Sequential(nn.Linear(256, 32), nn.GELU(), nn.Linear(32, 1))

    def forward(self, local, edits, state):
        score = self.local(local).flatten()
        if self.encoder is not None:
            fn, node = self.encoder.encode(state)
            i, j, f, g, _ = edits.T
            score = score + self.context(torch.cat((node[i], node[j], fn[f], fn[g]), dim=-1)).flatten()
        return score


def collect(app, seed):
    rng = np.random.default_rng(seed + 5800)
    decisions = 0
    rows = []

    def record(sim, current, target, rates, function_rates, _actions):
        nonlocal decisions
        decisions += 1
        if decisions % 2 == 0:
            return
        row = snapshot(sim, current, target, rates, function_rates)
        edits = exchanges(row)
        if len(edits):
            _, proxy = local_features(row, edits)
            order = np.argsort(-proxy, kind="stable")
            chosen = np.r_[order[:2], rng.choice(order[2:], size=min(4, len(order[2:])), replace=False)]
            edits = edits[chosen]
        layouts = [target, *(apply_edit(row, edit) for edit in edits)]
        arrivals = [a for a in forecast(sim) if a[0] < sim.now + 10]
        costs = clone_scores(sim, layouts, 10, fc=arrivals)
        if len(costs) != len(layouts) or not np.isfinite(costs).all():
            raise ValueError("Incomplete training labels")
        rows.append(dict(row=row, edits=edits.tolist(), costs=costs))

    result = one(scenario(app, seed), placement_recorder=record)
    reference = ROOT / "results/hsp-horizons" / f"{app}.s{seed}.json"
    if decisions != 16 or len(rows) != 8 or result["event_hash"] != json.loads(reference.read_text())["event_hash"]:
        raise ValueError("F6 training trajectory did not reproduce")
    path = OUT / f"{app}.s{seed}.labels.json.gz"
    staging = path.with_suffix(".part")
    with gzip.open(staging, "wt") as stream:
        json.dump(rows, stream, allow_nan=False)
    staging.replace(path)
    print(app, seed, "labeled", len(rows), "states", sum(len(r["edits"]) for r in rows), "edits", flush=True)


def fit(arm):
    graph = arm == "direct_graph"
    rows = []
    for app, seed in product(APPS, TRAIN):
        with gzip.open(OUT / f"{app}.s{seed}.labels.json.gz", "rt") as stream:
            banks = json.load(stream)
        if len(banks) != 8:
            raise ValueError("Incomplete training bank")
        rows.extend(banks)
    torch.manual_seed(17)
    model = EditModel(graph)
    if graph:
        model.encoder.load_state_dict(torch.load(IMITATION, weights_only=True))
    banks = []
    for bank in rows:
        row, edits, costs = bank["row"], np.array(bank["edits"], dtype=int), np.array(bank["costs"])
        if len(edits):
            local, _ = local_features(row, edits)
            state = features(row) if graph else None
            banks.append((local, torch.as_tensor(edits), state, tensor((costs[0] - costs[1:]) / max(1., costs[0]))))
    if not banks:
        raise ValueError("No feasible training edits")
    optim = torch.optim.AdamW(model.parameters(), lr=.0003)
    generator = torch.Generator().manual_seed(17)
    losses = []
    for _ in range(24):
        total = 0.
        for k in torch.randperm(len(banks), generator=generator):
            local, edits, state, y = banks[k]
            loss = F.smooth_l1_loss(model(local, edits, state), y, beta=.03)
            if not torch.isfinite(loss):
                raise ValueError("Non-finite edit training loss")
            optim.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            optim.step()
            total += loss.item()
        losses.append(total / len(banks))
    torch.save(model.state_dict(), OUT / f"{arm}.pt")
    write_report(OUT / f"{arm}.training.json", dict(states=len(rows), active_states=len(banks), losses=losses,
                                                   edits=sum(len(bank["edits"]) for bank in rows)))
    print(arm, "trained", losses[0], losses[-1], flush=True)


class Direct:
    def __init__(self, arm):
        self.model = EditModel(arm == "direct_graph")
        self.model.load_state_dict(torch.load(OUT / f"{arm}.pt", weights_only=True))
        self.model.eval()
        self.choices = []

    @torch.no_grad()
    def __call__(self, sim, target):
        started = perf_counter()
        _, rates = sim.adjuster.forecast(sim)
        function_rates = np.zeros(sim.F)
        for workflow, rate in zip(sim.sc.workflows, rates):
            np.add.at(function_rates, workflow.ft, rate)
        row = snapshot(sim, sim.cnt.T, target, rates, function_rates)
        edits = exchanges(row)
        chosen = None
        if len(edits):
            local, _ = local_features(row, edits)
            state = features(row) if self.model.encoder is not None else None
            scores = self.model(local, torch.as_tensor(edits), state)
            if not torch.isfinite(scores).all():
                raise ValueError("Non-finite edit scores")
            best = int(scores.argmax())
            if scores[best] > 0:
                chosen = edits[best]
                target = apply_edit(row, chosen)
        self.choices.append(dict(time=sim.now, pool=len(edits), edit=None if chosen is None else chosen.tolist(),
                                 elapsed_s=perf_counter() - started))
        return target


def evaluate(app, seed, arm):
    policy = None
    if arm == "verified_feature":
        sys.path.insert(0, str(ROOT / "results/hsp-central-shortlist"))
        from run import Shortlist
        policy = Shortlist("explicit", seed)
    elif arm != "f6":
        policy = Direct(arm)

    adjuster = None

    def place(sim, target):
        nonlocal adjuster
        adjuster = sim.adjuster
        return policy(sim, target)

    result = one(scenario(app, seed), placement_policy=place if policy else None)
    result["arm"] = arm
    if policy is not None:
        result["decisions"] = policy.rows if arm == "verified_feature" else policy.choices
        timings = [r["wall_s"] for r in adjuster.log]
        if len(timings) != 16 or len(result["decisions"]) != 16:
            raise ValueError("Unexpected re-layout count")
        result["relayout_seconds"] = timings
    write_report(OUT / f"{app}.s{seed}.{arm}.json", result)
    print(app, seed, arm, "P99", result["p99_makespan"], "wall", result["wall_s"], flush=True)


def summarize():
    pairs = []
    for app, seed in product(APPS, TEST):
        cell = {arm: json.loads((OUT / f"{app}.s{seed}.{arm}.json").read_text()) for arm in ARMS}
        for field in ("app", "seed", "capacity_model", "rho_nominal", "rho_effective",
                      "peak_tasks_cap", "n_nodes", "capacity_total", "n_arrived"):
            if len({row[field] for row in cell.values()}) != 1:
                raise ValueError(f"Unpaired {field}: {app}, {seed}")
        if any(row["n_completed"] + row["n_unfinished"] != row["n_arrived"] for row in cell.values()):
            raise ValueError("Unbalanced completion counts")
        pairs.append(cell)

    def ratios(rows):
        return {arm: {ref: {m: float(np.exp(np.mean([np.log(row[arm][m] / row[ref][m]) for row in rows])))
                            for m in METRICS}
                      for ref in ARMS if ref != arm} for arm in ARMS}

    overall = ratios(pairs)
    by_app = {app: ratios([p for p in pairs if p["f6"]["app"] == app]) for app in APPS}
    p99_time = {arm: float(np.percentile([t for p in pairs for t in p[arm]["relayout_seconds"]], 99))
                for arm in ARMS[1:]}
    gate = dict(graph_contribution=overall["direct_graph"]["direct_feature"]["p99_makespan"] <= 0.98,
                pooled_p99=overall["direct_graph"]["verified_feature"]["p99_makespan"] <= 1.02,
                workload_p99=all(r["direct_graph"]["verified_feature"]["p99_makespan"] <= 1.05 for r in by_app.values()),
                decision_time=p99_time["direct_graph"] <= 0.5 * p99_time["verified_feature"],
                completion=all(p["direct_graph"]["n_unfinished"] <= p[a]["n_unfinished"]
                               for p in pairs for a in ARMS[:-1]))
    write_report(OUT / "report.json", dict(overall=overall, by_app=by_app, relayout_p99_s=p99_time,
                                          gate=gate, passed=all(gate.values()), pairs=pairs))
    print(json.dumps(gate), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name, seeds in (("collect", TRAIN), ("evaluate", TEST)):
        command = commands.add_parser(name)
        command.add_argument("app", choices=APPS)
        command.add_argument("seed", type=int, choices=seeds)
    commands.add_parser("fit").add_argument("arm", choices=ARMS[2:])
    commands.add_parser("summarize")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    torch.set_num_threads(1)
    if args.action == "collect":
        worker(collect, args.app, args.seed)
    elif args.action == "fit":
        fit(args.arm)
    elif args.action == "evaluate":
        arms = ARMS[1:]
        shift = ((args.seed - TEST[0]) + APPS.index(args.app)) % len(arms)
        for arm in (ARMS[0], *arms[shift:], *arms[:shift]):
            worker(evaluate, args.app, args.seed, arm)
    else:
        summarize()


if __name__ == "__main__":
    main()
