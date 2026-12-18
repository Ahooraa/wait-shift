"""Expand F6 demonstrations and fit a latency-guided placement selector."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
from functools import partial
from itertools import product
import json
from pathlib import Path
import signal
import sys

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.controllers import demand_points
from dfps.hsp import PlacementModel
from dfps.o3s import clone_scores
from testbed.diag.hsp_imitation import load, tensor
from testbed.diag.hsp_record import Recorder
from testbed.sim_sweep import one

APPS = ("650.vid", "680.excamera", "6100.1000-genome")
LOADS = (0.5, 0.7)
SEEDS = (102, 202)
TIMES = (12, 192, 432, 672)
HORIZON = 60


def swaps(target, weights, capacity, count, rng):
    layout = target.copy()
    free = capacity - layout @ weights
    remaining = count
    for _ in range(100 * count):
        a, b = rng.choice(len(layout), 2, replace=False)
        f = int(rng.integers(layout.shape[1]))
        g = int(rng.integers(layout.shape[1]))
        if f == g or layout[a, f] == 0 or layout[b, g] == 0:
            continue
        difference = weights[g] - weights[f]
        if difference > free[a] + 1e-9 or -difference > free[b] + 1e-9:
            continue
        layout[a, f] -= 1
        layout[b, g] -= 1
        layout[b, f] += 1
        layout[a, g] += 1
        free[a] -= difference
        free[b] += difference
        remaining -= 1
        if remaining == 0:
            return layout
    return None


def forecast(sim):
    """Repeat the same observed window for all candidates, without future arrivals."""
    window = min(sim.now, sim.adjuster.horizon)
    past = sim.adjuster.past_arrivals(sim)
    return [(t + repeat * window, w, origin)
            for repeat in range(1, int(np.ceil(HORIZON / window)) + 1)
            for t, w, origin in past if sim.now <= t + repeat * window < sim.now + HORIZON]


def exchange(target, weights, capacity, utility):
    """Greedily exchange pairs to increase a fixed node/function utility."""
    layout = target.copy()
    hosts, functions = np.indices(layout.shape)
    a, b = hosts.ravel()[:, None], hosts.ravel()[None, :]
    f, g = functions.ravel()[:, None], functions.ravel()[None, :]
    size_change = weights[g] - weights[f]
    gain = utility[a, g] + utility[b, f] - utility[a, f] - utility[b, g]
    compatible = (a < b) & (f != g) & (gain > 1e-12)
    for _ in range(max(1, int(layout.sum()) // 4)):
        free = capacity - layout @ weights
        feasible = compatible & (layout[a, f] > 0) & (layout[b, g] > 0)
        feasible &= (size_change <= free[a] + 1e-9) & (-size_change <= free[b] + 1e-9)
        if not feasible.any():
            break
        i, j = np.unravel_index(np.argmax(np.where(feasible, gain, -np.inf)), gain.shape)
        left, right, source, dest = a[i, 0], b[0, j], f[i, 0], g[0, j]
        layout[left, source] -= 1
        layout[right, dest] -= 1
        layout[right, source] += 1
        layout[left, dest] += 1
    return layout


def repack(target, weights, capacity, rng):
    """Repack the exact counts in descending size order with randomized host choice."""
    items = np.repeat(np.arange(len(weights)), target.sum(axis=0))
    for _ in range(30):
        layout = np.zeros_like(target)
        free = capacity.astype(float).copy()
        for f in items[np.lexsort((rng.random(len(items)), -weights[items]))]:
            viable = np.flatnonzero(free >= weights[f] - 1e-9)
            if not len(viable):
                break
            node = int(rng.choice(viable))
            layout[node, f] += 1
            free[node] -= weights[f]
        else:
            return layout
    return None


def structured_candidates(sim, target, rng, rates):
    sc = sim.sc
    points = demand_points(sc, rates, target)
    nearby = np.exp(-sc.network.h) @ points.T
    locality = nearby / np.maximum(nearby.max(axis=0), 1e-12)
    queue = np.array([[len(q) for q in row] for row in sim.queue], dtype=float)
    pressure = queue / np.maximum(target, 1)
    pressure /= np.maximum(pressure.max(axis=0), 1.0)
    yield "locality_exchange", exchange(target, sc.fw, sc.ecc, locality)
    yield "queue_exchange", exchange(target, sc.fw, sc.ecc, locality + 2 * pressure)
    yield "weighted_repack", repack(target, sc.fw, sc.ecc, rng)


def scorer(seed, structured=False):
    rng = np.random.default_rng(seed)

    def score(sim, target):
        if sim.now not in TIMES:
            return []
        sc = sim.sc
        candidates = [("f6", target)]
        if structured:
            _, rates = sim.adjuster.forecast(sim)
            alternatives = structured_candidates(sim, target, rng, rates)
        else:
            alternatives = ((f"swap{count}", swaps(target, sc.fw, sc.ecc, count, rng)) for count in (1, 3, 6))
        for name, candidate in alternatives:
            if candidate is None or any(np.array_equal(candidate, seen) for _, seen in candidates):
                continue
            if not (np.array_equal(candidate.sum(axis=0), target.sum(axis=0))
                    and (candidate >= 0).all() and (candidate @ sc.fw <= sc.ecc + 1e-9).all()):
                raise ValueError("Invalid exploration layout")
            candidates.append((name, candidate))
        arrivals = forecast(sim)
        costs = clone_scores(sim, (x for _, x in candidates), HORIZON, fc=arrivals)
        return [{"kind": name, "layout": x.tolist(), "request_seconds": cost}
                for (name, x), cost in zip(candidates, costs, strict=True)]

    return score


def generate_dir(output, app, rho, seed):
    return output / f"{app}.rho{rho:g}.s{seed}.jsonl.gz"


def timeout(signum, frame):
    raise TimeoutError("HSP trajectory exceeded its 30-minute wall-time budget")


def collect(job, *, structured=False):
    output, app, rho, seed = job
    final = generate_dir(output, app, rho, seed)
    if final.exists():
        with gzip.open(final, "rt") as fd:
            scored = sum(bool(json.loads(line)["rollouts"]) for line in fd)
        if scored == len(TIMES):
            return final
    part = final.with_suffix(".part")
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(30 * 60)
    try:
        with gzip.open(part, "wt") as fd:
            result = one(("frozen6", app, seed, 10, "memory", rho, None, None),
                         placement_recorder=Recorder(fd, score=scorer(seed, structured=structured)))
        with gzip.open(part, "rt") as fd:
            scored = sum(bool(json.loads(line)["rollouts"]) for line in fd)
        if scored != len(TIMES):
            raise RuntimeError(f"Expected {len(TIMES)} scored snapshots, got {scored}")
        part.replace(final)
        final.with_suffix(".summary.json").write_text(json.dumps(result, indent=2))
    finally:
        signal.alarm(0)
        part.unlink(missing_ok=True)
    return final


class RewardSelector(nn.Module):
    """Predict the relative benefit of each layout change using the imitation encoders."""
    def __init__(self, placement):
        super().__init__()
        self.placement = placement
        self.edge = nn.Sequential(nn.Linear(128, 64), nn.GELU(), nn.Linear(64, 2))
        nn.init.zeros_(self.edge[-1].weight)
        nn.init.zeros_(self.edge[-1].bias)

    def forward(self, state, changes):
        functions, nodes = self.placement.encode(state)
        f = functions[None].expand(len(nodes), -1, -1)
        n = nodes[:, None].expand(-1, len(functions), -1)
        coefficients = self.edge(torch.cat((f, n), dim=-1))
        added, removed = changes.clamp_min(0), (-changes).clamp_min(0)
        return ((added * coefficients[..., 0] + removed * coefficients[..., 1]).sum(dim=(1, 2))
                / (added + removed).sum(dim=(1, 2)).clamp_min(1))


def prepare(output, seed):
    samples = []
    for app, rho in product(APPS, LOADS):
        samples.extend(load(generate_dir(output, app, rho, seed)))
    return samples


def rewards(samples):
    for row, state, _ in samples:
        if not row["rollouts"]:
            continue
        target = np.asarray(row["target_layout"])
        changes = tensor([np.asarray(x["layout"]) - target for x in row["rollouts"]])
        costs = np.array([x["request_seconds"] for x in row["rollouts"]])
        yield state, changes, costs


@torch.no_grad()
def evaluate(model, samples):
    model.eval()
    details = []
    for state, changes, costs in rewards(samples):
        predicted = model(state, changes).numpy()
        choice = int(predicted.argmax())
        details.append({"f6": float(costs[0]), "selected": float(costs[choice]),
                        "best_sampled": float(costs.min()), "alternative": choice != 0,
                        "candidates": len(costs)})

    def relative(key):
        return float(np.mean([(r[key] - r["f6"]) / max(r["f6"], 1.) for r in details]) * 100)
    return dict(snapshots=len(details), alternative_selections=sum(r["alternative"] for r in details),
                selected_change_pct=relative("selected"), best_sampled_change_pct=relative("best_sampled"),
                details=details)


def fit(train_data, checkpoint):
    torch.set_num_threads(1)
    torch.manual_seed(17)
    placement = PlacementModel()
    placement.load_state_dict(torch.load(checkpoint, weights_only=True))
    optimizer = torch.optim.AdamW(placement.parameters(), lr=0.001)
    for _ in range(12):
        for i in torch.randperm(len(train_data)).tolist():
            _, state, labels = train_data[i]
            if labels is not None:
                *args, target = labels
                update(optimizer, F.cross_entropy(placement.logits(placement.encode(state), *args), target))
    imitation = {key: value.clone() for key, value in placement.state_dict().items()}

    model = RewardSelector(placement)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003)
    reward_data = list(rewards(train_data))
    losses = []
    for _ in range(12):
        epoch_losses = []
        for i in torch.randperm(len(reward_data)).tolist():
            state, changes, costs = reward_data[i]
            improvement = tensor((costs[0] - costs) / max(costs[0], 1.))
            loss = F.mse_loss(model(state, changes), improvement)
            update(optimizer, loss)
            epoch_losses.append(float(loss.detach()))
        losses.append(float(np.mean(epoch_losses)))
    return model, imitation, losses


def train(output, checkpoint):
    train_data, validation = [prepare(output, s) for s in SEEDS]
    model, imitation, losses = fit(train_data, checkpoint)
    torch.save(imitation, output / "expanded-imitation.pt")
    report = dict(training_snapshots=len(train_data), validation_snapshots=len(validation), reward_loss=losses,
                  train=evaluate(model, train_data), validation=evaluate(model, validation))
    torch.save(model.state_dict(), output / "latency-selector.pt")
    (output / "report.json").write_text(json.dumps(report, indent=2))
    print({k: v for k, v in report["validation"].items() if k != "details"}, flush=True)


def update(optimizer, loss):
    if not torch.isfinite(loss):
        raise RuntimeError("Non-finite HSP loss")
    optimizer.zero_grad(set_to_none=True)
    loss.backward()
    optimizer.step()


def read_scored(path):
    with gzip.open(path, "rt") as fd:
        rows = [json.loads(line) for line in fd]
    return [row for row in rows if row["rollouts"]]


def compare(output, previous):
    report = {}
    for seed in SEEDS:
        details = []
        for app, rho in product(APPS, LOADS):
            new = read_scored(generate_dir(output, app, rho, seed))
            old = read_scored(generate_dir(previous, app, rho, seed))
            for a, b in zip(new, old, strict=True):
                current, small = a["rollouts"], b["rollouts"]
                f6 = current[0]["request_seconds"]
                if (a["time"] != b["time"] or a["target_layout"] != b["target_layout"]
                        or not np.isclose(f6, small[0]["request_seconds"], rtol=0, atol=1e-8)):
                    raise ValueError("The two searches did not score the same F6 snapshot")
                best = min(current, key=lambda item: item["request_seconds"])
                details.append(dict(app=app, load=rho, time=a["time"], f6=f6,
                                    structured_best=best["request_seconds"], winner=best["kind"],
                                    small_best=min(item["request_seconds"] for item in small),
                                    costs={r["kind"]: r["request_seconds"] for r in current}))
        if len(details) != len(APPS) * len(LOADS) * len(TIMES):
            raise ValueError("Incomplete paired comparison")
        report[str(seed)] = dict(
            average_reduction_pct={label: float(np.mean(
                [(d["f6"] - d[label]) / max(d["f6"], 1.) for d in details])) * 100
                for label in ("structured_best", "small_best")},
            details=details,
        )
    (output / "structured-report.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print({seed: values["average_reduction_pct"] for seed, values in report.items()}, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("checkpoint", type=Path, nargs="?")
    parser.add_argument("--structured-vs", type=Path, help="Score structured layouts and compare with the original swap results")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if (args.checkpoint is None) == (args.structured_vs is None):
        parser.error("Choose a training checkpoint or --structured-vs")
    if args.structured_vs is not None and args.structured_vs.resolve() == args.output.resolve():
        parser.error("Use a separate output folder for the structured-layout results")
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        for path in executor.map(partial(collect, structured=args.structured_vs is not None), product((args.output,), APPS, LOADS, SEEDS)):
            print(f"Collected {path.name}", flush=True)
    if args.structured_vs is not None:
        compare(args.output, args.structured_vs)
    else:
        train(args.output, args.checkpoint)


if __name__ == "__main__":
    main()
