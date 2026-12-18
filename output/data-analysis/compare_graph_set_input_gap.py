#!/usr/bin/env python3
"""Compare old and revised Graph–Set inputs on saved MapReduce banks.

This analysis never constructs or runs a simulator. It reads completed bank
outcomes, fits models on the frozen training rows, and evaluates choices on the
frozen validation rows. The revised inputs add per-function queues, explicit
candidate replica counts, and HOST-1 transfer estimates to the existing
candidate representation.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import multiprocessing as mp
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

# The saved-bank comparison is intentionally deterministic and CPU-bounded.
# Without this, PyTorch may create a large thread pool for each tiny attention
# call, making this small study appear to hang on the shared workstation.
torch.set_num_threads(1)

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/host-network/outcome-window-study"
TRAIN_DIR = BASE / "training"
VALID_DIR = BASE / "validation"
SPLIT = ROOT / "output/data-analysis/outcome-supervised-layout-v2/split-manifest.json"
OUT = BASE / "near-boundary"
FREEZE = OUT / "input-gap-comparison-freeze.json"
RESULT = OUT / "input-gap-comparison-results.json"
PER_BANK = OUT / "input-gap-comparison-per-bank.csv"
PER_ROW = OUT / "input-gap-comparison-per-row.csv"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"

from dfps.hsp import Attention, PlacementModel
from testbed.diag.hsp_imitation import candidate_features, features
from testbed.diag.outcome_window_train import linear_features

APP = "660.map-reduce"
MODEL_SEEDS = (17, 29, 43)
EPOCHS = 80
RIDGE_ALPHA = 10.0
NEAR_TIE_PCT = 1.0


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text())


def bank_files(directory: Path) -> list[Path]:
    return sorted(directory.glob(f"{APP}.s*.d*.json"))


def read_banks(directory: Path) -> list[dict]:
    banks = []
    for path in bank_files(directory):
        record = load_json(path)
        bank = record["bank"]
        outcomes = {int(x["candidate_id"]): x for x in record["outcomes"]}
        candidates = sorted(bank["candidates"], key=lambda x: int(x["id"]))
        ids = [int(x["id"]) for x in candidates]
        if set(ids) != set(outcomes):
            raise ValueError(f"Incomplete outcome bank {path.name}")
        base = float(outcomes[0]["metrics"]["p99_makespan"])
        if not math.isfinite(base) or base <= 0:
            raise ValueError(f"Invalid F7 baseline in {path.name}")
        p = bank["provenance"]
        y = np.asarray([
            (float(outcomes[i]["metrics"]["p99_makespan"]) - base) / base
            for i in ids
        ], dtype=np.float32)
        banks.append({
            "path": path,
            "bank": bank,
            "observation": bank["observation"],
            "layouts": [x["layout"] for x in candidates],
            "ids": ids,
            "y": y,
            "base_p99_s": base,
            "seed": int(p["seed"]),
            "trace_row": int(p["trace_row"]),
            "demand": p["demand"],
            "decision": int(bank["decision_number"]),
        })
    return banks


def inventory() -> dict:
    manifest = load_json(SPLIT)
    windows = manifest["windows"]
    training = [x for x in windows if x.get("split") == "training"]
    validation = [x for x in windows if x.get("split") == "validation"]
    evaluation = [x for x in windows if x.get("split") == "final_development_evaluation"]
    train_rows = sorted(int(x["trace_row"]) for x in training)
    valid_rows = sorted(int(x["trace_row"]) for x in validation)
    eval_rows = sorted(int(x["trace_row"]) for x in evaluation)
    if set(train_rows) & set(valid_rows) or set(train_rows) & set(eval_rows) or set(valid_rows) & set(eval_rows):
        raise ValueError("Source-row split is not disjoint")
    tr, va = read_banks(TRAIN_DIR), read_banks(VALID_DIR)
    if sorted({b["trace_row"] for b in tr}) != train_rows:
        raise ValueError("Training bank rows do not match the manifest")
    if sorted({b["trace_row"] for b in va}) != valid_rows:
        raise ValueError("Validation bank rows do not match the manifest")
    if len(tr) != 96 or len(va) != 32:
        raise ValueError(f"Expected 96/32 decision banks, got {len(tr)}/{len(va)}")
    return {
        "manifest_sha256": sha256(SPLIT),
        "profile_sha256": sha256(PROFILE),
        "training_rows": train_rows,
        "validation_rows": valid_rows,
        "final_evaluation_rows": eval_rows,
        "training_bank_count": len(tr),
        "validation_bank_count": len(va),
        "final_evaluation_trace_count": len(eval_rows),
        "training_bank_sha256": {p.name: sha256(p) for p in bank_files(TRAIN_DIR)},
        "validation_bank_sha256": {p.name: sha256(p) for p in bank_files(VALID_DIR)},
        "metrics": {
            "primary": [
                "selected candidate P99 change versus F7, per bank and macro-averaged by source row",
                "selected candidate P99 change versus revised Ridge, per bank and macro-averaged by source row",
                "material win/loss/near-tie counts using -1%/+1% versus F7",
                "selection regret in seconds relative to the best saved candidate in the same bank",
            ],
            "secondary": ["top-1 best-candidate rate", "nDCG@3 using positive P99 improvement relevance"],
            "near_tie_definition": "absolute selected P99 change versus F7 below 1 percentage point",
            "no_new_simulations": True,
        },
        "evaluation_scope": "Primary comparison uses saved training-fit and validation banks. The eight final evaluation traces are descriptive inventory only because their candidate layouts and per-candidate outcomes are not archived as banks.",
    }


def verify_freeze(expected: dict) -> None:
    actual = inventory()
    if actual != expected:
        raise ValueError("Frozen input bank, manifest, profile, split or metric specification changed")


def host1_features(obs: dict, layout: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return per-node/function transfer seconds and total expected traffic."""
    profile = load_json(PROFILE)
    local_rate = float(profile["local_mb_s"])
    remote_rate = float(profile["remote_mb_s"])
    hosts = np.asarray(obs["node_to_machine"])
    n_nodes, n_functions = layout.shape
    counts = layout.sum(axis=0)
    fractions = np.divide(layout, counts[None, :], out=np.zeros_like(layout, dtype=float), where=counts[None, :] > 0)
    incoming_seconds = np.zeros((n_nodes, n_functions), dtype=float)
    total_seconds = 0.0
    cross_mb = 0.0
    same = hosts[:, None] == hosts[None, :]
    duration = np.where(same, 1.0 / local_rate, 1.0 / remote_rate)
    for workflow in obs["workflows"]:
        rate = float(workflow["rate"])
        for u, v, size in workflow["edges"]:
            u, v, size = int(u), int(v), float(size)
            u = int(workflow["functions"][u])
            v = int(workflow["functions"][v])
            source = fractions[:, u]
            for destination in range(n_nodes):
                flow = rate * size * float(np.dot(source, duration[:, destination]))
                incoming_seconds[destination, v] += flow
            pair = fractions[:, u][:, None] * fractions[:, v][None, :]
            cross_probability = float(pair[~same].sum())
            same_probability = float(pair[same].sum())
            cross_mb += rate * size * cross_probability
            total_seconds += rate * size * (cross_probability / remote_rate + same_probability / local_rate)
    return incoming_seconds, np.asarray([total_seconds, cross_mb], dtype=float)


def revised_candidate_features(obs: dict, layouts: list[list[list[float]]]):
    graph_state, history, old_local = candidate_features(obs, layouts)
    q = np.asarray(obs["queues"], dtype=float)
    current = np.asarray(obs["current_layout"], dtype=float)
    target = np.asarray(obs["target_layout"], dtype=float)
    local = []
    for layout_values in layouts:
        layout = np.asarray(layout_values, dtype=float)
        transfer_by_cell, _ = host1_features(obs, layout)
        queue_channel = np.log1p(q)
        replica_channel = np.log1p(layout)
        transfer_channel = np.log1p(transfer_by_cell)
        local.append(np.concatenate([
            np.asarray(old_local[len(local)]),
            queue_channel[..., None],
            replica_channel[..., None],
            transfer_channel[..., None],
        ], axis=-1))
    return graph_state, history, torch.as_tensor(np.asarray(local), dtype=torch.float32)


class RevisedCandidatePlacementScorer(nn.Module):
    def __init__(self, width: int = 64):
        super().__init__()
        self.encoder = PlacementModel(width)
        self.history = nn.Linear(3, width)
        self.candidate = nn.Sequential(nn.Linear(2 * width + 6, width), nn.GELU(), nn.Linear(width, width))
        self.interaction = Attention(width)
        self.pool_token = nn.Parameter(torch.zeros(1, 1, width))
        self.pool = Attention(width)
        self.output = nn.Sequential(nn.Linear(width, width), nn.GELU(), nn.Linear(width, 3))

    def forward(self, sample):
        graph_state, history, candidates = sample
        functions, nodes = self.encoder.encode(graph_state)
        if history.shape != (nodes.shape[0], 3) or candidates.ndim != 4:
            raise ValueError("Invalid revised candidate input")
        batch, n_nodes, n_functions, channels = candidates.shape
        if (n_nodes, n_functions, channels) != (nodes.shape[0], functions.shape[0], 6):
            raise ValueError("Revised candidate feature shape does not match the graph")
        nodes_with_history = nodes + self.history(history)
        node_features = nodes_with_history[None, :, None, :].expand(batch, n_nodes, n_functions, -1)
        function_features = functions[None, None, :, :].expand(batch, n_nodes, n_functions, -1)
        state = self.candidate(torch.cat((node_features, function_features, candidates), dim=-1))
        state = self.interaction(state.reshape(batch, n_nodes * n_functions, -1), state.reshape(batch, n_nodes * n_functions, -1))
        pooled = self.pool(self.pool_token.expand(batch, -1, -1), state)[:, 0]
        return self.output(pooled)


def score_old(model, bank: dict) -> np.ndarray:
    with torch.no_grad():
        return model(candidate_features(bank["observation"], bank["layouts"]))[:, 1].numpy()


def score_revised(model, bank: dict) -> np.ndarray:
    with torch.no_grad():
        return model(revised_candidate_features(bank["observation"], bank["layouts"]))[:, 1].numpy()


def revised_linear_features(bank: dict) -> np.ndarray:
    obs = bank["observation"]
    layouts = [np.asarray(x, dtype=float) for x in bank["layouts"]]
    base = linear_features(obs, bank["layouts"])
    extra = []
    q = np.asarray(obs["queues"], dtype=float)
    exec_times = np.asarray([f[0] for f in obs["functions"]], dtype=float)
    for layout in layouts:
        incoming, totals = host1_features(obs, layout)
        queue_work = q * exec_times[None, :]
        extra.append([
            float(np.sum(queue_work / (1.0 + layout))),
            float(np.sum(queue_work * (layout == 0))),
            float(totals[0]),
            float(totals[1]),
        ])
    return np.concatenate([base, np.asarray(extra, dtype=float)], axis=1)


def fit_ridge(train: list[dict]):
    x = np.concatenate([revised_linear_features(b) for b in train])
    y = np.concatenate([b["y"] for b in train])
    weights = np.concatenate([np.full(len(b["y"]), 1.0 / len(b["y"])) for b in train])
    weights *= len(weights) / weights.sum()
    mean = np.average(x, axis=0, weights=weights)
    std = np.sqrt(np.average((x - mean) ** 2, axis=0, weights=weights))
    std[std < 1e-12] = 1.0
    z = (x - mean) / std
    ymean = float(np.average(y, weights=weights))
    beta = np.linalg.solve(z.T @ (weights[:, None] * z) + RIDGE_ALPHA * np.eye(z.shape[1]), z.T @ (weights * (y - ymean)))
    return {"mean": mean, "std": std, "beta": beta, "intercept": ymean}


def score_ridge(ridge: dict, bank: dict) -> np.ndarray:
    x = (revised_linear_features(bank) - ridge["mean"]) / ridge["std"]
    return x @ ridge["beta"] + ridge["intercept"]


_FIT_CONTEXT = None


def _fit_graph_seed(seed: int):
    train, validation, train_samples, validation_samples, revised = _FIT_CONTEXT
    torch.manual_seed(seed)
    model = RevisedCandidatePlacementScorer() if revised else __import__("dfps.hsp", fromlist=["CandidatePlacementScorer"]).CandidatePlacementScorer(width=64)
    opt = torch.optim.AdamW(model.parameters(), lr=0.0003, weight_decay=0.001)
    best = None
    for epoch in range(1, EPOCHS + 1):
        model.train()
        order = torch.randperm(len(train)).tolist()
        for index in order:
            bank = train[index]
            sample = train_samples[index]
            y = torch.as_tensor(bank["y"], dtype=torch.float32)
            pred = model(sample)[:, 1]
            loss = F.smooth_l1_loss(pred, y)
            delta = y[:, None] - y[None, :]
            mask = delta >= 0.005
            if mask.any():
                loss = loss + 0.25 * F.softplus(-(pred[:, None] - pred[None, :])[mask]).mean()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
        model.eval()
        regrets = []
        for bank, sample in zip(validation, validation_samples):
            with torch.no_grad():
                pred = model(sample)[:, 1].numpy()
            choice = int(np.argmin(pred))
            regrets.append(float((bank["y"][choice] - bank["y"].min()) * bank["base_p99_s"]))
        regret = float(np.mean(regrets))
        key = (regret, epoch, seed)
        if best is None or key < best[0]:
                # Return ordinary arrays across worker boundaries. Passing
                # torch tensors asks multiprocessing to create shared-memory
                # handles, which is unavailable in the restricted runtime.
                best = (key, {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}, seed, epoch)
    print(json.dumps({
        "seed_complete": seed,
        "revised": revised,
        "best_epoch": best[3],
        "validation_regret_s": best[0][0],
    }), flush=True)
    return best


def fit_graph(train: list[dict], validation: list[dict], revised: bool):
    # These are immutable saved-bank inputs. Cache their tensor encodings once
    # so the training loop measures the model rather than reparsing JSON-shaped
    # arrays 80 times per seed. The three fixed seeds run in separate one-thread
    # CPU workers; this preserves each seed's recipe while reducing wall time.
    train_samples = [
        revised_candidate_features(b["observation"], b["layouts"]) if revised
        else candidate_features(b["observation"], b["layouts"])
        for b in train
    ]
    validation_samples = [
        revised_candidate_features(b["observation"], b["layouts"]) if revised
        else candidate_features(b["observation"], b["layouts"])
        for b in validation
    ]
    global _FIT_CONTEXT
    _FIT_CONTEXT = (train, validation, train_samples, validation_samples, revised)
    context = mp.get_context("fork")
    with context.Pool(processes=len(MODEL_SEEDS)) as pool:
        results = pool.map(_fit_graph_seed, MODEL_SEEDS)
    best = min(results, key=lambda x: x[0])
    model = RevisedCandidatePlacementScorer() if revised else __import__("dfps.hsp", fromlist=["CandidatePlacementScorer"]).CandidatePlacementScorer(width=64)
    model.load_state_dict({k: torch.as_tensor(v) for k, v in best[1].items()})
    model.eval()
    print(json.dumps({
        "fit_complete": "revised_graph_set" if revised else "old_input_graph_set",
        "best_seed": best[2], "best_epoch": best[3],
        "validation_regret_s": best[0][0],
    }), flush=True)
    return model, {"validation_regret_s": best[0][0], "seed": best[2], "epoch": best[3]}


def ndcg3(y: np.ndarray, order: np.ndarray) -> float:
    relevance = np.maximum(0.0, -y)
    k = min(3, len(y))
    discounts = np.log2(np.arange(2, k + 2))
    gains = (2.0 ** relevance[order[:k]] - 1.0) / discounts
    ideal_order = np.argsort(-relevance)
    ideal = (2.0 ** relevance[ideal_order[:k]] - 1.0) / discounts
    return float(gains.sum() / ideal.sum()) if ideal.sum() else 1.0


def evaluate(banks: list[dict], scorers: dict[str, callable]) -> tuple[list[dict], list[dict]]:
    rows = []
    for bank in banks:
        predictions = {name: np.asarray(fn(bank), dtype=float) for name, fn in scorers.items()}
        for name, scores in predictions.items():
            choice = int(np.argmin(scores))
            selected_delta = float(bank["y"][choice] * 100.0)
            selected_p99 = float(bank["base_p99_s"] * (1.0 + bank["y"][choice]))
            best_index = int(np.argmin(bank["y"]))
            rows.append({
                "model": name, "seed": bank["seed"], "trace_row": bank["trace_row"],
                "decision": bank["decision"], "demand": bank["demand"],
                "candidate_count": len(bank["y"]), "chosen_id": bank["ids"][choice],
                "selected_p99_s": selected_p99, "f7_p99_s": bank["base_p99_s"],
                "selected_delta_pct": selected_delta,
                "best_saved_delta_pct": float(bank["y"].min() * 100.0),
                "regret_s": float((bank["y"][choice] - bank["y"].min()) * bank["base_p99_s"]),
                "top1": bool(choice == best_index),
                "ndcg3": ndcg3(bank["y"], np.argsort(scores)),
            })
    groups = defaultdict(list)
    for row in rows:
        groups[(row["model"], row["trace_row"])].append(row)
    per_row = []
    for (model, trace_row), items in sorted(groups.items()):
        mean_delta = sum(x["selected_delta_pct"] for x in items) / len(items)
        mean_regret = sum(x["regret_s"] for x in items) / len(items)
        per_row.append({
            "model": model, "trace_row": trace_row, "banks": len(items),
            "mean_selected_delta_pct": mean_delta, "mean_regret_s": mean_regret,
            "material_wins": sum(x["selected_delta_pct"] <= -NEAR_TIE_PCT for x in items),
            "near_ties": sum(abs(x["selected_delta_pct"]) < NEAR_TIE_PCT for x in items),
            "material_losses": sum(x["selected_delta_pct"] >= NEAR_TIE_PCT for x in items),
            "top1_rate": sum(x["top1"] for x in items) / len(items),
            "ndcg3_mean": sum(x["ndcg3"] for x in items) / len(items),
        })
    return rows, per_row


def summarize(per_bank: list[dict], per_row: list[dict]) -> dict:
    summary = {}
    for model in sorted({x["model"] for x in per_bank}):
        b = [x for x in per_bank if x["model"] == model]
        r = [x for x in per_row if x["model"] == model]
        summary[model] = {
            "banks": len(b), "source_rows": len(r),
            "material_wins": sum(x["selected_delta_pct"] <= -NEAR_TIE_PCT for x in b),
            "near_ties": sum(abs(x["selected_delta_pct"]) < NEAR_TIE_PCT for x in b),
            "material_losses": sum(x["selected_delta_pct"] >= NEAR_TIE_PCT for x in b),
            "mean_selected_delta_pct": sum(x["selected_delta_pct"] for x in b) / len(b),
            "mean_regret_s": sum(x["regret_s"] for x in b) / len(b),
            "macro_mean_delta_pct_by_row": sum(x["mean_selected_delta_pct"] for x in r) / len(r),
            "macro_mean_regret_s_by_row": sum(x["mean_regret_s"] for x in r) / len(r),
            "top1_rate": sum(x["top1"] for x in b) / len(b),
            "ndcg3_mean": sum(x["ndcg3"] for x in b) / len(b),
        }
    return summary


def run() -> None:
    frozen = load_json(FREEZE)
    verify_freeze(frozen)
    train, validation = read_banks(TRAIN_DIR), read_banks(VALID_DIR)
    old_graph, old_meta = fit_graph(train, validation, revised=False)
    revised_graph, revised_meta = fit_graph(train, validation, revised=True)
    revised_ridge = fit_ridge(train)
    scorers = {
        "old_input_graph_set": lambda b: score_old(old_graph, b),
        "revised_graph_set": lambda b: score_revised(revised_graph, b),
        "revised_ridge": lambda b: score_ridge(revised_ridge, b),
    }
    per_bank, per_row = evaluate(validation, scorers)
    result = {
        "schema": 1,
        "status": "saved_bank_comparison",
        "no_new_simulations": True,
        "frozen_inputs": sha256(FREEZE),
        "fit_rows": frozen["training_rows"],
        "validation_rows": frozen["validation_rows"],
        "evaluation_rows_descriptive_only": frozen["final_evaluation_rows"],
        "model_selection": {"old_input_graph_set": old_meta, "revised_graph_set": revised_meta, "revised_ridge": {"alpha": RIDGE_ALPHA}},
        "input_definition": {
            "old_graph": "existing graph/set adapter with aggregate queue per node and three candidate channels",
            "revised_graph": "old channels plus per-function per-node queue length, proposed replica count and per-function per-node HOST-1 incoming transfer seconds",
            "revised_ridge": "existing ten numeric features plus queue work per function/node, queued work with no proposed replica, expected HOST-1 transfer seconds and expected cross-host MB rate",
            "host1_rates": load_json(PROFILE),
        },
        "near_tie_pct": NEAR_TIE_PCT,
        "primary_metric": "selection P99 change relative to the F7 candidate within the same saved bank, summarized per bank and macro-averaged by source row",
        "secondary_metrics": ["selection regret seconds versus best saved candidate", "top-1 best-candidate rate", "nDCG@3"],
        "summary": summarize(per_bank, per_row),
        "per_bank": per_bank,
        "per_row": per_row,
        "limitations": [
            "The primary comparison uses 32 validation banks from eight source rows. It is a saved-bank selection study, not a new closed-loop simulator evaluation.",
            "The eight final evaluation traces are not rescored because their candidate layouts and candidate outcome banks are not archived.",
            "The revised transfer estimate is an input-time HOST-1 expectation derived from workflow edges and candidate replica fractions. It is not realized future traffic.",
        ],
    }
    RESULT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    fields = list(per_bank[0])
    with PER_BANK.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(per_bank)
    fields = list(per_row[0])
    with PER_ROW.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader(); writer.writerows(per_row)
    print(json.dumps({"summary": result["summary"], "outputs": [str(RESULT), str(PER_BANK), str(PER_ROW)]}, indent=2))


def main() -> None:
    global EPOCHS
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "run"))
    parser.add_argument("--epochs", type=int, default=EPOCHS,
                        help="training epochs; default is the frozen 80-epoch recipe")
    args = parser.parse_args()
    EPOCHS = args.epochs
    if args.mode == "freeze":
        OUT.mkdir(parents=True, exist_ok=True)
        FREEZE.write_text(json.dumps(inventory(), indent=2, sort_keys=True) + "\n")
        print(FREEZE)
    else:
        run()


if __name__ == "__main__":
    main()
