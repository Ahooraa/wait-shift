"""Reserve fresh MapReduce donor-swap training traces using metadata only."""
from __future__ import annotations

import json
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/f7-donor-swap-v1"
START_SEED = 1700
N_TRAIN = 4
TRACE_SPAN_MIN = 16
MIN_SAME_ROW_GAP_MIN = 30
HELD_OUT = {7, 8, 9, 10}


def field(prefix: str, name: str):
    m = re.search(rf'"{re.escape(name)}"\s*:\s*("(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?|true|false|null)', prefix)
    if not m:
        return None
    raw = m.group(1)
    if raw.startswith('"'):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None
    if raw in ("true", "false", "null"):
        return {"true": True, "false": False, "null": None}[raw]
    try:
        return float(raw) if "." in raw or "e" in raw.lower() else int(raw)
    except ValueError:
        return None


def collect(value, seeds: set[int], windows: set[tuple[int, float]]):
    if isinstance(value, dict):
        for key in ("seed", "seeds", "training_seeds", "evaluation_seeds", "held_out_seeds"):
            v = value.get(key)
            if isinstance(v, (list, tuple)):
                for x in v:
                    try:
                        seeds.add(int(x))
                    except (TypeError, ValueError):
                        pass
            elif key == "seed" and v is not None:
                try:
                    seeds.add(int(v))
                except (TypeError, ValueError):
                    pass
        try:
            windows.add((int(value["trace_row"]), float(value["trace_offset_min"])))
        except (KeyError, TypeError, ValueError):
            pass
        for child in value.values():
            if isinstance(child, (dict, list, tuple)):
                collect(child, seeds, windows)
    elif isinstance(value, (list, tuple)):
        for child in value:
            collect(child, seeds, windows)


def main():
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite existing study directory: {OUT}")
    results = ROOT / "results"
    listing = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', str(results), "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    used_seeds: set[int] = set()
    used_windows: set[tuple[int, float]] = set()
    scanned_rows = 0
    for raw_path in listing:
        path = Path(raw_path)
        if not path.is_absolute():
            path = ROOT / path
        try:
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        scanned_rows += 1
        seed, row, offset = field(prefix, "seed"), field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if seed is not None:
            used_seeds.add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), float(offset)))

    manifests = sorted(p for p in results.rglob("*.json")
                       if "reservation" in p.name.lower() or "manifest" in p.name.lower())
    scanned_manifests = 0
    for path in manifests:
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        scanned_manifests += 1
        collect(value, used_seeds, used_windows)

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
        if any(old_row == row and abs(offset - old_offset) < MIN_SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        item = {"seed": int(seed), "trace_row": int(row), "trace_offset_min": int(offset),
                "trace_span_min": TRACE_SPAN_MIN, "trace_peak_to_mean": float(ptm)}
        selected.append(item)
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    manifest = {
        "study": "f7-donor-swap-v1",
        "status": "training-only-metadata-reservation",
        "reserved_on": "2026-11-30",
        "metadata_only": True,
        "training_only": True,
        "archived_result_prefixes_scanned": scanned_rows,
        "reservation_manifests_scanned": scanned_manifests,
        "scan_method": "Read only the first 8192 bytes of archived result JSONs for seed/trace-window metadata; read seed and trace-window metadata from reservation/manifest files; deterministically choose Azure development windows. No metrics or outcomes were read.",
        "app": "660.map-reduce",
        "apps": ["660.map-reduce"],
        "seeds": [x["seed"] for x in selected],
        "segments": {str(x["seed"]): x for x in selected},
        "trace_span_min": TRACE_SPAN_MIN,
        "minimum_same_row_start_gap_min": MIN_SAME_ROW_GAP_MIN,
        "scenario": {
            "arrivals": "Azure 2019 trace-driven",
            "nominal_load": 0.5,
            "peak_tasks_cap": 0,
            "logical_nodes": 10,
            "capacity_model": "CAP-W2 rounded",
            "network_model": "HOST-1",
            "warmup_s": 60,
            "measurement_window_s": 900,
            "drain_max_s": 600,
            "arms": ["frozen7", "frozen7-donor"],
        },
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
        "held_out_seeds_7_to_10_excluded": True,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    target = OUT / "training-seed-reservation.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({"archived_result_prefixes_scanned": scanned_rows,
                      "reservation_manifests_scanned": scanned_manifests,
                      "training_seeds": selected,
                      "evaluation_manifest_created": False,
                      "evaluation_manifest_opened": False}, indent=2))


if __name__ == "__main__":
    main()
