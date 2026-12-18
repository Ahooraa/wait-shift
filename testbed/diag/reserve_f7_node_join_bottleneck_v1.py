"""Reserve fresh MapReduce trace windows using metadata only."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/f7-node-join-bottleneck-v1"
START_SEED = 2100
N_SEEDS = 12
TRACE_BINS = 16
MIN_SAME_ROW_GAP_MIN = 60
HELD_OUT = {7, 8, 9, 10}


def field(prefix: str, name: str):
    match = re.search(rf'"{re.escape(name)}"\s*:\s*("(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?|true|false|null)', prefix)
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
        return float(raw) if "." in raw or "e" in raw.lower() else int(raw)
    except ValueError:
        return None


def collect_manifest_metadata(value, seeds: set[int], windows: set[tuple[int, float]]):
    if isinstance(value, dict):
        for key in ("seed", "seeds", "training_seeds", "evaluation_seeds", "held_out_seeds"):
            raw = value.get(key)
            values = raw if isinstance(raw, (list, tuple)) else [raw]
            for item in values:
                try:
                    seeds.add(int(item))
                except (TypeError, ValueError):
                    pass
        try:
            windows.add((int(value["trace_row"]), float(value["trace_offset_min"])))
        except (KeyError, TypeError, ValueError):
            pass
        for child in value.values():
            if isinstance(child, (dict, list, tuple)):
                collect_manifest_metadata(child, seeds, windows)
    elif isinstance(value, (list, tuple)):
        for child in value:
            if isinstance(child, (dict, list, tuple)):
                collect_manifest_metadata(child, seeds, windows)


def main():
    if OUT.exists():
        raise SystemExit(f"refusing to overwrite an existing study directory: {OUT}")
    results = ROOT / "results"
    used_seeds: set[int] = set()
    used_windows: set[tuple[int, float]] = set()
    scanned_prefixes = scanned_manifests = 0
    for base, _dirs, files in os.walk(results):
        for name in files:
            if not name.endswith(".json"):
                continue
            path = Path(base) / name
            if "reservation" in name.lower() or "manifest" in name.lower():
                try:
                    value = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                scanned_manifests += 1
                collect_manifest_metadata(value, used_seeds, used_windows)
                continue
            try:
                with path.open("rb") as stream:
                    prefix = stream.read(8192).decode("utf-8", "replace")
            except OSError:
                continue
            scanned_prefixes += 1
            seed, row, offset = (field(prefix, key) for key in ("seed", "trace_row", "trace_offset_min"))
            if seed is not None:
                used_seeds.add(int(seed))
            if row is not None and offset is not None:
                used_windows.add((int(row), float(offset)))

    selected = []
    seed = START_SEED
    while len(selected) < N_SEEDS:
        if seed in HELD_OUT or seed in used_seeds:
            seed += 1
            continue
        try:
            _counts, row, offset, ptm = sebs_scenario.azure_series(seed, TRACE_BINS)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < MIN_SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        item = {"seed": int(seed), "trace_row": int(row), "trace_offset_min": int(offset),
                "trace_span_min": TRACE_BINS, "trace_peak_to_mean": float(ptm)}
        selected.append(item)
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    manifest = {
        "study": "f7-node-join-bottleneck-v1",
        "status": "training-only-metadata-reservation",
        "reserved_on": "2026-12-02",
        "metadata_only": True,
        "training_only": True,
        "archived_result_prefixes_scanned": scanned_prefixes,
        "reservation_manifests_scanned": scanned_manifests,
        "scan_method": "Read only the first 8192 bytes of archived result JSON files for seed and trace-window identifiers; read only reservation/manifest identifier metadata. Select Azure F1 development segments deterministically at the exact 16 one-minute bins used by the 960-second simulator scenario. No outcomes, metrics or labels were read.",
        "app": "660.map-reduce",
        "seeds": [item["seed"] for item in selected],
        "segments": {str(item["seed"]): item for item in selected},
        "trace_bins": TRACE_BINS,
        "minimum_same_row_start_gap_min": MIN_SAME_ROW_GAP_MIN,
        "scenario": {"arrivals": "Azure 2019 trace-driven", "nominal_load": 0.5,
                     "peak_cap_tasks_per_s": 0, "logical_nodes": 10,
                     "capacity_model": "CAP-W2 rounded", "network_model": "HOST-1",
                     "warmup_s": 60, "measurement_window_s": 900, "drain_max_s": 600},
        "arms": ["f7", "f7-node-join", "f7-node-join-bottleneck"],
        "excluded_prior_donor_studies": ["f7-donor-swap-v1", "f7-workflow-donor-v1",
                                         "f7-node-join-capacity-v1", "f7-node-join-guard-v1",
                                         "f7-node-join-guard-v2"],
        "held_out_seeds_7_to_10_excluded": True,
        "formal_evaluation_manifest_created_or_opened": False,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    target = OUT / "training-seed-reservation.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({"result_prefixes_scanned": scanned_prefixes,
                      "reservation_manifests_scanned": scanned_manifests,
                      "seeds": selected, "outcomes_read": False,
                      "formal_evaluation_opened": False}, indent=2), flush=True)


if __name__ == "__main__":
    main()
