"""Train a direct F7 route scorer using only the original training traces."""
import json
import sys
from pathlib import Path

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import GraphSetRouteRanker, graph_inputs
from testbed.diag.host1_routing_headroom import scenario

OUT = ROOT / "results/host-network/transformer-router-f7-v1"
SOURCE = ROOT / "results/host-network/transformer-router-v1"
APPS = ("690.ml", "660.map-reduce")


def load_rows():
    reservation = json.loads((SOURCE / "seed-reservation.json").read_text())
    allowed = set(map(int, reservation["training_seeds"]))
    rows = []
    for path in sorted((SOURCE / "counterfactual-labels").glob("*.labels.json")):
        item = json.loads(path.read_text())
        seed = int(item["seed"])
        if seed not in allowed or item["app"] not in APPS:
            raise RuntimeError(f"training input outside original train reservation: {path.name}")
        if len(item["outcomes"]) != 4:
            raise RuntimeError(f"incomplete candidate panel: {path.name}")
        base = next(x for x in item["outcomes"] if int(x["node"]) == int(item["f7_node"]))
        snapshots = SOURCE / "training" / f"{item['app']}.s{seed}.jsonl"
        decision = item["decision"]
        snap = None
        for line in snapshots.open():
            candidate = json.loads(line)
            if (candidate["kind"] == decision["kind"] and
                    int(candidate["request"]) == int(decision["request"]) and
                    int(candidate["task"]) == int(decision["task"])):
                snap = candidate
                break
        if snap is None:
            raise RuntimeError(f"missing training snapshot: {path.name}")
        sc, _, _ = scenario(item["app"], seed)
        funcs, edges = graph_inputs(sc)
        selected = {(int(c["node"])): c for c in snap["candidates"]}
        scores = []
        targets = []
        for outcome in item["outcomes"]:
            feat = selected[int(outcome["node"])]
            # Drop is_f7_choice: the runtime router must not query or imitate
            # the original router to form its input.
            scores.append([
                int(feat["node"]) / 9., np.log1p(feat["queue"]),
                np.log1p(feat["replicas"]), np.log1p(feat["idle"]),
                np.log1p(feat["busy_or_cold"]), np.log1p(max(0., feat["free_weight"])),
                np.log1p(max(0., feat["free_storage"])),
                np.log1p(feat["transfer_s"] * 1000.)])
            targets.append([
                np.log(max(outcome["mean"], 1e-12) / max(base["mean"], 1e-12)),
                np.log(max(outcome["p99"], 1e-12) / max(base["p99"], 1e-12))])
        targets = np.asarray(targets, dtype=np.float32)
        rows.append({"app": item["app"], "seed": seed,
                     "task_function": int(snap["function"]),
                     "functions": funcs, "edges": edges,
                     "candidates": torch.tensor(scores, dtype=torch.float32),
                     "targets": targets,
                     "joint": torch.tensor(np.all(targets < 0, axis=1), dtype=torch.float32),
                     "nodes": [int(x["node"]) for x in item["outcomes"]]})
    if len(rows) != 16:
        raise RuntimeError(f"expected 16 registered training states, got {len(rows)}")
    return reservation, rows


def main():
    torch.set_num_threads(1)
    torch.manual_seed(914)
    np.random.seed(914)
    reservation, rows = load_rows()
    y = np.concatenate([r["targets"] for r in rows])
    scale = torch.tensor(np.maximum(y.std(0), 1e-6), dtype=torch.float32)
    positives = sum(int(r["joint"].sum()) for r in rows)
    negatives = sum(len(r["joint"]) - int(r["joint"].sum()) for r in rows)
    if positives == 0 or negatives == 0:
        raise RuntimeError("need both joint improvements and non-improvements in training labels")

    model = GraphSetRouteRanker()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=1e-4)
    loss_history = []
    for _ in range(300):
        order = np.random.permutation(len(rows))
        losses = []
        for idx in order:
            row = rows[idx]
            pred = model(row["functions"], row["edges"], row["task_function"],
                         row["candidates"])
            target = torch.tensor(row["targets"], dtype=torch.float32)
            joint = row["joint"]
            regression = F.smooth_l1_loss(pred[:, :2] / scale, target / scale)
            bce = F.binary_cross_entropy_with_logits(pred[:, 2], joint, reduction="none")
            pos, neg = joint > 0.5, joint <= 0.5
            balanced = ((bce[pos].mean() + bce[neg].mean()) / 2
                        if pos.any() and neg.any() else bce.mean())
            pairwise = (F.softplus(-(pred[pos, 2, None] - pred[neg, 2][None, :])).mean()
                        if pos.any() and neg.any() else pred[:, 2].sum() * 0.)
            loss = 0.2 * regression + balanced + 0.5 * pairwise
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
            optimizer.step()
            losses.append(float(loss.detach()))
        loss_history.append(float(np.mean(losses)))
    if not np.isfinite(loss_history).all():
        raise RuntimeError("non-finite training loss; checkpoint will not be saved")

    model.eval()
    states = []
    route_choices = []
    with torch.inference_mode():
        for row in rows:
            prediction = model(row["functions"], row["edges"], row["task_function"],
                               row["candidates"]).numpy()
            # The model always selects an eligible destination. This rule has
            # no threshold and never calls the old F7 router.
            choice = min(range(len(row["nodes"])), key=lambda i: (
                -float(prediction[i, 2]),
                float(row["candidates"][i, 7]), row["nodes"][i]))
            route_choices.append(int(row["nodes"][choice]))
            states.append({"app": row["app"], "seed": row["seed"],
                           "candidate_nodes": row["nodes"],
                           "selected_node": row["nodes"][choice],
                           "joint_logits": prediction[:, 2].tolist()})
    out = OUT / "training"
    out.mkdir(parents=True, exist_ok=True)
    checkpoint = out / "router_ranker.pt"
    torch.save(model.state_dict(), checkpoint)
    report = {"study": "transformer-router-f7-v1", "training_seeds": reservation["training_seeds"],
              "evaluation_seeds_opened": False, "training_states": len(rows),
              "candidate_outcomes": sum(len(r["nodes"]) for r in rows),
              "candidate_features": ["node", "queue", "replicas", "idle", "busy_or_cold",
                                     "free_weight", "free_storage", "transfer"],
              "old_f7_choice_feature": False,
              "runtime_rule": "argmax joint-win logit over feasible destination nodes; then transfer and node-id tie-break; no threshold/fallback",
              "initial_loss": loss_history[0], "final_loss": loss_history[-1],
              "checkpoint": str(checkpoint.relative_to(ROOT)), "states": states}
    (out / "training-report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "states"}, indent=2))


if __name__ == "__main__":
    main()
