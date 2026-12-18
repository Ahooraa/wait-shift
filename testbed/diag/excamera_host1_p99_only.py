"""P99-only ExCamera HOST-1 layout pilot (fresh train/validation split).

Run the training outcomes, freeze a feature-only P99 scorer, freeze validation
choices, and only then run validation outcomes. Candidate banks reuse the
verified F7 replay machinery but shortlist alternatives with latency-only
features; cross-host MB is never used for scoring.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.sim import BUSY, COLD
from testbed.diag import excamera_host1_relayout as base
from testbed.diag import host1_outcome_labels as collector

APP = "680.excamera"
LEVEL = "medium"
OUT = ROOT / "results/host-network/excamera-p99-only-v1"
RESERVATION = OUT / "trace-reservation.json"
TRAIN_SEEDS = (10006, 10014, 10019, 10009, 10004, 10005, 10016, 10010)
VALIDATION_SEEDS = (10013, 10017, 10001, 10012, 10015, 10018,
                    10002, 10011, 10007, 10008, 10003, 10000)
SEEDS = TRAIN_SEEDS + VALIDATION_SEEDS
N_BINS = 18
MAX_CANDIDATES = 3
RIDGE_ALPHA = 1.0
P99_GATE = 0.01
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 20261202
FEATURES = ("critical_path_latency_proxy_s", "max_projected_queue_wait_s",
            "critical_path_host1_transfer_s", "replica_edits")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_reservation():
    data = json.loads(RESERVATION.read_text())
    actual = [x for x in data["segments"] if x["split"] == "train"]
    valid = [x for x in data["segments"] if x["split"] == "validation"]
    if tuple(x["seed"] for x in actual) != TRAIN_SEEDS:
        raise ValueError("registered training split differs from reservation")
    if tuple(x["seed"] for x in valid) != VALIDATION_SEEDS:
        raise ValueError("registered validation split differs from reservation")
    return data


def _matrix(value):
    x = np.asarray(value, dtype=int)
    if x.ndim != 2 or (x < 0).any():
        raise ValueError("invalid replica layout")
    return x


def _latency_features(observation, layout, target):
    """Past-only latency proxy; no state-MB totals or future draws are read."""
    x, target = _matrix(layout), _matrix(target)
    hosts = np.asarray(observation["node_to_machine"], dtype=int)
    groups = sorted(set(hosts.tolist()))
    host_nodes = {h: np.flatnonzero(hosts == h).tolist() for h in groups}
    host_fn_nodes = {h: {f: [n for n in host_nodes[h] if x[n, f] > 0]
                         for f in range(x.shape[1])} for h in groups}
    host_counts = np.asarray([[sum(x[n, f] for n in host_nodes[h])
                               for f in range(x.shape[1])] for h in groups], dtype=float)
    net = observation["network"]
    hops = np.asarray(net["hops"], dtype=float)
    bw = float(net["bandwidth_mb_s"])
    epd = float(net["propagation_s"])
    functions = observation["functions"]
    fn_rate = np.asarray([float(f[3]) for f in functions])
    n_fn = x.shape[1]

    # Work visible at decision time, plus a fluid 60-second continuation from
    # the past-only function-rate estimate. Busy/cold remainders in the saved
    # observation were sanitized to nominal values by the registered collector.
    backlog = np.zeros_like(host_counts)
    for node, qrow in enumerate(observation["queues"]):
        hidx = groups.index(int(hosts[node]))
        for f, qcount in enumerate(qrow):
            backlog[hidx, f] += float(qcount) * float(functions[f][0])
    for node, tokens in enumerate(observation["containers"]):
        hidx = groups.index(int(hosts[node]))
        for token in tokens:
            f, state, remaining = int(token[0]), int(token[1]), float(token[2])
            if state in (BUSY, COLD):
                backlog[hidx, f] += max(0.0, remaining)

    waits = np.zeros_like(host_counts)
    for hidx, h in enumerate(groups):
        for f in range(n_fn):
            replicas = host_counts[hidx, f]
            total = float(host_counts[:, f].sum())
            if total <= 0:
                waits[hidx, f] = 1e6
                continue
            inflow_work = fn_rate[f] * 60.0 * float(functions[f][0])
            share = replicas / total
            work = backlog[hidx, f] + inflow_work * share
            waits[hidx, f] = work / replicas if replicas > 0 else (1e6 if work > 0 else 0.0)
    max_wait = float(waits.max(initial=0.0))
    function_waits = [float(max((waits[groups.index(h), f] for h in groups
                                 if host_counts[groups.index(h), f] > 0), default=0.0))
                      for f in range(n_fn)]

    def transfer(src_h, src_f, dst_h, dst_f, size_mb):
        srcs, dsts = host_fn_nodes[src_h][src_f], host_fn_nodes[dst_h][dst_f]
        if not srcs or not dsts:
            return 1e6
        return min(float(hops[i, j]) * (epd + float(size_mb) / bw)
                   for i in srcs for j in dsts)

    max_workflow_finish, critical_transfer = 0.0, 0.0
    for wf in observation["workflows"]:
        fids = [int(f) for f in wf["functions"]]
        edges = [(int(u), int(v), float(size)) for u, v, size in wf["edges"]]
        parents = {t: [] for t in range(len(fids))}
        children = {t: [] for t in range(len(fids))}
        for u, v, size in edges:
            parents[v].append((u, size))
            children[u].append(v)
        indegree = [len(parents[t]) for t in range(len(fids))]
        ready = [t for t, d in enumerate(indegree) if d == 0]
        order = []
        while ready:
            t = ready.pop(0)
            order.append(t)
            for v in children[t]:
                indegree[v] -= 1
                if indegree[v] == 0:
                    ready.append(v)
        if len(order) != len(fids):
            raise ValueError("workflow DAG is not acyclic")
        finish, transfer_path = {}, {}
        input_mb = float(wf.get("input_mb", 0.0))
        for task in order:
            f = fids[task]
            eligible_hosts = [h for h in groups if host_counts[groups.index(h), f] > 0]
            if not eligible_hosts:
                scalars = [1e6, max_wait, *function_waits, 1e6,
                           float(np.abs(x-target).sum()//2)]
                return np.asarray(scalars + (x-target).astype(float).ravel().tolist())
            finish[task], transfer_path[task] = {}, {}
            for h in eligible_hosts:
                if parents[task]:
                    arrivals = []
                    for parent, size in parents[task]:
                        pf = fids[parent]
                        options = [(finish[parent][ph] + transfer(ph, pf, h, f, size),
                                    ph, transfer_path[parent][ph] + transfer(ph, pf, h, f, size))
                                   for ph in finish[parent]]
                        arrivals.append(min(options, key=lambda a: (a[0], a[1])))
                    latest = max(arrivals, key=lambda a: (a[0], a[1]))
                    ready_t, path_t = float(latest[0]), float(latest[2])
                else:
                    nodes = host_fn_nodes[h][f]
                    origins = range(len(hosts))
                    input_t = (sum(min(float(hops[o, n]) * (epd + input_mb / bw) for n in nodes)
                                   for o in origins) / max(1, len(hosts)))
                    ready_t, path_t = float(input_t), float(input_t)
                hidx = groups.index(h)
                finish[task][h] = ready_t + waits[hidx, f] + float(functions[f][0])
                transfer_path[task][h] = path_t
        terminals = [t for t in range(len(fids)) if not children[t]]
        terminal_options = [(min(finish[t].items(), key=lambda z: (z[1], z[0]))[1],
                             transfer_path[t][min(finish[t], key=lambda h: (finish[t][h], h))])
                            for t in terminals]
        if terminal_options:
            slowest = max(terminal_options, key=lambda z: z[0])
            max_workflow_finish = max(max_workflow_finish, float(slowest[0]))
            if slowest[0] >= max_workflow_finish - 1e-12:
                critical_transfer = float(slowest[1])

    edits = float(np.abs(x - target).sum() // 2)
    scalars = [max_workflow_finish, max_wait, *function_waits, critical_transfer, edits]
    return np.asarray(scalars + (x-target).astype(float).ravel().tolist(), dtype=float)


def _candidate_bank_p99(sim, current, target, wf_rate, fn_rate, decision_number):
    started = time.perf_counter()
    current, target = _matrix(current), _matrix(target)
    observation = collector.observed_state(sim, current, target, wf_rate, fn_rate)
    base_feature = _latency_features(observation, target, target)
    neighbors = base._neighborhood(target, current, sim.sc.fw, sim.sc.ecc)
    alternatives, seen = [], {tuple(target.ravel())}
    for layout, operation in neighbors:
        layout = _matrix(layout)
        key = tuple(layout.ravel())
        if key in seen:
            continue
        if not base._within_expanded_budget(layout, target, current, sim.sc.fw, sim.sc.ecc):
            raise ValueError("latency candidate violates registered counts/capacity/edit budget")
        seen.add(key)
        alternatives.append((layout, operation,
                             _latency_features(observation, layout, target)))
    alternatives.sort(key=lambda row: (float(row[2][0]), tuple(row[0].ravel())))
    candidates = [{"id": 0, "source": "f7-proposal", "layout": target.tolist(),
                   "features": base_feature.tolist(), "operation": "keep"}]
    for rank, (layout, operation, features) in enumerate(alternatives[:MAX_CANDIDATES], 1):
        candidates.append({"id": rank, "source": f"latency-proxy-rank-{rank}",
                           "layout": layout.tolist(), "features": features.tolist(),
                           "operation": operation})
    n_nodes, n_functions = target.shape
    feature_names = ["critical_path_latency_proxy_s", "max_projected_queue_wait_s"]
    feature_names += [f"projected_queue_wait_function_{f}_s" for f in range(n_functions)]
    feature_names += ["critical_path_host1_transfer_s", "replica_edits"]
    feature_names += [f"delta_node_{n}_function_{f}" for n in range(n_nodes) for f in range(n_functions)]
    if len(feature_names) != len(base_feature):
        raise ValueError("latency feature names do not match feature vector")
    return {"observation": observation, "current": current.tolist(), "target": target.tolist(),
            "decision_number": int(decision_number), "decision_time": float(sim.now),
            "decision_hash": sim._hash.hexdigest(), "candidates": candidates,
            "candidate_generation": {"feasible_neighborhood": len(neighbors),
                                     "distinct_candidates": len(candidates) - 1,
                                     "max_alternatives": MAX_CANDIDATES,
                                     "generator": "latency-only projected critical-path proxy",
                                     "generation_s": time.perf_counter() - started,
                                     "feature_names": feature_names}}


def _configure():
    reservation = _read_reservation()
    if getattr(base, "_p99_only_configured", False):
        return reservation
    seed_meta = {int(x["seed"]): (int(x["trace_row"]), int(x["trace_offset_min"]))
                 for x in reservation["segments"]}
    base.APP, base.LEVEL = APP, LEVEL
    base.OUT = OUT
    base.TRAIN_SEEDS, base.VALIDATION_SEEDS = TRAIN_SEEDS, VALIDATION_SEEDS
    base.SEEDS, base.SEED_META, base.N_BINS = SEEDS, seed_meta, N_BINS
    base.MAX_CANDIDATES, base.RIDGE_ALPHA = MAX_CANDIDATES, RIDGE_ALPHA
    base.P99_GATE, base.FEATURES = P99_GATE, FEATURES
    base.SCRIPT = Path(__file__)
    base._candidate_bank = _candidate_bank_p99
    # Capture wrapper records the helper-code fingerprint used by the frozen run.
    capture = base.capture_bank
    def capture_with_dependencies(seed):
        data = capture(seed)
        data["provenance"]["collector_sha256"] = _sha(ROOT / "testbed/diag/host1_outcome_labels.py")
        data["provenance"]["candidate_generator"] = "p99-only-latency-v1"
        return data
    base.capture_bank = capture_with_dependencies
    base._p99_only_configured = True
    return reservation


def _status_complete(split):
    path = OUT / f"{split}-status.json"
    if not path.exists():
        return False
    data = json.loads(path.read_text())
    expected = TRAIN_SEEDS if split == "train" else VALIDATION_SEEDS
    return data.get("errors") == [] and data.get("expected") == len(expected)


def train(workers):
    _configure()
    if _status_complete("train"):
        print("training split already complete; preserving saved outcomes")
        return
    base._collect_seeds(TRAIN_SEEDS, "train", workers, OUT)


def freeze_scorer():
    _configure()
    if not _status_complete("train"):
        raise RuntimeError("finish all training outcomes before freezing the scorer")
    rows, source_hashes, feature_names = [], {}, None
    for seed in TRAIN_SEEDS:
        path = base._seed_path(seed, "train", OUT)
        data = json.loads(path.read_text())
        names = data["candidate_generation"]["feature_names"]
        if feature_names is None:
            feature_names = names
        elif names != feature_names:
            raise ValueError("training feature schemas differ")
        if data["provenance"].get("collector_sha256") != _sha(ROOT / "testbed/diag/host1_outcome_labels.py"):
            raise ValueError("training collector changed after outcomes")
        baseline = data["outcomes"]["0"]
        if not baseline.get("eligible") or not baseline.get("control_parity", {}).get("passed"):
            raise ValueError(f"training seed {seed} lacks complete F7 parity control")
        source_hashes[path.name] = _sha(path)
        bfeat = np.asarray(data["candidates"][0]["features"], dtype=float)
        bp99 = float(baseline["metrics"]["p99_makespan"])
        for candidate in data["candidates"][1:]:
            outcome = data["outcomes"].get(str(candidate["id"]))
            if not outcome or not outcome.get("eligible"):
                continue
            feat = np.asarray(candidate["features"], dtype=float)
            cp99 = float(outcome["metrics"]["p99_makespan"])
            rows.append((feat - bfeat, bp99 - cp99))
    if len(rows) < len(TRAIN_SEEDS):
        raise RuntimeError(f"too few complete P99 candidate labels: {len(rows)}")
    x = np.stack([r[0] for r in rows])
    y = np.asarray([r[1] for r in rows], dtype=float)
    scale = np.std(x, axis=0)
    scale[scale < 1e-9] = 1.0
    z = x / scale[None, :]
    coef = np.linalg.solve(z.T @ z + RIDGE_ALPHA * np.eye(z.shape[1]), z.T @ y)
    model = {"protocol": "excamera-host1-p99-only-v1", "model": "feature-only ridge",
             "features": feature_names, "target": "absolute P99 reduction in seconds vs matched F7",
             "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALIDATION_SEEDS),
             "ridge_alpha": RIDGE_ALPHA, "feature_scale": scale.tolist(),
             "coefficients": coef.tolist(), "choice_rule": "argmax predicted P99 reduction; candidate 0 has score zero; ties by lower candidate id",
             "training_pairs": len(rows), "training_file_sha256": source_hashes,
             "scorer_sha256": _sha(Path(__file__)),
             "collector_sha256": _sha(ROOT / "testbed/diag/host1_outcome_labels.py"),
             "old_validation_906_909_used": False}
    path = OUT / "feature-scorer-frozen.json"
    if path.exists():
        raise FileExistsError("frozen scorer already exists; refusing to overwrite it")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model, indent=2, allow_nan=False) + "\n")
    (OUT / "feature-scorer-frozen.sha256").write_text(_sha(path) + "\n")
    print(f"FROZEN P99 scorer: {len(rows)} training labels; sha256={_sha(path)}")
    return model


def _predict(model, candidates):
    scale = np.asarray(model["feature_scale"], dtype=float)
    coef = np.asarray(model["coefficients"], dtype=float)
    base_feat = np.asarray(candidates[0]["features"], dtype=float)
    scores = {0: 0.0}
    for c in candidates[1:]:
        delta = (np.asarray(c["features"], dtype=float) - base_feat) / scale
        scores[int(c["id"])] = float(delta @ coef)
    selected = max(scores, key=lambda cid: (scores[cid], -cid))
    return int(selected), scores


def freeze_validation_choices(model):
    input_dir = OUT / "validation-inputs"
    input_dir.mkdir(parents=True, exist_ok=True)
    banks, choices = {}, {}
    for seed in VALIDATION_SEEDS:
        path = input_dir / f"{APP}.s{seed}.json"
        if path.exists():
            bank = json.loads(path.read_text())
        else:
            bank = base.capture_bank(seed)
            base._write_json(path, bank)
        if bank["provenance"].get("split") != "validation":
            raise ValueError("reserved validation split mismatch")
        selected, scores = _predict(model, bank["candidates"])
        banks[seed] = bank
        choices[str(seed)] = {"selected_candidate_id": selected,
                              "predicted_delta_p99_s": scores,
                              "bank_sha256": _sha(path)}
    frozen = {"protocol": "excamera-host1-p99-only-v1",
              "scorer_sha256": _sha(OUT / "feature-scorer-frozen.json"),
              "seeds": choices, "validation_choices_frozen_before_outcomes": True}
    path = OUT / "validation-selection-frozen.json"
    if path.exists():
        if json.loads(path.read_text()) != frozen:
            raise ValueError("validation choices already frozen differently")
    else:
        base._write_json(path, frozen)
    return banks


def _validate_frozen(model):
    if model.get("scorer_sha256") != _sha(Path(__file__)):
        raise ValueError("scorer code changed after freeze")
    if model.get("collector_sha256") != _sha(ROOT / "testbed/diag/host1_outcome_labels.py"):
        raise ValueError("simulator collector changed after scorer freeze")
    if model.get("train_seeds") != list(TRAIN_SEEDS) or model.get("old_validation_906_909_used"):
        raise ValueError("frozen scorer provenance mismatch")


def evaluate(workers):
    _configure()
    model_path = OUT / "feature-scorer-frozen.json"
    if not model_path.exists():
        raise FileNotFoundError("freeze the training scorer first")
    model = json.loads(model_path.read_text())
    _validate_frozen(model)
    frozen_path = OUT / "validation-selection-frozen.json"
    if frozen_path.exists() and _status_complete("validation"):
        raise FileExistsError("validation outcomes already complete; refusing a second evaluation")
    freeze_validation_choices(model)
    base._collect_seeds(VALIDATION_SEEDS, "validation", workers, OUT)
    return report()


def _pooled_p99(arrays):
    if not arrays or any(a is None or len(a) == 0 for a in arrays):
        return None
    return float(np.percentile(np.concatenate(arrays), 99))


def report():
    selection = json.loads((OUT / "validation-selection-frozen.json").read_text())["seeds"]
    rows, base_arrays, selected_arrays, oracle_arrays = [], [], [], []
    opportunities = misses = selected_per_seed_wins = 0
    all_complete = True
    for seed in VALIDATION_SEEDS:
        data = json.loads(base._seed_path(seed, "validation", OUT).read_text())
        outcomes = data["outcomes"]
        b = outcomes["0"]
        bid = int(selection[str(seed)]["selected_candidate_id"])
        chosen = outcomes[str(bid)]
        complete_bank = [c for c in data["candidates"]
                         if outcomes[str(c["id"])].get("eligible")]
        if not b.get("eligible") or not chosen.get("eligible"):
            all_complete = False
        base_p99 = float(b["metrics"]["p99_makespan"])
        qualifying = [c for c in complete_bank if int(c["id"]) != 0 and
                      float(outcomes[str(c["id"])]["metrics"]["p99_makespan"]) <= base_p99 * (1.0-P99_GATE)]
        opportunity = bool(qualifying)
        opportunities += int(opportunity)
        selected_p99 = float(chosen["metrics"]["p99_makespan"])
        selected_win = selected_p99 <= base_p99 * (1.0-P99_GATE)
        selected_per_seed_wins += int(selected_win)
        misses += int(opportunity and not selected_win)
        best = min(complete_bank, key=lambda c: (float(outcomes[str(c["id"])]["metrics"]["p99_makespan"]), int(c["id"])))
        oracle = outcomes[str(best["id"])]
        arr_b = b.get("request_makespans_s", [])
        arr_s = chosen.get("request_makespans_s", [])
        arr_o = oracle.get("request_makespans_s", [])
        if len(arr_b) != int(b["metrics"]["n_completed"]) or len(arr_s) != int(chosen["metrics"]["n_completed"]):
            raise ValueError("request-level makespan capture does not match completion counts")
        base_arrays.append(np.asarray(arr_b, dtype=float))
        selected_arrays.append(np.asarray(arr_s, dtype=float))
        oracle_arrays.append(np.asarray(arr_o, dtype=float))
        n = max(1, int(b["metrics"]["n_completed"]))
        ns = max(1, int(chosen["metrics"]["n_completed"]))
        resources_b, resources_s = b["resources"], chosen["resources"]
        rows.append({"seed": seed, "status": "complete" if b.get("eligible") and chosen.get("eligible") else "censored",
                     "selected_candidate_id": bid,
                     "f7_p99_s": base_p99, "selected_p99_s": selected_p99,
                     "selected_delta_p99_s": selected_p99-base_p99,
                     "selected_reduction_pct": (base_p99-selected_p99)/base_p99,
                     "best_bank_p99_s": float(best and oracle["metrics"]["p99_makespan"]),
                     "has_1pct_bank_opportunity": opportunity,
                     "n_arrived": b["metrics"]["n_arrived"], "n_completed": b["metrics"]["n_completed"],
                     "n_unfinished": b["metrics"]["n_unfinished"],
                     "f7_mean_s": b["metrics"]["avg_makespan"], "selected_mean_s": chosen["metrics"]["avg_makespan"],
                     "f7_p50_s": b["metrics"]["p50_makespan"], "selected_p50_s": chosen["metrics"]["p50_makespan"],
                     "f7_cross_host_mb_per_workflow": float(resources_b["cross_host_mb"])/n,
                     "selected_cross_host_mb_per_workflow": float(resources_s["cross_host_mb"])/ns,
                     "f7_same_host_mb_per_workflow": float(resources_b["same_host_mb"])/n,
                     "selected_same_host_mb_per_workflow": float(resources_s["same_host_mb"])/ns,
                     "f7_relocated_mb_per_workflow": float(resources_b["relocated_mb"])/n,
                     "selected_relocated_mb_per_workflow": float(resources_s["relocated_mb"])/ns,
                     "candidate_count": len(data["candidates"])})

    p99_f7 = _pooled_p99(base_arrays)
    p99_selected = _pooled_p99(selected_arrays)
    p99_oracle = _pooled_p99(oracle_arrays)
    reduction = None if p99_f7 is None or p99_selected is None else (p99_f7-p99_selected)/p99_f7
    ci = None
    if all_complete and len(base_arrays) == len(VALIDATION_SEEDS):
        rng = np.random.default_rng(BOOTSTRAP_SEED)
        samples = np.empty(BOOTSTRAP_REPS, dtype=float)
        n = len(base_arrays)
        for bidx in range(BOOTSTRAP_REPS):
            ix = rng.integers(0,n,n)
            pb = _pooled_p99([base_arrays[int(i)] for i in ix])
            ps = _pooled_p99([selected_arrays[int(i)] for i in ix])
            samples[bidx] = (pb-ps)/pb
        ci = [float(x) for x in np.percentile(samples,[2.5,97.5])]
    scorer_gate = bool(all_complete and reduction is not None and reduction >= P99_GATE and ci and ci[0] > 0)
    advance = bool(opportunities >= 8 and scorer_gate and misses >= 3)
    if not all_complete:
        decision = "inconclusive_censored_validation_runs"
    elif advance:
        decision = "advance_to_newly_preregistered_graph_set_study"
    elif opportunities < 8:
        decision = "stop_candidate_neighborhood_no_repeatable_p99_headroom"
    elif not scorer_gate:
        decision = "stop_feature_scorer_did_not_improve_validation_p99"
    else:
        decision = "retain_feature_scorer_no_transformer_selection_gap"
    summary = {"protocol":"excamera-host1-p99-only-v1", "training_seeds":list(TRAIN_SEEDS),
               "validation_seeds":list(VALIDATION_SEEDS), "objective":"arrival-to-completion workflow P99 only",
               "cross_host_mb_role":"diagnostic only", "p99_margin":P99_GATE,
               "validation_traces_with_1pct_candidate_opportunity":opportunities,
               "feature_scorer_missed_qualifying_opportunities":misses,
               "feature_scorer_selected_seed_wins_ge_1pct":selected_per_seed_wins,
               "pooled_p99_f7_s":p99_f7, "pooled_p99_selected_s":p99_selected,
               "pooled_p99_best_bank_s_posthoc":p99_oracle,
               "selected_pooled_p99_reduction_pct":reduction,
               "paired_trace_bootstrap_95pct_ci_reduction":ci,
               "validation_complete":all_complete, "decision":decision,
               "old_validation_906_909_used_for_fit_or_tuning":False,
               "formal_evaluation_opened":False, "rows":rows,
               "scorer_sha256":_sha(OUT/"feature-scorer-frozen.json"),
               "validation_selection_sha256":_sha(OUT/"validation-selection-frozen.json")}
    (OUT/"report.json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    csv_path=OUT/"validation-table.csv"
    with csv_path.open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]) if rows else [])
        writer.writeheader(); writer.writerows(rows)
    lines=["# P99-only ExCamera HOST-1 re-layout study", "",
           f"Decision: **{decision}**. P99 is the only optimization target; cross-host MB is diagnostic only.", "",
           f"Validation bank opportunity: {opportunities}/12 traces; selected scorer wins (≥1%): {selected_per_seed_wins}/12; missed opportunities: {misses}.",
           f"Pooled P99: F7 {p99_f7:.3f} s; frozen scorer {p99_selected:.3f} s; post-hoc bank best {p99_oracle:.3f} s." if p99_f7 is not None and p99_selected is not None and p99_oracle is not None else "Pooled P99 unavailable because a validation run was censored.",
           f"Selected pooled P99 reduction: {reduction:.2%}; paired trace-bootstrap 95% CI {ci}." if reduction is not None else "Pooled P99 reduction unavailable.", "",
           "| Seed | Selected ID | F7 P99 (s) | Selected P99 (s) | ΔP99 (s) | Candidate opportunity | Completed/arrived | Unfinished | Cross-host MB/workflow F7→selected |",
           "|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['seed']} | {r['selected_candidate_id']} | {r['f7_p99_s']:.3f} | {r['selected_p99_s']:.3f} | {r['selected_delta_p99_s']:+.3f} | {r['has_1pct_bank_opportunity']} | {r['n_completed']}/{r['n_arrived']} | {r['n_unfinished']} | {r['f7_cross_host_mb_per_workflow']:.3f}→{r['selected_cross_host_mb_per_workflow']:.3f} |")
    lines += ["", "Mean/P50, same-host MB, relocation MB and decision time are diagnostic only. The post-hoc bank best is not a deployable policy. The consumed 906–909 outcomes were not used for fitting or tuning."]
    (OUT/"report.md").write_text("\n".join(lines)+"\n")
    print("\n".join(lines[:7]))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("train", "freeze", "evaluate", "report"))
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    _configure()
    if args.command == "train":
        if OUT.joinpath("feature-scorer-frozen.json").exists():
            raise FileExistsError("scorer already frozen; training split is immutable")
        if not _status_complete("train"):
            base._collect_seeds(TRAIN_SEEDS,"train",args.workers,OUT)
        else:
            print("training split already complete; no rerun")
    elif args.command == "freeze":
        freeze_scorer()
    elif args.command == "evaluate":
        evaluate(args.workers)
    else:
        report()


if __name__ == "__main__":
    main()
