"""Reserve four disjoint route-aware shuffle-validation windows from metadata only."""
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

OUT = ROOT / "results/host-network/f7-shuffle-route-aware-v1"
START_SEED = 2404
N_TRACES = 4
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
        while True:
            chunk = stream.read(min(64 * 1024, max(1, limit - bytes_read)))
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
            if bytes_read >= limit:
                if azure_marked:
                    limit = min(path.stat().st_size, AZURE_SCAN_LIMIT_BYTES)
                else:
                    break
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
            for line_number, line in enumerate(stream, 1):
                if line.strip():
                    try:
                        manifest_ids(json.loads(line), seeds, windows)
                    except json.JSONDecodeError as exc:
                        raise RuntimeError(f"bad metadata line {line_number} in {path}") from exc
        else:
            manifest_ids(json.load(stream), seeds, windows)


def reserve():
    target = OUT / "trace-reservation.json"
    if target.exists():
        raise FileExistsError(f"refusing to overwrite {target}")
    used_seeds, used_windows = set(), set()
    files_scanned = manifests_scanned = bytes_scanned = 0
    missing_windows = azure_files = azure_missing_windows = 0
    for root in (ROOT / "results", Path.home() / "testbed-results"):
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
                    manifests_scanned += 1
                else:
                    seeds, rows, offsets, count, marked = scan_identifiers(path)
                    used_seeds.update(seeds)
                    bytes_scanned += count
                    if not rows or not offsets:
                        missing_windows += 1
                    if marked:
                        azure_files += 1
                        if not rows or not offsets:
                            azure_missing_windows += 1
                    used_windows.update((r, o) for r in rows for o in offsets)
                files_scanned += 1
    if azure_missing_windows:
        raise RuntimeError(f"{azure_missing_windows} Azure result files lack trace-row/offset metadata")

    selected = []
    candidates = heldout_skips = used_seed_skips = row_gap_skips = invalid_skips = 0
    seed = START_SEED
    while len(selected) < N_TRACES:
        candidates += 1
        if seed in HELD_OUT:
            heldout_skips += 1
            seed += 1
            continue
        if seed in used_seeds:
            used_seed_skips += 1
            seed += 1
            continue
        try:
            _counts, row, offset, _ptm = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            invalid_skips += 1
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            row_gap_skips += 1
            seed += 1
            continue
        selected.append({"seed": int(seed), "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN})
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "study": "f7-shuffle-route-aware-v1", "metadata_only": True,
        "reserved_on": "2026-12-06", "selection_start_seed": START_SEED,
        "files_scanned": files_scanned, "reservation_manifests_scanned": manifests_scanned,
        "archived_seed_ids_found": len(used_seeds) - len(selected),
        "archived_trace_windows_found": len(used_windows) - len(selected),
        "identifier_bytes_scanned": bytes_scanned,
        "result_files_without_trace_window_identifiers": missing_windows,
        "azure_result_files_scanned": azure_files,
        "azure_result_files_missing_window_identifiers": azure_missing_windows,
        "seed_candidates_checked": candidates, "held_out_seed_skips": heldout_skips,
        "used_seed_skips": used_seed_skips, "same_row_gap_skips": row_gap_skips,
        "seeds_without_valid_azure_segment": invalid_skips,
        "same_row_min_gap_min": SAME_ROW_GAP_MIN, "trace_span_min": TRACE_SPAN_MIN,
        "held_out_excluded": sorted(HELD_OUT), "outcomes_read_for_selection": False,
        "traces": selected,
    }
    temporary = target.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(target)
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    reserve()
