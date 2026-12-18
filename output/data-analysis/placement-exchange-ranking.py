"""Exploratory within-state ranking of saved MapReduce exchanges."""
import importlib.util
import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
OUT = HERE / "placement-exchange-ranking"
spec = importlib.util.spec_from_file_location("banks", HERE / "placement-risk-diagnosis.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def descriptors(obs, layouts):
    cur = np.asarray(obs["current_layout"], float)
    anchor = np.asarray(obs["target_layout"], float)
    q = np.asarray(obs["queues"], float)
    fn = np.asarray(obs["functions"], float)
    hosts = np.asarray(obs["node_to_machine"])
    busy = np.zeros_like(cur)
    idle = np.zeros_like(cur)
    for n, containers in enumerate(obs["containers"]):
        for f, state, *_ in containers:
            busy[n, f] += state == 2
            idle[n, f] += state == 0
    assert np.array_equal(busy + idle <= cur, np.ones_like(cur, dtype=bool))
    edges = np.zeros((cur.shape[1], cur.shape[1]))
    for wf in obs["workflows"]:
        for u, v, size in wf["edges"]:
            edges[wf["functions"][u], wf["functions"][v]] += wf["rate"] * size
    reach = (edges > 0).astype(float)
    for k in range(len(reach)):
        reach = np.maximum(reach, reach[:, k, None] * reach[None, k, :])
    np.fill_diagonal(reach, 0)
    upstream = q * fn[:, 0] @ reach
    hist = obs.get("mover_history")
    arrivals = np.zeros_like(cur)
    if hist is not None:
        for move in hist["moves"]:
            assert obs["time"] - hist["horizon_s"] <= move["time"] <= obs["time"]
            arrivals[move["destination"], move["function"]] += 1
    result = []
    for layout in np.asarray(layouts, float):
        removed = np.maximum(cur - layout, 0)
        added = np.maximum(layout - cur, 0)
        # Removal order is approximate for pending swaps and heterogeneous instances.
        busy_removed = np.maximum(removed - idle, 0)
        surviving = np.minimum(cur, layout)
        host_survive = np.zeros_like(cur)
        for h in np.unique(hosts):
            host_survive[hosts == h] = surviving[hosts == h].sum(0)
        lost = removed / np.maximum(cur, 1)
        # Local exposure and capacity remaining on the same host and node.
        local = np.stack([removed, added, busy_removed, np.minimum(removed, idle),
                          lost*q*fn[:, 0], lost*upstream, lost*arrivals,
                          removed*np.maximum(q+upstream/np.maximum(fn[:, 0], 1e-9), 0)
                          / np.maximum(surviving, .5),
                          added*q*fn[:, 0], added*upstream,
                          removed/np.maximum(host_survive, .5)], axis=-1)
        # Aggregate baseline discards function and node. Function version retains function.
        result.append((local.sum(axis=(0, 1)), local.sum(axis=0).ravel(), local.ravel()))
    return [np.asarray([r[i] for r in result]) for i in range(3)]


def collect():
    states = []
    for bank, row, obs, layouts, ratios in mod.banks():
        a = np.asarray(layouts, float)
        assert np.array_equal(a[0], obs["target_layout"])
        assert (a.sum(1) == a[0].sum(0)).all()
        sizes = np.abs(a - obs["current_layout"]).sum((1, 2))
        ridge = mod.read(mod.BASE / "models/ridge.json")
        x = mod.prior.linear_features(obs, a)
        ridge_scores = ((x - ridge["mean"]) / ridge["std"]) @ np.asarray(ridge["beta"])
        states.append(dict(bank=bank, row=row, time=obs["time"], sizes=sizes,
                           ratios=ratios, x=descriptors(obs, a), ridge=ridge_scores))
    return states


def pairs(state, tolerance):
    y = state["ratios"]
    wins = np.flatnonzero(y <= .98)
    harms = np.flatnonzero(y >= 1.20)
    return [(int(w), int(h)) for w in wins for h in harms
            if abs(state["sizes"][w] - state["sizes"][h]) <= tolerance]


def fit(states, feature, tolerance):
    xs, ys, weights = [], [], []
    for s in states:
        p = pairs(s, tolerance)
        for w, h in p:
            delta = s["x"][feature][w] - s["x"][feature][h]
            xs.extend([delta, -delta])
            ys.extend([1, 0])
            weights.extend([1 / (2 * len(p))] * 2)
    if not xs:
        return None
    scale = StandardScaler(with_mean=False)
    x = scale.fit_transform(np.asarray(xs))
    model = LogisticRegression(C=.1, fit_intercept=False, max_iter=2000, random_state=17)
    model.fit(x, ys, sample_weight=weights)
    return scale, model


def evaluate(states, model, feature, tolerance, split):
    rows = []
    for s in states:
        p = pairs(s, tolerance)
        for w, h in p:
            if model is None:
                continue
            scale, classifier = model
            delta = s["x"][feature][w] - s["x"][feature][h]
            margin = float(classifier.decision_function(scale.transform(delta[None]))[0])
            rows.append(dict(split=split, feature=feature, tolerance=tolerance, bank=s["bank"],
                             row=s["row"], time=s["time"], win=w, harm=h,
                             size_gap=abs(s["sizes"][w]-s["sizes"][h]), margin=margin,
                             correct=float(margin > 1e-9)+.5*float(abs(margin)<=1e-9)))
    return rows


def nearest(states, models):
    """Describe closest unmatched pairs without changing the registered tolerance."""
    rows = []
    for s in states:
        p = pairs(s, float("inf"))
        if not p:
            continue
        gap = min(abs(s["sizes"][w] - s["sizes"][h]) for w, h in p)
        for w, h in p:
            if abs(s["sizes"][w] - s["sizes"][h]) != gap:
                continue
            row = dict(bank=s["bank"], row=s["row"], time=s["time"], win=w, harm=h,
                       gap=gap, win_ratio=s["ratios"][w], harm_ratio=s["ratios"][h])
            row["ridge_margin"] = s["ridge"][h] - s["ridge"][w]
            for f, model in enumerate(models):
                if model is not None:
                    scale, classifier = model
                    delta = s["x"][f][w] - s["x"][f][h]
                    row[f"feature_{f}_margin"] = float(
                        classifier.decision_function(scale.transform(delta[None]))[0])
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    states = collect()
    train = [s for s in states if s["bank"] == "train"]
    rowsets = {b: {s["row"] for s in states if s["bank"] == b}
               for b in ("train", "validation", "development", "mover")}
    assert all(not a & b for a, b in itertools.combinations(rowsets.values(), 2))
    for bank in ("balanced", "coordinated"):
        assert {s["row"] for s in states if s["bank"] == bank} == rowsets["mover"]
    rows, counts = [], []
    for tol in (0, 2):
        for bank in sorted({s["bank"] for s in states}):
            group = [s for s in states if s["bank"] == bank]
            eligible = [s for s in group if pairs(s, tol)]
            counts.append(dict(tolerance=tol, bank=bank, states=len(group), eligible=len(eligible),
                               rows=len({s["row"] for s in eligible}),
                               pairs=sum(len(pairs(s, tol)) for s in eligible)))
        for feature in range(3):
            # Leave one entire source row out for training diagnostics.
            for row in sorted({s["row"] for s in train}):
                model = fit([s for s in train if s["row"] != row], feature, tol)
                rows.extend(evaluate([s for s in train if s["row"] == row], model, feature, tol, "row_oof"))
            model = fit(train, feature, tol)
            for bank in sorted({s["bank"] for s in states} - {"train"}):
                rows.extend(evaluate([s for s in states if s["bank"] == bank], model, feature, tol, bank))
    OUT.mkdir(exist_ok=True)
    models = [fit(train, f, 0) for f in range(3)]
    nearest(states, models).to_csv(OUT / "nearest-descriptive.csv", index=False)
    ridge_rows = []
    for tol in (0, 2):
        for s in states:
            for w, h in pairs(s, tol):
                margin = s["ridge"][h] - s["ridge"][w]
                ridge_rows.append(dict(tolerance=tol, bank=s["bank"], row=s["row"],
                                       time=s["time"], win=w, harm=h,
                                       correct=float(margin > 1e-9) + .5 * float(abs(margin) <= 1e-9)))
    pd.DataFrame(ridge_rows).to_csv(OUT / "ridge-pairs.csv", index=False)
    pd.DataFrame(counts).to_csv(OUT / "coverage.csv", index=False)
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT / "pairs.csv", index=False)
    if len(frame):
        # Equal weight per state, then per source row.
        keys = ["tolerance", "split", "feature"]
        per_state = frame.groupby(keys + ["row", "time"]).correct.mean().reset_index()
        per_row = per_state.groupby(keys + ["row"]).correct.mean().reset_index()
        summary = per_row.groupby(keys).correct.agg(["mean", "count", "min", "max"]).reset_index()
        summary.to_csv(OUT / "accuracy.csv", index=False)
        print(summary.round(3).to_string(index=False))
    print(pd.DataFrame(counts).to_string(index=False))


if __name__ == "__main__":
    main()
