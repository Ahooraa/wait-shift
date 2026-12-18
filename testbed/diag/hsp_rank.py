"""Distill candidate rankings from adaptive search and evaluate on fresh seeds."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
from itertools import product
import json
import multiprocessing
from pathlib import Path
import sys

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.hsp import PlacementModel
from testbed.diag.hsp_closed_loop import APPS, ForecastSearch, Selector, scenario, worker, write_report
from testbed.diag.hsp_explore import update
from testbed.diag.hsp_imitation import features, tensor
from testbed.diag.hsp_record import snapshot
from testbed.sim_sweep import one

TEACHER = (203, 204)
VALIDATION = (205, 206)
MARGIN = 0.005


class Ranker(nn.Module):
    def __init__(self, placement):
        super().__init__()
        self.placement = placement
        self.change = nn.Sequential(nn.Linear(131, 64), nn.GELU(), nn.Linear(64, 48))
        self.readout = nn.Sequential(nn.Linear(49, 48), nn.GELU(), nn.Linear(48, 1))

    def forward(self, state, changes):
        functions, nodes = self.placement.encode(state)
        size = changes.abs()
        layout_shape = tuple(changes.shape) + (-1,)
        n = nodes[None, :, None].expand(layout_shape)
        f = functions[None, None, :].expand(layout_shape)
        delta = torch.stack((changes.sign(), size.log1p(), (size > 0).to(size.dtype)), dim=-1)
        edges = self.change(torch.cat((n, f, delta), dim=-1))
        moves = size.sum(dim=(1, 2))
        pooled = (edges * size[..., None]).sum(dim=(1, 2)) / moves.clamp_min(1)[:, None]
        return self.readout(torch.cat((pooled, moves.log1p()[:, None]), dim=-1)).squeeze(-1)


def record_run(output, reference, app, seed):
    path = output / f"{app}.s{seed}.jsonl.gz"
    if path.exists():
        return path
    part = path.with_suffix(".part")
    try:
        with gzip.open(part, "wt") as stream:
            def record(sim, target, rates, options, scores):
                function_rates = np.zeros(len(sim.sc.functions))
                for workflow, rate in zip(sim.sc.workflows, rates):
                    np.add.at(function_rates, workflow.ft, rate)
                row = snapshot(sim, sim.cnt.T, target, rates, function_rates)
                row["rollouts"] = [] if scores is None else [
                    dict(kind=key, layout=layout.tolist(), request_seconds=score)
                    for (key, layout), score in zip(options, scores, strict=True)]
                stream.write(json.dumps(row, allow_nan=False) + "\n")

            teacher = ForecastSearch(seed, record=record)
            result = one(scenario(app, seed), placement_policy=teacher)
        old = json.loads((reference / f"{app}.s{seed}.forecast_search.json").read_text())
        if result["event_hash"] != old["event_hash"] or teacher.choices != old["selector"]["choices"]:
            raise ValueError(f"Teacher replay differs for {app} seed {seed}")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def training_banks(paths, *, against_f6=False, focus_extremes=False):
    banks = []
    for path in paths:
        with gzip.open(path, "rt") as stream:
            for line in stream:
                row = json.loads(line)
                if not row["rollouts"]:
                    continue
                costs = np.array([r["request_seconds"] for r in row["rollouts"]])
                gap = (costs[None, :] - costs[:, None]) / max(1., costs[0])
                material = gap >= MARGIN
                if against_f6:
                    material[1:, 1:] = False
                if focus_extremes:
                    material &= (costs == costs.min())[:, None] | (costs == costs.max())[None, :]
                indices = np.nonzero(material)
                if not indices[0].size:
                    continue
                changes = tensor([np.array(r["layout"]) - row["target_layout"] for r in row["rollouts"]])
                banks.append((features(row), changes, indices, tensor(np.minimum(gap[indices], 0.1)), costs))
    if not banks:
        raise ValueError("No material candidate pairs")
    return banks


@torch.no_grad()
def accuracy(model, banks):
    model.eval()
    pairs = correct = correct_choices = alternatives = 0
    for state, changes, (better, worse), weights, costs in banks:
        scores = model(state, changes).numpy()
        pairs += len(better)
        correct += int(np.sum(scores[better] > scores[worse]))
        choice = int(scores.argmax())
        alternatives += choice != 0
        correct_choices += int(costs[choice] - costs.min() < MARGIN * max(1., costs[0]))
    return dict(banks=len(banks), pairs=pairs, correct_pairs=correct,
                near_best_choices=correct_choices, alternative_choices=alternatives)


def balanced_weights(banks):
    """Equalize the two F6 preference classes after within-bank weighting."""
    base = [weights / weights.sum() for _, _, _, weights, _ in banks]
    masks = [torch.from_numpy(worse == 0) for _, _, (_, worse), _, _ in banks]
    positive = sum(float(weights[mask].sum()) for weights, mask in zip(base, masks, strict=True))
    negative = sum(float(weights[~mask].sum()) for weights, mask in zip(base, masks, strict=True))
    if min(positive, negative) <= 0:
        raise ValueError("Class balancing needs both kinds of F6 comparison")
    positive_scale, negative_scale = len(banks) / (2 * positive), len(banks) / (2 * negative)
    return [weights * torch.where(mask, positive_scale, negative_scale)
            for weights, mask in zip(base, masks, strict=True)]



def fit(paths, imitation, checkpoint, *, against_f6=False, balance_classes=False, focus_extremes=False):
    torch.set_num_threads(1)
    torch.manual_seed(17)
    banks = training_banks(paths, against_f6=against_f6, focus_extremes=focus_extremes)
    if balance_classes and not against_f6:
        raise ValueError("Class balancing requires F6-relative pairs")
    weights_by_bank = balanced_weights(banks) if balance_classes else None
    placement = PlacementModel()
    placement.load_state_dict(torch.load(imitation, weights_only=True))
    model = Ranker(placement)
    initial = accuracy(model, banks)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0003)
    losses = []
    for _ in range(24):
        model.train()
        epoch = []
        for i in torch.randperm(len(banks)).tolist():
            state, changes, (better, worse), weights, _ = banks[i]
            scores = model(state, changes)
            pair_loss = F.softplus(scores[worse] - scores[better])
            if weights_by_bank is None:
                loss = (pair_loss * weights).sum() / weights.sum()
            else:
                loss = (pair_loss * weights_by_bank[i]).sum()
            update(optimizer, loss)
            epoch.append(float(loss.detach()))
        losses.append(float(np.mean(epoch)))
    trained = accuracy(model, banks)
    part = checkpoint.with_suffix(".part")
    torch.save(model.state_dict(), part)
    part.replace(checkpoint)
    return dict(initial=initial, trained=trained, losses=losses)


def evaluate(output, app, seed, arm):
    path = output / f"{app}.s{seed}.{arm}.json"
    policy = None
    if arm == "ranker":
        torch.set_num_threads(1)
        model = Ranker(PlacementModel())
        model.load_state_dict(torch.load(output / "ranker.pt", weights_only=True))
        policy = Selector(model.eval(), seed)
    row = one(scenario(app, seed), placement_policy=policy)
    row["arm"] = arm
    if policy is not None:
        row["ranker"] = dict(choices=dict(policy.choices), extra_median_ms=float(np.median(policy.times)))
    write_report(path, row)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("teacher_runs", type=Path)
    parser.add_argument("imitation", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not args.imitation.is_file():
        parser.error(f"Imitation checkpoint not found: {args.imitation}")
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(args.workers) as pool:
        tasks = [pool.submit(worker, record_run, args.output, args.teacher_runs, app, seed)
                 for app, seed in product(APPS, TEACHER)]
        for task in as_completed(tasks):
            print(f"Verified teacher {task.result().name}", flush=True)
    training = fit([task.result() for task in tasks], args.imitation, args.output / "ranker.pt")
    write_report(args.output / "training.json", training)
    print(f"Frozen ranker: {training['trained']}", flush=True)
    with ProcessPoolExecutor(args.workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        tasks = [pool.submit(worker, evaluate, args.output, app, seed, arm)
                 for app, seed, arm in product(APPS, VALIDATION, ("f6", "ranker"))]
        runs = {}
        for task in as_completed(tasks):
            row = task.result()
            runs[row["app"], row["seed"], row["arm"]] = row
            print(f"Completed {row['app']} s{row['seed']} {row['arm']} P99={row['p99_makespan']:.3f}", flush=True)
    pairs, ratios = [], []
    for app, seed in product(APPS, VALIDATION):
        base, rank = [runs[app, seed, arm] for arm in ("f6", "ranker")]
        if base["n_arrived"] != rank["n_arrived"] or base["rho_effective"] != rank["rho_effective"]:
            raise ValueError("Nonmatching validation pair")
        pairs.append(dict(f6=base, ranker=rank))
        ratios.append([rank[key] / base[key] for key in ("p99_makespan", "avg_makespan")])
    p99, mean = np.exp(np.log(ratios).mean(axis=0))
    write_report(args.output / "report.json", dict(p99_ratio=float(p99), mean_ratio=float(mean),
                                                   training=training, pairs=pairs))


if __name__ == "__main__":
    main()
