"""Decision-time exchange diagnostics and matched proposals, without launching replays."""
from collections import defaultdict

import numpy as np
import pandas as pd

from testbed.diag import matched_exchange_audit as audit

study = audit.source


def fixed_exposure(obs, x):
    """Compare deployment from the running state to deployment of F7 from that state."""
    base = np.asarray(obs["target_layout"])
    cur = np.asarray(obs["current_layout"])
    queues = np.asarray(obs["queues"])
    work = queues * np.asarray(obs["functions"])[:, 0]
    incoming = np.zeros_like(queues)
    hist = obs["mover_history"]
    assert obs["time"] == hist["time"]
    for move in hist["moves"]:
        assert hist["time"] - hist["horizon_s"] <= move["time"] <= hist["time"]
        incoming[move["destination"], move["function"]] += 1

    def exposure(y):
        removed, added, exposed, _ = audit.deployment(obs, y)
        loss = removed/np.maximum(cur, 1)
        return dict(busy_removed=int(exposed.sum()), queued_donor=float((loss*work).sum()),
                    recent_donor=float((loss*incoming).sum()),
                    added_queue=float((added*work/np.maximum(cur, 1)).sum()),
                    queued_without_replica=int(queues[y==0].sum()))

    a, b = exposure(x), exposure(base)
    return {**a, **{"delta_"+k:a[k]-b[k] for k in a}}


def propose(obs, seed, samples=1024, global_search=False):
    """Generate matched exchanges by equal-weight permutation or global MILP."""
    base, cur = np.asarray(obs["target_layout"]), np.asarray(obs["current_layout"])
    n, f = base.shape
    weights = np.asarray(obs["functions"])[:, 2]
    rng = np.random.default_rng(seed+20261217)
    ni, fi = np.nonzero(base)
    reps = base[ni, fi]
    slots = np.repeat(ni, reps)
    functions = np.repeat(fi, reps)
    groups = [np.flatnonzero(weights[functions] == w) for w in np.unique(weights)]
    pools = defaultdict(dict)
    for _ in range(samples):
        if global_search:
            x, _ = study.search.feasible_reallocation(base, base, weights, obs["capacity"], rng)
            if x is None:
                continue
        else:
            perm = functions.copy()
            for g in groups:
                perm[g] = rng.permutation(functions[g])
            x = np.bincount(slots*f+perm, minlength=n*f).reshape(base.shape)
        distance = int(abs(x-base).sum()//2)
        if distance and not np.array_equal(x,cur):
            pools[distance, int(abs(x-cur).sum())][x.tobytes()] = x
    eligible = [k for k, v in pools.items() if len(v)>=3]
    if not eligible:
        return None
    target, change = min(eligible, key=lambda k:(abs(k[0]-base.sum()/2), -len(pools[k]), k))
    pool = list(pools[target, change].values())
    ranked = sorted(pool, key=lambda x:(audit.signals(obs,x)["host_mismatch"], x.tobytes()))
    selected = []
    for i in [0,len(ranked)//2,len(ranked)-1]:
        x = ranked[i]
        study.search.validate_candidate(x,base,cur,weights,obs["capacity"])
        if not global_search:
            np.testing.assert_allclose(x@weights,base@weights)
        assert abs(x-cur).sum()==change and abs(x-base).sum()==2*target
        selected.append(dict(layout=x.tolist(), host_mismatch=audit.signals(obs,x)["host_mismatch"],
                             exposure=fixed_exposure(obs,x)))
    return dict(reassigned=target,total=int(base.sum()),current_change=change,
                feasible_in_group=len(pool),candidates=selected)


def later():
    reg = study.read(study.ROOT/"output/data-analysis/placement-risk-validation/freeze.json")
    for rel, digest in reg["test"].items():
        path = study.ROOT/rel
        assert study.sha(path) == digest
        d = study.read(path)
        b = study.read(study.BASE/"balanced-placement-v1/banks"/path.name)
        c = study.read(study.BASE/"coordinated-exchange-v1/banks"/path.name)
        assert d["bank"] == b["bank"] == c["bank"] and b["records"] == c["balanced"]
        assert d["records"][0] == b["records"][0]
        anchor = d["records"][0]
        for name, recs in [("mover",d["records"][1:]),("balanced",b["records"][1:]),
                           ("coordinated",c["coordinated"])]:
            for i, record in enumerate(recs,1):
                assert record["hashes"]==anchor["hashes"]
                x = audit.check_layout(d["bank"],record["layout"])
                yield dict(family=name,row=d["window"]["row"],state=path.name,candidate=i,
                           ratio=record["p99_s"]/anchor["p99_s"],**audit.signals(d["bank"]["observation"],x))


def policy(group, obs, label):
    anchor = audit.signals(obs, np.asarray(obs["target_layout"]))
    ratios = np.r_[1, group.ratio.to_numpy()]
    for score in ["host_mismatch","ridge","hindsight"]:
        values = ratios if score=="hindsight" else np.r_[anchor[score],group[score].to_numpy()]
        ix = np.flatnonzero(values<=values.min()+1e-12)[0]
        yield dict(group=label,row=group.row.iloc[0],state=group.state.iloc[0],rule=score,
                   changed=int(ix>0),ratio=ratios[ix],available_win=ratios.min()<=.98)


def matching_group(group, total):
    options = group.groupby(["reassigned","change"],sort=False)
    viable = [k for k,g in options if len(g)>=3]
    if not viable:
        return None
    key = min(viable,key=lambda k: (abs(k[0]-total/2), -len(options.get_group(k)), k))
    ranked = options.get_group(key).sort_values(["host_mismatch","layout_hash"])
    return ranked.iloc[[0,(len(ranked)-1)//2,-1]]


def generate_global():
    results=[]
    for item in study.verify()["states"]:
        w=item["window"]
        obs=study.read(study.SOURCE/f"banks/s{w['seed']}.json")["bank"]["observation"]
        plan=propose(obs,w["seed"],128,True)
        results.append(dict(seed=w["seed"],row=w["row"],plan=plan))
        print(w["row"], None if not plan else (plan["reassigned"],plan["total"],plan["feasible_in_group"]),flush=True)
    study.save(audit.OUT/"unreplayed-global.json",results)


def main():
    audit.OUT.mkdir(exist_ok=True)
    fixed, plans, records = [], [], []
    for item in study.verify()["states"]:
        w=item["window"]
        obs=study.read(study.SOURCE/f"banks/s{w['seed']}.json")["bank"]["observation"]
        for i,c in enumerate(item["plan"]["candidates"],1):
            fixed.append(dict(row=w["row"],candidate=i,**fixed_exposure(obs,np.array(c["layout"]))))
        plan=propose(obs,w["seed"])
        plans.append(dict(seed=w["seed"],row=w["row"],plan=plan))
    study.save(audit.OUT/"unreplayed-layouts.json", plans)
    pd.DataFrame(fixed).to_csv(audit.OUT/"corrected-exposure.csv",index=False)
    df=pd.read_csv(audit.OUT/"archive.csv")
    triples=[]
    for state,g in df.groupby("state"):
        obs=study.read(study.BASE/"training"/state)["bank"]["observation"]
        records.extend(policy(g,obs,"first" if obs["time"]==12 else "later"))
        group = matching_group(g,np.sum(obs["target_layout"]))
        if group is not None:
            triples.append(group)
    if triples:
        pd.concat(triples).to_csv(audit.OUT/"matched-triples.csv",index=False)
    for (family,state),g in pd.DataFrame(later()).groupby(["family","state"]):
        obs=study.read(study.SOURCE/"banks"/state)["bank"]["observation"]
        records.extend(policy(g,obs,family))
    df=pd.DataFrame(records)
    df.to_csv(audit.OUT/"selections.csv",index=False)
    summary=[]
    for (label,score),g in df.groupby(["group","rule"]):
        summary.append(dict(group=label,score=score,states=len(g),rows=g.row.nunique(),
            changed=g.changed.sum(),gain=100*(1-np.exp(np.log(g.ratio).groupby(g.row).mean().mean())),
            wins=(g.ratio<=.98).sum(),missed=(g.available_win&(g.ratio>.98)).sum(),
            harms=(g.ratio>=1.05).sum(),severe=(g.ratio>=1.20).sum(),worst=100*max(0,g.ratio.max()-1)))
    summary=pd.DataFrame(summary)
    summary.to_csv(audit.OUT/"policy.csv",index=False)
    print(summary.round(3).to_string(index=False))
    for p in plans:
        x=p["plan"]
        print(p["row"], None if not x else (x["reassigned"],x["total"],x["current_change"],x["feasible_in_group"]))


if __name__=="__main__":
    main()
    generate_global()
