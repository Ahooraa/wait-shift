"""Reserve disjoint timing-conversion development traces from metadata only."""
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

OUT = ROOT / "results/host-network/f7-timing-aware-conversion-v1"
START_SEED = 2388
TRAINING_N = 4
SEQUENCE_N = 4
TRACE_SPAN_MIN = 16
SAME_ROW_GAP_MIN = 60
HELD_OUT = {7, 8, 9, 10}
EXTENSIONS = (".json", ".json.gz", ".jsonl", ".jsonl.gz")
FIELD = re.compile(rb'"(seed|trace_row|trace_offset_min)"\s*:\s*(-?\d+(?:\.\d+)?)')
FILENAME_SEED = re.compile(r"(?:^|[._-])s(\d+)(?:[._-]|$)")


def open_binary(path: Path):
    return gzip.open(path, "rb") if path.name.endswith(".gz") else path.open("rb")


def scalar_metadata(path: Path):
    """Return identifier values only; never parse metric or outcome fields."""
    seeds, rows, offsets = set(), set(), set()
    match = FILENAME_SEED.search(path.name)
    if match:
        seeds.add(int(match.group(1)))
    with open_binary(path) as stream:
        carry = b""
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            data = carry + chunk
            for hit in FIELD.finditer(data):
                key = hit.group(1)
                value = float(hit.group(2))
                if key == b"seed":
                    seeds.add(int(value))
                elif key == b"trace_row":
                    rows.add(int(value))
                else:
                    offsets.add(value)
            carry = data[-256:]
    return seeds, rows, offsets


def walk_manifest(value, seeds, windows):
    if isinstance(value, dict):
        for key, raw in value.items():
            key_l = str(key).lower()
            if key_l == "seed" or key_l.endswith("_seeds") or key_l == "seeds":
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
                walk_manifest(child, seeds, windows)
    elif isinstance(value, (list, tuple)):
        for child in value:
            if isinstance(child, (dict, list, tuple)):
                walk_manifest(child, seeds, windows)


def manifest_metadata(path: Path, seeds, windows):
    with open_binary(path) as stream:
        if ".jsonl" in path.name:
            for line_number, line in enumerate(stream, 1):
                if not line.strip():
                    continue
                try:
                    walk_manifest(json.loads(line), seeds, windows)
                except json.JSONDecodeError as exc:
                    raise RuntimeError(f"invalid metadata line {line_number} in {path}: {exc}") from exc
        else:
            try:
                walk_manifest(json.load(stream), seeds, windows)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"invalid metadata manifest {path}: {exc}") from exc


def reserve():
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    roots = (ROOT / "results", Path.home() / "testbed-results")
    used_seeds, used_windows = set(), set()
    scanned = 0
    manifest_count = 0
    for root in roots:
        if not root.exists():
            continue
        for base, _dirs, names in os.walk(root):
            for name in names:
                if not name.endswith(EXTENSIONS):
                    continue
                path = Path(base) / name
                if "reservation" in name.lower() or "manifest" in name.lower():
                    manifest_metadata(path, used_seeds, used_windows)
                    match = FILENAME_SEED.search(name)
                    if match:
                        used_seeds.add(int(match.group(1)))
                    manifest_count += 1
                else:
                    seeds, rows, offsets = scalar_metadata(path)
                    used_seeds.update(seeds)
                    # Conservative association within archived result files: any row and
                    # offset in one file are treated as a possible pair, never as evidence
                    # that a candidate window is unused.
                    used_windows.update((row, offset) for row in rows for offset in offsets)
                scanned += 1

    selected = []
    seed = START_SEED
    while len(selected) < TRAINING_N + SEQUENCE_N:
        if seed in HELD_OUT or seed in used_seeds:
            seed += 1
            continue
        try:
            _counts, row, offset, _ptm = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        selected.append({"seed": int(seed), "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN})
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    if len(selected) != TRAINING_N + SEQUENCE_N:
        raise RuntimeError("could not reserve eight disjoint development windows")
    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {
        "study": "f7-timing-aware-conversion-v1",
        "metadata_only": True,
        "training_only": True,
        "reserved_on": "2026-12-04",
        "scan_method": (
            "Scanned result identifier fields and reservation/manifest identifiers only, "
            "including gzip and JSONL. No outcome metrics or labels were parsed. Result-file "
            "row/offset association was treated conservatively."
        ),
        "files_scanned": scanned,
        "reservation_manifests_scanned": manifest_count,
        "roots_scanned": [str(root) for root in roots if root.exists()],
        "same_row_gap_min": SAME_ROW_GAP_MIN,
        "held_out_excluded": [7, 8, 9, 10],
        "evaluation_manifest_created_or_opened": False,
        "training": selected[:TRAINING_N],
        "conditional_sequence_reserve": selected[TRAINING_N:],
    }
    target = OUT / "trace-reservation.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({"files_scanned": scanned, "manifests_scanned": manifest_count,
                      "training": manifest["training"],
                      "conditional_sequence_reserve": manifest["conditional_sequence_reserve"],
                      "outcomes_read": False, "formal_evaluation_opened": False}, indent=2), flush=True)


if __name__ == "__main__":
    reserve()
