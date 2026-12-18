"""Bounded, row-separated feature-matched Graph–Set ranking experiment."""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from statistics import geometric_mean

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.outcome_window_train import linear_features

BASE = ROOT / "results/host-network/outcome-window-study"
OUT = ROOT / "output/data-analysis/feature-matched-ranking"
SEEDS = (17, 29, 43)
EPOCHS = 40


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def split_rows():
    frozen = json.loads((BASE / "models/freeze.json").read_text())["artifacts"]
    rows = []
    for path in sorted((BASE / "training").glob("*.map-reduce.*.d1.json")):
        if frozen.get(str(path.relative_to(ROOT))) != sha(path):
            raise ValueError(f"Bank hash mismatch {path.name}")
        b = json.loads(path.read_text())["bank"]
        p = b["provenance"]
        rows.append(dict(file=str(path.relative_to(ROOT)), row=p["trace_row"], demand=p["demand"]))
    if len(rows) != 24 or len({r["row"] for r in rows}) != 24:
        raise ValueError("Expected 24 distinct source rows")
    result = []
    counts = {"low": (6, 1, 1), "medium": (5, 2, 1), "high": (5, 1, 2)}
    for demand, sizes in counts.items():
        group = [r for r in rows if r["demand"] == demand]
        if len(group) != 8:
            raise ValueError(f"Expected eight {demand} rows")
        group.sort(key=lambda r: hashlib.sha256(f"ranking-v1:{r['row']}".encode()).hexdigest())
        start = 0
        for split, size in zip(("train", "validation", "test"), sizes):
            result.extend(dict(r, split=split) for r in group[start:start+size])
            start += size
    return result


def load_bank(entry):
    data = json.loads((ROOT / entry["file"]).read_text())
    bank = data["bank"]
    candidates = bank["candidates"]
    outcomes = {o["candidate_id"]: o for o in data["outcomes"]}
    if set(outcomes) != {c["id"] for c in candidates} or candidates[0]["id"] != 0:
        raise ValueError("Incomplete candidate bank")
    base = outcomes[0]["metrics"]["p99_makespan"]
    cohort = outcomes[0]["completed_ids_sha256"]
    if not base or base <= 0:
        raise ValueError("Invalid F7 baseline")
    for o in outcomes.values():
        m = o["metrics"]
        if (not o["eligible_for_training"] or o["completed_ids_sha256"] != cohort or
                m["n_completed"] != m["n_arrived"] or m["n_unfinished"] != 0 or
                not np.isfinite(m["p99_makespan"]) or m["p99_makespan"] <= 0):
            raise ValueError("Invalid outcome")
    layouts = [c["layout"] for c in candidates]
    y = np.array([outcomes[c["id"]]["metrics"]["p99_makespan"] / base - 1
                  for c in candidates], dtype=np.float64)
    return dict(entry=entry, base=base, y=y, x=linear_features(bank["observation"], layouts),
                graph=candidate_features(bank["observation"], layouts))


class FeatureGraphSet(nn.Module):
    """The graph/set pooled representation and the same ten inputs used by Ridge."""
    def __init__(self):
        super().__init__()
        self.graph = CandidatePlacementScorer(width=64)
        self.head = nn.Sequential(nn.Linear(64 + 10, 64), nn.GELU(), nn.Linear(64, 1))

    def forward(self, sample, explicit):
        state, history, candidates = sample
        functions, nodes = self.graph.encoder.encode(state)
        batch, nnodes, nfunctions, _ = candidates.shape
        nf = (nodes + self.graph.history(history))[None, :, None, :].expand(batch, nnodes, nfunctions, -1)
        ff = functions[None, None, :, :].expand(batch, nnodes, nfunctions, -1)
        z = self.graph.candidate(torch.cat((nf, ff, candidates), dim=-1))
        z = z.reshape(batch, nnodes*nfunctions, -1)
        z = self.graph.interaction(z, z)
        z = self.graph.pool(self.graph.pool_token.expand(batch, -1, -1), z)[:, 0]
        return self.head(torch.cat((z, explicit), dim=-1)).squeeze(-1)


def ranking_loss(score, target):
    delta = target[:, None] - target[None, :]
    mask = delta >= .005
    if not mask.any():
        return None
    weight = torch.clamp(delta[mask] / .02, max=5.)
    diff = (score[:, None] - score[None, :])[mask]
    return (weight * F.softplus(-diff)).sum() / weight.sum()


def assess(banks, model, ridge):
    model.eval()
    rows = []
    with torch.inference_mode():
        for b in banks:
            z = (b["x"] - ridge["mean"]) / ridge["std"]
            gs = model(b["graph"], torch.tensor(z, dtype=torch.float32)).numpy()
            rs = z @ ridge["beta"] + ridge["intercept"]
            if not np.isfinite(gs).all():
                raise ValueError("Nonfinite prediction")
            y = b["y"]
            gi, ri = int(gs.argmin()), int(rs.argmin())
            rows.append(dict(row=b["entry"]["row"], demand=b["entry"]["demand"],
                f7_s=b["base"], best_s=float(b["base"]*(1+y.min())),
                graph_id=gi, ridge_id=ri, graph_s=float(b["base"]*(1+y[gi])),
                ridge_s=float(b["base"]*(1+y[ri])),
                graph_regret=float(y[gi]-y.min()), ridge_regret=float(y[ri]-y.min())))
    return rows


def summarize(rows):
    out = dict(n=len(rows), opportunities=sum(r["best_s"] <= .98*r["f7_s"] for r in rows))
    for model in ("graph", "ridge"):
        ratios = [r[model+"_s"]/r["f7_s"] for r in rows]
        out[model] = dict(geometric_gain_pct=100*(1-geometric_mean(ratios)),
            wins=sum(x <= .98 for x in ratios), harms=sum(x >= 1.02 for x in ratios),
            near_ties=sum(.98 < x < 1.02 for x in ratios),
            missed=sum(r["best_s"] <= .98*r["f7_s"] and r[model+"_s"] > .98*r["f7_s"] for r in rows),
            mean_regret_s=float(np.mean([r[model+"_s"]-r["best_s"] for r in rows])))
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "run"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = OUT / "manifest.json"
    entries = split_rows()
    protocol = dict(rows=entries, script_sha256=sha(Path(__file__)),
                    registration_sha256=sha(ROOT / "knowledge/synthesis/feature-matched-ranking-study.md"),
                    seeds=SEEDS, epochs=EPOCHS)
    if args.mode == "freeze":
        if manifest.exists():
            raise ValueError("Manifest already frozen")
        write(manifest, protocol)
        print("Frozen", sha(manifest))
        return
    if json.loads(manifest.read_text()) != json.loads(json.dumps(protocol)):
        raise ValueError("Frozen manifest differs")
    if (OUT / "metrics.json").exists() or (OUT / "selected.pt").exists():
        raise ValueError("Results already exist")
    torch.set_num_threads(1)
    groups = {s: [load_bank(e) for e in entries if e["split"] == s]
              for s in ("train", "validation")}
    train = groups["train"]
    x = np.concatenate([b["x"] for b in train])
    y = np.concatenate([b["y"] for b in train])
    weights = np.concatenate([np.full(len(b["y"]), 1/len(b["y"])) for b in train])
    weights *= len(weights)/weights.sum()
    mean = np.average(x, axis=0, weights=weights)
    std = np.sqrt(np.average((x-mean)**2, axis=0, weights=weights))
    std[std < 1e-12] = 1.
    z = (x-mean)/std
    intercept = float(np.average(y, weights=weights))
    beta = np.linalg.solve(z.T @ (weights[:, None]*z) + 10*np.eye(z.shape[1]),
                           z.T @ (weights*(y-intercept)))
    ridge = dict(mean=mean, std=std, beta=beta, intercept=intercept)
    write(OUT / "ridge.json", {k: v.tolist() if isinstance(v, np.ndarray) else v for k,v in ridge.items()})
    for b in train:
        b["z"] = torch.tensor((b["x"]-mean)/std, dtype=torch.float32)
        b["target"] = torch.tensor(b["y"], dtype=torch.float32)
    best = None
    history = []
    for seed in SEEDS:
        torch.manual_seed(seed)
        model = FeatureGraphSet()
        opt = torch.optim.AdamW(model.parameters(), lr=.0003, weight_decay=.001)
        for epoch in range(1, EPOCHS+1):
            model.train()
            for index in torch.randperm(len(train)).tolist():
                b = train[index]
                loss = ranking_loss(model(b["graph"], b["z"]), b["target"])
                if loss is None:
                    continue
                opt.zero_grad()
                loss.backward()
                nn.utils.clip_grad_norm_(model.parameters(), 1.)
                opt.step()
            validation = assess(groups["validation"], model, ridge)
            regret = np.mean([r["graph_regret"] for r in validation])
            history.append(dict(seed=seed, epoch=epoch, normalized_regret=float(regret)))
            key = (regret, epoch, seed)
            if best is None or key < best[0]:
                best = (key, {k:v.detach().clone() for k,v in model.state_dict().items()})
    torch.save(dict(state=best[1], epoch=best[0][1], seed=best[0][2]), OUT / "selected.pt")
    write(OUT / "training.json", dict(selected_seed=best[0][2], selected_epoch=best[0][1], history=history))
    model = FeatureGraphSet()
    model.load_state_dict(best[1])
    # Test outcomes are loaded only after model and Ridge are frozen.
    write(OUT / "checkpoint-freeze.json", {n:sha(OUT/n) for n in ("selected.pt", "ridge.json", "manifest.json")})
    groups["test"] = [load_bank(e) for e in entries if e["split"] == "test"]
    results, summaries = [], {}
    for split, banks in groups.items():
        rows = assess(banks, model, ridge)
        summaries[split] = summarize(rows)
        results.extend(dict(split=split, **r) for r in rows)
    write(OUT / "metrics.json", summaries)
    with (OUT / "windows.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
