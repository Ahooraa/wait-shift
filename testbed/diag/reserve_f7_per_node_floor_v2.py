"""Metadata-only reservation for the per-node count-floor study.

This scanner records trace identifiers only. It never loads result metrics or
opens simulator outcomes to choose seeds.
"""

from __future__ import annotations

import gzip
import json
import os
import re
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario as S  # noqa: E402

OUT = ROOT / "results/host-network/f7-per-node-floor-v2"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
HELD_OUT = {7, 8, 9, 10}
START_SEED = 5014
N_SEEDS = 6
TRACE_SPAN_MIN = 18
MIN_SAME_ROW_GAP_MIN = 60
META_RE = re.compile(
    r'"(?P<key>seed|trace_row|trace_offset_min)"\s*:\s*'
    r'(?P<value>"(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?|true|false|null)'
)


def metadata_fields(prefix: str) -> dict:
    found = {}
    for match in META_RE.finditer(prefix):
        raw = match.group("value")
        try:
            value = json.loads(raw)
        except json.JSONDecodeError:
            continue
        found.setdefault(match.group("key"), value)
    return found


def add_manifest_ids(value, seeds: set[int], windows: set[tuple[int, float]]):
    if isinstance(value, dict):
        for key in ("seed", "seeds", "training_seeds", "evaluation_seeds", "held_out_seeds"):
            raw = value.get(key)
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
                add_manifest_ids(child, seeds, windows)
    elif isinstance(value, (list, tuple)):
        for child in value:
            if isinstance(child, (dict, list, tuple)):
                add_manifest_ids(child, seeds, windows)


def main():
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite reservation directory: {OUT}")
    used_seeds: set[int] = set(HELD_OUT)
    used_windows: set[tuple[int, float]] = set()
    files_scanned = manifests_scanned = 0
    roots = (ROOT / "results", Path.home() / "testbed-results")
    suffixes = (".json", ".json.gz", ".jsonl", ".jsonl.gz")

    for base in roots:
        if not base.exists():
            continue
        for directory, _subdirs, names in os.walk(base):
            for name in names:
                if not name.endswith(suffixes):
                    continue
                path = Path(directory) / name
                seed_match = re.search(r"(?:^|[._-])s(\d+)(?:[._-]|$)", name)
                if seed_match:
                    used_seeds.add(int(seed_match.group(1)))
                opener = gzip.open if name.endswith(".gz") else open
                try:
                    with opener(path, "rb") as stream:
                        prefix = stream.read(65536).decode("utf-8", "replace")
                    files_scanned += 1
                    fields = metadata_fields(prefix)
                    if fields.get("seed") is not None:
                        used_seeds.add(int(fields["seed"]))
                    if fields.get("trace_row") is not None and fields.get("trace_offset_min") is not None:
                        used_windows.add((int(fields["trace_row"]), float(fields["trace_offset_min"])))
                    if "reservation" in name.lower() or "manifest" in name.lower():
                        try:
                            add_manifest_ids(json.loads(prefix), used_seeds, used_windows)
                            manifests_scanned += 1
                        except json.JSONDecodeError:
                            # A JSONL manifest is handled by its first metadata record above.
                            pass
                except (OSError, EOFError, UnicodeError) as exc:
                    raise RuntimeError(f"metadata scan failed for {path}: {exc}") from exc

    selected = []
    seed = START_SEED
    while len(selected) < N_SEEDS:
        if seed in used_seeds:
            seed += 1
            continue
        try:
            _counts, row, offset, peak_to_mean = S.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < MIN_SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        item = dict(seed=int(seed), trace_row=int(row), trace_offset_min=int(offset),
                    trace_span_min=TRACE_SPAN_MIN, trace_peak_to_mean=float(peak_to_mean))
        selected.append(item)
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    manifest = dict(
        study="f7-per-node-floor-v2",
        status="preregistered-training-only-metadata-reservation",
        reserved_on="2026-12-09",
        metadata_only=True,
        training_only=True,
        apps=list(APPS),
        independent_source_windows_per_workload=N_SEEDS,
        matched_seed_windows=selected,
        analysis_split="One frozen six-trace development evaluation per workload; no outcome-based tuning or subset selection.",
        scenario=dict(arrivals="Azure 2019 trace-driven", nominal_load=0.5,
                     peak_cap_tasks_per_s=300, logical_nodes=10,
                     capacity_model="CAP-W2 rounded", network_model="HOST-1",
                     warmup_s_by_app={"690.ml": 60, "660.map-reduce": 60,
                                      "650.vid": 60, "680.excamera": 180},
                     measurement_window_s=900, drain_max_s=600),
        scan=dict(roots=[str(p) for p in roots], metadata_files_scanned=files_scanned,
                  reservation_manifests_scanned=manifests_scanned,
                  minimum_same_row_start_gap_min=MIN_SAME_ROW_GAP_MIN,
                  selection="First six unused integer seeds from 5014 whose 18-minute Azure source windows are at least 60 minutes from every used or reserved window on the same row. The same six windows are matched across the four workloads; 18 minutes covers the 180-second ExCamera warm-up plus its 900-second measured interval.",
                  fields_used=["seed", "trace_row", "trace_offset_min"],
                  outcome_values_used=False),
        exclusions=dict(held_out_seeds=[7, 8, 9, 10],
                        prior_per_node_floor_or_release_windows_excluded=True,
                        no_formal_evaluation_traces_opened=True),
    )
    OUT.mkdir(parents=True, exist_ok=False)
    target = OUT / "trace-reservation.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    print(json.dumps({"reservation": str(target), "metadata_files_scanned": files_scanned,
                      "reservation_manifests_scanned": manifests_scanned,
                      "traces": selected, "outcome_values_used": False,
                      "held_out_seeds_excluded": sorted(HELD_OUT)}, indent=2), flush=True)


if __name__ == "__main__":
    main()
