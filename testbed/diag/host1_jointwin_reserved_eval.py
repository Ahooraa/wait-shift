"""One-time evaluation of frozen joint-win scorers on reserved medium seeds."""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import joblib
import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.hsp import CandidatePlacementScorer
from testbed.diag import host1_jointwin_candidates as exp
from testbed.diag.host1_locality_scorers import engineered
from testbed.diag.hsp_imitation import candidate_features

SOURCE = ROOT / "results/host-network/joint-win-candidate-expansion"
FROZEN = SOURCE / "frozen"
OUT = SOURCE / "fresh-medium-eval-v1"
SEEDS = (634, 647, 650, 654, 656, 663)
APPS = ("650.vid", "680.excamera")
LEVEL = "medium"
WORKERS = 4
MODEL_NAMES = ("graph_set", "graph_set_pairwise", "feature_ridge")
RELEVANT = (
    "testbed/diag/host1_jointwin_candidates.py",
    "testbed/diag/host1_outcome_labels.py",
    "testbed/diag/host1_joint_retention.py",
    "testbed/diag/host1_locality_scorers.py",
    "testbed/diag/hsp_imitation.py",
    "testbed/diag/host1_jointwin_reserved_eval.py",
    "dfps/hsp.py", "dfps/sim.py", "dfps/network.py", "dfps/solution.py",
    "dfps/dispatchers.py", "dfps/controllers.py", "dfps/o3s.py",
    "testbed/sebs_scenario.py", "testbed/frozen_live.py",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def configure_candidate_module():
    exp.OUT = OUT
    exp.SEEDS = SEEDS
    exp.TRAIN_SEEDS = ()
    exp.VALID_SEEDS = SEEDS
    exp.seed_split = lambda seed: "validation" if int(seed) in SEEDS else "unregistered"


def cell_id(app: str, seed: int) -> str:
    return f"{app}.s{seed}.{LEVEL}"


def bank_job(job):
    app, seed = job
    configure_candidate_module()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cells").mkdir(exist_ok=True)
    (OUT / "inputs").mkdir(exist_ok=True)
    stem = cell_id(app, seed)
    pending = OUT / "cells" / f"{stem}.part.json"
    input_path = OUT / "inputs" / f"{stem}.json"
    if pending.exists() and input_path.exists():
        return stem
    bank = exp.collect_candidate_bank(app, seed, LEVEL)
    bank["provenance"]["split"] = "validation"
    bank["provenance"]["dataset"] = "joint-win-candidate-reserved-medium-v1"
    bank["provenance"]["experiment_script_sha256"] = sha(
        ROOT / "testbed/diag/host1_jointwin_candidates.py")
    data = {"schema": 1, **bank, "outcomes": []}
    pending.write_text(json.dumps(data, allow_nan=False))
    input_payload = {"observation": bank["observation"],
                     "candidates": [{"id": c["id"], "layout": c["layout"]}
                                    for c in bank["candidates"]],
                     "provenance": bank["provenance"]}
    input_path.write_text(json.dumps(input_payload, allow_nan=False))
    return stem


def hashes():
    code = {rel: sha(ROOT / rel) for rel in RELEVANT}
    artifacts = {name: sha(FROZEN / name) for name in (
        "training-manifest.json", "thresholds.json", "graph_set.pt",
        "graph_set_pairwise.pt", "feature_ridge.joblib", "freeze-record.json")}
    return {"code": code, "frozen_artifacts": artifacts}


def verify_freeze():
    record = json.loads((FROZEN / "freeze-record.json").read_text())
    if record.get("status") != "frozen_before_validation_outcomes":
        raise RuntimeError("existing checkpoints are not marked frozen")
    current_generator = sha(ROOT / "testbed/diag/host1_jointwin_candidates.py")
    if current_generator != record["code_sha256"]:
        raise RuntimeError("candidate generator differs from its recorded frozen hash")
    for name, expected in record["artifact_sha256"].items():
        if sha(FROZEN / name) != expected:
            raise RuntimeError(f"frozen scorer artifact changed: {name}")
    return record


def verify_reservation():
    report = json.loads((SOURCE / "medium-split-diagnostic.json").read_text())
    got = tuple(int(x["seed"]) for x in report["fresh_validation_reservation"]["accepted"])
    if got != SEEDS:
        raise RuntimeError(f"reserved seed list changed: {got}")


def write_launch_record():
    expected = verify_freeze()
    verify_reservation()
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "freeze-and-launch.json"
    snapshot = {"status": "frozen_before_new_outcomes", "seeds": list(SEEDS),
                "apps": list(APPS), "level": LEVEL, "workers": WORKERS,
                "candidate_generator_sha256": expected["code_sha256"],
                "thresholds": json.loads((FROZEN / "thresholds.json").read_text()),
                "fingerprints": hashes(), "started_at_local": time.strftime("%Y-%m-%d %H:%M:%S %z"),
                "git_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                            capture_output=True, text=True).stdout.strip()}
    if path.exists():
        prior = json.loads(path.read_text())
        if prior["fingerprints"] != snapshot["fingerprints"] or prior["seeds"] != list(SEEDS):
            raise RuntimeError("evaluation freeze record differs; refusing to continue")
    else:
        path.write_text(json.dumps(snapshot, indent=2, allow_nan=False))


def collect_banks():
    jobs = [(app, seed) for seed in SEEDS for app in APPS]
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(bank_job, j): j for j in jobs}
        for f in as_completed(futures):
            print("BANK", *f.result(), flush=True)


def load_frozen_models():
    torch.set_num_threads(1)
    thresholds = json.loads((FROZEN / "thresholds.json").read_text())
    models = []
    for name, objective in (("graph_set", "cross_entropy"),
                            ("graph_set_pairwise", "within_list_pairwise")):
        model = CandidatePlacementScorer(width=exp.WIDTH)
        model.output[-1] = nn.Linear(exp.WIDTH, 3)
        checkpoint = torch.load(FROZEN / f"{name}.pt", map_location="cpu", weights_only=True)
        if checkpoint.get("objective") != objective:
            raise RuntimeError(f"frozen objective mismatch for {name}")
        model.load_state_dict(checkpoint["state_dict"])
        model.eval()
        models.append((name, model, float(thresholds[name]["value"]), None))
    feature = joblib.load(FROZEN / "feature_ridge.joblib")
    models.append(("feature_ridge", feature["model"],
                   float(thresholds["feature_ridge"]["value"]), feature["scaler"]))
    return models


def score_inputs():
    if (OUT / "frozen-decisions.json").exists():
        return json.loads((OUT / "frozen-decisions.json").read_text())
    models = load_frozen_models()
    rows = []
    for seed in SEEDS:
        for app in APPS:
            stem = cell_id(app, seed)
            payload = json.loads((OUT / "inputs" / f"{stem}.json").read_text())
            obs = payload["observation"]
            layouts = [x["layout"] for x in payload["candidates"]]
            ids = [int(x["id"]) for x in payload["candidates"]]
            if ids != list(range(len(ids))) or ids[0] != 0:
                raise RuntimeError(f"candidate ordering changed in {stem}")
            row = {"meta": {"id": stem, "app": app, "seed": seed, "level": LEVEL},
                   "ids": ids, "sample": candidate_features(obs, layouts),
                   "x": engineered(obs, layouts)}
            decisions = {}
            for name, model, threshold, scaler in models:
                pred = exp.probs(model, row, name, scaler)
                altp = pred[1:, 0]
                selected = exp.choose(row, altp, threshold)
                decisions[name] = {"threshold": threshold,
                                   "probabilities_joint": altp.tolist(),
                                   "selected_id": selected}
            rows.append({"condition": stem, "candidate_count": len(ids),
                         "candidate_ids": ids, "models": decisions})
    record = {"status": "decisions_saved_before_outcome_analysis",
              "freeze_fingerprints": hashes(), "thresholds": json.loads(
                  (FROZEN / "thresholds.json").read_text()), "decisions": rows}
    (OUT / "frozen-decisions.json").write_text(json.dumps(record, indent=2, allow_nan=False))
    return record


def collect_outcomes():
    configure_candidate_module()
    jobs = [(app, seed) for seed in SEEDS for app in APPS]
    errors = []
    with ProcessPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(collect_job, j): j for j in jobs}
        for f in as_completed(futures):
            job = futures[f]
            try:
                data = f.result()
                print("DONE", cell_id(*job), "candidates", len(data["candidates"]), flush=True)
            except Exception as exc:
                errors.append({"app": job[0], "seed": job[1],
                               "error": type(exc).__name__, "message": str(exc)})
                print("FAILED", cell_id(*job), type(exc).__name__, str(exc), flush=True)
    (OUT / "collection-status.json").write_text(json.dumps(
        {"expected": len(jobs), "completed": len(jobs) - len(errors), "errors": errors}, indent=2))
    if errors:
        raise RuntimeError(f"{len(errors)} outcome cells failed; no replacement seeds will be used")


def collect_job(job):
    configure_candidate_module()
    app, seed = job
    return exp.collect_cell(app, seed, LEVEL)


def summarize_outcomes(decisions):
    current = hashes()
    if current != decisions["freeze_fingerprints"]:
        raise RuntimeError("scorer, decision code, or simulator source changed during evaluation")
    details_by_model = {name: [] for name in MODEL_NAMES}
    availability = []
    class_totals = {name: 0 for name in ("joint_win", "tradeoff", "other")}
    n_alternatives = 0
    for decision in decisions["decisions"]:
        stem = decision["condition"]
        data = json.loads((OUT / "cells" / f"{stem}.json").read_text())
        ids = [int(c["id"]) for c in data["candidates"]]
        outcomes = {int(x["candidate_id"]): x for x in data["outcomes"]}
        if ids != decision["candidate_ids"] or set(ids) != set(outcomes):
            raise RuntimeError(f"candidate/outcome IDs mismatch in {stem}")
        arrived = {int(x["metrics"]["n_arrived"]) for x in outcomes.values()}
        if len(arrived) != 1:
            raise RuntimeError(f"paired arrival mismatch in {stem}")
        if any(not x.get("eligible_for_training") for x in outcomes.values()):
            raise RuntimeError(f"incomplete paired trajectory in {stem}; no seed replacement")
        if any(not x["metrics"].get("event_hash") for x in outcomes.values()):
            raise RuntimeError(f"event hash missing in {stem}")
        base = outcomes[0]
        labels = {}
        actual = {}
        for cid in ids:
            if cid == 0:
                labels[cid] = 2
                actual[cid] = [0., 0., 0.]
                continue
            outcome = outcomes[cid]
            cls, dm, dp = exp.classify_delta(base, outcome)
            dmb = ((outcome["resources"]["cross_host_mb"] -
                    base["resources"]["cross_host_mb"]) /
                   max(1, base["metrics"]["n_arrived"]))
            labels[cid], actual[cid] = cls, [dm, dp, float(dmb)]
            class_totals[("joint_win", "tradeoff", "other")[cls]] += 1
            n_alternatives += 1
        win_ids = [cid for cid in ids if cid != 0 and labels[cid] == 0]
        availability.append({"condition": stem, "app": data["provenance"]["app"],
                             "seed": int(data["provenance"]["seed"]),
                             "candidate_count": len(ids) - 1,
                             "joint_win_candidate_count": len(win_ids),
                             "opportunity_available": bool(win_ids),
                             "joint_win_candidate_ids": win_ids,
                             "tradeoff_count": sum(labels[i] == 1 for i in ids if i != 0),
                             "other_count": sum(labels[i] == 2 for i in ids if i != 0),
                             "n_arrived": next(iter(arrived))})
        for name in MODEL_NAMES:
            selected = int(decision["models"][name]["selected_id"])
            cls = labels[selected]
            mean_delta, p99_delta, cross_delta = actual[selected]
            details_by_model[name].append({"condition": stem, "app": data["provenance"]["app"],
                "seed": int(data["provenance"]["seed"]), "opportunity_available": bool(win_ids),
                "joint_win_candidate_count": len(win_ids), "selected_id": selected,
                "selected_class": ("joint_win", "tradeoff", "other")[cls],
                "selected_joint_win": bool(selected and cls == 0),
                "selected_mean_delta_pct": 100 * mean_delta,
                "selected_p99_delta_pct": 100 * p99_delta,
                "selected_cross_host_mb_per_arrival_delta": cross_delta,
                "f7_mean_s": float(base["metrics"]["avg_makespan"]),
                "f7_p99_s": float(base["metrics"]["p99_makespan"]),
                "selected_mean_s": float(outcomes[selected]["metrics"]["avg_makespan"]),
                "selected_p99_s": float(outcomes[selected]["metrics"]["p99_makespan"]),
            })
    summary = {}
    n_opportunity = sum(x["opportunity_available"] for x in availability)
    for name, rows in details_by_model.items():
        n_selected = sum(x["selected_id"] != 0 for x in rows)
        n_joint = sum(x["selected_joint_win"] for x in rows)
        hits_on_opps = sum(x["selected_joint_win"] and x["opportunity_available"] for x in rows)
        summary[name] = {"lists": len(rows), "lists_with_any_joint_win_candidate": n_opportunity,
            "selected_alternative_lists": n_selected, "selected_joint_win_lists": n_joint,
            "selected_tradeoff_lists": sum(x["selected_class"] == "tradeoff" and x["selected_id"] != 0 for x in rows),
            "selected_other_lists": sum(x["selected_class"] == "other" and x["selected_id"] != 0 for x in rows),
            "opportunity_hit_lists": hits_on_opps,
            "opportunity_recall": hits_on_opps / n_opportunity if n_opportunity else None,
            "selected_joint_precision": n_joint / n_selected if n_selected else None,
            "mean_selected_delta_pct_all_lists": float(np.mean([x["selected_mean_delta_pct"] for x in rows])),
            "p99_selected_delta_pct_all_lists": float(np.mean([x["selected_p99_delta_pct"] for x in rows]))}
    result = {"protocol": "one-time medium-demand reserved-seed evaluation; frozen before outcome analysis",
        "seeds": list(SEEDS), "apps": list(APPS), "level": LEVEL,
        "opportunity_definition": "at least one alternative has mean and P99 each <= -0.5% versus F7",
        "candidate_class_counts": class_totals, "alternative_outcome_count": n_alternatives,
        "opportunity_by_list": availability, "models": summary,
        "model_decisions_and_outcomes": details_by_model,
        "fingerprints_after": current, "freeze_fingerprints": decisions["freeze_fingerprints"]}
    path = OUT / "one-time-results.json"
    if path.exists():
        raise FileExistsError("one-time results already exist; refusing another evaluation")
    path.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({"opportunity_lists": f"{n_opportunity}/{len(availability)}",
                      "candidate_classes": class_totals, "models": summary,
                      "output": str(path)}, indent=2), flush=True)
    return result


def main():
    torch.set_num_threads(1)
    write_launch_record()
    if (OUT / "one-time-results.json").exists():
        raise FileExistsError("one-time evaluation already completed")
    collect_banks()
    decisions = score_inputs()
    collect_outcomes()
    summarize_outcomes(decisions)


if __name__ == "__main__":
    main()
