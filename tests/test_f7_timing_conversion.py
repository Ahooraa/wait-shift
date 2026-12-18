from collections import deque
from types import SimpleNamespace
import time

import numpy as np
import pytest

from testbed.diag import f7_timing_conversion_study as study


def test_minimum_lifetime_boundary_changes_action():
    assert study.choose_action(0.2, 29.999)[0] == "keep"
    assert study.choose_action(0.2, 30.0)[0] == "convert"
    assert study.choose_action(0.2, 30.001)[0] == "convert"


def test_projected_benefit_margin_boundary():
    assert study.choose_action(0.0499, 60.0)[0] == "keep"
    assert study.choose_action(0.05, 60.0)[0] == "convert"
    assert study.choose_action(0.0501, 60.0)[0] == "convert"


def test_short_lifetime_reduces_value_and_never_uses_negative_time():
    action, value = study.choose_action(0.2, 15.0)
    assert action == "keep"
    assert value == pytest.approx(0.05)
    action, value = study.choose_action(2.0, -1.0)
    assert action == "keep"
    assert value == 0.0


def test_recent_ready_demand_excludes_future_events():
    sim = SimpleNamespace(now=60.0, _timing_ready_history=[
        {"time_s": -0.001, "node": 0, "function": 1},
        {"time_s": 30.0, "node": 0, "function": 1},
        {"time_s": 60.0, "node": 0, "function": 1},
        {"time_s": 60.0001, "node": 0, "function": 1},
        {"time_s": 55.0, "node": 1, "function": 1},
    ])
    assert study.recent_task_counts(sim, 0, 1) == 2


def test_rate_shrink_uses_only_past_count_and_fixed_prior():
    assert study.shrunk_next_interval_count(0, 0.0) == 0.0
    assert study.shrunk_next_interval_count(9, 0.0) == pytest.approx(6.0)
    assert study.shrunk_next_interval_count(0, 0.1) == pytest.approx(2.0)


def _candidate_sim():
    return SimpleNamespace(
        now=100.0,
        N=1,
        exec_time=np.array([1.0, 1.0]),
        lam=np.zeros((2, 1)),
        cold_start=np.array([0.2, 0.2]),
        _timing_ready_history=[],
        cnt=np.array([[2], [2]]),
        queue=[[deque([object()]), deque()]],
        sc=SimpleNamespace(ecc=np.array([4.0]), fw=np.array([1.0, 1.0])),
    )


def _candidate(**updates):
    value = {
        "donor_function": 1,
        "target_replicas_before": 2,
        "donor_replicas_before": 2,
        "target_work_s": 12.0,
        "donor_work_s": 4.0,
        "target_unstarted_tasks": 4,
        "target_join_work_s": 2.0,
        "donor_unstarted_tasks": 0,
        "donor_join_work_s": 0.0,
    }
    value.update(updates)
    return value


def test_candidate_score_accounts_for_cold_start_and_timing():
    sim = _candidate_sim()
    score = study.candidate_utility(sim, 0, 0, _candidate(), 60.0)
    assert score["cold_start_s"] == pytest.approx(0.2)
    assert score["predicted_gain_s"] > 0
    assert score["time_adjusted_value_s"] == pytest.approx(score["predicted_gain_s"])
    assert score["action_if_alone"] == "convert"
    late = study.candidate_utility(sim, 0, 0, _candidate(), 10.0)
    assert late["action_if_alone"] == "keep"
    assert late["time_adjusted_value_s"] < score["time_adjusted_value_s"]


def test_candidate_feasibility_rejects_last_donor_or_capacity_overflow():
    sim = _candidate_sim()
    with pytest.raises(RuntimeError, match="replica coverage"):
        study.candidate_utility(sim, 0, 0, _candidate(donor_replicas_before=1), 60.0)

    sim.sc = SimpleNamespace(ecc=np.array([3.5]), fw=np.array([1.0, 1.0]))
    with pytest.raises(RuntimeError, match="weighted node capacity"):
        study.candidate_utility(sim, 0, 0, _candidate(), 60.0)


def test_candidate_feasibility_rejects_donor_queue():
    sim = _candidate_sim()
    sim.queue[0][1].append(object())
    with pytest.raises(RuntimeError, match="donor queue"):
        study.candidate_utility(sim, 0, 0, _candidate(), 60.0)


def test_transfer_only_accounting_skips_capacity_scan_and_restores_methods():
    from dfps.sim import Sim

    res_step, transfer_tracker = Sim._res_step, Sim._track_transfer
    with study._transfer_only_accounting():
        assert Sim._res_step is not res_step
        assert Sim._track_transfer is transfer_tracker
        assert Sim._res_step(SimpleNamespace(), 1.0) is None
    assert Sim._res_step is res_step


def test_recorder_exposes_the_inherited_selected_mapping():
    recorder = study.TimingRecorder()
    assert recorder.selected is recorder.samples


def test_summary_keeps_host_transfer_counters_only():
    value = {"result": {"resources": {"same_host_mb": 7.0, "cross_host_mb": 11.0,
                                       "provisioned_container_s": 1234.0}}}
    study._keep_host_transfer_totals_only(value)
    assert value["result"]["resources"]["same_host_mb"] == 7.0
    assert value["result"]["resources"]["cross_host_mb"] == 11.0
    assert "provisioned_container_s" not in value["result"]["resources"]


def test_nonfinite_relayout_diagnostics_are_serialized_as_null():
    value = study.donor.safe({"switch_log": {"keep": float("nan"), "t": 12.0}})
    assert value == {"switch_log": {"keep": None, "t": 12.0}}


def test_completed_replay_branch_is_checkpointed_and_reused(tmp_path):
    calls = []
    path = tmp_path / "keep.json.gz"
    expected = {"complete": True, "request_ids": [1, 2]}

    first = study._run_or_load_branch(path, lambda: calls.append("run") or expected)
    second = study._run_or_load_branch(path, lambda: calls.append("rerun") or {})

    assert first == expected
    assert second == expected
    assert calls == ["run"]


def test_status_heartbeat_refreshes_while_branch_is_running(tmp_path):
    details = {"current": "paired-action-replays", "active_branch": "keep"}
    with study._status_heartbeat(tmp_path, 2391, details, interval_s=0.01):
        time.sleep(0.04)

    status = study.json.loads((tmp_path / "status.json").read_text())
    assert status["state"] == "running"
    assert status["seed"] == 2391
    assert status["active_branch"] == "keep"
    assert status["heartbeat_epoch_s"] > 0


def test_workflow_waits_accepts_model_scenario_and_mapping():
    value = {
        "task_moves": [],
        "task_trace": [
            [12, None, 0, None, None, 2.0, 5.0],
            [12, None, 1, None, None, 3.0, 8.0],
        ],
    }
    model_scenario = SimpleNamespace(workflows=[SimpleNamespace(ft=[1, 0])])
    mapping_scenario = {"workflows": [{"ft": [1, 0]}]}
    assert study._workflow_waits(value, model_scenario, 1) == [3.0]
    assert study._workflow_waits(value, mapping_scenario, 0) == [5.0]
