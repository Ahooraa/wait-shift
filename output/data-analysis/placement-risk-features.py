"""Explore decision-time placement risk features on saved MapReduce banks."""
import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("prior", ROOT / "output/data-analysis/placement-harm-feasibility.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
OUT = ROOT / "output/data-analysis/placement-risk-features"


def extra(obs, layouts):
    current = np.asarray(obs["current_layout"], float)
    anchor = np.asarray(obs["target_layout"], float)
    queues = np.asarray(obs["queues"], float)
    hosts = np.asarray(obs["node_to_machine"])
    duration = np.asarray([f[0] for f in obs["functions"]])
    n, nf = current.shape
    edges = np.zeros((nf, nf))
    for wf in obs["workflows"]:
        for u, v, size in wf["edges"]:
            f, g = wf["functions"][u], wf["functions"][v]
            edges[f, g] += wf["rate"] * size
    reach = (edges > 0).astype(float)
    for k in range(nf):
        reach = np.maximum(reach, reach[:, k, None] * reach[None, k, :])
    np.fill_diagonal(reach, 0)
    work = queues * duration
    out = []
    for layout in np.asarray(layouts, float):
        removed = np.maximum(anchor-layout, 0)
        added = np.maximum(layout-anchor, 0)
        remaining = np.maximum(layout, 1)
        downstream = work @ reach
        donor_work = (work * removed / remaining).sum()
        donor_down = (downstream * removed / remaining).sum()
        recipient = (work * added / remaining).sum()
        host_counts = np.stack([layout[hosts == h].sum(0) for h in np.unique(hosts)])
        old_hosts = np.stack([anchor[hosts == h].sum(0) for h in np.unique(hosts)])
        coverage_loss = ((old_hosts > 0) & (host_counts == 0)).sum()
        # Replica changes and exposure are proxies for future control actions.
        out.append([donor_work, donor_down, recipient, (removed * downstream).max(),
                    (removed * work).max(), coverage_loss,
                    (np.maximum(current-layout, 0) * work).sum(),
                    (np.maximum(layout-current, 0) * downstream).sum(),
                    np.abs(layout-current).sum(), np.abs(layout-anchor).sum()])
    return np.asarray(out)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    train = sorted((prior.BASE / "training").glob("*.map-reduce.*.d*.json"))
    valid = sorted((prior.BASE / "validation").glob("*.map-reduce.*.d1.json"))
    later = sorted(prior.LATER.glob("*.d1.json"))
    frozen = json.loads((prior.BASE / "models/freeze.json").read_text())["artifacts"]
    for p in train + valid:
        if frozen.get(str(p.relative_to(ROOT))) != prior.digest(p):
            raise ValueError(f"Hash mismatch {p}")
    manifest = dict(script=prior.digest(Path(__file__)), prior=prior.digest(Path(prior.__file__)),
        files={str(p.relative_to(ROOT)):prior.digest(p) for p in train+valid+later},
        thresholds=[1.05,1.20], cutoff=.5, features="baseline plus static DAG, capacity and move proxies")
    freeze = OUT / "freeze.json"
    if freeze.exists() and json.loads(freeze.read_text()) != manifest:
        raise ValueError("Inputs changed")
    if (OUT / "summary.json").exists():
        raise ValueError("Results already exist")
    freeze.write_text(json.dumps(manifest, indent=2)+"\n")
    def load(p):
        b = prior.load_bank(p)
        raw = json.loads(p.read_text())["bank"]
        z = extra(raw["observation"], [c["layout"] for c in raw["candidates"]])
        b["aug"] = np.concatenate([b["features"], z-z[:1], np.repeat(z[:1],len(z),axis=0)],axis=1)
        return b
    groups = [[load(p) for p in paths] for paths in (train,valid,later)]
    rowsets = [{b["row"] for b in group} for group in groups]
    if any(rowsets[i] & rowsets[j] for i in range(3) for j in range(i)):
        raise ValueError("Overlapping source rows")
    def fit(banks, field, threshold):
        banks = [b for b in banks if len(b["ratio"]) > 1]
        x = np.concatenate([b[field][1:] for b in banks])
        y = np.concatenate([b["ratio"][1:] >= threshold for b in banks])
        w = np.concatenate([np.full(len(b["ratio"])-1,1/(len(b["ratio"])-1)) for b in banks])
        if len(set(y)) < 2:
            return float(np.average(y,weights=w))
        model = make_pipeline(StandardScaler(), LogisticRegression(C=.1,max_iter=2000,random_state=17))
        model.fit(x,y,logisticregression__sample_weight=w)
        return model
    def predict(model,b,field):
        if isinstance(model,float):
            return np.full(len(b["ratio"])-1,model)
        if len(b["ratio"]) == 1:
            return np.empty(0)
        return model.predict_proba(b[field][1:])[:,1]
    ridge = {k:np.asarray(v) for k,v in json.loads((prior.BASE/"models/ridge.json").read_text()).items()}
    summary, records = {}, []
    for split, group in zip(("training_oof","original_validation","later_development"),groups):
        summary[split] = {}
        for field in ("features","aug"):
            for threshold in (1.05,1.20):
                rows, choices = [], []
                fixed = None if split=="training_oof" else fit(groups[0],field,threshold)
                for b in group:
                    model = fit([t for t in groups[0] if t["row"] != b["row"]],field,threshold) if fixed is None else fixed
                    p = predict(model,b,field)
                    for i,score in enumerate(p,1):
                        rows.append(dict(row=b["row"],ratio=float(b["ratio"][i]),score=float(score)))
                    rs = ((b["x"]-ridge["mean"])/ridge["std"]) @ ridge["beta"] + ridge["intercept"]
                    i = int(rs.argmin())
                    j = 0 if i and p[i-1] >= .5 else i
                    choices.append((float(b["ratio"][i]),float(b["ratio"][j])))
                y=np.array([r["ratio"]>=threshold for r in rows])
                p=np.array([r["score"] for r in rows])
                result=dict(positives=int(y.sum()),positive_rows=len({r["row"] for r,t in zip(rows,y) if t}),
                    auc=float(roc_auc_score(y,p)) if len(set(y))==2 else None,
                    ap=float(average_precision_score(y,p)) if y.any() else None,
                    thresholds={})
                for cutoff in (.1,.2,.3,.5):
                    reject=p>=cutoff
                    result["thresholds"][str(cutoff)]=dict(rejected=int(reject.sum()),
                        harms=int((reject & y).sum()),useful=int((reject & np.array([r["ratio"]<=.98 for r in rows])).sum()))
                from statistics import geometric_mean
                result["guarded_gain_pct"]=100*(1-geometric_mean(v[1] for v in choices))
                summary[split][field+"_"+str(threshold)]=result
                records.extend(dict(split=split,features=field,threshold=threshold,**r) for r in rows)
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    with (OUT/"predictions.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(records[0]));writer.writeheader();writer.writerows(records)
    print(json.dumps({s:{k:{v:r[v] for v in ("auc","ap","guarded_gain_pct")} for k,r in d.items()} for s,d in summary.items()},indent=2))


if __name__ == "__main__":
    main()
