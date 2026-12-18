"""Fit the closed-loop Graph–Set route scorer on training seeds 1303–1304 only."""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import (
    GraphSetRouteRanker, choose_candidate_row, graph_inputs,
    rank_candidate_rows,
)
from testbed.diag.host1_routing_headroom import scenario

DATA = ROOT / "results/host-network/transformer-router-f7-v2"
OUT = DATA / "training"
TRAIN_SEEDS = {1303, 1304}
APPS = {"690.ml", "660.map-reduce"}
SEED = 914
EPOCHS = 300


def load_training_rows():
    manifest = json.loads((DATA / "seed-reservation.json").read_text())
    if set(map(int, manifest["seeds"])) != TRAIN_SEEDS or manifest.get("only_training") is not True:
        raise RuntimeError("training reservation mismatch; refusing to inspect other seeds")
    files = sorted((DATA / "counterfactuals").glob("*.labels.json"))
    if len(files) != 8:
        raise RuntimeError(f"expected 8 registered training panels, found {len(files)}")
    rows = []
    for path in files:
        item = json.loads(path.read_text())
        seed, app = int(item["seed"]), item["app"]
        if seed not in TRAIN_SEEDS or app not in APPS:
            raise RuntimeError(f"out-of-scope training panel: {path.name}")
        if item.get("decision", {}).get("kind") not in {"root", "late_bind"}:
            raise RuntimeError(f"unexpected decision type: {path.name}")
        if any(outcome.get("forced_applied") != (0 if outcome["node"] == item["policy_node"] else 1)
               for outcome in item["outcomes"]):
            raise RuntimeError(f"counterfactual force audit failed: {path.name}")
        baseline = next(o for o in item["outcomes"] if int(o["node"]) == int(item["policy_node"]))
        if len(item["outcomes"]) != 3:
            raise RuntimeError(f"expected three candidate outcomes: {path.name}")

        trajectory = DATA / "trajectories" / f"{app}.s{seed}.jsonl"
        target = item["decision"]
        snapshot = None
        for line in trajectory.open():
            row = json.loads(line)
            if (row["kind"] == target["kind"] and int(row["request"]) == int(target["request"])
                    and int(row["task"]) == int(target["task"])):
                snapshot = row
                break
        if snapshot is None:
            raise RuntimeError(f"decision snapshot missing for {path.name}")

        sc, _, _ = scenario(app, seed)
        functions, edges = graph_inputs(sc)
        all_rows = sorted(snapshot["candidates"], key=lambda c: int(c["node"]))
        feature_by_node = {int(c["node"]): c["features"] for c in all_rows}
        all_nodes = [int(c["node"]) for c in all_rows]
        all_features = torch.tensor([c["features"] for c in all_rows],
                                    dtype=torch.float32)
        outcomes = sorted(item["outcomes"], key=lambda x: int(x["node"]))
        nodes, label_indices, targets = [], [], []
        for outcome in outcomes:
            node = int(outcome["node"])
            if node not in feature_by_node:
                raise RuntimeError(f"candidate feature missing for node {node}: {path.name}")
            dm = np.log(max(float(outcome["mean"]), 1e-12) / max(float(baseline["mean"]), 1e-12))
            dp = np.log(max(float(outcome["p99"]), 1e-12) / max(float(baseline["p99"]), 1e-12))
            nodes.append(node)
            label_indices.append(all_nodes.index(node))
            targets.append([dm, dp, 0.5 * (dm + dp)])
        rows.append({"source": path.name, "app": app, "seed": seed,
                     "task_function": int(snapshot["function"]), "functions": functions,
                     "edges": edges, "nodes": nodes, "all_nodes": all_nodes,
                     "label_indices": torch.tensor(label_indices, dtype=torch.long),
                     "candidates": all_features,
                     "targets": torch.tensor(targets, dtype=torch.float32)})
    if len(rows) != 8:
        raise RuntimeError(f"expected 8 training states, loaded {len(rows)}")
    return manifest, rows


def main():
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    np.random.seed(SEED)
    manifest, rows = load_training_rows()
    model = GraphSetRouteRanker()
    opt = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=1e-4)
    loss_curve = []
    for _ in range(EPOCHS):
        order = np.random.permutation(len(rows))
        epoch_losses = []
        for idx in order:
            row = rows[idx]
            pred_all = model(row["functions"], row["edges"], row["task_function"], row["candidates"])
            pred = pred_all[row["label_indices"]]
            target = row["targets"]
            regression = F.smooth_l1_loss(pred, target)
            utility = target[:, 2]
            predicted_utility = 0.5 * (pred[:, 0] + pred[:, 1])
            pair_losses = []
            for i in range(len(utility)):
                for j in range(len(utility)):
                    if utility[i] + 1e-8 < utility[j]:
                        pair_losses.append(F.softplus(predicted_utility[i] - predicted_utility[j]))
            pairwise = torch.stack(pair_losses).mean() if pair_losses else predicted_utility.sum() * 0.
            loss = regression + 0.5 * pairwise
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            epoch_losses.append(float(loss.detach()))
        loss_curve.append(float(np.mean(epoch_losses)))
    if not np.isfinite(loss_curve).all():
        raise RuntimeError("non-finite loss; refusing to save checkpoint")

    model.eval()
    reports = []
    exact_best = 0
    labeled_deployment_choices = 0
    with torch.inference_mode():
        for row in rows:
            pred_all = model(row["functions"], row["edges"], row["task_function"], row["candidates"])
            candidate_rows = list(zip(row["all_nodes"],
                                      row["candidates"].tolist()))
            selected_node = choose_candidate_row(candidate_rows, pred_all.numpy(),
                                                  ranking="latency")
            selected = row["all_nodes"].index(selected_node)
            best = min(range(len(row["nodes"])), key=lambda i: (
                float(row["targets"][i, 2]), row["nodes"][i]))
            label_position = {int(index): i for i, index in enumerate(row["label_indices"].tolist())}
            selected_label = label_position.get(selected)
            if selected_label is not None:
                labeled_deployment_choices += 1
                exact_best += row["nodes"][selected_label] == row["nodes"][best]
            reports.append({"source": row["source"], "selected_node": selected_node,
                            "selected_node_has_outcome_label": selected_label is not None,
                            "realized_utility": (None if selected_label is None else
                                                 float(row["targets"][selected_label, 2])),
                            "best_labeled_node": row["nodes"][best],
                            "best_labeled_utility": float(row["targets"][best, 2]),
                            "all_candidate_predictions": pred_all.tolist()})

    OUT.mkdir(parents=True, exist_ok=True)
    checkpoint = OUT / "router_ranker_closed_loop_shared.pt"
    torch.save(model.state_dict(), checkpoint)
    report = {"study": "transformer-router-f7-v2-closed-loop-training",
              "training_only": True, "training_seeds": sorted(TRAIN_SEEDS),
              "evaluation_seeds_read": False, "states": len(rows),
              "candidate_outcomes": sum(len(r["nodes"]) for r in rows),
              "eligible_destinations_in_set_attention": sum(len(r["all_nodes"]) for r in rows),
              "labeled_deployment_choices": labeled_deployment_choices,
              "fit_among_labeled_deployment_choices": exact_best,
              "alternative_actions": 16, "objective": "equal-weight mean of log mean/P99 ratios vs behavior route",
              "training_rule": "full eligible set in Set attention; loss masked to labeled actions; Smooth-L1 on log mean/P99/average deltas; pairwise loss on the deployed average of outputs 0 and 1",
              "epochs": EPOCHS, "seed": SEED, "initial_loss": loss_curve[0],
              "final_loss": loss_curve[-1], "training_top_choice_matches_labeled_best": exact_best,
              "training_states": reports, "checkpoint": str(checkpoint.relative_to(ROOT)),
              "runtime_rule": "minimum predicted average log-delta among eligible nodes; tie by transfer then node id; no F7 fallback"}
    (OUT / "training-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "training_states"}, indent=2))


if __name__ == "__main__":
    main()
