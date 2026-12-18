"""Consumed-trace separability and bounded placement-headroom diagnostics.

This runner only uses already-consumed training windows. It does not train a
model, touch held-out seeds, or reserve/open new Azure source windows.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import signal
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
for _key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_key, "1")

from dfps.sim import BUSY
from dfps.traces import load_counts
from testbed.diag import host1_outcome_labels as old
from testbed.diag import placement_search_probe as search
from testbed.diag.outcome_window_replay import MANIFEST as WINDOW_MANIFEST, OUT as WINDOW_OUT

OUT = WINDOW_OUT / "near-boundary"
DECISIONS = (1, 4, 8, 12)
EXPECTED_TIMES = {1: 12.0, 4: 192.0, 8: 432.0, 12: 672.0}
SELECTION_SEED = 20261213
SEARCH_BUDGET = 12
CEILING_STARTS = 5
CEILING_PER_START = 20
SEQUENCE_DECISIONS = 4
SEQUENCE_BUDGET = 12  # includes the explicit keep/F7 action


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def canon_hash(value) -> str:
    return sha_bytes(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                allow_nan=False).encode())


def atomic_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def rank(tag: str, *parts) -> str:
    return sha_bytes(("near-boundary-v1|" + tag + "|" + "|".join(map(str, parts))).encode())


def bank_path(app: str, seed: int, decision: int) -> Path:
    return WINDOW_OUT / "training" / f"{app}.s{seed}.d{decision}.json"


def read_bank(app: str, seed: int, decision: int, demand: str, *, check_manifest=True):
    path = bank_path(app, seed, decision)
    data = json.loads(path.read_text())
    bank = data["bank"]
    prov = bank["provenance"]
    if prov.get("app") != app or int(prov.get("seed")) != seed or prov.get("demand") != demand:
        raise ValueError(f"Bank provenance mismatch: {path.name}")
    if prov.get("split") != "training":
        raise ValueError(f"Non-training bank refused: {path.name}")
    if int(bank.get("decision_number", -1)) != decision:
        raise ValueError(f"Decision number mismatch: {path.name}")
    if not np.array_equal(np.asarray(bank["candidates"][0]["layout"], dtype=int),
                          np.asarray(bank["target"], dtype=int)):
        raise ValueError(f"Candidate 0 is not the F7 proposal: {path.name}")
    f7 = next((x for x in data["outcomes"] if int(x["candidate_id"]) == 0), None)
    if f7 is None or not f7.get("eligible_for_training"):
        raise ValueError(f"Complete F7 outcome absent: {path.name}")
    if check_manifest:
        manifest = json.loads(WINDOW_MANIFEST.read_text())
        w = next((x for x in manifest["windows"] if int(x["seed"]) == seed), None)
        if not w or w.get("split") != "training" or w.get("demand") != demand:
            raise ValueError(f"Seed is not a registered training window: {seed}")
        if (int(prov["trace_row"]) != int(w["trace_row"])
                or int(prov["trace_offset_min"]) != int(w["trace_offset_min"])):
            raise ValueError(f"Bank source window differs from manifest: {path.name}")
    return data, bank, f7


def _choose_state_for_seed(app, seed, demand, tag):
    options = [(seed, demand, d) for d in DECISIONS]
    return min(options, key=lambda x: rank(tag, *x))


def make_selection():
    manifest = json.loads(WINDOW_MANIFEST.read_text())
    training = [w for w in manifest["windows"] if w.get("split") == "training"]
    by_seed = {int(w["seed"]): w for w in training}
    mr_windows = [w for w in training if w["demand"] in ("medium", "high")]
    if len(mr_windows) != 16 or sum(w["demand"] == "medium" for w in mr_windows) != 8:
        raise ValueError("Expected eight medium and eight high consumed training windows")

    # All 16 medium/high traces contribute their first state; nine traces add
    # one later state selected by a hash of metadata only.
    mr_states = [(int(w["seed"]), w["demand"], 1) for w in mr_windows]
    later = [(int(w["seed"]), w["demand"], d) for w in mr_windows for d in (4, 8, 12)]
    later.sort(key=lambda x: rank("step3-later", *x))
    used = set()
    extra = []
    for state in later:
        if state[0] in used:
            continue
        extra.append(state)
        used.add(state[0])
        if len(extra) == 9:
            break
    mr_states += extra
    if len(mr_states) != 25:
        raise ValueError("Could not construct exactly 25 distinct saved decision states")

    # Five unique traces, fixed 2 medium + 3 high, with decision time chosen
    # from metadata-only hash ordering.
    ceiling_states = []
    for demand, quota in (("medium", 2), ("high", 3)):
        candidates = [w for w in mr_windows if w["demand"] == demand]
        candidates.sort(key=lambda w: rank("step4a-trace", w["seed"], demand))
        for w in candidates[:quota]:
            ceiling_states.append(_choose_state_for_seed(
                "660.map-reduce", int(w["seed"]), demand, "step4a-decision"))

    # Two distinct sequence traces, one medium and one high.
    sequence_traces = []
    for demand in ("medium", "high"):
        candidates = [w for w in mr_windows if w["demand"] == demand]
        w = min(candidates, key=lambda z: rank("step4b-trace", z["seed"], demand))
        sequence_traces.append({"seed": int(w["seed"]), "demand": demand})

    # One medium and two high ExCamera training states, from distinct traces.
    ex_windows = [w for w in training if w["demand"] in ("medium", "high")]
    ex_states = []
    for demand, quota in (("medium", 1), ("high", 2)):
        group = [w for w in ex_windows if w["demand"] == demand]
        group.sort(key=lambda w: rank("step4c-trace", w["seed"], demand))
        for w in group[:quota]:
            ex_states.append(_choose_state_for_seed(
                "680.excamera", int(w["seed"]), demand, "step4c-decision"))

    def describe(app, state):
        seed, demand, decision = state
        _, bank, f7 = read_bank(app, seed, decision, demand)
        prov = bank["provenance"]
        return {"app": app, "seed": seed, "demand": demand, "decision": decision,
                "trace_row": int(prov["trace_row"]),
                "trace_offset_min": int(prov["trace_offset_min"]),
                "bank_relpath": str(bank_path(app, seed, decision).relative_to(ROOT)),
                "bank_sha256": sha_file(bank_path(app, seed, decision)),
                "f7_p99_s": float(f7["metrics"]["p99_makespan"]),
                "f7_event_hash": f7["metrics"]["event_hash"],
                "f7_completed": int(f7["metrics"]["n_completed"]) }

    states3 = [describe("660.map-reduce", s) for s in mr_states]
    ceiling = [describe("660.map-reduce", s) for s in ceiling_states]
    ex = [describe("680.excamera", s) for s in ex_states]
    seq = []
    for t in sequence_traces:
        rows = [describe("660.map-reduce", (t["seed"], t["demand"], d)) for d in DECISIONS]
        seq.append({**t, "states": rows})

    counts = load_counts("F1", "dev")
    counts_blob = np.ascontiguousarray(counts).tobytes()
    registrations = {
        "schema": 1,
        "study": "near-boundary-resolution-ceiling-probe",
        "prepared_on": "2026-12-13",
        "status": "frozen-before-new-replays",
        "data_scope": "Previously consumed training windows only; no new Azure windows reserved or opened.",
        "selection_rule": {
            "step3": "All 16 medium/high MapReduce training windows at decision 1, plus the first hash-ranked later decision (4/8/12) for nine distinct windows; hash key near-boundary-v1/step3-later.",
            "step4a": "Five unique MapReduce training windows selected by hash, two medium and three high; one decision (4/8/12) hash-selected per window.",
            "step4b": "One hash-selected medium and one hash-selected high MapReduce training window; all four scheduled decisions in each.",
            "step4c": "Three unique ExCamera training windows selected by hash: one medium and two high; one decision hash-selected per window."
        },
        "budgets": {
            "step3": {"states": 25, "arms": ["f7_start", "one_random_start"], "evaluations_per_arm_state": 12, "candidate_replays": 600},
            "step4a": {"states": 5, "starts_per_state": 5, "evaluations_per_start": 20, "candidate_replays": 500},
            "step4b": {"traces": 2, "decisions_per_trace": 4, "replays_per_decision": 12, "includes_keep_action": True, "candidate_replays": 96, "prefix_state_captures": 8},
            "step4c": {"states": 3, "arms": ["f7_start", "one_random_start"], "evaluations_per_arm_state": 12, "candidate_replays": 72},
            "total_candidate_replays": 1268,
        },
        "historical_cpu_estimate": {
            "basis": "The prior 120 MapReduce search-probe replays used 1.2916 CPU-hours (38.75 CPU-seconds/replay); the 96 consumed ExCamera F7 outcomes averaged 2.68 CPU-seconds/replay.",
            "step3_cpu_hours": 6.458,
            "step4a_cpu_hours": 5.382,
            "step4b_cpu_hours": 1.033,
            "step4c_cpu_hours": 0.054,
            "native_parity_cpu_hours": 0.293,
            "total_cpu_hours_excluding_eight_sequence_prefix_captures": 13.220,
            "wall_clock_estimate_on_hub": "about 2.5–3.5 hours with the frozen stage worker limits; measured CPU and wall times will be reported separately"
        },
        "step3_selection": states3,
        "step4a_selection": ceiling,
        "step4b_selection": seq,
        "step4c_selection": ex,
        "step3_model": {
            "target": "1 iff the best of the 24 searched layouts improves full-run P99 by at least 2% over F7 on that saved state.",
            "features": ["host_assignment_distance_delta", "critical_path_same_host_mb_delta", "expected_cross_host_mb_delta", "high_demand", "queue_depth", "upstream_pending_work_s"],
            "validation": "Five-fold StratifiedGroupKFold, groups are Azure source row IDs (stronger than generated seeds); standardization and logistic regression are fit inside each fold. State-only inputs are shared by candidate and F7 within a state, so they can predict opportunity-bearing states but cannot rank layouts within one state.",
            "interpretation_scope": "This is a post-search state-level association: each row uses the best observed alternative's structural deltas, with the label determined by its full-run P99. It is not an independent candidate-level ranking test and is not evidence that a trained transformer will succeed.",
            "estimator": "L2 logistic regression, C=1, no class weighting, random_state=20261213.",
            "interpretation": {"structural": "structural-only grouped out-of-fold AUC >= 0.75", "state_only": "state-only grouped out-of-fold AUC >= 0.75 while structural AUC < 0.75", "near_boundary": "all evaluated AUCs < 0.65, or CV cannot be scored because classes/groups are insufficient", "intermediate": "AUC in [0.65,0.75) is near-boundary"}
        },
        "search": {
            "generator": "Frozen block-reallocation proposal and simulated-annealing schedule from placement_search_probe.py; capacity, coverage and per-function counts fixed; no equal-change limit.",
            "annealing": {"cooling_factor": 0.8, "reheat_after_nonbest": 3, "reheat_temperature_fraction": 0.5},
            "step4b": "At each re-layout, one replay is explicit keep; eleven block proposals are evaluated on complete runs with earlier choices fixed and later F7 decisions active. Select minimum full-run P99; ties keep F7 then lowest proposal id."
        },
        "precommitted_interpretation_correction": {
            "step4a": "A >20% improvement demonstrates at least that much headroom found under this budget. A result near 15% means no larger headroom was found within 100 evaluations/state; neither result proves a global ceiling.",
            "step4b": "A >20% cumulative improvement is evidence of a multi-step opportunity in these two consumed traces; it is not an online policy evaluation.",
            "step4c": "The sampled states are one medium and two high ExCamera traces; the prompt's low-demand interpretation is inapplicable. A qualifying win is only a replication hint in these three states; absence is not evidence that ExCamera has no low-demand headroom."
        },
        "step2_status": {
            "status": "separate and blocked; no new Azure windows are opened in this study",
            "provenance": "0 rows are conservatively certifiable; 105 are optimistic-clean; 14,464 outcome files have unresolved source-row identity",
            "gate_arithmetic": "A proposed four-trace evaluation cannot use a six-of-eight gate. No new-trace gate is frozen until a feasible evaluation count is known; no fresh outcomes are authorized here."
        },
        "trace_source_array": {"shape": list(counts.shape), "dtype": str(counts.dtype), "sha256": sha_bytes(counts_blob)},
        "code_paths": [
            "testbed/diag/placement_near_boundary.py", "testbed/diag/placement_search_probe.py",
            "testbed/diag/host1_outcome_labels.py", "testbed/diag/outcome_window_replay.py",
            "testbed/diag/host1_joint_retention.py", "testbed/sebs_scenario.py",
            "testbed/controller_check.py", "dfps/sim.py", "dfps/o3s.py", "dfps/traces.py"
        ]
    }
    for key in ("step3_selection", "step4a_selection", "step4b_selection", "step4c_selection"):
        registrations[key] = sorted(registrations[key], key=lambda x: (x.get("seed", 0), x.get("decision", 0))) if isinstance(registrations[key], list) else registrations[key]
    parity_map = {}
    for entry in states3 + ceiling + ex:
        parity_map[(entry["app"], int(entry["seed"]), int(entry["decision"]))] = entry
    registrations["parity_selection"] = sorted(
        parity_map.values(), key=lambda x: (x["app"], x["seed"], x["decision"]))
    registrations["budgets"]["parity_replays"] = len(registrations["parity_selection"])
    registrations["code_hashes"] = {p: sha_file(ROOT / p) for p in registrations["code_paths"]}
    inputs = {str(x["bank_relpath"]): x["bank_sha256"] for group in (states3, ceiling, ex)
              for x in group}
    inputs.update({x["bank_relpath"]: x["bank_sha256"] for t in seq for x in t["states"]})
    inputs[str(WINDOW_MANIFEST.relative_to(ROOT))] = sha_file(WINDOW_MANIFEST)
    registrations["input_hashes"] = dict(sorted(inputs.items()))
    registrations["selection_hash"] = canon_hash({k: registrations[k] for k in
        ("step3_selection", "step4a_selection", "step4b_selection", "step4c_selection", "parity_selection")})
    registrations["registration_sha256"] = canon_hash(registrations)
    return registrations


def verify_registration():
    path = OUT / "registration.json"
    reg = json.loads(path.read_text())
    expected = reg.pop("registration_sha256")
    actual = canon_hash(reg)
    reg["registration_sha256"] = expected
    if expected != actual:
        raise ValueError("Frozen registration digest mismatch")
    selection = canon_hash({k: reg[k] for k in
        ("step3_selection", "step4a_selection", "step4b_selection", "step4c_selection", "parity_selection")})
    if selection != reg["selection_hash"]:
        raise ValueError("Frozen state-selection digest mismatch")
    for name, digest in reg["code_hashes"].items():
        if sha_file(ROOT / name) != digest:
            raise ValueError(f"Frozen code changed: {name}")
    for name, digest in reg["input_hashes"].items():
        if sha_file(ROOT / name) != digest:
            raise ValueError(f"Frozen bank/manifest changed: {name}")
    counts = load_counts("F1", "dev")
    if sha_bytes(np.ascontiguousarray(counts).tobytes()) != reg["trace_source_array"]["sha256"]:
        raise ValueError("Azure trace source array differs from registration")
    return reg


def prepare():
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite near-boundary outputs: {OUT}")
    reg = make_selection()
    OUT.mkdir(parents=True)
    atomic_json(OUT / "registration.json", reg)
    print(json.dumps({"registration": str(OUT / "registration.json"),
                      "sha256": reg["registration_sha256"],
                      "counts": reg["budgets"],
                      "step3_states": len(reg["step3_selection"]),
                      "step3_source_rows": len({x["trace_row"] for x in reg["step3_selection"]}),
                      "step4a_states": len(reg["step4a_selection"]),
                      "step4b_traces": [x["seed"] for x in reg["step4b_selection"]],
                      "step4c_states": len(reg["step4c_selection"]),
                      "step2_status": reg["step2_status"]}, indent=2))


def _source_window(bank):
    p = bank["provenance"]
    return {k: p[k] for k in ("trace_row", "trace_offset_min", "trace_span", "seed", "demand")}


def _track_context(app, seed, demand, bank):
    original_make = old.make_scenario
    original_init = old.init_sim
    window = _source_window(bank)
    sims = []
    draws = []

    def make(a, s, level, **kwargs):
        if (a, int(s), level) != (app, seed, demand):
            raise ValueError("Scenario changed from frozen training input")
        sc, sampler, initial = original_make(a, s, level, trace_window=window)
        class Tracker:
            def for_run(self, f, req_id, task):
                value = float(sampler.for_run(f, req_id, task))
                draws.append((int(f), int(req_id), int(task), value.hex()))
                return value
        return sc, Tracker(), initial

    def init(a, s, level):
        sim, adj = original_init(a, s, level)
        sim.record_requests = True
        sims.append(sim)
        return sim, adj

    return original_make, original_init, make, init, sims, draws


def _finish_hashes(sim, draws):
    ids = sorted(int(row[0]) for row in sim.request_log)
    draw_rows = sorted(draws, key=lambda x: (x[1], x[2], x[0]))
    return {
        "arrival_hash": old.digest_arrivals(sim),
        # Match the cohort digest already stored by the outcome-window runner.
        "cohort_hash": sha_bytes(json.dumps(ids).encode()),
        "service_draw_hash": canon_hash(draw_rows),
        "cohort_size": len(ids),
        "service_draws": len(draw_rows),
    }


def replay_candidate(app, seed, demand, decision, bank, layout, candidate_id):
    original_make, original_init, make, init, sims, draws = _track_context(app, seed, demand, bank)
    cand = {"id": int(candidate_id), "layout": np.asarray(layout, dtype=int).tolist()}
    signal.alarm(2700)
    with patch.object(old, "make_scenario", make), patch.object(old, "init_sim", init):
        result = old.simulate_candidate(app, seed, demand, bank, cand,
                                        layout_validator=search.validate_candidate)
    signal.alarm(0)
    if not sims:
        raise ValueError("Simulation did not expose a simulator for pairing checks")
    sim = sims[-1]
    if not result.get("eligible_for_training"):
        raise ValueError("Candidate replay did not complete its cohort")
    hashes = _finish_hashes(sim, draws)
    metrics = result["metrics"]
    if hashes["cohort_size"] != int(metrics["n_completed"]) or metrics["n_unfinished"] != 0:
        raise ValueError("Request log does not match complete outcome cohort")
    return {"candidate_id": int(candidate_id), "layout": np.asarray(layout, dtype=int).tolist(),
            "p99_s": float(metrics["p99_makespan"]), "metrics": metrics,
            "hashes": hashes, "wall_s": float(result["wall_s"]),
            "relayout_history": result["relayout_history"]}


def _baseline_and_state(app, entry):
    data, bank, f7 = read_bank(app, int(entry["seed"]), int(entry["decision"]), entry["demand"])
    if bank["provenance"]["trace_row"] != entry["trace_row"]:
        raise ValueError("Frozen row does not match bank")
    return data, bank, f7


def run_parity(entry):
    app = entry["app"]
    _, bank, f7 = _baseline_and_state(app, entry)
    out = OUT / "parity" / f"{app}.s{entry['seed']}.d{entry['decision']}.json"
    if out.exists():
        old_result = json.loads(out.read_text())
        if old_result.get("expected_event_hash") == f7["metrics"]["event_hash"]:
            return old_result
        raise ValueError(f"Existing parity output does not match: {out}")
    cpu_started = time.process_time()
    result = replay_candidate(app, entry["seed"], entry["demand"], entry["decision"],
                             bank, bank["target"], 0)
    cpu_s = time.process_time() - cpu_started
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                "p50_makespan", "p99_makespan", "n_moved", "cold_starts"):
        if result["metrics"].get(key) != f7["metrics"].get(key):
            raise ValueError(f"F7 parity mismatch {app} {entry['seed']} d{entry['decision']} {key}")
    if result["hashes"]["arrival_hash"] != bank["arrival_hash"]:
        raise ValueError("F7 parity arrival hash mismatch")
    if result["hashes"]["cohort_hash"] != f7.get("completed_ids_sha256"):
        raise ValueError("F7 parity completed-request cohort mismatch")
    row = {"app": app, "seed": entry["seed"], "decision": entry["decision"],
           "expected_event_hash": f7["metrics"]["event_hash"],
           "expected_p99_s": f7["metrics"]["p99_makespan"], "cpu_s": cpu_s, **result}
    atomic_json(out, row)
    return row


def _partial_write(path, job_hash, payload):
    atomic_json(path, {"job_hash": job_hash, **payload})


def _run_search_job(entry, arm, budget, starts=1, per_start=None):
    reg = verify_registration()
    app, seed, demand, decision = entry["app"], int(entry["seed"]), entry["demand"], int(entry["decision"])
    _, bank, f7 = _baseline_and_state(app, entry)
    if not (OUT / "parity" / f"{app}.s{seed}.d{decision}.json").exists():
        raise ValueError(f"F7 parity gate has not passed: {app} seed {seed} d{decision}")
    stage = "step4a" if starts > 1 else ("step4c" if app == "680.excamera" else "step3")
    outdir = OUT / stage
    outdir.mkdir(parents=True, exist_ok=True)
    final = outdir / f"{app}.s{seed}.d{decision}.{arm}.json"
    partial = final.with_suffix(".partial.json")
    job = {"app": app, "seed": seed, "demand": demand, "decision": decision,
           "arm": arm, "budget": budget, "starts": starts, "per_start": per_start}
    job_hash = canon_hash({"job": job, "registration": reg["registration_sha256"]})
    if final.exists():
        value = json.loads(final.read_text())
        if value.get("job_hash") != job_hash:
            raise ValueError(f"Existing result belongs to another job: {final}")
        return value

    target = np.asarray(bank["target"], dtype=int)
    current = np.asarray(bank["current"], dtype=int)
    weights = np.asarray(bank["provenance"]["weights"], dtype=float)
    capacity = np.asarray(bank["observation"]["capacity"], dtype=float)
    search.validate_candidate(target, target, current, weights, capacity)
    baseline = float(f7["metrics"]["p99_makespan"])
    rng_seed = SELECTION_SEED + seed * 31 + decision * 7 + (0 if arm == "f7_start" else 1)
    if starts > 1:
        rng_seed += 900001
    rng = np.random.default_rng(rng_seed)
    total_budget = int(budget)
    if per_start is None:
        per_start = total_budget
    if starts * per_start != total_budget:
        raise ValueError("Search budget must equal starts × per_start")
    anneal = {"temperature_initial_s": max(.05 * baseline, 1e-6),
              "cooling_factor": .8, "reheat_after_nonbest": 3,
              "reheat_temperature_fraction": .5}
    if partial.exists():
        payload = json.loads(partial.read_text())
        if payload["job_hash"] != job_hash:
            raise ValueError(f"Partial result belongs to another job: {partial}")
        records = payload["records"]
        rng.bit_generator.state = payload["rng_state"]
        chain_index = int(payload["chain_index"])
        step_in_chain = int(payload["step_in_chain"])
        chain_layout = None if payload["chain_layout"] is None else np.asarray(payload["chain_layout"], dtype=int)
        chain_score = payload["chain_score"]
        temperature = float(payload["temperature"])
        stale = int(payload["stale"])
        best_p99 = float(payload["best_p99_s"])
        best_layout = np.asarray(payload["best_layout"], dtype=int)
        best_id = int(payload["best_candidate_id"])
        seen = {target.tobytes()} | {np.asarray(x["layout"], dtype=int).tobytes() for x in records}
    else:
        records = []
        chain_index = 0
        step_in_chain = 0
        chain_layout = target.copy() if arm == "f7_start" and starts == 1 else None
        chain_score = baseline if chain_layout is not None else None
        temperature = anneal["temperature_initial_s"]
        stale = 0
        best_p99, best_layout, best_id = baseline, target.copy(), 0
        seen = {target.tobytes()}

    def checkpoint():
        _partial_write(partial, job_hash, {
            "job": job, "records": records, "rng_state": rng.bit_generator.state,
            "chain_index": chain_index, "step_in_chain": step_in_chain,
            "chain_layout": None if chain_layout is None else chain_layout.tolist(),
            "chain_score": chain_score, "temperature": temperature, "stale": stale,
            "best_p99_s": best_p99, "best_layout": best_layout.tolist(),
            "best_candidate_id": best_id, "baseline_p99_s": baseline,
            "status": "running"})

    while len(records) < total_budget:
        if chain_index >= starts:
            break
        is_start = step_in_chain == 0
        proposal_cpu_started = time.process_time()
        if is_start and (arm == "one_random_start" or starts > 1):
            candidate, info, attempts = search.proposal(target, target, weights, capacity, rng,
                                                        seen, global_start=True)
            source = "random_feasible_start"
        else:
            if chain_layout is None:
                chain_layout, chain_score = target.copy(), baseline
            candidate, info, attempts = search.proposal(chain_layout, target, weights, capacity,
                                                        rng, seen)
            source = "block_from_f7_chain" if arm == "f7_start" else "block_from_random_chain"
        proposal_cpu_s = time.process_time() - proposal_cpu_started
        if candidate is None:
            terminal = {"job_hash": job_hash, "job": job, "status": "generator_exhausted",
                        "reason": info, "replays_used": len(records), "budget": total_budget,
                        "terminal_proposal_cpu_s": proposal_cpu_s,
                        "records": records, "baseline_p99_s": baseline,
                        "best_p99_s": best_p99,
                        "best_delta_vs_f7_pct": 100.0 * (best_p99 / baseline - 1.0),
                        "best_layout": best_layout.tolist(),
                        "best_candidate_id": best_id, "annealing": anneal}
            atomic_json(final, terminal)
            partial.unlink(missing_ok=True)
            return terminal
        cid = 100000 + len(records)
        cpu_started = time.process_time()
        outcome = replay_candidate(app, seed, demand, decision, bank, candidate, cid)
        cpu_s = time.process_time() - cpu_started
        score = float(outcome["p99_s"])
        record = {"candidate_id": cid, "source": source, "start": chain_index + 1,
                  "step_in_start": step_in_chain + 1, "p99_s": score,
                  "delta_vs_f7_pct": 100.0 * (score / baseline - 1.0),
                  "proposal_attempts": int(attempts), "proposal_cpu_s": proposal_cpu_s, "solver": info,
                  **outcome, "cpu_s": cpu_s}
        records.append(record)
        seen.add(candidate.tobytes())
        if chain_layout is None or is_start:
            chain_layout, chain_score = candidate.copy(), score
            temperature = anneal["temperature_initial_s"]
            stale = 0
        else:
            delta = score - float(chain_score)
            accept = delta <= 0 or rng.random() < math.exp(-delta / max(temperature, 1e-9))
            if accept:
                chain_layout, chain_score = candidate.copy(), score
            if score < best_p99:
                best_p99, best_layout, best_id, stale = score, candidate.copy(), cid, 0
            else:
                stale += 1
            temperature *= .8
            if stale >= 3:
                temperature = max(temperature, .5 * anneal["temperature_initial_s"])
                stale = 0
            record.update(chain_accepted=bool(accept), chain_score_after=float(chain_score),
                          temperature_after_s=float(temperature))
        if is_start and score < best_p99:
            best_p99, best_layout, best_id, stale = score, candidate.copy(), cid, 0
        step_in_chain += 1
        if step_in_chain >= per_start:
            chain_index += 1
            step_in_chain = 0
            chain_layout = target.copy() if (arm == "f7_start" and starts == 1) else None
            chain_score = baseline if chain_layout is not None else None
            temperature = anneal["temperature_initial_s"]
            stale = 0
        checkpoint()
        print(f"{stage} {app} s{seed} d{decision} {arm}: {len(records)}/{total_budget}", flush=True)

    # Every candidate from a state must use the identical arrivals, keyed task
    # durations, and completed request cohort.
    hashes = {k: {x["hashes"][k] for x in records} for k in
              ("arrival_hash", "service_draw_hash", "cohort_hash")}
    if any(len(v) != 1 for v in hashes.values()):
        raise ValueError(f"Matched-input hashes differ in {job}: {hashes}")
    result = {"job_hash": job_hash, "job": job, "status": "complete",
              "replays_used": len(records), "budget": total_budget,
              "baseline_p99_s": baseline, "best_p99_s": best_p99,
              "best_delta_vs_f7_pct": 100.0 * (best_p99 / baseline - 1.0),
              "best_candidate_id": best_id, "best_layout": best_layout.tolist(),
              "annealing": anneal, "matched_hashes": {k: next(iter(v)) for k, v in hashes.items()},
              "records": records}
    atomic_json(final, result)
    partial.unlink(missing_ok=True)
    return result


def _policy_record(s, current, target, wf_rate, fn_rate, actions):
    return {"time": float(s.now), "decision_hash": s._hash.hexdigest(),
            "current": np.asarray(current, dtype=int).tolist(),
            "target": np.asarray(target, dtype=int).tolist(),
            "observation": old.observed_state(s, current, target, wf_rate, fn_rate)}


class _CapturedState(Exception):
    pass


def capture_sequence_state(entry, decision, previous_schedule):
    app, seed, demand = entry["app"], int(entry["seed"]), entry["demand"]
    _, reference_bank, _ = _baseline_and_state(app, entry["states"][0])
    original_make, original_init = old.make_scenario, old.init_sim
    window = _source_window(reference_bank)
    captured = {}
    decision_seen = 0

    def make(a, s, level, **kwargs):
        if (a, int(s), level) != (app, seed, demand):
            raise ValueError("Sequence scenario mismatch")
        return original_make(a, s, level, trace_window=window)

    def init(a, s, level):
        sim, adj = original_init(a, s, level)

        def recorder(s0, current, target, wf_rate, fn_rate, actions):
            nonlocal decision_seen
            decision_seen += 1
            if decision_seen == decision:
                captured.update(_policy_record(s0, current, target, wf_rate, fn_rate, actions))
                captured["time"] = float(s0.now)
                raise _CapturedState()

        def policy(s0, target, wf_rate, fn_rate):
            # Saved continuation layouts are JSON lists; O3S's re-layout
            # application path uses NumPy array operations on this target.
            chosen = previous_schedule.get(decision_seen, target)
            return np.asarray(chosen, dtype=int)

        adj.placement_recorder = recorder
        # This replay can revisit earlier sampled decisions while capturing a
        # later prefix, so it must use O3S's rate-aware callback signature too.
        policy.takes_rates = True
        adj.placement_policy = policy
        return sim, adj

    cpu_started = time.process_time()
    with patch.object(old, "make_scenario", make), patch.object(old, "init_sim", init):
        sim, _ = old.init_sim(app, seed, demand)
        try:
            sim.run()
        except _CapturedState:
            pass
    if decision_seen != decision or not captured:
        raise ValueError(f"Could not reconstruct sequence state {seed} d{decision}")
    if not np.isclose(captured["time"], EXPECTED_TIMES[decision]):
        raise ValueError("Unexpected re-layout callback time")
    captured["capture_cpu_s"] = time.process_time() - cpu_started
    return captured


def _sequence_full_run(entry, schedule, expected_state=None, decision=None):
    app, seed, demand = entry["app"], int(entry["seed"]), entry["demand"]
    _, bank0, _ = _baseline_and_state(app, entry["states"][0])
    original_make, original_init = old.make_scenario, old.init_sim
    window = _source_window(bank0)
    sims, draws, states, selected = [], [], [], []

    def make(a, s, level, **kwargs):
        if (a, int(s), level) != (app, seed, demand):
            raise ValueError("Sequence run changed scenario")
        sc, sampler, initial = original_make(a, s, level, trace_window=window)
        class Tracker:
            def for_run(self, f, req_id, task):
                value = float(sampler.for_run(f, req_id, task))
                draws.append((int(f), int(req_id), int(task), value.hex()))
                return value
        return sc, Tracker(), initial

    def init(a, s, level):
        sim, adj = original_init(a, s, level)
        sim.record_requests = True
        sims.append(sim)
        index = {"value": 0}

        def recorder(s0, current, target, wf_rate, fn_rate, actions):
            index["value"] += 1
            if index["value"] in DECISIONS:
                rec = _policy_record(s0, current, target, wf_rate, fn_rate, actions)
                rec["decision"] = index["value"]
                states.append(rec)
                if expected_state is not None and decision == index["value"]:
                    for key in ("decision_hash", "current", "target", "observation"):
                        if rec[key] != expected_state[key]:
                            raise ValueError(f"Sequence branch prefix diverged at {key}")

        def policy(s0, target, wf_rate, fn_rate):
            idx = index["value"]
            if idx in schedule:
                chosen = np.asarray(schedule[idx], dtype=int)
                search.validate_candidate(chosen, target, s0.cnt.T, s0.sc.fw, s0.sc.ecc)
                selected.append({"decision": idx, "layout": chosen.tolist()})
                return chosen
            return target

        adj.placement_recorder = recorder
        # Current O3S calls rate-aware placement policies with (sim, target,
        # workflow_rates, function_rates). Keep this replay callback on that
        # same path instead of the legacy two-argument callback path.
        policy.takes_rates = True
        adj.placement_policy = policy
        return sim, adj

    cpu_started = time.process_time()
    signal.alarm(2700)
    with patch.object(old, "make_scenario", make), patch.object(old, "init_sim", init):
        sim, adj = old.init_sim(app, seed, demand)
        metrics = sim.run()
        sim.check_invariants()
    signal.alarm(0)
    if tuple(x["decision"] for x in states) != DECISIONS:
        raise ValueError(f"Sequence run missed sampled re-layout decisions: {[x['decision'] for x in states]}")
    hashes = _finish_hashes(sim, draws)
    if hashes["cohort_size"] != int(metrics["n_completed"]) or metrics["n_unfinished"] != 0:
        raise ValueError("Sequence run has an incomplete cohort")
    return {"metrics": {k: metrics.get(k) for k in
                        ("n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan", "p99_makespan", "n_moved", "cold_starts", "event_hash")},
            "hashes": hashes, "states": states, "selected_layouts": selected,
            "cpu_s": time.process_time() - cpu_started,
            "relayout_history": [{"time": float(x["t"]), "switched": bool(x.get("switched")),
                                  "n_wanted": int(x.get("n_wanted", 0)), "n_applied": int(x.get("n_applied", 0))}
                                 for x in adj.log]}


def run_sequence_trace(trace):
    reg = verify_registration()
    seed, demand = int(trace["seed"]), trace["demand"]
    entry = {"app": "660.map-reduce", "seed": seed, "demand": demand,
             "states": [x for x in trace["states"]]}
    final = OUT / "step4b" / f"660.map-reduce.s{seed}.sequence.json"
    partial = final.with_suffix(".partial.json")
    job_hash = canon_hash({"trace": trace, "registration": reg["registration_sha256"]})
    if final.exists():
        value = json.loads(final.read_text())
        if value.get("job_hash") != job_hash:
            raise ValueError(f"Sequence output mismatch: {final}")
        return value
    prior = json.loads(partial.read_text()) if partial.exists() else {"job_hash": job_hash, "stages": []}
    if prior.get("job_hash") != job_hash:
        raise ValueError("Sequence partial belongs to another frozen job")
    schedule = {}
    previous_best = None
    stages = []
    for idx, state_entry in enumerate(trace["states"], start=1):
        decision = int(state_entry["decision"])
        state = capture_sequence_state(entry, decision, schedule)
        target = np.asarray(state["target"], dtype=int)
        current = np.asarray(state["current"], dtype=int)
        weights = np.asarray(state["observation"]["functions"], dtype=float)[:, 0]
        capacity = np.asarray(state["observation"]["capacity"], dtype=float)
        # The simulator's function weight vector is in the saved bank provenance.
        bank_data, bank, f7 = _baseline_and_state("660.map-reduce", state_entry)
        weights = np.asarray(bank["provenance"]["weights"], dtype=float)
        search.validate_candidate(target, target, current, weights, capacity)
        if decision == DECISIONS[0]:
            for key, actual in (("decision_hash", state["decision_hash"]),
                                ("current", state["current"]), ("target", state["target"]),
                                ("observation", state["observation"])):
                if actual != bank[key]:
                    raise ValueError(f"Initial sequence state differs from frozen F7 bank: {key}")
        stage_dir = OUT / "step4b" / f"s{seed}" / f"d{decision}"
        stage_dir.mkdir(parents=True, exist_ok=True)
        stage_record_file = stage_dir / "stage.json"
        cached_stage = json.loads(stage_record_file.read_text()) if stage_record_file.exists() else None
        if cached_stage and cached_stage.get("state_hash") != state["decision_hash"]:
            raise ValueError("Saved sequence search state differs on reconstruction")
        rng = np.random.default_rng(SELECTION_SEED + seed * 101 + idx * 17)
        seen = {target.tobytes()}
        # Explicit keep is one of the twelve replay slots and is the reference
        # for this greedy stage.
        keep_path = stage_dir / "candidate-00-keep.json"
        if keep_path.exists():
            keep = json.loads(keep_path.read_text())
        else:
            keep_schedule = dict(schedule)
            keep_result = _sequence_full_run(entry, keep_schedule, state, decision)
            keep = {"candidate_id": 0, "choice": "keep", "layout": target.tolist(),
                    "p99_s": float(keep_result["metrics"]["p99_makespan"]),
                    "result": keep_result}
            atomic_json(keep_path, keep)
        keep_state = next((x for x in keep["result"]["states"]
                           if int(x["decision"]) == decision), None)
        if keep_state is None:
            raise ValueError(f"Keep branch omitted sampled decision {decision}")
        for key in ("decision_hash", "current", "target", "observation"):
            if keep_state.get(key) != state.get(key):
                raise ValueError(f"Cached/current keep branch prefix differs at {key}")
        if previous_best is not None:
            for key in ("event_hash", "avg_makespan", "p50_makespan", "p99_makespan",
                        "n_completed", "n_moved", "cold_starts"):
                left = previous_best["result"]["metrics"].get(key)
                right = keep["result"]["metrics"].get(key)
                if left != right:
                    raise ValueError("Greedy continuation keep branch does not reproduce prior selected trajectory")
            if previous_best["result"]["hashes"] != keep["result"]["hashes"]:
                raise ValueError("Greedy continuation hashes differ from prior selected trajectory")
        elif decision == DECISIONS[0]:
            ref_metrics = f7["metrics"]
            for key in ("event_hash", "avg_makespan", "p50_makespan", "p99_makespan",
                        "n_arrived", "n_completed", "n_unfinished", "n_moved", "cold_starts"):
                if keep["result"]["metrics"].get(key) != ref_metrics.get(key):
                    raise ValueError(f"Initial sequence keep branch fails native F7 parity: {key}")
            if keep["result"]["hashes"]["arrival_hash"] != bank["arrival_hash"]:
                raise ValueError("Initial sequence keep branch arrival hash mismatch")
            if keep["result"]["hashes"]["cohort_hash"] != f7.get("completed_ids_sha256"):
                raise ValueError("Initial sequence keep branch cohort hash mismatch")
        branch_records = [keep]
        chain_layout, chain_score = target.copy(), keep["p99_s"]
        temperature = max(.05 * chain_score, 1e-6)
        stale = 0
        exhaustion_cpu_s = 0.0
        for cidx in range(1, SEQUENCE_BUDGET):
            proposal_cpu_started = time.process_time()
            cand, info, attempts = search.proposal(chain_layout, target, weights, capacity,
                                                  rng, seen)
            proposal_cpu_s = time.process_time() - proposal_cpu_started
            if cand is None:
                exhaustion_cpu_s = proposal_cpu_s
                break
            cpath = stage_dir / f"candidate-{cidx:02d}.json"
            if cpath.exists():
                record = json.loads(cpath.read_text())
                if record["layout"] != cand.tolist():
                    raise ValueError("Cached sequence candidate layout differs")
                result = record["result"]
                record["proposal_cpu_s"] = float(record.get("proposal_cpu_s",0.)) + proposal_cpu_s
            else:
                branch_schedule = dict(schedule); branch_schedule[decision] = cand.tolist()
                result = _sequence_full_run(entry, branch_schedule, state, decision)
                record = {"candidate_id": cidx, "choice": "convert", "layout": cand.tolist(),
                          "p99_s": float(result["metrics"]["p99_makespan"]),
                          "proposal_cpu_s": proposal_cpu_s,
                          "proposal_attempts": int(attempts), "solver": info, "result": result}
                atomic_json(cpath, record)
            candidate_state = next((x for x in result["states"]
                                    if int(x["decision"]) == decision), None)
            if candidate_state is None:
                raise ValueError(f"Candidate branch omitted sampled decision {decision}")
            for key in ("decision_hash", "current", "target", "observation"):
                if candidate_state.get(key) != state.get(key):
                    raise ValueError(f"Sequence alternative prefix differs at {key}")
            atomic_json(cpath, record)
            score = float(record["p99_s"])
            delta = score - float(chain_score)
            accept = delta <= 0 or rng.random() < math.exp(-delta / max(temperature, 1e-9))
            if score < min(float(x["p99_s"]) for x in branch_records):
                stale = 0
            else:
                stale += 1
            if accept:
                chain_layout, chain_score = cand.copy(), score
            temperature *= .8
            if stale >= 3:
                temperature = max(temperature, .5 * max(.05 * keep["p99_s"], 1e-6))
                stale = 0
            seen.add(cand.tobytes())
            record["chain_accepted"] = bool(accept)
            branch_records.append(record)
        if len(branch_records) > SEQUENCE_BUDGET:
            raise ValueError("Sequence stage exceeded frozen replay budget")
        # Identical trace inputs and full cohorts are mandatory within stage.
        hashes = {key: {x["result"]["hashes"][key] for x in branch_records}
                  for key in ("arrival_hash", "cohort_hash", "service_draw_hash")}
        if any(len(v) != 1 for v in hashes.values()):
            raise ValueError(f"Sequence stage pairing failed: {hashes}")
        best = min(branch_records, key=lambda x: (float(x["p99_s"]), 0 if x["choice"] == "keep" else 1, int(x["candidate_id"])))
        if best["choice"] == "convert":
            schedule[decision] = best["layout"]
        previous_best = best
        stage_summary = {"decision": decision, "decision_time_s": EXPECTED_TIMES[decision],
                         "state_hash": state["decision_hash"], "candidate_replays": len(branch_records),
                         "prefix_capture_cpu_s": state["capture_cpu_s"],
                         "generator_exhaustion_cpu_s": exhaustion_cpu_s,
                         "keep_p99_s": keep["p99_s"], "best_p99_s": best["p99_s"],
                         "best_choice": best["choice"], "best_candidate_id": best["candidate_id"],
                         "chosen_layout": best["layout"], "chosen_from_current_changes": int(np.maximum(np.asarray(best["layout"]) - current, 0).sum()),
                         "matched_hashes": {k: next(iter(v)) for k, v in hashes.items()},
                         "branch_p99_s": [{"candidate_id": x["candidate_id"], "choice": x["choice"], "p99_s": x["p99_s"]} for x in branch_records]}
        stages.append(stage_summary)
        atomic_json(stage_record_file, {"state_hash": state["decision_hash"], "summary": stage_summary})
        atomic_json(partial, {"job_hash": job_hash, "stages": stages,
                              "schedule": {str(k): v for k, v in schedule.items()},
                              "selected_p99_s": previous_best["p99_s"]})
        print(f"step4b seed {seed} decision {idx}/4 best={best['p99_s']:.6f}s choice={best['choice']}", flush=True)
    if len(stages) != 4 or previous_best is None:
        raise ValueError("Sequence did not complete all four decisions")
    f7 = _baseline_and_state("660.map-reduce", trace["states"][0])[2]
    result = {"job_hash": job_hash, "seed": seed, "demand": demand,
              "f7_p99_s": float(f7["metrics"]["p99_makespan"]),
              "sequence_p99_s": float(previous_best["result"]["metrics"]["p99_makespan"]),
              "delta_vs_f7_pct": 100.0 * (float(previous_best["result"]["metrics"]["p99_makespan"]) / float(f7["metrics"]["p99_makespan"]) - 1.0),
              "chosen_layouts": {str(k): v for k, v in schedule.items()},
              "stages": stages, "final_result": previous_best["result"],
              "interpretation_scope": "Greedy outcome-guided sequence on two consumed training traces; diagnostic, not deployable online policy."}
    atomic_json(final, result)
    partial.unlink(missing_ok=True)
    return result


def run_stage3(workers=6):
    reg = verify_registration()
    parity_keys = {p.stem for p in (OUT / "parity").glob("*.json")}
    jobs = []
    for x in reg["step3_selection"]:
        for arm in ("f7_start", "one_random_start"):
            jobs.append((x, arm, 12, 1, 12))
    with ProcessPoolExecutor(max_workers=workers) as pool:
        fs = {pool.submit(_run_search_job, *job): job for job in jobs}
        for f in as_completed(fs):
            v = f.result()
            print(f"step3 complete {v['job']['seed']} d{v['job']['decision']} {v['job']['arm']} ({v['replays_used']}/12)", flush=True)


def run_step4a(workers=5):
    reg = verify_registration()
    jobs = [(x, "one_random_start", 100, CEILING_STARTS, CEILING_PER_START)
            for x in reg["step4a_selection"]]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        fs = {pool.submit(_run_search_job, *job): job for job in jobs}
        for f in as_completed(fs):
            v = f.result()
            print(f"step4a complete s{v['job']['seed']} d{v['job']['decision']} ({v['replays_used']}/100) best={v['best_delta_vs_f7_pct']:.2f}%", flush=True)


def run_step4c(workers=3):
    reg = verify_registration()
    jobs = [(x, arm, 12, 1, 12) for x in reg["step4c_selection"]
            for arm in ("f7_start", "one_random_start")]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        fs = {pool.submit(_run_search_job, *job): job for job in jobs}
        for f in as_completed(fs):
            v = f.result()
            print(f"step4c complete s{v['job']['seed']} d{v['job']['decision']} {v['job']['arm']} ({v['replays_used']}/12)", flush=True)


def run_step4b(workers=2):
    reg = verify_registration()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        fs = {pool.submit(run_sequence_trace, trace): trace for trace in reg["step4b_selection"]}
        for f in as_completed(fs):
            v = f.result()
            print(f"step4b complete s{v['seed']} total={v['delta_vs_f7_pct']:.2f}%", flush=True)


def run_parities(workers=6):
    reg = verify_registration()
    entries = reg["parity_selection"]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        fs = {pool.submit(run_parity, x): x for x in entries}
        for f in as_completed(fs):
            v = f.result()
            print(f"parity pass {v['app']} s{v['seed']} d{v['decision']} p99={v['metrics']['p99_makespan']:.6f}", flush=True)


def run_all(workers=8):
    run_parities(workers=min(workers, 6))
    run_stage3(workers=workers)
    run_step4a(workers=min(workers, 5))
    run_step4c(workers=min(workers, 3))
    run_step4b(workers=min(workers, 2))
    analyze()


def _host_structural_features(obs, layout, target):
    hosts = np.asarray(obs["node_to_machine"], dtype=int)
    n_hosts = int(hosts.max()) + 1
    def host_counts(x):
        out = np.zeros((x.shape[1], n_hosts), dtype=float)
        for node, host in enumerate(hosts):
            out[:, host] += x[node]
        return out
    lc, lt = host_counts(np.asarray(layout, dtype=float)), host_counts(np.asarray(target, dtype=float))
    total_replicas = max(float(np.asarray(target).sum()), 1.0)
    host_distance = float(np.abs(lc - lt).sum() / (2.0 * total_replicas))
    wf = obs["workflows"][0]
    task_fn = list(map(int, wf["functions"]))
    funcs = obs["functions"]
    duration = [float(x[0]) + float(x[1]) for x in funcs]
    task_dur = [duration[f] for f in task_fn]
    edges = [(int(u), int(v), float(mb)) for u, v, mb in wf["edges"]]
    n_tasks = len(task_fn)
    parents = [[] for _ in range(n_tasks)]
    children = [[] for _ in range(n_tasks)]
    for u, v, _ in edges:
        parents[v].append(u); children[u].append(v)
    order = list(range(n_tasks))
    fwd = [0.0] * n_tasks
    for v in order:
        fwd[v] = task_dur[v] + max((fwd[u] for u in parents[v]), default=0.0)
    bwd = [0.0] * n_tasks
    for u in reversed(order):
        bwd[u] = task_dur[u] + max((bwd[v] for v in children[u]), default=0.0)
    critical = max(fwd, default=0.0)
    def same_mb(counts, f, g):
        a = counts[f]; b = counts[g]
        if a.sum() <= 0 or b.sum() <= 0:
            return 0.0
        return float(np.dot(a / a.sum(), b / b.sum()))
    edge_total = 0.0; cross_mb = 0.0; critical_same = 0.0
    for u, v, mb in edges:
        same = same_mb(lc, task_fn[u], task_fn[v])
        edge_total += mb
        cross_mb += mb * (1.0 - same)
        if abs(fwd[u] + bwd[v] - critical) <= 1e-8:
            critical_same += mb * same
    return {"host_assignment_distance_delta": host_distance,
            "critical_path_same_host_mb_delta": critical_same - _critical_same_host_mb(obs, target),
            "expected_cross_host_mb_delta": cross_mb - _expected_cross_host_mb(obs, target),
            "candidate_expected_cross_host_mb": cross_mb,
            "candidate_critical_path_same_host_mb": critical_same,
            "all_edge_mb": edge_total}


def _expected_cross_host_mb(obs, layout):
    hosts = np.asarray(obs["node_to_machine"], dtype=int); n_hosts = int(hosts.max()) + 1
    x = np.asarray(layout, dtype=float); hc = np.zeros((x.shape[1], n_hosts), dtype=float)
    for n, h in enumerate(hosts): hc[:, h] += x[n]
    wf = obs["workflows"][0]; task_fn = list(map(int, wf["functions"]))
    total = 0.0
    for u, v, mb in wf["edges"]:
        fu, fv = task_fn[int(u)], task_fn[int(v)]
        a, b = hc[fu], hc[fv]
        same = 0.0 if a.sum() <= 0 or b.sum() <= 0 else float(np.dot(a/a.sum(), b/b.sum()))
        total += float(mb) * (1.0-same)
    return total


def _critical_same_host_mb(obs, layout):
    # The edge set and nominal critical-path test are identical to the scorer
    # above; call it with the same layout to return its absolute critical MB.
    hosts = np.asarray(obs["node_to_machine"], dtype=int); n_hosts = int(hosts.max()) + 1
    x = np.asarray(layout, dtype=float); hc = np.zeros((x.shape[1], n_hosts), dtype=float)
    for n,h in enumerate(hosts):hc[:,h]+=x[n]
    wf=obs["workflows"][0]; task_fn=list(map(int,wf["functions"]))
    dur=[float(z[0])+float(z[1]) for z in obs["functions"]]
    td=[dur[f] for f in task_fn]; parents=[[] for _ in td]; children=[[] for _ in td]
    edges=[(int(u),int(v),float(mb)) for u,v,mb in wf["edges"]]
    for u,v,_ in edges:parents[v].append(u);children[u].append(v)
    fwd=[0.0]*len(td)
    for v in range(len(td)):fwd[v]=td[v]+max((fwd[u] for u in parents[v]),default=0.0)
    bwd=[0.0]*len(td)
    for u in reversed(range(len(td))):bwd[u]=td[u]+max((bwd[v] for v in children[u]),default=0.0)
    cp=max(fwd,default=0.0); out=0.0
    for u,v,mb in edges:
        if abs(fwd[u]+bwd[v]-cp)>1e-8:continue
        a,b=hc[task_fn[u]],hc[task_fn[v]]
        if a.sum()>0 and b.sum()>0:out+=mb*float(np.dot(a/a.sum(),b/b.sum()))
    return out


def _state_features(obs, demand):
    queues = np.asarray(obs["queues"], dtype=float)
    execs = np.asarray([float(x[0]) for x in obs["functions"]], dtype=float)
    queued_by_function = queues.sum(axis=0)
    busy_by_function = np.zeros(len(execs), dtype=float)
    for node in obs["containers"]:
        for token in node:
            if int(token[1]) == BUSY:
                busy_by_function[int(token[0])] += 1
    wf = obs["workflows"][0]
    task_fn = list(map(int, wf["functions"]))
    edges = [(int(u), int(v)) for u,v,*_ in wf["edges"]]
    children = [[] for _ in task_fn]; parents = [[] for _ in task_fn]
    for u,v in edges: children[u].append(v); parents[v].append(u)
    sinks = [i for i in range(len(task_fn)) if not children[i]]
    ancestors=set()
    stack=[]
    for s in sinks: stack.extend(parents[s])
    while stack:
        t=stack.pop()
        if t in ancestors:continue
        ancestors.add(t);stack.extend(parents[t])
    upstream_fns={task_fn[t] for t in ancestors}
    upstream=sum((queued_by_function[f]+busy_by_function[f])*execs[f] for f in upstream_fns)
    return {"high_demand": float(demand == "high"),
            "queue_depth": float(queues.sum()),
            "upstream_pending_work_s": float(upstream)}


def _grouped_auc(rows, features):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import StratifiedGroupKFold
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    eligible=[r for r in rows if r.get("label_ge2pct") in (0,1)]
    X=np.asarray([[r["features"][k] for k in features] for r in eligible],dtype=float)
    y=np.asarray([r["label_ge2pct"] for r in eligible],dtype=int)
    groups=np.asarray([r["trace_row"] for r in eligible],dtype=int)
    if len(np.unique(y))<2 or len(np.unique(groups))<5:
        return {"auc":None,"status":"unscorable: insufficient class or source-row groups","n":len(y),"n_censored":len(rows)-len(eligible),"features":features}
    cv=StratifiedGroupKFold(n_splits=5,shuffle=True,random_state=SELECTION_SEED)
    scores=np.full(len(y),np.nan);coef=[];fold_notes=[]
    for fold,(tr,te) in enumerate(cv.split(X,y,groups),start=1):
        if len(np.unique(y[tr]))<2:
            fold_notes.append({"fold":fold,"status":"training fold has one class"});continue
        model=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,penalty="l2",solver="liblinear",class_weight=None,random_state=SELECTION_SEED))
        model.fit(X[tr],y[tr]);scores[te]=model.predict_proba(X[te])[:,1]
        coef.append(model[-1].coef_[0].tolist())
        fold_notes.append({"fold":fold,"train_groups":int(len(np.unique(groups[tr]))),"test_groups":int(len(np.unique(groups[te]))),"status":"ok"})
    if not np.isfinite(scores).all() or len(np.unique(y))<2:
        return {"auc":None,"status":"unscorable grouped folds","n":len(y),"features":features,"folds":fold_notes}
    return {"auc":float(roc_auc_score(y,scores)),"status":"grouped out-of-source-row CV",
            "n":len(y),"n_censored":len(rows)-len(eligible),"positive":int(y.sum()),"negative":int((1-y).sum()),
            "features":features,"oof_probability":scores.tolist(),"folds":fold_notes,
            "mean_standardized_coefficient_by_feature":{k:float(v) for k,v in zip(features,np.mean(np.asarray(coef),axis=0))}}


def analyze_step3():
    reg=verify_registration(); rows=[]
    for state in reg["step3_selection"]:
        app,seed,demand,decision=state["app"],int(state["seed"]),state["demand"],int(state["decision"])
        data,bank,f7=_baseline_and_state(app,state)
        base=float(f7["metrics"]["p99_makespan"])
        records=[]
        complete_search=True
        for arm in ("f7_start","one_random_start"):
            p=OUT/"step3"/f"{app}.s{seed}.d{decision}.{arm}.json"
            res=json.loads(p.read_text())
            if res["status"] not in ("complete","generator_exhausted"):
                raise ValueError(f"Incomplete Step 3 search: {p}")
            complete_search &= (res["status"]=="complete" and res["replays_used"]==12)
            records.extend(res["records"])
        if not records:
            rows.append({"seed":seed,"trace_row":state["trace_row"],"demand":demand,"decision":decision,
                         "baseline_p99_s":base,"best_p99_s":None,"best_delta_pct":None,
                         "label_ge2pct":None,"features":None,"arms_used":2,"evaluations":0,
                         "complete_search":False,"censor_reason":"no distinct feasible proposal"})
            continue
        best=min(records,key=lambda x:(x["p99_s"],int(x["candidate_id"])))
        structural=_host_structural_features(bank["observation"],best["layout"],bank["target"])
        state_features=_state_features(bank["observation"],demand)
        feature={**{k:float(v) for k,v in structural.items() if k.endswith("_delta")},**state_features}
        # A found >=2% win is positive evidence even if the generator later
        # exhausts. Absence of a win is negative only after both arms use all 12.
        label=1 if float(best["p99_s"])<=.98*base else (0 if complete_search else None)
        rows.append({"seed":seed,"trace_row":state["trace_row"],"demand":demand,"decision":decision,"baseline_p99_s":base,
                     "best_p99_s":float(best["p99_s"]),"best_delta_pct":100*(float(best["p99_s"])/base-1),
                     "label_ge2pct":label,"best_candidate_id":best["candidate_id"],"features":feature,
                     "arms_used":2,"evaluations":len(records),"complete_search":complete_search,
                     "censor_reason":None if complete_search else "one or both 12-candidate arms exhausted before budget",
                     "host_distance_abs":structural["host_assignment_distance_delta"],
                     "cross_mb_abs":structural["candidate_expected_cross_host_mb"],
                     "critical_same_host_mb_abs":structural["candidate_critical_path_same_host_mb"]})
    structural=("host_assignment_distance_delta","critical_path_same_host_mb_delta","expected_cross_host_mb_delta")
    state_feats=("high_demand","queue_depth","upstream_pending_work_s")
    results={"structural":_grouped_auc(rows,structural),"state_only":_grouped_auc(rows,state_feats),
             "combined":_grouped_auc(rows,structural+state_feats)}
    results["n_states"]=len(rows)
    results["n_independent_training_traces"]=len({x["seed"] for x in rows})
    results["n_distinct_source_rows"]=len({x["trace_row"] for x in rows})
    a,b,c=(results[k]["auc"] for k in ("structural","state_only","combined"))
    if a is not None and a>=.75:
        interpretation="structural signal meets the precommitted grouped-CV AUC threshold; this remains a small diagnostic"
    elif b is not None and b>=.75 and (a is None or a<.75):
        interpretation="state-only signal meets threshold; a rule may suffice, transformer structural value not shown"
    elif all(x is None or x<.65 for x in (a,b,c)):
        interpretation="near-boundary: no tested feature set reaches AUC 0.65 under grouped CV"
    else:
        interpretation="near-boundary: AUCs lie between 0.65 and 0.75 or a requested model is unscorable"
    results["interpretation"]=interpretation;results["rows"]=rows
    atomic_json(OUT/"step3-separability.json",results)
    return results


def analyze():
    reg=verify_registration()
    step3=analyze_step3()
    ceiling=[]
    for e in reg["step4a_selection"]:
        p=OUT/"step4a"/f"{e['app']}.s{e['seed']}.d{e['decision']}.one_random_start.json"
        d=json.loads(p.read_text())
        if d["status"] not in ("complete","generator_exhausted"):
            raise ValueError(f"Invalid ceiling search status: {p}")
        if not d["records"]:
            ceiling.append({"seed":e["seed"],"demand":e["demand"],"decision":e["decision"],
                            "baseline_p99_s":d["baseline_p99_s"],"best_p99_s":d["baseline_p99_s"],
                            "best_delta_pct":0.0,"replays":0,"budget_filled":False,
                            "search_status":d["status"],"search_shortfall":100,
                            "cpu_s":float(d.get("terminal_proposal_cpu_s",0.)),
                            "best_candidate_id":None,"first_best_evaluation":None,
                            "exceeds_prior_14_59pct":False,"found_at_least_20pct":False,
                            "no_feasible_alternative_observed":True})
            continue
        best_idx=min(range(len(d["records"])),key=lambda i:(d["records"][i]["p99_s"],i))
        best=d["records"][best_idx]
        ceiling.append({"seed":e["seed"],"demand":e["demand"],"decision":e["decision"],
                        "baseline_p99_s":d["baseline_p99_s"],"best_p99_s":d["best_p99_s"],
                        "best_delta_pct":d["best_delta_vs_f7_pct"],"replays":d["replays_used"],
                        "budget_filled":d["status"]=="complete" and d["replays_used"]==100,
                        "search_status":d["status"],"search_shortfall":100-int(d["replays_used"]),
                        "cpu_s":sum(float(x.get("cpu_s",0.)) for x in d["records"]),
                        "best_candidate_id":d["best_candidate_id"],"first_best_evaluation":best_idx+1,
                        "exceeds_prior_14_59pct":float(d["best_delta_vs_f7_pct"])<=-14.59,
                        "found_at_least_20pct":float(d["best_delta_vs_f7_pct"])<=-20.0})
    sequences=[]
    for t in reg["step4b_selection"]:
        p=OUT/"step4b"/f"660.map-reduce.s{t['seed']}.sequence.json"
        d=json.loads(p.read_text());sequences.append({"seed":d["seed"],"demand":d["demand"],"f7_p99_s":d["f7_p99_s"],"sequence_p99_s":d["sequence_p99_s"],"delta_vs_f7_pct":d["delta_vs_f7_pct"],"stages":d["stages"]})
    ex=[]
    for e in reg["step4c_selection"]:
        arms={}
        for arm in ("f7_start","one_random_start"):
            p=OUT/"step4c"/f"{e['app']}.s{e['seed']}.d{e['decision']}.{arm}.json"
            d=json.loads(p.read_text())
            if d["status"] not in ("complete","generator_exhausted"):
                raise ValueError(f"Invalid ExCamera search status: {p}")
            arms[arm]={"baseline_p99_s":d["baseline_p99_s"],"best_p99_s":d["best_p99_s"],"best_delta_pct":d["best_delta_vs_f7_pct"],"replays":d["replays_used"],"search_status":d["status"],"budget_filled":d["status"]=="complete" and d["replays_used"]==12,"cpu_s":sum(float(x.get("cpu_s",0.)) for x in d["records"])}
        ex.append({"seed":e["seed"],"demand":e["demand"],"decision":e["decision"],"arms":arms,
                   "opportunity_found":True if min(arms[a]["best_delta_pct"] for a in arms)<-2.0 else (None if not all(arms[a]["budget_filled"] for a in arms) else False)})
    output={"registration_sha256":reg["registration_sha256"],"step3":step3,
            "step4a":ceiling,"step4b":sequences,"step4c":ex,
            "step4d_interpretation":{
                "4a": "best-found improvements are lower bounds under the frozen candidate search; no 500-evaluation result proves a global ceiling",
                "4b": "cumulative sequence results are outcome-guided diagnostics on two consumed traces, not a deployable online policy",
                "4c": "three-state ExCamera results are a replication hint only, not a workload-general demand-gating claim"}}
    replay_cpu=[]
    for folder in ("step3","step4a","step4c"):
        for path in (OUT/folder).glob("*.json"):
            if path.name.endswith(".partial.json"):
                continue
            obj=json.loads(path.read_text())
            replay_cpu.extend(float(x.get("cpu_s",0.))+float(x.get("proposal_cpu_s",0.)) for x in obj.get("records",[]))
            replay_cpu.append(float(obj.get("terminal_proposal_cpu_s",0.)))
    for trace in reg["step4b_selection"]:
        seq_path=OUT/"step4b"/f"660.map-reduce.s{trace['seed']}.sequence.json"
        if seq_path.exists():
            seq_obj=json.loads(seq_path.read_text())
            for stage in seq_obj["stages"]:
                ddir=OUT/"step4b"/f"s{trace['seed']}"/f"d{stage['decision']}"
                for path in ddir.glob("candidate-*.json"):
                    obj=json.loads(path.read_text())
                    replay_cpu.append(float(obj["result"].get("cpu_s",0.))+float(obj.get("proposal_cpu_s",0.)))
                replay_cpu.append(float(stage.get("prefix_capture_cpu_s",0.)))
                replay_cpu.append(float(stage.get("generator_exhaustion_cpu_s",0.)))
    for path in (OUT/"parity").glob("*.json"):
        replay_cpu.append(float(json.loads(path.read_text()).get("cpu_s",0.)))
    output["actual_cpu_hours"]=sum(replay_cpu)/3600.0
    atomic_json(OUT/"near-boundary-summary.json",output)
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prepare",action="store_true")
    p.add_argument("--parity",action="store_true")
    p.add_argument("--stage3",action="store_true")
    p.add_argument("--stage4a",action="store_true")
    p.add_argument("--stage4b",action="store_true")
    p.add_argument("--stage4c",action="store_true")
    p.add_argument("--all",action="store_true")
    p.add_argument("--analyze",action="store_true")
    p.add_argument("--workers",type=int,default=6)
    a=p.parse_args()
    if a.prepare:
        prepare();return
    if not any((a.parity,a.stage3,a.stage4a,a.stage4b,a.stage4c,a.all,a.analyze)):
        p.error("choose a stage or --all")
    verify_registration()
    if a.all:
        run_all(a.workers);return
    if a.parity:run_parities(a.workers)
    if a.stage3:run_stage3(a.workers)
    if a.stage4a:run_step4a(a.workers)
    if a.stage4c:run_step4c(a.workers)
    if a.stage4b:run_step4b(a.workers)
    if a.analyze:analyze()


if __name__ == "__main__":
    main()
