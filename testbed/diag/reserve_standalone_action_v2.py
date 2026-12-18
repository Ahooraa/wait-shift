"""Reserve fresh Azure metadata windows for standalone-action-v2.

This scan reads only trace/application/seed metadata from archived result files.
Outcome fields are neither parsed nor used in selection.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "results/host-network/standalone-action-v2"
APPS = ("690.ml", "660.map-reduce")
SPAN = 16
MIN_START_GAP = 30
EXCLUDED_SEEDS = {1100, 1101, 1102, 1103, 1201, 1202}


def _field(prefix: str, name: str):
    m = re.search(rf'"{re.escape(name)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)', prefix)
    if not m:
        return None
    token = m.group(1)
    if token.startswith('"'):
        return json.loads(token)
    try:
        return int(token)
    except ValueError:
        return float(token)


def _manifest_segments(obj):
    stack = [obj]
    while stack:
        x = stack.pop()
        if isinstance(x, dict):
            if "trace_row" in x and "trace_offset_min" in x:
                try:
                    yield int(x["trace_row"]), int(x["trace_offset_min"])
                except (TypeError, ValueError):
                    pass
            stack.extend(x.values())
        elif isinstance(x, list):
            stack.extend(x)


def main():
    listing = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', "results", "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    prior_windows = set()
    prior_seeds = {app: set() for app in APPS}
    for rel in listing:
        path = ROOT / rel
        try:
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        app = _field(prefix, "app")
        seed = _field(prefix, "seed")
        row = _field(prefix, "trace_row")
        off = _field(prefix, "trace_offset_min")
        if app in prior_seeds and seed is not None:
            prior_seeds[app].add(int(seed))
        if row is not None and off is not None:
            prior_windows.add((int(row), int(off)))

    manifests = sorted(ROOT.joinpath("results").rglob("*seed-reservation.json"))
    for path in manifests:
        try:
            obj = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        for row, off in _manifest_segments(obj):
            prior_windows.add((row, off))
        if isinstance(obj, dict):
            apps = obj.get("apps", [])
            seeds = obj.get("seeds", [])
            for app in APPS:
                if app in apps:
                    if isinstance(seeds, list):
                        prior_seeds[app].update(int(s) for s in seeds if str(s).isdigit())

    from testbed import sebs_scenario

    chosen = []
    seed = 1203
    while len(chosen) < 2:
        if seed in EXCLUDED_SEEDS or any(seed in prior_seeds[app] for app in APPS):
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN)
        except RuntimeError:
            seed += 1
            continue
        blocked = any(r == row and abs(offset - old_offset) < MIN_START_GAP
                      for r, old_offset in prior_windows)
        blocked |= any(r == row and abs(offset - old_offset) < MIN_START_GAP
                       for item in chosen for r, old_offset in [(item["trace_row"], item["trace_offset_min"])])
        if blocked:
            seed += 1
            continue
        chosen.append({"seed": seed, "trace_row": int(row),
                       "trace_offset_min": int(offset), "trace_span_min": SPAN,
                       "trace_peak_to_mean": float(ptm)})
        seed += 1

    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {
        "study": "standalone-action-v2",
        "status": "reserved_before_outcomes",
        "reserved_on": "2026-11-27",
        "metadata_only": True,
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "scan_method": "Read only app, seed, Azure row and offset from the first 8192 bytes of archived result JSON; read trace-row/offset pairs from small reservation manifests. Candidate windows were generated from Azure trace metadata only; no outcome fields were used.",
        "minimum_same_row_start_gap_min": MIN_START_GAP,
        "apps": list(APPS),
        "seeds": [x["seed"] for x in chosen],
        "demand": "nominal rho=0.5, uncapped",
        "trace_span_min": SPAN,
        "segments": {
            str(item["seed"]): [
                {"app": app, **{k: item[k] for k in ("trace_row", "trace_offset_min", "trace_span_min", "trace_peak_to_mean")}}
                for app in APPS
            ] for item in chosen
        },
        "note": "Seeds 1100-1103 and standalone-action-v1 seeds 1201-1202 are excluded. Each selected seed supplies the same trace segment to both workloads.",
    }
    path = OUT / "seed-reservation.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: manifest[k] for k in ("study", "archived_result_rows_scanned", "reservation_manifests_scanned", "seeds", "segments")}, indent=2))


if __name__ == "__main__":
    main()
