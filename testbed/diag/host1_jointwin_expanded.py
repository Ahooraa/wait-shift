"""Collect fresh paired placement outcomes and test a joint-win classifier.

Development experiment only. Inputs are limited to the saved observable state;
full-run results are used only as training/validation labels.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
from pathlib import Path
import signal
import subprocess
import sys
import time

import numpy as np
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag import host1_outcome_labels as collector
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.host1_locality_scorers import engineered
from testbed.diag.host1_joint_retention import check_layout

OUT = ROOT / "results/host-network/joint-win-classifier-expanded"
TRAIN_SEEDS = (427, 428, 429, 430, 500, 501, 502, 503, 504, 505, 506, 507)
VALID_SEEDS = (520, 521, 522)
SEEDS = TRAIN_SEEDS + VALID_SEEDS
APPS = ("650.vid", "680.excamera")
OOF_FOLDS = ((427, 428, 429), (430, 500, 501),
             (502, 503, 504), (505, 506, 507))
LEVELS = tuple(collector.LEVELS)
MATERIAL = 0.005
FPR_BUDGET = 0.10
MODEL_SEED = 937
EPOCHS = 60
WIDTH = 32


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def preflight_trace_split():
    """Verify fixed fresh seed windows against all recorded result JSONs."""
    listing = subprocess.run(["rg", "--no-ignore", "-l", '"trace_row"', "results",
                              "--glob", "*.json"], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.splitlines()
    own_prefix = str(OUT.relative_to(ROOT)) + "/"
    listing = [name for name in listing if not name.startswith(own_prefix)]
    prior = set()
    for name in listing:
        try:
            obj = json.loads((ROOT / name).read_text())
        except (OSError, json.JSONDecodeError):
            continue
        stack = [obj]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if "trace_row" in x and "trace_offset_min" in x:
                    try:
                        prior.add((int(x["trace_row"]), int(x["trace_offset_min"])))
                    except (TypeError, ValueError):
                        pass
                stack.extend(x.values())
            elif isinstance(x, list):
                stack.extend(x)
    fresh = []
    for seed in tuple(x for x in TRAIN_SEEDS if x >= 500) + VALID_SEEDS:
        for app in APPS:
            sc, _, _ = collector.make_scenario(app, seed, "medium")
            fresh.append({"app": app, "seed": seed,
                          "trace_row": int(sc.meta["trace_row"]),
                          "trace_offset_min": int(sc.meta["trace_offset_min"])})
    collisions = []
    for item in fresh:
        row, off = item["trace_row"], item["trace_offset_min"]
        for old_row, old_off in prior:
            if row == old_row and abs(off - old_off) < 30:
                collisions.append({**item, "prior_row": old_row, "prior_offset_min": old_off})
    train_items = [x for x in fresh if x["seed"] in TRAIN_SEEDS]
    valid_items = [x for x in fresh if x["seed"] in VALID_SEEDS]
    for a in train_items:
        for b in valid_items:
            if a["trace_row"] == b["trace_row"] and abs(
                    a["trace_offset_min"] - b["trace_offset_min"]) < 30:
                collisions.append({"train": a, "validation": b,
                                   "reason": "train-validation trace overlap"})
    report = {"existing_json_files_with_trace_metadata": len(listing),
              "prior_unique_row_offsets": len(prior), "exclusion_window_min": 30,
              "new_trace_seeds": sorted({x["seed"] for x in fresh}),
              "segments": fresh, "collisions": collisions,
              "result": "clear" if not collisions else "overlap"}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "trace-preflight.json").write_text(json.dumps(report, indent=2))
    if collisions:
        raise ValueError(f"trace preflight found {len(collisions)} overlaps")
    print(f"TRACE_PREFLIGHT clear: {len(fresh)} app/seed segments; "
          f"{len(listing)} prior JSON files; 30-minute exclusion")
    return report


def seed_split(seed):
    if seed in TRAIN_SEEDS:
        return "train"
    if seed in VALID_SEEDS:
        return "validation"
    raise ValueError(f"unregistered seed {seed}")


def cell_id(app, seed, level):
    return f"{app}.s{seed}.{level}"


def _collect_cell(app, seed, level):
    """Collect one F7-anchored candidate list and paired full-run outcomes."""
    if app not in APPS or seed not in SEEDS or level not in LEVELS:
        raise ValueError("condition outside the registered grid")
    cells = OUT / "cells"
    cells.mkdir(parents=True, exist_ok=True)
    stem = cell_id(app, seed, level)
    final, pending = cells / f"{stem}.json", cells / f"{stem}.part.json"
    if final.exists():
        return json.loads(final.read_text())
    if pending.exists():
        data = json.loads(pending.read_text())
        prov = data["provenance"]
        if (prov["app"], prov["seed"], prov["demand"]) != (app, seed, level):
            raise ValueError("partial file belongs to another condition")
        data.setdefault("outcomes", [])
        if not data["outcomes"]:
            prov["experiment_script_sha256"] = sha(Path(__file__))
            prov["split"] = seed_split(seed)
            prov["dataset"] = "joint-win-classifier-expanded-v1"
    else:
        data = {"schema": 1, **collector.collect_bank(app, seed, level), "outcomes": []}
        data["provenance"]["split"] = seed_split(seed)
        data["provenance"]["dataset"] = "joint-win-classifier-expanded-v1"
        data["provenance"]["experiment_script_sha256"] = sha(Path(__file__))
    pending.write_text(json.dumps(data, allow_nan=False))
    ids = [int(c["id"]) for c in data["candidates"]]
    if ids != list(range(len(ids))) or ids[0] != 0 or len(ids) < 2 or len(ids) > 4:
        raise ValueError("candidate bank does not match the registered F7 + alternatives format")
    for candidate in data["candidates"]:
        check_layout(np.asarray(candidate["layout"], dtype=int),
                     np.asarray(data["target"], dtype=int),
                     np.asarray(data["current"], dtype=int),
                     np.asarray([f[2] for f in data["observation"]["functions"]], dtype=float),
                     np.asarray(data["observation"]["capacity"], dtype=float))
    for candidate in data["candidates"]:
        if any(int(x["candidate_id"]) == int(candidate["id"]) for x in data["outcomes"]):
            continue
        result = collector.simulate_candidate(app, seed, level, data, candidate)
        data["outcomes"].append(result)
        tmp = cells / f"{stem}.tmp.json"
        tmp.write_text(json.dumps(data, allow_nan=False))
        tmp.replace(pending)
        print(f"{stem} candidate {candidate['id']}: "
              f"{result['metrics']['n_completed']}/{result['metrics']['n_arrived']}", flush=True)
    data["outcomes"].sort(key=lambda x: int(x["candidate_id"]))
    if [int(x["candidate_id"]) for x in data["outcomes"]] != ids:
        raise ValueError("outcome bank is incomplete")
    if len({x["metrics"]["n_arrived"] for x in data["outcomes"]}) != 1:
        raise ValueError("paired candidate arrival counts differ")
    if any(not x["metrics"].get("event_hash") for x in data["outcomes"]):
        raise ValueError("missing event hash")
    pending.replace(final)
    return data


def collect_cell(app, seed, level):
    # ProcessPoolExecutor runs each worker job in its process' main thread, so
    # the per-cell timeout is effective and bounded by the registration.
    signal.alarm(2700)
    try:
        return _collect_cell(app, seed, level)
    finally:
        signal.alarm(0)


def collect_grid(workers=4):
    jobs = [(a, s, l) for a in APPS for s in SEEDS for l in LEVELS]
    errors = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(collect_cell, *j): j for j in jobs}
        for f in as_completed(futures):
            j = futures[f]
            try:
                f.result()
                print("DONE", *j, flush=True)
            except Exception as exc:
                errors.append({"condition": cell_id(*j), "error": type(exc).__name__,
                               "message": str(exc)})
                print("FAILED", cell_id(*j), type(exc).__name__, str(exc), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "collection-status.json").write_text(json.dumps(
        {"expected": len(jobs), "done": len(jobs) - len(errors), "errors": errors}, indent=2))
    if errors:
        raise SystemExit(f"collection incomplete: {len(errors)} failed cells")
    assemble()


def classify_delta(base, candidate):
    mean = candidate["metrics"]["avg_makespan"] / base["metrics"]["avg_makespan"] - 1.
    p99 = candidate["metrics"]["p99_makespan"] / base["metrics"]["p99_makespan"] - 1.
    if mean <= -MATERIAL and p99 <= -MATERIAL:
        return 0, mean, p99  # joint win
    if ((mean <= -MATERIAL and p99 >= MATERIAL) or
            (p99 <= -MATERIAL and mean >= MATERIAL)):
        return 1, mean, p99  # explicit trade-off
    return 2, mean, p99


def assemble():
    OUT.mkdir(parents=True, exist_ok=True)
    for d in ("inputs", "labels", "provenance"):
        (OUT / d).mkdir(exist_ok=True)
    conditions, incomplete = [], []
    collection_hashes = set()
    old_manifest = json.loads((ROOT / "results/host-network/outcome-labels/manifest.json").read_text())
    previous_segments = []
    for c in old_manifest["conditions"]:
        if c["app"] != "650.vid" or c["level"] != "medium":
            continue
        p = json.loads((ROOT / "results/host-network/outcome-labels" /
                        c["files"]["provenance"]["path"]).read_text())
        previous_segments.append((int(p["trace_row"]), int(p["trace_offset_min"]),
                                  int(p["trace_offset_min"]) + 16, int(c["seed"])))
    previous_joint = json.loads((ROOT / "results/host-network/joint-win-classifier/manifest.json").read_text())
    for c in previous_joint["conditions"]:
        if c["app"] == "650.vid" and c["level"] == "medium":
            previous_segments.append((int(c["trace_row"]), int(c["trace_offset_min"]),
                                      int(c["trace_offset_min"]) + 16, int(c["seed"])))
    for app in APPS:
        for seed in SEEDS:
            for level in LEVELS:
                ident = cell_id(app, seed, level)
                path = OUT / "cells" / f"{ident}.json"
                if not path.exists():
                    incomplete.append(ident)
                    continue
                data = json.loads(path.read_text())
                p = data["provenance"]
                if (p["app"], int(p["seed"]), p["demand"], p["split"]) != (
                        app, seed, level, seed_split(seed)):
                    raise ValueError(f"provenance mismatch for {ident}")
                collection_hashes.add(p.get("experiment_script_sha256"))
                if not p.get("experiment_script_sha256"):
                    raise ValueError("missing collector code hash")
                ids = [int(c["id"]) for c in data["candidates"]]
                outcomes = {int(x["candidate_id"]): x for x in data["outcomes"]}
                if set(ids) != set(outcomes) or 0 not in outcomes:
                    raise ValueError(f"incomplete candidate outcomes for {ident}")
                base = outcomes[0]
                paired = []
                for c in data["candidates"]:
                    o = outcomes[int(c["id"])]
                    complete = bool(base["eligible_for_training"] and o["eligible_for_training"])
                    cls, dm, dp = classify_delta(base, o) if complete and c["id"] else (2, 0., 0.)
                    paired.append({"candidate_id": int(c["id"]), "usable_pair": complete,
                                   "class": cls, "mean_relative_delta": dm,
                                   "p99_relative_delta": dp,
                                   "cross_host_mb_per_arrival_delta": (
                                       (o["resources"]["cross_host_mb"] - base["resources"]["cross_host_mb"])
                                       / base["metrics"]["n_arrived"] if complete else None)})
                files = {
                    "inputs": {"observation": data["observation"],
                               "candidates": [{"id": c["id"], "layout": c["layout"]}
                                              for c in data["candidates"]]},
                    "labels": {"outcomes": data["outcomes"], "paired": paired},
                    "provenance": {k: v for k, v in data["provenance"].items()}
                }
                for folder, obj in files.items():
                    fp = OUT / folder / f"{ident}.json"
                    fp.write_text(json.dumps(obj, allow_nan=False))
                conditions.append({"id": ident, "app": app, "seed": seed,
                                   "level": level, "split": seed_split(seed),
                                   "trace_row": p["trace_row"],
                                   "trace_offset_min": p["trace_offset_min"],
                                   "arrived": base["metrics"]["n_arrived"],
                                   "candidate_count": len(ids),
                                   "complete_count": sum(int(o["eligible_for_training"]) for o in data["outcomes"]),
                                   "sha256": {folder: sha(OUT / folder / f"{ident}.json")
                                              for folder in files}})
    # All apps share the same deterministic trace selection for a seed. Check
    # one canonical app's actual trace segments against the earlier collection.
    new_segments = []
    for c in conditions:
        if c["app"] == "650.vid" and c["level"] == "medium":
            new_segments.append((int(c["trace_row"]), int(c["trace_offset_min"]),
                                 int(c["trace_offset_min"]) + 16, int(c["seed"])))
    reused = {427, 428, 429, 430}
    for row, start, end, seed in new_segments:
        if seed in reused:
            continue
        for old_row, old_start, old_end, old_seed in previous_segments:
            if row == old_row and max(start, old_start) < min(end, old_end):
                raise ValueError(f"trace segment overlaps prior seed {old_seed}: new seed {seed}")
    for i, (row, start, end, seed) in enumerate(new_segments):
        for other_row, other_start, other_end, other_seed in new_segments[i + 1:]:
            if row == other_row and max(start, other_start) < min(end, other_end):
                raise ValueError(f"new trace segments overlap: seeds {seed} and {other_seed}")
    manifest = {"schema": 1, "status": "complete" if not incomplete else "incomplete",
                "conditions_expected": len(APPS) * len(SEEDS) * len(LEVELS),
                "conditions_complete": len(conditions), "missing": incomplete,
                "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALID_SEEDS),
                "validation_adaptive": False, "apps": list(APPS), "levels": dict(collector.LEVELS),
                "network": "HOST-1", "capacity_model": "CAP-W2",
                "labels": {"joint_win": "mean and P99 each at least 0.5% below F7",
                           "tradeoff": "one at least 0.5% below and other at least 0.5% above F7",
                           "other": "all remaining complete alternatives"},
                "candidate_policy": "F7 plus locality, queue-pressure and balanced deterministic layouts",
                "input_rule": "Only inputs/ may be used for model inputs; labels/provenance are outcome-side.",
                "code": {"head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                    capture_output=True, text=True).stdout.strip(),
                         "collection_script_sha256": sorted(collection_hashes),
                         "analysis_script_sha256": sha(Path(__file__))},
                "conditions": conditions}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False))
    return manifest


def load_rows():
    manifest = json.loads((OUT / "manifest.json").read_text())
    if manifest["status"] != "complete":
        raise ValueError("fresh outcome collection is incomplete")
    result = []
    for c in manifest["conditions"]:
        obs = json.loads((OUT / "inputs" / f"{c['id']}.json").read_text())
        lab = json.loads((OUT / "labels" / f"{c['id']}.json").read_text())
        ids = [int(x["id"]) for x in obs["candidates"]]
        labels = {int(x["candidate_id"]): x for x in lab["paired"]}
        if ids != list(range(len(ids))) or set(ids) != set(labels):
            raise ValueError(f"candidate IDs differ in {c['id']}")
        if not all(labels[i]["usable_pair"] for i in ids):
            continue
        layouts = [x["layout"] for x in obs["candidates"]]
        result.append({"meta": c, "sample": candidate_features(obs["observation"], layouts),
                       "x": engineered(obs["observation"], layouts),
                       "y": np.asarray([labels[i]["class"] for i in ids], dtype=np.int64),
                       "actual": np.asarray([[labels[i]["mean_relative_delta"],
                                              labels[i]["p99_relative_delta"],
                                              labels[i]["cross_host_mb_per_arrival_delta"]]
                                             for i in ids], dtype=float),
                       "ids": ids})
    if sum(x["meta"]["split"] == "train" for x in result) == 0:
        raise ValueError("no complete training rows")
    return manifest, result


def class_weights(rows):
    counts = np.bincount(np.concatenate([r["y"] for r in rows]), minlength=3).astype(float)
    weights = np.zeros(3, dtype=np.float32)
    present = counts > 0
    weights[present] = counts[present].sum() / (present.sum() * counts[present])
    return weights, counts.astype(int).tolist()


def train_graph(rows, seed=MODEL_SEED, objective="cross_entropy"):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = CandidatePlacementScorer(width=WIDTH)
    model.output[-1] = nn.Linear(WIDTH, 3)
    weights, counts = class_weights(rows)
    opt = torch.optim.AdamW(model.parameters(), lr=0.0003, weight_decay=0.001)
    weight_t = torch.as_tensor(weights)
    for _ in range(EPOCHS):
        model.train()
        order = rng.permutation(len(rows))
        for i in order:
            r = rows[int(i)]
            logits = model(r["sample"])
            target = torch.as_tensor(r["y"], dtype=torch.long)
            ce = F.cross_entropy(logits, target, weight=weight_t)
            if objective == "cross_entropy":
                loss = ce
            elif objective == "within_list_pairwise":
                # A joint win must outrank every non-joint alternative in the
                # same candidate list. Keep CE so trade-offs remain a distinct
                # learned class while adding this list-relative ranking signal.
                joint = torch.nonzero(target == 0, as_tuple=False).flatten()
                nonjoint = torch.nonzero(target != 0, as_tuple=False).flatten()
                if joint.numel() and nonjoint.numel():
                    joint_score = logits[:, 0] - torch.logsumexp(logits[:, 1:], dim=1)
                    gaps = joint_score[joint][:, None] - joint_score[nonjoint][None, :]
                    rank = F.softplus(1.0 - gaps).mean()
                else:
                    rank = logits.new_zeros(())
                loss = ce + rank
            else:
                raise ValueError(f"unknown graph objective: {objective}")
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 2.0)
            opt.step()
    model.eval()
    return model, {"class_counts": counts, "class_weights": weights.tolist(),
                   "epochs": EPOCHS, "width": WIDTH, "seed": seed,
                   "objective": objective}


def fit_ridge(rows):
    X = np.concatenate([r["x"][1:] for r in rows])
    y = np.concatenate([r["y"][1:] for r in rows])
    scaler = StandardScaler().fit(X)
    model = LogisticRegression(C=1.0, class_weight="balanced", max_iter=2000,
                               random_state=MODEL_SEED, multi_class="multinomial")
    classes = np.unique(y)
    if len(classes) == 1:
        model.constant_class_ = int(classes[0])
        model.classes_ = classes
    else:
        model.fit(scaler.transform(X), y)
    return model, scaler


def probs(model, row, name, scaler=None):
    if name.startswith("graph_set"):
        with torch.no_grad():
            return torch.softmax(model(row["sample"]), dim=-1).cpu().numpy()
    if hasattr(model, "constant_class_"):
        p = np.zeros((len(row["ids"]) - 1, 3), dtype=float)
        p[:, model.constant_class_] = 1.0
        return p
    raw = model.predict_proba(scaler.transform(row["x"][1:]))
    full = np.zeros((len(row["ids"]), 3), dtype=float)
    full[0, 2] = 1.0  # F7 is the explicit no-change reference.
    for col, cls in enumerate(model.classes_):
        full[1:, int(cls)] = raw[:, col]
    return full


def train_oof_threshold(all_train, model_name):
    seed_set = {int(r["meta"]["seed"]) for r in all_train}
    folds = [tuple(x for x in fold if x in seed_set) for fold in OOF_FOLDS]
    folds = [fold for fold in folds if fold]
    if set().union(*(set(x) for x in folds)) != seed_set:
        raise ValueError("fixed OOF folds do not cover the training seeds")
    pairs = []
    for held_fold in folds:
        held = set(held_fold)
        fit = [r for r in all_train if int(r["meta"]["seed"]) not in held]
        test = [r for r in all_train if int(r["meta"]["seed"]) in held]
        if model_name.startswith("graph_set"):
            objective = ("within_list_pairwise" if model_name.endswith("pairwise")
                         else "cross_entropy")
            model, _ = train_graph(fit, MODEL_SEED + sum(held), objective=objective)
            scaler = None
        else:
            model, scaler = fit_ridge(fit)
        for row in test:
            p = probs(model, row, model_name, scaler)
            pred = p[1:, 0]
            truth = row["y"][1:] == 0
            pairs.extend((float(a), bool(b)) for a, b in zip(pred, truth))
    thresholds = sorted({x[0] for x in pairs})
    choices = []
    for threshold in thresholds + [1.0000001]:
        fp = sum(score >= threshold and not positive for score, positive in pairs)
        tp = sum(score >= threshold and positive for score, positive in pairs)
        negatives = sum(not positive for _, positive in pairs)
        fpr = fp / max(1, negatives)
        if fpr <= FPR_BUDGET:
            choices.append((threshold, tp, fp, fpr))
    if not choices:
        return 1.0000001, {"oof_candidates": len(pairs), "reason": "no threshold met FPR budget"}
    # Lowest threshold meeting the pre-registered FPR ceiling maximizes recall.
    threshold, tp, fp, fpr = min(choices, key=lambda x: x[0])
    return threshold, {"oof_candidates": len(pairs), "true_positives": tp,
                       "false_positives": fp, "false_positive_rate": fpr}


def choose(row, p_joint, threshold):
    if len(p_joint) != len(row["ids"]) - 1:
        raise ValueError("probability count does not match alternative layouts")
    if not len(p_joint) or float(np.max(p_joint)) < threshold:
        return 0
    return int(1 + np.argmax(p_joint))


def evaluate_model(rows, model_name, model, threshold, scaler=None):
    details = []
    accepted = []
    truth_classes, predicted_classes = [], []
    for row in rows:
        p = probs(model, row, model_name, scaler)
        altp = p[1:, 0]
        truth = row["y"][1:]
        predicted_classes.extend(np.argmax(p[1:], axis=1).tolist())
        truth_classes.extend(truth.tolist())
        accepted.extend([(float(prob) >= threshold, int(cls))
                         for prob, cls in zip(altp, truth)])
        selected = choose(row, altp, threshold)
        actual = row["actual"]
        selected_joint = bool(selected and row["y"][selected] == 0)
        details.append({"condition": row["meta"]["id"], "app": row["meta"]["app"],
                        "seed": row["meta"]["seed"], "level": row["meta"]["level"],
                        "threshold": float(threshold), "selected_id": selected,
                        "selected_probability": float(altp[selected - 1]) if selected else 0.,
                        "selected_class": int(row["y"][selected]) if selected else 2,
                        "selected_joint_win": selected_joint,
                        "mean_relative_delta": float(actual[selected, 0]),
                        "p99_relative_delta": float(actual[selected, 1]),
                        "cross_host_mb_per_arrival_delta": float(actual[selected, 2]),
                        "alternative_probabilities": altp.tolist(),
                        "alternative_classes": row["y"][1:].tolist()})
    selected = [r for r in details if r["selected_id"] != 0]
    accepted_true = sum(flag and cls == 0 for flag, cls in accepted)
    accepted_false = sum(flag and cls != 0 for flag, cls in accepted)
    total_joint = sum(cls == 0 for cls in truth_classes)
    total_nonjoint = sum(cls != 0 for cls in truth_classes)
    total_tradeoff = sum(cls == 1 for cls in truth_classes)
    accepted_tradeoff = sum(flag and cls == 1 for flag, cls in accepted)
    class_report = {}
    for cls, label in enumerate(("joint_win", "tradeoff", "other")):
        tp = sum(t == cls and p == cls for t, p in zip(truth_classes, predicted_classes))
        fp = sum(t != cls and p == cls for t, p in zip(truth_classes, predicted_classes))
        fn = sum(t == cls and p != cls for t, p in zip(truth_classes, predicted_classes))
        class_report[label] = {"precision": tp / max(1, tp + fp),
                               "recall": tp / max(1, tp + fn),
                               "support": sum(t == cls for t in truth_classes)}
    return {"model": model_name, "validation_lists": len(details),
            "selected_lists": len(selected),
            "selected_joint_wins": sum(x["selected_joint_win"] for x in selected),
            "selected_tradeoffs": sum(x["selected_class"] == 1 for x in selected),
            "selected_other": sum(x["selected_class"] == 2 for x in selected),
            "joint_win_precision": (sum(x["selected_joint_win"] for x in selected) / len(selected)
                                    if selected else 0.),
            "candidate_joint_win_precision": accepted_true / max(1, accepted_true + accepted_false),
            "candidate_joint_win_recall": accepted_true / max(1, total_joint),
            "candidate_nonjoint_false_positive_rate": accepted_false / max(1, total_nonjoint),
            "candidate_tradeoff_accept_rate": accepted_tradeoff / max(1, total_tradeoff),
            "candidate_classification": class_report,
            "defer_rate": 1. - len(selected) / max(1, len(details)),
            "mean_delta_all_lists_pct": 100 * float(np.mean([x["mean_relative_delta"] for x in details])),
            "p99_delta_all_lists_pct": 100 * float(np.mean([x["p99_relative_delta"] for x in details])),
            "cross_host_mb_per_arrival_delta_all_lists": float(np.mean(
                [x["cross_host_mb_per_arrival_delta"] for x in details])),
            "details": details}


def train_and_evaluate():
    torch.set_num_threads(1)
    manifest, rows = load_rows()
    train = [r for r in rows if r["meta"]["split"] == "train"]
    valid = [r for r in rows if r["meta"]["split"] == "validation"]
    if {int(r["meta"]["seed"]) for r in train} != set(TRAIN_SEEDS):
        raise ValueError("training split is missing registered seeds")
    if {int(r["meta"]["seed"]) for r in valid} != set(VALID_SEEDS):
        raise ValueError("validation split is missing registered seeds")
    thresholds_path = OUT / "training-thresholds.json"
    if thresholds_path.exists():
        frozen = json.loads(thresholds_path.read_text())
        graph_threshold, graph_oof = frozen["graph_set"]["value"], frozen["graph_set"]["oof"]
        ridge_threshold, ridge_oof = frozen["feature_ridge"]["value"], frozen["feature_ridge"]["oof"]
    else:
        graph_threshold, graph_oof = train_oof_threshold(train, "graph_set")
        ridge_threshold, ridge_oof = train_oof_threshold(train, "feature_ridge")
        thresholds_path.write_text(json.dumps({
            "graph_set": {"value": graph_threshold, "oof": graph_oof},
            "feature_ridge": {"value": ridge_threshold, "oof": ridge_oof}}, indent=2))
    graph_checkpoint = OUT / "graph_set_jointwin.pt"
    if graph_checkpoint.exists():
        torch.manual_seed(MODEL_SEED)
        graph = CandidatePlacementScorer(width=WIDTH)
        graph.output[-1] = nn.Linear(WIDTH, 3)
        graph.load_state_dict(torch.load(graph_checkpoint, map_location="cpu", weights_only=True)["state_dict"])
        graph.eval()
        graph_meta = {"class_counts": class_weights(train)[1], "epochs": EPOCHS,
                      "width": WIDTH, "seed": MODEL_SEED, "loaded_saved_fit": True}
    else:
        graph, graph_meta = train_graph(train)
    ridge, scaler = fit_ridge(train)
    OUT.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": graph.state_dict(), "width": WIDTH, "epochs": EPOCHS,
                "seed": MODEL_SEED}, OUT / "graph_set_jointwin.pt")
    np.savez(OUT / "feature_logistic_jointwin.npz", mean=scaler.mean_, scale=scaler.scale_,
             coef=ridge.coef_, intercept=ridge.intercept_, classes=ridge.classes_)
    results = [evaluate_model(valid, "graph_set", graph, graph_threshold),
               evaluate_model(valid, "feature_ridge", ridge, ridge_threshold, scaler)]
    payload = {"protocol": "development only; fresh outcome traces; group split by seed",
               "source_manifest_sha256": sha(OUT / "manifest.json"),
               "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALID_SEEDS),
               "joint_material_threshold": MATERIAL, "oof_false_positive_budget": FPR_BUDGET,
               "thresholds": {"graph_set": {"value": graph_threshold, **graph_oof},
                              "feature_ridge": {"value": ridge_threshold, **ridge_oof}},
               "graph_training": graph_meta,
               "models": results, "always_f7": {"selected_lists": 0,
                   "mean_delta_all_lists_pct": 0., "p99_delta_all_lists_pct": 0.}}
    (OUT / "scorer-results.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
    print(json.dumps({k: {q: v for q, v in m.items() if q != "details"}
                      for k, m in zip(("graph_set", "feature_ridge"), results)}, indent=2), flush=True)
    return payload


def seed_existing_training_rows():
    """Copy only the old training cells; never import prior validation rows."""
    src_root = ROOT / "results/host-network/joint-win-classifier/cells"
    dst_root = OUT / "cells"
    dst_root.mkdir(parents=True, exist_ok=True)
    copied = 0
    for app in APPS:
        for seed in (427, 428, 429, 430):
            for level in LEVELS:
                src = src_root / f"{app}.s{seed}.{level}.json"
                if not src.exists():
                    raise FileNotFoundError(src)
                data = json.loads(src.read_text())
                if data["provenance"].get("split") != "train":
                    raise ValueError(f"refusing to reuse non-training outcome: {src.name}")
                dst = dst_root / src.name
                if dst.exists() and dst.read_bytes() != src.read_bytes():
                    raise ValueError(f"destination already contains different data: {dst}")
                if not dst.exists():
                    dst.write_bytes(src.read_bytes())
                    copied += 1
    print(f"SEEDED {copied} earlier training cells; no validation cells imported")
    return copied


def support_by_app_level(rows):
    report = {}
    for split in ("train", "validation"):
        report[split] = {}
        for r in rows:
            if r["meta"]["split"] != split:
                continue
            key = f"{r['meta']['app']}:{r['meta']['level']}"
            counts = report[split].setdefault(key, [0, 0, 0])
            for cls in r["y"][1:]:
                counts[int(cls)] += 1
        report[split] = {key: {"joint_win": value[0], "tradeoff": value[1],
                               "other": value[2]} for key, value in report[split].items()}
    return report


def train_expanded_and_evaluate():
    """Compare CE, pairwise graph/set, and feature-only on new validation seeds."""
    torch.set_num_threads(1)
    _, rows = load_rows()
    train = [r for r in rows if r["meta"]["split"] == "train"]
    valid = [r for r in rows if r["meta"]["split"] == "validation"]
    if {int(r["meta"]["seed"]) for r in train} != set(TRAIN_SEEDS):
        raise ValueError("training split is missing registered seeds")
    if {int(r["meta"]["seed"]) for r in valid} != set(VALID_SEEDS):
        raise ValueError("validation split is missing registered seeds")

    thresholds = {}
    models = {}
    for name, objective in (("graph_set", "cross_entropy"),
                            ("graph_set_pairwise", "within_list_pairwise")):
        threshold, oof = train_oof_threshold(train, name)
        model, meta = train_graph(train, objective=objective)
        models[name] = (model, None, threshold)
        thresholds[name] = {"value": threshold, **oof}
        torch.save({"state_dict": model.state_dict(), "width": WIDTH, "epochs": EPOCHS,
                    "seed": MODEL_SEED, "objective": objective},
                   OUT / f"{name}_expanded.pt")
        meta["oof_folds"] = [list(x) for x in OOF_FOLDS]
        thresholds[name]["training"] = meta

    threshold, oof = train_oof_threshold(train, "feature_ridge")
    ridge, scaler = fit_ridge(train)
    models["feature_ridge"] = (ridge, scaler, threshold)
    thresholds["feature_ridge"] = {"value": threshold, **oof,
                                    "oof_folds": [list(x) for x in OOF_FOLDS]}
    np.savez(OUT / "feature_logistic_expanded.npz", mean=scaler.mean_, scale=scaler.scale_,
             coef=ridge.coef_, intercept=ridge.intercept_, classes=ridge.classes_)
    (OUT / "training-thresholds.json").write_text(json.dumps(thresholds, indent=2))

    reports = []
    for name, (model, model_scaler, model_threshold) in models.items():
        reports.append(evaluate_model(valid, name, model, model_threshold, model_scaler))
    payload = {"protocol": "development only; new validation traces; no formal inference",
               "source_manifest_sha256": sha(OUT / "manifest.json"),
               "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALID_SEEDS),
               "apps": list(APPS), "levels": list(LEVELS),
               "joint_material_threshold": MATERIAL, "oof_false_positive_budget": FPR_BUDGET,
               "thresholds": thresholds, "support_by_app_level": support_by_app_level(rows),
               "models": reports}
    (OUT / "expanded-scorer-results.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
    print(json.dumps({m["model"]: {k: v for k, v in m.items() if k != "details"}
                      for m in reports}, indent=2), flush=True)
    return payload


def train_pairwise_and_evaluate():
    """Exploratory revision: train list-relative joint-win ranking loss."""
    torch.set_num_threads(1)
    manifest, rows = load_rows()
    train = [r for r in rows if r["meta"]["split"] == "train"]
    valid = [r for r in rows if r["meta"]["split"] == "validation"]
    if {int(r["meta"]["seed"]) for r in train} != set(TRAIN_SEEDS):
        raise ValueError("training split is missing registered seeds")
    if {int(r["meta"]["seed"]) for r in valid} != set(VALID_SEEDS):
        raise ValueError("validation split is missing registered seeds")
    name = "graph_set_pairwise"
    threshold, oof = train_oof_threshold(train, name)
    model, meta = train_graph(train, objective="within_list_pairwise")
    result = evaluate_model(valid, name, model, threshold)
    checkpoint = OUT / "graph_set_pairwise_jointwin.pt"
    torch.save({"state_dict": model.state_dict(), "width": WIDTH, "epochs": EPOCHS,
                "seed": MODEL_SEED, "objective": "within_list_pairwise"}, checkpoint)
    payload = {"protocol": "exploratory development-only revision; validation seeds reused from prior diagnostic; not formal evaluation",
               "source_manifest_sha256": sha(OUT / "manifest.json"),
               "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALID_SEEDS),
               "joint_material_threshold": MATERIAL, "oof_false_positive_budget": FPR_BUDGET,
               "threshold": {"value": threshold, **oof}, "training": meta,
               "model": result, "checkpoint": checkpoint.name}
    (OUT / "pairwise-scorer-results.json").write_text(json.dumps(payload, indent=2, allow_nan=False))
    print(json.dumps({k: v for k, v in result.items() if k != "details"}, indent=2), flush=True)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--app", choices=APPS)
    c.add_argument("--seed", type=int, choices=SEEDS)
    c.add_argument("--level", choices=LEVELS)
    c.add_argument("--workers", type=int, default=4)
    sub.add_parser("assemble")
    sub.add_parser("train-evaluate")
    sub.add_parser("train-pairwise")
    sub.add_parser("seed-old-training")
    sub.add_parser("preflight")
    sub.add_parser("train-expanded-evaluate")
    a = parser.parse_args()
    if a.command == "collect":
        if a.app is not None:
            if a.seed is None or a.level is None:
                parser.error("--app requires --seed and --level")
            data = collect_cell(a.app, a.seed, a.level)
            print(f"COLLECTED {cell_id(a.app, a.seed, a.level)} outcomes={len(data['outcomes'])}")
        elif a.seed is not None or a.level is not None:
            parser.error("use --app/--seed/--level together, or omit all three for the full grid")
        else:
            collect_grid(a.workers)
    elif a.command == "assemble":
        m = assemble()
        print(f"ASSEMBLED {m['conditions_complete']}/{m['conditions_expected']} status={m['status']}")
    elif a.command == "train-pairwise":
        train_pairwise_and_evaluate()
    elif a.command == "seed-old-training":
        seed_existing_training_rows()
    elif a.command == "preflight":
        preflight_trace_split()
    elif a.command == "train-expanded-evaluate":
        train_expanded_and_evaluate()
    else:
        train_and_evaluate()


if __name__ == "__main__":
    main()
