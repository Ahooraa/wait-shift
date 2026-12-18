"""Replay the frozen broad exchanges and audit fixed decision-time structural scores."""
import argparse
import hashlib
import itertools
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd

from testbed.diag import matched_exchange_audit as audit
from testbed.diag import matched_exchange_study as source
from testbed.diag import placement_near_boundary as near
from testbed.diag import host1_outcome_labels as old
from testbed.diag.mover_history import MoverHistory

OUT = source.BASE / "matched-structural-replay-v1"
PLAN = source.ROOT / "output/data-analysis/matched-exchange-audit/unreplayed-global.json"
SCORES = ("queue_pressure", "downstream_pressure", "node_mismatch", "host_mismatch",
          "host_uncovered", "capacity_concentration")


def structural(obs, x):
    """Fixed lower-is-better proxies using only the captured pre-decision state."""
    x = np.asarray(x, dtype=float)
    functions = np.asarray(obs["functions"])
    queues = np.asarray(obs["queues"], dtype=float)
    work = queues * functions[:, 0]
    wf = obs["workflows"][0]
    hosts = np.asarray(obs["node_to_machine"])
    host = np.stack([x[hosts == h].sum(0) for h in np.unique(hosts)])
    share = x / x.sum(0)
    hshare = host / host.sum(0)
    node_mismatch = host_mismatch = uncovered = downstream = 0.
    for u, v, mb in wf["edges"]:
        f, g = wf["functions"][u], wf["functions"][v]
        node_mismatch += mb * .5 * abs(share[:, f] - share[:, g]).sum()
        host_mismatch += mb * .5 * abs(hshare[:, f] - hshare[:, g]).sum()
        uncovered += mb * hshare[host[:, g] == 0, f].sum()
        downstream += mb * (share[:, f] * work[:, g] / np.maximum(x[:, g], 1)).sum()
    return dict(queue_pressure=float((work / np.maximum(x, 1)).sum()),
                downstream_pressure=float(downstream), node_mismatch=float(node_mismatch),
                host_mismatch=float(host_mismatch), host_uncovered=float(uncovered),
                capacity_concentration=float((share ** 2).sum()))


def reserve():
    if OUT.exists():
        raise FileExistsError(OUT)
    states = []
    for item in source.verify()["states"]:
        w = item["window"]
        p = next(x for x in source.read(PLAN) if x["seed"] == w["seed"])
        bank = source.read(source.SOURCE / f"banks/s{w['seed']}.json")["bank"]
        plan = p["plan"]
        assert plan and len(plan["candidates"]) == 3 and p["row"] == w["row"]
        base, cur = np.asarray(bank["target"]), np.asarray(bank["current"])
        seen = set()
        for c in plan["candidates"]:
            x = audit.check_layout(bank, c["layout"])
            assert abs(x-base).sum()//2 == plan["reassigned"]
            assert abs(x-cur).sum() == plan["current_change"]
            assert x.tobytes() not in seen and not np.array_equal(x, base)
            seen.add(x.tobytes())
        states.append(dict(window=w, layouts=[base.tolist()] + [c["layout"] for c in plan["candidates"]]))
    paths = [*source.FILES, "testbed/diag/matched_exchange_repair.py",
             "testbed/diag/matched_exchange_audit.py", "testbed/diag/matched_structural_replay.py",
             str(PLAN.relative_to(source.ROOT))]
    reg = dict(states=states, code_and_plan={p: source.sha(source.ROOT/p) for p in paths},
               source_registration=source.sha(source.SOURCE/"registration.json"),
               source_hashes={str((source.SOURCE/f"banks/s{s['window']['seed']}.json").relative_to(source.ROOT)):
                   source.sha(source.SOURCE/f"banks/s{s['window']['seed']}.json") for s in states},
               rules="Fixed lower-is-better scores; ties prefer F7 then lowest ID. "
               "Wins <= .98 F7, harms >= 1.05, catastrophic >= 1.20. "
               "Report within-state win/catastrophe pair ordering and full-bank selections, "
               "including F7; source rows are independent units. No fitting. "
               "Reused development states, exploratory only. No training authorized.")
    source.save(OUT/"registration.json", reg)
    print("Frozen", source.sha(OUT/"registration.json"), [s["window"]["row"] for s in states], flush=True)


def verify():
    reg = source.read(OUT/"registration.json")
    for p, h in {**reg["code_and_plan"], **reg["source_hashes"]}.items():
        if source.sha(source.ROOT/p) != h:
            raise ValueError(f"Frozen input changed: {p}")
    if source.sha(source.SOURCE/"registration.json") != reg["source_registration"]:
        raise ValueError("Source registration changed")
    source.verify()
    return reg


def run(state):
    w, layouts = state["window"], state["layouts"]
    seed = w["seed"]
    path = OUT/f"s{seed}.json"
    if path.exists():
        return str(path)
    data = source.read(source.SOURCE/f"banks/s{seed}.json")
    bank, ref = data["bank"], data["records"][0]
    original_init, original_observe = old.init_sim, old.observed_state

    def init(*args, **kwargs):
        sim, adj = original_init(*args, **kwargs)
        hist = MoverHistory()
        hist.attach(sim, adj)
        sim._matched_history = hist
        return sim, adj

    def observe(sim, *args, **kwargs):
        result = original_observe(sim, *args, **kwargs)
        result["mover_history"] = sim._matched_history.snapshot(sim)
        return result

    records = []
    started, cpu = time.perf_counter(), time.process_time()
    with patch.object(old, "init_sim", init), patch.object(old, "observed_state", observe):
        for i, layout in enumerate(layouts):
            part = OUT/"partial"/f"s{seed}-c{i}.json"
            if part.exists():
                r = source.read(part)
            else:
                r = near.replay_candidate("660.map-reduce", seed, w["demand"], w["decision"], bank, layout, i)
                if r["hashes"] != ref["hashes"]:
                    raise ValueError(f"Unmatched draws or cohort {seed}/{i}")
                if i == 0 and (r["metrics"]["event_hash"] != ref["event_hash"] or r["p99_s"] != ref["p99_s"]):
                    raise ValueError(f"F7 parity failure {seed}")
                r.pop("layout", None)
                source.save(part, r)
            records.append(r)
            print(f"row {w['row']} branch {i} P99 {r['p99_s']:.4f}", flush=True)
    source.save(path, dict(window=w, records=records, wall_s=time.perf_counter()-started,
                           cpu_s=time.process_time()-cpu))
    return str(path)


def summarize():
    reg = verify()
    rows, pairs, selected = [], [], []
    for state in reg["states"]:
        w = state["window"]
        d = source.read(OUT/f"s{w['seed']}.json")
        obs = source.read(source.SOURCE/f"banks/s{w['seed']}.json")["bank"]["observation"]
        records = d["records"]
        base = records[0]["p99_s"]
        local = []
        for i, (x, r) in enumerate(zip(state["layouts"], records, strict=True)):
            ratio = r["p99_s"]/base
            row = dict(row=w["row"], seed=w["seed"], candidate=i, p99_s=r["p99_s"],
                       f7_s=base, ratio=ratio, change_from_f7=int(abs(np.array(x)-state["layouts"][0]).sum()//2),
                       **structural(obs, x))
            rows.append(row)
            local.append(row)
        for a,b in itertools.combinations(local, 2):
            if a["ratio"] > b["ratio"]:
                a,b=b,a
            strict = a["ratio"] <= .98 and b["ratio"] >= 1.2
            separated = b["ratio"]-a["ratio"] >= .02
            if strict or separated:
                for score in SCORES:
                    diff = b[score]-a[score]
                    pairs.append(dict(row=w["row"], strict=strict, score=score,
                                      correct=float(diff>1e-12)+.5*float(abs(diff)<=1e-12)))
        for score in SCORES:
            best = min(r[score] for r in local)
            choice = next(r for r in local if r[score] <= best+1e-12)
            selected.append(dict(row=w["row"], score=score, candidate=choice["candidate"], ratio=choice["ratio"],
                                 available_win=min(r["ratio"] for r in local)<=.98))
    df, pf, sf = pd.DataFrame(rows), pd.DataFrame(pairs), pd.DataFrame(selected)
    df.to_csv(OUT/"outcomes.csv",index=False)
    pf.to_csv(OUT/"pairs.csv",index=False)
    sf.to_csv(OUT/"selections.csv",index=False)
    if len(pf):
        print("Pair accuracy (equal row weight)")
        print(pf.groupby(["strict","score","row"]).correct.mean().groupby(["strict","score"]).agg(["mean","size"]))
    sf["win"] = sf.ratio<=.98
    sf["harm"] = sf.ratio>=1.05
    sf["catastrophe"] = sf.ratio>=1.2
    sf["missed"] = sf.available_win & ~sf.win
    sf["log_ratio"] = np.log(sf.ratio)
    print(sf.groupby("score").agg(wins=("win","sum"),harms=("harm","sum"),
          catastrophes=("catastrophe","sum"),missed=("missed","sum"),mean_log=("log_ratio","mean")))
    print(df.to_string(index=False))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("reserve","run","summary"))
    p.add_argument("--workers",type=int,default=3)
    args = p.parse_args()
    if args.stage == "reserve":
        reserve()
    elif args.stage == "summary":
        summarize()
    else:
        reg = verify()
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for f in as_completed([pool.submit(run, s) for s in reg["states"]]):
                print(f.result(), flush=True)


if __name__ == "__main__":
    main()
