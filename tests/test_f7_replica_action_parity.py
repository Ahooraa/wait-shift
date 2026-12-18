import pytest

from testbed.diag.f7_replica_action_study import arrivals_by_id, compare_parity, planned_node_values


def result(request_log):
    return {
        "scenario": {"arrival_hash": "same"},
        "service_draw_hash": "same-draws",
        "metrics": {
            "event_hash": "same-events",
            "n_arrived": 2,
            "n_completed": 2,
            "n_unfinished": 0,
            "avg_makespan": 1.5,
            "p50_makespan": 1.5,
            "p99_makespan": 2.0,
        },
        "request_log": request_log,
    }


def test_planned_node_values_reads_mapping_values_in_task_order():
    plan = {task: (task * 7) % 10 for task in range(16)}
    nodes = planned_node_values(plan, 16)
    assert nodes == [(task * 7) % 10 for task in range(16)]
    assert max(nodes) < 10


def test_parity_ignores_completion_callback_order():
    reference = result([[11, 1.0, 1.0, True], [12, 1.5, 2.0, False]])
    candidate = result([[12, 1.5, 2.0, False], [11, 1.0, 1.0, True]])
    compare_parity(reference, candidate)


def test_parity_detects_per_request_outcome_change():
    reference = result([[11, 1.0, 1.0, True], [12, 1.5, 2.0, False]])
    candidate = result([[11, 1.0, 1.1, True], [12, 1.5, 1.9, False]])
    with pytest.raises(RuntimeError, match="per-request outcomes"):
        compare_parity(reference, candidate)


def test_parity_rejects_duplicate_request_ids():
    reference = result([[11, 1.0, 1.0, True], [11, 1.0, 1.0, True]])
    with pytest.raises(RuntimeError, match="duplicate request IDs"):
        compare_parity(reference, result([[11, 1.0, 1.0, True]]))


def test_arrival_parity_ignores_completion_order():
    reference = [[11, 1.0, 1.0, True], [12, 1.5, 2.0, False]]
    alternative = [[12, 1.5, 2.1, False], [11, 1.0, 0.9, True]]
    assert arrivals_by_id(reference) == arrivals_by_id(alternative)


def test_arrival_parity_detects_changed_arrival_time():
    reference = [[11, 1.0, 1.0, True]]
    alternative = [[11, 1.001, 1.0, True]]
    assert arrivals_by_id(reference) != arrivals_by_id(alternative)


def test_arrival_parity_rejects_duplicate_request_ids():
    with pytest.raises(RuntimeError, match="duplicate request IDs"):
        arrivals_by_id([[11, 1.0, 1.0, True], [11, 1.0, 1.1, True]])
