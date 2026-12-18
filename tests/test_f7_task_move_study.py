from __future__ import annotations

from types import SimpleNamespace

import pytest

from testbed.diag import f7_task_move_study as study


def _request(rid, function=2, destination=1):
    wf = SimpleNamespace(ft=[function], children={0: []}, ss={})
    return SimpleNamespace(id=rid, wf=wf, plan=[destination])


def test_incoming_count_uses_only_visible_scheduled_work_and_deduplicates():
    req1 = _request(11)
    req2 = _request(12)
    run = SimpleNamespace(req=req2, task=0, f=2, node=1)
    sim = SimpleNamespace(now=10.0, events=[
        (11.0, 0, "state", req1, 0, None),
        (11.0, 1, "state", req1, 0, None),
        (12.0, 2, "enqueue", run, 1, None),
        (12.1, 3, "state", _request(13), 0, None),
        (11.0, 4, "state", _request(14, function=3), 0, None),
    ])

    indexed = study._incoming_index(sim)
    assert study.incoming_count_indexed(indexed, 2, 1, 10.0, 12.0) == 2
    assert study._incoming_count_slow_reference(sim, 2, 1, 12.0) == 2


def test_native_parity_accepts_equal_run_and_rejects_event_hash_change():
    value = {
        "scenario": {key: key for key in (
            "arrivals_hash", "initial_layout_hash", "trace_row", "trace_offset_min",
            "network_model", "capacity_model")},
        "metrics": {key: key for key in study.METRIC_KEYS},
        "service_draw_hash": "same", "completed_request_ids": [1, 2],
    }
    study.check_native_parity(value, value)
    changed = {**value, "metrics": {**value["metrics"], "event_hash": "different"}}
    with pytest.raises(RuntimeError, match="event hash"):
        study.check_native_parity(value, changed)


def test_f7_routes_are_indexed_from_the_exact_solution_by_task_id():
    class Run:
        pass
    run = Run()
    run.req, run.task, run.node = SimpleNamespace(id=31), 4, 9
    solution = SimpleNamespace(rnode={run: 1})
    assert study._solution_route_map(solution) == {(31, 4): 1}


def test_forced_move_overrides_the_returned_f7_solution_only():
    class Run:
        pass
    run = Run()
    run.req, run.task, run.f, run.node = SimpleNamespace(id=7), 0, 2, 0
    run.sizes, run.total = [1.5, 0.5], 2.0
    sim = SimpleNamespace(queue=[[[], [], [run]], [[], [], []]])
    solution = SimpleNamespace(
        cnt=study.np.array([[0, 0], [0, 0], [1, 1]]),
        free=study.np.array([0.0, 4.0]), rnode={run: 1},
        node_of=lambda r: 1 if r in solution.rnode else r.node,
    )
    state = {
        "node": 0, "function": 2, "request_id": 7, "task": 0,
        "move_options": {"best_by_host": {"cross-host": {
            "node": 1, "input_transfer_s": 0.25,
        }}},
    }
    log = []

    study._apply_solution_action(sim, solution, state, "move-cross-host", log)

    assert sim.queue[0][2] == [run]
    assert run.node == 0
    assert solution.rnode[run] == 1
    assert "transfer_mb_observed" not in log[0]
    assert log[0]["transfer_delay_s"] == 0.25
    assert log[0]["intervention_point"] == "F7 Sol.rnode before Sim.apply_solution"


def test_forced_move_fails_if_selected_task_is_not_queued():
    sim = SimpleNamespace(queue=[[[], [], []]])
    state = {"node": 0, "function": 2, "request_id": 7, "task": 0}
    with pytest.raises(RuntimeError, match="no longer queued"):
        study._apply_solution_action(sim, SimpleNamespace(), state, "move-same-host", [])


def test_conversion_applies_one_named_donor_and_keeps_task_local():
    class Run:
        pass
    run = Run()
    run.req, run.task, run.f, run.node = SimpleNamespace(id=17), 0, 2, 0
    idle = SimpleNamespace(token=5, state=study.IDLE, run=None, swap_to=None)
    sim = SimpleNamespace(
        queue=[[[], [], [run]]], cnt=study.np.array([[1], [2], [1]]),
        sc=SimpleNamespace(fw=study.np.ones(3), ecc=study.np.array([4.0])),
        inst=[[[], [idle], []]], cold_start=study.np.array([0.2, 0.2, 0.227]),
        _fst_cache={},
    )
    def swap_instance(node, donor_f, recipient):
        sim.cnt[donor_f, node] -= 1
        sim.cnt[recipient, node] += 1
    sim.swap_instance = swap_instance
    sim.check_invariants = lambda: None
    solution = SimpleNamespace(
        cnt=study.np.array([[1], [2], [1]]), free=study.np.array([0.0]), rnode={run: 1},
        node_of=lambda r: 1 if r in solution.rnode else r.node,
    )
    state = {"node": 0, "function": 2, "request_id": 17, "task": 0,
             "local_donor": {"function": 1, "instance_token": 5}}

    log = []
    study._apply_solution_action(sim, solution, state, "convert", log)

    assert sim.cnt[:, 0].tolist() == [1, 1, 2]
    assert solution.cnt[:, 0].tolist() == [1, 1, 2]
    assert run not in solution.rnode
    assert sim.queue[0][2] == [run]
    assert log[0]["n_forced_conversions"] == 1


def test_capture_sample_strata_split_window_and_queue_size():
    req = SimpleNamespace(id=9, wf=SimpleNamespace(n=1, children={0: []}, ss={}), plan=[0])
    run = SimpleNamespace(req=req, task=0, f=0, node=0, sizes=[0.1], total=0.1)
    sim = SimpleNamespace(
        now=60.0, queue=[[[run]]], cnt=study.np.array([[1]]), storage_used=[0.1],
        esc=[1.0], adjuster=SimpleNamespace(next_sa=64.0, next_dec=120.0),
        _hash=SimpleNamespace(hexdigest=lambda: "prefix"),
        net=SimpleNamespace(hosts=study.np.array([0])),
    )
    move = {"alternatives": [], "best_by_host": {}, "stay": {"node": 0},
            "policy_move": None, "policy_action": "stay"}
    state = study._decision_state(sim, 0, run, move, None)
    assert state["stratum"] == "early:ordinary"
    assert state["eligible_action"] is False


def test_move_destination_score_returns_none_without_replica():
    sim = SimpleNamespace(cnt=study.np.array([[1, 0]]), esc=[10.0, 10.0],
                          storage_used=[0.0, 0.0])
    run = SimpleNamespace(node=0, f=0, total=1.0, sizes=[1.0])
    assert study._destination_score(sim, run, 1) is None
