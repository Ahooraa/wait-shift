"""Bounded exploratory comparison on saved first-decision banks. No simulation."""
import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path
from statistics import geometric_mean

import numpy as np
import xgboost as xgb

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.outcome_window_train import linear_features

BASE = ROOT / "results/host-network/outcome-window-study"
FRESH = ROOT / "output/data-analysis/feature-matched-fresh-ranking"
OUT = ROOT / "output/data-analysis/placement-xgboost"
REG = ROOT / "knowledge/synthesis/placement-xgboost.md"
PARAMS = dict(objective="reg:squarederror", max_depth=2, eta=0.04,
              min_child_weight=5, reg_lambda=10, subsample=0.85,
              colsample_bytree=1.0, seed=17, nthread=1, base_score=0.0,
              tree_method="hist")
ROUNDS = 150


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")


def inputs():
    artifacts = json.loads((BASE / "models/freeze.json").read_text())["artifacts"]
    files = [BASE / "models/ridge.json", BASE / "models/freeze.json", REG, Path(__file__).resolve(),
             ROOT / "testbed/diag/outcome_window_train.py", FRESH / "reservation.json"]
    for split in ("training", "validation"):
        banks = sorted((BASE / split).glob("*.d*.json" if split == "training" else "*.d1.json"))
        if len(banks) != (384 if split == "training" else 32):
            raise ValueError(f"Unexpected {split} bank count")
        for path in banks:
            if artifacts.get(str(path.relative_to(ROOT))) != sha(path):
                raise ValueError(f"Original bank hash mismatch: {path.name}")
        files.extend(banks)
    ridge = BASE / "models/ridge.json"
    if artifacts.get(str(ridge.relative_to(ROOT))) != sha(ridge):
        raise ValueError("Original Ridge hash mismatch")
    files.extend(sorted((FRESH / "banks").glob("*.json")))
    if len(list((FRESH / "banks").glob("*.d1.json"))) != 12:
        raise ValueError("Expected 12 later development banks")
    return dict(parameters=PARAMS, rounds=ROUNDS, xgboost_version=xgb.__version__,
                files={str(p.relative_to(ROOT)): sha(p) for p in sorted(set(files))})


def load_bank(path):
    data = json.loads(path.read_text())
    bank = data["bank"]
    candidates = bank["candidates"]
    outcomes = {o["candidate_id"]: o for o in data["outcomes"]}
    if not candidates or candidates[0]["id"] != 0 or set(outcomes) != {c["id"] for c in candidates}:
        raise ValueError(f"Incomplete bank: {path}")
    base = outcomes[0]["metrics"]["p99_makespan"]
    cohort = outcomes[0]["completed_ids_sha256"]
    values = []
    for c in candidates:
        o = outcomes[c["id"]]
        m = o["metrics"]
        value = m["p99_makespan"]
        if (not o["eligible_for_training"] or o["completed_ids_sha256"] != cohort or
                m["n_completed"] != m["n_arrived"] or m["n_unfinished"] != 0 or
                not np.isfinite(value) or value <= 0):
            raise ValueError(f"Invalid paired outcome: {path}")
        values.append(value)
    values = np.asarray(values, dtype=float)
    x = linear_features(bank["observation"], [c["layout"] for c in candidates])
    if not np.isfinite(x).all():
        raise ValueError(f"Nonfinite features: {path}")
    p = bank["provenance"]
    return dict(x=x, y=(values/base-1).astype(np.float32), values=values,
                ids=[c["id"] for c in candidates], row=p["trace_row"],
                seed=p["seed"], demand=p["demand"], workload=p["app"].split(".", 1)[1])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "run"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = OUT / "freeze.json"
    protocol = inputs()
    if args.mode == "freeze":
        if manifest.exists():
            raise ValueError("Freeze already exists")
        write(manifest, protocol)
        print("Frozen", sha(manifest))
        return
    if json.loads(manifest.read_text()) != protocol:
        raise ValueError("Frozen inputs changed")
    if (OUT / "summary.json").exists():
        raise ValueError("Results already exist")
    train = [load_bank(p) for p in sorted((BASE / "training").glob("*.d*.json"))]
    x = np.concatenate([b["x"] for b in train])
    y = np.concatenate([b["y"] for b in train])
    weights = np.concatenate([np.full(len(b["y"]), 1/len(b["y"])) for b in train])
    weights *= len(weights)/weights.sum()
    # Match the original Ridge's training-only standardization and targets.
    ridge = json.loads((BASE / "models/ridge.json").read_text())
    mean, std, beta = (np.asarray(ridge[k]) for k in ("mean", "std", "beta"))
    z = (x-mean)/std
    reconstructed = np.linalg.solve(z.T @ (weights[:, None]*z) + 10*np.eye(z.shape[1]),
                                    z.T @ (weights*(y-ridge["intercept"])))
    if not np.allclose(reconstructed, beta, atol=1e-8, rtol=1e-6):
        raise ValueError("Original Ridge reconstruction failed")
    model = xgb.train(PARAMS, xgb.DMatrix(z, label=y, weight=weights, nthread=1),
                      num_boost_round=ROUNDS)
    model.save_model(OUT / "model.json")
    records = []
    groups = [("original_validation", p) for p in sorted((BASE / "validation").glob("*.d1.json"))]
    groups += [("later_development", p) for p in sorted((FRESH / "banks").glob("*.d1.json"))]
    for split, path in groups:
        b = load_bank(path)
        z = (b["x"]-mean)/std
        rs = z @ beta + ridge["intercept"]
        xs = model.predict(xgb.DMatrix(z, nthread=1))
        if not np.isfinite(xs).all() or not np.isfinite(rs).all():
            raise ValueError("Nonfinite score")
        ri, xi = int(rs.argmin()), int(xs.argmin())
        vals = b["values"]
        records.append(dict(split=split, workload=b["workload"], row=b["row"], seed=b["seed"],
                            demand=b["demand"], candidates=len(vals), f7_s=float(vals[0]),
                            best_s=float(vals.min()), ridge_id=b["ids"][ri], xgb_id=b["ids"][xi],
                            ridge_s=float(vals[ri]), xgb_s=float(vals[xi])))
    summary = []
    rng = np.random.default_rng(20261217)
    for split, workload in sorted({(r["split"], r["workload"]) for r in records}):
        rows = [r for r in records if (r["split"], r["workload"]) == (split, workload)]
        if len({r["row"] for r in rows}) != len(rows):
            raise ValueError("Repeated source row requires grouped bootstrap")
        result = dict(split=split, workload=workload, n=len(rows))
        for method in ("ridge", "xgb", "best"):
            ratios = [r[method+"_s"]/r["f7_s"] for r in rows]
            result[method] = dict(gain_pct=100*(1-geometric_mean(ratios)),
                wins=sum(v <= .98 for v in ratios), harms=sum(v >= 1.02 for v in ratios),
                worst_regression_pct=100*max(0., max(ratios)-1),
                mean_regret_s=float(np.mean([r[method+"_s"]-r["best_s"] for r in rows])))
        logs = np.log([r["xgb_s"]/r["ridge_s"] for r in rows])
        boot = np.exp(logs[rng.integers(0, len(rows), size=(20000, len(rows)))].mean(axis=1))
        result["xgb_vs_ridge"] = dict(gain_pct=100*(1-np.exp(logs.mean())),
            lower=int(sum(v < -1e-10 for v in logs)), higher=int(sum(v > 1e-10 for v in logs)),
            equal=int(sum(abs(v) <= 1e-10 for v in logs)),
            descriptive_ratio_ci=np.quantile(boot, [.025, .975]).tolist())
        summary.append(result)
    write(OUT / "summary.json", dict(training_banks=len(train), training_candidates=len(y),
          ridge_reconstruction="passed", results=summary))
    with (OUT / "windows.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
