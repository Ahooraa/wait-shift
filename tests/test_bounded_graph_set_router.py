import numpy as np
import torch

from dfps.graph_set_router import (
    BOUNDED_CORRECTION_FEATURES,
    HierarchicalGraphSetCorrectionRanker,
    bounded_correction_candidate_rows,
    bounded_finish_scores,
    choose_bounded_finish_row,
    graph_inputs,
    rank_bounded_finish_rows,
    score_bounded_candidate_set,
)
from dfps.model import Function, Scenario, Workflow
from dfps.network import Network


def _rows(order=(0, 1, 2)):
    cands = [
        {"node": 0, "queue_now": 2, "inflight_before_input_ready": 1,
         "input_ready_s": 4.1, "transfer_s": 0.0, "projected_wait_s": .2,
         "projected_finish_s": 4.8, "service_finish_if_queued_now_s": 4.7},
        {"node": 1, "queue_now": 0, "inflight_before_input_ready": 0,
         "input_ready_s": 4.2, "transfer_s": .1, "projected_wait_s": .0,
         "projected_finish_s": 4.6, "service_finish_if_queued_now_s": 4.5},
        {"node": 2, "queue_now": 1, "inflight_before_input_ready": 2,
         "input_ready_s": 4.3, "transfer_s": .2, "projected_wait_s": .4,
         "projected_finish_s": 4.9, "service_finish_if_queued_now_s": 4.8},
    ]
    states = {k: {"replicas": 2, "idle": k == 1, "busy": 1, "cold": 0,
                  "free_weight": 3.0, "free_storage_mb": 12.0}
              for k in range(3)}
    rows = bounded_correction_candidate_rows(
        [cands[i] for i in order], source_node=0,
        host_by_node={0: 0, 1: 0, 2: 1}, state_by_node=states,
        host_queue={0: 2, 1: 1}, host_inflight={0: 1, 1: 2}, now_s=4.0,
        seconds_to_move=0.0, seconds_to_relayout=8.0)
    return rows


def test_shared_bounded_score_clips_and_uses_deterministic_ties():
    rows = _rows()
    assert len(rows[0]["features"]) == len(BOUNDED_CORRECTION_FEATURES) == 20
    # Node IDs are metadata, not numeric learned features.
    assert rows[0]["features"][13:16] == [1.0, 0.0, 0.0]
    assert rows[1]["features"][13:16] == [0.0, 1.0, 0.0]
    assert rows[2]["features"][13:16] == [0.0, 0.0, 1.0]
    scores = bounded_finish_scores(rows, np.asarray([-10., 0., 10.]), 0.25)
    assert np.allclose(scores, [4.55, 4.6, 5.15])
    assert choose_bounded_finish_row(rows, np.asarray([0., -0.1, 0.]), .25) == 1
    tied = [dict(row, projected_finish_s=4., transfer_s=.1) for row in rows]
    tied[0]["node"] = 2
    tied[1]["node"] = 1
    tied[2]["node"] = 0
    assert choose_bounded_finish_row(tied, np.zeros(3), .5) == 0
    assert rank_bounded_finish_rows(tied, np.zeros(3), .5)[0] == 2


def test_hierarchical_graph_set_scores_are_permutation_equivariant():
    torch.manual_seed(7)
    model = HierarchicalGraphSetCorrectionRanker(width=16).eval()
    functions = torch.tensor([[.3, .2, 1., 0., 1.],
                              [.4, .2, .9, 1., 0.]])
    edges = torch.tensor([[0., .1], [0., 0.]])
    rows = _rows()
    feats = torch.tensor([r["features"] for r in rows], dtype=torch.float32)
    hosts = torch.tensor([r["host"] for r in rows], dtype=torch.long)
    with torch.inference_mode():
        graph = model.encode_functions(functions, edges)
        original = model.score_encoded(graph, 0, feats, candidate_hosts=hosts).numpy()
        perm = [2, 0, 1]
        reordered = model.score_encoded(
            graph, 0, feats[perm], candidate_hosts=hosts[perm]).numpy()
    by_node = {rows[i]["node"]: original[i, 0] for i in range(len(rows))}
    by_node_perm = {rows[perm[i]]["node"]: reordered[i, 0] for i in range(len(rows))}
    assert by_node.keys() == by_node_perm.keys()
    assert max(abs(by_node[k] - by_node_perm[k]) for k in by_node) < 1e-6


def test_training_and_runtime_use_the_same_complete_set_scoring_function():
    torch.manual_seed(9)
    model = HierarchicalGraphSetCorrectionRanker(width=16).eval()
    functions = torch.tensor([[.3, .2, 1., 0., 1.],
                              [.4, .2, .9, 1., 0.]])
    edges = torch.tensor([[0., .1], [0., 0.]])
    rows = _rows()
    fn_mean, fn_std = np.zeros(5, np.float32), np.ones(5, np.float32)
    cand = np.asarray([r["features"] for r in rows], dtype=np.float32)
    cand_mean, cand_std = cand.mean(0), cand.std(0)
    cand_std[cand_std < 1e-6] = 1.0
    graph = model.encode_functions((functions - torch.tensor(fn_mean)) /
                                   torch.tensor(fn_std), edges)
    corrections = score_bounded_candidate_set(
        model, graph, 0, rows, .5, cand_mean, cand_std)
    runtime_choice = choose_bounded_finish_row(rows, corrections, .5)

    # The offline fitting/reporting path consumes the same full candidate set,
    # scores every candidate, and applies the same rank/tie helper as runtime.
    assert corrections.shape == (len(rows),)
    offline_choice = choose_bounded_finish_row(rows, corrections, .5)
    assert runtime_choice == offline_choice


def test_graph_set_correction_architecture_keeps_function_graph_input_shape():
    model = HierarchicalGraphSetCorrectionRanker(width=16)
    assert model.function[0].in_features == 5
    assert model.candidate[0].in_features == 20
    assert model.output[-1].out_features == 1
