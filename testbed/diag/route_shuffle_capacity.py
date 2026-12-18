"""Reconstruct archived decision progress and compare time-dependent shuffle scores."""
import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd

from testbed.diag import matched_exchange_audit as audit
from testbed.diag import matched_exchange_study as source
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_near_boundary as near
from testbed.diag import transient_congestion as projection
from testbed.diag.forecast_headroom_instrumentation import WorkflowObserver
from testbed.diag.mover_history import MoverHistory
from testbed.diag.shuffle_capacity_predictor import score as static_score, EXCLUDED

OUT = source.ROOT/"output/data-analysis/route-shuffle-capacity"


class Captured(Exception):
    pass


def capture(key):
    path = OUT/"snapshots"/key
    if path.exists():
        return
    bank = source.read(source.BASE/"training"/key)["bank"]
    p = bank["provenance"]
    original_make = old.make_scenario
    sc, sampler, initial = original_make(p["app"],p["seed"],p["demand"],
                                           trace_window=near._source_window(bank))
    build, _, _ = old.controller_check.systems("frozen7")
    sim, adj = build(sc, initial, p["seed"], warmup=old.WARMUP.get(p["app"],60.),
                     duration=old.DURATION.get(p["app"],960.), exec_sampler=sampler)
    sim.track_res = True
    observer = WorkflowObserver().install(sim)
    hist = MoverHistory()
    hist.attach(sim,adj)
    n = 0

    def record(s,current,target,wf_rate,fn_rate,actions):
        nonlocal n
        n += 1
        if n != bank["decision_number"]:
            return
        assert s._hash.hexdigest()==bank["decision_hash"]
        np.testing.assert_array_equal(current,bank["current"])
        np.testing.assert_array_equal(target,bank["target"])
        obs = old.observed_state(s,current,target,wf_rate,fn_rate)
        if "mover_history" in bank["observation"]:
            obs["mover_history"] = hist.snapshot(s)
        if obs != bank["observation"]:
            different = [k for k in set(obs)|set(bank["observation"]) if obs.get(k)!=bank["observation"].get(k)]
            raise ValueError(f"Observation parity failed {key}: {different}")
        source.save(path,dict(time_s=float(s.now),progress=observer.snapshot(s)))
        raise Captured()

    adj.placement_recorder = record
    try:
        sim.run()
    except Captured:
        return
    raise ValueError(f"Decision not reached {key}")


def score(obs, snap, x):
    # Project existing requests with nominal service, transfer and cold starts.
    # The projector approximates F7 routing with earliest finish and holds layout fixed.
    p = projection.project(obs,snap,x)
    # Integrated predicted shuffle queue over the next 60 seconds, in task-seconds.
    return float(p["queue"][:,:,2].sum()*10)


def main(stage):
    OUT.mkdir(exist_ok=True)
    archive = pd.read_csv(audit.OUT/"archive.csv")
    archive = archive[~archive.row.isin(EXCLUDED)]
    keys = sorted(archive.state.unique())
    if stage=="capture":
        with ProcessPoolExecutor(max_workers=3) as pool:
            for _ in pool.map(capture,keys):
                pass
        return
    results=[]
    for (row,key,family), g in archive.groupby(["row","state","family"]):
        bank=source.read(source.BASE/"training"/key)["bank"]
        obs=bank["observation"]
        snap=source.read(OUT/"snapshots"/key)
        assert snap["time_s"]==obs["time"]
        matches=[]
        for jobpath in (audit.ARCHIVE/family).glob("660.map-reduce.*.json"):
            if jobpath.name.startswith(key[:-5]+".") or jobpath.name==key:
                matches.append(jobpath)
        if not matches:
            raise ValueError(f"Missing archived job {key}")
        records=[]
        for jobpath in sorted(matches):
            part=source.read(jobpath)
            records.extend(part["records"])
        d=dict(records=records,baseline_p99_s=float(g.f7.iloc[0]))
        wanted=set(g.layout_hash)
        layouts=[(0,np.asarray(bank["target"]),1.)]
        # Fixed, label-blind budget for costly DAG projections. Use evenly
        # spaced positions in the saved candidate sequence.
        eligible = [r for r in d["records"] if hashlib.sha256(
            np.asarray(r["layout"], dtype="<i8").tobytes()).hexdigest() in wanted]
        indices = np.unique(np.linspace(0, len(eligible)-1, min(3,len(eligible)), dtype=int))
        for r in [eligible[i] for i in indices]:
            x=audit.check_layout(bank,r["layout"])
            if hashlib.sha256(x.astype("<i8").tobytes()).hexdigest() in wanted:
                layouts.append((r["candidate_id"],x,r["p99_s"]/d["baseline_p99_s"]))
        seen=set()
        for cid,x,ratio in layouts:
            if x.tobytes() in seen:
                continue
            seen.add(x.tobytes())
            pressure,_=static_score(obs,x)
            results.append(dict(row=row,state=key,family=family,candidate=cid,anchor=cid==0,
                                ratio=ratio,static=pressure,temporal=score(obs,snap,x)))
    df=pd.DataFrame(results)
    df.to_csv(OUT/"candidates.csv",index=False)
    picks=[]
    for (row,key,family),g in df.groupby(["row","state","family"]):
        g=g.sort_values(["anchor","candidate"],ascending=[False,True])
        for name in ("static","temporal"):
            chosen=g[g[name]<=g[name].min()+1e-10].iloc[0]
            picks.append(dict(row=row,state=key,family=family,method=name,ratio=chosen.ratio,
                keep=bool(chosen.anchor),available=g.ratio.min()<=.98,win=chosen.ratio<=.98,
                harm=chosen.ratio>=1.05,catastrophe=chosen.ratio>=1.2,
                missed=g.ratio.min()<=.98 and chosen.ratio>.98))
    p=pd.DataFrame(picks)
    p.to_csv(OUT/"selections.csv",index=False)
    print(p.groupby("method").agg(banks=("state","size"),rows=("row","nunique"),
        wins=("win","sum"),missed=("missed","sum"),harms=("harm","sum"),
        catastrophes=("catastrophe","sum"),kept=("keep","sum")))
    print(100*np.expm1(p.assign(log=np.log(p.ratio)).groupby(["method","row"]).log.mean()
                         .groupby("method").mean()))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=["capture","evaluate"])
    main(parser.parse_args().stage)
