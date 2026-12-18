"""Exploratory analysis of previously scored MapReduce placements. No fitting."""
import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.metrics import roc_auc_score

HERE = Path(__file__).resolve().parent
OUT = HERE / "placement-risk-diagnosis"
spec = importlib.util.spec_from_file_location("features", HERE / "placement-risk-features.py")
feat = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feat)
prior = feat.prior
BASE = prior.BASE
VALID = HERE / "placement-risk-validation"


def read(path):
    return json.loads(path.read_text())


def banks():
    freeze = read(VALID / "freeze.json")
    files = read(HERE / "placement-risk-features/freeze.json")["files"]
    for path, digest in {**files, **freeze["test"]}.items():
        assert prior.digest(prior.ROOT / path) == digest
    for name, paths in [
        ("train", sorted((BASE / "training").glob("*.map-reduce.*.d*.json"))),
        ("validation", sorted((BASE / "validation").glob("*.map-reduce.*.d1.json"))),
        ("development", sorted(prior.LATER.glob("*.d1.json"))),
    ]:
        for path in paths:
            assert str(path.relative_to(prior.ROOT)) in files
            b = prior.load_bank(path)
            raw = read(path)["bank"]
            yield name, b["row"], raw["observation"], [c["layout"] for c in raw["candidates"]], b["ratio"]
    for p in freeze["test"]:
        path = prior.ROOT / p
        d = read(path)
        row = d["window"]["row"]
        assert row not in freeze["excluded_rows"]
        obs = d["bank"]["observation"]
        ref = d["records"][0]
        bal = read(BASE / "balanced-placement-v1/banks" / path.name)
        co = read(BASE / "coordinated-exchange-v1/banks" / path.name)
        for other in (bal, co):
            assert other["window"] == d["window"] and other["bank"]["observation"] == obs
        assert bal["records"] == co["balanced"]
        assert ref["event_hash"] == bal["records"][0]["event_hash"]
        for name, records in [("mover", d["records"]), ("balanced", bal["records"]),
                              ("coordinated", [ref] + co["coordinated"])]:
            assert all(r["hashes"] == ref["hashes"] for r in records)
            assert records[0]["p99_s"] == ref["p99_s"]
            yield name, row, obs, [r["layout"] for r in records], np.array(
                [r["p99_s"] / ref["p99_s"] for r in records])


def exposures(obs, layout):
    cur = np.array(obs["current_layout"])
    busy = np.zeros_like(cur)
    for n, containers in enumerate(obs["containers"]):
        for f, state, *_ in containers:
            busy[n, f] += int(state == 2)
    assert obs["workflows"][0]["functions"] == [3,0,0,0,2,1,1,1,1,1]
    demand = np.prod(np.asarray(obs["functions"])[:, [0, 3]], axis=1)
    surviving = np.minimum(cur, layout).sum(0)
    shuffle = layout[:, 2] / layout[:, 2].sum()
    scores = dict(change=np.abs(layout-cur).sum(), busy=np.maximum(busy-layout, 0).sum(),
                  load=(demand / np.maximum(surviving, .5)).max(),
                  unpaired=shuffle[layout[:, 1] == 0].sum(), concentration=shuffle.max())
    if "mover_history" in obs:
        h = obs["mover_history"]
        assert h["time"] == obs["time"] and h["horizon_s"] == 60
        loss = np.maximum(cur-layout, 0) / np.maximum(cur, 1)
        for e in h["moves"] + h["queue_samples"]:
            assert h["time"] - 60 <= e["time"] <= h["time"]
        scores["recent_queue"] = sum((loss * s["queues"]).sum() for s in h["queue_samples"])
        scores["recent_moves"] = sum(loss[m["destination"], m["function"]] for m in h["moves"])
    return scores


def score():
    clf = read(VALID / "coefficients.json")["('aug', 1.05)"]
    ridge = read(BASE / "models/ridge.json")
    rows = []
    for name, row, obs, layouts, ratio in banks():
        a = np.asarray(layouts, float)
        assert np.array_equal(a[0], obs["target_layout"])
        assert (a.sum(1) == a[0].sum(0)).all()
        assert len({l.tobytes() for l in a}) == len(a)
        x = prior.linear_features(obs, layouts)
        z = feat.extra(obs, layouts)
        aug = np.concatenate([t for m in (x, z) for t in (m-m[0], np.tile(m[0], (len(a), 1)))], axis=1)
        parts = (aug - clf["mean"]) / clf["scale"] * clf["coef"][0]
        logit = parts.sum(1) + clf["intercept"][0]
        terms = (x - x[0]) / ridge["std"] * ridge["beta"]
        ridge_score = terms.sum(1)
        ref = exposures(obs, a[0])
        for i, layout in enumerate(a):
            delta = {k:v-ref[k] for k,v in exposures(obs, layout).items()}
            delta["either"] = float(max(delta["busy"], delta["load"]) > 1e-9)
            rows.append(dict(bank=name, row=row, time=obs["time"], candidate=i,
                             ratio=ratio[i], risk=expit(logit[i]), anchor_logit=logit[0],
                             candidate_logit=logit[i]-logit[0],
                             ancestor_term=parts[i,27]-parts[0,27],
                             ancestor_delta=aug[i,27], cell_term=parts[i,1]-parts[0,1],
                             risk_without_ancestor=expit(logit[i]-parts[i,27]+parts[0,27]),
                             queue=np.sum(obs["queues"]), f7_change=x[0,0],
                             ridge=i==ridge_score.argmin(), ridge_delta=ridge_score[i],
                             change_term=terms[i,0], without_change=i==terms[:,1:].sum(1).argmin(),
                             **delta))
    return pd.DataFrame(rows)


def verify(df):
    alt = df[df.candidate != 0]
    saved = pd.read_csv(VALID / "candidates.csv")
    saved = saved[saved.field == "aug"].sort_values(["row", "candidate"])
    got = alt[alt.bank == "mover"].sort_values(["row", "candidate"])
    for col in ["row", "candidate", "ratio", "risk"]:
        np.testing.assert_allclose(got[col], saved[col], atol=1e-10)
    old = pd.read_csv(HERE / "placement-risk-features/predictions.csv")
    for name, split in [("development","later_development"), ("validation","original_validation")]:
        expected = old[(old.split == split) & (old.features == "aug") & (old.threshold == 1.05)]
        np.testing.assert_allclose(alt[alt.bank == name].risk, expected.score, atol=1e-10)
    sets = [set(df[df.bank == name].row) for name in ("train","validation","development","mover")]
    assert len(set.union(*sets)) == sum(map(len, sets))
    assert list(map(len, sets)) == [24,8,12,15]


def metrics(g, name):
    alt = g[g.candidate > 0]
    harm, severe, useful = alt.ratio >= 1.05, alt.ratio >= 1.2, alt.ratio <= .98
    flag = alt[name] >= .5 if name == "risk" else alt[name] > 1e-9
    pairs = []
    for _, state in alt.groupby(["row", "time"]):
        h = state.loc[state.ratio>=1.05, name].to_numpy()
        w = state.loc[state.ratio<=.98, name].to_numpy()
        if h.size and w.size:
            diff = h[:,None]-w
            pairs.append(((diff>1e-9)+.5*(abs(diff)<=1e-9)).mean())
    select = g[g.without_change if name == "ablation" else g.ridge]
    ratios = select.ratio.mask(flag.reindex(select.index,fill_value=False),1.)
    oracle = g.groupby(["row","time"]).ratio.min()
    return dict(signal=name, alternatives=len(alt), flags=flag.sum(), harm=harm.sum(),
                caught=(flag & harm).sum(), severe=severe.sum(), blocked=(flag & severe).sum(),
                useful=useful.sum(), lost=(flag & useful).sum(),
                auc=roc_auc_score(harm,alt[name]) if harm.nunique()==2 else None,
                comparable=len(pairs), order=np.mean(pairs) if pairs else None,
                gain=100*(1-np.exp(np.log(ratios).mean())), worst=100*max(0,ratios.max()-1),
                opportunities=(oracle<=.98).sum(), missed=(oracle<=.98).sum()-(ratios<=.98).sum(),
                harms=(ratios>=1.05).sum(), catastrophes=(ratios>=1.2).sum())


def hindsight_limit(g, name):
    """Minimum rejection threshold that preserves 80% of useful choices. Diagnostic only."""
    a = g[g.candidate > 0]
    useful = np.sort(a.loc[a.ratio <= .98, name])
    if not len(useful):
        return None
    cutoff = useful[int(np.ceil(.8 * len(useful))) - 1]
    return int(((a.ratio >= 1.2) & (a[name] > cutoff + 1e-9)).sum())


def ridge_support():
    paths = sorted((BASE / "training").glob("*.d*.json"))
    hashes = read(BASE / "models/freeze.json")["artifacts"]
    varied, choices = 0, 0
    for p in paths:
        assert prior.digest(p) == hashes[str(p.relative_to(prior.ROOT))]
        b = read(p)["bank"]
        layouts = np.asarray([c["layout"] for c in b["candidates"]])
        changes = np.abs(layouts-b["observation"]["current_layout"]).sum((1,2))
        varied += int(np.ptp(changes) > 0)
        choices += int(len(changes) > 1)
    return dict(training_banks=len(paths), choice_banks=choices, change_varied=varied)


def main():
    df = score()
    verify(df)
    rows = []
    for bank, g in df.groupby("bank", sort=False):
        for name in ["unguarded","risk","change","busy","load","either","unpaired",
                     "concentration","recent_queue","recent_moves","ablation"]:
            if name in ("unguarded","ablation"):
                g = g.assign(**{name:0})
            if g[name].notna().all():
                limit = None if name in ("unguarded","ablation","either") else hindsight_limit(g, name)
                rows.append(dict(bank=bank, **metrics(g,name), optimistic_caught=limit))
    OUT.mkdir(exist_ok=True)
    dev = df[(df.bank == "development") & (df.row != 86) & (df.candidate > 0)]
    details = dict(ridge=ridge_support(), development_auc_without_86=roc_auc_score(
        dev.ratio>=1.05, dev.risk), script=prior.digest(Path(__file__)),
        coefficients=prior.digest(VALID / "coefficients.json"),
        original=prior.digest(HERE / "placement-risk-features/freeze.json"),
        later=prior.digest(VALID / "freeze.json"))
    (OUT / "checks.json").write_text(json.dumps(details,indent=2)+"\n")
    df.to_csv(OUT / "scores.csv",index=False)
    pd.DataFrame(rows).to_csv(OUT / "warnings.csv",index=False)


if __name__ == "__main__":
    main()
