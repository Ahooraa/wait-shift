"""Reserve disjoint development trace windows for conversion replays."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import reserve_f7_node_join_bottleneck_v1 as prior
from testbed import sebs_scenario

OUT = ROOT / "results/host-network/f7-conversion-replays-v1"


def main():
    if OUT.exists():
        raise SystemExit(f"Reservation directory already exists: {OUT}")
    seeds, windows = set(), set()
    prefixes = manifests = 0
    for base, _, files in os.walk(ROOT / "results"):
        for name in files:
            if not name.endswith(".json"):
                continue
            path = Path(base) / name
            if "reservation" in name.lower() or "manifest" in name.lower():
                try:
                    value = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                prior.collect_manifest_metadata(value, seeds, windows)
                manifests += 1
                continue
            try:
                with path.open("rb") as stream:
                    prefix = stream.read(8192).decode("utf-8", "replace")
            except OSError:
                continue
            prefixes += 1
            seed, row, offset = (prior.field(prefix, k) for k in ("seed", "trace_row", "trace_offset_min"))
            if seed is not None:
                seeds.add(int(seed))
            if row is not None and offset is not None:
                windows.add((int(row), float(offset)))
    selected = []
    for seed in range(2200, 100000):
        if seed in seeds or seed in {7, 8, 9, 10}:
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, 16)
        except RuntimeError:
            continue
        if any(row == old_row and abs(offset - old_offset) < 60 for old_row, old_offset in windows):
            continue
        selected.append({"seed": seed, "trace_row": int(row), "trace_offset_min": int(offset),
                         "trace_span_min": 16, "trace_peak_to_mean": float(ptm)})
        seeds.add(seed)
        windows.add((int(row), float(offset)))
        if len(selected) == 24:
            break
    if len(selected) != 24:
        raise RuntimeError("could not find 24 disjoint windows")
    OUT.mkdir(parents=True, exist_ok=False)
    manifest = {"study": "f7-conversion-replays-v1", "metadata_only": True,
                "prefixes_scanned": prefixes, "manifests_scanned": manifests,
                "training": selected[:12], "validation": selected[12:],
                "same_row_gap_min": 60, "trace_bins": 16,
                "held_out_seeds_excluded": [7, 8, 9, 10]}
    target = OUT / "trace-reservation.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
