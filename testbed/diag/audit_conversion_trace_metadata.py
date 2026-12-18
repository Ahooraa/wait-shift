"""Scan local JSON metadata fields for collisions with reserved trace windows."""
from __future__ import annotations

import json
import gzip
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
RESERVATION = ROOT / "results/host-network/f7-conversion-replays-v1/trace-reservation.json"
FIELD = re.compile(rb'"(seed|trace_row|trace_offset_min)"\s*:\s*(-?\d+(?:\.\d+)?)')
FILENAME_SEED = re.compile(r"(?:^|[._-])s(\d+)(?:[._-]|$)")


def fields(path):
    values = {"seed": set(), "trace_row": set(), "trace_offset_min": set()}
    match = FILENAME_SEED.search(path.name)
    if match:
        values["seed"].add(int(match.group(1)))
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rb") as handle:
        carry = b""
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            data = carry + chunk
            for hit in FIELD.finditer(data):
                values[hit.group(1).decode()].add(float(hit.group(2)))
            carry = data[-256:]
    return values


def load_metadata_pairs(path):
    opener = gzip.open if path.name.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as handle:
        if ".jsonl" in path.name:
            for line in handle:
                if line.strip():
                    yield from metadata_pairs(json.loads(line))
        else:
            yield from metadata_pairs(json.load(handle))


def metadata_pairs(value):
    if isinstance(value, dict):
        if "trace_row" in value and "trace_offset_min" in value:
            try:
                yield int(value["trace_row"]), float(value["trace_offset_min"])
            except (TypeError, ValueError):
                pass
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from metadata_pairs(child)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                yield from metadata_pairs(child)


def main():
    manifest = json.loads(RESERVATION.read_text())
    reserved = manifest["training"] + manifest["validation"]
    seed_set = {x["seed"] for x in reserved}
    roots = (ROOT / "results", Path.home() / "testbed-results")
    conflicts, failures, count = [], [], 0
    for root in roots:
        for base, dirs, names in os.walk(root):
            dirs[:] = [name for name in dirs if Path(base) / name != RESERVATION.parent]
            for name in names:
                if not name.endswith((".json", ".json.gz", ".jsonl", ".jsonl.gz")):
                    continue
                path = Path(base) / name
                if path == RESERVATION or path == RESERVATION.parent / "historical-metadata-audit.json":
                    continue
                try:
                    found = fields(path)
                except OSError as exc:
                    failures.append({"path": str(path), "error": str(exc)})
                    continue
                count += 1
                overlapping_seeds = sorted(seed_set & found["seed"])
                # Conservative per-file Cartesian product: potential conflicts are reviewed
                # before they are treated as belonging to the same metadata object.
                overlapping_windows = [x["seed"] for x in reserved
                    if x["trace_row"] in found["trace_row"] and any(
                        abs(x["trace_offset_min"] - t) < 60 for t in found["trace_offset_min"])]
                if overlapping_seeds or overlapping_windows:
                    conflicts.append({"path": str(path), "seeds": overlapping_seeds,
                                      "potential_window_seeds": overlapping_windows})
    confirmed = []
    for candidate in conflicts:
        try:
            pairs = set(load_metadata_pairs(Path(candidate["path"])))
        except (OSError, ValueError) as exc:
            failures.append({"path": candidate["path"], "error": str(exc)})
            continue
        matches = [x["seed"] for x in reserved if any(
            x["trace_row"] == row and abs(x["trace_offset_min"] - offset) < 60
            for row, offset in pairs)]
        if candidate["seeds"] or matches:
            confirmed.append({"path": candidate["path"], "seeds": candidate["seeds"],
                              "window_seeds": matches})
    report = {"files_scanned": count, "failures": failures, "potential_conflicts": conflicts,
              "confirmed_conflicts": confirmed,
              "note": "Only numeric identifier fields and filename seed identifiers were extracted; windows are conservative per-file matches."}
    output = RESERVATION.parent / "historical-metadata-audit.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"files_scanned": count, "failures": len(failures),
                      "potential_conflicts": len(conflicts), "confirmed_conflicts": len(confirmed),
                      "report": str(output)}, indent=2))


if __name__ == "__main__":
    main()
