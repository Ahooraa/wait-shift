"""Preregistered ExCamera HOST-1 layout-bank and feature-scorer pilot.

One candidate is applied at the first measured F7 re-layout. F7 resumes control
after that intervention. Validation outcomes are never read while fitting or
freezing the feature-only scorer.
"""
from __future__ import annotations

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

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.sim import BUSY, COLD
from dfps.traces import load_counts
from testbed import sebs_scenario
from testbed.diag import host1_outcome_labels as collector
from testbed.diag.host1_jointwin_candidates import _neighborhood, _within_expanded_budget

OUT = ROOT / "results/host-network/excamera-host1-relayout-v1"
APP = "680.excamera"
LEVEL = "medium"  # nominal rho 0.5 in host1_outcome_labels.make_scenario
TRAIN_SEEDS = (900, 901, 902, 903, 904, 905)
VALIDATION_SEEDS = (906, 907, 908, 909)
SEED_META = {
    900: (154, 2586), 901: (193, 6067), 902: (170, 5898),
    903: (161, 8702), 904: (144, 2942), 905: (153, 3858),
    906: (117, 7881), 907: (160, 7997), 908: (53, 8628),
    909: (110, 2811),
}
SEEDS = TRAIN_SEEDS + VALIDATION_SEEDS
N_BINS = 18
MIN_START_GAP_MIN = 60
HORIZON_S = 60.0
P99_GATE = 0.01
CROSS_MB_GATE = 0.05
RIDGE_ALPHA = 1.0
MAX_CANDIDATES = 3
MAX_CELL_S = 45 * 60
FEATURES = ("forecast_cross_host_mb_60s", "projected_max_host_fn_queue_s",
            "replica_edits_vs_f7", "host_edge_locality")
SCRIPT = Path(__file__)


class BankCaptured(Exception):
    pass


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _walk_trace_metadata(obj):
    stack = [obj]
    while stack:
        value = stack.pop()
        if isinstance(value, dict):
            if "trace_row" in value and "trace_offset_min" in value:
                try:
                    yield int(value["trace_row"]), int(value["trace_offset_min"])
                except (TypeError, ValueError):
                    pass
            stack.extend(value.values())
        elif isinstance(value, list):
            stack.extend(value)


def reserve(out: Path = OUT):
    """Verify the fixed split against archived trace metadata, then save it."""
    out.mkdir(parents=True, exist_ok=True)
    dest = out / "trace-reservation.json"
    counts = load_counts("F1", "dev").astype(float)
    selected = []
    for seed in SEEDS:
        rng = np.random.default_rng(seed + 1000)
        found = None
        for _ in range(4000):
            row = int(rng.integers(0, counts.shape[0]))
            offset = int(rng.integers(0, counts.shape[1] - N_BINS))
            segment = counts[row, offset:offset + N_BINS]
            if segment.mean() > 0 and 1.5 <= segment.max() / segment.mean() <= 2.5:
                found = (row, offset, float(segment.max() / segment.mean()))
                break
        if found is None:
            raise RuntimeError(f"Azure segment not found for reserved seed {seed}")
        row, offset, ptm = found
        if (row, offset) != SEED_META[seed]:
            raise ValueError(f"reserved trace metadata changed for seed {seed}: {(row, offset)}")
        selected.append({"seed": seed, "split": "train" if seed in TRAIN_SEEDS else "validation",
                         "trace_row": row, "trace_offset_min": offset,
                         "trace_span_min": N_BINS, "peak_to_mean": ptm})

    # The scan reads result metadata only: it extracts trace-row/offset pairs,
    # never latency, traffic, completion, or model fields.
    names = subprocess.run(["rg", "--no-ignore", "-l", '"trace_row"', "results",
                           "--glob", "*.json"], cwd=ROOT, capture_output=True,
                           text=True, check=False).stdout.splitlines()
    prior = []
    excluded = str(out.relative_to(ROOT)) + "/"
    for name in names:
        if name.startswith(excluded):
            continue
        try:
            obj = json.loads((ROOT / name).read_text())
        except (OSError, json.JSONDecodeError):
            continue
        prior.extend((row, offset, name) for row, offset in _walk_trace_metadata(obj))

    for item in selected:
        for row, offset, source in prior:
            if row == item["trace_row"] and abs(offset - item["trace_offset_min"]) < MIN_START_GAP_MIN:
                raise ValueError(f"seed {item['seed']} overlaps archived trace metadata in {source}")
    for i, first in enumerate(selected):
        for second in selected[i + 1:]:
            if (first["trace_row"] == second["trace_row"] and
                    abs(first["trace_offset_min"] - second["trace_offset_min"]) < MIN_START_GAP_MIN):
                raise ValueError(f"reserved seeds {first['seed']} and {second['seed']} are too close")
    manifest = {"protocol": "excamera-host1-relayout-v1", "metadata_only": True,
                "result_json_files_scanned": len(names), "trace_metadata_references": len(prior),
                "min_same_row_start_gap_min": MIN_START_GAP_MIN,
                "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALIDATION_SEEDS),
                "segments": selected}
    temp = dest.with_suffix(".tmp")
    temp.write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
    temp.replace(dest)
    return manifest


def _matrix(layout):
    value = np.asarray(layout, dtype=int)
    if value.ndim != 2 or (value < 0).any():
        raise ValueError("invalid layout")
    return value


def observable_features(observation, layout):
    """Past-only layout features: host traffic, queue pressure, edits, locality."""
    x = _matrix(layout)
    target = _matrix(observation["target_layout"])
    current = _matrix(observation["current_layout"])
    hosts = np.asarray(observation["node_to_machine"], dtype=int)
    groups = sorted(set(hosts.tolist()))
    functions = observation["functions"]
    workflows = observation["workflows"]
    counts = x.sum(axis=0)
    host_counts = np.asarray([[x[hosts == h, f].sum() for f in range(x.shape[1])]
                              for h in groups], dtype=float)
    host_fraction = np.divide(host_counts, counts[None, :], out=np.zeros_like(host_counts),
                              where=counts[None, :] > 0)

    cross_mb_per_s = 0.0
    weighted_locality = 0.0
    total_edge_rate_mb = 0.0
    for wf in workflows:
        rate = float(wf["rate"])
        task_functions = [int(f) for f in wf["functions"]]
        for u, v, size in wf["edges"]:
            producer, consumer = task_functions[int(u)], task_functions[int(v)]
            mb_rate = rate * float(size)
            if counts[producer] and counts[consumer]:
                same_host = float(np.dot(host_fraction[:, producer], host_fraction[:, consumer]))
            else:
                same_host = 0.0
            same_host = min(1.0, max(0.0, same_host))
            cross_mb_per_s += mb_rate * (1.0 - same_host)
            weighted_locality += mb_rate * same_host
            total_edge_rate_mb += mb_rate

        # Root input states originate uniformly over the configured logical
        # nodes in this workload. Include them in the host-crossing forecast.
        child_tasks = {int(v) for _, v, _ in wf["edges"]}
        roots = [i for i in range(len(task_functions)) if i not in child_tasks]
        origin_fraction = np.asarray([np.count_nonzero(hosts == h) for h in groups], dtype=float)
        origin_fraction /= max(float(origin_fraction.sum()), 1.0)
        input_mb = float(wf.get("input_mb", 0.0))
        for task in roots:
            f = task_functions[task]
            if counts[f]:
                same_host = float(np.dot(origin_fraction, host_fraction[:, f]))
                cross_mb_per_s += rate * input_mb * (1.0 - same_host)

    # Estimate per-host/function work using only the captured queues, sanitized
    # busy/cold durations, nominal service times, past-only task rates, and the
    # candidate host replica counts.
    queue_counts = np.asarray(observation["queues"], dtype=float)
    backlog = np.zeros_like(host_counts)
    for node, queue_row in enumerate(queue_counts):
        hidx = groups.index(int(hosts[node]))
        for f, qcount in enumerate(queue_row):
            backlog[hidx, f] += float(qcount) * float(functions[f][0])
    for node, tokens in enumerate(observation["containers"]):
        hidx = groups.index(int(hosts[node]))
        for token in tokens:
            f, state, remaining = int(token[0]), int(token[1]), float(token[2])
            if state in (BUSY, COLD):
                backlog[hidx, f] += max(0.0, remaining)
    fn_rate = np.asarray([float(f[3]) for f in functions])
    projected = 0.0
    for hidx in range(len(groups)):
        for f in range(x.shape[1]):
            nrep = host_counts[hidx, f]
            total = counts[f]
            incoming = fn_rate[f] * HORIZON_S * float(functions[f][0])
            share = nrep / total if total else 0.0
            work = backlog[hidx, f] + incoming * share
            if nrep > 0:
                wait = work / nrep
            elif work > 0:
                # Capacity removed from a host leaves observed work to be
                # transferred or queued elsewhere; penalize it explicitly.
                wait = work / max(float(total), 1.0) + work
            else:
                wait = 0.0
            projected = max(projected, wait)

    edits = int(np.abs(x - target).sum() // 2)
    locality = weighted_locality / total_edge_rate_mb if total_edge_rate_mb > 0 else 0.0
    return np.asarray([cross_mb_per_s * HORIZON_S, projected, float(edits), locality], dtype=float)


def _candidate_bank(sim, current, target, wf_rate, fn_rate, decision_number):
    generation_started = time.perf_counter()
    current, target = _matrix(current), _matrix(target)
    observation = collector.observed_state(sim, current, target, wf_rate, fn_rate)
    base_feature = observable_features(observation, target)
    neighbors = _neighborhood(target, current, sim.sc.fw, sim.sc.ecc)
    alternatives = []
    seen = {tuple(target.ravel())}
    for layout, operation in neighbors:
        layout = _matrix(layout)
        key = tuple(layout.ravel())
        if key in seen:
            continue
        if not _within_expanded_budget(layout, target, current, sim.sc.fw, sim.sc.ecc):
            raise ValueError("candidate generator returned an infeasible layout")
        seen.add(key)
        alternatives.append({"layout": layout, "operation": operation,
                             "features": observable_features(observation, layout)})
    candidates = [{"id": 0, "source": "f7", "layout": target.tolist(),
                   "features": base_feature.tolist(), "operation": "keep"}]
    candidate_by_layout = {tuple(target.ravel()): 0}
    if alternatives:
        cross_scale = max(float(max(a["features"][0] for a in alternatives)), 1e-9)
        queue_scale = max(float(max(a["features"][1] for a in alternatives)), 1e-9)
        winners = [
            ("host_locality", min(alternatives, key=lambda a: (a["features"][0], tuple(a["layout"].ravel())))),
            ("queue_pressure", min(alternatives, key=lambda a: (a["features"][1], tuple(a["layout"].ravel())))),
            ("joint_feature", min(alternatives, key=lambda a: (a["features"][0] / cross_scale +
                                                                 a["features"][1] / queue_scale,
                                                                 tuple(a["layout"].ravel())))),
        ]
        for source, winner in winners:
            layout = winner["layout"]
            key = tuple(layout.ravel())
            if key in candidate_by_layout:
                candidates[candidate_by_layout[key]].setdefault("sources", []).append(source)
                continue
            cid = len(candidates)
            candidate_by_layout[key] = cid
            candidates.append({"id": cid, "source": source, "sources": [source],
                               "layout": layout.tolist(), "features": winner["features"].tolist(),
                               "operation": winner["operation"]})
    if len(candidates) > MAX_CANDIDATES + 1:
        raise ValueError("candidate bank exceeded registered size")
    return {"observation": observation, "current": current.tolist(), "target": target.tolist(),
            "decision_number": int(decision_number), "decision_time": float(sim.now),
            "decision_hash": sim._hash.hexdigest(), "candidates": candidates,
            "candidate_generation": {"feasible_neighborhood": len(neighbors),
                                     "distinct_candidates": len(candidates) - 1,
                                     "max_alternatives": MAX_CANDIDATES,
                                     "generator": "deterministic single-replica moves and reciprocal swaps",
                                     "generation_s": time.perf_counter() - generation_started,
                                     "feature_names": list(FEATURES)}}


def _validate_candidate_layout(layout, target, current, weights, capacity):
    if not _within_expanded_budget(layout, target, current, weights, capacity):
        raise ValueError("candidate violates per-function counts, capacity or registered edit budget")


def capture_bank(seed: int):
    if seed not in SEEDS:
        raise ValueError("seed is outside the preregistered split")
    sim, adj = collector.init_sim(APP, seed, LEVEL)
    captured, seen = {}, 0

    def record(s, current, target, wf_rate, fn_rate, actions):
        nonlocal seen
        seen += 1
        if target is None or s.now < s.warmup - 1e-9:
            return
        collector.validate_actions(current, target, actions, s.sc.fw, s.sc.ecc)
        captured.update(_candidate_bank(s, current, target, wf_rate, fn_rate, seen))
        captured["actions"] = actions
        raise BankCaptured

    adj.placement_recorder = record
    try:
        sim.run()
    except BankCaptured:
        pass
    if not captured:
        raise ValueError("F7 did not reach a measured scheduled re-layout")
    captured["arrival_hash"] = collector.digest_arrivals(sim)
    captured["provenance"] = {"app": APP, "seed": seed, "level": LEVEL,
                               "split": "train" if seed in TRAIN_SEEDS else "validation",
                               "capacity_model": sim.sc.meta["capacity_model"],
                               "network_model": sim.sc.meta.get("network_model"),
                               "rho_nominal": float(sim.sc.meta["rho"]),
                               "rho_effective": float(sim.sc.meta["rho_effective"]),
                               "trace_row": int(sim.sc.meta["trace_row"]),
                               "trace_offset_min": int(sim.sc.meta["trace_offset_min"]),
                               "trace_span_min": N_BINS,
                               "weights": sim.sc.fw.tolist(),
                               "script_sha256": sha(ROOT / SCRIPT)}
    expected = SEED_META[seed]
    if (captured["provenance"]["trace_row"], captured["provenance"]["trace_offset_min"]) != expected:
        raise ValueError(f"run trace differs from metadata reservation for seed {seed}")
    return captured


def _seed_path(seed, split, out=OUT):
    return out / split / f"{APP}.s{seed}.json"


def _write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def _verify_unmodified_f7(app, seed, level, instrumented_result, expected_arrival_hash,
                          timeout_s=MAX_CELL_S):
    """Require no-change instrumentation to reproduce stock F7 exactly."""
    sim, _ = collector.init_sim(app, seed, level)
    sim.track_res = True
    signal.alarm(max(1, int(timeout_s)))
    try:
        control = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if collector.digest_arrivals(sim) != expected_arrival_hash:
        raise ValueError("unmodified F7 control arrival hash mismatch")
    fields = ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
              "p50_makespan", "p99_makespan", "event_hash")
    mismatches = [key for key in fields if control.get(key) != instrumented_result["metrics"].get(key)]
    for key in ("same_host_mb", "cross_host_mb", "relocated_mb"):
        if control.get("resources", {}).get(key) != instrumented_result.get("resources", {}).get(key):
            mismatches.append(f"resources.{key}")
    if mismatches:
        raise ValueError(f"instrumented F7 no-change control differs from stock F7: {mismatches}")
    return {"passed": True, "event_hash": control["event_hash"],
            "checked_fields": list(fields) + ["resources.same_host_mb",
            "resources.cross_host_mb", "resources.relocated_mb"]}


def _run_outcomes(seed, split, out=OUT):
    path = _seed_path(seed, split, out)
    partial = path.with_suffix(".part.json")
    if path.exists():
        return json.loads(path.read_text())
    if partial.exists():
        data = json.loads(partial.read_text())
    elif split == "validation":
        frozen_bank = out / "validation-inputs" / f"{APP}.s{seed}.json"
        if not frozen_bank.exists():
            raise FileNotFoundError("validation candidate bank must be frozen before outcomes")
        data = json.loads(frozen_bank.read_text())
    else:
        data = capture_bank(seed)
    if data["provenance"]["split"] != split:
        raise ValueError("seed split mismatch")
    if data["provenance"].get("script_sha256") != sha(ROOT / SCRIPT):
        raise ValueError("experiment code changed after partial result was written")
    if split == "validation":
        frozen_bank = json.loads((out / "validation-inputs" / f"{APP}.s{seed}.json").read_text())
        bank_fields = ("observation", "current", "target", "decision_number", "decision_hash",
                       "arrival_hash", "candidates", "provenance")
        if any(data.get(key) != frozen_bank.get(key) for key in bank_fields):
            raise ValueError("validation outcome bank differs from the bank used to freeze selection")
    outcomes = data.setdefault("outcomes", {})
    for candidate in data["candidates"]:
        cid = str(candidate["id"])
        if cid in outcomes:
            continue
        started = time.perf_counter()
        signal.alarm(MAX_CELL_S)
        try:
            result = collector.simulate_candidate(
                APP, seed, LEVEL, data, candidate,
                layout_validator=_validate_candidate_layout)
        finally:
            signal.alarm(0)
        metrics = result["metrics"]
        elapsed = time.perf_counter() - started
        remaining_s = MAX_CELL_S - elapsed
        control_parity = None
        if int(candidate["id"]) == 0:
            if remaining_s <= 0:
                raise TimeoutError("F7 parity replay exceeded the 45-minute cell limit")
            control_parity = _verify_unmodified_f7(
                APP, seed, LEVEL, result, data["arrival_hash"], timeout_s=remaining_s)
        outcome = {"candidate_id": int(candidate["id"]), "metrics": metrics,
                   "resources": result["resources"], "eligible": bool(result["eligible_for_training"]),
                   "request_makespans_s": result.get("request_makespans_s", []),
                   "control_parity": control_parity,
                   "wall_s": float(time.perf_counter() - started),
                   "candidate_relayout_history": result["relayout_history"],
                   "same_node_handoff_mb": result["same_node_handoff_mb"],
                   "cold_starts_total": result["cold_starts_total"],
                   "creations_including_initial": result["creations_including_initial"]}
        outcomes[cid] = outcome
        _write_json(partial, data)
        print(f"{split.upper()} seed={seed} candidate={cid} "
              f"completed={metrics['n_completed']}/{metrics['n_arrived']}", flush=True)
    if set(outcomes) != {str(c["id"]) for c in data["candidates"]}:
        raise ValueError("candidate outcome set is incomplete")
    partial.replace(path)
    return data


def _collect_seeds(seeds, split, workers=4, out=OUT):
    errors = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run_outcomes, seed, split, out): seed for seed in seeds}
        for future in as_completed(futures):
            seed = futures[future]
            try:
                future.result()
                print(f"DONE {split} seed={seed}", flush=True)
            except Exception as exc:
                errors.append({"seed": seed, "error": type(exc).__name__, "message": str(exc)})
                print(f"FAILED {split} seed={seed}: {type(exc).__name__}: {exc}", flush=True)
    if errors:
        _write_json(out / f"{split}-status.json", {"expected": len(seeds), "errors": errors})
        raise RuntimeError(f"{len(errors)} {split} seed(s) failed")
    _write_json(out / f"{split}-status.json", {"expected": len(seeds), "done": len(seeds), "errors": []})


def _paired_targets(data):
    outcomes = data["outcomes"]
    base = outcomes["0"]
    if not base["eligible"]:
        return {}
    bmean = float(base["metrics"]["p99_makespan"])
    bcross = float(base["resources"]["cross_host_mb"]) / max(1, int(base["metrics"]["n_completed"]))
    if bmean <= 0 or bcross <= 0:
        raise ValueError("baseline P99 and cross-host MB/workflow must be positive")
    rows = {}
    for candidate in data["candidates"]:
        cid = str(candidate["id"])
        outcome = outcomes[cid]
        if not outcome["eligible"]:
            continue
        cmean = float(outcome["metrics"]["p99_makespan"])
        ccross = float(outcome["resources"]["cross_host_mb"]) / max(
            1, int(outcome["metrics"]["n_completed"]))
        rows[cid] = np.asarray([cmean / bmean - 1.0, ccross / bcross - 1.0], dtype=float)
    return rows


def freeze_scorer(out=OUT):
    rows, source_hashes = [], {}
    for seed in TRAIN_SEEDS:
        path = _seed_path(seed, "train", out)
        data = json.loads(path.read_text())
        if data.get("provenance", {}).get("script_sha256") != sha(ROOT / SCRIPT):
            raise ValueError(f"training code hash mismatch for seed {seed}")
        if not data.get("outcomes", {}).get("0", {}).get("control_parity", {}).get("passed"):
            raise ValueError(f"stock F7 parity gate missing for training seed {seed}")
        source_hashes[path.name] = sha(path)
        labels = _paired_targets(data)
        base_feature = np.asarray(data["candidates"][0]["features"], dtype=float)
        for candidate in data["candidates"][1:]:
            cid = str(candidate["id"])
            if cid not in labels:
                continue
            feature = np.asarray(candidate["features"], dtype=float)
            rows.append((feature - base_feature, labels[cid]))
    if len(rows) < 8:
        raise ValueError(f"only {len(rows)} complete training candidate pairs; need at least 8")
    x = np.stack([r[0] for r in rows])
    y = np.stack([r[1] for r in rows])
    scale = np.std(x, axis=0)
    scale[scale < 1e-9] = 1.0
    z = x / scale[None, :]
    coef = np.linalg.solve(z.T @ z + RIDGE_ALPHA * np.eye(z.shape[1]), z.T @ y)
    model = {"protocol": "excamera-host1-relayout-v1", "model": "feature-only multi-target ridge",
             "features": list(FEATURES), "targets": ["relative_p99", "relative_cross_host_mb_per_workflow"],
             "train_seeds": list(TRAIN_SEEDS), "validation_seeds": list(VALIDATION_SEEDS),
             "ridge_alpha": RIDGE_ALPHA, "feature_scale": scale.tolist(), "coefficients": coef.tolist(),
             "p99_joint_threshold": -P99_GATE, "cross_host_joint_threshold": -CROSS_MB_GATE,
             "candidate_choice": "qualify on both thresholds; lowest predicted P99; then lowest predicted traffic; then ID",
             "training_pairs": len(rows), "training_file_sha256": source_hashes,
             "script_sha256": sha(ROOT / SCRIPT)}
    _write_json(out / "feature-scorer-frozen.json", model)
    (out / "feature-scorer-frozen.sha256").write_text(sha(out / "feature-scorer-frozen.json") + "\n")
    print(json.dumps({"frozen": str(out / "feature-scorer-frozen.json"),
                      "pairs": len(rows), "feature_scale": scale.tolist()}, indent=2), flush=True)
    return model


def _select(model, candidates):
    scale = np.asarray(model["feature_scale"], dtype=float)
    coef = np.asarray(model["coefficients"], dtype=float)
    base = np.asarray(candidates[0]["features"], dtype=float)
    prediction = {0: [0.0, 0.0]}
    for c in candidates[1:]:
        delta = (np.asarray(c["features"], dtype=float) - base) / scale
        prediction[int(c["id"])] = (delta @ coef).tolist()
    eligible = [c for c in candidates[1:]
                if prediction[int(c["id"])][0] <= -P99_GATE and
                prediction[int(c["id"])][1] <= -CROSS_MB_GATE]
    selected = (min(eligible, key=lambda c: (prediction[int(c["id"])][0],
                                              prediction[int(c["id"])][1], int(c["id"])))
                if eligible else candidates[0])
    return int(selected["id"]), prediction


def evaluate_validation(workers=4, out=OUT):
    model_path = out / "feature-scorer-frozen.json"
    model = json.loads(model_path.read_text())
    if model.get("train_seeds") != list(TRAIN_SEEDS):
        raise ValueError("frozen scorer training split mismatch")
    if model.get("script_sha256") != sha(ROOT / SCRIPT):
        raise ValueError("experiment code changed after the scorer was frozen")
    input_dir = out / "validation-inputs"
    input_dir.mkdir(parents=True, exist_ok=True)
    banks = {}
    for seed in VALIDATION_SEEDS:
        path = input_dir / f"{APP}.s{seed}.json"
        if path.exists():
            bank = json.loads(path.read_text())
        else:
            bank = capture_bank(seed)
            _write_json(path, bank)
        if bank["provenance"]["split"] != "validation":
            raise ValueError("validation input split mismatch")
        banks[seed] = bank
    selections = {}
    for seed, bank in banks.items():
        selected, prediction = _select(model, bank["candidates"])
        selections[str(seed)] = {"selected_candidate_id": selected,
                                 "prediction_by_candidate": prediction,
                                 "bank_sha256": sha(input_dir / f"{APP}.s{seed}.json")}
    frozen_selection = {"protocol": "excamera-host1-relayout-v1",
                        "model_sha256": sha(model_path), "seeds": selections,
                        "selection_frozen_before_validation_outcomes": True}
    selection_path = out / "validation-selection-frozen.json"
    if selection_path.exists():
        existing = json.loads(selection_path.read_text())
        if existing != frozen_selection:
            raise ValueError("validation choices changed after freeze")
    else:
        _write_json(selection_path, frozen_selection)

    # Only after the frozen selection file exists are validation outcomes run.
    _collect_seeds(VALIDATION_SEEDS, "validation", workers, out)
    return report(out)


def _joint(outcome, baseline):
    if not outcome["eligible"] or not baseline["eligible"]:
        return False, None, None
    p99 = float(outcome["metrics"]["p99_makespan"])
    p99_base = float(baseline["metrics"]["p99_makespan"])
    cross = float(outcome["resources"]["cross_host_mb"]) / int(outcome["metrics"]["n_completed"])
    cross_base = float(baseline["resources"]["cross_host_mb"]) / int(baseline["metrics"]["n_completed"])
    dp, dc = p99 / p99_base - 1.0, cross / cross_base - 1.0
    return dp <= -P99_GATE and dc <= -CROSS_MB_GATE, dp, dc


def report(out=OUT):
    model_path = out / "feature-scorer-frozen.json"
    selection_path = out / "validation-selection-frozen.json"
    if not model_path.exists() or not selection_path.exists():
        raise FileNotFoundError("freeze training scorer and validation choices first")
    selections = json.loads(selection_path.read_text())["seeds"]
    train_rows = []
    for seed in TRAIN_SEEDS:
        data = json.loads(_seed_path(seed, "train", out).read_text())
        baseline = data["outcomes"]["0"]
        joint_ids = []
        for candidate in data["candidates"][1:]:
            joint, _, _ = _joint(data["outcomes"][str(candidate["id"])], baseline)
            if joint:
                joint_ids.append(int(candidate["id"]))
        train_rows.append({"seed": seed, "trace_row": data["provenance"]["trace_row"],
                           "trace_offset_min": data["provenance"]["trace_offset_min"],
                           "candidate_count": len(data["candidates"]),
                           "joint_candidate_ids": joint_ids,
                           "f7_p99_s": baseline["metrics"]["p99_makespan"],
                           "f7_mean_s": baseline["metrics"]["avg_makespan"],
                           "f7_cross_host_mb_per_workflow": baseline["resources"]["cross_host_mb"] /
                               max(1, int(baseline["metrics"]["n_completed"])),
                           "n_arrived": baseline["metrics"]["n_arrived"],
                           "n_completed": baseline["metrics"]["n_completed"],
                           "n_unfinished": baseline["metrics"]["n_unfinished"]})
    rows, opportunities, selected_wins, misses = [], 0, 0, 0
    for seed in VALIDATION_SEEDS:
        data = json.loads(_seed_path(seed, "validation", out).read_text())
        outcomes = data["outcomes"]
        baseline = outcomes["0"]
        if not baseline["eligible"]:
            rows.append({"seed": seed, "status": "incomplete F7 baseline"})
            continue
        material = []
        for candidate in data["candidates"][1:]:
            outcome = outcomes[str(candidate["id"])]
            joint, dp, dc = _joint(outcome, baseline)
            if joint:
                material.append(int(candidate["id"]))
        opportunity = bool(material)
        opportunities += int(opportunity)
        selected_id = int(selections[str(seed)]["selected_candidate_id"])
        selected = outcomes[str(selected_id)]
        selected_joint, selected_dp, selected_dc = _joint(selected, baseline)
        selected_wins += int(selected_joint)
        misses += int(opportunity and not selected_joint)
        n = int(baseline["metrics"]["n_completed"])
        rows.append({"seed": seed, "status": "complete" if selected["eligible"] else "incomplete",
                     "f7_p99_s": baseline["metrics"]["p99_makespan"],
                     "f7_mean_s": baseline["metrics"]["avg_makespan"],
                     "f7_p50_s": baseline["metrics"]["p50_makespan"],
                     "selected_id": selected_id,
                     "selected_mean_s": selected["metrics"]["avg_makespan"],
                     "selected_p50_s": selected["metrics"]["p50_makespan"],
                     "selected_p99_s": selected["metrics"]["p99_makespan"],
                     "selected_cross_host_mb_per_workflow": selected["resources"]["cross_host_mb"] / max(n, 1),
                     "f7_cross_host_mb_per_workflow": baseline["resources"]["cross_host_mb"] / max(n, 1),
                     "selected_same_host_mb_per_workflow": selected["resources"]["same_host_mb"] / max(n, 1),
                     "f7_same_host_mb_per_workflow": baseline["resources"]["same_host_mb"] / max(n, 1),
                     "selected_relocated_mb_per_workflow": selected["resources"]["relocated_mb"] / max(n, 1),
                     "f7_relocated_mb_per_workflow": baseline["resources"]["relocated_mb"] / max(n, 1),
                     "selected_p99_relative_delta": selected_dp,
                     "selected_cross_host_relative_delta": selected_dc,
                     "measured_joint_candidate_ids": material,
                     "selected_is_joint_win": selected_joint,
                     "best_candidate_ids": material,
                     "n_arrived": baseline["metrics"]["n_arrived"],
                     "n_completed": baseline["metrics"]["n_completed"],
                     "n_unfinished": baseline["metrics"]["n_unfinished"],
                     "candidate_count": len(data["candidates"]),
                     "candidate_generation": data["candidate_generation"],
                     "selected_edit_count": data["candidates"][selected_id].get("features", [0, 0, 0])[2],
                     "cross_host_mb_f7": baseline["resources"]["cross_host_mb"],
                     "same_host_mb_f7": baseline["resources"]["same_host_mb"],
                     "relocated_mb_f7": baseline["resources"]["relocated_mb"]})
    if len(rows) != len(VALIDATION_SEEDS):
        raise ValueError("validation report has missing seed rows")
    if opportunities >= 3 and misses >= 2:
        decision = "advance_to_graph_set_candidate_scorer"
    elif opportunities < 3:
        decision = "stop_current_candidate_neighborhood"
    else:
        decision = "retain_simple_scorer_no_transformer_evidence"
    payload = {"protocol": "excamera-host1-relayout-v1", "split": "fresh development train and validation",
               "p99_material_threshold": -P99_GATE,
               "cross_host_mb_per_workflow_material_threshold": -CROSS_MB_GATE,
               "validation_traces": len(VALIDATION_SEEDS), "candidate_opportunity_traces": opportunities,
               "feature_scorer_joint_wins": selected_wins, "feature_scorer_missed_opportunities": misses,
               "decision": decision, "training_seeds": train_rows, "validation_seeds": rows,
               "model_sha256": sha(model_path), "selection_sha256": sha(selection_path),
               "no_transformer_training_performed": True, "formal_evaluation_opened": False}
    _write_json(out / "report.json", payload)
    lines = ["# ExCamera HOST-1 re-layout scorer pilot", "",
             "Development-only; first measured re-layout intervention, then F7 resumes. ",
             "Validation labels were opened only after the feature scorer and choices were frozen.", "",
             "## Training outcomes", "",
             "| Seed | Candidate count | Joint-win candidate IDs | F7 P99 (s) | F7 mean (s) | Cross-host MB/workflow | Completed/arrived |",
             "|---:|---:|---|---:|---:|---:|---:|"]
    for row in train_rows:
        lines.append(f"| {row['seed']} | {row['candidate_count']} | {row['joint_candidate_ids']} | "
                     f"{row['f7_p99_s']:.3f} | {row['f7_mean_s']:.3f} | "
                     f"{row['f7_cross_host_mb_per_workflow']:.3f} | "
                     f"{row['n_completed']}/{row['n_arrived']} |")
    lines += ["", "## Frozen scorer on validation traces", "",
             f"Decision: **{decision}**. Joint candidate availability: {opportunities}/4 validation traces; "
             f"feature scorer selected a joint win on {selected_wins}/4; missed {misses} available opportunities.", "",
             "| Seed | F7 P99 (s) | Selected ID | Selected P99 (s) | Cross-host MB/workflow | ΔP99 | Δcross-host | Joint candidate IDs | Completed/arrived |",
             "|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
    for row in rows:
        if row.get("status") != "complete":
            lines.append(f"| {row['seed']} | n/a | n/a | n/a | n/a | n/a | n/a | — | incomplete baseline |")
            continue
        lines.append(f"| {row['seed']} | {row['f7_p99_s']:.3f} | {row['selected_id']} | "
                     f"{row['selected_p99_s']:.3f} | {row['selected_cross_host_mb_per_workflow']:.3f} | "
                     f"{row['selected_p99_relative_delta']:+.2%} | {row['selected_cross_host_relative_delta']:+.2%} | "
                     f"{row['measured_joint_candidate_ids']} | {row['n_completed']}/{row['n_arrived']} |")
    lines += ["", "P99 and cross-host MB are co-primary. Mean, P50, same-host MB, relocation MB, edit count, "
              "and decision time remain diagnostics. This pilot does not establish a Graph–Set benefit or a formal result."]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:8]), flush=True)
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("reserve", "train", "freeze", "evaluate", "report"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    if args.command == "reserve":
        print(json.dumps(reserve(args.out), indent=2), flush=True)
    elif args.command == "train":
        reservation = json.loads((args.out / "trace-reservation.json").read_text())
        if reservation["train_seeds"] != list(TRAIN_SEEDS):
            raise ValueError("missing or mismatched metadata-only reservation")
        _collect_seeds(TRAIN_SEEDS, "train", args.workers, args.out)
    elif args.command == "freeze":
        freeze_scorer(args.out)
    elif args.command == "evaluate":
        evaluate_validation(args.workers, args.out)
    else:
        report(args.out)


if __name__ == "__main__":
    main()
