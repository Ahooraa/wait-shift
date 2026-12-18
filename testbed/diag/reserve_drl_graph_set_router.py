"""Metadata-only reservation for the bounded Graph–Set DRL router study."""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/drl-graph-set-router-v1"
APP = "660.map-reduce"
SPAN_MIN = 16
MIN_SAME_ROW_GAP_MIN = 30
START_SEED = 4000
N_TRAIN = 3
N_DEV = 3
HELD_OUT = {7, 8, 9, 10}


def field(prefix: str, name: str):
    match = re.search(
        rf'"{re.escape(name)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)',
        prefix,
    )
    if not match:
        return None
    token = match.group(1)
    return json.loads(token) if token.startswith('"') else (
        float(token) if "." in token else int(token))


def metadata(value):
    """Yield only trace-window pairs and numeric seed metadata."""
    seeds, windows = set(), set()
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if "trace_row" in item and "trace_offset_min" in item:
                try:
                    windows.add((int(item["trace_row"]), int(item["trace_offset_min"])))
                except (TypeError, ValueError):
                    pass
            for key in ("seeds", "training_seeds", "evaluation_seeds",
                        "validation_seeds", "development_seeds"):
                vals = item.get(key)
                if isinstance(vals, list):
                    for val in vals:
                        if isinstance(val, int) or (isinstance(val, str) and val.isdigit()):
                            seeds.add(int(val))
            if "seed" in item:
                val = item["seed"]
                if isinstance(val, int) or (isinstance(val, str) and val.isdigit()):
                    seeds.add(int(val))
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return seeds, windows


def main():
    if OUT.exists():
        raise SystemExit(f"reservation output already exists; refusing overwrite: {OUT}")

    listing = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', "results", "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    used_seeds, used_windows = set(), set()
    for relative in listing:
        path = ROOT / relative
        try:
            # Run files contribute only the bounded metadata prefix, never outcomes.
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        seed = field(prefix, "seed")
        row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if seed is not None:
            used_seeds.add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), int(offset)))

    manifests = sorted(path for path in (ROOT / "results").rglob("*.json")
                       if "reservation" in path.name.lower())
    for path in manifests:
        try:
            value = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        seeds, windows = metadata(value)
        used_seeds.update(seeds)
        used_windows.update(windows)

    selected = []
    seed = START_SEED
    while len(selected) < N_TRAIN + N_DEV:
        if seed in HELD_OUT or seed in used_seeds:
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(r == row and abs(offset - old) < MIN_SAME_ROW_GAP_MIN
               for r, old in used_windows | {
                   (int(x["trace_row"]), int(x["trace_offset_min"])) for x in selected}):
            seed += 1
            continue
        selected.append({
            "seed": int(seed), "trace_row": int(row),
            "trace_offset_min": int(offset), "trace_span_min": SPAN_MIN,
            "trace_peak_to_mean": float(ptm),
        })
        seed += 1

    common = {
        "study": "drl-graph-set-router-v1",
        "metadata_only": True,
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "scan_method": "Read only seed, trace row and offset from bounded archived-result prefixes and seed/window metadata from reservation manifests; generate candidate windows from Azure trace metadata. No performance fields or outcomes read.",
        "minimum_same_row_start_gap_min": MIN_SAME_ROW_GAP_MIN,
        "app": APP, "trace_span_min": SPAN_MIN,
        "demand": "nominal rho=0.5, uncapped",
        "node_count": 10, "capacity_model": "CAP-W2 rounded",
        "network_model": "HOST-1", "held_out_seeds_excluded": sorted(HELD_OUT),
        "not_for_confirmatory_claims": True,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    training = dict(common, split="training", seeds=[x["seed"] for x in selected[:N_TRAIN]],
                    segments={str(x["seed"]): {k: v for k, v in x.items() if k != "seed"}
                              for x in selected[:N_TRAIN]})
    development = dict(common, split="development_check",
                       outcomes_opened=False,
                       seeds=[x["seed"] for x in selected[N_TRAIN:]],
                       segments={str(x["seed"]): {k: v for k, v in x.items() if k != "seed"}
                                 for x in selected[N_TRAIN:]})
    (OUT / "training-seed-reservation.json").write_text(json.dumps(training, indent=2) + "\n")
    (OUT / "development-seed-reservation.json").write_text(json.dumps(development, indent=2) + "\n")
    (OUT / "reservation-index.json").write_text(json.dumps({
        "study": common["study"], "metadata_only": True,
        "training_manifest": "training-seed-reservation.json",
        "development_manifest": "development-seed-reservation.json",
        "development_outcomes_opened": False,
    }, indent=2) + "\n")
    print(json.dumps({
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "training_seeds": training["seeds"],
        "development_seeds": development["seeds"],
        "segments": {**training["segments"], **development["segments"]},
        "development_outcomes_opened": False,
    }, indent=2))


if __name__ == "__main__":
    main()
