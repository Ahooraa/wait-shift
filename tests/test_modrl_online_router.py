from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import torch

from dfps.model import Workflow
from dfps.modrl_d3qn import (
    CANDIDATE_FEATURES, EDGE_FEATURES, FUNCTION_FEATURES,
    NODE_FEATURES, NODE_FUNCTION_FEATURES, TASK_FEATURES,
    D3QNTransition, GraphSetDuelingQ, PaddedMLPDuelingQ,
    ObservationNormalizer, PrioritizedReplay, TailExcessReward,
    transition_target,
)
from dfps.modrl_router import ModRLGraphSetScorer, build_runtime_observation
from dfps.projected_router import _root_plan_free_storage
from dfps.solution import IDLE


def _observation():
    task_features = np.zeros((3, TASK_FEATURES), dtype=np.float32)
    task_features[:, 0] = 1.0
    task_features[1, 7] = 0.5
    task_functions = np.asarray([0, 1, 0], dtype=np.int64)
    function_features = np.asarray([[0.5, 0.1, 1, 0, 1, 0, 0],
                                    [0.7, 0.2, 1, 1, 0, 0, 0]], dtype=np.float32)
    edge_index = np.asarray([[0, 1], [1, 2]], dtype=np.int64)
    edge_features = np.asarray([[0.3, 0.1, 1, 1], [0.7, 0.3, 0, 0]], dtype=np.float32)
    node_function = np.arange(4 * 2 * NODE_FUNCTION_FEATURES, dtype=np.float32).reshape(
        4, 2, NODE_FUNCTION_FEATURES) / 50
    node_features = np.asarray([[0.9, 0.8], [0.7, 0.6], [0.5, 0.4], [0.3, 0.2]], dtype=np.float32)
    same_host = np.asarray([[1, 1, 0, 0], [1, 1, 0, 0],
                            [0, 0, 1, 1], [0, 0, 1, 1]], dtype=np.bool_)
    candidate = np.zeros((4, CANDIDATE_FEATURES), dtype=np.float32)
    candidate[:, 0] = [0.1, 0.2, 0.3, 0.4]
    finish = np.asarray([0.3, 0.0, 0.6, 0.1], dtype=np.float32)
    transfer = np.asarray([0.4, 0.1, 0.2, 0.3], dtype=np.float32)
    mask = np.asarray([True, False, True, True], dtype=np.bool_)
    from dfps.modrl_d3qn import RouterObservation
    return RouterObservation(task_features, task_functions, function_features,
                             edge_index, edge_features, node_function,
                             node_features, same_host, candidate, finish,
                             transfer, mask, 1)


def _permute_nodes(obs, perm):
    return type(obs)(
        task_features=obs.task_features.copy(),
        task_functions=obs.task_functions.copy(),
        function_features=obs.function_features.copy(),
        edge_index=obs.edge_index.copy(), edge_features=obs.edge_features.copy(),
        node_function_features=obs.node_function_features[perm].copy(),
        node_features=obs.node_features[perm].copy(),
        same_host=obs.same_host[np.ix_(perm, perm)].copy(),
        candidate_features=obs.candidate_features[perm].copy(),
        projected_finish_s=obs.projected_finish_s[perm].copy(),
        transfer_s=obs.transfer_s[perm].copy(),
        action_mask=obs.action_mask[perm].copy(), task_index=obs.task_index)


def test_zero_advantage_uses_completion_time_with_deterministic_ties():
    obs = _observation()
    model = GraphSetDuelingQ(width=16, heads=4, graph_layers=2,
                             analytic_scale_s=0.25)
    model.eval()
    with torch.inference_mode():
        q = model(obs.tensors())
    # Feasible nodes have offsets 0.3, 0.6, 0.1: lowest finish wins.
    assert int(torch.argmax(q).item()) == 3


def test_zero_head_exact_fastpath_matches_completion_time_ties():
    model = GraphSetDuelingQ(width=16, heads=4, graph_layers=2,
                             analytic_scale_s=0.25)
    scorer = ModRLGraphSetScorer(model, zero_head_fastpath=True)
    candidates = [
        {"node": 4, "projected_finish_s": 1.2, "transfer_s": 0.1},
        {"node": 3, "projected_finish_s": 1.0, "transfer_s": 0.5},
        {"node": 2, "projected_finish_s": 1.0, "transfer_s": 0.2},
        {"node": 1, "projected_finish_s": 1.0, "transfer_s": 0.2},
    ]
    chosen = scorer.rank_state(
        None, 0, 0, candidates, 0.0, request=object(), task_id=0,
        decision_kind="root")
    assert chosen == 1
    assert scorer.stats()["zero_head_fastpath"] is True
    assert scorer.stats()["decisions"] == 1


def test_full_forward_and_shortcut_match_on_the_same_candidates():
    obs = _observation()
    model = GraphSetDuelingQ(width=16, heads=4, graph_layers=2,
                             analytic_scale_s=0.25)
    model.eval()
    candidates = [
        {"node": int(node), "projected_finish_s": float(obs.projected_finish_s[node]),
         "transfer_s": float(obs.transfer_s[node])}
        for node in np.flatnonzero(obs.action_mask)
    ]
    with torch.inference_mode():
        q = model(obs.tensors(copy_arrays=False)).cpu().numpy()
    eligible = np.flatnonzero(obs.action_mask)
    prior = -(obs.projected_finish_s[eligible] -
              obs.projected_finish_s[eligible].min()) / model.analytic_scale_s
    # The advantage correction is exactly zero; only the shared state value
    # remains after subtracting the analytic finish-time prior.
    np.testing.assert_allclose(q[eligible] - prior,
                               np.full(len(eligible), (q[eligible] - prior).mean()),
                               rtol=1e-6, atol=1e-6)
    full_choice = min(map(int, eligible), key=lambda node: (
        -float(q[node]), float(obs.projected_finish_s[node]),
        float(obs.transfer_s[node]), node))
    fast = ModRLGraphSetScorer(model, zero_head_fastpath=True)
    shortcut_choice = fast.rank_state(
        None, 0, 0, candidates, 0.0, request=object(), task_id=0,
        decision_kind="root")
    assert full_choice == shortcut_choice


def test_observation_normalizer_fits_and_freezes_training_only_features():
    obs = _observation()
    normalizer = ObservationNormalizer()
    normalizer.update(obs)
    normalizer.freeze()
    transformed = normalizer.transform(obs)
    assert transformed.action_mask.tolist() == obs.action_mask.tolist()
    np.testing.assert_array_equal(transformed.projected_finish_s, obs.projected_finish_s)
    np.testing.assert_allclose(transformed.task_features.mean(axis=0), 0.0, atol=1e-6)
    restored = ObservationNormalizer.from_state_dict(normalizer.state_dict())
    np.testing.assert_allclose(restored.transform(obs).candidate_features,
                               transformed.candidate_features)


def test_graph_set_q_is_equivariant_to_node_permutation():
    obs = _observation()
    perm = np.asarray([2, 0, 3, 1])
    model = GraphSetDuelingQ(width=16, heads=4, graph_layers=2,
                             analytic_scale_s=0.25)
    model.eval()
    with torch.inference_mode():
        q = model(obs.tensors()).numpy()
        q_perm = model(_permute_nodes(obs, perm).tensors()).numpy()
    np.testing.assert_allclose(q_perm, q[perm], rtol=1e-6, atol=1e-6)


def test_padded_mlp_uses_same_zero_head_completion_prior():
    obs = _observation()
    model = PaddedMLPDuelingQ(max_tasks=4, max_functions=3, max_nodes=5,
                              width=16, analytic_scale_s=0.25)
    model.eval()
    with torch.inference_mode():
        q, parts = model(obs.tensors(), return_parts=True)
    assert int(torch.argmax(q).item()) == 3
    assert parts["graph_ms"] == 0.0


def test_tail_excess_integral_matches_direct_formula():
    reward = TailExcessReward({0: 2.0}, {0: 2.0}, lambda_per_s=0.0)
    reward.arrived(10, 0, 0.0, cohort=True)
    reward.start_transition(0.0)
    reward.advance(5.0)
    reward.completed(10)
    value, elapsed = reward.close_transition(5.0)
    assert value == -1.5
    assert elapsed == 5.0
    assert reward.undiscounted_total == 1.5
    assert reward.unweighted_tail_excess_s == 3.0


def test_elapsed_time_double_dqn_discount():
    assert transition_target(2.0, 2.0, np.log(2.0), 8.0) == 4.0
    assert transition_target(2.0, 2.0, np.log(2.0), 8.0, terminal=True) == 2.0


def test_prioritized_replay_enforces_sampling_probability_floor():
    replay = PrioritizedReplay(capacity=4, alpha=1.0, priority_floor=0.01,
                               probability_floor=0.05, seed=3)
    for action in range(3):
        replay.add(D3QNTransition({}, action, 0.0, 1.0, None, True))
    replay.update_priorities([0], [1e9])
    probabilities = replay.probabilities()
    assert np.isclose(probabilities.sum(), 1.0)
    assert (probabilities >= 0.05 - 1e-12).all()


def test_tail_excess_accounts_for_time_before_first_routing_action():
    reward = TailExcessReward({0: 2.0}, {0: 2.0}, lambda_per_s=0.0)
    reward.arrived(10, 0, 0.0, cohort=True)
    reward.advance(5.0)  # first learned route action happens at t=5
    reward.start_transition(5.0)
    reward.advance(6.0)
    reward.completed(10)
    action_reward, elapsed = reward.close_transition(6.0)
    assert action_reward == -0.5
    assert elapsed == 1.0
    assert reward.undiscounted_total == 2.0
    assert reward.unweighted_tail_excess_s == 4.0


def test_completed_cohort_payload_is_released_and_reward_resets_between_runs():
    reward = TailExcessReward({0: 2.0}, {0: 2.0}, lambda_per_s=0.0)
    reward.arrived(7, 0, 0.0, cohort=True)
    reward.advance(1.0)
    reward.completed(7)
    assert reward.cohort == {}
    assert reward.cohort_size == 1
    assert reward.unfinished_cohort_size == 0
    reward.reset()
    assert reward.cohort_size == 0
    assert reward.unfinished_cohort_size == 0


def test_root_plan_capacity_does_not_double_credit_provisional_root():
    workflow = SimpleNamespace(roots=(0,), input_total=lambda task: {0: 4.0, 1: 7.0}[task])
    sim = SimpleNamespace(N=2, esc=np.asarray([10.0, 10.0]),
                          storage_used=np.asarray([0.0, 0.0]))
    free = _root_plan_free_storage(sim, SimpleNamespace(wf=workflow), {0: 0, 1: 0})
    # The non-root task reserves 7 MB. The provisional root is not committed
    # to sim.storage_used, so node 0 has 3 MB free, not 7 MB.
    np.testing.assert_allclose(free, [3.0, 10.0])


def test_live_observation_has_per_function_queues_and_no_numeric_node_feature():
    wf = Workflow.from_edges(0, 3, [(0, 1), (1, 2)], [0, 1, 0],
                             {(0, 1): 2.0, (1, 2): 5.0}, 1.0)
    inst = [[[] for _ in range(2)] for _ in range(4)]
    inst[0][0] = [SimpleNamespace(state=IDLE, run=None, swap_to=None)]
    queue = [[[] for _ in range(2)] for _ in range(4)]
    sim = SimpleNamespace(
        N=4, F=2, now=10.0,
        sc=SimpleNamespace(workflows=[wf], fw=np.ones(2), ecc=np.full(4, 2.0)),
        net=SimpleNamespace(hosts=np.asarray([0, 0, 1, 1]),
                            stt=lambda size, src, dst: float(size) * abs(src - dst) / 10),
        exec_time=np.asarray([1.0, 2.0]), cold_start=np.asarray([0.2, 0.3]),
        cnt=np.ones((2, 4), dtype=int), inst=inst, queue=queue,
        storage_used=np.zeros(4), esc=np.full(4, 10.0),
        weighted_used=lambda node: 1.0,
        active_requests={},
    )
    req = SimpleNamespace(id=1, wf=wf, origin=0, t_arr=2.0,
                          plan={0: 0, 1: 1, 2: 2}, pending=[1, 1, 1],
                          task_status=[1, 0, 0], task_actual_node=[-1, -1, -1])
    sim.active_requests[req.id] = req
    candidates = [
        {"node": 0, "queue_now": 2, "inflight_before_input_ready": 1,
         "projected_wait_s": 0.2, "transfer_s": 0.1, "input_ready_s": 10.1,
         "projected_finish_s": 11.2, "service_finish_if_queued_now_s": 11.0},
        {"node": 2, "queue_now": 0, "inflight_before_input_ready": 0,
         "projected_wait_s": 0.0, "transfer_s": 0.2, "input_ready_s": 10.2,
         "projected_finish_s": 11.2, "service_finish_if_queued_now_s": 11.2},
    ]
    obs = build_runtime_observation(sim, request=req, task_id=0,
                                    candidates=candidates, planned_plan=req.plan)
    assert obs.action_mask.tolist() == [True, False, True, False]
    assert obs.node_function_features.shape == (4, 2, NODE_FUNCTION_FEATURES)
    assert obs.same_host[0, 1] and not obs.same_host[0, 2]
    assert obs.candidate_features[0, 0] > obs.candidate_features[2, 0]
    assert obs.candidate_features[0, 7] == 1.0
    assert obs.candidate_features[2, 7] == 0.0
    assert obs.candidate_features[0, 8] < obs.candidate_features[2, 8]
    np.testing.assert_allclose(obs.task_features[0, 9], np.log1p(8.0))
    assert obs.task_features[0, 0] == 0.0
    assert obs.task_features[0, 1] == 1.0
