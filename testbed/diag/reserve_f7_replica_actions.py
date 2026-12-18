"""Reserve fresh cross-workflow replica-action traces using metadata only."""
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
from testbed.diag import reserve_f7_node_join_bottleneck_v1 as metadata

OUT = ROOT / "results/host-network/f7-replica-actions-v1"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
START_SEED = 2318
TRACE_SPAN_MIN = 16
SAME_ROW_GAP_MIN = 60
HELD_OUT = {7, 8, 9, 10}


def reserve():
    if OUT.exists():
        raise FileExistsError(OUT)
    used_seeds, used_windows = set(), set()
    scanned = 0
    roots = (ROOT / "results", Path.home() / "testbed-results")
    for root in roots:
        if not root.exists():
            continue
        for directory, _, names in os.walk(root):
            for name in names:
                if not name.endswith((".json", ".json.gz", ".jsonl", ".jsonl.gz")):
                    continue
                path = Path(directory) / name
                match = re.search(r"(?:^|[._-])s(\d+)(?:[._-]|$)", name)
                if match:
                    used_seeds.add(int(match.group(1)))
                opener = gzip.open if name.endswith(".gz") else open
                try:
                    with opener(path, "rb") as handle:
                        prefix = handle.read(65536).decode("utf-8", "replace")
                    scanned += 1
                    value = metadata.field(prefix, "seed")
                    if value is not None:
                        used_seeds.add(int(value))
                    row = metadata.field(prefix, "trace_row")
                    offset = metadata.field(prefix, "trace_offset_min")
                    if row is not None and offset is not None:
                        used_windows.add((int(row), float(offset)))
                    if "reservation" in name.lower() or "manifest" in name.lower():
                        try:
                            metadata.collect_manifest_metadata(json.loads(prefix), used_seeds, used_windows)
                        except json.JSONDecodeError:
                            pass
                except (OSError, UnicodeError) as exc:
                    raise RuntimeError(f"metadata scan failed for {path}: {exc}") from exc

    selected = []
    seed = START_SEED
    while len(selected) < 12:
        if seed in used_seeds or seed in HELD_OUT:
            seed += 1
            continue
        try:
            _, row, offset, peak_to_mean = sebs_scenario.azure_series(seed, TRACE_SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(old_row == row and abs(offset - old_offset) < SAME_ROW_GAP_MIN
               for old_row, old_offset in used_windows):
            seed += 1
            continue
        app = APPS[len(selected) // 3]
        selected.append({"seed": seed, "app": app, "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": TRACE_SPAN_MIN,
                         "trace_peak_to_mean": float(peak_to_mean)})
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1
    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {"study": "f7-replica-actions-v1", "metadata_only": True,
                "training_only": True, "reserved_on": "2026-12-03",
                "metadata_files_scanned": scanned, "roots_scanned": [str(x) for x in roots],
                "same_row_gap_min": SAME_ROW_GAP_MIN, "held_out_excluded": [7, 8, 9, 10],
                "evaluation_manifest_created": False, "training": selected}
    (OUT / "trace-reservation.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"metadata_files_scanned": scanned, "training": selected,
                      "evaluation_manifest_created": False}, indent=2))


if __name__ == "__main__":
    reserve()
