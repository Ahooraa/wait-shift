"""Metadata-only reservation for the fresh F7 cumulative-release replication."""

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
from testbed.diag.reserve_f7_node_join_bottleneck_v1 import field, collect_manifest_metadata  # noqa: E402

OUT = ROOT / "results/host-network/f7-cumulative-release-v1"
APPS = ("690.ml", "660.map-reduce")
START_SEED = 5000
N_SEEDS = 3
SPAN_MIN = 16
GAP_MIN = 60
HELD_OUT = {7, 8, 9, 10}


def main():
    if OUT.exists():
        raise FileExistsError(f"refusing to overwrite {OUT}")
    used_seeds, used_windows = set(), set()
    files_scanned = manifests_scanned = 0
    roots = (ROOT / "results", Path.home() / "testbed-results")
    for base in roots:
        if not base.exists():
            continue
        for directory, _, names in os.walk(base):
            for name in names:
                if not name.endswith((".json", ".json.gz", ".jsonl", ".jsonl.gz")):
                    continue
                path = Path(directory) / name
                match = re.search(r"(?:^|[._-])s(\d+)(?:[._-]|$)", name)
                if match:
                    used_seeds.add(int(match.group(1)))
                opener = gzip.open if name.endswith(".gz") else open
                try:
                    with opener(path, "rb") as stream:
                        prefix = stream.read(65536).decode("utf-8", "replace")
                    files_scanned += 1
                    seed = field(prefix, "seed")
                    row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
                    if seed is not None:
                        used_seeds.add(int(seed))
                    if row is not None and offset is not None:
                        used_windows.add((int(row), float(offset)))
                    if "reservation" in name.lower() or "manifest" in name.lower():
                        try:
                            collect_manifest_metadata(json.loads(prefix), used_seeds, used_windows)
                            manifests_scanned += 1
                        except json.JSONDecodeError:
                            pass
                except (OSError, EOFError, UnicodeError) as exc:
                    raise RuntimeError(f"could not audit metadata in {path}: {exc}") from exc

    selected = []
    seed = START_SEED
    while len(selected) < N_SEEDS:
        if seed in used_seeds or seed in HELD_OUT:
            seed += 1
            continue
        try:
            _, row, offset, ptm = S.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(r == row and abs(offset - old) < GAP_MIN for r, old in used_windows):
            seed += 1
            continue
        selected.append(dict(seed=seed, trace_row=int(row), trace_offset_min=int(offset),
                             trace_span_min=SPAN_MIN, trace_peak_to_mean=float(ptm)))
        used_seeds.add(seed)
        used_windows.add((int(row), float(offset)))
        seed += 1
    manifest = dict(study="f7-cumulative-release-v1-fresh-development", metadata_only=True,
                    reserved_on="2026-12-09", training_only=True, apps=list(APPS),
                    matched_seed_pairs=selected, rho_nominal=0.5, peak_tasks_cap=300,
                    n_nodes=10, capacity_model="CAP-W2", network_model="HOST-1",
                    warmup_s=60, measurement_window_s=900, held_out_excluded=[7, 8, 9, 10],
                    source_trace_span_min=SPAN_MIN, minimum_same_row_start_gap_min=GAP_MIN,
                    metadata_files_scanned=files_scanned, reservation_manifests_scanned=manifests_scanned,
                    roots_scanned=[str(x) for x in roots], outcome_values_used=False,
                    selection="First three unused integer seeds from 5000 whose Azure trace source windows are at least 60 minutes from every used or reserved window; one matched ML and MapReduce pair per seed. No performance fields read.",
                    policy_frozen_from="knowledge/synthesis/f7-cumulative-release-policy.md",
                    policy=dict(concurrent_release_budget=12, max_new_per_callback=4,
                                retention_s=180, safety_rule="registered pressure/queue exits"),
                    gates=dict(capacity_saving_min=0.05, p99_ratio_max=1.05,
                               required_joint_passes_per_workload=2, independent_traces=3))
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "trace-reservation.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({k: manifest[k] for k in ("metadata_files_scanned", "reservation_manifests_scanned", "matched_seed_pairs", "held_out_excluded", "outcome_values_used")}, indent=2))


if __name__ == "__main__":
    main()
