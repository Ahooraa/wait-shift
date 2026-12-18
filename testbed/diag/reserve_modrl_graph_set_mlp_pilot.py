"""Reserve disjoint MapReduce pilot windows from metadata only.

This deliberately records limited provenance: it excludes identifiable source
rows/windows and seeds in the repository, but cannot certify global historical
independence because the Azure outcome-file audit left rowless files unresolved.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/modrl-graph-set-mlp-pilot-v1"
APP = "660.map-reduce"
SPAN_MIN = 16
START_SEED = 20_000
N_TRAIN = 3
N_DEV = 3
HELD_OUT = {7, 8, 9, 10}


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    if OUT.exists():
        raise SystemExit(f"reservation directory already exists; refusing overwrite: {OUT}")
    metadata_index_path = ROOT / "output/data-analysis/modrl-graph-set-mlp-pilot-v1/identifiable-exclusions.json"
    if not metadata_index_path.is_file():
        raise SystemExit("run index_modrl_trace_metadata.py before reserving windows")
    metadata_index = json.loads(metadata_index_path.read_text(encoding="utf-8"))
    if metadata_index.get("generated_from_metadata_only") is not True:
        raise SystemExit("metadata index does not declare metadata-only generation")
    index_script = ROOT / "testbed/diag/index_modrl_trace_metadata.py"
    if metadata_index.get("scan_script_sha256") != sha(index_script):
        raise SystemExit("metadata index was produced by a different scanner version")
    used_seeds = set(map(int, metadata_index["identifiable_seeds"])) | HELD_OUT
    used_windows = {tuple(map(int, x)) for x in metadata_index["identifiable_windows"]}
    used_rows = set(map(int, metadata_index["identifiable_source_rows"]))

    selected, selected_rows = [], set()
    seed = START_SEED
    while len(selected) < N_TRAIN + N_DEV and seed < START_SEED + 200_000:
        if seed in used_seeds:
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        row, offset = int(row), int(offset)
        if row in used_rows or row in selected_rows:
            seed += 1
            continue
        selected.append({"seed": seed, "trace_row": row,
                         "trace_offset_min": offset,
                         "trace_span_min": SPAN_MIN,
                         "trace_peak_to_mean": float(ptm)})
        selected_rows.add(row)
        seed += 1
    if len(selected) != N_TRAIN + N_DEV:
        raise SystemExit(
            f"only {len(selected)} identifiable unused source rows found; "
            "do not open outcomes or weaken the split automatically")

    scenario_path = ROOT / "testbed/diag/completion_time_router_scenario.py"
    trace_loader_path = ROOT / "dfps/traces.py"
    azure_cache_path = ROOT / "data/traces_cache/F1_dev_top200_devsel.npy"
    common = {
        "study": "modrl-graph-set-mlp-mapreduce-pilot-v1",
        "metadata_only": True,
        "outcomes_opened": False,
        "app": APP,
        "trace_span_min": SPAN_MIN,
        "demand": "Azure F1, nominal rho=0.5, uncapped",
        "nodes": 10,
        "capacity_model": "CAP-W2 rounded",
        "network_model": "HOST-1",
        "warmup_s": 60,
        "measurement_duration_s": 960,
        "max_drain_s": 600,
        "sampling_rule": ("ascending unused integer seeds from 20000; retain the first "
                          "six whose Azure F1 metadata maps to six distinct source rows "
                          "not referenced by scanned repository result prefixes/manifests"),
        "metadata_index_sha256": sha(metadata_index_path),
        "scanned_json_files": int(metadata_index["json_files_scanned"]),
        "scanned_reservation_manifests": int(
            metadata_index["reservation_or_manifest_files_scanned"]),
        "identifiable_used_seed_count": len(used_seeds),
        "identifiable_used_source_row_count": len(used_rows),
        "identifiable_used_windows_count": len(used_windows),
        "excluded_held_out_seeds": sorted(HELD_OUT),
        "source_provenance": (
            "limited development provenance; the prior audit certified 0/200 rows "
            "conservatively clean globally and left 14,110 outcome-marked files with "
            "unresolved row identity. This reservation excludes identifiable rows "
            "and seeds only and is not confirmatory."),
        "scenario_builder_sha256": sha(scenario_path),
        "azure_trace_loader_sha256": sha(trace_loader_path),
        "azure_cache_sha256": sha(azure_cache_path),
        "sebs_scenario_sha256": sha(ROOT / "testbed/sebs_scenario.py"),
        "reservation_script_sha256": sha(Path(__file__)),
    }
    train = selected[:N_TRAIN]
    dev = selected[N_TRAIN:]
    train_record = dict(common, split="training", seeds=[x["seed"] for x in train],
                        segments={str(x["seed"]): {k: v for k, v in x.items()
                                                   if k != "seed"} for x in train})
    dev_record = dict(common, split="development", seeds=[x["seed"] for x in dev],
                      segments={str(x["seed"]): {k: v for k, v in x.items()
                                                 if k != "seed"} for x in dev})
    OUT.mkdir(parents=True, exist_ok=False)
    (OUT / "training-reservation.json").write_text(json.dumps(train_record, indent=2) + "\n")
    (OUT / "development-reservation.json").write_text(json.dumps(dev_record, indent=2) + "\n")
    print(json.dumps({"training": train_record["seeds"],
                      "development": dev_record["seeds"],
                      "segments": {**train_record["segments"], **dev_record["segments"]},
                      "used_seed_count": len(used_seeds),
                      "used_source_row_count": len(used_rows),
                      "scanned_files": int(metadata_index["json_files_scanned"]),
                      "outcomes_opened": False}, indent=2))


if __name__ == "__main__":
    main()
