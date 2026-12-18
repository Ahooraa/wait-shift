"""Freeze risk classifiers on original banks and score disjoint mover-history rows."""
import csv
import hashlib
import importlib.util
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
spec = importlib.util.spec_from_file_location("features", ROOT / "output/data-analysis/placement-risk-features.py")
features = importlib.util.module_from_spec(spec)
spec.loader.exec_module(features)
prior = features.prior
OUT = ROOT / "output/data-analysis/placement-risk-validation"
MOVER = ROOT / "results/host-network/outcome-window-study/mover-history-study-v1"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if (OUT / "summary.json").exists():
        raise ValueError("Results already exist")
    oldfreeze = json.loads((ROOT / "output/data-analysis/placement-risk-features/freeze.json").read_text())
    paths = sorted((prior.BASE / "training").glob("*.map-reduce.*.d*.json"))
    for path in paths:
        if oldfreeze["files"].get(str(path.relative_to(ROOT))) != prior.digest(path):
            raise ValueError("Training hash mismatch")
    excluded = {json.loads((ROOT / p).read_text())["bank"]["provenance"]["trace_row"]
                for p in oldfreeze["files"]}
    windows = json.loads((MOVER / "registration.json").read_text())["windows"]
    eligible = [w for w in windows if w["row"] not in excluded]
    if len({w["row"] for w in eligible}) != len(eligible):
        raise ValueError("Repeated source rows")
    testpaths = [MOVER / "banks" / f"s{w['seed']}.json" for w in eligible]
    manifest = dict(script=prior.digest(Path(__file__)), features=prior.digest(Path(features.__file__)),
        baseline=prior.digest(Path(prior.__file__)), ridge=prior.digest(prior.BASE / "models/ridge.json"),
        train={str(p.relative_to(ROOT)):prior.digest(p) for p in paths},
        test={str(p.relative_to(ROOT)):prior.digest(p) for p in testpaths},
        excluded_rows=sorted(excluded), thresholds=[1.05,1.20], cutoff=.5,
        method="logistic C=0.1; equal bank weights; original Ridge veto; all disjoint mover-study rows",
        provenance="source-row disjoint from risk development; historical corpus not globally certified")
    freeze = OUT / "freeze.json"
    if freeze.exists() and json.loads(freeze.read_text()) != manifest:
        raise ValueError("Frozen inputs changed")
    freeze.write_text(json.dumps(manifest, indent=2)+"\n")

    def transform(obs, layouts, ratio, ids, row):
        x = features.linear_features if hasattr(features,"linear_features") else None
        from testbed.diag.outcome_window_train import linear_features
        x = linear_features(obs, layouts)
        z = features.extra(obs, layouts)
        base = np.concatenate([x-x[:1], np.repeat(x[:1],len(x),axis=0)],axis=1)
        aug = np.concatenate([base,z-z[:1],np.repeat(z[:1],len(z),axis=0)],axis=1)
        return dict(x=x, base=base, aug=aug, ratio=np.asarray(ratio), ids=ids, row=row)

    train = []
    for p in paths:
        d=json.loads(p.read_text()); b=d["bank"]; o={r["candidate_id"]:r for r in d["outcomes"]}
        c=b["candidates"]; values=np.array([o[v["id"]]["metrics"]["p99_makespan"] for v in c])
        train.append(transform(b["observation"],[v["layout"] for v in c],values/values[0],
                               [v["id"] for v in c],b["provenance"]["trace_row"]))
    models={}
    for field in ("base","aug"):
        groups=[b for b in train if len(b["ratio"])>1]
        x=np.concatenate([b[field][1:] for b in groups])
        w=np.concatenate([np.full(len(b["ratio"])-1,1/(len(b["ratio"])-1)) for b in groups])
        for threshold in (1.05,1.20):
            y=np.concatenate([b["ratio"][1:]>=threshold for b in groups])
            model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=2000,random_state=17))
            model.fit(x,y,logisticregression__sample_weight=w)
            models[field,threshold]=model
    ridge={k:np.asarray(v) for k,v in json.loads((prior.BASE/"models/ridge.json").read_text()).items()}
    # Freeze fitted coefficients before reading test outcomes.
    coefficients={str(k):dict(mean=m[0].mean_.tolist(),scale=m[0].scale_.tolist(),
                    coef=m[1].coef_.tolist(),intercept=m[1].intercept_.tolist()) for k,m in models.items()}
    (OUT/"coefficients.json").write_text(json.dumps(coefficients,indent=2)+"\n")
    records, decisions=[],[]
    for p,w in zip(testpaths,eligible):
        d=json.loads(p.read_text()); obs=d["bank"]["observation"]; rec=d["records"]
        if not rec or not np.array_equal(rec[0]["layout"],obs["target_layout"]):
            raise ValueError("F7 anchor mismatch")
        if any(r["hashes"] != rec[0]["hashes"] for r in rec):
            raise ValueError("Unmatched replay")
        values=np.array([r["p99_s"] for r in rec])
        b=transform(obs,[r["layout"] for r in rec],values/values[0],list(range(len(rec))),w["row"])
        rs=((b["x"]-ridge["mean"])/ridge["std"])@ridge["beta"]+ridge["intercept"]
        idx=int(rs.argmin())
        dec=dict(row=w["row"],f7_s=float(values[0]),best_s=float(values.min()),
                 ridge_s=float(values[idx]),ridge_id=idx)
        for field in ("base","aug"):
            probs=[models[field,t].predict_proba(b[field][1:])[:,1] if len(rec)>1 else np.empty(0)
                   for t in (1.05,1.20)]
            j=0 if idx and probs[0][idx-1]>=.5 else idx
            dec[field+"_s"]=float(values[j]);dec[field+"_id"]=j
            for i in range(1,len(rec)):
                records.append(dict(row=w["row"],candidate=i,field=field,ratio=float(values[i]/values[0]),
                                    risk=float(probs[0][i-1]),severe=float(probs[1][i-1])))
        decisions.append(dec)
    summary=dict(rows=len(decisions),excluded=[w["row"] for w in windows if w not in eligible],
                 provenance=manifest["provenance"],methods={})
    for field in ("base","aug"):
        rows=[r for r in records if r["field"]==field]
        y=np.array([r["ratio"] for r in rows])
        metrics={}
        for name,t in (("risk",1.05),("severe",1.20)):
            scores=np.array([r[name] for r in rows]); labels=y>=t; veto=scores>=.5
            metrics[name]=dict(positives=int(labels.sum()),positive_rows=len({r["row"] for r,l in zip(rows,labels) if l}),
                auc=float(roc_auc_score(labels,scores)) if len(set(labels))==2 else None,
                ap=float(average_precision_score(labels,scores)) if labels.any() else None,
                rejected=int(veto.sum()),harms_rejected=int((veto & labels).sum()),
                useful=int((y<=.98).sum()),useful_rejected=int((veto & (y<=.98)).sum()))
        summary["methods"][field]=metrics
    for name in ("ridge","base","aug","best"):
        ratios=[r[name+"_s"]/r["f7_s"] for r in decisions]
        summary["methods"][name+"_selection"]=dict(gain_pct=100*(1-geometric_mean(ratios)),
            wins=sum(v<=.98 for v in ratios),harms=sum(v>=1.05 for v in ratios),
            catastrophic=sum(v>=1.20 for v in ratios),worst_regression_pct=100*max(0.,max(ratios)-1),
            missed=sum(r["best_s"]<=.98*r["f7_s"] and r[name+"_s"]>.98*r["f7_s"] for r in decisions))
    for filename,rows in (("decisions.csv",decisions),("candidates.csv",records)):
        with (OUT/filename).open("w",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))


if __name__=="__main__":
    main()
