"""Reserve capacity-headroom training seeds from metadata only; never read result outcomes."""
from __future__ import annotations

import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
import sebs_scenario

OUT = ROOT / "results/host-network/capacity-headroom-v1"
START_SEED = 1600
N_SEEDS = 4
TRACE_BINS = 16
MIN_SAME_ROW_GAP_MIN = 30
HELD_OUT = {7, 8, 9, 10}


def field(prefix: str, name: str):
    match = re.search(rf'"{re.escape(name)}"\s*:\s*("(?:[^"\\]|\\.)*"|[-+0-9.eE]+|true|false|null)', prefix)
    if not match:
        return None
    raw = match.group(1)
    if raw.startswith('"'):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return None
    if raw in ("true", "false", "null"):
        return {"true": True, "false": False, "null": None}[raw]
    try:
        return float(raw) if any(c in raw for c in ".eE") else int(raw)
    except ValueError:
        return None


def reserved_metadata(value, seeds, windows):
    if isinstance(value, dict):
        for key in ("seeds", "training_seeds", "evaluation_seeds", "held_out_seeds"):
            vals = value.get(key)
            if isinstance(vals, (list, tuple)):
                for item in vals:
                    try:
                        seeds.add(int(item))
                    except (TypeError, ValueError):
                        pass
        for key in ("segments", "windows", "trace_windows"):
            vals = value.get(key)
            if isinstance(vals, dict):
                vals = vals.values()
            if isinstance(vals, (list, tuple, dict_values_type())):
                for item in vals:
                    if not isinstance(item, dict):
                        continue
                    try:
                        row, offset = int(item["trace_row"]), float(item["trace_offset_min"])
                    except (KeyError, TypeError, ValueError):
                        continue
                    windows.add((row, offset))
        for item in value.values():
            if isinstance(item, (dict, list, tuple)):
                reserved_metadata(item, seeds, windows)
    elif isinstance(value, (list, tuple)):
        for item in value:
            reserved_metadata(item, seeds, windows)


def dict_values_type():
    return type({}.values())


def main():
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite existing reservation directory: {OUT}")

    used_seeds: set[int] = set()
    used_windows: set[tuple[int, float]] = set()
    scanned_prefixes = 0
    for path in (ROOT / "results").rglob("*.json"):
        # Archived run files put provenance metadata first; never read beyond this bounded prefix.
        try:
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        scanned_prefixes += 1
        seed, row, offset = field(prefix, "seed"), field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if seed is not None:
            used_seeds.add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), float(offset)))

    scanned_manifests = 0
    for path in (ROOT / "results").rglob("*.json"):
        if "reservation" not in path.name.lower() and "manifest" not in path.name.lower():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        scanned_manifests += 1
        reserved_metadata(value, used_seeds, used_windows)

    selected = []
    seed = START_SEED
    while len(selected) < N_SEEDS:
        if seed in HELD_OUT or seed in used_seeds:
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, TRACE_BINS)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < MIN_SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        selected.append({
            "seed": int(seed), "trace_row": int(row),
            "trace_offset_min": int(offset), "trace_span_min": TRACE_BINS,
            "trace_peak_to_mean": float(ptm),
        })
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    manifest = {
        "study": "capacity-headroom-v1",
        "status": "training-only-metadata-reservation",
        "reserved_on": "2026-11-30",
        "metadata_only": True,
        "training_only": True,
        "archived_result_prefixes_scanned": scanned_prefixes,
        "reservation_manifests_scanned": scanned_manifests,
        "scan_method": "Read only the first 8192 bytes of archived result JSONs for provenance fields; read seed and trace-window metadata from reservation/manifest files; select trace windows from the Azure trace. No simulator metrics, labels, or outcomes were used.",
        "apps": ["690.ml", "660.map-reduce"],
        "seeds": [item["seed"] for item in selected],
        "segments": {str(item["seed"]): item for item in selected},
        "same_seed_pairing_across_apps": True,
        "trace_bins": TRACE_BINS,
        "minimum_same_row_start_gap_min": MIN_SAME_ROW_GAP_MIN,
        "scenario": {
            "arrivals": "Azure 2019 trace-driven development span",
            "nominal_load": 0.5,
            "peak_cap_tasks_per_s": 0,
            "logical_nodes": 10,
            "capacity_model": "CAP-W2 rounded",
            "network_model": "HOST-1",
            "warmup_s": 60,
            "measurement_window_s": 900,
            "drain_max_s": 600,
            "controller": "F7 frozen7; router, mover, lifecycle and re-layout cadence fixed; only rate-estimator input changes in the history variant",
        },
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
        "held_out_seeds_7_to_10_excluded": True,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    target = OUT / "training-seed-reservation.json"
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    print(json.dumps({
        "archived_result_prefixes_scanned": scanned_prefixes,
        "reservation_manifests_scanned": scanned_manifests,
        "seeds": selected,
        "evaluation_manifest_created": False,
        "evaluation_manifest_opened": False,
    }, indent=2))


if __name__ == "__main__":
    main()
