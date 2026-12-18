"""Training-only parity gate for the bounded Graph–Set scoring path.

This reads only the existing training reservation and outcome-blind Stage 2
selection. It does not open evaluation metadata, labels, or result files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import (
    BOUNDED_CORRECTION_FEATURES,
    HierarchicalGraphSetCorrectionRanker,
    bounded_correction_candidate_rows,
    choose_bounded_finish_row,
    graph_inputs,
    score_bounded_candidate_set,
)
from testbed.diag.completion_time_router_scenario import scenario

BASE = ROOT / "results/host-network/completion-time-router-v1"
MANIFEST = BASE / "training-seed-reservation.json"
SELECTION = BASE / "stage2/selection.json"
OUT = ROOT / "results/host-network/completion-time-router-v2/training/shared-scoring-parity.json"
EXPECTED_SEEDS = {1307, 1308, 1309, 1310}


def _seconds_to_actions(now):
    period, first_relayout, epoch = 4.0, 10.0, 60.0
    rem = float(now) % period
    to_move = (period - rem) % period
    first_tick = np.ceil(first_relayout / period) * period
    if now < first_tick:
        next_tick = first_tick
    else:
        count = int(np.floor((float(now) - first_tick) / epoch)) + 1
        next_tick = first_tick + count * epoch
    return float(to_move), max(0.0, float(next_tick - now))


def _rows(state, hosts):
    cands = state["candidates"]
    host_by_node = {k: int(hosts[k]) for k in range(len(hosts))}
    queue_by_host, inflight_by_host = {}, {}
    for host in set(host_by_node.values()):
        same = [c for c in cands if host_by_node[int(c["node"])] == host]
        queue_by_host[host] = sum(int(c["queue_now"]) for c in same)
        inflight_by_host[host] = sum(int(c["inflight_before_input_ready"]) for c in same)
    states = {int(c["node"]): {"replicas": 0, "idle": 0, "busy": 0,
                                "cold": 0, "free_weight": 0.0,
                                "free_storage_mb": 0.0} for c in cands}
    move_s, relayout_s = _seconds_to_actions(float(state["time_s"]))
    return bounded_correction_candidate_rows(
        cands, source_node=int(state["source"]), host_by_node=host_by_node,
        state_by_node=states, host_queue=queue_by_host,
        host_inflight={int(c["node"]): inflight_by_host[
            host_by_node[int(c["node"])]] for c in cands},
        now_s=float(state["time_s"]), seconds_to_move=move_s,
        seconds_to_relayout=relayout_s)


def main():
    reservation = json.loads(MANIFEST.read_text())
    if (reservation.get("study") != "completion-time-router-v1-training" or
            reservation.get("only_training") is not True or
            set(map(int, reservation.get("seeds", []))) != EXPECTED_SEEDS):
        raise RuntimeError("training-only reservation mismatch")
    selected = json.loads(SELECTION.read_text())
    if (selected.get("training_only") is not True or
            set(map(int, selected.get("seeds", []))) != EXPECTED_SEEDS):
        raise RuntimeError("outcome-blind state selection mismatch")
    states = selected.get("states", [])
    if len(states) != 32:
        raise RuntimeError(f"expected 32 registered training states; found {len(states)}")

    prepared = []
    for state in states:
        seed = int(state["seed"])
        if seed not in EXPECTED_SEEDS:
            raise RuntimeError("selection contains an unregistered seed")
        sc, _, _ = scenario(state["app"], seed)
        functions, edges = graph_inputs(sc)
        rows = _rows(state, sc.network.hosts)
        nodes = {int(row["node"]) for row in rows}
        expected = set(map(int, state["candidate_nodes"]))
        labeled = {int(action["node"]) for action in state["actions"]}
        if nodes != expected or not labeled <= nodes:
            raise RuntimeError(f"candidate completeness/label mask failed: {state['state_id']}")
        prepared.append((state, functions, edges, rows))

    all_cand = np.concatenate([
        np.asarray([r["features"] for r in rows], dtype=np.float32)
        for _, _, _, rows in prepared], axis=0)
    cand_mean = all_cand.mean(0)
    cand_std = all_cand.std(0)
    cand_std[cand_std < 1e-6] = 1.0
    fn_data = np.concatenate([fn.numpy() for _, fn, _, _ in prepared], axis=0)
    fn_mean, fn_std = fn_data.mean(0), fn_data.std(0)
    fn_std[fn_std < 1e-6] = 1.0

    torch.set_num_threads(1)
    torch.manual_seed(1307)
    model = HierarchicalGraphSetCorrectionRanker(width=16).eval()
    report = []
    for state, functions, edges, rows in prepared:
        normalized_fn = (functions.numpy() - fn_mean) / fn_std
        with torch.inference_mode():
            graph = model.encode_functions(torch.as_tensor(normalized_fn), edges)
        corrections = score_bounded_candidate_set(
            model, graph, int(state["function"]), rows, 1.0,
            cand_mean, cand_std)
        chosen = choose_bounded_finish_row(rows, corrections, 1.0)

        perm = list(reversed(range(len(rows))))
        perm_rows = [rows[i] for i in perm]
        perm_corrections = score_bounded_candidate_set(
            model, graph, int(state["function"]), perm_rows, 1.0,
            cand_mean, cand_std)
        perm_choice = choose_bounded_finish_row(perm_rows, perm_corrections, 1.0)
        by_node = {int(row["node"]): float(corrections[i])
                   for i, row in enumerate(rows)}
        perm_by_node = {int(row["node"]): float(perm_corrections[i])
                        for i, row in enumerate(perm_rows)}
        max_delta = max(abs(by_node[node] - perm_by_node[node]) for node in by_node)
        if chosen != perm_choice or max_delta > 1e-6:
            raise RuntimeError(f"shared scorer permutation parity failed: {state['state_id']}, {max_delta}")
        report.append({"state_id": state["state_id"], "seed": int(state["seed"]),
                       "app": state["app"], "eligible": len(rows),
                       "labeled_actions": len(state["actions"]),
                       "runtime_choice": int(chosen), "training_choice": int(perm_choice),
                       "max_per_node_correction_delta": float(max_delta)})

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "study": "bounded-graph-set-training-parity-gate",
        "training_only": True, "evaluation_manifest_opened": False,
        "training_seeds": sorted(EXPECTED_SEEDS), "states": len(report),
        "eligible_candidates": int(sum(row["eligible"] for row in report)),
        "labeled_actions_checked_present": int(sum(row["labeled_actions"] for row in report)),
        "candidate_feature_order": list(BOUNDED_CORRECTION_FEATURES),
        "max_per_node_correction_delta": max(
            row["max_per_node_correction_delta"] for row in report),
        "choice_mismatches": 0, "candidate_set_omissions": 0,
        "pass": True, "states_report": report,
    }, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"pass": True, "states": len(report),
                      "eligible_candidates": sum(x["eligible"] for x in report),
                      "labeled_actions": sum(x["labeled_actions"] for x in report),
                      "max_correction_delta": max(
                          x["max_per_node_correction_delta"] for x in report),
                      "output": str(OUT.relative_to(ROOT))}, indent=2))


if __name__ == "__main__":
    main()
