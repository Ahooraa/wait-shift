"""Descriptive frozen-model score diagnosis on saved first re-layout banks."""
import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.outcome_window_train import linear_features

BASE = ROOT / "results/host-network/outcome-window-study"
OUT = ROOT / "output/data-analysis/first-relayout-score-diagnosis"
FEATURES = ["replica_abs_change", "changed_cells", "queue_work_per_replica",
            "uncovered_queue_work", "cross_host_edge_volume", "min_free_capacity",
            "free_capacity_std", "current_layout_overlap", "arrival_history",
            "queue_layout_product"]


def main():
    torch.set_num_threads(1)
    frozen = json.loads((BASE / "models/freeze.json").read_text())["artifacts"]

    def verify(path):
        key = str(path.relative_to(ROOT))
        if frozen.get(key) != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError(f"Frozen artifact mismatch: {key}")

    for path in (BASE / "models/graph-set.pt", BASE / "models/ridge.json",
                 ROOT / "dfps/hsp.py", ROOT / "testbed/diag/hsp_imitation.py",
                 ROOT / "testbed/diag/outcome_window_train.py"):
        verify(path)
    ck = torch.load(BASE / "models/graph-set.pt", map_location="cpu", weights_only=True)
    model = CandidatePlacementScorer(width=ck["width"])
    model.load_state_dict(ck["model"])
    model.eval()
    ridge = json.loads((BASE / "models/ridge.json").read_text())
    scale = np.asarray(ridge["std"])
    beta = np.asarray(ridge["beta"])
    rows, summary = [], []
    # The pooled embedding is the input to the output head, after candidate-set attention.
    pooled = []
    hook = model.output.register_forward_pre_hook(lambda module, args: pooled.append(args[0].detach().numpy().copy()))
    for split in ("training", "validation"):
        for path in sorted((BASE / split).glob("*.map-reduce.*.d1.json")):
            verify(path)
            data = json.loads(path.read_text())
            bank = data["bank"]
            candidates = bank["candidates"]
            layouts = [c["layout"] for c in candidates]
            outcomes = {o["candidate_id"]: o["metrics"]["p99_makespan"] for o in data["outcomes"]}
            y = np.array([outcomes[c["id"]] for c in candidates])
            with torch.inference_mode():
                g = model(candidate_features(bank["observation"], layouts))[:, 1].numpy()
            embedding = pooled.pop()
            x = linear_features(bank["observation"], layouts)
            contributions = (x - x[0]) / scale * beta
            r = contributions.sum(1)
            best = int(y.argmin())
            base = float(y[0])
            gain = 1 - y[best] / base
            if len(y) > 1:
                summary.append(dict(split=split, seed=bank["provenance"]["seed"],
                    opportunity=int(gain >= .02), gain_pct=float(gain*100),
                    graph_spread=float(np.ptp(g)), graph_best_minus_f7=float(g[best]-g[0]),
                    ridge_best_minus_f7=float(r[best]),
                    graph_best_embedding_distance=float(np.linalg.norm(embedding[best]-embedding[0]))))
            for i, c in enumerate(candidates):
                rows.append(dict(split=split, seed=bank["provenance"]["seed"], id=c["id"],
                    sources="|".join(c["sources"]), p99_s=float(y[i]), actual_relative=float(y[i]/base-1),
                    graph_score=float(g[i]), graph_delta_f7=float(g[i]-g[0]),
                    graph_rank=1+int(np.sum(g < g[i])),
                    ridge_delta_f7=float(r[i]), ridge_rank=1+int(np.sum(r < r[i])),
                    graph_choice=int(i == int(g.argmin())),
                    ridge_choice=int(i == int(r.argmin())),
                    best=int(i == best),
                    embedding_distance=float(np.linalg.norm(embedding[i]-embedding[0])),
                    **{name:float(v) for name,v in zip(FEATURES, contributions[i])}))
    hook.remove()
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT/"candidates.csv").open("w", newline="") as stream:
        writer=csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (OUT/"state-diagnostics.json").write_text(json.dumps(summary, indent=2)+"\n")
    for s in summary:
        if s["split"]=="validation" and s["opportunity"]:
            print(s)
    for split in ("training","validation"):
        vals=[abs(s["graph_best_minus_f7"]) for s in summary if s["split"]==split and s["opportunity"]]
        print(split, "material states",len(vals),"median absolute best-vs-F7 score",float(np.median(vals)))


if __name__ == "__main__":
    main()
