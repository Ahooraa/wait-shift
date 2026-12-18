"""Reserve fresh F7 local-exchange traces using metadata only."""
from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import re
import sys
import argparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed import sebs_scenario
from testbed.diag import reserve_f7_node_join_bottleneck_v1 as metadata

OUT = Path(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_OUT",
                          str(ROOT / "results/host-network/f7-replica-exchange-v2")))
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
START_SEED = int(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_START_SEED", "2344"))
TRACE_SPAN_MIN = 16
SAME_ROW_GAP_MIN = 60
HELD_OUT = {7, 8, 9, 10}


def reserve():
    if OUT.exists():
        raise FileExistsError(OUT)
    used_seeds, used_windows = set(), set()
    scanned = 0
    roots = (ROOT / "results", Path.home() / "testbed-results")
    for root in roots:
        if not root.exists():
            continue
        for directory, _, names in os.walk(root):
            for name in names:
                if not name.endswith((".json", ".json.gz", ".jsonl", ".jsonl.gz")):
                    continue
                path = Path(directory) / name
                match = re.search(r"(?:^|[._-])s(\d+)(?:[._-]|$)", name)
                if match:
                    used_seeds.add(int(match.group(1)))
                opener = gzip.open if name.endswith(".gz") else open
                try:
                    with opener(path, "rb") as handle:
                        prefix = handle.read(65536).decode("utf-8", "replace")
                    scanned += 1
                    value = metadata.field(prefix, "seed")
                    if value is not None:
                        used_seeds.add(int(value))
                    row = metadata.field(prefix, "trace_row")
                    offset = metadata.field(prefix, "trace_offset_min")
                    if row is not None and offset is not None:
                        used_windows.add((int(row), float(offset)))
                    if "reservation" in name.lower() or "manifest" in name.lower():
                        try:
                            metadata.collect_manifest_metadata(json.loads(prefix), used_seeds, used_windows)
                        except json.JSONDecodeError:
                            pass
                except (OSError, UnicodeError) as exc:
                    raise RuntimeError(f"metadata scan failed for {path}: {exc}") from exc

    selected = []
    seed = START_SEED
    while len(selected) < 12:
        if seed in used_seeds or seed in HELD_OUT:
            seed += 1
            continue
        try:
            _, row, offset, peak_to_mean = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        app = APPS[len(selected) // 3]
        selected.append({"seed": seed, "app": app, "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN,
                         "trace_peak_to_mean": float(peak_to_mean)})
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1
    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {"study": "f7-replica-exchange-v2", "metadata_only": True,
                "training_only": True, "reserved_on": "2026-12-04",
                "metadata_files_scanned": scanned, "roots_scanned": [str(x) for x in roots],
                "same_row_gap_min": SAME_ROW_GAP_MIN, "held_out_excluded": [7, 8, 9, 10],
                "evaluation_manifest_created": False, "training": selected}
    (OUT / "trace-reservation.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"metadata_files_scanned": scanned, "training": selected,
                      "evaluation_manifest_created": False}, indent=2))


def replace_pilot_seed():
    """Replace the v2 parity-pilot seed before outcome runs, from metadata only."""
    manifest_path = OUT / "trace-reservation.json"
    if not manifest_path.exists():
        raise FileNotFoundError(manifest_path)
    cells = OUT / "cells"
    if cells.exists() and any(cells.iterdir()):
        raise RuntimeError("outcome cells already exist; reservation is frozen")
    manifest = json.loads(manifest_path.read_text())
    training = manifest.get("training", [])
    pilot_seed = 2344
    pilot_rows = [r for r in training if int(r["seed"]) == pilot_seed and r["app"] == "690.ml"]
    if len(pilot_rows) != 1:
        raise RuntimeError("expected exactly one reserved ML pilot seed 2344")
    if any(int(r["seed"]) == pilot_seed for r in manifest.get("pilot_only_excluded", [])):
        raise RuntimeError("pilot seed was already replaced")

    used_seeds, used_windows = set(), set()
    scanned = 0
    roots = (ROOT / "results", Path.home() / "testbed-results")
    for root in roots:
        if not root.exists():
            continue
        for directory, _, names in os.walk(root):
            for name in names:
                if not name.endswith((".json", ".json.gz", ".jsonl", ".jsonl.gz")):
                    continue
                path = Path(directory) / name
                match = re.search(r"(?:^|[._-])s(\d+)(?:[._-]|$)", name)
                if match:
                    used_seeds.add(int(match.group(1)))
                opener = gzip.open if name.endswith(".gz") else open
                try:
                    with opener(path, "rb") as handle:
                        prefix = handle.read(65536).decode("utf-8", "replace")
                    scanned += 1
                    value = metadata.field(prefix, "seed")
                    if value is not None:
                        used_seeds.add(int(value))
                    row = metadata.field(prefix, "trace_row")
                    offset = metadata.field(prefix, "trace_offset_min")
                    if row is not None and offset is not None:
                        used_windows.add((int(row), float(offset)))
                    if "reservation" in name.lower() or "manifest" in name.lower():
                        try:
                            metadata.collect_manifest_metadata(json.loads(prefix), used_seeds, used_windows)
                        except json.JSONDecodeError:
                            pass
                except (OSError, UnicodeError) as exc:
                    raise RuntimeError(f"metadata scan failed for {path}: {exc}") from exc

    for row in training:
        used_seeds.add(int(row["seed"]))
        used_windows.add((int(row["trace_row"]), float(row["trace_offset_min"])))
    seed = max(START_SEED + 15, max((int(r["seed"]) for r in training), default=START_SEED - 1) + 1)
    while True:
        if seed not in HELD_OUT and seed not in used_seeds:
            try:
                _, trace_row, offset, peak_to_mean = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
            except RuntimeError:
                seed += 1
                continue
            if not any(old_row == trace_row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
                       for old_row, old_offset in used_windows):
                break
        seed += 1

    replacement = {"seed": int(seed), "app": "690.ml", "trace_row": int(trace_row),
                   "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN,
                   "trace_peak_to_mean": float(peak_to_mean)}
    old = pilot_rows[0]
    training[training.index(old)] = replacement
    manifest["training"] = training
    manifest["metadata_files_scanned_for_pilot_replacement"] = scanned
    manifest["pilot_only_excluded"] = [{**old, "reason": "parity pilot; excluded from outcome analysis"}]
    manifest["replacement_rule"] = (
        "Replace the pilot ML trace with the first seed above all metadata-recorded seeds whose Azure F1 window "
        "is valid, not held out, and at least 60 minutes from every metadata-recorded window. "
        "Only seed/window identifiers were read; no outcomes were inspected.")
    tmp = manifest_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n")
    tmp.replace(manifest_path)
    print(json.dumps({"metadata_files_scanned": scanned, "pilot_excluded": old,
                      "replacement_ml_trace": replacement, "training_trace_count": len(training),
                      "outcomes_read": False, "evaluation_manifest_created": False}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("reserve", "replace-pilot-seed"), nargs="?", default="reserve")
    args = parser.parse_args()
    reserve() if args.command == "reserve" else replace_pilot_seed()
