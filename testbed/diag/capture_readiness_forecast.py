"""Capture frozen simple readiness forecasts and native-F7 labels.

This module requires an explicit metadata-only reservation manifest. Importing
it performs no scenario generation or simulation. Each trace is first run as
plain F7 and then with the observer/predictor recorder; the paired runs must
match before any forecast error is reported.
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
from testbed.diag.forecast_headroom_instrumentation import WorkflowObserver
from testbed.diag.readiness_forecast import (
    BIN_S,
    HORIZON_S,
    aggregate_readiness_events,
    forecast_error,
    rate_only_forecast,
)
from testbed.diag.forecast_headroom_signals import simple_ready_bins

APPS = ("660.map-reduce", "680.excamera")
OUT = ROOT / "results/host-network/readiness-forecast"
CAPTURE_CODE_PATHS = (
    "testbed/diag/host1_outcome_labels.py",
    "testbed/diag/forecast_headroom_instrumentation.py",
    "testbed/diag/forecast_headroom_signals.py",
    "testbed/diag/readiness_forecast.py",
    "testbed/diag/capture_readiness_forecast.py",
)
F7_EXECUTION_PATHS = (
    "testbed/frozen_live.py", "testbed/controller_check.py", "testbed/sebs_scenario.py",
    "testbed/diag/host1_replica_destinations.py", "output/data-analysis/frozen2.py",
    "output/data-analysis/frozen_sweep.py", "output/data-analysis/d3s_headroom.py",
    "config/assumptions.yaml",
)
SCENARIO_INPUT_PATHS = (
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "data/traces_cache/F1_dev_top200_devsel.npy",
)


def _workflow_definition_paths() -> tuple[str, ...]:
    directory = ROOT / "input/data/workflows/sebs-flow/600.workflows"
    return tuple(str(path.relative_to(ROOT)) for path in sorted(directory.rglob("*.json")))


def _dfps_code_paths() -> tuple[str, ...]:
    return tuple(str(path.relative_to(ROOT)) for path in sorted((ROOT / "dfps").rglob("*.py")))


def _sha(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"),
                                  allow_nan=False).encode()).hexdigest()


def _implementation_hashes() -> dict[str, str]:
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            for path in CAPTURE_CODE_PATHS}


def _hash_paths(paths) -> dict[str, str]:
    missing = [path for path in paths if not (ROOT / path).is_file()]
    if missing:
        raise FileNotFoundError("Missing frozen study dependencies: " + ", ".join(missing))
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            for path in paths}


def _f7_execution_hashes() -> dict[str, str]:
    return _hash_paths((*_dfps_code_paths(), *F7_EXECUTION_PATHS))


def _scenario_input_hashes() -> dict[str, str]:
    return _hash_paths((*SCENARIO_INPUT_PATHS, *_workflow_definition_paths()))


def _runtime_info() -> dict[str, str]:
    return {"python": platform.python_version(), "numpy": np.__version__,
            "scipy": scipy.__version__}


def _draw_recorder(sim):
    sampler = sim.exec_sampler
    if sampler is None or not hasattr(sampler, "for_run"):
        raise ValueError("Readiness study requires the keyed SeBS service sampler")
    original = sampler.for_run
    calls = []

    def wrapped(function, request_id, task):
        duration = float(original(function, request_id, task))
        calls.append((int(function), int(request_id), int(task), duration))
        return duration

    sampler.for_run = wrapped
    return calls


def _run_native(entry: dict, instrument: bool) -> dict:
    app = str(entry["app"])
    if app not in APPS:
        raise ValueError(f"Readiness scope excludes {app}")
    seed = int(entry["seed"])
    demand = str(entry.get("demand", "medium"))
    trace_window = {"trace_row": int(entry["trace_row"]),
                    "trace_offset_min": int(entry["trace_offset_min"])}
    sim, adjuster = native.init_sim(app, seed, demand, trace_window=trace_window)
    sim.record_requests = True
    initial_layout_sha256 = hashlib.sha256(
        np.asarray(sim.cnt.T, dtype=np.int64).tobytes()).hexdigest()
    draw_calls = _draw_recorder(sim)
    observer = WorkflowObserver().install(sim) if instrument else None
    decisions = []

    if instrument:
        warmup = float(sim.warmup)
        arrival_end = float(sim.duration)
        def capture(s, current, target, workflow_rates, function_rates, actions):
            start_s = float(s.now)
            if (start_s < warmup or start_s >= arrival_end
                    or start_s + HORIZON_S > float(s.t_end) + 1e-9):
                return
            forecast = simple_ready_bins(s, observer, workflow_rates,
                                         horizon=HORIZON_S, bin_s=BIN_S)
            rate_control = rate_only_forecast(s.sc.workflows, workflow_rates,
                                              s.F, HORIZON_S, BIN_S)
            decisions.append({"time_s": start_s,
                              "decision_event_hash": s._hash.hexdigest(),
                              "workflow_rates_per_s": np.asarray(workflow_rates, dtype=float).tolist(),
                              "simple_function_bins": forecast["function_bins"].tolist(),
                              "simple_node_bins": forecast["node_bins"].tolist(),
                              "simple_host_bins": forecast["host_bins"].tolist(),
                              "rate_only_function_bins": rate_control.tolist(),
                              "unforecastable": forecast["unforecastable"],
                              "arrival_history_end_s": forecast["arrival_history_end_s"]})

        adjuster.placement_recorder = capture

    started = time.perf_counter()
    result = sim.run()
    wall_s = time.perf_counter() - started
    sim.check_invariants()
    sorted_draws = sorted(draw_calls)
    completed_ids = sorted(int(record[0]) for record in sim.request_log)
    metric_keys = ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                   "p50_makespan", "p99_makespan", "n_moved")
    metrics = {}
    for key in metric_keys:
        value = result.get(key)
        if value is None:
            metrics[key] = None
        elif isinstance(value, (int, np.integer)):
            metrics[key] = int(value)
        else:
            number = float(value)
            metrics[key] = number if np.isfinite(number) else None
    return {"app": app, "seed": seed, "demand": demand,
            "trace_window": trace_window,
            "trace_row": int(entry["trace_row"]),
            "arrival_hash": native.digest_arrivals(sim),
            "initial_layout_sha256": initial_layout_sha256,
            "keyed_draw_sha256": _sha(sorted_draws),
            "keyed_draw_count": len(sorted_draws),
            "event_hash": result.get("event_hash"),
            "metrics": metrics,
            "resources": result.get("resources"),
            "request_makespans_s": [float(value) for value in sim.makespans],
            "complete_request_ids": completed_ids,
            "complete_request_ids_sha256": _sha(completed_ids),
            "wall_s": wall_s,
            "decisions": decisions,
            "readiness_events": observer.ready_events if observer is not None else None,
            "n_expected_readiness_events": observer.n_expected_tasks if observer is not None else None,
            "n_observed_readiness_events": len(observer.ready_events) if observer is not None else None,
            "label_horizon_end_s": float(sim.t_end),
            "node_to_host": np.asarray(sim.net.hosts).tolist(),
            "n_functions": int(sim.F), "n_nodes": int(sim.N),
            "observer_enabled": bool(instrument)}


def capture_trace(entry: dict) -> dict:
    plain = _run_native(entry, instrument=False)
    measured = _run_native(entry, instrument=True)
    if plain["arrival_hash"] != measured["arrival_hash"]:
        raise ValueError("Arrival streams differ between plain and instrumented F7")
    if plain["initial_layout_sha256"] != measured["initial_layout_sha256"]:
        raise ValueError("Initial layouts differ between plain and instrumented F7")
    if plain["keyed_draw_sha256"] != measured["keyed_draw_sha256"]:
        raise ValueError("Keyed service draws differ between plain and instrumented F7")
    for metric in ("event_hash", "metrics", "request_makespans_s",
                   "complete_request_ids", "complete_request_ids_sha256"):
        if plain[metric] != measured[metric]:
            raise ValueError(f"Observer changed native F7 {metric}")
    if not measured["decisions"]:
        raise ValueError("No complete 60-second readiness forecast horizon was captured")

    rows = []
    for decision in measured["decisions"]:
        labels = aggregate_readiness_events(
            measured["readiness_events"], decision["time_s"], measured["node_to_host"],
            measured["n_functions"], HORIZON_S, BIN_S)
        simple_fn = np.asarray(decision["simple_function_bins"], dtype=float)
        rate_fn = np.asarray(decision["rate_only_function_bins"], dtype=float)
        actual_fn = labels["function_bins"].astype(float)
        simple_host = np.asarray(decision["simple_host_bins"], dtype=float)
        host_error = None
        if not labels["missing_destination"]:
            host_error = forecast_error(simple_host, labels["host_bins"])
        rows.append({**decision,
                     "actual_function_bins": actual_fn.tolist(),
                     "actual_host_bins": labels["host_bins"].tolist(),
                     "missing_host_destinations": labels["missing_destination"],
                     "simple_error": forecast_error(simple_fn, actual_fn),
                     "rate_only_error": forecast_error(rate_fn, actual_fn),
                     "simple_host_diagnostic_error": host_error})
    host_error_rows = [row for row in rows if row["simple_host_diagnostic_error"] is not None]
    total_host_error = (forecast_error(
        np.concatenate([np.asarray(row["simple_host_bins"], dtype=float).ravel()
                        for row in host_error_rows]),
        np.concatenate([np.asarray(row["actual_host_bins"], dtype=float).ravel()
                        for row in host_error_rows])) if host_error_rows else None)
    return {"schema": 2, "app": measured["app"], "seed": measured["seed"],
            "demand": measured["demand"], "trace_window": measured["trace_window"],
            "trace_row": measured["trace_row"],
            "arrival_hash": measured["arrival_hash"],
            "initial_layout_sha256": measured["initial_layout_sha256"],
            "keyed_draw_sha256": measured["keyed_draw_sha256"],
            "keyed_draw_count": measured["keyed_draw_count"],
            "capture_implementation_sha256": _implementation_hashes(),
            "runtime": _runtime_info(),
            "native_event_hash": measured["event_hash"],
            "native_metrics": measured["metrics"],
            "native_resources": measured["resources"],
            "complete_request_ids": measured["complete_request_ids"],
            "complete_request_ids_sha256": measured["complete_request_ids_sha256"],
            "readiness_events": measured["readiness_events"],
            "f7_execution_sha256": _f7_execution_hashes(),
            "scenario_input_sha256": _scenario_input_hashes(),
            "readiness_coverage": {
                "expected_events_for_successfully_planned_requests": measured["n_expected_readiness_events"],
                "observed_events": measured["n_observed_readiness_events"],
                "whole_run_task_label_coverage": (
                    measured["n_expected_readiness_events"] == measured["n_observed_readiness_events"]),
                "label_horizon_end_s": measured["label_horizon_end_s"]},
            "parity": {"event_hash": True, "arrival_hash": True,
                       "initial_layout": True, "keyed_draws": True,
                       "metrics_and_request_cohort": True},
            "plain_wall_s": plain["wall_s"], "instrumented_wall_s": measured["wall_s"],
            "decisions": rows,
            "total_simple_error": forecast_error(
                np.concatenate([np.asarray(row["simple_function_bins"], dtype=float).ravel()
                                for row in rows]),
                np.concatenate([np.asarray(row["actual_function_bins"], dtype=float).ravel()
                                for row in rows])),
            "total_rate_only_error": forecast_error(
                np.concatenate([np.asarray(row["rate_only_function_bins"], dtype=float).ravel()
                                for row in rows]),
                np.concatenate([np.asarray(row["actual_function_bins"], dtype=float).ravel()
                                for row in rows])),
            "total_simple_host_diagnostic_error": total_host_error,
            "n_host_diagnostic_decisions": len(host_error_rows)}


def load_manifest(path: Path) -> tuple[dict, str]:
    data = json.loads(path.read_text())
    entries = data.get("entries")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Manifest must contain reserved trace-window entries")
    seen_windows = set()
    app_windows = {app: 0 for app in APPS}
    app_rows = {app: set() for app in APPS}
    app_seeds = {app: set() for app in APPS}
    for entry in entries:
        if entry.get("app") not in APPS:
            raise ValueError(f"Manifest app outside frozen scope: {entry.get('app')}")
        row = int(entry["trace_row"])
        offset = int(entry["trace_offset_min"])
        if row < 0 or offset < 0:
            raise ValueError("Trace row and offset must be nonnegative metadata identifiers")
        key = (entry["app"], row, offset)
        if key in seen_windows:
            raise ValueError(f"Duplicate source window in manifest: {key}")
        seen_windows.add(key)
        if row in app_rows[entry["app"]]:
            raise ValueError(f"A workload's four windows must use distinct source rows: {entry['app']} row {row}")
        app_rows[entry["app"]].add(row)
        seed = int(entry["seed"])
        if seed in app_seeds[entry["app"]]:
            raise ValueError(f"A workload's four windows must use distinct seeds: {entry['app']} seed {seed}")
        app_seeds[entry["app"]].add(seed)
        if entry.get("split") != "development":
            raise ValueError("This capture stage accepts development windows only")
        if entry.get("demand", "medium") != "medium":
            raise ValueError("The registered initial stage uses nominal medium demand only")
        app_windows[entry["app"]] += 1
    if any(app_windows[app] != 4 for app in APPS):
        raise ValueError(f"The registered development manifest requires four windows per workload: {app_windows}")
    return data, _sha(data)


def _error_from_capture_group(captures: list[dict], prediction_key: str) -> dict:
    predicted, actual = [], []
    for capture in captures:
        for decision in capture["decisions"]:
            predicted.append(np.asarray(decision[prediction_key], dtype=float).ravel())
            actual.append(np.asarray(decision["actual_function_bins"], dtype=float).ravel())
    if not predicted:
        return {"mae_tasks_per_bin_function": None,
                "absolute_error_tasks": 0.0, "actual_tasks": 0.0, "wape": None}
    return forecast_error(np.concatenate(predicted), np.concatenate(actual))


def _host_error_from_capture_group(captures: list[dict]) -> dict:
    predicted, actual = [], []
    for capture in captures:
        for decision in capture["decisions"]:
            if decision["simple_host_diagnostic_error"] is None:
                continue
            predicted.append(np.asarray(decision["simple_host_bins"], dtype=float).ravel())
            actual.append(np.asarray(decision["actual_host_bins"], dtype=float).ravel())
    if not predicted:
        return {"n_decisions": 0, "mae_tasks_per_bin_function": None,
                "absolute_error_tasks": 0.0, "actual_tasks": 0.0, "wape": None}
    return {"n_decisions": len(predicted),
            **forecast_error(np.concatenate(predicted), np.concatenate(actual))}


def capture_manifest(manifest_path: Path, *, output_dir: Path = OUT) -> dict:
    manifest, manifest_sha = load_manifest(manifest_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    index_path = output_dir / "capture-index.json"
    if index_path.exists():
        old_index = json.loads(index_path.read_text())
        if old_index.get("manifest_sha256") != manifest_sha:
            raise FileExistsError("Output directory already belongs to a different readiness manifest")
    rows = []
    captures = []
    for entry in manifest["entries"]:
        key = (f"{entry['app']}.r{int(entry['trace_row'])}"
               f".o{int(entry['trace_offset_min'])}.s{int(entry['seed'])}"
               f".{entry.get('split', 'development')}")
        output = output_dir / f"{key}.json"
        if output.exists():
            row = json.loads(output.read_text())
            expected_window = {"trace_row": int(entry["trace_row"]),
                               "trace_offset_min": int(entry["trace_offset_min"])}
            if (row.get("schema") != 2 or row.get("manifest_sha256") != manifest_sha
                    or row.get("trace_window") != expected_window
                    or row.get("capture_implementation_sha256") != _implementation_hashes()
                    or row.get("f7_execution_sha256") != _f7_execution_hashes()
                    or row.get("scenario_input_sha256") != _scenario_input_hashes()
                    or row.get("runtime") != _runtime_info()):
                raise ValueError(f"Existing readiness record does not match frozen entry: {output}")
        else:
            row = capture_trace(entry)
            row["manifest_sha256"] = manifest_sha
            temp = output.with_suffix(".part")
            temp.write_text(json.dumps(row, indent=2, allow_nan=False) + "\n")
            temp.replace(output)
        captures.append(row)
        rows.append({"path": str(output.relative_to(ROOT)), "app": row["app"],
                     "seed": row["seed"], "trace_row": row["trace_row"],
                     "decisions": len(row["decisions"]),
                     "capture_implementation_sha256": row["capture_implementation_sha256"],
                     "simple_wape": row["total_simple_error"]["wape"],
                     "rate_only_wape": row["total_rate_only_error"]["wape"],
                     "simple_host_diagnostic_wape": (
                         None if row["total_simple_host_diagnostic_error"] is None
                         else row["total_simple_host_diagnostic_error"]["wape"])})
    groups = {}
    for capture in captures:
        groups.setdefault((capture["app"], int(capture["trace_row"])), []).append(capture)
    grouped = [{"app": app, "trace_row": trace_row, "n_windows": len(group),
                "simple_error": _error_from_capture_group(group, "simple_function_bins"),
                "rate_only_error": _error_from_capture_group(group, "rate_only_function_bins"),
                "simple_host_diagnostic_error": _host_error_from_capture_group(group)}
               for (app, trace_row), group in sorted(groups.items())]
    report = {"schema": 2, "manifest_sha256": manifest_sha, "rows": rows,
              "source_row_grouped_errors": grouped,
              "note": "Forecast capture and error check only; no placement arm or model training."}
    temp_index = index_path.with_suffix(".part")
    temp_index.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    temp_index.replace(index_path)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    args = parser.parse_args()
    report = capture_manifest(args.manifest, output_dir=args.output_dir)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
