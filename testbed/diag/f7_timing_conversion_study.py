"""Frozen, timing-aware F7 local-conversion study and matched state replays."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
import gzip
import hashlib
import json
import math
from pathlib import Path
import platform
import signal
import sys
import threading
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed.diag import conversion_capture_policy, conversion_recorder, conversion_replay_checks
from testbed.diag import f7_conversion_replication as study
from testbed.diag import f7_donor_swap as donor
from testbed.diag import f7_node_join_bottleneck_v1 as gate
from testbed.diag import f7_node_join_capacity as node_join

_NATIVE_CAPTURE_INSTALL = conversion_capture_policy.install_capture_policy
from dfps.sim import Sim as _Sim

OUT = ROOT / "results/host-network/f7-timing-aware-conversion-v1"
RESERVATION = OUT / "trace-reservation.json"
RESERVATION_AUDIT = OUT / "reservation-audit.json"
PROTOCOL = ROOT / "knowledge/synthesis/f7-timing-aware-conversion.md"
FREEZE = OUT / "implementation-freeze.json"
FREEZE_AMENDMENT = OUT / "implementation-freeze-amendment-1.json"
APP = "660.map-reduce"
MIN_USEFUL_LIFETIME_S = 30.0
MIN_PROJECTED_BENEFIT_S = 0.05
INTERVAL_S = 60.0
RECENT_WINDOW_S = 60.0
PRIOR_EXPOSURE_S = 30.0
MATERIAL_P99_REL = 0.01
REPLACEMENT_WINDOW_S = 15.0
MAX_RUN_S = 45 * 60
EPS = 1e-9

SOURCE_FILES = (
    "dfps/controllers.py", "dfps/dispatchers.py", "dfps/matching.py", "dfps/model.py",
    "dfps/network.py", "dfps/o3s.py", "dfps/queueing.py", "dfps/sim.py", "dfps/solution.py",
    "testbed/controller_check.py", "testbed/frozen_live.py", "testbed/sebs_scenario.py",
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "data/traces_cache/F1_dev_top200_devsel.npy", "testbed/diag/f7_donor_swap.py",
    "testbed/diag/f7_workflow_donor.py", "testbed/diag/f7_node_join_capacity.py",
    "testbed/diag/f7_node_join_bottleneck_v1.py", "testbed/diag/conversion_capture_policy.py",
    "testbed/diag/conversion_recorder.py", "testbed/diag/conversion_replay_checks.py",
    "testbed/diag/f7_conversion_replication.py", "testbed/diag/reserve_f7_timing_conversion.py",
    "testbed/diag/f7_timing_conversion_study.py", "tests/test_f7_timing_conversion.py",
    "knowledge/synthesis/f7-timing-aware-conversion.md",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def reservation():
    data = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if data.get("study") != "f7-timing-aware-conversion-v1" or not data.get("metadata_only"):
        raise RuntimeError("invalid metadata-only trace reservation")
    return data


def freeze():
    if FREEZE.exists() or any((OUT / "stage1").rglob("*.json*")):
        raise RuntimeError("refusing to overwrite an existing freeze or outcome")
    data = reservation()
    audit = json.loads(RESERVATION_AUDIT.read_text(encoding="utf-8"))
    if not audit.get("trace_windows_verified") or audit.get("outcomes_read"):
        raise RuntimeError("metadata reservation audit is missing or not metadata-only")
    if len(data.get("training", [])) != 4 or len(data.get("conditional_sequence_reserve", [])) != 4:
        raise RuntimeError("reservation must contain four primary and four conditional traces")
    frozen = {
        "study": "f7-timing-aware-conversion-v1",
        "protocol_sha256": sha(PROTOCOL),
        "reservation_sha256": sha(RESERVATION),
        "reservation_audit_sha256": sha(RESERVATION_AUDIT),
        "source_sha256": {name: sha(ROOT / name) for name in SOURCE_FILES},
        "python": platform.python_version(), "numpy": np.__version__,
        "created_before_outcome_runs": True,
        "formal_evaluation_opened": False,
    }
    atomic_json(FREEZE, frozen)
    print(json.dumps({"frozen": str(FREEZE), "source_files": len(SOURCE_FILES)}, indent=2), flush=True)


def amend_freeze_for_measurement_repair():
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
    if FREEZE_AMENDMENT.exists():
        raise RuntimeError("a measurement-repair amendment already exists")
    if (frozen.get("protocol_sha256") != sha(PROTOCOL)
            or frozen.get("reservation_sha256") != sha(RESERVATION)
            or frozen.get("reservation_audit_sha256") != sha(RESERVATION_AUDIT)):
        raise RuntimeError("protocol or metadata reservation changed; refusing a source-only amendment")
    allowed = {"testbed/diag/f7_timing_conversion_study.py", "tests/test_f7_timing_conversion.py"}
    changed = {name: sha(ROOT / name) for name, expected in frozen["source_sha256"].items()
               if sha(ROOT / name) != expected}
    if not changed or not set(changed).issubset(allowed):
        raise RuntimeError(f"unexpected frozen-source changes: {sorted(changed)}")
    amendment = {
        "study": frozen["study"], "parent_freeze_sha256": sha(FREEZE),
        "protocol_sha256": frozen["protocol_sha256"],
        "reservation_sha256": frozen["reservation_sha256"],
        "reservation_audit_sha256": frozen["reservation_audit_sha256"],
        "updated_source_sha256": changed,
        "created_after_partial_training_outcome": True,
        "repair_reason": "summary code indexed the simulator Scenario dataclass as a mapping after a pair passed replay checks and was saved",
        "repair_scope": "support both Scenario objects and mappings when reading workflow function IDs; resume only from saved, parity-checked complete branches",
        "protocol_sampling_rule_thresholds_and_policy_unchanged": True,
        "formal_evaluation_opened": False,
    }
    atomic_json(FREEZE_AMENDMENT, amendment)
    print(json.dumps({"amendment": str(FREEZE_AMENDMENT), "changed_sources": sorted(changed)}, indent=2), flush=True)


def verify():
    frozen = json.loads(FREEZE.read_text(encoding="utf-8"))
    if not frozen.get("created_before_outcome_runs"):
        raise RuntimeError("freeze was not created before outcomes")
    if (frozen.get("protocol_sha256") != sha(PROTOCOL)
            or frozen.get("reservation_sha256") != sha(RESERVATION)
            or frozen.get("reservation_audit_sha256") != sha(RESERVATION_AUDIT)):
        raise RuntimeError("protocol or reservation changed after freeze")
    expected_sources = dict(frozen["source_sha256"])
    if FREEZE_AMENDMENT.exists():
        amendment = json.loads(FREEZE_AMENDMENT.read_text(encoding="utf-8"))
        if (amendment.get("parent_freeze_sha256") != sha(FREEZE)
                or amendment.get("protocol_sha256") != frozen["protocol_sha256"]
                or amendment.get("reservation_sha256") != frozen["reservation_sha256"]
                or amendment.get("reservation_audit_sha256") != frozen["reservation_audit_sha256"]
                or not amendment.get("protocol_sampling_rule_thresholds_and_policy_unchanged")):
            raise RuntimeError("measurement-repair amendment does not match the original freeze")
        changed = amendment.get("updated_source_sha256", {})
        allowed = {"testbed/diag/f7_timing_conversion_study.py", "tests/test_f7_timing_conversion.py"}
        if not changed or not set(changed).issubset(allowed):
            raise RuntimeError("measurement-repair amendment has an unexpected source scope")
        expected_sources.update(changed)
    for name, expected in expected_sources.items():
        if sha(ROOT / name) != expected:
            raise RuntimeError(f"frozen source changed: {name}")
    return frozen


def choose_action(gain_s: float, seconds_to_nominal: float, *, min_lifetime=MIN_USEFUL_LIFETIME_S,
                  min_benefit=MIN_PROJECTED_BENEFIT_S):
    """Return (action, time-adjusted value); inputs are decision-time estimates only."""
    remaining = max(0.0, float(seconds_to_nominal))
    useful = remaining >= float(min_lifetime)
    value = float(gain_s) * min(1.0, remaining / INTERVAL_S)
    return ("convert" if useful and value >= float(min_benefit) else "keep"), value


def recent_task_counts(sim, node: int, function: int):
    """Count distinct ready-task arrivals at this cell in the past-only window."""
    now = float(sim.now)
    return sum(
        1 for event in getattr(sim, "_timing_ready_history", ())
        if int(event["node"]) == int(node)
        and int(event["function"]) == int(function)
        and now - RECENT_WINDOW_S <= float(event["time_s"]) <= now
    )


def projected_function_work(sim, item, prefix: str, node: int, function: int):
    """Replace the scenario-rate term by a shrunk past-only planned-arrival rate."""
    f, k = int(function), int(node)
    work = float(item[f"{prefix}_work_s"])
    mu = float(sim.exec_time[f])
    lam = max(0.0, float(np.asarray(sim.lam, dtype=float)[f, k]))
    # The frozen candidate generator already supplies local queues, busy residuals,
    # and unfinished assigned/upstream work. Replace only its 60 s forecast term.
    work_without_rate = work - INTERVAL_S * lam * mu
    recent = recent_task_counts(sim, k, f)
    forecast_next_interval = shrunk_next_interval_count(recent, lam)
    return max(0.0, work_without_rate + forecast_next_interval * mu), {
        "recent_planned_tasks_60s": int(recent),
        "configured_prior_rate_tasks_s": float(lam),
        "prior_exposure_s": PRIOR_EXPOSURE_S,
        "forecast_tasks_next_60s": float(forecast_next_interval),
        "work_s": float(max(0.0, work_without_rate + forecast_next_interval * mu)),
    }


def shrunk_next_interval_count(recent_count: int, prior_rate_tasks_s: float,
                               window_s=RECENT_WINDOW_S, prior_exposure_s=PRIOR_EXPOSURE_S,
                               horizon_s=INTERVAL_S):
    """Past count shrunk toward a configured/past-only rate using fixed exposure."""
    prior_tasks = float(prior_exposure_s) * max(0.0, float(prior_rate_tasks_s))
    return float(horizon_s) * (max(0, int(recent_count)) + prior_tasks) / (float(window_s) + float(prior_exposure_s))


def candidate_utility(sim, node: int, target: int, candidate, seconds_to_nominal: float):
    donor_f = int(candidate["donor_function"])
    target_n = int(candidate["target_replicas_before"])
    donor_n = int(candidate["donor_replicas_before"])
    if donor_n < 2 or target_n < 0:
        raise RuntimeError("candidate violates replica coverage")
    target_work, target_demand = projected_function_work(sim, candidate, "target", node, target)
    donor_work, donor_demand = projected_function_work(sim, candidate, "donor", node, donor_f)
    cold = float(sim.cold_start[int(target)])
    before = max(target_work / max(1, target_n), donor_work / max(1, donor_n))
    target_after = cold + target_work / (target_n + 1)
    donor_after = donor_work / (donor_n - 1)
    after = max(target_after, donor_after)
    gain = before - after
    action, value = choose_action(gain, seconds_to_nominal)
    q_donor = int(sum(len(sim.queue[k][donor_f]) for k in range(sim.N)))
    if q_donor != 0:
        raise RuntimeError("feasible conversion candidate unexpectedly has donor queue")
    before_used = float(sim.cnt[:, int(node)] @ sim.sc.fw)
    after_used = before_used - float(sim.sc.fw[donor_f]) + float(sim.sc.fw[int(target)])
    if int(sim.cnt[donor_f, int(node)]) - 1 < 1:
        raise RuntimeError("conversion would remove the last local donor replica")
    if after_used > float(sim.sc.ecc[int(node)]) + 1e-9:
        raise RuntimeError("conversion would exceed weighted node capacity")
    return {
        "donor_function": donor_f,
        "predicted_gain_s": float(gain),
        "time_adjusted_value_s": float(value),
        "action_if_alone": action,
        "seconds_to_nominal_relayout": max(0.0, float(seconds_to_nominal)),
        "time_fraction": min(1.0, max(0.0, float(seconds_to_nominal)) / INTERVAL_S),
        "recipient_pressure_before_s": float(target_work / max(1, target_n)),
        "donor_pressure_before_s": float(donor_work / max(1, donor_n)),
        "recipient_pressure_after_including_cold_s": float(target_after),
        "donor_pressure_after_s": float(donor_after),
        "cold_start_s": cold,
        "recipient_local_queue": int(len(sim.queue[int(node)][int(target)])),
        "donor_global_queue": q_donor,
        "recipient_replicas_before": target_n,
        "donor_replicas_before_local": donor_n,
        "donor_replicas_after_local": donor_n - 1,
        "node_capacity_used_before": before_used,
        "node_capacity_used_after": after_used,
        "node_capacity_limit": float(sim.sc.ecc[int(node)]),
        "recipient_recent_demand": target_demand,
        "donor_recent_demand": donor_demand,
        "recipient_unstarted_tasks": int(candidate["target_unstarted_tasks"]),
        "recipient_unfinished_upstream_work_s": float(candidate["target_join_work_s"]),
        "donor_unstarted_tasks": int(candidate["donor_unstarted_tasks"]),
        "donor_unfinished_upstream_work_s": float(candidate["donor_join_work_s"]),
    }


def _visible(sim, node, function, run, policy_state):
    value = conversion_recorder.visible_state(sim, node, function, run, policy_state)
    for row in value["active_workflows"]:
        req = sim._active_workflow_tasks[row["request_id"]]["req"]
        if req.plan is not None:
            row["plan"] = [int(req.plan[i]) for i in range(req.wf.n)]
    value["recent_ready_task_arrivals"] = [
        event for event in getattr(sim, "_timing_ready_history", ())
        if float(sim.now) - RECENT_WINDOW_S <= float(event["time_s"]) <= float(sim.now)
    ]
    value["recent_history_cutoff_s"] = float(sim.now)
    return value


@contextmanager
def _transfer_only_accounting():
    """Keep Sim._track_transfer active, but skip unrelated per-event capacity integration."""
    native_res_step = _Sim._res_step

    def no_capacity_integral(_sim, _time):
        return None

    _Sim._res_step = no_capacity_integral
    try:
        yield
    finally:
        _Sim._res_step = native_res_step


def _keep_host_transfer_totals_only(value):
    resources = value["result"].get("resources", {})
    value["result"]["resources"] = {
        "same_host_mb": float(resources.get("same_host_mb", 0.0)),
        "cross_host_mb": float(resources.get("cross_host_mb", 0.0)),
        "accounting_scope": "state-transfer totals; container-time integration disabled",
    }
    return value


class TimingRecorder:
    latest = None

    def __init__(self, target=None, forced_action=None):
        self.target = target
        self.forced_action = forced_action
        self.samples = {}
        # The inherited replay wrapper exports this mapping under `selected`.
        self.selected = self.samples
        self.opportunities = 0
        self.feasible_opportunities = 0
        self.counts = {}
        self.ordinal = 0
        self.forced_action_count = 0
        self.replayed_decision = None
        self.policy_actions = {"keep": 0, "convert": 0}
        self.sim = None
        TimingRecorder.latest = self

    def __call__(self, sim, node, function, run, policy_state, scored):
        self.ordinal += 1
        self.opportunities += 1
        node, function = int(node), int(function)
        measured_start = 60.0
        time_left_window = max(0.0, min(900.0, float(sim.now) - measured_start))
        window_half = min(1, int(time_left_window // 450.0))
        nominal = float(sim.adjuster.next_dec)
        seconds = max(0.0, nominal - float(sim.now))
        time_band = "long" if seconds >= MIN_USEFUL_LIFETIME_S else "short"

        target_pressure = gate._pressure(sim, function, node)
        max_pressure = max(gate._pressure(sim, f, k) for f in range(sim.F) for k in range(sim.N))
        native_accept = bool(scored and target_pressure + gate.EPS >= max_pressure
                             and float(scored[0]["gain_work_s"]) > gate.EPS)
        gate_band = "accept" if native_accept else "reject"
        stratum = f"half{window_half}:{gate_band}:{time_band}"
        count = self.counts.setdefault(stratum, {"hooks": 0, "feasible": 0, "timing_convert": 0,
                                                  "timing_keep": 0})
        count["hooks"] += 1

        ranked = [candidate_utility(sim, node, function, item, seconds) for item in scored]
        if ranked:
            self.feasible_opportunities += 1
            count["feasible"] += 1
            ranked.sort(key=lambda x: (-x["time_adjusted_value_s"], x["donor_function"]))
            best = ranked[0]
            timing_action = best["action_if_alone"]
        else:
            best, timing_action = None, "keep"
        count[f"timing_{timing_action}"] += 1

        state_record = None
        if scored and stratum not in self.samples:
            visible = _visible(sim, node, function, run, policy_state)
            prefix = sim._hash.hexdigest()
            state_hash = conversion_replay_checks.signature(visible)
            state_id = hashlib.sha256(f"{self.ordinal}|{prefix}|{state_hash}".encode()).hexdigest()
            state_record = {
                "ordinal": self.ordinal, "state_id": state_id,
                "event_prefix_hash": prefix, "observable_state_hash": state_hash,
                "observable_state": visible, "stratum": stratum,
                "native_gate_action": "convert" if native_accept else "keep",
                "timing_policy_action": timing_action,
                "time_s": float(sim.now), "nominal_next_relayout_s": nominal,
                "seconds_to_nominal_relayout": seconds,
                "node": node, "target_function": function,
                "request_id": int(run.req.id), "task": int(run.task),
                "best_candidate": best,
                "candidate_scores": ranked,
            }
            self.samples[stratum] = state_record

        is_target = self.target is not None and self.ordinal == int(self.target["ordinal"])
        if is_target:
            if state_record is None:
                # The replay may not be the earliest state in this stratum; reconstruct its
                # exact record even though the stratum sample was already filled.
                visible = _visible(sim, node, function, run, policy_state)
                prefix = sim._hash.hexdigest()
                state_hash = conversion_replay_checks.signature(visible)
                state_record = {
                    "ordinal": self.ordinal,
                    "state_id": hashlib.sha256(f"{self.ordinal}|{prefix}|{state_hash}".encode()).hexdigest(),
                    "event_prefix_hash": prefix, "observable_state_hash": state_hash,
                    "observable_state": visible, "stratum": stratum,
                    "native_gate_action": "convert" if native_accept else "keep",
                    "timing_policy_action": timing_action,
                    "time_s": float(sim.now), "nominal_next_relayout_s": nominal,
                    "seconds_to_nominal_relayout": seconds,
                    "node": node, "target_function": function,
                    "request_id": int(run.req.id), "task": int(run.task),
                    "best_candidate": best, "candidate_scores": ranked,
                }
            for key in ("state_id", "event_prefix_hash", "observable_state_hash"):
                if state_record[key] != self.target[key]:
                    raise RuntimeError(f"replayed decision differs in {key}")
            self.forced_action_count += 1
            self.replayed_decision = state_record
            if self.forced_action == "keep":
                return [], False
            matches = [item for item in scored if int(item["donor_function"]) == int(self.forced_action)]
            if len(matches) != 1:
                raise RuntimeError("forced donor is no longer feasible")
            self._mark_conversion(sim, node, function, int(self.forced_action), run, forced=True)
            return matches, True

        if timing_action == "keep" or best is None:
            self.policy_actions["keep"] += 1
            return [], False
        chosen = [item for item in scored if int(item["donor_function"]) == int(best["donor_function"])]
        if len(chosen) != 1:
            raise RuntimeError("timing scorer selected a missing or duplicate donor")
        self.policy_actions["convert"] += 1
        self._mark_conversion(sim, node, function, int(best["donor_function"]), run, forced=False)
        return chosen, True

    @staticmethod
    def _mark_conversion(sim, node, target, donor_function, run, forced):
        sim._timing_pending_conversion = {
            "time_s": float(sim.now), "node": int(node),
            "target_function": int(target), "donor_function": int(donor_function),
            "request_id": int(run.req.id), "task": int(run.task), "forced": bool(forced),
        }


def _instrument_policy(sim):
    sim._timing_ready_history = []
    sim._timing_ready_seen = set()
    sim._timing_swap_events = []
    sim._timing_layout_queue_snapshots = []
    recorder = TimingRecorder.latest
    recorder.sim = sim
    native_swap = sim.swap_instance

    def tracked_swap(_sim, k, f_r, f_n):
        k, f_r, f_n = int(k), int(f_r), int(f_n)
        before = _sim.cnt.T.astype(int).tolist()
        marker = getattr(_sim, "_timing_pending_conversion", None)
        is_policy = bool(marker and float(marker["time_s"]) == float(_sim.now)
                         and marker["node"] == k and marker["donor_function"] == f_r
                         and marker["target_function"] == f_n)
        donor_local_before = len(_sim.queue[k][f_r])
        target_local_before = len(_sim.queue[k][f_n])
        donor_global_before = int(sum(len(_sim.queue[j][f_r]) for j in range(_sim.N)))
        target_global_before = int(sum(len(_sim.queue[j][f_n]) for j in range(_sim.N)))
        result = native_swap(k, f_r, f_n)
        after = _sim.cnt.T.astype(int).tolist()
        event = {"time_s": float(_sim.now), "node": k, "from_function": f_r,
                 "to_function": f_n, "kind": "policy-conversion" if is_policy else "layout-swap",
                 "counts_before_node_by_function": before,
                 "counts_after_node_by_function": after,
                 "donor_queue_local_before": donor_local_before,
                 "recipient_queue_local_before": target_local_before,
                 "donor_queue_global_before": donor_global_before,
                 "recipient_queue_global_before": target_global_before,
                 "donor_queue_local_after": len(_sim.queue[k][f_r]),
                 "recipient_queue_local_after": len(_sim.queue[k][f_n]),
                 "donor_queue_global_after": int(sum(len(_sim.queue[j][f_r]) for j in range(_sim.N))),
                 "recipient_queue_global_after": int(sum(len(_sim.queue[j][f_n]) for j in range(_sim.N)))}
        if is_policy:
            event["request_id"] = int(marker["request_id"])
            event["task"] = int(marker["task"])
            event["forced"] = bool(marker["forced"])
            _sim._timing_pending_conversion = None
        _sim._timing_swap_events.append(event)
        return result

    sim.swap_instance = MethodType(tracked_swap, sim)
    state = _NATIVE_CAPTURE_INSTALL(sim)
    native_enqueue = sim._enqueue

    def tracked_ready_arrival(_sim, run, node):
        first_ready = run.t_first is None
        result = native_enqueue(run, node)
        key = (int(run.req.id), int(run.task))
        if first_ready and key not in _sim._timing_ready_seen:
            _sim._timing_ready_seen.add(key)
            _sim._timing_ready_history.append({
                "time_s": float(_sim.now), "request_id": int(run.req.id),
                "task": int(run.task), "function": int(run.f), "node": int(run.node),
            })
        return result

    sim._enqueue = MethodType(tracked_ready_arrival, sim)
    native_decide = sim.adjuster.decide

    def tracked_decide(_adjuster, _sim):
        result = native_decide(_sim)
        _sim._timing_layout_queue_snapshots.append({
            "time_s": float(_sim.now),
            "layout_node_by_function": _sim.cnt.T.astype(int).tolist(),
            "queue_node_by_function": [[len(_sim.queue[k][f]) for f in range(_sim.F)]
                                        for k in range(_sim.N)],
            "switch_log": donor.safe(dict(_adjuster.log[-1])) if _adjuster.log else None,
        })
        return result

    sim.adjuster.decide = MethodType(tracked_decide, sim.adjuster)
    return state


def run_instrumented(seed, target=None, forced_action=None):
    verify()
    old_recorder = study.conversion_recorder.Recorder
    old_install = study.conversion_capture_policy.install_capture_policy
    old_out, old_reservation = study.OUT, study.RESERVATION
    old_reservation_reader = study.reservation
    try:
        study.OUT = OUT
        study.RESERVATION = RESERVATION
        study.reservation = reservation
        study.conversion_recorder.Recorder = TimingRecorder
        study.conversion_capture_policy.install_capture_policy = _instrument_policy
        with _transfer_only_accounting():
            value = study.run_instrumented(int(seed), target, forced_action)
        _keep_host_transfer_totals_only(value)
        recorder = TimingRecorder.latest
        sim = recorder.sim
        value["study_samples"] = recorder.samples
        value["opportunity_counts"] = {
            "hook_calls": recorder.opportunities,
            "feasible": recorder.feasible_opportunities,
            "by_stratum": recorder.counts,
            "timing_policy_actions": recorder.policy_actions,
        }
        value["swap_events"] = sim._timing_swap_events
        value["layout_queue_snapshots"] = sim._timing_layout_queue_snapshots
        value["ready_task_arrival_history_count"] = len(sim._timing_ready_history)
        return value
    finally:
        study.conversion_recorder.Recorder = old_recorder
        study.conversion_capture_policy.install_capture_policy = old_install
        study.OUT, study.RESERVATION = old_out, old_reservation
        study.reservation = old_reservation_reader


def _request_map(value):
    rows = value["request_log"]
    result = {int(row[0]): (float(row[1]), float(row[2])) for row in rows}
    if len(result) != len(rows):
        raise RuntimeError("duplicate request IDs in run")
    return result


def _validate_full_reconstruction(capture, repeat):
    for key in ("scenario", "service_draw_hash", "service_draw_count"):
        if capture["result"][key] != repeat["result"][key]:
            raise RuntimeError(f"native reconstruction mismatch: {key}")
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                "p50_makespan", "p99_makespan"):
        if capture["result"]["metrics"][key] != repeat["result"]["metrics"][key]:
            raise RuntimeError(f"native reconstruction metric mismatch: {key}")
    if _request_map(capture) != _request_map(repeat):
        raise RuntimeError("native reconstruction request outcomes differ")


def _validate_reference(capture, reference):
    a, b = capture["result"], reference["result"]
    for key in ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash"):
        if a["scenario"].get(key) != b["scenario"].get(key):
            raise RuntimeError(f"F7 comparison scenario mismatch: {key}")
    if a["service_draw_hash"] != b["service_draw_hash"]:
        raise RuntimeError("F7 comparison service-draw hash differs")
    if _request_map(capture).keys() != _request_map(reference).keys():
        raise RuntimeError("F7 comparison request IDs differ")
    if any(_request_map(capture)[rid][0] != _request_map(reference)[rid][0]
           for rid in _request_map(capture)):
        raise RuntimeError("F7 comparison request arrivals differ")


def _run_reference_f7(seed):
    verify()
    old_out, old_reservation = study.OUT, study.RESERVATION
    old_reservation_reader = study.reservation
    try:
        study.OUT, study.RESERVATION = OUT, RESERVATION
        study.reservation = reservation
        with _transfer_only_accounting():
            value = study.run_reference(int(seed), "f7")
        return _keep_host_transfer_totals_only(value)
    finally:
        study.OUT, study.RESERVATION = old_out, old_reservation
        study.reservation = old_reservation_reader


def _write_gz(path: Path, value):
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as stream:
        json.dump(value, stream, allow_nan=False, default=study.json_default, separators=(",", ":"))
    tmp.replace(path)


def _save_status(folder, state, **details):
    atomic_json(folder / "status.json", {"state": state, "updated_epoch_s": time.time(), **details})


@contextmanager
def _status_heartbeat(folder, seed, details, interval_s=30.0):
    """Keep experiment-level status fresh while a single simulator branch runs."""
    stop = threading.Event()

    def pulse():
        while not stop.wait(float(interval_s)):
            _save_status(folder, "running", seed=int(seed), heartbeat_epoch_s=time.time(), **details)

    worker = threading.Thread(target=pulse, name=f"f7-conversion-status-{seed}", daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join(timeout=2.0)


def _run_or_load_branch(path: Path, call, *args):
    """Checkpoint each completed branch so resume need only run its missing mate."""
    if path.exists():
        return _read_gz(path)
    value = call(*args)
    _write_gz(path, value)
    return value


def _limited(call, *args):
    def timeout(_signum, _frame):
        raise TimeoutError(f"single simulator run exceeded {MAX_RUN_S} seconds")
    previous = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(MAX_RUN_S)
    try:
        return call(*args)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def _summary_result(value):
    result = value["result"]
    return {"scenario": result["scenario"], "metrics": result["metrics"],
            "service_draw_hash": result["service_draw_hash"],
            "service_draw_count": result["service_draw_count"],
            "resources": result.get("resources", {}),
            "donor_policy": result.get("donor_policy", {}),
            "request_ids": sorted(_request_map(value)),
            "request_arrivals_hash": hashlib.sha256(json.dumps(
                sorted((rid, pair[0]) for rid, pair in _request_map(value).items()),
                separators=(",", ":")).encode()).hexdigest()}


def _read_gz(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return json.load(stream)


def _validate_saved_pair(capture, decision, keep, converted):
    source = study.comparable(capture, decision)
    for branch in (keep, converted):
        if branch.get("replayed_decision") is None:
            raise RuntimeError("saved replay is missing its decision record")
        replay = study.comparable(branch, branch["replayed_decision"], forced=True)
        conversion_replay_checks.check_replay(source, replay)
        if branch["result"]["metrics"]["n_unfinished"] != 0:
            raise RuntimeError("saved paired replay has unfinished workflows")


def _workflow_waits(value, scenario, function):
    workflows = scenario.get("workflows") if isinstance(scenario, dict) else scenario.workflows
    workflow = workflows[0]
    function_types = workflow.get("ft") if isinstance(workflow, dict) else workflow.ft
    task_to_function = list(map(int, function_types))
    moves = {}
    for row in value.get("task_moves", []):
        rid, task, started, duration = int(row[0]), int(row[1]), float(row[2]), float(row[3])
        moves.setdefault((rid, task), []).append((started, duration))
    waits = []
    for row in value.get("task_trace", []):
        rid, task = int(row[0]), int(row[2])
        if task_to_function[task] != int(function):
            continue
        first, started = float(row[5]), float(row[6])
        moved = sum(duration for when, duration in moves.get((rid, task), ()) if first <= when < started)
        wait = started - first - moved
        if wait < -1e-8:
            raise RuntimeError("move delay exceeds recorded queue-to-start interval")
        waits.append(max(0.0, wait))
    return waits


def _count_at(events, initial_counts, node, function, when):
    count = int(initial_counts[int(function)][int(node)])
    eligible = [event for event in events if float(event["time_s"]) <= float(when) + EPS]
    eligible.sort(key=lambda event: float(event["time_s"]))
    for event in eligible:
        if int(event["node"]) == int(node) and int(event["to_function"]) == int(function):
            count = int(event["counts_after_node_by_function"][int(node)][int(function)])
        elif int(event["node"]) == int(node) and int(event["from_function"]) == int(function):
            count = int(event["counts_after_node_by_function"][int(node)][int(function)])
    return count


def _paired_summary(seed, decision, keep, converted):
    keep_requests, convert_requests = _request_map(keep), _request_map(converted)
    if keep_requests.keys() != convert_requests.keys():
        raise RuntimeError("keep/convert request cohorts differ")
    if any(keep_requests[rid][0] != convert_requests[rid][0] for rid in keep_requests):
        raise RuntimeError("keep/convert request arrival timestamps differ")
    keep_makespans = np.asarray([pair[1] for pair in keep_requests.values()], dtype=float)
    convert_makespans = np.asarray([convert_requests[rid][1] for rid in keep_requests], dtype=float)
    delta = convert_makespans - keep_makespans
    keep_p99 = float(np.percentile(keep_makespans, 99))
    convert_p99 = float(np.percentile(convert_makespans, 99))
    relative = (convert_p99 - keep_p99) / keep_p99 if keep_p99 else 0.0
    status = "tie" if abs(relative) < MATERIAL_P99_REL else ("harm" if relative > 0 else "win")
    target, donor_f, node = int(decision["target_function"]), int(decision["best_candidate"]["donor_function"]), int(decision["node"])
    scenario = donor.scenario(seed)[0]
    reserved = next((row for row in reservation()["training"] if int(row["seed"]) == int(seed)), None)
    if reserved is None or int(scenario.meta["trace_row"]) != int(reserved["trace_row"]) \
            or int(scenario.meta["trace_offset_min"]) != int(reserved["trace_offset_min"]):
        raise RuntimeError("workflow diagnostic scenario does not match the reserved trace window")
    donor_wait_keep = _workflow_waits(keep, scenario, donor_f)
    donor_wait_convert = _workflow_waits(converted, scenario, donor_f)
    rec_wait_keep = _workflow_waits(keep, scenario, target)
    rec_wait_convert = _workflow_waits(converted, scenario, target)
    def p99_or_none(x):
        return float(np.percentile(x, 99)) if x else None
    def cross_per(value):
        resources = value["result"].get("resources", {})
        return float(resources["cross_host_mb"]) / len(keep_requests)

    initial = decision["observable_state"]["counts"]
    event_times = sorted({float(e["time_s"]) for e in keep.get("swap_events", []) + converted.get("swap_events", [])
                          if float(e["time_s"]) >= float(decision["time_s"]) - EPS})
    extra_end = None
    for t in event_times:
        kcount = _count_at(keep.get("swap_events", []), initial, node, target, t)
        ccount = _count_at(converted.get("swap_events", []), initial, node, target, t)
        if ccount <= kcount:
            extra_end = t
            break
    replacements = [event for event in keep.get("swap_events", [])
                    if event.get("kind") == "policy-conversion" and int(event["node"]) == node
                    and int(event["to_function"]) == target
                    and 0.0 <= float(event["time_s"]) - float(decision["time_s"]) <= REPLACEMENT_WINDOW_S]
    def next_callback(value):
        snapshots = value["result"].get("donor_policy", {}).get("layout_snapshots", [])
        times = [float(item["time_s"]) for item in snapshots
                 if float(item["time_s"]) >= float(decision["time_s"]) - EPS]
        return min(times) if times else None
    swaps_keep = keep["result"].get("donor_policy", {}).get("successful_swaps", [])
    swaps_convert = converted["result"].get("donor_policy", {}).get("successful_swaps", [])
    return {
        "seed": int(seed), "stratum": decision["stratum"], "state_id": decision["state_id"],
        "ordinal": int(decision["ordinal"]), "decision_time_s": float(decision["time_s"]),
        "nominal_next_relayout_s": float(decision["nominal_next_relayout_s"]),
        "seconds_to_nominal_relayout": float(decision["seconds_to_nominal_relayout"]),
        "native_gate_action": decision["native_gate_action"],
        "timing_policy_action": decision["timing_policy_action"],
        "tested_conversion_donor": donor_f, "recipient_function": target, "node": node,
        "n_completed": len(keep_requests),
        "keep_p99_s": keep_p99, "convert_p99_s": convert_p99,
        "p99_delta_convert_minus_keep_s": convert_p99 - keep_p99,
        "p99_relative_delta": relative, "classification": status,
        "workflows_helped": int(np.sum(delta < -1e-12)),
        "workflows_harmed": int(np.sum(delta > 1e-12)),
        "workflows_tied": int(np.sum(np.abs(delta) <= 1e-12)),
        "largest_individual_loss_s": float(max(0.0, np.max(delta))),
        "donor_queue_to_start_p99_keep_s": p99_or_none(donor_wait_keep),
        "donor_queue_to_start_p99_convert_s": p99_or_none(donor_wait_convert),
        "recipient_queue_to_start_p99_keep_s": p99_or_none(rec_wait_keep),
        "recipient_queue_to_start_p99_convert_s": p99_or_none(rec_wait_convert),
        "request_moves_keep": len(keep.get("task_moves", [])),
        "request_moves_convert": len(converted.get("task_moves", [])),
        "cross_host_mb_per_completion_keep": cross_per(keep),
        "cross_host_mb_per_completion_convert": cross_per(converted),
        "keep_subsequent_conversions": len(swaps_keep),
        "convert_subsequent_conversions": len(swaps_convert),
        "keep_swap_events": keep.get("swap_events", []),
        "convert_swap_events": converted.get("swap_events", []),
        "keep_layout_queue_snapshots": keep.get("layout_queue_snapshots", []),
        "convert_layout_queue_snapshots": converted.get("layout_queue_snapshots", []),
        "extra_recipient_capacity_disappears_s": extra_end,
        "near_immediate_equivalent_conversion_after_keep": bool(replacements),
        "replacement_time_s": float(replacements[0]["time_s"]) if replacements else None,
        "replacement_delay_s": (float(replacements[0]["time_s"]) - float(decision["time_s"])) if replacements else None,
        "actual_next_relayout_callback_keep_s": next_callback(keep),
        "actual_next_relayout_callback_convert_s": next_callback(converted),
        "native_replay_and_prefix_checks_passed": True,
    }


def process_seed(seed: int):
    verify()
    allowed = {int(x["seed"]) for x in reservation()["training"]}
    if int(seed) not in allowed:
        raise ValueError(f"seed {seed} is not in the Stage-1 reservation")
    folder = OUT / "stage1" / f"s{int(seed)}"
    folder.mkdir(parents=True, exist_ok=True)
    pair_dir = folder / "pairs"
    existing_summaries = list(pair_dir.glob("*.summary.json")) if pair_dir.exists() else []
    completed_checkpoint_count = len(existing_summaries)
    _save_status(folder, "running", seed=int(seed), current="capture",
                 completed_pairs=completed_checkpoint_count)
    try:
        capture_path = folder / "timing-policy-capture.json.gz"
        parity_path = folder / "native-parity.json"
        full_summary_path = folder / "full-run-summary.json"
        if capture_path.exists():
            if not parity_path.exists() or not full_summary_path.exists():
                raise RuntimeError("saved capture lacks completed parity/reference markers; refusing an unsafe resume")
            capture = _read_gz(capture_path)
            parity = json.loads(parity_path.read_text(encoding="utf-8"))
            full = json.loads(full_summary_path.read_text(encoding="utf-8"))
            if (not parity.get("passed")
                    or parity.get("event_hash") != capture["result"]["metrics"]["event_hash"]
                    or not parity.get("request_outcome_map_identical")
                    or not full.get("matched_scenario_and_service_draws")):
                raise RuntimeError("saved capture parity/reference markers do not validate")
        else:
            capture = _limited(run_instrumented, int(seed))
            if capture["result"]["metrics"]["n_unfinished"] != 0:
                raise RuntimeError("capture has unfinished workflows")
            _write_gz(capture_path, capture)
            _save_status(folder, "running", seed=int(seed), current="native-parity")
            native = _limited(run_instrumented, int(seed))
            _validate_full_reconstruction(capture, native)
            atomic_json(parity_path, {
                "passed": True, "event_hash": capture["result"]["metrics"]["event_hash"],
                "request_outcome_map_identical": True,
            })
            _save_status(folder, "running", seed=int(seed), current="original-F7-reference")
            f7 = _limited(_run_reference_f7, int(seed))
            _validate_reference(capture, f7)
            compact_f7 = _summary_result(f7)
            compact_capture = _summary_result(capture)
            atomic_json(full_summary_path, {
                "seed": int(seed), "timing_policy": compact_capture,
                "original_F7": compact_f7,
                "timing_policy_vs_F7_p99_delta_s": float(compact_capture["metrics"]["p99_makespan"] - compact_f7["metrics"]["p99_makespan"]),
                "timing_policy_vs_F7_mean_delta_s": float(compact_capture["metrics"]["avg_makespan"] - compact_f7["metrics"]["avg_makespan"]),
                "matched_scenario_and_service_draws": True,
            })
        _save_status(folder, "running", seed=int(seed), current="paired-action-replays",
                     completed_pairs=completed_checkpoint_count,
                     sampled_states=len(capture["study_samples"]))
        pair_dir.mkdir(exist_ok=True)
        rows = []
        for stratum, decision in sorted(capture["study_samples"].items()):
            tag = stratum.replace(":", "-")
            keep_path, convert_path = pair_dir / f"{tag}.keep.json.gz", pair_dir / f"{tag}.convert.json.gz"
            for branch, path, action in (
                ("keep", keep_path, "keep"),
                ("convert", convert_path, int(decision["best_candidate"]["donor_function"])),
            ):
                details = {
                    "current": "paired-action-replays",
                    "completed_pairs": max(completed_checkpoint_count, len(rows)),
                    "sampled_states": len(capture["study_samples"]),
                    "active_stratum": stratum,
                    "active_branch": branch,
                }
                _save_status(folder, "running", seed=int(seed), **details)
                with _status_heartbeat(folder, seed, details):
                    value = _run_or_load_branch(
                        path, _limited, run_instrumented, int(seed), decision, action
                    )
                if branch == "keep":
                    keep = value
                else:
                    convert = value
            _validate_saved_pair(capture, decision, keep, convert)
            row = _paired_summary(seed, decision, keep, convert)
            row["score_details"] = decision["best_candidate"]
            atomic_json(pair_dir / f"{tag}.summary.json", row)
            rows.append(row)
            _save_status(folder, "running", seed=int(seed), current="paired-action-replays",
                         completed_pairs=max(completed_checkpoint_count, len(rows)),
                         sampled_states=len(capture["study_samples"]))
        atomic_json(folder / "trace-summary.json", {
            "seed": int(seed), "opportunity_counts": capture["opportunity_counts"],
            "sampled_strata": list(capture["study_samples"]), "valid_pairs": len(rows),
            "missing_strata": sorted(set(expected_strata()) - set(capture["study_samples"])),
            "timing_policy_actions": capture["opportunity_counts"]["timing_policy_actions"],
            "completed": True,
        })
        _save_status(folder, "complete", seed=int(seed), valid_pairs=len(rows),
                     sampled_states=len(capture["study_samples"]))
        print(f"complete seed={seed}; pairs={len(rows)}; P99={capture['result']['metrics']['p99_makespan']:.3f}s", flush=True)
    except BaseException as exc:
        _save_status(folder, "failed", seed=int(seed), error_type=type(exc).__name__, error=str(exc))
        raise


def expected_strata():
    return [f"half{half}:{gate_status}:{time_band}"
            for half in range(2) for gate_status in ("accept", "reject")
            for time_band in ("long", "short")]


def run_all(workers=2):
    verify()
    seeds = [int(row["seed"]) for row in reservation()["training"]]
    results = []
    failures = []
    with ProcessPoolExecutor(max_workers=max(1, int(workers))) as pool:
        futures = {pool.submit(process_seed, seed): seed for seed in seeds}
        for future in as_completed(futures):
            seed = futures[future]
            try:
                future.result()
                results.append(seed)
            except BaseException as exc:
                failures.append({"seed": seed, "error": f"{type(exc).__name__}: {exc}"})
    atomic_json(OUT / "stage1-batch-status.json", {"completed_seeds": sorted(results), "failures": failures})
    if failures:
        raise RuntimeError(f"Stage-1 cells failed: {failures}")


def summarize():
    verify()
    from csv import DictWriter
    seeds = [int(row["seed"]) for row in reservation()["training"]]
    trace_rows, pair_rows = [], []
    for seed in seeds:
        folder = OUT / "stage1" / f"s{seed}"
        status = json.loads((folder / "status.json").read_text())
        if status.get("state") != "complete":
            continue
        capture_path = folder / "timing-policy-capture.json.gz"
        with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
            capture = json.load(stream)
        full = json.loads((folder / "full-run-summary.json").read_text())
        trace = json.loads((folder / "trace-summary.json").read_text())
        timing = full["timing_policy"]["metrics"]
        f7 = full["original_F7"]["metrics"]
        trace_rows.append({
            "seed": seed, "hook_calls": trace["opportunity_counts"]["hook_calls"],
            "feasible_opportunities": trace["opportunity_counts"]["feasible"],
            "sampled_states": trace["valid_pairs"],
            "timing_conversions": trace["timing_policy_actions"]["convert"],
            "timing_keeps": trace["timing_policy_actions"]["keep"],
            "timing_policy_p99_s": timing["p99_makespan"], "original_f7_p99_s": f7["p99_makespan"],
            "p99_delta_s": timing["p99_makespan"] - f7["p99_makespan"],
            "timing_policy_mean_s": timing["avg_makespan"], "original_f7_mean_s": f7["avg_makespan"],
            "mean_delta_s": timing["avg_makespan"] - f7["avg_makespan"],
            "n_arrived": timing["n_arrived"], "n_completed": timing["n_completed"],
            "n_unfinished": timing["n_unfinished"], "missing_strata": ";".join(trace["missing_strata"]),
        })
        for path in sorted((folder / "pairs").glob("*.summary.json")):
            pair_rows.append(json.loads(path.read_text()))
    out = ROOT / "output/data-analysis/f7-timing-aware-conversion"
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("per-trace.csv", trace_rows), ("matched-states.csv", pair_rows)):
        target = out / name
        if rows:
            fields = list(dict.fromkeys(key for row in rows for key in row))
            with target.open("w", newline="", encoding="utf-8") as stream:
                writer = DictWriter(stream, fieldnames=fields)
                writer.writeheader(); writer.writerows(rows)
    valid = [row for row in pair_rows if row["native_replay_and_prefix_checks_passed"]]
    ties = [row for row in valid if row["classification"] == "tie"]
    replaced_ties = [row for row in ties if row["near_immediate_equivalent_conversion_after_keep"]]
    non_ties = [row for row in valid if row["classification"] != "tie"]
    def scorer_correct(row):
        if row["classification"] == "win":
            return row["timing_policy_action"] == "convert"
        if row["classification"] == "harm":
            return row["timing_policy_action"] == "keep"
        return None
    correct = sum(bool(scorer_correct(row)) for row in non_ties)
    trace_assessment = {}
    for seed in sorted({int(row["seed"]) for row in valid}):
        subset = [row for row in valid if int(row["seed"]) == seed]
        evaluated = [row for row in subset if row["classification"] != "tie"]
        trace_assessment[str(seed)] = {
            "valid_pairs": len(subset),
            "material_wins": sum(row["classification"] == "win" for row in subset),
            "material_harms": sum(row["classification"] == "harm" for row in subset),
            "ties": sum(row["classification"] == "tie" for row in subset),
            "scorer_correct_non_ties": sum(bool(scorer_correct(row)) for row in evaluated),
            "scorer_non_ties": len(evaluated),
            "timing_policy_vs_F7_p99_delta_s": next((row["p99_delta_s"] for row in trace_rows if int(row["seed"]) == seed), None),
        }
    summary = {
        "valid_pairs": len(valid), "material_wins": sum(r["classification"] == "win" for r in valid),
        "material_harms": sum(r["classification"] == "harm" for r in valid),
        "ties": len(ties), "tie_fraction": len(ties) / len(valid) if valid else None,
        "ties_with_near_immediate_replacement": len(replaced_ties),
        "replacement_fraction_among_ties": len(replaced_ties) / len(ties) if ties else None,
        "material_non_ties": len(non_ties),
        "scorer_correct_material_non_ties": correct,
        "scorer_ranking_accuracy": correct / len(non_ties) if non_ties else None,
        "scorer_false_conversions": sum(row["classification"] == "harm" and row["timing_policy_action"] == "convert" for row in non_ties),
        "scorer_missed_material_wins": sum(row["classification"] == "win" and row["timing_policy_action"] == "keep" for row in non_ties),
        "per_trace_assessment": trace_assessment,
        "advance_to_conditional_sequence": bool(valid and len(ties) / len(valid) > 0.5
                                                 and len(replaced_ties) / max(1, len(ties)) >= 0.5),
        "independent_trace_count": len({r["seed"] for r in valid}),
        "cross_host_mb_per_completion": "diagnostic",
        "formal_evaluation_opened": False,
        "decision": "advance to Stage 3" if valid and len(ties) / len(valid) > 0.5 and len(replaced_ties) / max(1, len(ties)) >= 0.5 else "stop or fix named measurement failure",
    }
    atomic_json(out / "summary.json", summary)
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("freeze")
    sub.add_parser("amend-freeze")
    sub.add_parser("verify")
    run = sub.add_parser("run")
    run.add_argument("--workers", type=int, default=2)
    resume = sub.add_parser("resume-seed")
    resume.add_argument("--seed", type=int, required=True)
    sub.add_parser("summary")
    args = parser.parse_args()
    if args.command == "freeze":
        freeze()
    elif args.command == "amend-freeze":
        amend_freeze_for_measurement_repair()
    elif args.command == "verify":
        verify(); print("freeze valid")
    elif args.command == "run":
        run_all(args.workers)
    elif args.command == "resume-seed":
        process_seed(args.seed)
    else:
        summarize()


if __name__ == "__main__":
    main()
