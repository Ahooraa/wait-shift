"""Fit the preregistered Graph–Set correction using Stage 2 training labels only."""
from __future__ import annotations

import hashlib
import json
import random
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import GraphSetRouteRanker
from dfps.projected_router import (
    FROZEN_CANDIDATE_FEATURES, FROZEN_FUNCTION_FEATURES,
    FROZEN_INFERENCE_RULE,
)

OUT = ROOT / "results/host-network/completion-time-router-v1/stage2"
DATASET = OUT / "training-labels.jsonl"
DATASET_META = OUT / "training-labels.meta.json"
TRAIN_MANIFEST = OUT.parent / "training-seed-reservation.json"
TRAIN_DIR = OUT / "training"
WIDTH = 16
INIT_SEED = 1307
EPOCHS = 400
LR = 1e-3
WEIGHT_DECAY = 1e-4
HUBER_BETA = 0.01
JOINT_BCE_WEIGHT = 0.25


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    checkpoint = TRAIN_DIR / "graph_set_completion_router.pt"
    metadata_path = TRAIN_DIR / "checkpoint.json"
    log_path = TRAIN_DIR / "training-log.json"
    if any(p.exists() for p in (checkpoint, metadata_path, log_path)):
        raise FileExistsError("training output exists; refusing to overwrite the frozen-model path")
    if not DATASET.is_file() or not DATASET_META.is_file() or not TRAIN_MANIFEST.is_file():
        raise FileNotFoundError("Stage 2 training labels and reservation are required")
    data_meta = json.loads(DATASET_META.read_text())
    if data_meta.get("training_only") is not True or data_meta.get("evaluation_manifest_opened") is not False:
        raise RuntimeError("refusing non-training or evaluation-derived labels")
    if sha(DATASET) != data_meta.get("dataset_sha256"):
        raise RuntimeError("training-label dataset checksum mismatch")
    reservation = json.loads(TRAIN_MANIFEST.read_text())
    if reservation.get("only_training") is not True:
        raise RuntimeError("training manifest is not training-only")
    rows = [json.loads(line) for line in DATASET.read_text().splitlines() if line]
    seeds = set(map(int, reservation["seeds"]))
    if not rows or any(int(row["seed"]) not in seeds for row in rows):
        raise RuntimeError("dataset includes a nonreserved seed or is empty")
    if len(rows) != 32 or sum(len(row["labels"]) for row in rows) != 68:
        raise RuntimeError("training dataset does not match the frozen 32-state/68-action panel")

    torch.set_num_threads(1)
    torch.manual_seed(INIT_SEED)
    np.random.seed(INIT_SEED)
    random.seed(INIT_SEED)
    try:
        torch.use_deterministic_algorithms(True)
    except RuntimeError:
        pass

    function_data = np.concatenate(
        [np.asarray(row["functions"], dtype=np.float32) for row in rows], axis=0)
    candidate_data = np.concatenate(
        [np.asarray(row["candidate_features"], dtype=np.float32) for row in rows], axis=0)
    fn_mean = function_data.mean(axis=0)
    fn_std = function_data.std(axis=0)
    cand_mean = candidate_data.mean(axis=0)
    cand_std = candidate_data.std(axis=0)
    fn_std[fn_std < 1e-6] = 1.0
    cand_std[cand_std < 1e-6] = 1.0

    prepared = []
    for row in rows:
        functions = (np.asarray(row["functions"], dtype=np.float32) - fn_mean) / fn_std
        candidates = (np.asarray(row["candidate_features"], dtype=np.float32) - cand_mean) / cand_std
        nodes = list(map(int, row["candidate_nodes"]))
        node_to_idx = {node: i for i, node in enumerate(nodes)}
        labels = row["labels"]
        idx = np.asarray([node_to_idx[int(label["node"])] for label in labels], dtype=np.int64)
        y = np.asarray([[label["log_mean_ratio"], label["log_p99_ratio"],
                         float(label["joint_win"])] for label in labels], dtype=np.float32)
        prepared.append((
            torch.as_tensor(functions),
            torch.as_tensor(np.asarray(row["edges"], dtype=np.float32)),
            int(row["function"]), torch.as_tensor(candidates),
            torch.as_tensor(idx), torch.as_tensor(y),
        ))

    model = GraphSetRouteRanker(width=WIDTH)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    history = []
    model.train()
    for epoch in range(1, EPOCHS + 1):
        optimizer.zero_grad(set_to_none=True)
        state_losses = []
        for functions, edges, task_function, candidates, labeled_idx, targets in prepared:
            prediction = model(functions, edges, task_function, candidates)
            selected = prediction.index_select(0, labeled_idx)
            mean_loss = F.smooth_l1_loss(selected[:, 0], targets[:, 0], beta=HUBER_BETA)
            p99_loss = F.smooth_l1_loss(selected[:, 1], targets[:, 1], beta=HUBER_BETA)
            joint_loss = F.binary_cross_entropy_with_logits(selected[:, 2], targets[:, 2])
            state_losses.append(mean_loss + p99_loss + JOINT_BCE_WEIGHT * joint_loss)
        loss = torch.stack(state_losses).mean()
        loss.backward()
        optimizer.step()
        if epoch == 1 or epoch % 20 == 0 or epoch == EPOCHS:
            history.append({"epoch": epoch, "loss": float(loss.detach())})

    model.eval()
    predictions, targets_all = [], []
    with torch.inference_mode():
        for functions, edges, task_function, candidates, labeled_idx, targets in prepared:
            prediction = model(functions, edges, task_function, candidates).index_select(0, labeled_idx)
            predictions.append(prediction.cpu().numpy())
            targets_all.append(targets.cpu().numpy())
    pred = np.concatenate(predictions)
    target = np.concatenate(targets_all)
    rmse_mean = float(np.sqrt(np.mean((pred[:, 0] - target[:, 0]) ** 2)))
    rmse_p99 = float(np.sqrt(np.mean((pred[:, 1] - target[:, 1]) ** 2)))
    joint_accuracy = float(np.mean((pred[:, 2] >= 0.0) == (target[:, 2] >= 0.5)))

    TRAIN_DIR.mkdir(parents=True, exist_ok=False)
    torch.save(model.state_dict(), checkpoint)
    checkpoint_hash = sha(checkpoint)
    metadata = {
        "study": "completion-time-router-v1-graph-set-prototype",
        "training_only": True,
        "evaluation_manifest_opened": False,
        "training_seeds": sorted(seeds),
        "apps": sorted({row["app"] for row in rows}),
        "states": len(rows), "labelled_actions": int(sum(len(row["labels"]) for row in rows)),
        "selection_sha256": data_meta["selection_sha256"],
        "dataset_sha256": sha(DATASET), "checkpoint_sha256": checkpoint_hash,
        "architecture": {"class": "GraphSetRouteRanker", "width": WIDTH,
                          "graph_attention_blocks": 2, "graph_heads": 4,
                          "candidate_set_attention_heads": 4,
                          "outputs": ["log_mean_ratio", "log_p99_ratio", "joint_win_logit"]},
        "candidate_feature_order": FROZEN_CANDIDATE_FEATURES,
        "function_feature_order": FROZEN_FUNCTION_FEATURES,
        "normalization": {"function_mean": fn_mean.tolist(), "function_std": fn_std.tolist(),
                          "candidate_mean": cand_mean.tolist(), "candidate_std": cand_std.tolist()},
        "optimizer": {"name": "Adam", "learning_rate": LR, "weight_decay": WEIGHT_DECAY,
                      "epochs": EPOCHS, "initialization_seed": INIT_SEED,
                      "huber_beta": HUBER_BETA, "joint_bce_weight": JOINT_BCE_WEIGHT,
                      "checkpoint_rule": "final epoch; no validation selection or early stopping"},
        "inference_rule": FROZEN_INFERENCE_RULE,
        "training_fit_only_diagnostics": {"rmse_log_mean": rmse_mean,
                                          "rmse_log_p99": rmse_p99,
                                          "joint_win_accuracy": joint_accuracy},
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n")
    log_path.write_text(json.dumps({"epochs": history, "loss_scale": "mean across state groups",
                                    "training_fit_only": True}, indent=2) + "\n")
    print(json.dumps({"checkpoint": str(checkpoint), "sha256": checkpoint_hash,
                      "states": len(rows), "actions": int(sum(len(row["labels"]) for row in rows)),
                      "training_fit_only": metadata["training_fit_only_diagnostics"]}), flush=True)


if __name__ == "__main__":
    main()
