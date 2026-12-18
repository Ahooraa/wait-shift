"""Descriptive decomposition of two previously ranked banks. No simulation."""
import gzip
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from dfps.o3s import sizing_counts
from testbed import frozen_live
from testbed.diag import rank_saved_readiness_layouts as r
from testbed.diag.forecast_headroom_signals import hindsight_ready_forecast

FUNCTIONS = {"690.ml": ["generate", "train"],
             "680.excamera": ["encode", "rebase", "reencode", "split"]}


def scores(row, bank, layouts):
    case = row["case"]
    path = r.CAPTURE / (case["app"] + ".json.gz")
    assert r.sha(path) == row["capture_sha256"]
    with gzip.open(path) as src:
        data = json.load(src)
    obs, snap = bank["observation"], data["decisions"][0]
    now, events = snap["time_s"], data["readiness_events"]
    past, delays = r.past_observations(case, bank, events, now)
    x = np.asarray(bank["target"])
    assert bank["current"] == bank["target"] and r.layout_hash(x) == row["native"]
    forecasts = dict(simple=r.forecast_adapter(obs, snap, past, delays),
                     hindsight=hindsight_ready_forecast(events, now, r.HORIZON, *x.shape))
    mu, cold, weight, _ = np.asarray(obs["functions"]).T
    q = np.asarray(obs["queues"])
    out = {}
    for item in row["candidates"]:
        key = item["layout_sha256"]
        y = np.asarray(layouts[key])
        assert r.layout_hash(y) == key and np.array_equal(x.sum(0), y.sum(0))
        assert np.all(y @ weight <= np.asarray(obs["capacity"]) + 1e-8)
        m = mu * (1. / (y+1) - 1. / (x+1))
        startup = cold * np.maximum(y-x, 0)
        changes = []
        for n, f in zip(*np.where(x != y)):
            changes.append(dict(node=int(n), function=FUNCTIONS[case["app"]][f],
                                before=int(x[n,f]), after=int(y[n,f]), queued=int(q[n,f]),
                                startup=float(startup[n,f]), queue_delta=float((m*q)[n,f]),
                                **{name: dict(ready=float(v[n,f]), ready_delta=float((m*v)[n,f]))
                                   for name, v in forecasts.items()}))
        record = dict(changes=changes, queue_delta=float((q*m).sum()), startup=float(startup.sum()))
        for name, v in forecasts.items():
            score = name + "_cost"
            ordered = sorted(row["candidates"], key=lambda a: (round(a[score], 10),
                             a["layout_sha256"] != row["native"], a["layout_sha256"]))
            ref = next(a[score] for a in ordered if a["layout_sha256"] == row["native"])
            delta = float(((q+v)*m + startup).sum())
            np.testing.assert_allclose(delta, item[score]-ref, atol=1e-9, rtol=0)
            record[name] = dict(rank=ordered.index(item)+1, ready_delta=float((v*m).sum()),
                                total_delta=delta)
        out[key] = record
    return now, out


def allocator(case, bank):
    """Construct F7 without advancing the simulation clock."""
    sc, _, initial = r.make_scenario(case["app"], case["seed"], case["demand"],
                                     trace_window=r._source_window(bank))
    _, adj = frozen_live.build(sc, initial, case["seed"], arm="frozen7", warmup=60., duration=960.)
    assert not any(adj.churn.get(k) for k in ("shrink_delay", "fast_scale", "shrink_hold_s",
                                             "cap", "min_frac", "min_backlog", "event_relayout"))
    assert adj.blind and adj.cand_mode == "nosim"
    return sc, adj


def allocation(context, layout, time, expected=None):
    """Only price an allocation. F7 reads arrivals strictly before time."""
    sc, adj = context
    cur = np.asarray(layout)
    state = SimpleNamespace(sc=sc, now=time, N=len(cur), cnt=cur.T)
    actions = []
    adj.placement_recorder = lambda *args: actions.extend(args[-1])
    _, (_, proposed), lam, _ = adj.candidates(state)
    if expected is not None:
        np.testing.assert_array_equal(proposed, expected)
    need = sizing_counts(sc, lam * [f.exec_time for f in sc.functions], adj.util_cap, False)
    return dict(requested=need.tolist(), realized=proposed.sum(0).tolist(),
                actions_sign_function_node=np.asarray(actions, dtype=int).tolist(),
                slack_before=(sc.ecc-cur @ sc.fw).tolist())


def lines(path):
    with gzip.open(path) as src:
        for line in src:
            yield json.loads(line)


def saved_cell(case, key):
    cell = r.read(r.CELLS / f"{case['app']}.s{case['seed']}.d{case['decision']}.{key}.json")
    assert cell["freeze"] == r.sha(r.FREEZE) and cell["case"] == case and cell["layout_sha256"] == key
    assert cell["metrics"]["n_unfinished"] == 0
    return cell


def branch(case, key, now, layout):
    prefix = r.CELLS.parent.parent / "mechanism-stage1" / f"{case['app']}.s{case['seed']}.{key[:12]}"
    rec = r.read(Path(str(prefix)+".json"))
    cell = saved_cell(case, key)
    assert rec["case"] == case and rec["layout"] == key and rec["parity"]
    assert rec["hashes"] == cell["hashes"] and rec["metrics"]["event_hash"] == cell["metrics"]["event_hash"]
    requests = {i: (a, end) for i, _, a, end in lines(str(prefix)+".requests.gz")}
    p99 = cell["metrics"]["p99_makespan"]
    assert len(requests) == cell["metrics"]["n_completed"]
    np.testing.assert_allclose(np.percentile([b-a for a,b in requests.values()], 99), p99, atol=1e-9, rtol=0)
    snaps = {s["t"]-now: s for s in rec["snapshots"]}
    assert all(s["layout"] == layout for t, s in snaps.items() if 0 < t <= r.HORIZON)
    history = {str(t): dict(counts=np.sum(s["layout"], axis=0).tolist(),
                            queues=np.sum(s["queues"], axis=0).tolist())
               for t,s in snaps.items()}
    return requests, snaps, str(prefix)+".tasks.gz", dict(p99_s=p99, snapshots=history)


def summarize_tasks(path, requests, focus, functions, now, shape):
    starts = np.zeros(shape, dtype=int)
    tasks = {i: {} for i in focus}
    for i, _, k, _, n, first, start, end, moves in lines(path):
        if i not in requests:
            continue
        if now <= start < now+r.HORIZON:
            starts[n, functions[k]] += 1
        if i in focus:
            tasks[i][k] = dict(node=n, enqueue=first, start=start, end=end,
                               enqueue_to_start=start-first, moves=moves)
    for i, group in tasks.items():
        assert len(group) == len(functions)
        assert abs(max(t["end"] for t in group.values()) - requests[i][1]) < 1e-7
    return starts.tolist(), tasks


def analyze(row, result, layouts):
    case = row["case"]
    assert case == result["case"] and result["matching_verified"]
    assert r.sha(r.ROOT/case["path"]) == row["bank_sha256"]
    bank = r.read(r.ROOT/case["path"])["bank"]
    winner = result["best_observed"]["layout_sha256"]
    assert bank["provenance"]["split"] == "training"
    now, costs = scores(row, bank, layouts)
    roles = dict(native=row["native"], best=winner)
    branches = {role: branch(case, k, now, layouts[k]) for role,k in roles.items()}
    requests = branches["native"][0]
    assert {i:a for i,(a,_) in requests.items()} == {i:a for i,(a,_) in branches["best"][0].items()}
    p99 = branches["native"][3]["p99_s"]
    focus = {i for i,(a,b) in requests.items() if b-a > p99}
    ml = case["app"] == "690.ml"
    context = allocator(case, bank)
    if not ml:
        # The two order statistics interpolated for each branch's P99.
        focus = set()
        for req, *_ in branches.values():
            j = int(.99*(len(req)-1))
            focus.update(sorted(req, key=lambda i: req[i][1]-req[i][0])[j:j+2])
    for req, snaps, path, summary in branches.values():
        summary["starts_during_forecast"], tasks = summarize_tasks(
            path, req, focus, bank["observation"]["workflows"][0]["functions"], now,
            np.shape(bank["target"]))
        if ml:
            summary["next_allocation"] = allocation(context, snaps[60]["layout"],
                                                    snaps[60]["t"], snaps[64]["layout"])
            summary["native_tail"] = dict(n=len(focus), earliest_arrival=min(req[i][0] for i in focus),
                mean_to_generate_end=float(np.mean([tasks[i][0]["end"]-req[i][0] for i in focus])),
                mean_from_generate_end=float(np.mean([req[i][1]-tasks[i][0]["end"] for i in focus])))
        else:
            summary["boundary"] = {str(i):dict(arrival=req[i][0], makespan=req[i][1]-req[i][0],
                tasks={str(k): t for k,t in sorted(tasks[i].items())}) for i in sorted(focus)}
    # Post-hoc check: would applying F7's packing logic to the candidate,
    # holding the *current* demand estimate fixed, have exposed the change?
    packing = {}
    native = saved_cell(case, row["native"])
    for k in costs:
        preview = allocation(context, layouts[k], now)
        cell = saved_cell(case, k)
        assert cell["hashes"] == native["hashes"]
        assert cell["initial_layout_sha256"] == native["initial_layout_sha256"]
        packing[k] = dict(preview=preview, p99_s=cell["metrics"]["p99_makespan"])
    assert packing[winner]["p99_s"] == min(v["p99_s"] for v in packing.values())
    return packing, dict(case=case, time_s=now, functions=FUNCTIONS[case["app"]], scores=costs,
                layouts=dict(**roles, simple=row["simple"], hindsight=row["hindsight"]),
                histories={name: vals[3] for name,vals in branches.items()})


def main():
    ranks = r.read(r.OUT/"rankings.json")
    assert ranks["script_sha256"] == r.sha(Path(r.__file__))
    assert ranks["horizon_s"] == r.HORIZON == 60.
    assert r.sha(r.FREEZE) == ranks["stage4_freeze_sha256"]
    cases = r.read(r.FREEZE)["cases"]
    rows, packing = {}, {}
    for row, result in zip(ranks["rows"], r.read(r.OUT/"results.json")["rows"], strict=True):
        app = row["case"]["app"]
        if app in FUNCTIONS:
            layouts = next(x["layouts"] for x in cases if x["case"] == row["case"])
            packing[app], rows[app] = analyze(row, result, layouts)
    assert rows.keys() == FUNCTIONS.keys()
    r.write(r.OUT/"diagnosis.json", rows)
    r.write(r.OUT/"packing-preview.json", packing)


if __name__ == "__main__":
    main()
