"""Bounded reduced-feature block-SA surrogate study. All outcomes are exploratory."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import sys
import time
from unittest.mock import patch

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from scipy.stats import spearmanr
import torch
from torch.nn import functional as F
from dfps.block_sa_value import BlockValue, SCHEMA, state_arrays, candidate_arrays, tensors
from testbed.diag import placement_search_probe as search
from testbed.diag import placement_near_boundary as near
from testbed.diag import host1_outcome_labels as old

torch.set_num_threads(1)
OUT = search.OUT / "surrogate-reduced-v1"
SEED = 20261215
K = 12
STEPS = 100
MODEL_SEEDS = (17, 29, 43)
EPOCHS = 60
ARMS = ("graph", "ridge", "analytical", "random", "f7")


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def write(p, data):
    near.atomic_json(p, data)


def rank(*parts):
    return hashlib.sha256(("reduced-v1|" + "|".join(map(str, parts))).encode()).hexdigest()


def read(p):
    return json.loads(Path(p).read_text())


def freeze():
    if (OUT / "freeze.json").exists():
        raise FileExistsError("Study already frozen")
    inventory = {}
    for path in sorted((search.OUT / "training").glob("660.map-reduce*.d*.json")):
        b = read(path)["bank"]
        p = b["provenance"]
        inventory.setdefault(int(p["trace_row"]), []).append({
            "seed": int(p["seed"]), "decision": int(b["decision_number"]), "demand": p["demand"],
            "path": str(path.relative_to(ROOT)), "sha256": digest(path)})
    previous = {s for s, _, _ in search.SELECTION}
    # Each source row belongs to one demand level. Balance all three splits.
    by_demand = {}
    for row, choices in inventory.items():
        by_demand.setdefault(choices[0]["demand"], []).append(row)
    train_rows, val_rows, test_rows = [], [], []
    for demand, quota in (("low", (4, 2, 1)), ("medium", (3, 1, 2)), ("high", (3, 2, 2))):
        order = sorted(by_demand[demand], key=lambda r: (inventory[r][0]["seed"] not in previous, rank("row", r)))
        a, b, c = quota
        train_rows.extend(order[:a])
        remaining = sorted(order[a:], key=lambda r: (inventory[r][0]["seed"] in previous, rank("hold", r)))
        val_rows.extend(remaining[:b])
        test_rows.extend(remaining[b:b+c])
    if len(test_rows) != 5 or any(inventory[r][0]["seed"] in previous for r in test_rows):
        raise ValueError("Insufficient independent source rows for split")
    splits = {}
    for split, rows, n in (("train", train_rows, 2), ("validation", val_rows, 1), ("test", test_rows, 1)):
        splits[split] = []
        for row in rows:
            choices = sorted(inventory[row], key=lambda x: rank("state", row, x["decision"]))[:n]
            splits[split].extend([{**x, "row": row} for x in choices])
    files = [Path(__file__).resolve(), ROOT / "dfps/block_sa_value.py",
             ROOT / "testbed/diag/placement_search_probe.py", ROOT / "testbed/diag/placement_near_boundary.py",
             ROOT / "testbed/diag/host1_outcome_labels.py", ROOT / "dfps/sim.py",
             ROOT / "dfps/o3s.py", ROOT / "testbed/sebs_scenario.py"]
    files += [ROOT / x["path"] for group in splits.values() for x in group]
    write(OUT / "freeze.json", {"schema": SCHEMA, "splits": splits, "seed": SEED, "candidates": K,
        "search_steps": STEPS, "model_seeds": MODEL_SEEDS, "epochs": EPOCHS,
        "features": "running layout, demand via observed rates, functions, queues, hosts, DAG, capacity, candidate; no target layout or outcome",
        "missing": ["recent mover activity", "late-binding redirect history", "queue trajectories", "placement persistence"],
        "label": "absolute log full-run P99; fixed keyed draws",
        "generation": "minimum-change count-matched repair of running layout, then block proposals and true-outcome SA for bank collection",
        "search": "same block proposals, 100 surrogate evaluations, same initial layout and RNG seed; temperature .05 log units, cooling .98, reheat floor .025 after 10 stale; best scored layout",
        "gate": "mean within-state Spearman >= .5; common Graph score favors graph over ridge >=1% on >=4/5 states; replay graph beats F7 >=5% on >=4/5 and ridge >=1% on >=4/5, max F7 regression <=5%",
        "diagnostic": "held-out signed log error vs post-decision recorded mover and redirect rates, row bootstrap; descriptive only",
        "provenance": "previously consumed corpus; row-disjoint exploratory split, no untouched formal test",
        "files": {str(p.relative_to(ROOT)): digest(p) for p in files}})


def verify():
    spec = read(OUT / "freeze.json")
    for p, h in spec["files"].items():
        if digest(ROOT / p) != h:
            raise ValueError(f"Frozen file changed {p}")
    return spec


def load_entry(e):
    d = read(ROOT / e["path"])
    b = d["bank"]
    return b, d["outcomes"][0]


def initial_layout(b, rng):
    # External sizing fixes counts. Repair the running layout with the
    # smallest number of assignment changes, using a seeded tiny tie-break.
    from scipy.optimize import Bounds, LinearConstraint, milp
    target_counts = np.asarray(b["observation"]["target_counts"], dtype=int)
    current = np.asarray(b["current"], dtype=int)
    weights = np.asarray(b["provenance"]["weights"], float)
    cap = np.asarray(b["observation"]["capacity"], float)
    template = np.zeros_like(current)
    template[0] = target_counts
    n, f = current.shape
    m = n*f
    matrix, lo, hi = [], [], []
    def constraint(row, lower, upper):
        matrix.append(row); lo.append(lower); hi.append(upper)
    for j in range(f):
        r = np.zeros(2*m); r[j:m:f] = 1
        constraint(r, target_counts[j], target_counts[j])
    for i in range(n):
        r = np.zeros(2*m); r[i*f:(i+1)*f] = weights
        constraint(r, -np.inf, cap[i])
    for i, v in enumerate(current.ravel()):
        r = np.zeros(2*m); r[i] = 1; r[m+i] = -1
        constraint(r, -np.inf, v)
        r = np.zeros(2*m); r[i] = -1; r[m+i] = -1
        constraint(r, -np.inf, -v)
    objective = np.r_[rng.uniform(0, 1e-5, m), np.ones(m)]
    result = milp(objective, integrality=np.r_[np.ones(m), np.zeros(m)],
                  bounds=Bounds(np.zeros(2*m), np.full(2*m, np.inf)),
                  constraints=LinearConstraint(np.asarray(matrix), lo, hi),
                  options={"presolve": False, "time_limit": 3., "node_limit": 2048})
    if result.status != 0 or result.x is None:
        raise ValueError("Could not repair running layout to external counts")
    raw = result.x[:m].reshape(n, f)
    if np.max(np.abs(raw-np.rint(raw))) > 1e-6:
        raise ValueError("Nonintegral initial layout")
    x = np.rint(raw).astype(int)
    search.validate_candidate(x, template, current, weights, cap)
    return x, template, weights, cap


def replay(e, b, x, idx, capture=True):
    """Replay with optional passive post-decision counters for diagnostics."""
    app, seed, demand, decision = "660.map-reduce", e["seed"], e["demand"], e["decision"]
    make0, init0, make, init, sims, draws = near._track_context(app, seed, demand, b)
    counts = {"moved": 0, "redirects": 0, "late_choices": 0, "intervals": {}}
    start = float(b["observation"]["time"])

    def init_tracked(a, s, level):
        sim, adj = init(a, s, level)
        late = sim._late_bind
        mover = adj.rebalance_step
        def late_logged(r, wf, t, k):
            eligible = [ch for ch in wf.children[t] if len(wf.parents[ch]) == 1]
            before = [int(r.plan[ch]) for ch in eligible]
            result = late(r, wf, t, k)
            if sim.now >= start:
                counts["late_choices"] += len(eligible)
                counts["redirects"] += sum(int(r.plan[ch]) != old for ch, old in zip(eligible, before))
            return result
        def mover_logged(*args, **kwargs):
            result = mover(*args, **kwargs)
            if sim.now >= start and result is not None:
                n = len(result.rnode)
                counts["moved"] += n
                interval = str(int((sim.now - start) // 60))
                counts["intervals"][interval] = counts["intervals"].get(interval, 0) + n
            return result
        if capture:
            sim._late_bind = late_logged
            adj.rebalance_step = mover_logged
        return sim, adj

    previous = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("replay timeout")))
    signal.alarm(2700)
    try:
        with patch.object(old, "make_scenario", make), patch.object(old, "init_sim", init_tracked):
            result = old.simulate_candidate(app, seed, demand, b, {"id": idx, "layout": x.tolist()},
                                            layout_validator=search.validate_candidate)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    if not result["eligible_for_training"] or not sims:
        raise ValueError("Incomplete replay")
    hashes = near._finish_hashes(sims[-1], draws)
    return {"p99_s": float(result["metrics"]["p99_makespan"]), "hashes": hashes,
            "event_hash": result["metrics"]["event_hash"], "activity": counts,
            "wall_s": result["wall_s"]}


def bank_job(e):
    path = OUT / "banks" / f"s{e['seed']}.d{e['decision']}.json"
    if path.exists():
        return str(path)
    b, f7 = load_entry(e)
    rng = np.random.default_rng(SEED + e["seed"] * 31 + e["decision"])
    x, template, weights, cap = initial_layout(b, rng)
    ref = replay(e, b, x, 0)
    chain, score = x, math.log(ref["p99_s"])
    seen = {x.tobytes()}
    records = [{"layout": x.tolist(), **ref}]
    temp = .05
    partial = path.with_suffix(".partial.json")
    if partial.exists():
        saved = read(partial)
        if saved["freeze_sha256"] != digest(OUT / "freeze.json"):
            raise ValueError("Partial bank belongs to another study")
        records = saved["records"]
        chain = np.asarray(saved["chain"], dtype=int)
        score, temp = saved["score"], saved["temperature"]
        rng.bit_generator.state = saved["rng_state"]
        seen = {np.asarray(r["layout"], dtype=int).tobytes() for r in records}
    while len(records) < K:
        x, info, _ = search.proposal(chain, template, weights, cap, rng, seen)
        if x is None:
            raise ValueError("Candidate generation exhausted")
        result = replay(e, b, x, len(records))
        if result["hashes"] != ref["hashes"]:
            raise ValueError("Matched replay hashes differ")
        y = math.log(result["p99_s"])
        if y <= score or rng.random() < np.exp(-(y-score)/temp):
            chain, score = x, y
        temp = max(.01, temp * .85)
        seen.add(x.tobytes())
        records.append({"layout": x.tolist(), "proposal": info, **result})
        write(partial, {"entry": e, "records": records, "freeze_sha256": digest(OUT / "freeze.json"),
                        "chain": chain.tolist(), "score": score, "temperature": temp,
                        "rng_state": rng.bit_generator.state})
    write(path, {"entry": e, "records": records})
    partial.unlink(missing_ok=True)
    return str(path)


def banks(spec, split):
    out = []
    for e in spec["splits"][split]:
        p = OUT / "banks" / f"s{e['seed']}.d{e['decision']}.json"
        data = read(p)
        if len(data["records"]) != K:
            raise ValueError("Incomplete bank")
        b, _ = load_entry(e)
        state = state_arrays(b["observation"])
        layouts = np.asarray([r["layout"] for r in data["records"]], dtype=int)
        y = np.log([r["p99_s"] for r in data["records"]])
        out.append((e, b, state, layouts, y, data["records"]))
    return out


def fit(spec):
    tr, va = banks(spec, "train"), banks(spec, "validation")
    X = np.concatenate([candidate_arrays(s, x)[1] for _, _, s, x, _, _ in tr])
    y = np.concatenate([y for _, _, _, _, y, _ in tr])
    mean, std = X.mean(0), X.std(0)
    std[std < 1e-8] = 1
    z = (X-mean)/std
    intercept = y.mean()
    beta = np.linalg.solve(z.T @ z + 10*np.eye(z.shape[1]), z.T @ (y-intercept))
    write(OUT / "ridge.json", {"mean": mean.tolist(), "std": std.tolist(),
                               "beta": beta.tolist(), "intercept": float(intercept)})
    train = [(tensors(s, x), torch.tensor(y, dtype=torch.float32)) for _, _, s, x, y, _ in tr]
    valid = [(tensors(s, x), torch.tensor(y, dtype=torch.float32)) for _, _, s, x, y, _ in va]
    best_all = None
    histories = []
    for seed in MODEL_SEEDS:
        torch.manual_seed(seed)
        model = BlockValue()
        opt = torch.optim.AdamW(model.parameters(), lr=3e-4, weight_decay=.001)
        schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, EPOCHS)
        best, best_weights, stale, history = float("inf"), None, 0, []
        for epoch in range(EPOCHS):
            model.train()
            for idx in torch.randperm(len(train)).tolist():
                x, y = train[idx]
                pred = model(x)
                diff = y[:, None]-y[None, :]
                mask = diff > .01
                loss = F.smooth_l1_loss(pred, y)
                if mask.any():
                    loss = loss + .1*F.softplus(-(pred[:, None]-pred[None, :])[mask]).mean()
                opt.zero_grad()
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.)
                opt.step()
            schedule.step()
            model.eval()
            with torch.no_grad():
                val = float(np.mean([F.smooth_l1_loss(model(x), y).item() for x, y in valid]))
            history.append(val)
            if val < best:
                best, stale = val, 0
                best_weights = {k: v.detach().clone() for k, v in model.state_dict().items()}
            else:
                stale += 1
            if stale >= 12:
                break
        p = OUT / f"graph-{seed}.pt"
        torch.save(best_weights, p)
        histories.append({"seed": seed, "best_validation_loss": best, "history": history, "sha256": digest(p)})
    write(OUT / "training.json", {"models": histories, "parameters": sum(p.numel() for p in BlockValue().parameters()),
                                  "feature_schema": SCHEMA, "selection": "ensemble of all three validation-selected checkpoints"})


def models():
    ensemble = []
    for seed in MODEL_SEEDS:
        model = BlockValue()
        model.load_state_dict(torch.load(OUT / f"graph-{seed}.pt", weights_only=True))
        ensemble.append(model.eval())
    ridge = read(OUT / "ridge.json")
    def score(state, layouts, arm):
        if arm == "graph":
            x = tensors(state, layouts)
            with torch.no_grad():
                return np.mean([m(x).numpy() for m in ensemble], axis=0)
        _, linear = candidate_arrays(state, layouts)
        if arm == "ridge":
            return ((linear-np.asarray(ridge["mean"]))/np.asarray(ridge["std"])) @ np.asarray(ridge["beta"]) + ridge["intercept"]
        if arm == "analytical":
            # Nominal queue service plus expected HOST-1 transfer time.
            return linear[:, 5] + linear[:, 2] / 120.0
        raise ValueError(arm)
    return score


def select(e, b, state, score, arm):
    rng = np.random.default_rng(SEED + e["seed"]*31 + e["decision"])
    x, template, weights, cap = initial_layout(b, rng)
    if arm == "f7":
        return np.asarray(b["target"], dtype=int), {"iterations": 0}
    value = float(rng.random()) if arm == "random" else float(score(state, [x], arm)[0])
    best, best_value, temp, stale = x.copy(), value, .05, 0
    seen = {x.tobytes()}
    for step in range(STEPS):
        cand, _, _ = search.proposal(x, template, weights, cap, rng, seen)
        if cand is None:
            break
        seen.add(cand.tobytes())
        pred = float(rng.random()) if arm == "random" else float(score(state, [cand], arm)[0])
        if pred <= value or rng.random() < np.exp(-(pred-value)/max(temp, 1e-8)):
            x, value = cand, pred
        if pred < best_value:
            best, best_value, stale = cand.copy(), pred, 0
        else:
            stale += 1
        temp *= .98
        if stale >= 10:
            temp, stale = max(temp, .025), 0
    return best, {"iterations": len(seen)-1, "predicted": best_value}


def diagnose(spec):
    score = models()
    test = banks(spec, "test")
    rows = []
    for e, _, state, x, y, records in test:
        pred = score(state, x, "graph")
        for i, (p, actual, rec) in enumerate(zip(pred, y, records)):
            activity = rec["activity"]
            intervals = max(1., (activity["end_s"] - float(_["observation"]["time"])) / 60.) if isinstance(_, dict) else 1.
            rows.append({"row": e["row"], "error": float(p-actual), "predicted": float(p),
                         "actual": float(actual), "moves_per_interval": activity["moved"] / intervals,
                         "redirect_rate": activity["redirects"] / max(1, activity["late_choices"])})
    def corr(a, b):
        if len(set(a)) < 2 or len(set(b)) < 2:
            return None
        return float(spearmanr(a, b).statistic)
    rng = np.random.default_rng(SEED)
    result = {}
    groups = sorted(set(r["row"] for r in rows))
    for feature in ("moves_per_interval", "redirect_rate"):
        rho = corr([r["error"] for r in rows], [r[feature] for r in rows])
        boot = []
        for _ in range(2000):
            sampled = rng.choice(groups, len(groups), replace=True)
            rr = [r for g in sampled for r in rows if r["row"] == g]
            v = corr([r["error"] for r in rr], [r[feature] for r in rr])
            if v is not None and np.isfinite(v):
                boot.append(v)
        result[feature] = {"rho": rho, "row_bootstrap_95ci": np.percentile(boot, [2.5, 97.5]).tolist() if boot else None}
    within = []
    for e, _, state, x, y, _ in test:
        within.append({"row": e["row"], "rho": corr(score(state, x, "graph").tolist(), y.tolist())})
    pooled = corr([r["predicted"] for r in rows], [r["actual"] for r in rows])
    write(OUT / "heldout-diagnostic.json", {"rows": rows, "correlations": result, "within_state_spearman": within,
          "pooled_spearman": pooled, "log_rmse": float(np.sqrt(np.mean([r["error"]**2 for r in rows]))),
          "mean_within_state_spearman": float(np.mean([r["rho"] or 0 for r in within])),
          "interpretation": "Post-decision correlations are descriptive and cannot establish mediation or distinguish model capacity from missing features."})


def search_test(spec):
    score = models()
    results = []
    for e in spec["splits"]["test"]:
        b, _ = load_entry(e)
        state = state_arrays(b["observation"])
        start = time.perf_counter()
        actions = {a: select(e, b, state, score, a) for a in ARMS}
        layouts = [actions[a][0] for a in ARMS]
        common = score(state, layouts, "graph")
        results.append({"entry": e, "actions": {a: {"layout": actions[a][0].tolist(), **actions[a][1],
                      "graph_predicted_log_p99": float(common[i])} for i, a in enumerate(ARMS)},
                      "wall_s": time.perf_counter()-start})
    write(OUT / "search-test.json", results)


def preliminary_gate():
    diag = read(OUT / "heldout-diagnostic.json")
    search_rows = read(OUT / "search-test.json")
    gains = [1-math.exp(r["actions"]["graph"]["graph_predicted_log_p99"] -
                       r["actions"]["ridge"]["graph_predicted_log_p99"]) for r in search_rows]
    return (diag["mean_within_state_spearman"] >= .5 and
            sum(x >= .01 for x in gains) >= math.ceil(2*len(gains)/3))


def validate_job(job):
    item, arm = job
    e = item["entry"]
    path = OUT / "validation" / f"s{e['seed']}.d{e['decision']}.{arm}.json"
    if path.exists():
        return str(path)
    b, _ = load_entry(e)
    layout = np.asarray(item["actions"][arm]["layout"], dtype=int)
    outcome = replay(e, b, layout, ARMS.index(arm))
    write(path, {"entry": e, "arm": arm, **outcome})
    return str(path)


def parallel(fn, jobs, workers):
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for f in as_completed([pool.submit(fn, j) for j in jobs]):
            print(f.result(), flush=True)


def report(spec):
    diag = read(OUT / "heldout-diagnostic.json")
    search_rows = read(OUT / "search-test.json")
    rows = []
    for item in search_rows:
        e = item["entry"]
        outcomes = {a: read(OUT / "validation" / f"s{e['seed']}.d{e['decision']}.{a}.json") for a in ARMS}
        if len({json.dumps(x["hashes"], sort_keys=True) for x in outcomes.values()}) != 1:
            raise ValueError("Validation matching failed")
        p = {a: x["p99_s"] for a, x in outcomes.items()}
        g = item["actions"]
        pred_gain = 1-math.exp(g["graph"]["graph_predicted_log_p99"]-g["ridge"]["graph_predicted_log_p99"])
        rows.append({"row": e["row"], "seed": e["seed"], "p99_s": p, "predicted_gain_vs_ridge": pred_gain,
                     "gain_vs_f7": 1-p["graph"]/p["f7"], "gain_vs_ridge": 1-p["graph"]/p["ridge"]})
    need = math.ceil(2*len(rows)/3)
    gates = {"spearman": diag["mean_within_state_spearman"] >= .5,
             "predicted": sum(r["predicted_gain_vs_ridge"] >= .01 for r in rows) >= need,
             "replay_f7": sum(r["gain_vs_f7"] >= .05 for r in rows) >= need,
             "replay_ridge": sum(r["gain_vs_ridge"] >= .01 for r in rows) >= need,
             "guard": all(r["gain_vs_f7"] >= -.05 for r in rows)}
    write(OUT / "summary.json", {"rows": rows, "gates": gates, "pass": all(gates.values()),
          "effective_n": len(rows), "correlations": diag["correlations"],
          "interpretation": "Exploratory consumed source rows; predicted gate uses common Graph–Set scale; causal attribution unsupported."})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("freeze", "collect", "fit", "diagnose", "search", "validate", "report"))
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()
    if args.stage == "freeze":
        freeze()
        return
    spec = verify()
    if args.stage == "collect":
        parallel(bank_job, sum(spec["splits"].values(), []), args.workers)
    elif args.stage == "fit":
        fit(spec)
    elif args.stage == "diagnose":
        diagnose(spec)
    elif args.stage == "search":
        search_test(spec)
    elif args.stage == "validate":
        if not preliminary_gate():
            raise SystemExit("Preliminary gates failed; replay validation is held")
        parallel(validate_job, [(r, a) for r in read(OUT / "search-test.json") for a in ARMS], args.workers)
    else:
        if not preliminary_gate():
            write(OUT / "stop.json", {"decision": "stop before replay validation",
                  "reason": "Preliminary accuracy or predicted-search gate failed",
                  "actual_replay_gate": "unassessed"})
        else:
            report(spec)


if __name__ == "__main__":
    main()
