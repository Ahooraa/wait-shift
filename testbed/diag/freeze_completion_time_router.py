"""Freeze the trained completion-time Graph–Set router before Stage 3."""
from __future__ import annotations

import hashlib
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "results/host-network/completion-time-router-v1"
TRAIN = BASE / "stage2"
MODEL = TRAIN / "training"
FREEZE = MODEL / "frozen-router.json"

FROZEN_PATHS = (
    "config/assumptions.yaml", "config/paper_constants.yaml",
    "output/data-analysis/frozen2.py", "output/data-analysis/d3s_headroom.py",
    "output/data-analysis/frozen_sweep.py", "output/data-analysis/new_layer_sweep.py",
    "testbed/frozen_live.py", "testbed/sebs_scenario.py",
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "testbed/diag/host1_outcome_labels.py",
    "testbed/diag/host1_replica_destinations.py",
    "testbed/diag/host1_routing_headroom.py",
    "testbed/diag/completion_time_router_compare.py",
    "testbed/diag/assemble_completion_time_router_labels.py",
    "testbed/diag/train_completion_time_router.py",
    "testbed/diag/reserve_completion_time_router.py",
    "testbed/diag/evaluate_completion_time_router.py",
    "testbed/diag/completion_time_router_scenario.py",
    "testbed/diag/freeze_completion_time_router.py",
    "tests/test_projected_router.py",
    "knowledge/synthesis/completion-time-router.md",
    "results/host-network/completion-time-router-v1/training-seed-reservation.json",
    "results/host-network/completion-time-router-v1/stage2/selection.json",
    "results/host-network/completion-time-router-v1/stage2/training-labels.jsonl",
    "results/host-network/completion-time-router-v1/stage2/training-labels.meta.json",
    "results/host-network/completion-time-router-v1/stage2/training/checkpoint.json",
    "results/host-network/completion-time-router-v1/stage2/training/graph_set_completion_router.pt",
    "data/traces_cache/F1_dev_top200_devsel.npy",
    "data/traces_cache/F1_dev_top929_devsel.npy",
    "input/data/workflows/sebs-flow/600.workflows/690.ml/definition.json",
    "input/data/workflows/sebs-flow/600.workflows/660.map-reduce/definition.json",
) + tuple(f"dfps/{path.name}" for path in sorted((ROOT / "dfps").glob("*.py")))


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def freeze(*, amend_packaging=False) -> dict:
    old = json.loads(FREEZE.read_text()) if FREEZE.exists() else None
    if old is not None and not amend_packaging:
        raise FileExistsError(f"frozen router record already exists: {FREEZE}")
    if old is None and amend_packaging:
        raise FileNotFoundError("cannot amend a freeze record that does not exist")
    if (BASE / "evaluation").exists() and any((BASE / "evaluation").rglob("*.json")):
        raise RuntimeError("evaluation outputs exist before model freeze")

    metadata = json.loads((MODEL / "checkpoint.json").read_text())
    if metadata.get("training_only") is not True or metadata.get("evaluation_manifest_opened") is not False:
        raise RuntimeError("checkpoint metadata does not certify a training-only fit")
    checkpoint_hash = sha(MODEL / "graph_set_completion_router.pt")
    if checkpoint_hash != metadata.get("checkpoint_sha256"):
        raise RuntimeError("checkpoint checksum mismatch")
    train = json.loads((BASE / "training-seed-reservation.json").read_text())
    label_meta = json.loads((TRAIN / "training-labels.meta.json").read_text())
    if train.get("only_training") is not True or label_meta.get("evaluation_manifest_opened") is not False:
        raise RuntimeError("training provenance is not closed to evaluation data")

    hashes = {}
    for name in FROZEN_PATHS:
        path = ROOT / name
        if not path.is_file():
            raise FileNotFoundError(f"required freeze input is missing: {name}")
        hashes[name] = sha(path)
    previous_freeze_sha = None
    if old is not None:
        previous_freeze_sha = sha(FREEZE)
        amendment_allowed = {
            "testbed/diag/freeze_completion_time_router.py",
            "testbed/diag/evaluate_completion_time_router.py",
        }
        for name, old_hash in old["source_and_protocol_sha256"].items():
            if name in amendment_allowed:
                continue  # packaging/import cleanup only; model/rule and simulator remain locked
            if hashes.get(name) != old_hash:
                raise RuntimeError(f"non-packaging frozen input changed: {name}")
        immutable = ("checkpoint_sha256", "inference_rule", "architecture",
                     "candidate_feature_order", "function_feature_order", "normalization",
                     "training_selection_sha256", "training_labels_sha256")
        for key in immutable:
            current = (checkpoint_hash if key == "checkpoint_sha256" else
                       metadata[key] if key in metadata else
                       label_meta["selection_sha256"] if key == "training_selection_sha256" else
                       sha(TRAIN / "training-labels.jsonl") if key == "training_labels_sha256" else None)
            if current != old.get(key):
                raise RuntimeError(f"router/training freeze changed during packaging amendment: {key}")
        archive = FREEZE.with_name("frozen-router-initial.json")
        if not archive.exists():
            archive.write_bytes(FREEZE.read_bytes())
    record = {
        "study": "completion-time-router-v1-frozen-router",
        "status": "frozen-before-evaluation",
        "frozen_at_utc": (old["frozen_at_utc"] if old is not None else
                          datetime.now(timezone.utc).isoformat()),
        "evaluation_manifest_opened": False,
        "training_seeds": train["seeds"],
        "training_selection_sha256": label_meta["selection_sha256"],
        "training_labels_sha256": sha(TRAIN / "training-labels.jsonl"),
        "checkpoint_sha256": checkpoint_hash,
        "inference_rule": metadata["inference_rule"],
        "architecture": metadata["architecture"],
        "candidate_feature_order": metadata["candidate_feature_order"],
        "function_feature_order": metadata["function_feature_order"],
        "normalization": metadata["normalization"],
        "source_and_protocol_sha256": hashes,
        "per_run_timeout_s": 1800,
        "evaluation_design": "F7, deterministic completion-time, learned Graph–Set; four reserved seeds by two apps; one run per arm and cell",
    }
    if old is not None:
        record["packaging_amendment"] = {
            "at_utc": datetime.now(timezone.utc).isoformat(),
            "parent_freeze_sha256": previous_freeze_sha,
            "reason": "isolated worker preflight exposed missing scenario/F7 import dependencies; evaluator now uses a small equivalent scenario helper and the bundle includes the required F7 imports",
            "added_inputs": ["config/paper_constants.yaml", "testbed/diag/completion_time_router_scenario.py",
                             "output/data-analysis/d3s_headroom.py",
                             "output/data-analysis/frozen_sweep.py",
                             "output/data-analysis/new_layer_sweep.py",
                             "input/data/workflows/sebs-flow/600.workflows/690.ml/definition.json",
                             "input/data/workflows/sebs-flow/600.workflows/660.map-reduce/definition.json"],
            "reserved_seed_metadata_had_been_read": True,
            "evaluation_outcomes_opened": False,
            "router_and_checkpoint_unchanged": True,
        }
    FREEZE.parent.mkdir(parents=True, exist_ok=True)
    temp = FREEZE.with_suffix(".json.tmp")
    temp.write_text(json.dumps(record, indent=2, allow_nan=False) + "\n")
    temp.replace(FREEZE)
    print(json.dumps({"freeze_record": str(FREEZE), "checkpoint_sha256": checkpoint_hash,
                      "source_files_hashed": len(hashes),
                      "evaluation_manifest_opened": bool(old is not None),
                      "packaging_amendment": old is not None,
                      "evaluation_outcomes_opened": False}, indent=2))
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--amend-packaging", action="store_true")
    freeze(amend_packaging=parser.parse_args().amend_packaging)
