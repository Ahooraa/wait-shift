"""Reconstruct size-matched contrasts from saved single-decision MapReduce replays."""
import hashlib
import itertools

import numpy as np
import pandas as pd

from testbed.diag import matched_exchange_study as source
from testbed.diag.outcome_window_train import linear_features

BASE = source.BASE
ARCHIVE = BASE / "near-boundary"
OUT = source.ROOT / "output/data-analysis/matched-exchange-audit"
RIDGE = source.read(BASE / "models/ridge.json")
NAMES = ("busy", "worst_fraction", "queue", "unpaired", "node_mismatch", "host_mismatch", "ridge")


def deployment(obs, layout):
    """Exposure when removing from a live layout with no pending additions or swaps."""
    current = np.asarray(obs["current_layout"])
    busy = np.zeros_like(current)
    present = np.zeros_like(current)
    for i, items in enumerate(obs["containers"]):
        for f, state, _, swap in items:
            if swap is not None:
                raise ValueError("Unresolved conversion")
            present[i, f] += 1
            busy[i, f] += state == 2
    if not np.array_equal(present, current):
        raise ValueError("Unresolved pending replica")
    removed = np.maximum(0, current - layout)
    added = np.maximum(0, layout - current)
    exposed = np.maximum(0, busy - layout)
    return removed, added, exposed, busy


def signals(obs, x):
    removed, _, exposed, busy = deployment(obs, x)
    cur = np.asarray(obs["current_layout"])
    fn = np.asarray(obs["functions"])
    queue_work = np.asarray(obs["queues"]) * fn[:, 0]
    wf = obs["workflows"][0]
    assert wf["functions"] == [3,0,0,0,2,1,1,1,1,1]
    hosts = np.asarray(obs["node_to_machine"])

    def mismatch(counts):
        share = counts/counts.sum(axis=0)
        return sum(mb * .5 * abs(share[:, wf["functions"][u]]-share[:, wf["functions"][v]]).sum()
                   for u, v, mb in wf["edges"])

    host_counts = np.stack([x[hosts == h].sum(0) for h in np.unique(hosts)])
    z = (linear_features(obs, [x])[0]-RIDGE["mean"])/RIDGE["std"]
    return dict(busy=exposed.sum(),
                worst_fraction=(exposed.sum(0)/np.maximum(1, busy.sum(0))).max(),
                queue=(queue_work*removed/np.maximum(cur, 1)).sum(),
                unpaired=x[x[:, 1] == 0, 2].sum()/x[:, 2].sum(),
                node_mismatch=mismatch(x), host_mismatch=mismatch(host_counts),
                ridge=z @ RIDGE["beta"])


def check_layout(bank, layout):
    x = np.asarray(layout)
    assert x.dtype.kind in "iu" and x.shape == np.shape(bank["target"])
    source.search.validate_candidate(x, bank["target"], bank["current"],
                                     bank["provenance"]["weights"], bank["observation"]["capacity"])
    return x


def inspect_six():
    records = []
    for item in source.verify()["states"]:
        w = item["window"]
        p = "banks/s%d.json" % w["seed"]
        main = source.read(source.SOURCE/p)
        bal = source.read(BASE/"balanced-placement-v1"/p)
        co = source.read(BASE/"coordinated-exchange-v1"/p)
        small = source.read(source.OUT/p)
        bank = main["bank"]
        obs = bank["observation"]
        assert main["window"] == bal["window"] == co["window"] == small["window"] == w
        assert main["bank"] == bal["bank"] == co["bank"]
        assert bal["records"] == co["balanced"]
        ref = main["records"][0]
        assert ref["layout"] == bank["target"] and bal["records"][0] == ref
        assert small["records"][0]["metrics"]["event_hash"] == ref["event_hash"]
        assert small["records"][0]["p99_s"] == ref["p99_s"]
        known = [dict(**r, layout=c["layout"]) for r, c in
                 zip(small["records"][1:], item["plan"]["candidates"], strict=True)]
        assert len(known) == 3
        assert len({r["metrics"]["event_hash"] for r in small["records"]}) == 4
        for label, branches in [("small", known), ("mover", main["records"][1:]),
                                ("balanced", bal["records"][1:]), ("coordinated", co["coordinated"])]:
            for i, r in enumerate(branches, 1):
                assert r["hashes"] == ref["hashes"]
                x = check_layout(bank, r["layout"])
                removed, added, exposed, _ = deployment(obs, x)
                if label == "small":
                    assert abs(x-bank["current"]).sum() == item["plan"]["current_change"]
                    assert abs(x-bank["target"]).sum() == 8
                    assert r["candidate_id"] == i
                    assert item["plan"]["candidates"][i-1]["features"] == source.features(obs, x)
                records.append(dict(row=w["row"], seed=w["seed"], family=label, candidate=i,
                    f7=ref["p99_s"], p99=r["p99_s"], pct=100*(r["p99_s"]/ref["p99_s"]-1),
                    reassigned=abs(x-bank["target"]).sum()//2, total=x.sum(),
                    share=abs(x-bank["target"]).sum()/2/x.sum(), queued=np.sum(obs["queues"]),
                    adds=added.sum(), removes=removed.sum(), busy=exposed.sum(),
                    old_busy=source.features(obs, x)["busy_removed"],
                    shuffle=abs(x[:,2]-np.array(bank["target"])[:,2]).sum()//2,
                    moves=r.get("metrics",{}).get("n_moved"), cold=r.get("metrics",{}).get("cold_starts")))
    return pd.DataFrame(records)


def recover():
    reg = source.read(ARCHIVE/"registration.json")
    saved, seen = [], {}
    for family in ("step3", "step4a"):
        for path in sorted((ARCHIVE/family).glob("660.map-reduce.*.json")):
            d = source.read(path)
            j = d["job"]
            key = "660.map-reduce.s%d.d%d.json" % (j["seed"], j["decision"])
            path0 = BASE/"training"/key
            assert source.sha(path0) == reg["input_hashes"][str(path0.relative_to(source.ROOT))]
            raw = source.read(path0)
            bank = raw["bank"]
            ref = source.read(ARCHIVE/"parity"/key)
            obs = bank["observation"]
            initial = raw["outcomes"][0]
            assert initial["candidate_id"] == 0 and initial["eligible_for_training"]
            assert bank["provenance"]["split"] == "training"
            assert ref["layout"] == bank["target"] == obs["target_layout"]
            assert bank["current"] == obs["current_layout"]
            assert ref["metrics"]["event_hash"] == initial["metrics"]["event_hash"]
            assert ref["p99_s"] == d["baseline_p99_s"] == initial["metrics"]["p99_makespan"]
            assert ref["hashes"]["arrival_hash"] == bank["arrival_hash"]
            assert ref["hashes"]["cohort_hash"] == initial["completed_ids_sha256"]
            for r in d["records"]:
                assert r["hashes"] == ref["hashes"]
                m = r["metrics"]
                assert m["n_arrived"] == m["n_completed"] == ref["hashes"]["cohort_size"]
                assert m["n_unfinished"] == 0 and m["p99_makespan"] == r["p99_s"]
                x = check_layout(bank, r["layout"])
                diff = x - bank["current"]
                actual = [a for a in r["relayout_history"] if a["time"] == obs["time"]]
                assert len(actual) == 1
                assert actual[0]["n_applied"] == max(diff.clip(min=0).sum(), (-diff).clip(min=0).sum())
                digest = hashlib.sha256(x.astype("<i8").tobytes()).hexdigest()
                identity = (key, digest)
                if identity in seen:
                    assert seen[identity] == r["p99_s"]
                    continue
                seen[identity] = r["p99_s"]
                if r["layout"] == bank["target"]:
                    continue
                saved.append(dict(family=family, state=key, row=bank["provenance"]["trace_row"],
                    time=obs["time"], decision=j["decision"], arm=j["arm"], candidate=r["candidate_id"],
                    layout_hash=digest, f7=ref["p99_s"], p99=r["p99_s"], ratio=r["p99_s"]/ref["p99_s"],
                    change=abs(diff).sum(), reassigned=abs(x-bank["target"]).sum()//2,
                    **signals(obs,x)))
    return pd.DataFrame(saved)


def compare(df):
    pairs = []
    for (_, _), sub in df.groupby(["state","change"]):
        for w, h in itertools.product(sub[sub.ratio<=.98].itertuples(), sub[sub.ratio>=1.2].itertuples()):
            scores = {}
            for name in NAMES:
                delta = getattr(h,name) - getattr(w,name)
                scores[name] = float(delta>1e-9)+.5*float(abs(delta)<=1e-9)
            pairs.append(dict(row=w.row,state=w.state, time=w.time, change=w.change,
                              source=w.family if w.family==h.family else "mixed",
                              double=w.reassigned==h.reassigned, win=w.layout_hash,
                              severe=h.layout_hash, win_ratio=w.ratio, severe_ratio=h.ratio, **scores))
    return pd.DataFrame(pairs)


def report(pairs):
    results = []
    for subset, g in [("all",pairs),("both_distances",pairs[pairs.double]),
                      ("first",pairs[pairs.time==12]), ("later",pairs[pairs.time>12]),
                      ("step3",pairs[pairs.source=="step3"]),("step4a",pairs[pairs.source=="step4a"])]:
        if not len(g):
            continue
        states = g.groupby(["row","state"])[list(NAMES)].mean()
        rows = states.groupby("row").mean()
        for name in NAMES:
            results.append(dict(subset=subset, score=name, pairs=len(g), states=len(states),
                rows=len(rows), accuracy=rows[name].mean(), ties=(g[name]==.5).sum(),
                worst_leave_one_out=(rows[name].sum()-rows[name].max())/(len(rows)-1) if len(rows)>1 else None))
    return pd.DataFrame(results)


def score_registered_warnings():
    """Recover the five v1 warnings separately from the prior fitted rankers."""
    comparisons = []
    for item in source.verify()["states"]:
        w = item["window"]
        records = source.read(source.OUT/f"banks/s{w['seed']}.json")["records"]
        for a,b in itertools.combinations(records[1:],2):
            lo,hi = sorted((a,b),key=lambda r:r["p99_s"])
            gap = (hi["p99_s"]-lo["p99_s"])/records[0]["p99_s"]
            if gap < .02:
                continue
            c = item["plan"]["candidates"]
            low,high = [c[r["candidate_id"]-1]["features"] for r in (lo,hi)]
            for name in low:
                margin = (high[name]-low[name])*(-1 if name=="added_queue" else 1)
                comparisons.append(dict(row=w["row"], lower=lo["candidate_id"],
                    higher=hi["candidate_id"],gap=gap,signal=name,
                    accuracy=float(margin>1e-9)+.5*float(abs(margin)<=1e-9)))
    return pd.DataFrame(comparisons)


def main():
    OUT.mkdir(exist_ok=True)
    score_registered_warnings().to_csv(OUT/"registered-warnings.csv",index=False)
    six = inspect_six()
    six.to_csv(OUT/"same-states.csv",index=False)
    print(six.groupby(["row","family"]).pct.agg(["min","max"]).unstack().round(2))
    print(six.groupby("family").agg({"pct":["min","max"],"share":["min","median","max"]}))
    df = recover()
    df.to_csv(OUT/"archive.csv",index=False)
    print(df.groupby("family").agg({"state":"nunique","ratio":"size"}))
    pairs = compare(df)
    pairs.to_csv(OUT/"matched-pairs.csv",index=False)
    if len(pairs):
        summary = report(pairs)
        summary.to_csv(OUT/"ordering.csv",index=False)
        print(summary.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
