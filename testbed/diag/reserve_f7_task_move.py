"""Reserve disjoint F7 task-move study traces using identifiers only."""
from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario

OUT = ROOT / "results/host-network/f7-task-move-v1"
START_SEED = 2409
TRACE_COUNT = 8
TRACE_SPAN_MIN = 16
SAME_ROW_GAP_MIN = 60
IDENTIFIER_PREFIX_BYTES = 1024 * 1024
AZURE_SCAN_LIMIT_BYTES = 16 * 1024 * 1024
AZURE_MARKER = re.compile(rb'"arrivals"\s*:\s*"azure2019-F1"')
FIELD = re.compile(rb'"(seed|trace_row|trace_offset_min)"\s*:\s*(-?\d+(?:\.\d+)?)')
FILENAME_SEED = re.compile(r"(?:^|[._-])s(\d+)(?:[._-]|$)")
EXTENSIONS = (".json", ".json.gz", ".jsonl", ".jsonl.gz")
HELD_OUT = {7, 8, 9, 10}


def open_binary(path: Path):
    return gzip.open(path, "rb") if path.name.endswith(".gz") else path.open("rb")


def scan_identifiers(path: Path):
    seeds, rows, offsets = set(), set(), set()
    match = FILENAME_SEED.search(path.name)
    if match:
        seeds.add(int(match.group(1)))
    bytes_read, azure_marked = 0, False
    limit = IDENTIFIER_PREFIX_BYTES
    with open_binary(path) as stream:
        carry = b""
        while bytes_read < limit:
            chunk = stream.read(min(64 * 1024, limit - bytes_read))
            if not chunk:
                break
            bytes_read += len(chunk)
            data = carry + chunk
            azure_marked = azure_marked or bool(AZURE_MARKER.search(data))
            for hit in FIELD.finditer(data):
                key, raw = hit.group(1), float(hit.group(2))
                if key == b"seed":
                    seeds.add(int(raw))
                elif key == b"trace_row":
                    rows.add(int(raw))
                else:
                    offsets.add(raw)
            carry = data[-256:]
            if rows and offsets and seeds:
                break
            if bytes_read >= limit and azure_marked:
                limit = min(path.stat().st_size, AZURE_SCAN_LIMIT_BYTES)
    return seeds, rows, offsets, bytes_read, azure_marked


def manifest_ids(value, seeds, windows):
    if isinstance(value, dict):
        for key, raw in value.items():
            lowered = str(key).lower()
            if lowered == "seed" or lowered.endswith("_seed") or lowered.endswith("_seeds"):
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
                manifest_ids(child, seeds, windows)
    elif isinstance(value, (list, tuple)):
        for child in value:
            if isinstance(child, (dict, list, tuple)):
                manifest_ids(child, seeds, windows)


def scan_manifest(path: Path, seeds, windows):
    with open_binary(path) as stream:
        if ".jsonl" in path.name:
            for line_no, line in enumerate(stream, 1):
                if line.strip():
                    try:
                        manifest_ids(json.loads(line), seeds, windows)
                    except json.JSONDecodeError as exc:
                        raise RuntimeError(f"bad manifest line {line_no}: {path}") from exc
        else:
            manifest_ids(json.load(stream), seeds, windows)


def reserve():
    target = OUT / "trace-reservation.json"
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite existing study directory {OUT}")
    used_seeds, used_windows = set(), set()
    scanned = manifest_count = bytes_scanned = 0
    missing_windows = azure_files = azure_missing_windows = 0
    roots = (ROOT / "results", Path.home() / "testbed-results")
    for root in roots:
        if not root.exists():
            continue
        for base, _dirs, names in os.walk(root):
            for name in names:
                if not name.endswith(EXTENSIONS):
                    continue
                path = Path(base) / name
                if path.is_relative_to(OUT):
                    continue
                if "reservation" in name.lower() or "manifest" in name.lower():
                    scan_manifest(path, used_seeds, used_windows)
                    manifest_count += 1
                else:
                    seeds, rows, offsets, nbytes, marked = scan_identifiers(path)
                    used_seeds.update(seeds)
                    bytes_scanned += nbytes
                    missing_windows += int(not rows or not offsets)
                    azure_files += int(marked)
                    azure_missing_windows += int(marked and (not rows or not offsets))
                    used_windows.update((r, o) for r in rows for o in offsets)
                scanned += 1
    if azure_missing_windows:
        raise RuntimeError(f"{azure_missing_windows} Azure records lack trace-window identifiers")

    selected, seed = [], START_SEED
    skips = {"held_out": 0, "used_seed": 0, "same_row_gap": 0, "invalid_trace": 0}
    while len(selected) < TRACE_COUNT:
        if seed in HELD_OUT:
            skips["held_out"] += 1
            seed += 1
            continue
        if seed in used_seeds:
            skips["used_seed"] += 1
            seed += 1
            continue
        try:
            _counts, row, offset, _ptm = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            skips["invalid_trace"] += 1
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            skips["same_row_gap"] += 1
            seed += 1
            continue
        selected.append({"seed": int(seed), "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN})
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    manifest = {
        "study": "f7-task-move-v1", "metadata_only": True,
        "reserved_on": "2026-12-06", "selection_start_seed": START_SEED,
        "files_scanned": scanned, "manifests_scanned": manifest_count,
        "identifier_bytes_scanned": bytes_scanned,
        "result_files_without_trace_window_identifiers": missing_windows,
        "azure_result_files_scanned": azure_files,
        "azure_result_files_missing_window_identifiers": azure_missing_windows,
        "selection_skips": skips, "same_row_min_gap_min": SAME_ROW_GAP_MIN,
        "trace_span_min": TRACE_SPAN_MIN, "held_out_excluded": sorted(HELD_OUT),
        "outcomes_read_for_selection": False, "formal_evaluation_opened": False,
        "stage4_replays": selected[:4], "conditional_stage5": selected[4:],
    }
    OUT.mkdir(parents=True, exist_ok=False)
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    reserve()
