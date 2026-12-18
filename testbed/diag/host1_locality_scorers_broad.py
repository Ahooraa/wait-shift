"""Development-only broad outcome scorer comparison on saved candidate runs."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import torch
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.host1_locality_scorers import engineered

DATA = ROOT / "results/host-network/outcome-labels"
OUT = ROOT / "results/host-network/locality-scorer-broad-development"
SCALE = np.array([0.1, 0.1, 1.0], dtype=np.float32)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load():
    manifest = json.loads((DATA / "manifest.json").read_text())
    assert manifest["status"] == "complete"
    train_seeds = set(manifest["splits"]["train_seeds"])
    validation_seeds = set(manifest["splits"]["validation_seeds"])
    rows = []
    for ip in sorted((DATA / "inputs").glob("*.json")):
        name = ip.name
        seed = int(name.split(".s")[1].split(".")[0])
        split = "train" if seed in train_seeds else "validation"
        if seed not in train_seeds | validation_seeds:
            raise ValueError(f"unregistered seed {seed}")
        lp = DATA / "labels" / name
        inp, lab = json.loads(ip.read_text()), json.loads(lp.read_text())
        ids = [int(c["id"]) for c in inp["candidates"]]
        layouts = [c["layout"] for c in inp["candidates"]]
        outcomes = {int(x["candidate_id"]): x for x in lab["outcomes"]}
        if set(ids) != set(outcomes) or 0 not in outcomes:
            raise ValueError(f"input/label mismatch: {name}")
        base = outcomes[0]
        def metric(o):
            return np.array([o["metrics"]["avg_makespan"],
                             o["metrics"]["p99_makespan"],
                             o["resources"]["cross_host_mb"] /
                             o["metrics"]["n_arrived"]], dtype=float)
        b = metric(base)
        delta = np.stack([metric(outcomes[i]) - b for i in ids])
        if (b[:2] <= 0).any():
            raise ValueError(f"nonpositive latency baseline: {name}")
        y = delta.copy()
        y[:, :2] /= b[:2]
        sample = candidate_features(inp["observation"], layouts)
        rows.append({"name": name, "app": name.split(".s")[0], "seed": seed,
                     "split": split, "sample": sample,
                     "x": engineered(inp["observation"], layouts), "y": y,
                     "ids": ids})
    if len(rows) != 72:
        raise ValueError(f"expected 72 saved decision states; found {len(rows)}")
    return rows, manifest


def evaluate(row, pred):
    pred = pred - pred[0]
    pred[0] = 0
    actual = row["y"]
    pairs_mean = [(i, j) for i in range(len(actual)) for j in range(i + 1, len(actual))
                  if abs(actual[i, 0] - actual[j, 0]) > 1e-10]
    pairs_p99 = [(i, j) for i in range(len(actual)) for j in range(i + 1, len(actual))
                 if abs(actual[i, 1] - actual[j, 1]) > 1e-10]
    return {
        "name": row["name"], "app": row["app"], "seed": row["seed"],
        "ids": row["ids"], "predicted_deltas": pred.tolist(),
        "actual_deltas": actual.tolist(),
        "best_mean_rank": int(np.argmin(pred[:, 0])) == int(np.argmin(actual[:, 0])),
        "best_p99_rank": int(np.argmin(pred[:, 1])) == int(np.argmin(actual[:, 1])),
        "mean_pairs": len(pairs_mean), "p99_pairs": len(pairs_p99),
        "mean_pairs_correct": int(sum((pred[i, 0] - pred[j, 0]) *
                                       (actual[i, 0] - actual[j, 0]) > 0 for i, j in pairs_mean)),
        "p99_pairs_correct": int(sum((pred[i, 1] - pred[j, 1]) *
                                     (actual[i, 1] - actual[j, 1]) > 0 for i, j in pairs_p99)),
        "useful_mean_option": bool(np.any(actual[1:, 0] < 0)),
        "useful_p99_option": bool(np.any(actual[1:, 1] < 0)),
        "useful_both_option": bool(np.any((actual[1:, 0] < 0) & (actual[1:, 1] < 0))),
    }


def main():
    torch.set_num_threads(1)
    torch.manual_seed(937)
    np.random.seed(937)
    rows, manifest = load()
    train = [r for r in rows if r["split"] == "train"]
    valid = [r for r in rows if r["split"] == "validation"]
    if (len(train), len(valid)) != (36, 36):
        raise ValueError(f"unexpected split sizes: {len(train)}, {len(valid)}")
    X = np.concatenate([r["x"] - r["x"][0] for r in train])
    Y = np.concatenate([r["y"] for r in train])
    scaler = StandardScaler().fit(X)
    ridge = Ridge(alpha=10.0).fit(scaler.transform(X), Y)
    model = CandidatePlacementScorer(width=32)
    opt = torch.optim.AdamW(model.parameters(), lr=0.0003, weight_decay=0.001)
    checkpoint = OUT / "graph_set.pt"
    if "--evaluate-only" in sys.argv and checkpoint.exists():
        model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True)["state_dict"])
    else:
        for _ in range(60):
            model.train()
            for i in np.random.permutation(len(train)):
                r = train[i]
                pred = model(r["sample"])
                pred = pred - pred[:1]
                target = torch.as_tensor(r["y"] / SCALE)
                loss = torch.nn.functional.smooth_l1_loss(pred / torch.as_tensor(SCALE), target)
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
                opt.step()
    model.eval()
    records = []
    with torch.no_grad():
        for r in valid:
            records.append({"model": "graph_set", **evaluate(r, model(r["sample"]).numpy())})
            pred = ridge.predict(scaler.transform(r["x"] - r["x"][0]))
            records.append({"model": "feature_ridge", **evaluate(r, pred)})
    summary = {}
    for name in ("graph_set", "feature_ridge"):
        v = [x for x in records if x["model"] == name]
        summary[name] = {
            "validation_states": len(v),
            "best_mean_rank_correct": int(sum(x["best_mean_rank"] for x in v)),
            "best_p99_rank_correct": int(sum(x["best_p99_rank"] for x in v)),
            "mean_pairwise_correct": sum(x["mean_pairs_correct"] for x in v) /
                                     max(1, sum(x["mean_pairs"] for x in v)),
            "p99_pairwise_correct": sum(x["p99_pairs_correct"] for x in v) /
                                    max(1, sum(x["p99_pairs"] for x in v)),
            "mean_improvement_opportunities": int(sum(x["useful_mean_option"] for x in v)),
            "p99_improvement_opportunities": int(sum(x["useful_p99_option"] for x in v)),
            "joint_improvement_opportunities": int(sum(x["useful_both_option"] for x in v)),
        }
    OUT.mkdir(parents=True, exist_ok=True)
    if "--evaluate-only" not in sys.argv:
        torch.save({"state_dict": model.state_dict(), "width": 32, "epochs": 60,
                    "train_seeds": sorted({r["seed"] for r in train}),
                    "validation_seeds": sorted({r["seed"] for r in valid})}, checkpoint)
    np.savez(OUT / "feature_ridge.npz", mean=scaler.mean_, scale=scaler.scale_,
             coef=ridge.coef_, intercept=ridge.intercept_)
    payload = {"protocol": "development only; saved candidate outcomes; seeds 421-423 train, 424-426 validation",
               "manifest_sha256": sha(DATA / "manifest.json"), "epochs": 60, "seed": 937,
               "summary": summary, "predictions": records}
    (OUT / "results.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
