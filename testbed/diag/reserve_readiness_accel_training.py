"""Reserve four ExCamera training windows from metadata only.

No simulator outcomes or forecast labels are read. The scan records identifiers
from result prefixes and reservation manifests, then selects the first eligible
Azure F1 windows in ascending seed order.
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

OUT = ROOT / "results/host-network/readiness-forecast-rateaccel-v1"
START_SEED = 160009
MAX_SEED = 180000
N_TRAIN = 4
SPAN_MIN = 18
MIN_SAME_ROW_GAP_MIN = 60
HELD_OUT = set(range(7, 11))
EXTENSIONS = (".json", ".json.gz", ".jsonl", ".jsonl.gz")
SEED_IN_NAME = re.compile(r"(?:^|[._-])(?:s|seed[-_]?)(\d+)(?:[._-]|$)", re.I)
FIELD = re.compile(rb'"(seed|trace_row|trace_offset_min|trace_offset)"\s*:\s*(-?\d+)')
PRIOR_READINESS_MANIFEST = ROOT / "output/data-analysis/readiness-forecast/development-manifest.json"


def _opener(path: Path):
    return gzip.open if path.name.endswith(".gz") else open


def _add_manifest_metadata(value, seeds: set[int], windows: set[tuple[int, int]]) -> None:
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            for key, raw in item.items():
                normalized = str(key).lower()
                if normalized == "seed" or normalized.endswith("_seed"):
                    try:
                        seeds.add(int(raw))
                    except (TypeError, ValueError):
                        pass
                elif normalized.endswith("_seeds") or normalized == "seeds":
                    values = raw if isinstance(raw, (list, tuple)) else [raw]
                    for candidate in values:
                        try:
                            seeds.add(int(candidate))
                        except (TypeError, ValueError):
                            pass
            try:
                row = int(item["trace_row"])
                offset = int(item.get("trace_offset_min", item.get("trace_offset")))
                windows.add((row, offset))
            except (KeyError, TypeError, ValueError):
                pass
            stack.extend(item.values())
        elif isinstance(item, (list, tuple)):
            stack.extend(item)


def _iter_metadata_files(root: Path):
    if not root.exists():
        return
    for path in root.rglob("*"):
        if path.is_file() and any(path.name.endswith(ext) for ext in EXTENSIONS):
            yield path


def _scan_result_prefix(path: Path, seeds: set[int], windows: set[tuple[int, int]]) -> int:
    seeds.update(int(x) for x in SEED_IN_NAME.findall(path.name))
    with _opener(path)(path, "rb") as stream:
        prefix = stream.read(131072)
    fields = FIELD.findall(prefix)
    row_values = {int(value) for key, value in fields if key == b"trace_row"}
    offset_values = {int(value) for key, value in fields
                     if key in (b"trace_offset_min", b"trace_offset")}
    seeds.update(int(value) for key, value in fields if key == b"seed")
    # Cross-pairing values found in one file is conservative: it can exclude an
    # extra window, but cannot make a known window appear unused.
    windows.update((row, offset) for row in row_values for offset in offset_values)
    return len(prefix)


def reserve() -> dict:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite an existing reservation: {OUT}")

    seeds: set[int] = set(HELD_OUT)
    windows: set[tuple[int, int]] = set()
    files_scanned = manifests_scanned = result_prefix_bytes = 0
    unreadable_files: list[str] = []
    roots = (ROOT / "results", Path.home() / "testbed-results")

    for root in roots:
        for path in _iter_metadata_files(root):
            files_scanned += 1
            try:
                if "manifest" in path.name.lower() or "reservation" in path.name.lower():
                    with _opener(path)(path, "rt", encoding="utf-8", errors="replace") as stream:
                        if ".jsonl" in path.name:
                            for line in stream:
                                if line.strip():
                                    _add_manifest_metadata(json.loads(line), seeds, windows)
                        else:
                            _add_manifest_metadata(json.load(stream), seeds, windows)
                    manifests_scanned += 1
                else:
                    result_prefix_bytes += _scan_result_prefix(path, seeds, windows)
            except (OSError, EOFError, json.JSONDecodeError, UnicodeError) as exc:
                unreadable_files.append(str(path.relative_to(ROOT)) if path.is_relative_to(ROOT)
                                        else str(path))

    # Include the consumed readiness reservation, which lives under output/ and
    # is intentionally outside the archived-results scan roots.
    if PRIOR_READINESS_MANIFEST.is_file():
        _add_manifest_metadata(json.loads(PRIOR_READINESS_MANIFEST.read_text()), seeds, windows)

    # Reconstruct known windows from every discovered seed. These are source
    # identifiers only; no outcomes or readiness labels are accessed.
    reconstructed = 0
    for old_seed in sorted(seeds):
        if old_seed < 0:
            continue
        for span in (16, SPAN_MIN):
            try:
                _series, row, offset, _ratio = sebs_scenario.azure_series(old_seed, span)
            except (RuntimeError, ValueError, IndexError):
                continue
            windows.add((int(row), int(offset)))
            reconstructed += 1

    prior_rows = {row for row, _offset in windows}
    selected: list[dict] = []
    selected_rows: set[int] = set()
    candidate_seed = START_SEED
    examined = valid_metadata = criterion_skips = overlap_skips = used_seed_skips = 0
    while len(selected) < N_TRAIN:
        if candidate_seed > MAX_SEED:
            raise RuntimeError(f"Only {len(selected)} rows selected by seed {MAX_SEED}")
        examined += 1
        if candidate_seed in seeds or candidate_seed in HELD_OUT:
            used_seed_skips += 1
            candidate_seed += 1
            continue
        try:
            series, row, offset, reported_ratio = sebs_scenario.azure_series(candidate_seed, SPAN_MIN)
        except (RuntimeError, ValueError, IndexError):
            candidate_seed += 1
            continue
        valid_metadata += 1
        values = list(series)
        mean16 = sum(values[:16]) / 16.0
        mean18 = sum(values) / float(SPAN_MIN)
        ratio16 = max(values[:16]) / mean16 if mean16 > 0 else 0.0
        ratio18 = max(values) / mean18 if mean18 > 0 else 0.0
        if not (1.5 <= ratio16 <= 2.5 and 1.5 <= ratio18 <= 2.5):
            criterion_skips += 1
            candidate_seed += 1
            continue
        if int(row) in prior_rows or int(row) in selected_rows or any(
                old_row == int(row) and abs(int(offset) - old_offset) < MIN_SAME_ROW_GAP_MIN
                for old_row, old_offset in windows):
            overlap_skips += 1
            candidate_seed += 1
            continue
        selected.append({
            "app": "680.excamera", "seed": int(candidate_seed),
            "trace_row": int(row), "trace_offset_min": int(offset),
            "trace_span_min": SPAN_MIN, "demand": "medium",
            "first16_peak_to_mean": float(ratio16),
            "full18_peak_to_mean": float(ratio18),
            "reported_peak_to_mean": float(reported_ratio), "split": "training",
        })
        seeds.add(candidate_seed)
        selected_rows.add(int(row))
        windows.add((int(row), int(offset)))
        candidate_seed += 1

    script_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    payload = {
        "study": "excamera-readiness-rate-acceleration-v1",
        "status": "training_reserved_metadata_only",
        "metadata_only": True,
        "reserved_on": "2026-12-14",
        "source": "Azure F1 development trace; ExCamera, medium demand",
        "training_window_count": N_TRAIN,
        "future_test_window_count": 4,
        "future_test_reservation": "not created; reserve only after training baselines and targets are frozen",
        "selection": {
            "ascending_seed_start": START_SEED,
            "seed_search_end": MAX_SEED,
            "window_minutes": SPAN_MIN,
            "peak_to_mean_first16_and_full18": [1.5, 2.5],
            "distinct_source_rows": True,
            "minimum_same_row_gap_minutes": MIN_SAME_ROW_GAP_MIN,
            "excluded_formal_holdout_seeds": sorted(HELD_OUT),
            "exclude_identifiable_used_or_reserved_seeds_and_source_rows": True,
        },
        "scan": {
            "roots": [str(root) for root in roots],
            "metadata_files_scanned": files_scanned,
            "reservation_or_manifest_files_scanned": manifests_scanned,
            "result_prefix_bytes_read": result_prefix_bytes,
            "known_seed_windows_reconstructed": reconstructed,
            "candidate_seeds_examined": examined,
            "candidate_seeds_with_valid_trace_metadata": valid_metadata,
            "peak_ratio_rejected": criterion_skips,
            "overlap_rejected": overlap_skips,
            "known_seed_rejected": used_seed_skips,
            "unreadable_metadata_files": unreadable_files,
            "explicit_prior_readiness_manifest": str(PRIOR_READINESS_MANIFEST.relative_to(ROOT)),
            "outcome_values_opened": False,
            "forecast_labels_opened": False,
        },
        "provenance_limitation": (
            "Historical rowless outcome files prevent certification of global row independence. "
            "This reservation excludes all identifiable used/reserved seeds and rows and is "
            "limited-provenance development evidence, not certified global independence."
        ),
        "reservation_script_sha256": script_sha,
        "training": selected,
    }
    OUT.mkdir(parents=True)
    manifest_path = OUT / "training-reservation.json"
    manifest_path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    payload["reservation_manifest_sha256"] = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(payload, indent=2, allow_nan=False) + "\n")
    print(json.dumps({
        "manifest": str(manifest_path),
        "reservation_script_sha256": script_sha,
        "reservation_manifest_sha256": payload["reservation_manifest_sha256"],
        "scan": payload["scan"], "training": selected,
    }, indent=2))
    return payload


if __name__ == "__main__":
    reserve()
