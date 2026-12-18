"""Train and evaluate graph/set placement at every scheduled F7 re-layout.

Training labels are isolated one-re-layout interventions followed by normal F7
control. Evaluation is a frozen, paired closed-loop policy run. The preceding
first-decision evaluation is never loaded here.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import sys
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from dfps.sim import Sim
from testbed.diag import host1_outcome_labels as collector
from testbed.diag import host1_joint_retention as retention
from testbed.diag.host1_jointwin_candidates import (
    _layout_edits, _neighborhood, _normalized_directions,
    _within_expanded_budget,
)
from testbed.diag.hsp_imitation import candidate_features

OUT = ROOT / "results/host-network/per-relayout-placement-v1"
APPS = ("650.vid", "680.excamera")
TRAIN_SEEDS = (718, 722, 723, 732, 746, 751, 754, 756)
EVAL_SEEDS = (765, 776, 778, 779, 803, 810)
MODEL_SEED = 718
WIDTH = 32
EPOCHS = 60
LR = 0.0003
MATERIAL = 0.005
MAX_ALTERNATIVES = 4
MIN_LATENCY_SCALES = np.array([0.01, 0.01, 0.1], dtype=float)
TARGET_NAMES = ("mean_relative_delta", "p99_relative_delta", "cross_host_mb_per_arrival_delta")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes():
    files = ("dfps/hsp.py", "dfps/o3s.py", "dfps/sim.py",
             "testbed/diag/host1_per_relayout.py",
             "testbed/diag/host1_outcome_labels.py",
             "testbed/diag/host1_jointwin_candidates.py",
             "testbed/diag/host1_joint_retention.py",
             "testbed/diag/hsp_imitation.py", "testbed/frozen_live.py",
             "testbed/sebs_scenario.py")
    return {p: sha(ROOT / p) for p in files}


def make_bank(sim, target, wf_rate, fn_rate):
    """F7 target plus a fixed, feasible neighborhood scored only from past state."""
    current = sim.cnt.T.copy()
    target = np.asarray(target, dtype=int)
    weights, capacity = sim.sc.fw, sim.sc.ecc
    observation = collector.observed_state(sim, current, target, wf_rate, fn_rate)
    traffic, pressure = retention.coefficients(sim, target, wf_rate)
    directions = _normalized_directions(traffic, pressure)
    neighbors = _neighborhood(target, current, weights, capacity)
    layouts = [target.copy()]
    metadata = [{"id": 0, "source": "f7", "edits": []}]
    seen = {tuple(target.ravel())}
    for name in ("transfer_only", "queue_only", "balanced_50_50",
                 "transfer_75_queue_25", "queue_75_transfer_25"):
        if not neighbors or len(layouts) > MAX_ALTERNATIVES:
            break
        objective = directions[name]
        layout, operation = min(
            neighbors,
            key=lambda item: (float(np.sum(objective * item[0])),
                              _layout_edits(item[0], target)))
        key = tuple(np.asarray(layout, dtype=int).ravel())
        if key in seen:
            continue
        if not _within_expanded_budget(layout, target, current, weights, capacity):
            raise ValueError("candidate generator returned infeasible/budgeted layout")
        seen.add(key)
        metadata.append({"id": len(layouts), "source": name,
                         "operation": operation, "edits": [list(x) for x in _layout_edits(layout, target)]})
        layouts.append(np.asarray(layout, dtype=int))
    return {"observation": observation,
            "candidates": [{**m, "layout": x.tolist()} for m, x in zip(metadata, layouts)],
            "current": current.tolist(), "target": target.tolist(),
            "wf_rate": np.asarray(wf_rate, dtype=float).tolist(),
            "fn_rate": np.asarray(fn_rate, dtype=float).tolist()}


def plain_metrics(result):
    keys = ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
            "p50_makespan", "p99_makespan", "event_hash", "n_moved")
    return {k: result.get(k) for k in keys}


def simulate_override(app, seed, bank, candidate):
    """Replay one numbered F7 decision with a bounded candidate, then resume F7."""
    started = time.perf_counter()
    sim, adj = collector.init_sim(app, seed, "medium")
    seen = 0

    def record(s, current, target, wf_rate, fn_rate, actions):
        nonlocal seen
        seen += 1
        if seen != int(bank["decision_number"]):
            return
        if s._hash.hexdigest() != bank["decision_hash"]:
            raise ValueError("pre-decision event hash differs")
        if (not np.array_equal(current, bank["current"]) or
                not np.array_equal(target, bank["target"])):
            raise ValueError("pre-decision layouts differ")
        obs = collector.observed_state(s, current, target, wf_rate, fn_rate)
        if obs != bank["observation"]:
            raise ValueError("pre-decision observation differs")

    def place(s, target):
        if seen != int(bank["decision_number"]):
            return target
        layout = np.asarray(candidate["layout"], dtype=int)
        if not _within_expanded_budget(layout, target, np.asarray(bank["current"], dtype=int),
                                       s.sc.fw, s.sc.ecc):
            raise ValueError("candidate violates registered count/capacity/edit constraints")
        return layout

    adj.placement_recorder, adj.placement_policy = record, place
    result = sim.run()
    sim.check_invariants()
    if seen < int(bank["decision_number"]):
        raise ValueError("requested re-layout was not reached")
    if collector.digest_arrivals(sim) != bank["arrival_hash"]:
        raise ValueError("counterfactual arrival stream differs")
    metrics = plain_metrics(result)
    complete = (metrics["n_unfinished"] == 0 and metrics["n_arrived"] == metrics["n_completed"]
                and metrics["avg_makespan"] is not None and metrics["p99_makespan"] is not None)
    return {"metrics": metrics, "resources": result["resources"],
            "eligible_for_training": bool(complete), "wall_s": time.perf_counter() - started}


def capture_baseline(app, seed):
    sim, adj = collector.init_sim(app, seed, "medium")
    initial_layout = sim.cnt.T.copy()
    banks = []

    def record(s, current, target, wf_rate, fn_rate, actions):
        if target is None:
            return
        entry = make_bank(s, target, wf_rate, fn_rate)
        entry["decision_number"] = len(banks) + 1
        entry["decision_time"] = float(s.now)
        entry["decision_hash"] = s._hash.hexdigest()
        entry["actions"] = actions
        banks.append(entry)

    adj.placement_recorder = record
    started = time.perf_counter()
    result = sim.run()
    sim.check_invariants()
    if result["n_unfinished"] or result["n_arrived"] != result["n_completed"]:
        raise ValueError(f"incomplete F7 training baseline {app} s{seed}")
    if not banks:
        raise ValueError("F7 produced no scheduled placement decisions")
    return {"app": app, "seed": seed, "arrival_hash": collector.digest_arrivals(sim),
            "initial_layout": initial_layout.tolist(),
            "scenario": {k: sim.sc.meta.get(k) for k in
                         ("capacity_model", "network_model", "rho_effective", "rho_peak",
                          "trace_row", "trace_offset_min", "peak_scale")},
            "metrics": plain_metrics(result), "resources": result["resources"],
            "banks": banks, "wall_s": time.perf_counter() - started}


def collect_cell(app, seed):
    stem = f"{app}.s{seed}.medium"
    cell_dir = OUT / "training" / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    final, part = cell_dir / f"{stem}.json", cell_dir / f"{stem}.part.json"
    if final.exists():
        return json.loads(final.read_text())
    data = json.loads(part.read_text()) if part.exists() else capture_baseline(app, seed)
    data.setdefault("outcomes", {})
    data.setdefault("provenance", {"split": "train", "seed": seed, "app": app,
                                    "target_names": list(TARGET_NAMES)})
    if data["arrival_hash"] != collector.digest_arrivals(collector.init_sim(app, seed, "medium")[0]):
        raise ValueError("training arrival stream changed on replay")
    part.write_text(json.dumps(data, allow_nan=False))
    for bank in data["banks"]:
        outcomes = data["outcomes"].setdefault(str(bank["decision_number"]), {"0": {
            "metrics": data["metrics"], "resources": data["resources"]}})
        for candidate in bank["candidates"][1:]:
            key = str(candidate["id"])
            if key in outcomes:
                continue
            one = dict(bank)
            one["arrival_hash"] = data["arrival_hash"]
            outcome = simulate_override(app, seed, one, candidate)
            if not outcome["eligible_for_training"]:
                raise ValueError(f"incomplete training counterfactual {stem}, decision "
                                 f"{bank['decision_number']}, candidate {candidate['id']}")
            outcomes[key] = {"metrics": outcome["metrics"], "resources": outcome["resources"],
                             "wall_s": outcome["wall_s"], "event_hash": outcome["metrics"]["event_hash"]}
            temp = cell_dir / f"{stem}.tmp.json"
            temp.write_text(json.dumps(data, allow_nan=False))
            temp.replace(part)
            print(f"TRAIN {stem} relayout={bank['decision_number']}/{len(data['banks'])} "
                  f"candidate={candidate['id']}/{len(bank['candidates'])-1}", flush=True)
    part.replace(final)
    return data


def _training_rows():
    rows = []
    for seed in TRAIN_SEEDS:
        for app in APPS:
            path = OUT / "training" / "cells" / f"{app}.s{seed}.medium.json"
            if not path.exists():
                raise FileNotFoundError(path)
            cell = json.loads(path.read_text())
            for bank in cell["banks"]:
                outcomes = cell["outcomes"].get(str(bank["decision_number"]), {})
                candidates = bank["candidates"]
                if {str(c["id"]) for c in candidates} != set(outcomes):
                    raise ValueError(f"missing candidate label in {path.name}, decision {bank['decision_number']}")
                base = outcomes["0"]
                base_mean = float(base["metrics"]["avg_makespan"])
                base_p99 = float(base["metrics"]["p99_makespan"])
                n = max(1, int(base["metrics"]["n_arrived"]))
                base_traffic = float(base["resources"].get("cross_host_mb", 0.0)) / n
                y = []
                for c in candidates:
                    out = outcomes[str(c["id"])]
                    y.append([float(out["metrics"]["avg_makespan"]) / base_mean - 1.,
                              float(out["metrics"]["p99_makespan"]) / base_p99 - 1.,
                              float(out["resources"].get("cross_host_mb", 0.0)) / n - base_traffic])
                rows.append((bank, candidates, np.asarray(y, dtype=float), app, seed))
    if not rows:
        raise ValueError("no training rows")
    return rows


def train_model():
    torch.set_num_threads(1)
    rows = _training_rows()
    all_targets = np.concatenate([x[2] for x in rows], axis=0)
    scales = np.maximum(np.std(all_targets, axis=0), MIN_LATENCY_SCALES)
    examples = [(candidate_features(bank["observation"], [c["layout"] for c in candidates]),
                 torch.as_tensor(y / scales[None, :], dtype=torch.float32))
                for bank, candidates, y, _, _ in rows]
    model = CandidatePlacementScorer(width=WIDTH)
    model.output[-1] = nn.Linear(WIDTH, 3)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LR, weight_decay=0.001)
    rng = np.random.default_rng(MODEL_SEED)
    history = []
    for epoch in range(EPOCHS):
        model.train()
        order = rng.permutation(len(rows))
        losses = []
        for i in order:
            sample, target = examples[int(i)]
            pred = model(sample)
            loss = F.smooth_l1_loss(pred, target)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(float(loss.detach()))
        history.append(float(np.mean(losses)))
        print(f"FIT epoch={epoch + 1}/{EPOCHS} loss={history[-1]:.6f}", flush=True)
    model.eval()
    OUT.mkdir(parents=True, exist_ok=True)
    checkpoint = OUT / "graph-set-per-relayout.pt"
    torch.save({"state_dict": model.state_dict(), "width": WIDTH, "epochs": EPOCHS,
                "model_seed": MODEL_SEED, "target_scales": scales.tolist()}, checkpoint)
    summary = {"status": "frozen_before_evaluation", "training_seeds": list(TRAIN_SEEDS),
               "apps": list(APPS), "training_states": len(rows),
               "candidate_rows": int(sum(len(x[1]) for x in rows)),
               "target_scales": scales.tolist(), "loss_by_epoch": history,
               "checkpoint_sha256": sha(checkpoint), "source_hashes": source_hashes(),
               "selection_rule": "choose minimum predicted mean-relative + p99-relative only if both <= -0.005; else F7"}
    (OUT / "frozen-policy.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != "loss_by_epoch"}, indent=2), flush=True)
    return summary


class FrozenPerRelayoutPolicy:
    takes_rates = True

    def __init__(self, model, scales):
        self.model, self.scales = model.eval(), np.asarray(scales, dtype=float)
        self.decisions = []

    @torch.no_grad()
    def __call__(self, sim, target, wf_rate, fn_rate):
        started = time.perf_counter()
        bank = make_bank(sim, target, wf_rate, fn_rate)
        candidates = bank["candidates"]
        chosen_id = 0
        predicted = np.zeros((len(candidates), 3), dtype=float)
        if len(candidates) > 1:
            sample = candidate_features(bank["observation"], [c["layout"] for c in candidates])
            predicted = (self.model(sample).cpu().numpy() * self.scales[None, :])
            acceptable = [i for i in range(1, len(candidates))
                          if predicted[i, 0] <= -MATERIAL and predicted[i, 1] <= -MATERIAL]
            if acceptable:
                chosen_id = min(acceptable, key=lambda i: (predicted[i, 0] + predicted[i, 1], i))
        elapsed = time.perf_counter() - started
        self.decisions.append({"time": float(sim.now), "candidate_count": len(candidates),
                               "selected_id": chosen_id,
                               "predictions": predicted.tolist(), "elapsed_ms": elapsed * 1000.})
        return np.asarray(candidates[chosen_id]["layout"], dtype=int)


def _load_frozen():
    meta_path = OUT / "frozen-policy.json"
    checkpoint = OUT / "graph-set-per-relayout.pt"
    if not meta_path.exists() or not checkpoint.exists():
        raise FileNotFoundError("run collect then train before evaluate")
    meta = json.loads(meta_path.read_text())
    if meta.get("source_hashes") != source_hashes() or sha(checkpoint) != meta.get("checkpoint_sha256"):
        raise ValueError("frozen source/checkpoint mismatch")
    torch.set_num_threads(1)
    model = CandidatePlacementScorer(width=WIDTH)
    model.output[-1] = nn.Linear(WIDTH, 3)
    ckpt = torch.load(checkpoint, map_location="cpu", weights_only=True)
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, np.asarray(ckpt["target_scales"], dtype=float), meta


def _run_eval_cell(job):
    app, seed = job
    model, scales, meta = _load_frozen()
    stem = f"{app}.s{seed}.medium"
    outdir = OUT / "evaluation"
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / f"{stem}.json"
    if path.exists():
        return json.loads(path.read_text())
    sim0, _ = collector.init_sim(app, seed, "medium")
    initial0 = sim0.cnt.T.copy()
    arrivals0 = collector.digest_arrivals(sim0)
    sim0.track_res = True
    base_result = sim0.run()
    base = {"metrics": plain_metrics(base_result), "resources": base_result["resources"],
            "arrival_hash": collector.digest_arrivals(sim0),
            "initial_layout_sha256": hashlib.sha256(initial0.tobytes()).hexdigest()}

    sim1, adj1 = collector.init_sim(app, seed, "medium")
    initial1 = sim1.cnt.T.copy()
    arrivals1 = collector.digest_arrivals(sim1)
    if arrivals1 != arrivals0 or not np.array_equal(initial1, initial0):
        raise ValueError("F7 and policy initial scenario/layout do not match")
    policy = FrozenPerRelayoutPolicy(model, scales)
    adj1.placement_policy = policy
    sim1.track_res = True
    learned_result = sim1.run()
    sim1.check_invariants()
    if collector.digest_arrivals(sim1) != arrivals0:
        raise ValueError("evaluation arrival stream changed")
    if len(policy.decisions) != len(adj1.log):
        raise ValueError(f"policy decisions {len(policy.decisions)} != F7 re-layouts {len(adj1.log)}")
    for result in (base_result, learned_result):
        if result["n_unfinished"] or result["n_arrived"] != result["n_completed"]:
            raise ValueError("incomplete evaluation pair; retain and report, do not replace seed")
    row = {"app": app, "seed": seed, "split": "one_time_evaluation",
           "arrival_hash": arrivals0,
           "initial_layout_sha256": base["initial_layout_sha256"],
           "baseline_f7": base,
           "per_relayout_graph_set": {"metrics": plain_metrics(learned_result),
               "resources": learned_result["resources"], "decisions": policy.decisions,
               "decision_wall_ms_mean": float(np.mean([x["elapsed_ms"] for x in policy.decisions])) if policy.decisions else 0.,
               "decision_wall_ms_p95": float(np.percentile([x["elapsed_ms"] for x in policy.decisions],95)) if policy.decisions else 0.,
               "selected_alternatives": sum(x["selected_id"] != 0 for x in policy.decisions),
               "relayouts": len(policy.decisions)},
           "frozen_checkpoint_sha256": meta["checkpoint_sha256"],
           "scenario": {k: sim1.sc.meta.get(k) for k in ("capacity_model","network_model","rho_effective","rho_peak","trace_row","trace_offset_min")}}
    path.write_text(json.dumps(row, indent=2, allow_nan=False))
    print(f"EVAL {stem} selected={row['per_relayout_graph_set']['selected_alternatives']}/"
          f"{row['per_relayout_graph_set']['relayouts']}", flush=True)
    return row


def collect(workers=4):
    jobs = [(app, seed) for seed in TRAIN_SEEDS for app in APPS]
    errors = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(collect_cell, *job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            try:
                data = future.result()
                print(f"DONE TRAIN {job[0]} s{job[1]}: {len(data['banks'])} relayouts", flush=True)
            except Exception as e:
                errors.append({"app": job[0], "seed": job[1], "error": type(e).__name__, "message": str(e)})
                print(f"FAILED TRAIN {job[0]} s{job[1]}: {type(e).__name__}: {e}", flush=True)
    (OUT / "training-status.json").write_text(json.dumps({"expected":len(jobs),"errors":errors},indent=2))
    if errors:
        raise SystemExit(f"training collection incomplete: {len(errors)} cells failed")


def smoke():
    """Check one real scheduled re-layout and one isolated intervention on a training trace."""
    cell = capture_baseline("650.vid", TRAIN_SEEDS[0])
    bank = cell["banks"][0]
    if bank["decision_number"] != 1 or len(bank["candidates"]) < 2:
        raise ValueError("smoke trace produced no alternative candidate")
    torch.manual_seed(MODEL_SEED)
    probe = CandidatePlacementScorer(width=WIDTH)
    probe.output[-1] = nn.Linear(WIDTH, 3)
    sample = candidate_features(bank["observation"],
                                [x["layout"] for x in bank["candidates"]])
    probe_scores = probe(sample)
    if tuple(probe_scores.shape) != (len(bank["candidates"]), 3) or not torch.isfinite(probe_scores).all():
        raise ValueError("graph/set scorer smoke failed")
    one = dict(bank)
    one["arrival_hash"] = cell["arrival_hash"]
    label = simulate_override("650.vid", TRAIN_SEEDS[0], one, bank["candidates"][1])
    if not label["eligible_for_training"]:
        raise ValueError("smoke counterfactual was incomplete")
    report = {"seed": TRAIN_SEEDS[0], "app": "650.vid",
              "baseline_decisions": len(cell["banks"]),
              "first_decision_candidates": len(bank["candidates"]),
              "scorer_output_shape": list(probe_scores.shape),
              "baseline_arrivals": cell["metrics"]["n_arrived"],
              "counterfactual_arrivals": label["metrics"]["n_arrived"],
              "arrival_hash_match": cell["arrival_hash"] == one["arrival_hash"],
              "counterfactual_complete": label["eligible_for_training"],
              "counterfactual_mean_s": label["metrics"]["avg_makespan"],
              "counterfactual_p99_s": label["metrics"]["p99_makespan"]}
    path = OUT / "smoke-check.json"
    OUT.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2), flush=True)


def evaluate(workers=4):
    model_path = OUT / "graph-set-per-relayout.pt"
    if not model_path.exists():
        raise FileNotFoundError("train model before one-time evaluation")
    meta = json.loads((OUT / "frozen-policy.json").read_text())
    freeze_path = OUT / "evaluation-freeze.json"
    expected = {"status": "frozen_before_evaluation_outcomes", "seeds": list(EVAL_SEEDS),
                "apps": list(APPS), "source_hashes": source_hashes(),
                "checkpoint_sha256": meta["checkpoint_sha256"], "rule": meta["selection_rule"]}
    if freeze_path.exists():
        if json.loads(freeze_path.read_text()) != expected:
            raise ValueError("evaluation freeze record differs; refusing second/tuned evaluation")
    else:
        freeze_path.write_text(json.dumps(expected, indent=2))
    jobs = [(app, seed) for seed in EVAL_SEEDS for app in APPS]
    errors=[]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures={pool.submit(_run_eval_cell,job):job for job in jobs}
        for future in as_completed(futures):
            job=futures[future]
            try: future.result()
            except Exception as e:
                errors.append({"app":job[0],"seed":job[1],"error":type(e).__name__,"message":str(e)})
                print(f"FAILED EVAL {job}: {type(e).__name__}: {e}",flush=True)
    (OUT / "evaluation-status.json").write_text(json.dumps({"expected":len(jobs),"errors":errors},indent=2))
    summarize()
    if errors: raise SystemExit(f"one-time evaluation has {len(errors)} invalid/incomplete pairs; no replacements")


def summarize():
    rows=[]
    for app in APPS:
        for seed in EVAL_SEEDS:
            p=OUT / "evaluation" / f"{app}.s{seed}.medium.json"
            if p.exists(): rows.append(json.loads(p.read_text()))
    def avg_metric(row, arm, key): return float(row[arm]["metrics"][key])
    summary={"expected_pairs":len(APPS)*len(EVAL_SEEDS),"complete_pairs":len(rows),"by_app":{}}
    for app in APPS:
        group=[r for r in rows if r["app"]==app]
        report={}
        for metric in ("avg_makespan","p50_makespan","p99_makespan"):
            deltas=[avg_metric(r,"per_relayout_graph_set",metric)/avg_metric(r,"baseline_f7",metric)-1 for r in group]
            report[metric]={"f7_mean":float(np.mean([avg_metric(r,"baseline_f7",metric) for r in group])) if group else None,
                            "policy_mean":float(np.mean([avg_metric(r,"per_relayout_graph_set",metric) for r in group])) if group else None,
                            "paired_relative_delta_mean":float(np.mean(deltas)) if deltas else None}
        report["selected_alternatives"]=sum(r["per_relayout_graph_set"]["selected_alternatives"] for r in group)
        report["relayouts"]=sum(r["per_relayout_graph_set"]["relayouts"] for r in group)
        summary["by_app"][app]=report
    out=OUT / "evaluation-summary.json"
    out.write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2),flush=True)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    c=sub.add_parser("collect"); c.add_argument("--workers",type=int,default=4)
    sub.add_parser("smoke")
    sub.add_parser("train")
    e=sub.add_parser("evaluate"); e.add_argument("--workers",type=int,default=4)
    sub.add_parser("summary")
    args=parser.parse_args()
    if args.cmd=="collect": collect(args.workers)
    elif args.cmd=="smoke": smoke()
    elif args.cmd=="train": train_model()
    elif args.cmd=="evaluate": evaluate(args.workers)
    else: summarize()


if __name__=="__main__": main()
