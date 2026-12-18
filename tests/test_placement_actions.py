from types import SimpleNamespace

import numpy as np

from dfps.model import Function, Scenario, Workflow
from dfps.network import Network
from dfps.placement_actions import (ActionOnDemandSim, PlacementAction,
                                    ProjectedCompletionActionPolicy,
                                    QueueTransferActionPolicy)


def one_function_scenario(arrivals, *, capacity=(1, 1), fw=(1.0,), functions=None,
                          initial=None):
    functions = functions or [Function(i, 0.05, 0.03) for i in range(len(fw))]
    wf = Workflow.from_edges(0, 1, [], [0], {}, 0.001)
    sc = Scenario(functions, [wf], Network(2, [(0, 1)], bw=120.0),
                  np.asarray(capacity, dtype=int), np.full(2, 100.0), list(arrivals),
                  {"network_model": "HOP-1"}, np.asarray(fw, dtype=float))
    return sc, initial


class ScriptedPolicy:
    mode = "ready"
    name = "scripted-actions-test"

    def __init__(self, choose):
        self.choose = choose
        self.actions = []

    def attach(self, sim):
        self.sim = sim

    def choose_action(self, sim, r, t):
        action = self.choose(sim, r, t)
        self.actions.append(action.kind)
        return action

    def on_task_done(self, sim, run):
        return None

    def stats(self):
        from collections import Counter
        return {"actions": dict(Counter(self.actions)), "decisions": len(self.actions)}


def test_heuristic_create_action_completes_and_releases_reservation():
    sc, _ = one_function_scenario([(0.1, 0, 0), (0.2, 0, 0)])
    policy = QueueTransferActionPolicy()
    sim = ActionOnDemandSim(sc, policy, seed=7, duration=3.0, warmup=0.0,
                            exec_sampler=lambda f, rng: 0.05)
    sim.check_invariants()
    result = sim.run()
    sim.check_invariants()
    assert result["n_completed"] == 2
    assert result["action_pins_at_end"] == 0
    assert policy.action_counts["create_free"] >= 1


def test_queue_action_waits_for_its_selected_busy_replica():
    sc, _ = one_function_scenario([(0.1, 0, 0), (0.11, 0, 0)], capacity=(1, 1))

    def choose(sim, r, t):
        if sim.inst[0][0]:
            return PlacementAction("queue_existing", 0, id(sim.inst[0][0][0]))
        return PlacementAction("create_free", 0)

    policy = ScriptedPolicy(choose)
    sim = ActionOnDemandSim(sc, policy, seed=8, duration=3.0, warmup=0.0,
                            exec_sampler=lambda f, rng: 0.2)
    result = sim.run()
    sim.check_invariants()
    assert result["n_completed"] == 2
    assert result["action_pins_at_end"] == 0
    assert policy.actions == ["create_free", "queue_existing"]


def test_shared_replica_reservations_start_in_decision_order():
    sc, _ = one_function_scenario([(0.1, 0, 0), (0.11, 0, 0), (0.12, 0, 0)], capacity=(1, 1))

    def choose(sim, r, t):
        if sim.inst[0][0]:
            return PlacementAction("queue_existing", 0, id(sim.inst[0][0][0]))
        return PlacementAction("create_free", 0)

    policy = ScriptedPolicy(choose)
    sim = ActionOnDemandSim(sc, policy, seed=81, duration=3.0, warmup=0.0,
                            exec_sampler=lambda f, rng: 0.2)
    result = sim.run()
    sim.check_invariants()
    assert result["n_completed"] == 3
    assert result["action_pins_at_end"] == 0
    assert policy.actions == ["create_free", "queue_existing", "queue_existing"]


def test_recycle_action_removes_only_selected_idle_victim():
    functions = [Function(0, 0.05, 0.03), Function(1, 0.05, 0.03)]
    sc, _ = one_function_scenario([(0.1, 0, 0)], capacity=(1, 1), fw=(1.0, 1.0),
                                  functions=functions, initial=np.array([[0, 1], [0, 0]]))

    def choose(sim, r, t):
        victim = next(i for i in sim.inst[0][1] if i.state == 0 and i.run is None)
        return PlacementAction("recycle_idle", 0, None, (id(victim),))

    policy = ScriptedPolicy(choose)
    sim = ActionOnDemandSim(sc, policy, seed=9, duration=3.0, warmup=0.0,
                            X0=np.array([[0, 1], [0, 0]]),
                            exec_sampler=lambda f, rng: 0.05)
    result = sim.run()
    sim.check_invariants()
    assert result["n_completed"] == 1
    assert result["n_recycled"] == 1
    assert result["cold_starts_total"] == 1
    assert sim.cnt[1, 0] == 0 and sim.cnt[0, 0] == 1


def test_no_capacity_returns_explicit_wait_and_reports_unfinished():
    sc, _ = one_function_scenario([(0.1, 0, 0)], capacity=(1, 1), fw=(2.0,))
    policy = QueueTransferActionPolicy()
    sim = ActionOnDemandSim(sc, policy, seed=10, duration=1.0, warmup=0.0,
                            exec_sampler=lambda f, rng: 0.05)
    result = sim.run()
    assert result["n_completed"] == 0
    assert result["n_unfinished"] == 1
    assert policy.action_counts["wait"] > 0


def test_equal_service_time_replica_tie_uses_stable_container_order():
    first = SimpleNamespace(state=0, run=None, busy_until=2.0, warm_at=0.0)
    second = SimpleNamespace(state=0, run=None, busy_until=2.0, warm_at=0.0)
    sim = SimpleNamespace(inst=[[ [first, second] ]], _action_pins={}, now=1.0)

    assert QueueTransferActionPolicy._target_instance(sim, 0, 0) is first


def test_decision_observer_does_not_change_action_trajectory():
    sc, _ = one_function_scenario([(0.1, 0, 0), (0.11, 0, 0), (0.3, 0, 0)])

    def run(observer=None):
        policy = QueueTransferActionPolicy(decision_observer=observer)
        sim = ActionOnDemandSim(sc, policy, seed=812, duration=3.0, warmup=0.0,
                                exec_sampler=lambda f, rng: 0.05)
        return sim.run(), policy

    plain, plain_policy = run()
    observed_rows = []
    observed, observed_policy = run(lambda sim, req, task, row: observed_rows.append(row))
    assert observed["event_hash"] == plain["event_hash"]
    assert observed["n_completed"] == plain["n_completed"]
    assert observed["avg_makespan"] == plain["avg_makespan"]
    assert observed_policy.action_counts == plain_policy.action_counts
    assert observed_rows
    assert all(row["candidates"] and row["selected"]["kind"] != "wait" for row in observed_rows)


def test_projected_score_places_task_after_transfer_and_existing_service():
    policy = ProjectedCompletionActionPolicy()
    sim = SimpleNamespace(now=10.0, exec_time=np.array([0.5]),
                          live_availability=lambda f, k: [(0.0, 0)])
    score, service, queue_wait, projected = policy._existing_score(
        sim, 0, 0, transfer=0.2, ahead=0, sol=None)
    assert score == 0.7
    assert service == 0.7
    assert queue_wait == 0.0
    assert projected == 0.0


def test_projected_score_inserts_past_only_expected_arrivals_during_transfer():
    policy = ProjectedCompletionActionPolicy(history_window_s=60.0)
    policy._placed_at[(0, 0)].extend([10.0] * 120)
    sim = SimpleNamespace(now=70.0, exec_time=np.array([0.5]),
                          live_availability=lambda f, k: [(0.0, 0)])
    score, _, wait, projected = policy._existing_score(
        sim, 0, 0, transfer=1.0, ahead=0, sol=None)
    assert projected == 2.0
    assert score == 1.75
    assert wait == 0.25


def test_projected_policy_repeats_with_observed_candidate_scores():
    sc, _ = one_function_scenario([(0.1, 0, 0), (0.11, 0, 0), (0.3, 0, 0)])

    def run():
        rows = []
        policy = ProjectedCompletionActionPolicy(
            decision_observer=lambda sim, req, task, row: rows.append(row))
        sim = ActionOnDemandSim(sc, policy, seed=917, duration=3.0, warmup=0.0,
                                exec_sampler=lambda f, rng: 0.05)
        result = sim.run()
        sim.check_invariants()
        return result, rows

    first, rows1 = run()
    second, rows2 = run()
    assert first["event_hash"] == second["event_hash"]
    assert first["avg_makespan"] == second["avg_makespan"]
    assert first["n_completed"] == second["n_completed"] == 3
    assert rows1 == rows2
    assert rows1 and all(row["selected"]["kind"] != "wait" for row in rows1)
    assert all("predicted_queue_wait_s" in row["candidates"][0] for row in rows1)
