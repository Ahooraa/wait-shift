"""Frozen, count-matched one-decision headroom replays on consumed training rows."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np

from dfps.block_sa_value import candidate_arrays, state_arrays
from testbed.diag import host1_outcome_labels as old
from testbed.diag.independent_placement import neighbors, reconcile
from testbed.diag.independent_placement_pilot import ROOT, SOURCE
from testbed.diag.placement_near_boundary import _finish_hashes, _track_context

OUT = ROOT / "output/data-analysis/congestion-placement-headroom"
SPLIT = ROOT / "output/data-analysis/outcome-supervised-layout-v2/split-manifest.json"
APPS = ("660.map-reduce", "650.vid", "690.ml", "680.excamera")
ARMS = ("native", "anchor", "simple", "locality", "pressure", "balanced")
EXTRA = ("anchor", "locality", "pressure", "balanced")


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cases():
    windows = {int(w["seed"]): w for w in read(SPLIT)["windows"] if w["split"] == "training"}
    result = []
    for app in APPS:
        candidates = []
        for path in sorted(SOURCE.glob(f"{app}.s*.d*.json")):
            bank = read(path)["bank"]
            p = bank["provenance"]
            seed, decision = int(p["seed"]), int(bank["decision_number"])
            if seed not in windows or decision <= 1:
                continue
            w = windows[seed]
            require(int(p["trace_row"]) == int(w["trace_row"]), "Row mismatch")
            queue = int(np.asarray(bank["observation"]["queues"]).sum())
            candidates.append((queue > 0, seed, decision, queue, w))
        used = set()
        for congested, quota in ((True, 3), (False, 2)):
            selected = 0
            for flag, seed, decision, queue, w in sorted(candidates, key=lambda x: (x[1], x[2])):
                if flag != congested or int(w["trace_row"]) in used:
                    continue
                used.add(int(w["trace_row"]))
                result.append(dict(app=app, seed=seed, demand=w["demand"],
                    trace_row=int(w["trace_row"]), trace_offset_min=int(w["trace_offset_min"]),
                    decision=decision, queue=queue, congested=congested))
                selected += 1
                if selected == quota:
                    break
            require(selected == quota, f"Insufficient states {app} {congested}")
    return result


def bank_path(case):
    return SOURCE / f"{case['app']}.s{case['seed']}.d{case['decision']}.json"


def bank_only(case):
    # Existing F7 outcomes are stored in the same file. Candidate generation
    # receives only the frozen bank's observation and count vector.
    bank = read(bank_path(case))["bank"]
    prov = bank["provenance"]
    require((prov["app"], int(prov["seed"]), prov["demand"], prov["split"],
             int(prov["trace_row"]), int(prov["trace_offset_min"])) ==
            (case["app"], case["seed"], case["demand"], "training",
             case["trace_row"], case["trace_offset_min"]), "Bank provenance mismatch")
    require(bank["decision_number"] == case["decision"], "Decision mismatch")
    return bank


def selections(bank):
    fields = ("current_layout", "node_to_machine", "capacity", "functions",
              "queues", "workflows", "network")
    obs = {k: bank["observation"][k] for k in fields}
    state = state_arrays(obs)
    current, _, cap, functions = state[:4]
    weights = functions[:, 2]
    # F7 supplies only the replica counts. Its target node assignments never
    # enter the independent generator or any of the four selection scores.
    counts = np.asarray(bank["target"], dtype=int).sum(axis=0)
    anchor = reconcile(current, counts, weights, cap)
    require(np.array_equal(anchor.sum(axis=0), counts),
            "Could not reconcile exact F7 count vector")
    layouts = neighbors(anchor, weights, cap)
    require((layouts >= 0).all() and (layouts @ weights <= cap + 1e-8).all() and
            np.all(layouts.sum(axis=1) == counts), "Candidate feasibility failed")
    _, linear = candidate_arrays(state, layouts)
    locality, pressure = linear[:, 2], linear[:, 5]
    simple = pressure + locality / 120.
    balanced = (pressure / max(np.abs(pressure).max(), 1e-9) +
                locality / max(np.abs(locality).max(), 1e-9))
    indices = {"anchor": 0, "simple": int(simple.argmin())}
    used = {0, indices["simple"]}
    for name, scores in (("locality", locality), ("pressure", pressure),
                         ("balanced", balanced)):
        order = np.argsort(scores, kind="stable")
        choice = next((int(i) for i in order if int(i) not in used), None)
        require(choice is not None, "Insufficient distinct feasible layouts")
        indices[name] = choice
        used.add(choice)
    return layouts, indices, counts


def preflight():
    result = []
    for case in cases():
        bank = bank_only(case)
        layouts, indices, counts = selections(bank)
        result.append(dict(**case, bank_size=len(layouts), distinct_picks=len(set(indices.values())),
                           counts=counts.tolist(), picks=indices))
    write(OUT / "preflight.json", result)
    print("Preflight passed", len(result), "states,", sum(x["distinct_picks"] for x in result),
          "independent selections")


def register():
    require(not (OUT / "freeze.json").exists(), "Study already frozen")
    previous = read(ROOT / "output/data-analysis/graph-set-relative-regret-v1/freeze.json")
    frozen = [OUT / "protocol.md", Path(__file__).resolve(),
              ROOT / "testbed/diag/independent_placement.py",
              ROOT / "dfps/block_sa_value.py", ROOT / "dfps/o3s.py", ROOT / "dfps/sim.py",
              ROOT / "testbed/diag/host1_outcome_labels.py",
              ROOT / "testbed/diag/placement_near_boundary.py",
              ROOT / "testbed/sebs_scenario.py", SPLIT]
    selection = cases()
    for case in selection:
        path = bank_path(case)
        rel = str(path.relative_to(ROOT))
        require(previous["artifacts"].get(rel) == sha(path), "Archived bank changed " + rel)
        frozen.append(path)
    write(OUT / "freeze.json", dict(cases=selection,
          files={str(path.relative_to(ROOT)): sha(path) for path in frozen}))
    print("Frozen", len(selection), "states")


def verify():
    specification = read(OUT / "freeze.json")
    require(specification["cases"] == cases(), "Case selection changed")
    for name, value in specification["files"].items():
        require(sha(ROOT / name) == value, "Frozen input changed " + name)
    return specification


def cell(case, arm):
    import torch
    torch.set_num_threads(1)
    app, seed, demand = case["app"], case["seed"], case["demand"]
    dest = OUT / f"{app}.s{seed}.d{case['decision']}.{arm}.json"
    if dest.exists():
        require(read(dest)["freeze"] == sha(OUT / "freeze.json"), "Stale result")
        return
    bank = bank_only(case)
    layouts, indices, counts = selections(bank)
    selected_index = None if arm == "native" else indices[arm]
    selected = (np.asarray(bank["target"], dtype=int) if arm == "native"
                else layouts[selected_index])
    _, _, make, init, sims, draws = _track_context(app, seed, demand, bank)
    applied = []

    def tracked_init(a, s, level):
        sim, adj = init(a, s, level)
        decide = adj.decide
        def log_decide(state):
            changed = decide(state)
            applied.append(dict(time=float(state.now), layout=state.cnt.T.tolist(),
                                counts=state.cnt.sum(axis=1).tolist()))
            return changed
        adj.decide = log_decide
        return sim, adj

    def validate(x, target, cur, weights, capacity):
        require((x >= 0).all() and np.array_equal(x.sum(axis=0), counts) and
                (x.sum(axis=0) >= 1).all() and (x @ weights <= capacity + 1e-9).all(),
                "Invalid count-matched layout")

    started, cpu_started = time.perf_counter(), time.process_time()
    with patch.object(old, "make_scenario", make), patch.object(old, "init_sim", tracked_init):
        outcome = old.simulate_candidate(app, seed, demand, bank,
                    dict(id=0, layout=selected.tolist()), layout_validator=validate)
    require(outcome["eligible_for_training"] and sims, "Incomplete replay")
    index = case["decision"] - 1
    require(len(applied) > index, "Missing selected decision")
    applied = [applied[index]]
    require(applied[0]["layout"] == selected.tolist(), "Applied layout differs from selection")
    require(applied[0]["counts"] == counts.tolist(), "Applied count vector differs")
    hashes = _finish_hashes(sims[-1], draws)
    outcome.pop("request_makespans_s", None)
    write(dest, dict(case=case, arm=arm, freeze=sha(OUT / "freeze.json"),
                     index=selected_index, bank_size=len(layouts), counts=counts.tolist(),
                     layout_sha256=sha256(selected.tobytes()).hexdigest(),
                     metrics=outcome["metrics"], resources=outcome["resources"],
                     hashes=hashes, cpu_s=time.process_time() - cpu_started,
                     wall_s=time.perf_counter() - started))


def run(workers):
    specification = verify()
    jobs = [(case, arm) for case in specification["cases"] for arm in ARMS]
    started = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(cell, case, arm): (case, arm) for case, arm in jobs}
        for future in as_completed(futures):
            future.result()
            case, arm = futures[future]
            print(case["app"], case["seed"], arm, "complete", flush=True)
    write(OUT / "execution.json", dict(cells=len(jobs), wall_s=time.perf_counter()-started))


def report():
    specification = verify()
    rows = []
    for case in specification["cases"]:
        app, seed = case["app"], case["seed"]
        results = {arm: read(OUT / f"{app}.s{seed}.d{case['decision']}.{arm}.json") for arm in ARMS}
        archived = read(bank_path(case))["outcomes"][0]
        native = results["native"]
        require(native["metrics"]["event_hash"] == archived["metrics"]["event_hash"] and
                native["metrics"]["p99_makespan"] == archived["metrics"]["p99_makespan"] and
                native["metrics"]["n_completed"] == archived["metrics"]["n_completed"],
                "F7 archive parity failed")
        require(all(r["hashes"] == native["hashes"] for r in results.values()),
                "Matched arrival, cohort or draw hashes failed")
        require(all(r["counts"] == native["counts"] and
                    r["metrics"]["n_completed"] == native["metrics"]["n_completed"] and
                    r["metrics"]["n_unfinished"] == 0 for r in results.values()),
                "Applied counts or completed cohorts differ")
        f7, simple = (results[name]["metrics"]["p99_makespan"]
                      for name in ("native", "simple"))
        different = {name: r for name, r in results.items()
                     if name in EXTRA and r["layout_sha256"] != results["simple"]["layout_sha256"]}
        best = min(different, key=lambda name: different[name]["metrics"]["p99_makespan"]) if different else None
        best_p99 = different[best]["metrics"]["p99_makespan"] if best else None
        qualifies = bool(best is not None and best_p99 <= .98 * min(f7, simple))
        rows.append(dict(**case, bank_size=native["bank_size"],
             distinct_independent_layouts=len({r["layout_sha256"] for name,r in results.items() if name != "native"}),
             p99_s={name: r["metrics"]["p99_makespan"] for name,r in results.items()},
             moves={name: r["metrics"]["n_moved"] for name,r in results.items()},
             cross_host_mb_per_completion={name: r["resources"]["cross_host_mb"] /
                    r["metrics"]["n_completed"] for name,r in results.items()},
             best_extra=best, best_extra_delta_vs_f7_pct=None if best is None else 100*(best_p99/f7-1),
             best_extra_delta_vs_simple_pct=None if best is None else 100*(best_p99/simple-1),
             qualifies=qualifies,
             harms_vs_f7=[name for name,r in results.items() if name != "native" and
                          r["metrics"]["p99_makespan"] >= 1.02*f7]))
    summary = {}
    for app in APPS:
        subset = [r for r in rows if r["app"] == app]
        wins = [r for r in subset if r["qualifies"] and r["congested"]]
        summary[app] = dict(qualifying_rows=len(wins),
                            demand_levels=sorted({r["demand"] for r in wins}),
                            qualifies=bool(len(wins) >= 2))
    decision = "advance_to_training_design" if any(v["qualifies"] for v in summary.values()) else "stop_candidate_family"
    output = dict(rows=rows, summary=summary, decision=decision,
                  execution=read(OUT / "execution.json"),
                  total_cpu_s=sum(read(OUT / f"{r['app']}.s{r['seed']}.{arm}.json")["cpu_s"]
                                  for r in rows for arm in ARMS))
    write(OUT / "report.json", output)
    print("Decision", decision, "qualified", {app: v["qualifying_rows"] for app,v in summary.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("preflight", "register", "run", "report"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    {"preflight": preflight, "register": register,
     "run": lambda: run(args.workers), "report": report}[args.stage]()
