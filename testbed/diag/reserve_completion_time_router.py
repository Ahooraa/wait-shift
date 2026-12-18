"""Reserve disjoint Azure windows for completion-time router development.

Only run metadata prefixes and reservation manifests are read. Performance
fields and evaluation outcomes are never opened or parsed.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/completion-time-router-v1"
APPS = ("690.ml", "660.map-reduce")
SPAN_MIN = 16
MIN_SAME_ROW_GAP_MIN = 30
START_SEED = 1307
N_TRAIN = 4
N_EVAL = 4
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


def manifest_windows(value):
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if "trace_row" in item and "trace_offset_min" in item:
                try:
                    yield int(item["trace_row"]), int(item["trace_offset_min"])
                except (TypeError, ValueError):
                    pass
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def manifest_seeds(value):
    if not isinstance(value, dict):
        return
    apps = value.get("apps", [])
    if not any(app in apps for app in APPS):
        return
    for key in ("seeds", "training_seeds", "evaluation_seeds"):
        values = value.get(key, [])
        if isinstance(values, list):
            for seed in values:
                if str(seed).isdigit():
                    yield int(seed)


def main():
    if OUT.exists():
        raise SystemExit(f"reservation output already exists; refusing overwrite: {OUT}")

    listing = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', "results", "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    used_seeds = {app: set() for app in APPS}
    used_windows = set()
    for relative in listing:
        path = ROOT / relative
        try:
            # Read only the bounded metadata prefix; never parse metric fields.
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        app = field(prefix, "app")
        seed = field(prefix, "seed")
        row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if app in used_seeds and seed is not None:
            used_seeds[app].add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), int(offset)))

    manifests = sorted((ROOT / "results").rglob("*seed-reservation.json"))
    for path in manifests:
        try:
            value = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        for app in APPS:
            if app in value.get("apps", []) if isinstance(value, dict) else False:
                used_seeds[app].update(manifest_seeds(value))
        used_windows.update(manifest_windows(value))

    selected = []
    seed = START_SEED
    while len(selected) < N_TRAIN + N_EVAL:
        if seed in HELD_OUT or any(seed in used_seeds[app] for app in APPS):
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        blocked = any(r == row and abs(offset - old) < MIN_SAME_ROW_GAP_MIN
                      for r, old in used_windows)
        if not blocked:
            blocked = any(
                r == row and abs(offset - old) < MIN_SAME_ROW_GAP_MIN
                for prior in selected
                for r, old in [(prior["trace_row"], prior["trace_offset_min"])])
        if blocked:
            seed += 1
            continue
        selected.append({
            "seed": int(seed), "trace_row": int(row),
            "trace_offset_min": int(offset), "trace_span_min": SPAN_MIN,
            "trace_peak_to_mean": float(ptm),
        })
        seed += 1

    common = {
        "metadata_only": True,
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "scan_method": "Read only app/seed/trace-row/offset from bounded archived-result prefixes and trace windows/seeds from reservation metadata; candidate segments generated from Azure trace counts. No performance outcomes read.",
        "minimum_same_row_start_gap_min": MIN_SAME_ROW_GAP_MIN,
        "apps": list(APPS), "trace_span_min": SPAN_MIN,
        "demand": "nominal rho=0.5, uncapped",
        "node_count": 10, "capacity_model": "CAP-W2 rounded",
        "network_model": "HOST-1",
        "not_for_confirmatory_claims": True,
    }
    OUT.mkdir(parents=True, exist_ok=False)
    train = dict(common,
        study="completion-time-router-v1-training",
        status="training-only-metadata-reservation",
        reserved_on="2026-11-29", only_training=True,
        seeds=[x["seed"] for x in selected[:N_TRAIN]],
        segments={str(x["seed"]): [
            {"app": app, **{k: x[k] for k in (
                "trace_row", "trace_offset_min", "trace_span_min",
                "trace_peak_to_mean")}} for app in APPS]
            for x in selected[:N_TRAIN]},
    )
    evaluation = dict(common,
        study="completion-time-router-v1-frozen-evaluation",
        status="reserved-closed-until-model-and-rule-frozen",
        reserved_on="2026-11-29", evaluation_seeds_opened=False,
        seeds=[x["seed"] for x in selected[N_TRAIN:]],
        segments={str(x["seed"]): [
            {"app": app, **{k: x[k] for k in (
                "trace_row", "trace_offset_min", "trace_span_min",
                "trace_peak_to_mean")}} for app in APPS]
            for x in selected[N_TRAIN:]},
    )
    (OUT / "training-seed-reservation.json").write_text(
        json.dumps(train, indent=2) + "\n")
    (OUT / "evaluation-seed-reservation.json").write_text(
        json.dumps(evaluation, indent=2) + "\n")
    index = {
        "study": "completion-time-router-v1",
        "reserved_on": "2026-11-29",
        "metadata_only": True,
        "training_manifest": "training-seed-reservation.json",
        "training_cells": N_TRAIN * len(APPS),
        "evaluation_manifest": "evaluation-seed-reservation.json",
        "evaluation_cells": N_EVAL * len(APPS),
        "evaluation_manifest_must_not_be_opened_until_freeze": True,
    }
    (OUT / "reservation-index.json").write_text(json.dumps(index, indent=2) + "\n")
    print(json.dumps({
        "archived_result_rows_scanned": len(listing),
        "reservation_manifests_scanned": len(manifests),
        "training_seeds": train["seeds"],
        "training_segments": train["segments"],
        "evaluation_seed_count": len(evaluation["seeds"]),
        "evaluation_seeds_written_to_separate_manifest": True,
        "evaluation_manifest_must_not_be_opened_until_freeze": True,
    }, indent=2))


if __name__ == "__main__":
    main()
