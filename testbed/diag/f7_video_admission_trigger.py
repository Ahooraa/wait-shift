"""Matched MapReduce+Video admission-trigger follow-up for Stage A.2.

Registration: knowledge/synthesis/f7-multi-workflow-burst-p99.md.
The saved Stage A step-F7 and Stage A.1 steady-mixed runs are references;
this runner creates only the registered delta=0 and delta=12 trigger cells.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed" / "diag"))

import numpy as np  # noqa: E402
import f7_multi_workflow_burst as base  # noqa: E402
from testbed import frozen_live as FL  # noqa: E402

STUDY = "f7-video-admission-trigger-v1"
OUT = base.OUT / "admission-trigger-v1-capture-retry"
PREFLIGHT = OUT / "preflight.json"
SEEDS = (10020, 10021)
DELTAS = (0.0, 12.0)
VIDEO = "650.vid"
MR = "660.map-reduce"
END_S = base.END_S
WINDOW_START = base.STEP_S


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def json_safe(obj):
    """Keep strict JSON while representing unavailable diagnostic scores as null."""
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(json_safe(obj), indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def relpath_hashes(paths) -> dict[str, str]:
    return {str(p.relative_to(ROOT)): base.digest_file(p) for p in paths}


def code_hashes() -> dict[str, str]:
    out = base.code_hashes()
    for rel in ("testbed/diag/f7_multi_workflow_burst_steady.py",
                "testbed/diag/f7_video_admission_trigger.py"):
        out[rel] = base.digest_file(ROOT / rel)
    return dict(sorted(out.items()))


def case_paths(seed: int) -> dict[str, Path]:
    pair = "mr-video"
    return {
        "stage_a": base.OUT / "runs" / pair / f"s{seed}" / "mixed.json",
        "steady": base.OUT / "steady-mixed-v1" / "runs" / pair / f"s{seed}" / "steady-mixed.json",
        "input_preflight": base.INPUTS / pair / f"s{seed}" / "preflight.json",
        "arrivals_video": base.INPUTS / pair / f"s{seed}" / f"arrivals-{VIDEO}.jsonl",
        "arrivals_mr": base.INPUTS / pair / f"s{seed}" / f"arrivals-{MR}.jsonl",
        "steady_preflight": base.OUT / "steady-mixed-v1" / "preflight.json",
    }


def verify_case(seed: int, data: dict) -> dict:
    paths = case_paths(seed)
    for name in ("stage_a", "steady", "input_preflight", "arrivals_video", "arrivals_mr",
                 "steady_preflight"):
        if not paths[name].is_file():
            raise FileNotFoundError(paths[name])
    old = json.loads(paths["stage_a"].read_text())
    steady = json.loads(paths["steady"].read_text())
    case = json.loads(paths["input_preflight"].read_text())
    steady_pre = json.loads(paths["steady_preflight"].read_text())
    if old.get("status") != "complete" or steady.get("status") != "complete":
        raise RuntimeError(f"saved reference outcome incomplete for seed {seed}")
    if steady_pre.get("status", steady_pre.get("preflight")) != "PASS":
        raise RuntimeError("Stage A.1 preflight is not PASS")
    if not steady.get("post13_arrivals_match_stage_a") or not steady.get("keyed_draws_match"):
        raise RuntimeError(f"Stage A.1 parity failed for seed {seed}")
    if not steady.get("per_workflow"):
        raise RuntimeError(f"Stage A.1 workflow cohorts missing for seed {seed}")
    if data["scenario_hash"] != old["scenario_hash"] or data["initial_layout_hash"] != old["initial_layout_hash"]:
        raise RuntimeError(f"scenario/layout hash mismatch for seed {seed}")
    if data["arm_arrival_hashes"]["mixed"] != old["arrival_hash"]:
        raise RuntimeError(f"mixed arrival hash mismatch for seed {seed}")
    if data["arrival_hashes"] != old["arrival_stream_hashes"]:
        raise RuntimeError(f"per-workflow arrival stream hashes differ for seed {seed}")
    if data["service_draw_hashes"] != old["keyed_service_draw_potential_hashes"]:
        raise RuntimeError(f"keyed service draw hashes differ for seed {seed}")
    if not case.get("all_checks_pass") or case.get("scenario_hash") != data["scenario_hash"]:
        raise RuntimeError(f"saved input preflight mismatch for seed {seed}")
    if steady.get("scenario_hash") != data["scenario_hash"] or steady.get("initial_layout_hash") != data["initial_layout_hash"]:
        raise RuntimeError(f"Stage A.1 scenario/layout mismatch for seed {seed}")
    if steady.get("source_arrival_hashes") != data["arrival_hashes"]:
        raise RuntimeError(f"Stage A.1 source arrival hash mismatch for seed {seed}")
    expected_a = [x for x in data["streams"][MR] if x["t"] >= WINDOW_START]
    expected_v = [x for x in data["streams"][VIDEO] if x["t"] >= WINDOW_START]
    if len(expected_a) != old["per_workflow"][MR]["n_arrived_poststep"]:
        raise RuntimeError(f"MapReduce arrival cohort size mismatch for seed {seed}")
    if len(expected_v) != old["per_workflow"][VIDEO]["n_arrived_poststep"]:
        raise RuntimeError(f"Video arrival cohort size mismatch for seed {seed}")
    first_video = min(x["t"] for x in data["streams"][VIDEO])
    if abs(first_video - float(case["B_first_arrival_s"])) > 1e-12:
        raise RuntimeError(f"first Video arrival differs from frozen record for seed {seed}")
    return {
        "seed": seed,
        "scenario_hash": data["scenario_hash"],
        "initial_layout_hash": data["initial_layout_hash"],
        "mixed_arrival_hash": data["arm_arrival_hashes"]["mixed"],
        "arrival_stream_hashes": data["arrival_hashes"],
        "service_draw_hashes": data["service_draw_hashes"],
        "first_video_arrival_s": first_video,
        "case_file_sha256": relpath_hashes(paths.values()),
        "reference_p99_s": {
            "step": {k: v["p99_makespan_s"] for k, v in old["per_workflow"].items()},
            "steady": {k: v["p99_makespan_s"] for k, v in steady["per_workflow"].items()},
        },
    }


def preflight() -> dict:
    if PREFLIGHT.exists():
        raise FileExistsError(f"frozen trigger preflight already exists: {PREFLIGHT}")
    old_pre = json.loads(base.PRECHECK.read_text())
    steady_pre = json.loads((base.OUT / "steady-mixed-v1" / "preflight.json").read_text())
    if old_pre.get("preflight") != "PASS" or old_pre.get("runs_authorized") != 12:
        raise RuntimeError("Stage A preflight is not PASS")
    if code_hashes() != {**old_pre["code_sha256"],
                        **{"testbed/diag/f7_multi_workflow_burst_steady.py": code_hashes()["testbed/diag/f7_multi_workflow_burst_steady.py"],
                           "testbed/diag/f7_video_admission_trigger.py": code_hashes()["testbed/diag/f7_video_admission_trigger.py"]}}:
        raise RuntimeError("Stage A frozen code has changed")
    if steady_pre.get("status", steady_pre.get("preflight")) != "PASS" or steady_pre.get("stage_b_authorized") is not False:
        raise RuntimeError("Stage A.1 frozen preflight is invalid")
    if OUT.exists():
        raise FileExistsError(f"trigger output exists before preflight: {OUT}")
    cases = []
    for seed in SEEDS:
        data = base.make_inputs("mr-video", seed)
        cases.append(verify_case(seed, data))
    paths = [base.PRECHECK, base.RESERVATION,
             base.OUT / "steady-mixed-v1" / "preflight.json",
             ROOT / "knowledge/synthesis/f7-multi-workflow-burst-p99.md",
             base.OUT / "admission-trigger-v1" / "preflight.json"]
    for seed in SEEDS:
        paths.extend(case_paths(seed).values())
        for delta in DELTAS:
            paths.append(base.OUT / "admission-trigger-v1" / "runs" / f"s{seed}" /
                         f"delta{int(delta)}.trigger-fire.log")
    result = {
        "study": STUDY,
        "preflight": "PASS",
        "capture_attempt": 2,
        "prior_attempt": {
            "directory": str((base.OUT / "admission-trigger-v1").relative_to(ROOT)),
            "status": "invalid_capture",
            "reason": "all four registered simulations ran, but strict JSON serialization rejected NaN values in F7 diagnostic score fields; no P99 result files were saved",
            "trigger_logs_preserved": True,
            "policy_inputs_thresholds_unchanged": True,
        },
        "valid_outcomes_started": False,
        "authorized_cells": [{"seed": s, "delta_s": d} for s in SEEDS for d in DELTAS],
        "arm_roles": {"delta_0": "diagnostic", "delta_12": "primary"},
        "checks": {
            "same_arrivals_layout_service_draw_inputs": True,
            "single_scheduled_fire_per_trace_arm": True,
            "run_event_calls_same_o3s_decide_method": True,
            "scheduled_t72_callback_preserved": True,
            "independent_minimum_interval_guard": False,
        },
        "trigger_call_semantics": "Call O3SimAdjuster.decide(sim), the same re-layout decision method called by O3SimAdjuster.run at a scheduled re-layout. This direct trigger bypasses the scheduler's sim.now >= next_dec timing gate; frozen7 has no separate minimum-interval guard. Do not change next_dec, so its existing 70 s threshold is still processed at t=72.",
        "one_shot_semantics": "Schedule exactly one event per cell at first_video_arrival + delta; a fired guard raises on a duplicate invocation. Further Video arrivals do not schedule triggers.",
        "code_sha256": code_hashes(),
        "source_sha256": relpath_hashes(paths),
        "cases": cases,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    write_json(PREFLIGHT, result)
    return result


def assert_frozen() -> dict:
    if not PREFLIGHT.is_file():
        raise RuntimeError("trigger preflight has not been frozen")
    pre = json.loads(PREFLIGHT.read_text())
    if pre.get("preflight") != "PASS" or pre.get("valid_outcomes_started") is not False:
        raise RuntimeError("trigger preflight gate is invalid")
    if code_hashes() != pre["code_sha256"]:
        raise RuntimeError("code changed after trigger freeze")
    for rel, digest in pre["source_sha256"].items():
        if base.digest_file(ROOT / rel) != digest:
            raise RuntimeError(f"frozen source changed after preflight: {rel}")
    return pre


def run_cell(seed: int, delta: float) -> dict:
    pre = assert_frozen()
    if seed not in SEEDS or delta not in DELTAS:
        raise ValueError(f"unregistered cell seed={seed}, delta={delta}")
    name = f"delta{int(delta)}"
    dest = OUT / "runs" / f"s{seed}" / f"{name}.json"
    if dest.exists() or dest.with_suffix(".running.json").exists():
        raise FileExistsError(f"refusing to overwrite trigger cell: {dest}")
    data = base.make_inputs("mr-video", seed)
    case = verify_case(seed, data)
    records = data["arm_records"]["mixed"]
    rid_map = data["rid_maps"]["mixed"]
    sampler = base.StableSampler(data["sampler"], rid_map)
    sc = data["scenario"]
    sc.arrivals = [(float(r["t"]), int(r["wid"]), int(r["origin"])) for r in records]
    sc.meta.update(arrivals="paired-independent-poisson-burst", duration_s=END_S,
                   n_arrivals=len(records), workflows=list(data["apps"]),
                   rho=0.8, rho_effective=0.8,
                   rate_per_s=sum(data["rates"].values()))
    sim, adj = FL.build(sc, data["X0"], seed, arm="frozen7",
                        warmup=base.WARMUP_S, duration=END_S,
                        exec_sampler=sampler, record_requests=False)
    if adj.churn.get("event_relayout") or adj.churn.get("fast_scale") or adj.churn.get("fast"):
        raise RuntimeError("registered frozen7 arm unexpectedly enables another trigger mechanism")
    first_video = case["first_video_arrival_s"]
    fire_at = float(first_video + delta)
    fired = []
    function_names = list(sim.sc.meta["function_names"])
    video_function_ids = sorted(set(int(f) for f in sim.sc.workflows[1].ft))

    def fire(_a, _b, _c):
        if fired:
            raise RuntimeError(f"duplicate admission trigger at t={sim.now:.12f}")
        if abs(sim.now - fire_at) > 1e-10:
            raise RuntimeError(f"trigger fired at {sim.now:.12f}, expected {fire_at:.12f}")
        next_dec_before = float(adj.next_dec)
        if abs(next_dec_before - 70.0) > 1e-9:
            raise RuntimeError(f"scheduled threshold drifted before trigger: next_dec={next_dec_before}")
        scheduled_callback = math.ceil((next_dec_before - 1e-9) / float(sim.interval)) * float(sim.interval)
        if abs(scheduled_callback - 72.0) > 1e-9:
            raise RuntimeError(f"next scheduled callback is {scheduled_callback}, expected 72 s")
        queue_depth = {
            function_names[f]: int(sum(len(sim.queue[k][f]) for k in range(sim.N)))
            for f in video_function_ids
        }
        replicas_before = {function_names[f]: int(sim.cnt[f].sum()) for f in range(sim.F)}
        log_before = len(adj.log)
        # Match O3SimAdjuster.run's re-layout bookkeeping, but do not alter its
        # next_dec deadline; the ordinary scheduled callback remains at t=72.
        adj._last_relayout_t = float(sim.now)
        switched = bool(adj.decide(sim))
        if len(adj.log) != log_before + 1:
            raise RuntimeError("trigger did not produce exactly one F7 re-layout decision log")
        if abs(float(adj.next_dec) - next_dec_before) > 1e-12:
            raise RuntimeError("trigger changed the scheduled re-layout deadline")
        replicas_after = {function_names[f]: int(sim.cnt[f].sum()) for f in range(sim.F)}
        actual_after = {}
        for f, fname in enumerate(function_names):
            actual_after[fname] = int(sum(len(sim.inst[k][f]) for k in range(sim.N)))
        rec = {
            "timestamp_s": float(sim.now),
            "delta_s": float(delta),
            "video_first_arrival_s": float(first_video),
            "scheduled_next_dec_threshold_s": next_dec_before,
            "scheduled_callback_preserved_s": scheduled_callback,
            "scheduled_threshold_after_trigger_s": float(adj.next_dec),
            "method": "O3SimAdjuster.decide(sim)",
            "scheduler_timing_gate_bypassed": True,
            "separate_minimum_interval_gate_configured": False,
            "decision_switched_layout": switched,
            "video_queue_depth_by_function_before_decision": queue_depth,
            "replica_counts_by_function_before_decision": replicas_before,
            "replica_counts_by_function_after_decision": replicas_after,
            "actual_instances_by_function_after_decision": actual_after,
            "adj_decision_log": adj.log[-1],
        }
        fired.append(rec)
        line = "F7_TRIGGER_FIRE " + json.dumps(json_safe(rec), sort_keys=True,
                                                 separators=(",", ":"), allow_nan=False)
        fire_log = dest.with_suffix(".trigger-fire.log")
        fire_log.parent.mkdir(parents=True, exist_ok=True)
        with fire_log.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        print(line, flush=True)

    sim._ev_video_admission_trigger = fire
    sim._at(fire_at, "video_admission_trigger")

    expected = {app: set() for app in data["apps"]}
    for rec in records:
        if WINDOW_START <= float(rec["t"]) < END_S:
            expected[rec["app"]].add(int(rec["stable_req"]))
    completed = {app: [] for app in data["apps"]}
    orig_done = sim._ev_done

    def done(ins, token, c):
        run = ins.run
        req = run.req if run is not None else None
        is_last = req is not None and int(req.left) == 1
        orig_done(ins, token, c)
        if is_last and req.t_done is not None and WINDOW_START <= float(req.t_arr) < END_S:
            stable = int(rid_map[int(req.id)])
            app = data["apps"][int(req.wf.id)]
            completed[app].append({"stable_req": stable,
                                   "makespan_s": float(req.t_done - req.t_arr)})

    sim._ev_done = done
    marker = dest.with_suffix(".running.json")
    heartbeat = dest.with_suffix(".heartbeat.log")
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    write_json(marker, {"study": STUDY, "seed": seed, "delta_s": delta,
                        "pid": os.getpid(), "started_unix": time.time(),
                        "preflight_sha256": base.digest_file(PREFLIGHT)})
    wall0 = time.monotonic()
    try:
        metrics = sim.run()
    except Exception as exc:
        marker.unlink(missing_ok=True)
        write_json(dest.with_suffix(".failed.json"), {
            "study": STUDY, "seed": seed, "delta_s": delta,
            "status": "failed", "error": f"{type(exc).__name__}: {exc}"})
        raise
    wall_s = time.monotonic() - wall0
    marker.unlink(missing_ok=True)
    if len(fired) != 1:
        raise RuntimeError(f"expected exactly one trigger fire, observed {len(fired)}")

    by_app = {}
    for app in data["apps"]:
        rows = sorted(completed[app], key=lambda x: x["stable_req"])
        got = {int(x["stable_req"]) for x in rows}
        missing = expected[app] - got
        lat = np.asarray([x["makespan_s"] for x in rows], dtype=float)
        by_app[app] = {
            "n_arrived_poststep": len(expected[app]),
            "n_completed_poststep": len(rows),
            "n_unfinished_poststep": len(missing),
            "arrived_ids_sha256": sha(canonical(sorted(expected[app]))),
            "completed_ids_sha256": sha(canonical(sorted(got))),
            "p99_makespan_s": float(np.percentile(lat, 99)) if len(lat) else None,
            "mean_makespan_s": float(np.mean(lat)) if len(lat) else None,
            "p50_makespan_s": float(np.percentile(lat, 50)) if len(lat) else None,
        }
    expected_xor = 0
    for value in data["arm_service_draw_runtime_xors"]["mixed"].values():
        expected_xor ^= int(value, 16)
    expected_calls = int(sum(data["arm_service_draw_counts"]["mixed"].values()))
    draw_match = sampler.calls == expected_calls and sampler.xor == expected_xor
    arrival_match = data["arm_arrival_hashes"]["mixed"] == case["mixed_arrival_hash"]
    cohort_complete = all(v["n_unfinished_poststep"] == 0 for v in by_app.values())
    if not draw_match or not arrival_match or not cohort_complete:
        raise RuntimeError(f"parity/completion gate failed: draws={draw_match}, arrivals={arrival_match}, complete={cohort_complete}")

    refs = case["reference_p99_s"]
    base_video_step = float(refs["step"][VIDEO])
    base_video_steady = float(refs["steady"][VIDEO])
    video_cutoff = base_video_step - 0.5 * (base_video_step - base_video_steady)
    mr_cutoff = float(refs["step"][MR]) * 1.05
    video_p99 = float(by_app[VIDEO]["p99_makespan_s"])
    mr_p99 = float(by_app[MR]["p99_makespan_s"])
    result = {
        "study": STUDY, "pair": "mr-video", "seed": seed,
        "arm": name, "delta_s": float(delta), "status": "complete",
        "arrival_window_s": [WINDOW_START, END_S], "drain_to_completion": True,
        "scenario_hash": data["scenario_hash"],
        "initial_layout_hash": data["initial_layout_hash"],
        "arrival_hash": data["arm_arrival_hashes"]["mixed"],
        "keyed_service_draw_actual_call_count": sampler.calls,
        "keyed_service_draw_expected_call_count": expected_calls,
        "keyed_service_draw_actual_multiset_xor": f"{sampler.xor:064x}",
        "keyed_service_draw_expected_multiset_xor": f"{expected_xor:064x}",
        "keyed_service_draw_runtime_match": draw_match,
        "keyed_service_draw_actual_sequence_hash": sampler.digest.hexdigest(),
        "cohort_complete": cohort_complete,
        "per_workflow": by_app,
        "trigger_fires": fired,
        "trigger_fire_count": len(fired),
        "thresholds": {
            "video_p99_max_s": video_cutoff,
            "mapreduce_p99_max_s": mr_cutoff,
            "video_pass": video_p99 <= video_cutoff,
            "mapreduce_pass": mr_p99 <= mr_cutoff,
            "cell_pass": video_p99 <= video_cutoff and mr_p99 <= mr_cutoff,
        },
        "completion_metrics": {k: metrics.get(k) for k in (
            "n_arrived", "n_completed", "n_unfinished", "p99_makespan", "avg_makespan",
            "n_moved", "n_adjust", "n_noop_adjust")},
        "adjuster_decision_log": adj.log,
        "wall_s": wall_s, "event_hash": metrics.get("event_hash"),
        "frozen_code_sha256": pre["code_sha256"],
        "preflight_sha256": base.digest_file(PREFLIGHT),
    }
    write_json(dest, result)
    return {"path": str(dest), "seed": seed, "delta_s": delta,
            "video_p99_s": video_p99, "mapreduce_p99_s": mr_p99,
            "trigger_time_s": fired[0]["timestamp_s"],
            "video_pass": result["thresholds"]["video_pass"],
            "mapreduce_pass": result["thresholds"]["mapreduce_pass"],
            "status": result["status"], "wall_s": wall_s}


def summarize() -> dict:
    if not PREFLIGHT.is_file():
        raise RuntimeError("no frozen trigger preflight")
    rows = []
    for seed in SEEDS:
        for delta in DELTAS:
            p = OUT / "runs" / f"s{seed}" / f"delta{int(delta)}.json"
            if not p.is_file():
                continue
            rows.append(json.loads(p.read_text()))
    by = {(r["seed"], r["delta_s"]): r for r in rows}
    arms = {}
    for delta in DELTAS:
        cells = [by.get((seed, delta)) for seed in SEEDS]
        complete = all(c is not None and c["status"] == "complete" for c in cells)
        passed = complete and all(c["thresholds"]["cell_pass"] for c in cells)
        arms[str(int(delta))] = {"complete": complete, "pass_both_seeds": passed,
                                 "cells": [None if c is None else {
                                     "seed": c["seed"],
                                     "video_p99_s": c["per_workflow"][VIDEO]["p99_makespan_s"],
                                     "mapreduce_p99_s": c["per_workflow"][MR]["p99_makespan_s"],
                                     "cell_pass": c["thresholds"]["cell_pass"],
                                 } for c in cells]}
    d0, d12 = arms["0"]["pass_both_seeds"], arms["12"]["pass_both_seeds"]
    if arms["0"]["complete"] and arms["12"]["complete"]:
        mapping = {
            (True, False): "Timing confirmed: Δ=12 passes while Δ=0 fails.",
            (True, True): "Any tested admission trigger helps; this does not establish that the 12-second evidence delay is required.",
            (False, False): "Timing is not the constraint; next candidate is incumbent-prioritizing sizing or a placement constraint one re-layout cannot undo.",
            (False, True): "Unexpected ordering; check measurement error or interaction with the scheduled t=72 re-layout before concluding.",
        }
        interpretation = mapping[(d12, d0)]
    else:
        interpretation = "Incomplete: wait for all four registered cells; do not interpret a partial arm."
    out = {"study": STUDY, "expected_cells": 4, "completed_cells": len(rows),
           "arms": arms, "interpretation": interpretation,
           "stage_b_authorized": False}
    write_json(OUT / "summary.json", out)
    return out


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight")
    rp = sub.add_parser("run")
    rp.add_argument("--seed", type=int, required=True)
    rp.add_argument("--delta", type=float, required=True, choices=DELTAS)
    bp = sub.add_parser("batch")
    bp.add_argument("--workers", type=int, default=4)
    sub.add_parser("summary")
    args = parser.parse_args()
    if args.cmd == "preflight":
        print(json.dumps(preflight(), indent=2), flush=True)
    elif args.cmd == "run":
        print(json.dumps(run_cell(args.seed, args.delta), indent=2), flush=True)
    elif args.cmd == "batch":
        jobs = [(seed, delta) for seed in SEEDS for delta in DELTAS]
        done = []
        with ProcessPoolExecutor(max_workers=max(1, min(int(args.workers), 4))) as pool:
            futures = {pool.submit(run_cell, *job): job for job in jobs}
            for future in as_completed(futures):
                answer = future.result()
                done.append(answer)
                print(json.dumps({"finished": len(done), "total": len(jobs), **answer}), flush=True)
        print(json.dumps(summarize(), indent=2), flush=True)
    elif args.cmd == "summary":
        print(json.dumps(summarize(), indent=2), flush=True)


if __name__ == "__main__":
    main()
