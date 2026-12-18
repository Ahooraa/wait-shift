"""Run the preregistered fresh-seed HOST-1 locality-scorer comparison."""
import argparse
import hashlib
import json
import signal
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.host1_joint_candidates import generate
from testbed.diag.host1_locality_scorers import engineered
from testbed.diag.host1_outcome_labels import collect_bank, simulate_candidate

OUT = ROOT / "results/host-network/host1-locality-fresh-comparison-v1"
RESERVATION = OUT / "trace-reservation.json"
MODELS = ROOT / "results/host-network/locality-scorer-broad-development"
APPS = ("660.map-reduce", "650.vid")
SEEDS = tuple(range(434, 440))
LEVELS = ("low", "medium", "high")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frozen_inputs():
    reservation = json.loads(RESERVATION.read_text())
    for key, item in reservation["frozen_artifacts"].items():
        if key == "runner":
            continue
        path = ROOT / item["path"]
        if sha(path) != item["sha256"]:
            raise ValueError(f"Frozen artifact changed: {item['path']}")
    if reservation["selected_seeds"] != list(SEEDS):
        raise ValueError("Reserved seed list differs from this runner")
    return reservation


def score_bank(observation, candidates, model, ridge):
    layouts = [c["layout"] for c in candidates]
    pred_graph = model(candidate_features(observation, layouts)).detach().cpu().numpy()
    x = engineered(observation, layouts)
    pred_simple = ((x - x[0] - ridge["mean"]) / ridge["scale"]) @ ridge["coef"].T + ridge["intercept"]
    selected = {}
    diagnostics = {}
    for name, pred in (("feature_only", pred_simple), ("graph_set", pred_graph)):
        pred = np.asarray(pred, dtype=float)
        pred = pred - pred[0]
        pred[0] = 0.
        eligible = np.flatnonzero((pred[:, 0] <= .02) & (pred[:, 1] <= .02) & (pred[:, 2] < 0.))
        choice = int(eligible[np.argmin(pred[eligible, 2])]) if len(eligible) else 0
        selected[name] = next(c for c in candidates if int(c["id"]) == choice)
        diagnostics[name] = {
            "selected_id": choice,
            "predicted_relative_mean_delta": float(pred[choice, 0]),
            "predicted_relative_p99_delta": float(pred[choice, 1]),
            "predicted_cross_host_mb_per_arrival_delta": float(pred[choice, 2]),
            "eligible_candidate_ids": [int(candidates[i]["id"]) for i in eligible],
            "predictions": pred.tolist(),
        }
    return selected, diagnostics


def run_cell(app, seed, level, *, force=False):
    signal.alarm(2700)
    frozen_inputs()
    cell_id = f"{app}.s{seed}.{level}"
    cell_dir = OUT / "cells"
    cell_dir.mkdir(parents=True, exist_ok=True)
    final = cell_dir / f"{cell_id}.json"
    if final.exists():
        saved = json.loads(final.read_text())
        if (saved.get("study") != "host1-locality-fresh-comparison-v1"
                or saved.get("cell") != cell_id
                or saved.get("integrity", {}).get("matched_complete_cohort") is not True):
            raise ValueError(f"Existing result failed identity/integrity check: {cell_id}")
        print(f"skip {cell_id}: already complete", flush=True)
        return saved

    bank = collect_bank(app, seed, level, decision_number=1)
    if bank["provenance"]["split"] != "validation":
        raise ValueError("Fresh reserved seed unexpectedly classified as training")
    candidates, attempts = generate(bank["observation"], [{"layout": bank["target"]}])
    candidates = [{"id": 0, "layout": bank["target"], "source": {"name": "f7"}}] + [
        {"id": i + 1, "layout": c["layout"], "source": c.get("source", {})}
        for i, c in enumerate(candidates)
    ]
    if len({json.dumps(c["layout"], sort_keys=True) for c in candidates}) != len(candidates):
        raise ValueError("Candidate generator returned duplicate layouts")

    torch.set_num_threads(1)
    model_path = MODELS / "graph_set.pt"
    model = CandidatePlacementScorer(width=32)
    checkpoint = torch.load(model_path, map_location="cpu", weights_only=True)
    model.load_state_dict(checkpoint["state_dict"], strict=True)
    model.eval()
    z = np.load(MODELS / "feature_ridge.npz")
    ridge = {k: z[k] for k in ("mean", "scale", "coef", "intercept")}
    selected, score_diagnostics = score_bank(bank["observation"], candidates, model, ridge)

    arms = {"f7": candidates[0],
            "feature_only": selected["feature_only"],
            "graph_set": selected["graph_set"]}
    outcomes = {}
    unique_layouts = {}
    for arm, candidate in arms.items():
        key = hashlib.sha256(json.dumps(candidate["layout"], separators=(",", ":")).encode()).hexdigest()
        if key not in unique_layouts:
            unique_layouts[key] = simulate_candidate(app, seed, level, bank, candidate)
        outcomes[arm] = {"candidate_id": int(candidate["id"]), "layout_sha256": key,
                         "result": unique_layouts[key]}
    f7 = outcomes["f7"]["result"]
    for arm in ("feature_only", "graph_set"):
        result = outcomes[arm]["result"]
        if (result["metrics"]["n_arrived"] != f7["metrics"]["n_arrived"]
                or result["metrics"]["n_completed"] != f7["metrics"]["n_completed"]
                or result["metrics"]["n_unfinished"] != 0
                or result["resources"]["cross_host_mb"] is None):
            raise ValueError(f"Matched-cohort/incomplete outcome failure: {cell_id} {arm}")

    payload = {
        "study": "host1-locality-fresh-comparison-v1",
        "cell": cell_id,
        "provenance": bank["provenance"],
        "arrival_hash": bank["arrival_hash"],
        "decision_hash": bank["decision_hash"],
        "observation": bank["observation"],
        "candidate_attempts": attempts,
        "candidates": candidates,
        "scorer_decisions": score_diagnostics,
        "outcomes": outcomes,
        "deduplicated_full_runs": len(unique_layouts),
        "integrity": {"same_arrival_hash": True, "same_captured_prefix": True,
                      "matched_complete_cohort": True},
    }
    temp = cell_dir / f"{cell_id}.tmp.json"
    temp.write_text(json.dumps(payload, allow_nan=False))
    temp.replace(final)
    signal.alarm(0)
    print(f"finished {cell_id}: {len(candidates)-1} candidates, {len(unique_layouts)} unique full runs", flush=True)
    return payload


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--app", choices=APPS)
    p.add_argument("--seed", type=int, choices=SEEDS)
    p.add_argument("--level", choices=LEVELS)
    p.add_argument("--all", action="store_true")
    a = p.parse_args()
    frozen_inputs()
    jobs = [(app, seed, level) for app in APPS for seed in SEEDS for level in LEVELS]
    if not a.all:
        if not (a.app and a.seed is not None and a.level):
            p.error("provide --all or all of --app, --seed, and --level")
        jobs = [(a.app, a.seed, a.level)]
    for app, seed, level in jobs:
        run_cell(app, seed, level)


if __name__ == "__main__":
    main()
