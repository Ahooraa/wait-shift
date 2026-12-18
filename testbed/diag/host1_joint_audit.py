"""Audit joint-candidate labels, matched baselines and scorer compatibility."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.host1_joint_candidates import overlap
from testbed.diag.host1_joint_dispatch import verify

OUT = ROOT / "results/host-network/joint-candidate-pilot"
ORIGINAL = ROOT / "results/host-network/outcome-labels"
FORBIDDEN = {"seed", "trace_row", "trace_span", "trace_offset_min", "rho_effective",
             "rho_peak", "peak_tasks_per_s", "rate_series", "arrival_hash", "event_hash",
             "future", "future_arrivals", "labels", "outcomes", "metrics", "resources"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def no_future(value):
    if isinstance(value, dict):
        for key, nested in value.items():
            if key in FORBIDDEN:
                raise ValueError("Future or provenance field in model input: " + key)
            no_future(nested)
    elif isinstance(value, list):
        for nested in value:
            no_future(nested)


def main():
    manifest = json.loads((OUT / "manifest.json").read_text())
    if manifest["status"] != "complete" or len(manifest["conditions"]) != 18:
        raise ValueError("Pilot not complete")
    if digest(OUT / "source-manifest.sha256") != manifest["source_manifest_sha256"]:
        raise ValueError("Source manifest mismatch")
    if digest(OUT / "source-snapshot.tar") != manifest["source_snapshot_sha256"]:
        raise ValueError("Source snapshot mismatch")
    if digest(ORIGINAL / "manifest.json") != manifest["original_dataset_manifest_sha256"]:
        raise ValueError("Original dataset manifest changed")
    if digest(ROOT / "dfps/hsp.py") != manifest["candidate_scorer_sha256"]:
        raise ValueError("Candidate scorer source changed")
    if digest(ROOT / "testbed/diag/hsp_imitation.py") != manifest["candidate_adapter_sha256"]:
        raise ValueError("Candidate adapter source changed")
    for key, path in (("candidate_generator_sha256", "testbed/diag/host1_joint_candidates.py"),
                      ("pilot_reporter_sha256", "testbed/diag/host1_joint_candidate_pilot.py"),
                      ("dispatcher_sha256", "testbed/diag/host1_joint_dispatch.py")):
        if digest(ROOT / path) != manifest[key]:
            raise ValueError("Pilot source changed: " + path)
    original = json.loads((ORIGINAL / "manifest.json").read_text())
    for condition in original["conditions"]:
        for info in condition["files"].values():
            if digest(ORIGINAL / info["path"]) != info["sha256"]:
                raise ValueError("Original input, outcome or provenance changed")
    torch.set_num_threads(1)
    torch.manual_seed(11)
    model = CandidatePlacementScorer(32).eval()
    checkpoint = ROOT / "results/host-network/transformer-designs/direct.pt"
    before = digest(checkpoint)
    model.encoder.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True))
    outcomes = conditions = 0
    statuses = Counter()
    useful_conditions = Counter()
    for condition in manifest["conditions"]:
        key = condition["id"]
        job = (condition["app"], condition["seed"], condition["demand"])
        if condition["seed"] not in (421, 422, 423) or condition["split"] != "train":
            raise ValueError("Non-training trace in pilot")
        raw = verify(json.loads((OUT / (key + ".json")).read_text()), job)
        data = {}
        for kind, info in condition["files"].items():
            path = OUT / info["path"]
            if digest(path) != info["sha256"]:
                raise ValueError("File checksum mismatch")
            data[kind] = json.loads(path.read_text())
        inputs, labels = data["inputs"], data["labels"]
        no_future(inputs)
        if inputs["observation"] != raw["observation"]:
            raise ValueError("Observation mismatch")
        expected = [{"id": 0, "layout": raw["observation"]["target_layout"]}]
        expected += [{"id": c["id"], "layout": c["layout"]} for c in raw["candidates"]]
        if inputs["candidates"] != expected:
            raise ValueError("Candidate input mismatch")
        if labels["outcomes"] != raw["outcomes"] or labels["f7_outcome"] != raw["f7_outcome"]:
            raise ValueError("Outcome mismatch")
        candidates = {c["id"]: c for c in raw["candidates"]}
        paired = {r["candidate_id"]: r for r in labels["paired_against_f7"]}
        if set(candidates) != set(paired) or set(candidates) != {r["candidate_id"] for r in raw["outcomes"]}:
            raise ValueError("Candidate/label join mismatch")
        baseline = raw["f7_outcome"]
        useful = False
        for result in raw["outcomes"]:
            pair = paired[result["candidate_id"]]
            if not result["eligible_for_training"] or not pair["usable_pair"]:
                raise ValueError("Incomplete or ineligible candidate")
            m, b = result["metrics"], baseline["metrics"]
            res, br = result["resources"], baseline["resources"]
            expected_delta = {"mean_delta_s": m["avg_makespan"] - b["avg_makespan"],
                              "p50_delta_s": m["p50_makespan"] - b["p50_makespan"],
                              "p99_delta_s": m["p99_makespan"] - b["p99_makespan"],
                              "cross_host_delta_mb": res["cross_host_mb"] - br["cross_host_mb"],
                              "cross_host_delta_mb_per_arrival": (res["cross_host_mb"] - br["cross_host_mb"]) / b["n_arrived"],
                              "relocation_delta_mb": res["relocated_mb"] - br["relocated_mb"]}
            if any(not np.isclose(pair[name], value, rtol=1e-12, atol=1e-12)
                   for name, value in expected_delta.items()):
                raise ValueError("Paired label arithmetic mismatch")
            candidate = candidates[result["candidate_id"]]
            source = candidate["source"]
            attempt = next(a for a in raw["attempts"]
                           if a["pair"] == source["pair"] and a["granularity"] == source["granularity"])
            groups = (np.arange(len(inputs["observation"]["capacity"])) if source["granularity"] == "node"
                      else np.asarray(inputs["observation"]["node_to_machine"]))
            actual_overlap = overlap(np.asarray(candidate["layout"]), tuple(source["pair"]), groups)
            threshold = attempt["baseline_overlap"] + .5 * (attempt["optimal_overlap"] - attempt["baseline_overlap"])
            if actual_overlap < threshold - 1e-7:
                raise ValueError("Candidate overlap target mismatch")
            useful |= (res["cross_host_mb"] < br["cross_host_mb"] - 1e-6
                       and m["avg_makespan"] <= 1.02 * b["avg_makespan"]
                       and m["p99_makespan"] <= 1.02 * b["p99_makespan"])
            outcomes += 1
        for attempt in raw["attempts"]:
            statuses[(attempt["outcome"], attempt["first_status"], attempt["second_status"])] += 1
        useful_conditions[condition["app"]] += int(useful)
        with torch.no_grad():
            encoded = candidate_features(inputs["observation"], [c["layout"] for c in inputs["candidates"]])
            scores = model(encoded)
        if scores.shape != (len(inputs["candidates"]), 3) or not torch.isfinite(scores).all():
            raise ValueError("Candidate scorer output shape or finite check failed")
        conditions += 1
    if digest(checkpoint) != before:
        raise ValueError("Existing checkpoint changed")
    result = {"status": "passed", "conditions": conditions, "new_candidate_outcomes": outcomes,
              "source_manifest_sha256": manifest["source_manifest_sha256"],
              "original_dataset_manifest_sha256": manifest["original_dataset_manifest_sha256"],
              "encoder_checkpoint_sha256": before,
              "solver_statuses": {str(k): v for k, v in statuses.items()},
              "conditions_with_a_traffic_saving_candidate_under_2pct_latency": dict(useful_conditions),
              "checks": ["all original dataset file checksums unchanged", "all pilot file checksums",
                         "train-only split", "no future/provenance keys in inputs",
                         "complete candidate/F7 pairs", "matched counts/capacity/change budget",
                         "colocation constraints", "paired label arithmetic",
                         "frozen checkpoint loads and remains unchanged", "finite candidate scorer outputs"]}
    (OUT / "audit.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
