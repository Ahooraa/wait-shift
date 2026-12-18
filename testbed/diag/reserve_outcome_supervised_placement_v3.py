"""Reserve independent, unused Azure development windows for outcome supervision.

This program reads identifiers and trace metadata only. It never reads simulator
metrics or opens an outcome file beyond its metadata prefix.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario

OUT = ROOT / "results/host-network/outcome-supervised-layout-v3"
START_SEED = 12300
N_TRAIN, N_VALIDATION, N_EVALUATION = 24, 8, 8
HELD_OUT = set(range(7, 11))
MIN_ROW_GAP_MIN = 60
WINDOW_BINS = 18
SEED_IN_NAME = re.compile(r"(?:^|[._/-])s(\d+)(?:[._/-]|$)")
FIELDS = re.compile(rb'"(seed|trace_row|trace_offset_min|trace_offset)"\s*:\s*(-?\d+)')
SCANNED_EXTENSIONS = (".json", ".json.gz", ".jsonl", ".jsonl.gz")


def add_metadata(value, seeds: set[int], windows: set[tuple[int, int]]) -> None:
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            seed = item.get("seed")
            if isinstance(seed, int):
                seeds.add(seed)
            for key in ("seeds", "training_seeds", "validation_seeds", "evaluation_seeds",
                        "development_seeds", "held_out_seeds", "reserved_seeds"):
                vals = item.get(key)
                if isinstance(vals, (list, tuple)):
                    seeds.update(int(x) for x in vals if isinstance(x, int) or
                                 (isinstance(x, str) and x.isdigit()))
            row, offset = item.get("trace_row"), item.get("trace_offset_min")
            if isinstance(row, int) and isinstance(offset, int):
                windows.add((row, offset))
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)


def files_below(root: Path):
    if not root.exists():
        return
    for path in root.rglob("*"):
        if path.is_file() and any(path.name.endswith(ext) for ext in SCANNED_EXTENSIONS):
            yield path


def reserve() -> dict:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite an existing reservation: {OUT}")

    seeds: set[int] = set(HELD_OUT) | set(range(1, 11))
    windows: set[tuple[int, int]] = set()
    file_count = 0
    roots = [ROOT / "results", Path.home() / "testbed-results"]

    for root in roots:
        for path in files_below(root):
            file_count += 1
            seeds.update(int(x) for x in SEED_IN_NAME.findall(str(path)))
            try:
                opener = gzip.open if path.name.endswith(".gz") else open
                if any(tag in path.name.lower() for tag in ("reservation", "manifest")):
                    with opener(path, "rt", encoding="utf-8", errors="replace") as stream:
                        add_metadata(json.load(stream), seeds, windows)
                else:
                    with opener(path, "rb") as stream:
                        pairs = FIELDS.findall(stream.read(131072))
                    row_values = {int(v) for key, v in pairs if key == b"trace_row"}
                    offset_values = {int(v) for key, v in pairs
                                     if key in (b"trace_offset_min", b"trace_offset")}
                    seeds.update(int(v) for key, v in pairs if key == b"seed")
                    windows.update((row, offset) for row in row_values for offset in offset_values)
            except (OSError, EOFError, json.JSONDecodeError):
                continue

    # Older result rows sometimes omitted source-window fields. Reconstruct the
    # deterministic 16- and 18-minute source windows from their recorded seeds.
    for old_seed in sorted(seeds):
        if old_seed < 0:
            continue
        for bins in (16, WINDOW_BINS):
            try:
                _, row, offset, _ = sebs_scenario.azure_series(old_seed, bins)
            except (RuntimeError, ValueError, IndexError):
                continue
            windows.add((int(row), int(offset)))

    counts = {"low": 0, "medium": 0, "high": 0}
    train_levels = [level for _ in range(8) for level in ("low", "medium", "high")]
    validation_levels = ("low", "medium", "high", "low", "medium", "high", "low", "medium")
    selected: list[dict] = []
    selected_rows: set[int] = set()
    candidate_seed = START_SEED
    prior_rows = {row for row, _ in windows}
    print(f"Historical source rows excluded: {len(prior_rows)}", flush=True)

    while len(selected) < N_TRAIN + N_VALIDATION + N_EVALUATION:
        if candidate_seed > 30000:
            raise RuntimeError(f"Only {len(selected)} disjoint rows found before seed 30000; {len(prior_rows)} historical rows excluded")
        if candidate_seed in seeds:
            candidate_seed += 1
            continue
        try:
            series, row, offset, peak_mean = sebs_scenario.azure_series(candidate_seed, WINDOW_BINS)
        except (RuntimeError, ValueError, IndexError):
            candidate_seed += 1
            continue
        series = list(series)
        first_mean = sum(series[:16]) / 16.0
        full_mean = sum(series) / float(WINDOW_BINS)
        first_ratio = max(series[:16]) / first_mean if first_mean > 0 else 0.0
        full_ratio = max(series) / full_mean if full_mean > 0 else 0.0
        if not (1.5 <= first_ratio <= 2.5 and 1.5 <= full_ratio <= 2.5):
            candidate_seed += 1
            continue
        if int(row) in selected_rows or int(row) in prior_rows:
            candidate_seed += 1
            continue
        if any(old_row == int(row) and abs(int(offset) - old_offset) < MIN_ROW_GAP_MIN
               for old_row, old_offset in windows):
            candidate_seed += 1
            continue

        index = len(selected)
        if index < N_TRAIN:
            split, demand = "training", train_levels[index]
        elif index < N_TRAIN + N_VALIDATION:
            split, demand = "validation", validation_levels[index - N_TRAIN]
        else:
            split, demand = "final_development_evaluation", "medium"
        counts[demand] += 1
        selected.append({
            "seed": int(candidate_seed), "trace_row": int(row),
            "trace_offset_min": int(offset), "trace_span_min": WINDOW_BINS,
            "first16_peak_to_mean": float(first_ratio),
            "full18_peak_to_mean": float(full_ratio),
            "peak_to_mean_reported": float(peak_mean), "split": split,
            "demand": demand,
        })
        seeds.add(candidate_seed)
        selected_rows.add(int(row))
        windows.add((int(row), int(offset)))
        candidate_seed += 1

    payload = {
        "study": "outcome-supervised-layout-v3",
        "excluded_historical_row_count": len(prior_rows),
        "status": "reserved_metadata_only",
        "metadata_only": True,
        "source": "Azure F1 development trace",
        "window_rule": "18 minutes; peak/mean 1.5–2.5 over both the first 16 and full 18 minutes",
        "independent_unit": "trace row and 18-minute offset window; same-row starts separated by at least 60 minutes",
        "excluded_prior_identifiers": {"seed_ids": len(seeds) - len(selected),
                                         "source_windows": len(windows) - len(selected)},
        "metadata_files_scanned": file_count,
        "split_counts": {"training": N_TRAIN, "validation": N_VALIDATION,
                         "final_development_evaluation": N_EVALUATION},
        "training_demand_counts": {k: 8 for k in ("low", "medium", "high")},
        "validation_demand_counts": {"low": 3, "medium": 3, "high": 2},
        "evaluation_demand_counts": {"medium": N_EVALUATION},
        "demand_mapping": {"low": 0.25, "medium": 0.5, "high": 0.75},
        "windows": selected,
    }
    OUT.mkdir(parents=True)
    out = OUT / "split-manifest.json"
    out.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    digest = hashlib.sha256(out.read_bytes()).hexdigest()
    print(json.dumps({"manifest": str(out), "sha256": digest,
                      "metadata_files_scanned": file_count,
                      "split_counts": payload["split_counts"],
                      "demand_counts": payload["training_demand_counts"],
                      "seed_range": [selected[0]["seed"], selected[-1]["seed"]],
                      "unique_trace_rows": len({x["trace_row"] for x in selected}),
                      "windows": selected}, indent=2))
    return payload


if __name__ == "__main__":
    reserve()
