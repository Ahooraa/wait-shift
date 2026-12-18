"""Metadata-only reservation for the critical-task bottleneck diagnostic.

This creates a training manifest only. It does not create an evaluation
manifest and does not read result metrics or other outcome fields.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/critical-task-bottleneck-v1"
APPS = ("690.ml", "660.map-reduce")
SPAN_MIN = 16
MIN_SAME_ROW_GAP_MIN = 30
START_SEED = 1400
N_TRAIN = 4
HELD_OUT = {7, 8, 9, 10}


def field(prefix: str, name: str):
    match = re.search(
        rf'"{re.escape(name)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)',
        prefix,
    )
    if not match:
        return None
    token = match.group(1)
    return json.loads(token) if token.startswith('"') else (
        float(token) if "." in token else int(token))


def manifest_windows(value):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if "trace_row" in item and "trace_offset_min" in item:
                try:
                    yield int(item["trace_row"]), int(item["trace_offset_min"])
                except (TypeError, ValueError):
                    pass
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def main():
    if OUT.exists():
        raise SystemExit(f"reservation output already exists; refusing overwrite: {OUT}")

    listing = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', "results", "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    used_seeds = {app: set() for app in APPS}
    used_windows = set()
    for relative in listing:
        path = ROOT / relative
        try:
            # Parse only a bounded metadata prefix; never open outcome fields.
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        app = field(prefix, "app")
        seed = field(prefix, "seed")
        row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if app in used_seeds and seed is not None:
            used_seeds[app].add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), int(offset)))

    manifests = sorted((ROOT / "results").rglob("*seed-reservation.json"))
    for path in manifests:
        try:
            value = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(value, dict) and any(app in value.get("apps", []) for app in APPS):
            for key in ("seeds", "training_seeds", "evaluation_seeds"):
                for seed in value.get(key, []):
                    if str(seed).isdigit():
                        for app in APPS:
                            used_seeds[app].add(int(seed))
        used_windows.update(manifest_windows(value))

    selected = []
    seed = START_SEED
    while len(selected) < N_TRAIN:
        if seed in HELD_OUT or any(seed in used_seeds[app] for app in APPS):
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        blocked = any(r == row and abs(offset - old) < MIN_SAME_ROW_GAP_MIN
                      for r, old in used_windows)
        if blocked:
            seed += 1
            continue
        selected.append({
            "seed": int(seed), "trace_row": int(row),
            "trace_offset_min": int(offset), "trace_span_min": SPAN_MIN,
            "trace_peak_to_mean": float(ptm),
        })
        used_windows.add((int(row), int(offset)))
        seed += 1

    manifest = {
        "study": "critical-task-bottleneck-v1",
        "status": "training-only-metadata-reservation",
        "reserved_on": "2026-11-30",
        "metadata_only": True,
        "only_training": True,
        "training_only": True,
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "scan_method": (
            "Read only app/seed/trace-row/offset from bounded archived-result prefixes; "
            "read reservation seed/window metadata; select Azure trace windows by deterministic "
            "seed generation. No performance outcomes read."),
        "apps": list(APPS),
        "seeds": [item["seed"] for item in selected],
        "segments": {
            str(item["seed"]): [
                {"app": app, **{key: item[key] for key in (
                    "trace_row", "trace_offset_min", "trace_span_min",
                    "trace_peak_to_mean")}}
                for app in APPS]
            for item in selected
        },
        "trace_span_min": SPAN_MIN,
        "minimum_same_row_start_gap_min": MIN_SAME_ROW_GAP_MIN,
        "scenario": {
            "arrivals": "Azure 2019 trace-driven",
            "nominal_load": 0.5,
            "peak_cap_tasks_per_s": 0,
            "logical_nodes": 10,
            "capacity_model": "CAP-W2 rounded",
            "network_model": "HOST-1",
            "warmup_s": 60,
            "measurement_window_s": 900,
            "drain_max_s": 600,
            "controller": "F7 with native sizing, scheduled re-layout, lifecycle, mover, root routing and late binding",
        },
        "not_for_confirmatory_claims": True,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    target = OUT / "training-seed-reservation.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "training_seeds": manifest["seeds"],
        "segments": manifest["segments"],
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
    }, indent=2))


if __name__ == "__main__":
    main()
