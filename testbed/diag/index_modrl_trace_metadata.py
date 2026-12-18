"""Index identifiable trace seeds/windows without reading outcome metrics."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output/data-analysis/modrl-graph-set-mlp-pilot-v1/identifiable-exclusions.json"
VALUE = re.compile(r'"(seed|trace_row|trace_offset_min)"\s*:\s*("[^"\\]*(?:\\.[^"\\]*)*"|-?\d+)')
LIST = re.compile(r'"(?:seeds|training_seeds|evaluation_seeds|validation_seeds|development_seeds)"\s*:\s*\[([^\]]*)\]')
INTEGER = re.compile(r'\b\d+\b')


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    if OUT.exists():
        raise SystemExit(f"metadata index already exists: {OUT}")
    files = sorted({p for base in (ROOT / "results", ROOT / "output/data-analysis")
                    if base.exists() for p in base.rglob("*.json")})
    seeds, windows, sources = set(), set(), []
    manifests = 0
    for path in files:
        is_manifest = any(k in path.name.lower() for k in ("reservation", "manifest"))
        if is_manifest:
            manifests += 1
        try:
            with path.open("rb") as stream:
                raw = stream.read() if is_manifest else stream.read(32_768)
        except OSError:
            continue
        text = raw.decode("utf-8", "replace")
        local_seeds, rows, offsets = set(), set(), set()
        for key, token in VALUE.findall(text):
            try:
                value = json.loads(token) if token.startswith('"') else int(token)
                if key == "seed":
                    local_seeds.add(int(value))
                elif key == "trace_row":
                    rows.add(int(value))
                else:
                    offsets.add(int(value))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
        for body in LIST.findall(text):
            local_seeds.update(map(int, INTEGER.findall(body)))
        seeds.update(local_seeds)
        for row in rows:
            if len(offsets) == 1:
                windows.add((row, next(iter(offsets))))
        if local_seeds or rows:
            sources.append({"path": str(path.relative_to(ROOT)),
                            "seeds": sorted(local_seeds),
                            "rows": sorted(rows),
                            "offsets": sorted(offsets)})
    record = {
        "generated_from_metadata_only": True,
        "scan_rule": ("Result JSON: inspect only the first 32 KiB and extract seed, "
                      "trace_row, trace_offset_min, and seed-list metadata. Reservation "
                      "and manifest JSON: read metadata fields only. Outcome metrics are "
                      "not parsed or used."),
        "json_files_scanned": len(files),
        "reservation_or_manifest_files_scanned": manifests,
        "identifiable_seeds": sorted(seeds),
        "identifiable_seed_count": len(seeds),
        "identifiable_source_rows": sorted({row for source in sources
                                             for row in source["rows"]}),
        "identifiable_windows": [list(x) for x in sorted(windows)],
        "metadata_sources": sources,
        "scan_script_sha256": sha(Path(__file__)),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps({k: record[k] for k in (
        "json_files_scanned", "reservation_or_manifest_files_scanned",
        "identifiable_seed_count", "identifiable_source_rows",
        "identifiable_windows")}, indent=2))


if __name__ == "__main__":
    main()
