"""Matched F7/simple/hindsight readiness-placement runner.

This CLI launches outcomes only when explicitly supplied with a frozen
development manifest and native-F7 reference captures from that manifest.
Importing the module has no simulator side effects.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testbed.diag import host1_outcome_labels as native
from testbed.diag.capture_readiness_forecast import (
    APPS, CAPTURE_CODE_PATHS, F7_EXECUTION_PATHS, SCENARIO_INPUT_PATHS,
    OUT as CAPTURE_OUT, _draw_recorder, _f7_execution_hashes, _runtime_info,
    _dfps_code_paths, _implementation_hashes, _scenario_input_hashes, _sha,
    _workflow_definition_paths, load_manifest,
)
from testbed.diag.forecast_headroom_allocator import ForecastPlacementPolicy
from testbed.diag.forecast_headroom_instrumentation import WorkflowObserver

OUT = ROOT / "results/host-network/readiness-placement"
CODE_PATHS = (
    *CAPTURE_CODE_PATHS,
    *_dfps_code_paths(),
    *F7_EXECUTION_PATHS,
    *SCENARIO_INPUT_PATHS,
    *_workflow_definition_paths(),
    "testbed/diag/host1_joint_retention.py",
    "testbed/diag/forecast_headroom_allocator.py",
    "testbed/diag/run_readiness_placement.py",
)


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _metrics(result: dict) -> dict:
    keys = ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
            "p50_makespan", "p99_makespan", "n_moved", "event_hash")
    out = {}
    for key in keys:
        value = result.get(key)
        if value is None:
            out[key] = None
        elif isinstance(value, (int, np.integer)):
            out[key] = int(value)
        elif isinstance(value, str):
            out[key] = value
        else:
            value = float(value)
            out[key] = value if np.isfinite(value) else None
    return out


def _traffic_per_completion(resources: dict | None, metrics: dict) -> dict:
    resources = resources or {}
    n_completed = int(metrics.get("n_completed") or 0)
    denom = max(1, n_completed)
    return {f"{name}_mb_per_completed": (
                float(resources[name]) / denom if resources.get(name) is not None else None)
            for name in ("same_host_mb", "cross_host_mb", "relocated_mb")}


def _run_policy(entry: dict, mode: str, reference_events: list[dict] | None = None) -> dict:
    sim, adjuster = native.init_sim(
        entry["app"], int(entry["seed"]), entry.get("demand", "medium"),
        trace_window={"trace_row": int(entry["trace_row"]),
                      "trace_offset_min": int(entry["trace_offset_min"])})
    sim.record_requests = True
    sim.track_res = True
    initial_layout_sha = hashlib.sha256(
        np.asarray(sim.cnt.T, dtype=np.int64).tobytes()).hexdigest()
    draw_calls = _draw_recorder(sim)
    observer = WorkflowObserver().install(sim)
    policy = None
    if mode != "f7":
        policy = ForecastPlacementPolicy(
            mode, observer, reference_events=reference_events, horizon=60.0)
        adjuster.placement_policy = policy

    started = time.perf_counter()
    result = sim.run()
    wall_s = time.perf_counter() - started
    sim.check_invariants()
    draw_map = sorted(draw_calls)
    complete_ids = sorted(int(record[0]) for record in sim.request_log)
    return {
        "mode": mode,
        "arrival_hash": native.digest_arrivals(sim),
        "initial_layout_sha256": initial_layout_sha,
        "keyed_draw_sha256": _sha(draw_map),
        "keyed_draw_count": len(draw_map),
        "metrics": _metrics(result),
        "complete_request_ids": complete_ids,
        "complete_request_ids_sha256": _sha(complete_ids),
        "request_makespans_s": [float(value) for value in sim.makespans],
        "resources": result.get("resources"),
        "traffic_diagnostics": _traffic_per_completion(result.get("resources"), _metrics(result)),
        "decision_log": [] if policy is None else policy.decisions,
        "wall_s": wall_s,
        "readiness_event_count": len(observer.ready_events),
    }


def run_case(entry: dict, reference: dict) -> dict:
    if (reference.get("app"), int(reference.get("seed", -1)),
            reference.get("demand"), reference.get("trace_window")) != (
            entry["app"], int(entry["seed"]), entry.get("demand", "medium"),
            {"trace_row": int(entry["trace_row"]),
             "trace_offset_min": int(entry["trace_offset_min"]) }):
        raise ValueError("Native readiness reference does not match the frozen manifest entry")
    if not reference.get("parity") or not all(reference["parity"].values()):
        raise ValueError("Native-F7 reference did not pass its parity gate")
    if not reference.get("readiness_events"):
        raise ValueError("Native-F7 reference has no readiness events for hindsight")
    coverage = reference.get("readiness_coverage") or {}
    if not coverage.get("whole_run_task_label_coverage", False):
        raise ValueError("Native-F7 reference has incomplete task-readiness labels; hindsight is ineligible")
    if reference.get("capture_implementation_sha256") != _implementation_hashes():
        raise ValueError("Native reference was captured with a different forecast implementation")
    if reference.get("f7_execution_sha256") != _f7_execution_hashes():
        raise ValueError("Native reference was captured with different F7 execution code/configuration")
    if reference.get("scenario_input_sha256") != _scenario_input_hashes():
        raise ValueError("Native reference was captured with different workload/network/arrival inputs")
    if reference.get("runtime") != _runtime_info():
        raise ValueError("Native reference was captured with a different Python/NumPy/SciPy runtime")

    simple = _run_policy(entry, "simple")
    hindsight = _run_policy(entry, "hindsight", reference["readiness_events"])
    expected_ids = reference["complete_request_ids"]
    f7_complete = (reference["native_metrics"]["n_unfinished"] == 0
                   and reference["native_metrics"]["n_arrived"] == reference["native_metrics"]["n_completed"]
                   and bool(expected_ids))

    def parity_check(branch: dict) -> dict:
        return {
            "arrivals": branch["arrival_hash"] == reference["arrival_hash"],
            "initial_layout": branch["initial_layout_sha256"] == reference["initial_layout_sha256"],
            "keyed_service_draws": branch["keyed_draw_sha256"] == reference["keyed_draw_sha256"],
            "complete_request_cohort": branch["complete_request_ids"] == expected_ids,
            "complete_reference_cohort": f7_complete,
            "all_arrived_completed": (branch["metrics"]["n_unfinished"] == 0
                                      and branch["metrics"]["n_arrived"] == branch["metrics"]["n_completed"]),
        }

    simple["parity"] = parity_check(simple)
    hindsight["parity"] = parity_check(hindsight)
    for branch in (simple, hindsight):
        branch["eligible_for_p99_gate"] = all(branch["parity"].values())
        if branch["eligible_for_p99_gate"]:
            branch["delta_p99_seconds_vs_f7"] = (
                float(reference["native_metrics"]["p99_makespan"])
                - float(branch["metrics"]["p99_makespan"]))
            branch["delta_p99_percent_vs_f7"] = (
                100.0 * branch["delta_p99_seconds_vs_f7"]
                / float(reference["native_metrics"]["p99_makespan"]))
        else:
            branch["delta_p99_seconds_vs_f7"] = None
            branch["delta_p99_percent_vs_f7"] = None
    if simple["eligible_for_p99_gate"] and hindsight["eligible_for_p99_gate"]:
        hindsight["delta_p99_seconds_vs_simple"] = (
            float(simple["metrics"]["p99_makespan"])
            - float(hindsight["metrics"]["p99_makespan"]))
        hindsight["delta_p99_percent_vs_simple"] = (
            100.0 * hindsight["delta_p99_seconds_vs_simple"]
            / float(simple["metrics"]["p99_makespan"]))
    else:
        hindsight["delta_p99_seconds_vs_simple"] = None
        hindsight["delta_p99_percent_vs_simple"] = None
    return {
        "schema": 1,
        "app": entry["app"], "seed": int(entry["seed"]),
        "demand": entry.get("demand", "medium"),
        "trace_row": int(entry["trace_row"]),
        "trace_offset_min": int(entry["trace_offset_min"]),
        "reference_manifest_sha256": reference["manifest_sha256"],
        "reference_capture_sha256": reference.get("capture_sha256"),
        "f7_reference": {key: reference[key] for key in (
            "arrival_hash", "initial_layout_sha256", "keyed_draw_sha256",
            "complete_request_ids", "complete_request_ids_sha256",
            "native_event_hash", "native_metrics", "native_resources",
            "plain_wall_s", "instrumented_wall_s", "f7_execution_sha256",
            "scenario_input_sha256")},
        "simple": simple,
        "hindsight": hindsight,
    }


def _per_workload_gate(rows: list[dict], app: str) -> dict:
    app_rows = [row for row in rows if row["app"] == app]
    if len(app_rows) != 4:
        return {"status": "incomplete", "n_traces": len(app_rows),
                "required_traces": 4, "simple_repeatable_headroom": False,
                "hindsight_repeatable_gap": False}
    simple = [row["simple_delta_p99_percent"] for row in app_rows]
    hindsight_f7 = [row["hindsight_delta_p99_percent"] for row in app_rows]
    hindsight_simple = [row["hindsight_delta_p99_percent_vs_simple"] for row in app_rows]
    valid = all(value is not None for values in (simple, hindsight_f7, hindsight_simple)
                for value in values)
    if not valid:
        return {"status": "incomplete", "n_traces": 4,
                "simple_repeatable_headroom": False, "hindsight_repeatable_gap": False}
    simple_pass = (sum(value >= 2.0 for value in simple) >= 3
                   and all(value >= -5.0 for value in simple))
    joint_hindsight_pass = (sum(a >= 2.0 and b >= 2.0
                                for a, b in zip(hindsight_f7, hindsight_simple)) >= 3
                            and all(value >= -5.0 for value in hindsight_f7))
    return {"status": "evaluated", "n_traces": 4,
            "simple_repeatable_headroom": bool(simple_pass),
            "simple_win_traces_ge_2_percent": sum(value >= 2.0 for value in simple),
            "simple_worst_delta_percent_vs_f7": min(simple),
            "hindsight_repeatable_gap": bool(joint_hindsight_pass),
            "hindsight_joint_win_traces_ge_2_percent": sum(
                a >= 2.0 and b >= 2.0 for a, b in zip(hindsight_f7, hindsight_simple)),
            "hindsight_worst_delta_percent_vs_f7": min(hindsight_f7)}


def run_manifest(manifest_path: Path, *, reference_dir: Path = CAPTURE_OUT,
                 output_dir: Path = OUT) -> dict:
    manifest, manifest_sha = load_manifest(manifest_path)
    reference_index = json.loads((reference_dir / "capture-index.json").read_text())
    if reference_index.get("manifest_sha256") != manifest_sha:
        raise ValueError("Reference captures belong to a different frozen manifest")
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "placement-index.json"
    if report_path.exists():
        old_report = json.loads(report_path.read_text())
        if old_report.get("manifest_sha256") != manifest_sha:
            raise FileExistsError("Output directory already belongs to a different placement manifest")
    source_hashes = {path: _file_sha(ROOT / path) for path in CODE_PATHS}
    rows = []
    for entry in manifest["entries"]:
        stem = (f"{entry['app']}.r{int(entry['trace_row'])}"
                f".o{int(entry['trace_offset_min'])}.s{int(entry['seed'])}.development")
        reference_path = reference_dir / f"{stem}.json"
        if not reference_path.exists():
            raise FileNotFoundError(f"Missing native-F7 reference capture: {reference_path}")
        reference = json.loads(reference_path.read_text())
        if reference.get("manifest_sha256") != manifest_sha:
            raise ValueError(f"Reference record has wrong manifest hash: {reference_path}")
        output_path = output_dir / f"{stem}.json"
        if output_path.exists():
            row = json.loads(output_path.read_text())
            if (row.get("reference_manifest_sha256") != manifest_sha
                    or row.get("reference_capture_sha256") != _file_sha(reference_path)
                    or row.get("implementation_sha256") != source_hashes):
                raise FileExistsError(f"Existing result belongs to a different freeze: {output_path}")
        else:
            row = run_case(entry, reference)
            row["reference_capture_sha256"] = _file_sha(reference_path)
            row["implementation_sha256"] = source_hashes
            temp = output_path.with_suffix(".part")
            temp.write_text(json.dumps(row, indent=2, allow_nan=False) + "\n")
            temp.replace(output_path)
        rows.append({"path": str(output_path.relative_to(ROOT)), "app": row["app"],
                     "trace_row": row["trace_row"], "seed": row["seed"],
                     "simple_p99_eligible": row["simple"]["eligible_for_p99_gate"],
                     "hindsight_p99_eligible": row["hindsight"]["eligible_for_p99_gate"],
                     "simple_delta_p99_percent": row["simple"]["delta_p99_percent_vs_f7"],
                     "hindsight_delta_p99_percent": row["hindsight"]["delta_p99_percent_vs_f7"],
                     "hindsight_delta_p99_percent_vs_simple":
                         row["hindsight"]["delta_p99_percent_vs_simple"]})
    report = {"schema": 1, "manifest_sha256": manifest_sha,
              "reference_index_sha256": _file_sha(reference_dir / "capture-index.json"),
              "implementation_sha256": source_hashes,
              "runtime": {"python": platform.python_version(), "numpy": np.__version__,
                          "scipy": scipy.__version__},
              "solver": {"name": "scipy.optimize.milp/HiGHS", "scipy_version": scipy.__version__,
                         "time_limit_s": 5.0, "node_limit": 1024,
                         "relative_gap": 0.0, "presolve": False},
              "rows": rows,
              "per_workload_gates": {app: _per_workload_gate(rows, app) for app in APPS},
              "note": "P99 is gated on matched complete cohorts and keyed service draws; no model training."}
    temp_report = report_path.with_suffix(".part")
    temp_report.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    temp_report.replace(report_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--reference-dir", type=Path, default=CAPTURE_OUT)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    args = parser.parse_args()
    print(json.dumps(run_manifest(args.manifest, reference_dir=args.reference_dir,
                                  output_dir=args.output_dir), indent=2))


if __name__ == "__main__":
    main()
