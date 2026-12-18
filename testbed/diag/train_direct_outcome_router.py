"""Fit a direct Graph–Set joint-outcome ranker on reserved training labels only."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import (  # noqa: E402
    BOUNDED_CORRECTION_FEATURES, HierarchicalGraphSetOutcomeRanker,
    rank_direct_outcome_rows,
)
from testbed.diag import bounded_router_training as base  # noqa: E402

OUT = ROOT / "results/host-network/completion-time-router-v2/training"
CHECKPOINT = OUT / "direct-outcome-checkpoint.pt"
METADATA = OUT / "direct-outcome-checkpoint-metadata.json"
TRAIN_LOG = OUT / "direct-outcome-checkpoint-training-log.json"
WIDTH = 16
EPOCHS = 400
SEED = 1307
LR = 1e-3
WEIGHT_DECAY = 1e-4
HUBER_DELTA = 0.01
PAIRWISE_WEIGHT = 0.5
PAIR_THRESHOLD = 0.001


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def prepare():
    prepared, hashes = base._prepare_final_rows()
    expected_seeds = set(base.SEEDS)
    expected_apps = set(base.APPS)
    if len(prepared) != 48 or sum(len(row["actions"]) for row in prepared) != 99:
        raise RuntimeError("direct-outcome fit requires exactly 48 states and 99 labels")
    if ({int(row["seed"]) for row in prepared} != expected_seeds or
            {row["app"] for row in prepared} != expected_apps):
        raise RuntimeError("training rows differ from the registered seed/workload set")
    if any(row.get("source") not in {
            "registered-stage2-counterfactuals",
            "bootstrap-router-on-policy-branch-outcomes"} for row in prepared):
        raise RuntimeError("unregistered outcome source in training rows")
    pair_count = 0
    pair_groups = 0
    for row in prepared:
        values = {int(action["node"]): float(action["u"])
                  for action in row["actions"]}
        pairs = [(a, b) for i, a in enumerate(values) for b in list(values)[i + 1:]
                 if abs(values[a] - values[b]) > PAIR_THRESHOLD]
        pair_count += len(pairs)
        pair_groups += len(values) * (len(values) - 1) // 2
    return prepared, hashes, pair_count, pair_groups


def main():
    if any(path.exists() for path in (CHECKPOINT, METADATA, TRAIN_LOG)):
        raise FileExistsError("direct-outcome artifacts already exist; refusing overwrite")
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    try:
        torch.use_deterministic_algorithms(True)
    except RuntimeError:
        pass

    print("loading registered training-only outcomes (48 states)", flush=True)
    prepared, hashes, informative_pairs, all_pairs = prepare()
    print(json.dumps({"training_rows_ready": len(prepared),
                      "actions": sum(len(row["actions"]) for row in prepared),
                      "informative_pairs": informative_pairs,
                      "all_pairs": all_pairs}), flush=True)
    functions_raw = np.concatenate([row["functions"] for row in prepared], axis=0).astype(np.float32)
    candidate_raw = np.concatenate([
        np.asarray([c["features"] for c in row["candidates"]], dtype=np.float32)
        for row in prepared], axis=0)
    function_mean, function_std = functions_raw.mean(0), functions_raw.std(0)
    candidate_mean, candidate_std = candidate_raw.mean(0), candidate_raw.std(0)
    function_std[function_std < 1e-6] = 1.0
    candidate_std[candidate_std < 1e-6] = 1.0

    tensors = []
    for row in prepared:
        functions = torch.as_tensor((row["functions"] - function_mean) / function_std,
                                    dtype=torch.float32)
        edges = torch.as_tensor(row["edges"], dtype=torch.float32)
        raw = np.asarray([c["features"] for c in row["candidates"]], dtype=np.float32)
        features = torch.as_tensor((raw - candidate_mean) / candidate_std,
                                   dtype=torch.float32)
        hosts = torch.as_tensor([int(c["host"]) for c in row["candidates"]],
                                dtype=torch.long)
        nodes = [int(c["node"]) for c in row["candidates"]]
        indices = {node: i for i, node in enumerate(nodes)}
        label_idx = torch.as_tensor([indices[int(a["node"])] for a in row["actions"]],
                                    dtype=torch.long)
        utilities = torch.as_tensor([float(a["u"]) for a in row["actions"]],
                                    dtype=torch.float32)
        tensors.append((functions, edges, int(row["function"]), features, hosts,
                        nodes, label_idx, utilities))

    model = HierarchicalGraphSetOutcomeRanker(
        width=WIDTH, candidate_dim=len(BOUNDED_CORRECTION_FEATURES))
    optimizer = torch.optim.Adam(model.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    model.train()
    loss_by_epoch = []
    for _epoch in range(1, EPOCHS + 1):
        losses = []
        for i in np.random.permutation(len(tensors)):
            functions, edges, task_function, candidates, hosts, _nodes, label_idx, utility = tensors[i]
            graph = model.encode_functions(functions, edges)
            predicted = model.score_encoded(graph, task_function, candidates,
                                            candidate_hosts=hosts).squeeze(-1)
            pred_label = predicted.index_select(0, label_idx)
            regression = F.huber_loss(pred_label, utility, delta=HUBER_DELTA)
            pair_losses = []
            for a in range(len(utility)):
                for b in range(a + 1, len(utility)):
                    delta = float(utility[a] - utility[b])
                    if abs(delta) <= PAIR_THRESHOLD:
                        continue
                    better, worse = ((a, b) if delta < 0 else (b, a))
                    pair_losses.append(F.softplus(pred_label[better] - pred_label[worse]))
            pairwise = (torch.stack(pair_losses).mean() if pair_losses
                        else pred_label.sum() * 0.0)
            loss = regression + PAIRWISE_WEIGHT * pairwise
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(float(loss.detach()))
        loss_by_epoch.append(float(np.mean(losses)))
        if _epoch % 50 == 0:
            print(json.dumps({"epoch": _epoch, "loss": loss_by_epoch[-1]}),
                  flush=True)
    if not np.isfinite(loss_by_epoch).all():
        raise RuntimeError("direct-outcome training produced non-finite loss")

    model.eval()
    state_fit = []
    with torch.inference_mode():
        for row, tensor_row in zip(prepared, tensors):
            functions, edges, task_function, candidates, hosts, nodes, label_idx, utilities = tensor_row
            graph = model.encode_functions(functions, edges)
            scores = model.score_encoded(graph, task_function, candidates,
                                         candidate_hosts=hosts).squeeze(-1).cpu().numpy()
            feature_rows = [{"node": node,
                             "projected_finish_s": float(c["projected_finish_s"]),
                             "transfer_s": float(c["transfer_s"])}
                            for node, c in zip(nodes, row["candidates"])]
            order = rank_direct_outcome_rows(feature_rows, scores)
            selected_node = nodes[order[0]]
            label_map = {int(a["node"]): float(a["u"]) for a in row["actions"]}
            labeled_rank = sorted(label_map, key=lambda node: (
                float(scores[nodes.index(node)]),
                float(feature_rows[nodes.index(node)]["projected_finish_s"]),
                float(feature_rows[nodes.index(node)]["transfer_s"]), node))
            best_node = min(label_map, key=lambda node: (label_map[node], node))
            state_fit.append({
                "state_id": row["state_id"], "source": row["source"],
                "app": row["app"], "seed": int(row["seed"]),
                "selected_full_feasible_set_node": int(selected_node),
                "selected_node_has_outcome_label": selected_node in label_map,
                "best_labeled_node": int(best_node),
                "best_labeled_utility": float(label_map[best_node]),
                "best_labeled_ranked_node": int(labeled_rank[0]),
                "labeled_top_choice_match": int(labeled_rank[0]) == int(best_node),
                "labeled_action_count": len(label_map),
                "labeled_action_scores": {str(node): float(scores[nodes.index(node)])
                                           for node in label_map},
            })

    OUT.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), CHECKPOINT)
    checkpoint_hash = sha256(CHECKPOINT)
    meta = {
        "study": "direct-outcome-graph-set-router-training",
        "training_only": True, "evaluation_manifest_opened": False,
        "training_seeds": list(base.SEEDS), "apps": list(base.APPS),
        "training_states": len(prepared),
        "labeled_actions": int(sum(len(row["actions"]) for row in prepared)),
        "architecture": {"class": "HierarchicalGraphSetOutcomeRanker",
                         "width": WIDTH,
                         "candidate_dim": len(BOUNDED_CORRECTION_FEATURES),
                         "outputs": ["joint_log_outcome_utility"],
                         "graph_layers": 2, "host_attention": True,
                         "set_attention": True},
        "candidate_features": list(BOUNDED_CORRECTION_FEATURES),
        "target": "U = 0.5*(log(mean_candidate/mean_reference) + log(P99_candidate/P99_reference)); lower is better",
        "objective": {"regression": "Huber on U", "huber_delta": HUBER_DELTA,
                      "pairwise": "logistic ranking within each state for |delta U| > 0.001",
                      "pairwise_weight": PAIRWISE_WEIGHT,
                      "informative_pairs": informative_pairs,
                      "all_within_state_pairs": all_pairs},
        "runtime_rule": "minimize predicted joint log outcome utility; ties by projected finish, transfer seconds, then node index; no F7 route-score fallback",
        "optimizer": {"name": "Adam", "learning_rate": LR,
                      "weight_decay": WEIGHT_DECAY, "epochs": EPOCHS,
                      "seed": SEED, "gradient_clip_norm": 1.0,
                      "checkpoint_epoch": "final"},
        "normalization": {"function_mean": function_mean.astype(float).tolist(),
                          "function_std": function_std.astype(float).tolist(),
                          "candidate_mean": candidate_mean.astype(float).tolist(),
                          "candidate_std": candidate_std.astype(float).tolist()},
        "source_hashes": hashes,
        "training_fit_only": {"initial_loss": loss_by_epoch[0],
                              "final_loss": loss_by_epoch[-1],
                              "states_with_label_fit": sum(x["labeled_top_choice_match"]
                                                            for x in state_fit),
                              "states": state_fit},
        "checkpoint": str(CHECKPOINT.relative_to(ROOT)),
        "checkpoint_sha256": checkpoint_hash,
    }
    metadata_tmp = METADATA.with_suffix(METADATA.suffix + ".tmp")
    metadata_tmp.write_text(json.dumps(meta, indent=2) + "\n")
    metadata_tmp.replace(METADATA)
    log = {"training_only": True, "evaluation_manifest_opened": False,
           "loss_by_epoch": loss_by_epoch}
    log_tmp = TRAIN_LOG.with_suffix(TRAIN_LOG.suffix + ".tmp")
    log_tmp.write_text(json.dumps(log, indent=2) + "\n")
    log_tmp.replace(TRAIN_LOG)
    print(json.dumps({"trained": meta["study"], "states": len(prepared),
                      "labels": meta["labeled_actions"],
                      "informative_pairs": informative_pairs,
                      "all_pairs": all_pairs,
                      "training_top_choice_matches": meta["training_fit_only"]["states_with_label_fit"],
                      "initial_loss": loss_by_epoch[0], "final_loss": loss_by_epoch[-1],
                      "checkpoint_sha256": checkpoint_hash,
                      "evaluation_manifest_opened": False}, indent=2), flush=True)


if __name__ == "__main__":
    main()
