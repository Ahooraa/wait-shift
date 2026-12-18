from types import SimpleNamespace

import numpy as np

from dfps.graph_set_router import (
    choose_candidate_row,
    feasible_destinations,
    rank_candidate_rows,
)


def test_runtime_and_training_ranker_share_choice_and_permutation_rule():
    rows = [(7, [0., 0., 0., 0., 0., 0., 0., 0.2]),
            (3, [0., 0., 0., 0., 0., 0., 0., 0.1]),
            (1, [0., 0., 0., 0., 0., 0., 0., 0.1])]
    scores = np.asarray([[1., 3., 0.], [2., 2., 0.], [1., 3., 0.]])

    picked = choose_candidate_row(rows, scores, ranking="latency")
    order = rank_candidate_rows(rows, scores, ranking="latency")
    assert picked == rows[order[0]][0] == 1

    perm = [2, 0, 1]
    permuted_rows = [rows[i] for i in perm]
    permuted_scores = scores[perm]
    assert choose_candidate_row(permuted_rows, permuted_scores,
                                ranking="latency") == picked


def test_latency_ranking_uses_same_two_outputs_as_deployment():
    rows = [(0, [0.] * 8), (1, [0.] * 8)]
    # Output 2 favors node 0; the deployed latency score favors node 1.
    scores = np.asarray([[0.8, 0.8, -0.9], [0.1, 0.1, 0.9]])
    assert choose_candidate_row(rows, scores, ranking="latency") == 1


def test_feasibility_mask_is_shared_and_stably_ordered():
    sim = SimpleNamespace(
        N=4,
        cnt=np.asarray([[1, 0, 1, 1]]),
        esc=np.asarray([2., 2., 2., 2.]),
        storage_used=np.asarray([1.5, 0., 0.5, 1.]),
    )
    assert feasible_destinations(sim, 0, size=0.75) == [2, 3]
    assert feasible_destinations(sim, 0, [3, 0, 2], size=0.75,
                                 old_node=0, reserved_storage=0.5) == [0, 2, 3]
