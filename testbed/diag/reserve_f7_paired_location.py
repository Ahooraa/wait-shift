"""Reserve fresh paired-location traces from metadata only."""
from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed import sebs_scenario
from testbed.diag.reserve_f7_node_join_bottleneck_v1 import field, collect_manifest_metadata

OUT = Path(os.environ.get("DFPS_F7_PAIRED_LOCATION_OUT",
                          str(ROOT / "results/host-network/f7-paired-location-v1")))
START_SEED = 2372
APPS = ("680.excamera", "660.map-reduce")
TRACES_PER_APP = 4
TRACE_SPAN_MIN = 16
SAME_ROW_GAP_MIN = 60
HELD_OUT = {7, 8, 9, 10}


def reserve() -> dict:
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    roots = (ROOT / "results", Path.home() / "testbed-results")
    used_seeds: set[int] = set()
    used_windows: set[tuple[int, float]] = set()
    scanned = 0
    for root in roots:
        if not root.exists():
            continue
        for directory, _dirs, names in os.walk(root):
            for name in names:
                if not name.endswith((".json", ".json.gz", ".jsonl", ".jsonl.gz")):
                    continue
                path = Path(directory) / name
                match = re.search(r"(?:^|[._-])s(\d+)(?:[._-]|$)", name)
                if match:
                    used_seeds.add(int(match.group(1)))
                opener = gzip.open if name.endswith(".gz") else open
                try:
                    if "reservation" in name.lower() or "manifest" in name.lower():
                        # Parse the metadata container, but collect only seed and
                        # trace-window identifiers from it.
                        with opener(path, "rt", encoding="utf-8") as stream:
                            value = json.load(stream)
                        scanned += 1
                        collect_manifest_metadata(value, used_seeds, used_windows)
                        continue
                    if ".jsonl" in name:
                        with opener(path, "rt", encoding="utf-8") as stream:
                            for line in stream:
                                scanned += 1
                                seed_value, row_value, offset_value = (
                                    field(line, key) for key in ("seed", "trace_row", "trace_offset_min"))
                                if seed_value is not None:
                                    used_seeds.add(int(seed_value))
                                if row_value is not None and offset_value is not None:
                                    used_windows.add((int(row_value), float(offset_value)))
                        continue
                    with opener(path, "rb") as stream:
                        prefix = stream.read(65536).decode("utf-8", "replace")
                    scanned += 1
                except (OSError, UnicodeError) as exc:
                    raise RuntimeError(f"metadata scan failed at {path}: {exc}") from exc
                seed = field(prefix, "seed")
                row = field(prefix, "trace_row")
                offset = field(prefix, "trace_offset_min")
                if seed is not None:
                    used_seeds.add(int(seed))
                if row is not None and offset is not None:
                    used_windows.add((int(row), float(offset)))
    selected = []
    target_apps = [app for app in APPS for _ in range(TRACES_PER_APP)]
    seed = START_SEED
    while len(selected) < len(target_apps):
        if seed in used_seeds or seed in HELD_OUT:
            seed += 1
            continue
        try:
            _counts, row, offset, peak_to_mean = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        selected.append({"app": target_apps[len(selected)], "seed": int(seed),
                         "trace_row": int(row), "trace_offset_min": int(offset),
                         "trace_span_min": TRACE_SPAN_MIN,
                         "trace_peak_to_mean": float(peak_to_mean)})
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1

    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {
        "study": "f7-paired-location-v1", "metadata_only": True,
        "training_only": True, "reserved_on": "2026-12-04",
        "metadata_files_scanned": scanned, "roots_scanned": [str(x) for x in roots],
        "same_row_gap_min": SAME_ROW_GAP_MIN, "held_out_excluded": sorted(HELD_OUT),
        "evaluation_manifest_created": False, "training": selected,
    }
    (OUT / "trace-reservation.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"metadata_files_scanned": scanned, "training": selected,
                      "evaluation_manifest_created": False}, indent=2))
    return manifest


if __name__ == "__main__":
    reserve()
