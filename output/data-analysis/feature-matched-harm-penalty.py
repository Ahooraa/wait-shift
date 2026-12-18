"""One fixed harm-weighted ranking experiment on the existing saved split."""
import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from statistics import geometric_mean

import numpy as np
import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
source = ROOT / "output/data-analysis/feature-matched-ranking.py"
spec = importlib.util.spec_from_file_location("original_ranking", source)
original = importlib.util.module_from_spec(spec)
spec.loader.exec_module(original)
OUT = ROOT / "output/data-analysis/feature-matched-harm-penalty"
OLD = original.OUT
REG = ROOT / "knowledge/synthesis/feature-matched-harm-penalty.md"
CATASTROPHES = {164, 144, 146}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def loss(scores, y):
    delta = y[:, None] - y[None, :]
    mask = delta >= .005
    if not mask.any():
        return None
    weight = torch.clamp(delta[mask] / .02, max=5.)
    harm_pair = ((y[:, None] > .05) & (y[None, :] <= .05))[mask]
    diff = (scores[:, None] - scores[None, :])[mask]
    return (weight * torch.where(harm_pair, 5., 1.) * F.softplus(-diff)).sum() / weight.sum()


def summarize(rows):
    ratios = [r["graph_s"]/r["f7_s"] for r in rows]
    return dict(n=len(rows), gain_pct=100*(1-geometric_mean(ratios)),
                wins=sum(v <= .98 for v in ratios), harms=sum(v >= 1.02 for v in ratios),
                max_regression_pct=100*(max(ratios)-1))


def main():
    mode = sys.argv[1]
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = OUT / "manifest.json"
    old_manifest = json.loads((OLD / "manifest.json").read_text())
    if old_manifest["script_sha256"] != sha(source):
        raise ValueError("Original script changed")
    for name, digest in json.loads((OLD / "checkpoint-freeze.json").read_text()).items():
        if sha(OLD / name) != digest:
            raise ValueError(f"Original frozen artifact changed {name}")
    entries = old_manifest["rows"]
    protocol = dict(script_sha256=sha(Path(__file__)), registration_sha256=sha(REG),
                    original_manifest_sha256=sha(OLD / "manifest.json"),
                    ridge_sha256=sha(OLD / "ridge.json"), multiplier=5,
                    threshold=.05, seeds=list(original.SEEDS), epochs=original.EPOCHS)
    if mode == "freeze":
        if manifest.exists():
            raise ValueError("Already frozen")
        write(manifest, protocol)
        print("Frozen", sha(manifest))
        return
    if mode != "run" or json.loads(manifest.read_text()) != protocol:
        raise ValueError("Protocol mismatch")
    if (OUT / "metrics.json").exists() or (OUT / "selected.pt").exists():
        raise ValueError("Results already exist")
    torch.set_num_threads(1)
    groups = {s: [original.load_bank(e) for e in entries if e["split"] == s]
              for s in ("train", "validation")}
    ridge = {k:np.asarray(v) for k,v in json.loads((OLD / "ridge.json").read_text()).items()}
    for b in groups["train"]:
        b["z"] = torch.tensor((b["x"]-ridge["mean"])/ridge["std"], dtype=torch.float32)
        b["y_t"] = torch.tensor(b["y"], dtype=torch.float32)
    best = None
    history = []
    for seed in original.SEEDS:
        torch.manual_seed(seed)
        model = original.FeatureGraphSet()
        opt = torch.optim.AdamW(model.parameters(), lr=.0003, weight_decay=.001)
        for epoch in range(1, original.EPOCHS+1):
            model.train()
            for idx in torch.randperm(len(groups["train"])).tolist():
                b = groups["train"][idx]
                value = loss(model(b["graph"], b["z"]), b["y_t"])
                if value is None:
                    continue
                opt.zero_grad()
                value.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
                opt.step()
            validation = original.assess(groups["validation"], model, ridge)
            regret = float(np.mean([r["graph_regret"] for r in validation]))
            history.append(dict(seed=seed, epoch=epoch, regret=regret))
            key = (regret, epoch, seed)
            if best is None or key < best[0]:
                best = (key, {k:v.detach().clone() for k,v in model.state_dict().items()})
    torch.save(dict(state=best[1], epoch=best[0][1], seed=best[0][2]), OUT / "selected.pt")
    write(OUT / "training.json", dict(seed=best[0][2], epoch=best[0][1], history=history))
    model = original.FeatureGraphSet()
    model.load_state_dict(best[1])
    train = original.assess(groups["train"], model, ridge)
    special = [r for r in train if r["row"] in CATASTROPHES]
    other = [r for r in train if r["row"] not in CATASTROPHES]
    if len(special) != 3 or len(other) != 13:
        raise ValueError("Unexpected diagnostic rows")
    prior = list(csv.DictReader((OLD / "windows.csv").open()))
    prior_other = [r for r in prior if r["split"] == "train" and int(r["row"]) not in CATASTROPHES]
    prior_gain = 100*(1-geometric_mean(float(r["graph_s"])/float(r["f7_s"]) for r in prior_other))
    fixed = all(r["graph_s"] <= 1.05*r["f7_s"] for r in special)
    preserve = summarize(other)["gain_pct"] >= prior_gain - 1e-10
    result = dict(training=summarize(train), catastrophic_rows=special,
                  other_13=summarize(other), original_other_13_gain_pct=prior_gain,
                  training_gate=bool(fixed and preserve), test_evaluated=False)
    all_rows = [dict(split="train", **r) for r in train]
    if result["training_gate"]:
        test = original.assess([original.load_bank(e) for e in entries if e["split"] == "test"], model, ridge)
        result.update(test_evaluated=True, test=summarize(test),
                      test_gate=bool(summarize(test)["gain_pct"] >= 1.1571688011746017 - 1e-10
                                     and summarize(test)["harms"] == 0))
        all_rows.extend(dict(split="test", **r) for r in test)
    write(OUT / "metrics.json", result)
    with (OUT / "windows.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    print(json.dumps({k:v for k,v in result.items() if k != "catastrophic_rows"}, indent=2))


if __name__ == "__main__":
    main()
