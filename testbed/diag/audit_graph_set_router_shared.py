"""Training-only parity audit for the shared Graph–Set ranking path."""
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import (
    GraphSetRouteRanker,
    choose_candidate_row,
    graph_inputs,
    score_candidate_rows,
)
from testbed.diag.host1_routing_headroom import scenario

DATA = ROOT / "results/host-network/transformer-router-f7-v2"
CHECKPOINT = DATA / "training/router_ranker_closed_loop.pt"
TRAIN_SEEDS = {1303, 1304}


def main():
    torch.set_num_threads(1)
    reservation = json.loads((DATA / "seed-reservation.json").read_text())
    if set(map(int, reservation["seeds"])) != TRAIN_SEEDS:
        raise RuntimeError("training seed reservation mismatch")
    if not reservation.get("only_training"):
        raise RuntimeError("refusing a non-training reservation")

    state = torch.load(CHECKPOINT, map_location="cpu", weights_only=True)
    model = GraphSetRouteRanker().eval()
    model.load_state_dict(state)
    report = []
    for path in sorted((DATA / "counterfactuals").glob("*.labels.json")):
        labels = json.loads(path.read_text())
        seed = int(labels["seed"])
        if seed not in TRAIN_SEEDS:
            raise RuntimeError(f"out-of-scope panel: {path.name}")
        app = labels["app"]
        target = labels["decision"]
        trajectory = DATA / "trajectories" / f"{app}.s{seed}.jsonl"
        snapshot = next((json.loads(line) for line in trajectory.open()
                         if (lambda r: r["kind"] == target["kind"] and
                             int(r["request"]) == int(target["request"]) and
                             int(r["task"]) == int(target["task"]))(json.loads(line))), None)
        if snapshot is None:
            raise RuntimeError(f"snapshot missing: {path.name}")
        rows = sorted(snapshot["candidates"], key=lambda r: int(r["node"]))
        if len({int(row["node"]) for row in rows}) != len(rows):
            raise RuntimeError(f"duplicate eligible node in {path.name}")
        labeled = {int(outcome["node"]) for outcome in labels["outcomes"]}
        eligible = {int(row["node"]) for row in rows}
        if not labeled <= eligible:
            raise RuntimeError(f"labeled nodes absent from complete set: {path.name}")

        sc, _, _ = scenario(app, seed)
        functions, edges = graph_inputs(sc)
        graph = model.encode_functions(functions, edges)
        scores = score_candidate_rows(model, graph, int(snapshot["function"]),
                                      [(int(row["node"]), row["features"]) for row in rows])
        deployment_node = choose_candidate_row(
            [(int(row["node"]), row["features"]) for row in rows],
            scores, ranking="latency")

        # Same scorer with a different candidate order must map back to the
        # same per-node scores and the same selected node.
        perm = list(reversed(range(len(rows))))
        perm_rows = [(int(rows[i]["node"]), rows[i]["features"]) for i in perm]
        perm_scores = score_candidate_rows(model, graph, int(snapshot["function"]), perm_rows)
        perm_node = choose_candidate_row(perm_rows, perm_scores, ranking="latency")
        original_by_node = {int(row["node"]): scores[i] for i, row in enumerate(rows)}
        max_delta = max(float(np.max(np.abs(original_by_node[node] - perm_scores[j])))
                        for j, (node, _) in enumerate(perm_rows))
        if deployment_node != perm_node or max_delta > 1e-6:
            raise RuntimeError(f"permutation parity failed: {path.name}, delta={max_delta}")
        report.append({"panel": path.name, "seed": seed, "app": app,
                       "eligible_nodes": len(rows), "labeled_nodes": len(labeled),
                       "deployment_choice": deployment_node,
                       "permuted_choice": perm_node,
                       "max_score_delta": max_delta})

    if len(report) != 8:
        raise RuntimeError(f"expected 8 training panels, found {len(report)}")
    output = DATA / "training/shared-path-parity.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"training_only": True, "evaluation_read": False,
                                  "panels": report}, indent=2) + "\n")
    print(json.dumps({"panels": len(report),
                      "eligible_total": sum(x["eligible_nodes"] for x in report),
                      "labeled_total": sum(x["labeled_nodes"] for x in report),
                      "max_score_delta": max(x["max_score_delta"] for x in report),
                      "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
