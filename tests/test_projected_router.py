from types import SimpleNamespace
import hashlib
import json

import numpy as np
import pytest

from dfps.projected_router import CompletionTimeRouter


class _Network:
    def stt(self, size, source, destination):
        return 0.0 if int(destination) == 0 else 1.0


class _Sim:
    N = 2
    now = 0.0
    net = _Network()
    exec_time = np.asarray([10.0])
    cnt = np.asarray([[1, 1]])
    esc = np.asarray([10.0, 10.0])
    storage_used = np.asarray([0.0, 0.0])
    queue = [[[]], [[]]]

    def live_availability(self, function, node):
        return [(0.0, 0)]

    @staticmethod
    def in_window(_arrival):
        return True


def test_inflight_work_due_before_input_arrival_changes_route_choice():
    sim = _Sim()
    router = CompletionTimeRouter()
    # With no reservations, local node 0 wins on zero transfer time.
    picked = router._choose(sim, 0, [0, 1], 0, 1.0, storage_size=1.0)
    assert picked[0] == 0

    # One already-routed task due at node 0 before the new input arrives makes
    # its projected completion worse; the router chooses node 1 directly.
    router._add_reservation(("state", 9, 0), 0, 0, 0.0, 3, "state")
    picked = router._choose(sim, 0, [0, 1], 0, 1.0, storage_size=1.0)
    assert picked[0] == 1
    assert picked[1]["inflight_before_input_ready"] == 0  # node 1 has no inbound work


def test_later_inflight_reservation_does_not_count_as_ahead():
    sim = _Sim()
    router = CompletionTimeRouter()
    router._add_reservation(("state", 9, 0), 0, 0, 0.25, 3, "state")
    picked = router._choose(sim, 0, [0, 1], 0, 0.0, storage_size=1.0)
    assert picked[0] == 0
    assert picked[1]["inflight_before_input_ready"] == 0


def test_only_matching_state_or_mover_event_releases_reservation():
    router = CompletionTimeRouter()
    sim = _Sim()
    req = SimpleNamespace(id=7, pending=[1], plan=[0],
                          wf=SimpleNamespace(ft=[0]))
    router.event_scheduled(sim, 2.0, 11, "state", req, 0, None)
    assert ("state", 7, 0) in router._reservations
    router.event_started(sim, 2.0, 11, "state", req, 0, None)
    assert ("state", 7, 0) not in router._reservations

    run = SimpleNamespace(req=req, task=0, f=0)
    router.event_scheduled(sim, 3.0, 12, "enqueue", run, 0, None)
    router.event_scheduled(sim, 4.0, 13, "enqueue", run, 1, None)
    key = ("enqueue", 7, 0)
    router.event_started(sim, 3.0, 12, "enqueue", run, 0, None)
    assert router._reservations[key][3] == 13
    router.event_started(sim, 4.0, 13, "enqueue", run, 1, None)
    assert key not in router._reservations


def test_observer_matches_prediction_to_actual_enqueue_wait():
    from dfps.projected_router import QueueWaitObserver
    from dfps.sim import Sim

    sim = _Sim()
    sim.now = 5.0
    req = SimpleNamespace(id=4, task=2, t_arr=1.0)
    run = SimpleNamespace(req=req, task=2, t_enq=4.0)
    observer = QueueWaitObserver()
    observer.task_started(sim, SimpleNamespace(), run)
    assert observer.stats() == {
        "n": 1, "mean": 1.0, "p50": 1.0, "p95": 1.0, "p99": 1.0}

    router = CompletionTimeRouter()
    router._chosen_prediction[(4, 2)] = 0.25
    router.task_started(sim, SimpleNamespace(), run)
    stats = router.prediction_wait_stats()
    assert stats["matched_tasks"] == 1
    assert stats["predicted_wait_s"]["mean"] == 0.25
    assert stats["observed_enqueue_to_start_s"]["mean"] == 1.0
    assert stats["observed_minus_predicted_s"]["mean"] == 0.75


def test_sim_start_notifies_both_read_only_observers():
    from dfps.projected_router import QueueWaitObserver
    from dfps.sim import BUSY, Sim

    sim = SimpleNamespace(
        _exec_s=lambda _run: 1.0, _late_idle=None, now=5.0, trace=None,
        queue_priority=None, warmup=0.0, duration=100.0, busy_time=0.0,
        _at=lambda *_args: None, in_window=lambda _arrival: True,
    )
    observer = QueueWaitObserver()
    router = CompletionTimeRouter()
    sim.route_observer, sim.router_policy = observer, router
    request = SimpleNamespace(id=9, task=1, t_arr=1.0)
    run = SimpleNamespace(req=request, task=1, t_enq=4.0)
    router._chosen_prediction[(9, 1)] = 0.5
    instance = SimpleNamespace(state=0, run=None, busy_until=0.0, token=0)

    Sim._start(sim, instance, run)

    assert instance.state == BUSY
    assert observer.stats()["mean"] == 1.0
    assert router.prediction_wait_stats()["matched_tasks"] == 1


class _FixedLearnedScorer:
    def __init__(self, node):
        self.node = int(node)
        self.calls = 0

    def rank(self, function, candidates, decision_time, n_nodes):
        self.calls += 1
        assert {int(row["node"]) for row in candidates}
        return self.node

    def stats(self):
        return {"calls": self.calls}


def test_learned_router_uses_its_choice_without_f7_route_fallback():
    scorer = _FixedLearnedScorer(1)
    router = CompletionTimeRouter(learned_scorer=scorer)
    chosen, _ = router._choose(_Sim(), 0, [0, 1], 0, 1.0,
                               storage_size=1.0, f7_candidate_node=0)
    assert chosen == 1
    assert scorer.calls == 1
    assert router.stats()["learned_scorer"]["calls"] == 1


def test_learned_router_fails_closed_for_an_out_of_set_choice():
    router = CompletionTimeRouter(learned_scorer=_FixedLearnedScorer(99))
    with pytest.raises(RuntimeError, match="outside the feasible set"):
        router._choose(_Sim(), 0, [0, 1], 0, 1.0, storage_size=1.0)


def test_learned_router_cannot_enable_training_only_f7_candidate():
    with pytest.raises(ValueError, match="training-only"):
        CompletionTimeRouter(include_f7_candidate=True,
                             learned_scorer=_FixedLearnedScorer(0))


def test_forced_counterfactual_uses_exact_state_not_reference_tiebreak(monkeypatch):
    import dfps.projected_router as projected

    class _Hash:
        @staticmethod
        def hexdigest():
            return "same-event-prefix"

    sim = SimpleNamespace(now=12.0, _hash=_Hash(), N=2,
                          esc=np.asarray([10.0, 10.0]),
                          storage_used=np.asarray([0.0, 0.0]))
    monkeypatch.setattr(projected, "feasible_destinations",
                        lambda *_args, **_kwargs: [0, 1])
    monkeypatch.setattr(projected, "Sol", lambda _sim: object())

    router = CompletionTimeRouter(
        forced_decision={"kind": "root", "request": 5, "task": 0,
                         "time_s": 12.0,
                         "event_prefix_sha256": "same-event-prefix",
                         "candidate_nodes": [0, 1],
                         "completion_node": 1},
        forced_node=1)

    def score(_sim, _function, node, _source, _transfer_size, _sol):
        # The reference score's tie-break has moved from node 1 to node 0,
        # while the exact decision time, event prefix and feasible set match.
        return (float(node), {"node": node, "projected_wait_s": 0.0,
                              "transfer_s": 0.0, "input_ready_s": 12.0})

    router._score = score
    chosen, _ = router._choose(
        sim, 0, [0, 1], 0, 0.0, storage_size=1.0,
        decision_kind="root", request_id=5, task_id=0)

    assert chosen == 1
    assert router.forced_applied == 1
    assert router.stats()["forced_reference_choice"] == {
        "expected_node": 1, "observed_node": 0, "mismatch": True}


def test_graph_set_completion_scorer_loads_frozen_checkpoint_and_ranks(tmp_path):
    import torch
    from dfps.graph_set_router import GraphSetRouteRanker
    from dfps.projected_router import (
        FROZEN_CANDIDATE_FEATURES, FROZEN_FUNCTION_FEATURES,
        FROZEN_INFERENCE_RULE, GraphSetCompletionScorer,
    )

    checkpoint = tmp_path / "model.pt"
    model = GraphSetRouteRanker(width=16)
    torch.save(model.state_dict(), checkpoint)
    metadata_path = tmp_path / "checkpoint.json"
    metadata = {
        "training_only": True,
        "evaluation_manifest_opened": False,
        "checkpoint_sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
        "architecture": {"class": "GraphSetRouteRanker", "width": 16,
                          "outputs": ["log_mean_ratio", "log_p99_ratio", "joint_win_logit"]},
        "inference_rule": FROZEN_INFERENCE_RULE,
        "candidate_feature_order": FROZEN_CANDIDATE_FEATURES,
        "function_feature_order": FROZEN_FUNCTION_FEATURES,
        "normalization": {"function_mean": [0.] * 5,
                          "function_std": [1.] * 5,
                          "candidate_mean": [0.] * 8,
                          "candidate_std": [1.] * 8},
    }
    metadata_path.write_text(json.dumps(metadata))
    scenario = SimpleNamespace(
        functions=[SimpleNamespace(exec_time=0.5, cold_start=0.25),
                   SimpleNamespace(exec_time=1.0, cold_start=0.3)],
        workflows=[SimpleNamespace(ss={(0, 1): 0.5}, ft=[0, 1])],
        fw=np.asarray([1.0, 1.0]),
    )
    scorer = GraphSetCompletionScorer(scenario, checkpoint, metadata_path)
    candidates = [
        {"node": node, "queue_now": 0, "inflight_before_input_ready": 0,
         "projected_wait_s": 0.0, "transfer_s": 0.001 * node,
         "input_ready_s": 0.001 * node, "projected_finish_s": 1.0 + node,
         "service_finish_if_queued_now_s": 1.0}
        for node in (0, 1)
    ]
    assert scorer.rank(0, candidates, 0.0, 2) in {0, 1}
    assert scorer.stats()["calls"] == 1
    assert scorer.stats()["checkpoint_sha256"] == metadata["checkpoint_sha256"]


def test_graph_set_completion_scorer_rejects_unregistered_rule(tmp_path):
    import torch
    from dfps.graph_set_router import GraphSetRouteRanker
    from dfps.projected_router import (
        FROZEN_CANDIDATE_FEATURES, FROZEN_FUNCTION_FEATURES,
        FROZEN_INFERENCE_RULE, GraphSetCompletionScorer,
    )

    checkpoint = tmp_path / "model.pt"
    torch.save(GraphSetRouteRanker(width=16).state_dict(), checkpoint)
    metadata = {
        "training_only": True, "evaluation_manifest_opened": False,
        "checkpoint_sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
        "architecture": {"class": "GraphSetRouteRanker", "width": 16,
                          "outputs": ["log_mean_ratio", "log_p99_ratio", "joint_win_logit"]},
        "inference_rule": FROZEN_INFERENCE_RULE + " with F7 fallback",
        "candidate_feature_order": FROZEN_CANDIDATE_FEATURES,
        "function_feature_order": FROZEN_FUNCTION_FEATURES,
        "normalization": {"function_mean": [0.] * 5, "function_std": [1.] * 5,
                          "candidate_mean": [0.] * 8, "candidate_std": [1.] * 8},
    }
    metadata_path = tmp_path / "checkpoint.json"
    metadata_path.write_text(json.dumps(metadata))
    scenario = SimpleNamespace(functions=[], workflows=[], fw=np.asarray([]))
    with pytest.raises(RuntimeError, match="inference rule"):
        GraphSetCompletionScorer(scenario, checkpoint, metadata_path)
