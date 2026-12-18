"""Exploratory source-row-separated harm classification on saved placement banks."""
import csv
import hashlib
import json
import sys
from pathlib import Path
from statistics import geometric_mean

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.outcome_window_train import linear_features

BASE = ROOT / "results/host-network/outcome-window-study"
LATER = ROOT / "output/data-analysis/feature-matched-fresh-ranking/banks"
OUT = ROOT / "output/data-analysis/placement-harm-feasibility"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_bank(path):
    data = json.loads(path.read_text())
    bank = data["bank"]
    candidates = bank["candidates"]
    outcomes = {o["candidate_id"]: o for o in data["outcomes"]}
    assert candidates[0]["id"] == 0 and set(outcomes) == {c["id"] for c in candidates}
    base = outcomes[0]["metrics"]["p99_makespan"]
    cohort = outcomes[0]["completed_ids_sha256"]
    values = []
    for c in candidates:
        o = outcomes[c["id"]]
        m = o["metrics"]
        if (not o["eligible_for_training"] or o["completed_ids_sha256"] != cohort
                or m["n_completed"] != m["n_arrived"] or m["n_unfinished"] != 0
                or not np.isfinite(m["p99_makespan"]) or m["p99_makespan"] <= 0):
            raise ValueError(f"Invalid paired outcome {path}")
        values.append(m["p99_makespan"])
    x = linear_features(bank["observation"], [c["layout"] for c in candidates])
    # Include the anchor's decision-time features and candidate changes.
    features = np.concatenate([x - x[0], np.repeat(x[:1], len(x), axis=0)], axis=1)
    if not np.isfinite(features).all():
        raise ValueError(f"Invalid features {path}")
    return dict(row=bank["provenance"]["trace_row"], x=x, features=features,
                ratio=np.asarray(values) / base, ids=[c["id"] for c in candidates])


def fit(banks, threshold):
    banks = [b for b in banks if len(b["ratio"]) > 1]
    x = np.concatenate([b["features"][1:] for b in banks])
    y = np.concatenate([b["ratio"][1:] >= threshold for b in banks])
    weights = np.concatenate([np.full(len(b["ratio"])-1, 1/(len(b["ratio"])-1)) for b in banks])
    if len(np.unique(y)) < 2:
        return None, float(np.average(y, weights=weights))
    model = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=2000, random_state=17))
    model.fit(x, y, logisticregression__sample_weight=weights)
    return model, None


def predict(fitted, bank):
    if len(bank["ratio"]) == 1:
        return np.empty(0)
    model, constant = fitted
    return (model.predict_proba(bank["features"][1:])[:, 1] if model is not None
            else np.full(len(bank["ratio"])-1, constant))


def assess(banks, models, ridge):
    records, decisions = [], []
    for b in banks:
        risk, severe = [predict(m, b) for m in models]
        rs = ((b["x"] - ridge["mean"]) / ridge["std"]) @ ridge["beta"] + ridge["intercept"]
        chosen = int(rs.argmin())
        # Fixed veto thresholds, applied to the Ridge choice. F7 always remains available.
        guarded = chosen if chosen == 0 or (risk[chosen-1] < .5 and severe[chosen-1] < .5) else 0
        decisions.append(dict(row=b["row"], ridge=float(b["ratio"][chosen]),
                              guarded=float(b["ratio"][guarded]), chosen=chosen, guarded_id=guarded))
        for i in range(1, len(b["ratio"])):
            records.append(dict(row=b["row"], candidate=b["ids"][i], ratio=float(b["ratio"][i]),
                                risk=float(risk[i-1]), severe=float(severe[i-1])))
    y = np.array([r["ratio"] for r in records])
    summary = dict(rows=len(banks), alternatives=len(records))
    for name, threshold in (("risk", 1.05), ("severe", 1.20)):
        labels = y >= threshold
        scores = np.array([r[name] for r in records])
        reject = scores >= .5
        useful = y <= .98
        summary[name] = dict(positive=int(labels.sum()), positive_rows=len({r["row"] for r, p in zip(records, labels) if p}),
            roc_auc=float(roc_auc_score(labels, scores)) if len(set(labels)) == 2 else None,
            average_precision=float(average_precision_score(labels, scores)) if labels.any() else None,
            rejected=int(reject.sum()), harms_rejected=int((reject & labels).sum()),
            useful=int(useful.sum()), useful_rejected=int((reject & useful).sum()))
    for name in ("ridge", "guarded"):
        ratios = [r[name] for r in decisions]
        summary[name] = dict(gain_pct=100*(1-geometric_mean(ratios)),
            wins=sum(v <= .98 for v in ratios), harms=sum(v >= 1.05 for v in ratios),
            catastrophic=sum(v >= 1.20 for v in ratios), worst_regression_pct=100*max(0.,max(ratios)-1))
    return summary, records, decisions


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    train_paths = sorted((BASE / "training").glob("*.map-reduce.*.d*.json"))
    valid_paths = sorted((BASE / "validation").glob("*.map-reduce.*.d1.json"))
    later_paths = sorted(LATER.glob("*.d1.json"))
    freeze = json.loads((BASE / "models/freeze.json").read_text())["artifacts"]
    for p in train_paths + valid_paths:
        if freeze.get(str(p.relative_to(ROOT))) != digest(p):
            raise ValueError(f"Bank hash mismatch {p}")
    manifest = dict(script=digest(Path(__file__)), thresholds=[1.05, 1.20], useful=.98,
        veto=.5, classifier="standardized logistic regression C=0.1",
        files={str(p.relative_to(ROOT)):digest(p) for p in train_paths+valid_paths+later_paths},
        ridge=digest(BASE / "models/ridge.json"))
    manifest_path = OUT / "freeze-v2.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != manifest:
            raise ValueError("Frozen inputs changed")
    else:
        manifest_path.write_text(json.dumps(manifest, indent=2)+"\n")
    if (OUT / "summary.json").exists():
        raise ValueError("Results already exist")
    train, valid, later = [[load_bank(p) for p in paths] for paths in (train_paths, valid_paths, later_paths)]
    sets = [{b["row"] for b in group} for group in (train, valid, later)]
    if any(sets[i] & sets[j] for i in range(3) for j in range(i)):
        raise ValueError("Source row overlap")
    ridge = {k:np.asarray(v) for k,v in json.loads((BASE / "models/ridge.json").read_text()).items()}
    # Grouped out-of-fold diagnostics on the training rows.
    results = {}
    all_records, all_decisions = [], []
    for label, group in (("training_oof",train), ("original_validation",valid), ("later_development",later)):
        records, decisions = [], []
        if label == "training_oof":
            for row in sorted(sets[0]):
                models = [fit([b for b in train if b["row"] != row], t) for t in (1.05, 1.20)]
                _, r, d = assess([b for b in train if b["row"] == row], models, ridge)
                records.extend(r)
                decisions.extend(d)
        else:
            models = [fit(train, t) for t in (1.05, 1.20)]
            _, records, decisions = assess(group, models, ridge)
        # Summarize the collected out-of-fold predictions without refitting.
        y = np.array([r["ratio"] for r in records])
        result = dict(source_rows=len({r["row"] for r in records}), alternatives=len(records))
        for name, threshold in (("risk",1.05), ("severe",1.20)):
            target = y >= threshold
            score = np.array([r[name] for r in records])
            reject = score >= .5
            result[name] = dict(positives=int(target.sum()), positive_rows=len({r["row"] for r,t in zip(records,target) if t}),
                roc_auc=float(roc_auc_score(target,score)) if len(set(target))==2 else None,
                average_precision=float(average_precision_score(target,score)) if target.any() else None,
                rejected=int(reject.sum()), harms_rejected=int((reject & target).sum()),
                useful=int((y<=.98).sum()), useful_rejected=int((reject & (y<=.98)).sum()))
        for name in ("ridge","guarded"):
            ratios = [d[name] for d in decisions]
            result[name] = dict(gain_pct=100*(1-geometric_mean(ratios)), wins=sum(v<=.98 for v in ratios),
                harms=sum(v>=1.05 for v in ratios), catastrophic=sum(v>=1.20 for v in ratios),
                worst_regression_pct=100*max(0.,max(ratios)-1))
        results[label] = result
        all_records.extend(dict(split=label, **r) for r in records)
        all_decisions.extend(dict(split=label, **d) for d in decisions)
    (OUT / "summary.json").write_text(json.dumps(results, indent=2)+"\n")
    for name, rows in (("candidates.csv",all_records), ("decisions.csv",all_decisions)):
        with (OUT/name).open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
