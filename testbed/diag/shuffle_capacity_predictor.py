"""Evaluate a fixed incoming-map-work / shuffle-capacity score on saved rows."""
import hashlib
import itertools

import numpy as np
import pandas as pd

from testbed.diag import matched_exchange_audit as audit
from testbed.diag import matched_exchange_study as source

OUT = source.ROOT / "output/data-analysis/shuffle-capacity-predictor"
EXCLUDED = {2, 7, 8, 12, 14, 15}


def score(obs, x):
    """Nominal excess incoming shuffle work per host, assuming local delivery."""
    x = np.asarray(x, dtype=float)
    hosts = np.asarray(obs["node_to_machine"])
    h = np.stack([x[hosts == k].sum(0) for k in np.unique(hosts)])
    fn = np.asarray(obs["functions"], dtype=float)
    wf = obs["workflows"][0]
    incoming = np.zeros(len(h))
    for u, v, _ in wf["edges"]:
        f, g = wf["functions"][u], wf["functions"][v]
        if g == 2:
            incoming += h[:, f] / h[:, f].sum() * wf["rate"] * fn[g, 0]
    capacity = h[:, 2]
    return float(np.maximum(0, incoming-capacity).sum()), float(incoming.sum())


def main():
    OUT.mkdir(exist_ok=True)
    archive = pd.read_csv(audit.OUT/"archive.csv")
    archive = archive[~archive.row.isin(EXCLUDED)]
    rows = []
    for family in ("step3", "step4a"):
        for path in sorted((audit.ARCHIVE/family).glob("660.map-reduce.*.json")):
            d = source.read(path)
            job = d["job"]
            key = "660.map-reduce.s%d.d%d.json" % (job["seed"], job["decision"])
            group = archive[(archive.family==family)&(archive.state==key)]
            if group.empty:
                continue
            bank = source.read(source.BASE/"training"/key)["bank"]
            obs = bank["observation"]
            assert bank["provenance"]["trace_row"] == int(group.row.iloc[0])
            assert obs["workflows"][0]["functions"] == [3,0,0,0,2,1,1,1,1,1]
            layouts = [(0, bank["target"], d["baseline_p99_s"])]
            for record in d["records"]:
                x = audit.check_layout(bank, record["layout"])
                digest = hashlib.sha256(x.astype("<i8").tobytes()).hexdigest()
                if digest in set(group.layout_hash):
                    layouts.append((record["candidate_id"], x, record["p99_s"]))
            seen = set()
            for cid, layout, p99 in layouts:
                x = np.asarray(layout)
                digest = x.tobytes()
                if digest in seen:
                    continue
                seen.add(digest)
                pressure, incoming = score(obs, x)
                ridge = float(audit.signals(obs,x)["ridge"])
                rows.append(dict(row=int(group.row.iloc[0]), state=key, family=family,
                    candidate=cid, layout_hash=hashlib.sha256(x.astype("<i8").tobytes()).hexdigest(),
                    anchor=cid==0, ratio=p99/d["baseline_p99_s"],
                    pressure=pressure, incoming=incoming, ridge=ridge))
    df = pd.DataFrame(rows)
    # Multiple search arms can share a state. Compare their union once.
    df = df.sort_values("anchor", ascending=False).drop_duplicates(
        ["row", "state", "family", "layout_hash"], keep="first")
    if df.empty:
        raise ValueError("No matching saved outcomes")
    # Deduplicate identical banks across search families by candidate layout via
    # separate family decisions. Weight states equally within rows, then rows equally.
    selected, pairs = [], []
    for (row,state,family), g in df.groupby(["row","state","family"]):
        assert g.anchor.sum()==1
        g = g.sort_values(["anchor","candidate"],ascending=[False,True])
        best = g.ratio.min()
        for method in ("pressure","ridge"):
            low = g[method].min()
            pick = g[g[method]<=low+1e-12].iloc[0]
            selected.append(dict(row=row,state=state,family=family,method=method,
                ratio=pick.ratio,keep=bool(pick.anchor),available=best<=.98,
                win=pick.ratio<=.98,harm=pick.ratio>=1.05,catastrophe=pick.ratio>=1.2,
                missed=best<=.98 and pick.ratio>.98))
            for a,b in itertools.product(g[g.ratio<=.98].to_dict("records"),
                                         g[g.ratio>=1.2].to_dict("records")):
                diff = b[method]-a[method]
                pairs.append(dict(row=row,state=state,family=family,method=method,
                                  correct=float(diff>1e-12)+.5*float(abs(diff)<=1e-12)))
    sel = pd.DataFrame(selected)
    df.to_csv(OUT/"candidates.csv",index=False)
    sel.to_csv(OUT/"selections.csv",index=False)
    pd.DataFrame(pairs).to_csv(OUT/"pairs.csv",index=False)
    print(sel.groupby("method").agg(states=("state","size"),rows=("row","nunique"),
        wins=("win","sum"),available=("available","sum"),missed=("missed","sum"),
        harms=("harm","sum"),catastrophes=("catastrophe","sum"),kept=("keep","sum")))
    print("Row-weighted geometric P99 change (%)")
    print(sel.assign(log=np.log(sel.ratio)).groupby(["method","row"]).log.mean()
          .groupby("method").mean().apply(lambda x:100*np.expm1(x)))


if __name__ == "__main__":
    main()
