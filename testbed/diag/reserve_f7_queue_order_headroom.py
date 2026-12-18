"""Reserve fresh training-only trace windows using metadata, never outcomes."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/f7-queue-order-headroom-v1"
APP = "660.map-reduce"
START_SEED = 1500
N_TRAIN = 4
TRACE_SPAN_MIN = 16
MIN_SAME_ROW_GAP_MIN = 30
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


def reserved_seeds(value):
    apps = value.get("apps", []) if isinstance(value, dict) else []
    if APP not in apps:
        return
    for key in ("seeds", "training_seeds", "evaluation_seeds"):
        for seed in value.get(key, []):
            try:
                yield int(seed)
            except (TypeError, ValueError):
                pass


def main():
    if OUT.exists():
        raise SystemExit(f"reservation directory already exists; refusing overwrite: {OUT}")

    listing = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', "results", "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    used_seeds = set()
    used_windows = set()
    for relative in listing:
        path = ROOT / relative
        try:
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        if field(prefix, "app") == APP:
            seed = field(prefix, "seed")
            if seed is not None:
                used_seeds.add(int(seed))
        row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if row is not None and offset is not None:
            used_windows.add((int(row), int(offset)))

    manifest_paths = sorted(
        path for path in (ROOT / "results").rglob("*.json")
        if "reservation" in path.name or "manifest" in path.name
    )
    for path in manifest_paths:
        try:
            value = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        used_seeds.update(reserved_seeds(value))
        used_windows.update(manifest_windows(value))

    selected = []
    seed = START_SEED
    while len(selected) < N_TRAIN:
        if seed in HELD_OUT or seed in used_seeds:
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(r == row and abs(offset - old) < MIN_SAME_ROW_GAP_MIN
               for r, old in used_windows):
            seed += 1
            continue
        selected.append({
            "seed": int(seed), "trace_row": int(row),
            "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN,
            "trace_peak_to_mean": float(ptm),
        })
        used_seeds.add(seed)
        used_windows.add((int(row), int(offset)))
        seed += 1

    manifest = {
        "study": "f7-queue-order-headroom-v1",
        "status": "training-only-metadata-reservation",
        "reserved_on": "2026-11-30",
        "metadata_only": True,
        "training_only": True,
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifest_paths),
        "scan_method": (
            "Read only app/seed/trace-row/offset from bounded archived-result prefixes; "
            "read seed/window metadata from reservation manifests; deterministically select "
            "Azure trace windows. No simulator metrics, labels or outcome fields were read."),
        "app": APP,
        "apps": [APP],
        "seeds": [item["seed"] for item in selected],
        "segments": {str(item["seed"]): item for item in selected},
        "trace_span_min": TRACE_SPAN_MIN,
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
            "controller": "F7 frozen7; native QueuePriority full aging=2.0; re-layout and mover active",
        },
        "not_for_confirmatory_claims": True,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    target = OUT / "training-seed-reservation.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n")
    temporary.replace(target)
    print(json.dumps({
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifest_paths),
        "training_seeds": manifest["seeds"],
        "segments": manifest["segments"],
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
    }, indent=2))


if __name__ == "__main__":
    main()
