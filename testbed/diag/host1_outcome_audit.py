"""Audit the separated decision inputs and full-run outcome labels."""
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import PlacementModel
from testbed.diag.hsp_imitation import features
from testbed.diag.host1_outcome_dispatch import verify_cell

OUT = ROOT / "results/host-network/outcome-labels"
FORBIDDEN = frozenset(("seed", "trace_row", "trace_offset_min", "trace_span",
                       "rho_effective", "rho_peak", "peak_tasks_per_s", "rate_series",
                       "arrival_hash", "decision_hash", "event_hash", "future",
                       "future_arrivals", "outcomes", "labels", "metrics", "resources",
                       "n_completed", "n_unfinished", "adjust_ms_p95"))


def inspect_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            if key in FORBIDDEN:
                raise ValueError("Future/provenance field in model input: " + key)
            inspect_keys(child)
    elif isinstance(value, list):
        for child in value:
            inspect_keys(child)


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    manifest = json.loads((OUT / "manifest.json").read_text())
    if manifest["status"] != "complete" or len(manifest["conditions"]) != 72:
        raise ValueError("Dataset incomplete")
    for version, meta in manifest["sources"].items():
        suffix = "" if version == "initial_421_424" else "-v2"
        if checksum(OUT / f"source-manifest{suffix}.sha256") != meta["manifest_sha256"]:
            raise ValueError("Source manifest checksum mismatch")
        if checksum(OUT / f"source-snapshot{suffix}.tar") != meta["snapshot_sha256"]:
            raise ValueError("Source snapshot checksum mismatch")
    torch.set_num_threads(1)
    torch.manual_seed(0)
    model = PlacementModel(width=32).eval()
    rows = {"train": set(), "validation": set()}
    totals = {"conditions": 0, "outcomes": 0, "usable_pairs": 0,
              "model_inputs_checked": 0, "train_outcomes": 0, "validation_outcomes": 0}
    for condition in manifest["conditions"]:
        ident = condition["id"]
        job = (condition["app"], condition["seed"], condition["level"])
        raw = verify_cell(json.loads((OUT / "cells" / (ident + ".json")).read_text()), job)
        loaded = {}
        for kind, entry in condition["files"].items():
            path = OUT / entry["path"]
            if checksum(path) != entry["sha256"]:
                raise ValueError("Dataset file checksum mismatch: " + ident + " " + kind)
            loaded[kind] = json.loads(path.read_text())
        inputs, labels, provenance = loaded["inputs"], loaded["labels"], loaded["provenance"]
        if set(inputs) != {"schema", "observation", "candidates"}:
            raise ValueError("Unexpected input wrapper")
        inspect_keys(inputs)
        if inputs["observation"] != raw["observation"]:
            raise ValueError("Input observation mismatch")
        expected = [{"id": c["id"], "layout": c["layout"]} for c in raw["candidates"]]
        if inputs["candidates"] != expected:
            raise ValueError("Input candidate mismatch")
        if labels["outcomes"] != raw["outcomes"]:
            raise ValueError("Outcome label mismatch")
        outcomes = {r["candidate_id"]: r for r in labels["outcomes"]}
        pairs = {r["candidate_id"]: r for r in labels["paired_against_f7"]}
        if outcomes.keys() != pairs.keys() or set(outcomes) != {c["id"] for c in inputs["candidates"]}:
            raise ValueError("Candidate/label join mismatch")
        baseline = outcomes[0]
        for ident_num, result in outcomes.items():
            pair = pairs[ident_num]
            usable = bool(result["eligible_for_training"] and baseline["eligible_for_training"])
            if pair["usable_pair"] != usable:
                raise ValueError("Pair mask mismatch")
            if usable:
                metrics, base = result["metrics"], baseline["metrics"]
                resources, base_resources = result["resources"], baseline["resources"]
                expected_values = {
                    "mean_delta_s": metrics["avg_makespan"] - base["avg_makespan"],
                    "p50_delta_s": metrics["p50_makespan"] - base["p50_makespan"],
                    "p99_delta_s": metrics["p99_makespan"] - base["p99_makespan"],
                    "cross_host_delta_mb": resources["cross_host_mb"] - base_resources["cross_host_mb"],
                    "cross_host_delta_mb_per_arrival": (resources["cross_host_mb"] - base_resources["cross_host_mb"]) / base["n_arrived"],
                    "relocation_delta_mb": resources["relocated_mb"] - base_resources["relocated_mb"],
                }
                if any(not np.isclose(pair[k], v, rtol=1e-12, atol=1e-12) for k, v in expected_values.items()):
                    raise ValueError("Pairwise label arithmetic mismatch")
                totals["usable_pairs"] += 1
            totals["outcomes"] += 1
            totals[condition["split"] + "_outcomes"] += 1
        with torch.no_grad():
            function_embedding, node_embedding = model.encode(features(inputs["observation"]))
        if (function_embedding.shape[0] != len(inputs["observation"]["functions"]) or
                node_embedding.shape[0] != len(inputs["observation"]["capacity"]) or
                not torch.isfinite(function_embedding).all() or not torch.isfinite(node_embedding).all()):
            raise ValueError("Graph/set encoder input check failed")
        rows[condition["split"]].add(provenance["trace_row"])
        totals["conditions"] += 1
        totals["model_inputs_checked"] += 1
    if rows["train"] & rows["validation"]:
        raise ValueError("Trace rows overlap between splits")
    totals["trace_rows"] = {split: sorted(values) for split, values in rows.items()}
    totals["status"] = "passed"
    (OUT / "audit.json").write_text(json.dumps(totals, indent=2))
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
