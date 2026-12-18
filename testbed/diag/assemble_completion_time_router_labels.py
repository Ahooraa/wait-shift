"""Verify frozen-panel outcomes and assemble training-only Graph–Set labels."""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.projected_router import completion_candidate_features
from dfps.graph_set_router import graph_inputs
from testbed.diag.completion_time_router_labels import (
    APPS, OUT, STAGE1, branch_jobs, digest_json, reservation, scenario_for,
)

DATASET = OUT / "training-labels.jsonl"
META = OUT / "training-labels.meta.json"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    if DATASET.exists() or META.exists():
        raise FileExistsError("refusing to overwrite the assembled training labels")
    selection_path = OUT / "selection.json"
    selection = json.loads(selection_path.read_text())
    selection_digest = selection.pop("selection_sha256", None)
    if selection_digest != digest_json(selection):
        raise RuntimeError("frozen selection checksum mismatch")
    selection["selection_sha256"] = selection_digest
    if selection.get("training_only") is not True:
        raise RuntimeError("selection is not training-only")
    train_res = reservation()
    if set(map(int, train_res["seeds"])) != set(map(int, selection["seeds"])):
        raise RuntimeError("selection and training reservation disagree")

    jobs = branch_jobs(selection)
    expected_files = set()
    branch_by_state_node = {}
    for state, action in jobs:
        path = OUT / "branches" / f"{state['state_id']}.n{action['node']}.json"
        expected_files.add(path.name)
        if not path.is_file():
            raise FileNotFoundError(f"missing frozen-panel branch: {path.name}")
        branch = json.loads(path.read_text())
        if (branch.get("study") != "completion-time-router-v1-stage2-branch" or
                branch.get("training_only") is not True or
                branch.get("selection_sha256") != selection_digest or
                branch.get("state_id") != state["state_id"] or
                int(branch.get("forced_node", -1)) != int(action["node"]) or
                branch.get("forced_applied") != 1 or
                branch.get("metrics", {}).get("n_unfinished") != 0):
            raise RuntimeError(f"branch integrity fields invalid: {path.name}")
        if branch["target"].get("event_prefix_sha256") != state["event_prefix_sha256"]:
            raise RuntimeError(f"branch target prefix differs: {path.name}")
        branch_by_state_node[(state["state_id"], int(action["node"]))] = branch
    actual_files = {p.name for p in (OUT / "branches").glob("*.json")}
    if actual_files != expected_files:
        extra = sorted(actual_files - expected_files)
        missing = sorted(expected_files - actual_files)
        raise RuntimeError(f"branch file set differs; extra={extra}, missing={missing}")

    records = []
    baseline_files = set()
    for state in selection["states"]:
        app, seed = state["app"], int(state["seed"])
        sc, _, _, _ = scenario_for(app, seed)
        g, e = graph_inputs(sc)
        baseline_path = STAGE1 / f"{app}.s{seed}.completion-time.json"
        baseline_files.add(baseline_path.name)
        baseline = json.loads(baseline_path.read_text())
        base_mean = float(baseline["metrics"]["avg_makespan"])
        base_p99 = float(baseline["metrics"]["p99_makespan"])
        candidates = sorted(state["candidates"], key=lambda x: int(x["node"]))
        features = [completion_candidate_features(c, state["time_s"], len(sc.ecc)).tolist()
                    for c in candidates]
        labels = []
        labelled_nodes = set()
        for action in state["actions"]:
            node = int(action["node"])
            if node in labelled_nodes:
                raise RuntimeError("duplicate action node in frozen panel")
            labelled_nodes.add(node)
            if node == int(state["completion_node"]):
                mean_delta = p99_delta = 0.0
                win = False  # equality with the policy is not an improvement
                metrics = baseline["metrics"]
                event_hash = metrics["event_hash"]
            else:
                branch = branch_by_state_node[(state["state_id"], node)]
                metrics = branch["metrics"]
                mean_delta = math.log(float(metrics["avg_makespan"]) / base_mean)
                p99_delta = math.log(float(metrics["p99_makespan"]) / base_p99)
                win = bool(mean_delta < 0.0 and p99_delta < 0.0)
                if (abs(mean_delta - float(branch["targets"]["log_mean_ratio"])) > 1e-12 or
                        abs(p99_delta - float(branch["targets"]["log_p99_ratio"])) > 1e-12):
                    raise RuntimeError("stored branch target does not match recomputed ratio")
                event_hash = metrics["event_hash"]
            labels.append({"node": node, "roles": action["roles"],
                           "log_mean_ratio": mean_delta,
                           "log_p99_ratio": p99_delta,
                           "joint_win": win, "event_hash": event_hash})
        records.append({
            "state_id": state["state_id"], "app": app, "seed": seed,
            "kind": state["kind"], "half": state["half"],
            "time_s": float(state["time_s"]), "function": int(state["function"]),
            "source": int(state["source"]), "completion_node": int(state["completion_node"]),
            "f7_candidate_node": state["f7_candidate_node"],
            "selection_sha256": selection_digest,
            "functions": g.tolist(), "edges": e.tolist(),
            "candidate_nodes": [int(c["node"]) for c in candidates],
            "candidate_features": features,
            "candidate_completion_s": [float(c["projected_finish_s"]) for c in candidates],
            "candidate_transfer_s": [float(c["transfer_s"]) for c in candidates],
            "labels": labels,
            "n_feasible": len(candidates), "n_labelled": len(labels),
            "outcome_reference": {"mean": base_mean, "p99": base_p99},
        })
    if len(records) != len(selection["states"]):
        raise RuntimeError("not all selected states were assembled")
    DATASET.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(DATASET) + ".tmp")
    with tmp.open("w") as f:
        for record in records:
            f.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")
    tmp.replace(DATASET)
    metadata = {
        "study": "completion-time-router-v1-stage2-training-labels",
        "training_only": True, "evaluation_manifest_opened": False,
        "selection_sha256": selection_digest,
        "dataset_sha256": sha256(DATASET),
        "states": len(records), "labelled_actions": sum(x["n_labelled"] for x in records),
        "unique_alternative_branches": len(expected_files),
        "baseline_reference_files": sorted(baseline_files),
        "source_branch_files": sorted(expected_files),
    }
    tmpmeta = Path(str(META) + ".tmp")
    tmpmeta.write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n")
    tmpmeta.replace(META)
    wins = sum(int(label["joint_win"]) for r in records for label in r["labels"])
    print(json.dumps({**metadata, "joint_win_actions": wins,
                      "dataset": str(DATASET)}), flush=True)


if __name__ == "__main__":
    main()
