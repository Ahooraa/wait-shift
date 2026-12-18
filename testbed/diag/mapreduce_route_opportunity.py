"""Paired, training-only route opportunity replay for selected MapReduce tasks."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.projected_router import CompletionTimeRouter
from dfps.sim import Sim
from testbed import frozen_live
from testbed.diag.completion_time_router_labels import (
    STAGE1, OUT as SOURCE_OUT, scenario_for, digest_json, atomic,
)
from testbed.diag.host1_outcome_labels import digest_arrivals

SEEDS = (1307, 1308, 1309, 1310)
APP = "660.map-reduce"
LIMIT_S = 1800
SELECTION = SOURCE_OUT / "selection.json"
OUT = ROOT / "results/host-network/completion-time-router-v2/training/mapreduce-route-opportunity"


class TaskRequestTraceSim(Sim):
    """Record only selected tasks and their requests while preserving Sim behavior."""

    def __init__(self, *args, watched_tasks=None, watched_requests=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.watched_tasks = set(watched_tasks or ())
        self.watched_requests = set(watched_requests or ())
        self.task_trace = {}
        self.request_trace = {}

    def _start(self, ins, run):
        key = (int(run.req.id), int(run.task))
        if key in self.watched_tasks:
            row = self.task_trace.setdefault(key, {})
            row.update(start_s=float(self.now), start_node=int(ins.node),
                       moves_before_start=int(run.n_moves), enqueue_s=float(run.t_enq))
        super()._start(ins, run)

    def _ev_done(self, ins, token, c):
        run = ins.run
        req_id = int(run.req.id)
        task_key = (req_id, int(run.task))
        if task_key in self.watched_tasks:
            row = self.task_trace.setdefault(task_key, {})
            row.update(task_finish_s=float(self.now), finish_node=int(ins.node),
                       moves_by_finish=int(run.n_moves))
        if req_id in self.watched_requests and run.req.left == 1:
            self.request_trace[req_id] = {
                "request_arrival_s": float(run.req.t_arr),
                "request_finish_s": float(self.now),
            }
        super()._ev_done(ins, token, c)


def read_selection():
    doc = json.loads(SELECTION.read_text())
    expected_hash = doc.pop("selection_sha256", None)
    if expected_hash != digest_json(doc):
        raise RuntimeError("frozen training selection checksum mismatch")
    doc["selection_sha256"] = expected_hash
    if (doc.get("training_only") is not True or
            doc.get("selection_read_outcome_fields") is not False or
            doc.get("evaluation_manifest_opened", False) is not False or
            set(map(int, doc.get("seeds", []))) != set(SEEDS)):
        raise RuntimeError("selection is not marked training-only")
    states = [row for row in doc["states"]
              if row["app"] == APP and row["kind"] == "late_bind"]
    states = [row for row in states if row["half"] in ("early", "late")]
    keys = {(int(row["seed"]), row["half"]) for row in states}
    expected = {(seed, half) for seed in SEEDS for half in ("early", "late")}
    if keys != expected or len(states) != len(expected):
        raise RuntimeError("expected one frozen early and late MapReduce decision per training seed")
    for seed in SEEDS:
        seed_rows = [row for row in states if int(row["seed"]) == seed]
        if len({int(row["request"]) for row in seed_rows}) != len(seed_rows):
            raise RuntimeError(f"selected decisions share a request id for seed {seed}")
    for row in states:
        roles = {role: int(action["node"]) for action in row["actions"]
                 for role in action["roles"]
                 if role in ("completion_time", "seeded_exploration")}
        if set(roles) != {"completion_time", "seeded_exploration"}:
            raise RuntimeError(f"{row['state_id']} lacks the registered destination pair")
        if roles["completion_time"] != int(row["completion_node"]):
            raise RuntimeError(f"{row['state_id']} completion destination mismatch")
        if any(node not in set(map(int, row["candidate_nodes"])) for node in roles.values()):
            raise RuntimeError(f"{row['state_id']} contains an infeasible registered destination")
        row["paired_nodes"] = roles
    return sorted(states, key=lambda x: (int(x["seed"]), x["half"]))


def target_payload(state):
    return {key: state[key] for key in (
        "kind", "request", "task", "time_s", "event_prefix_sha256",
        "candidate_nodes", "completion_node")}


def event_hash_of(result):
    return result.get("event_hash") or (result.get("metrics") or {}).get("event_hash")


def run_cell(seed, states, force_state=None, force_node=None):
    sc, sampler, initial, segment = scenario_for(APP, seed)
    initial_hash = hashlib.sha256(initial.tobytes()).hexdigest()
    arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    expected_states = {int(row["request"]): row for row in states}
    trace_rows = {}

    def observe_decision(row):
        state = expected_states.get(int(row["request"]))
        if state is None or row["kind"] != state["kind"] or int(row["task"]) != int(state["task"]):
            return
        checks = (
            float(row["time_s"]) == float(state["time_s"]),
            row["event_prefix_sha256"] == state["event_prefix_sha256"],
            list(map(int, row["candidate_nodes"])) == list(map(int, state["candidate_nodes"])),
            int(row["completion_node"]) == int(state["completion_node"]),
        )
        if not all(checks):
            raise RuntimeError(f"decision-state replay mismatch at {state['state_id']}")
        trace_rows[state["state_id"]] = {
            "decision_time_s": float(row["time_s"]),
            "reference_node": int(row["completion_node"]),
            "selected_node": int(row["chosen_node"]),
            "candidates": [{key: cand[key] for key in (
                "node", "queue_now", "inflight_before_input_ready", "transfer_s",
                "projected_wait_s", "projected_finish_s")}
                for cand in row["candidates"]],
        }

    forced = None if force_state is None else target_payload(force_state)
    router = CompletionTimeRouter(
        on_decision=observe_decision,
        forced_decision=forced,
        forced_node=force_node,
    )
    watched_tasks = {(int(row["request"]), int(row["task"])) for row in states}
    watched_requests = {int(row["request"]) for row in states}
    sim, _ = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=60.0, duration=960.0,
        exec_sampler=sampler, drain_factor=600.0 / 960.0,
        sim_cls=TaskRequestTraceSim, watched_tasks=watched_tasks,
        watched_requests=watched_requests,
    )
    sim.track_res = True
    sim.dispatcher = router.roots
    sim.router_policy = router
    heartbeat_tag = "control" if force_state is None else f"{force_state['half']}-alt"
    heartbeat = OUT / "heartbeats" / f"mapreduce.s{seed}.{heartbeat_tag}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    previous = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError(f"branch exceeded {LIMIT_S}s for seed {seed}")))
    started = time.perf_counter()
    signal.alarm(LIMIT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    sim.check_invariants()
    if force_state is None:
        if set(trace_rows) != {row["state_id"] for row in states}:
            raise RuntimeError(f"control failed to observe all selected states for seed {seed}")
    elif router.forced_applied != 1:
        raise RuntimeError(f"forced destination applied {router.forced_applied} times")
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete decision replay for seed {seed}")

    state_results = {}
    for state in states:
        rid, task = int(state["request"]), int(state["task"])
        task_obs = sim.task_trace.get((rid, task), {})
        request_obs = sim.request_trace.get(rid, {})
        state_results[state["state_id"]] = {
            "decision": {"time_s": float(state["time_s"]),
                         "completion_node": int(state["completion_node"]),
                         "forced_node": (None if force_state is None else int(force_node)),
                         "candidate_nodes": list(map(int, state["candidate_nodes"]))},
            "route_estimates": trace_rows.get(state["state_id"]),
            "task": {
                "start_s": task_obs.get("start_s"),
                "start_delay_from_decision_s": (None if task_obs.get("start_s") is None else
                    task_obs["start_s"] - float(state["time_s"])),
                "finish_s": task_obs.get("task_finish_s"),
                "finish_delay_from_decision_s": (None if task_obs.get("task_finish_s") is None else
                    task_obs["task_finish_s"] - float(state["time_s"])),
                "start_node": task_obs.get("start_node"),
                "finish_node": task_obs.get("finish_node"),
                "moves_before_start": task_obs.get("moves_before_start"),
                "moved_before_start": (None if task_obs.get("moves_before_start") is None else
                                        task_obs["moves_before_start"] > 0),
                "moves_by_finish": task_obs.get("moves_by_finish"),
                "enqueue_s": task_obs.get("enqueue_s"),
            },
            "request": {
                "arrival_s": request_obs.get("request_arrival_s"),
                "finish_s": request_obs.get("request_finish_s"),
                "makespan_from_arrival_s": (None if request_obs.get("request_finish_s") is None else
                    request_obs["request_finish_s"] - request_obs["request_arrival_s"]),
            },
        }
    reference = json.loads((STAGE1 / f"{APP}.s{seed}.completion-time.json").read_text())
    if arrival_hash != reference["arrival_hash"] or initial_hash != reference["initial_layout_hash"]:
        raise RuntimeError("diagnostic scenario differs from saved training scenario")
    if force_state is None and raw.get("event_hash") != event_hash_of(reference):
        raise RuntimeError(f"control replay event hash mismatch for seed {seed}")
    return {
        "app": APP, "seed": int(seed), "kind": "completion-time-control" if force_state is None else "one-route-counterfactual",
        "forced_state_id": None if force_state is None else force_state["state_id"],
        "forced_node": None if force_state is None else int(force_node),
        "forced_reference_choice": router.forced_reference_choice,
        "forced_applied": router.forced_applied,
        "arrival_hash": arrival_hash, "initial_layout_hash": initial_hash,
        "event_hash": raw.get("event_hash"),
        "completion_status": "complete", "n_arrived": raw.get("n_arrived"),
        "n_completed": raw.get("n_completed"), "n_unfinished": raw.get("n_unfinished"),
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_moved", "mb_relocated")},
        "state_results": state_results,
        "wall_s": time.perf_counter() - started,
        "training_only": True, "evaluation_manifest_opened": False,
    }


def run_all():
    OUT.mkdir(parents=True, exist_ok=True)
    states = read_selection()
    metadata = {
        "study": "mapreduce-task-level-route-opportunity",
        "training_only": True, "evaluation_manifest_opened": False,
        "training_seeds": list(SEEDS), "state_ids": [x["state_id"] for x in states],
        "source_selection_sha256": json.loads(SELECTION.read_text())["selection_sha256"],
        "paired_destinations": "saved completion_time and seeded_exploration actions",
        "policy": "completion-time router except one forced destination; F7 scheduled re-layout and mover active",
        "stop_per_branch_s": LIMIT_S,
    }
    atomic(OUT / "registration.json", metadata)
    failures = []
    for seed in SEEDS:
        group = [row for row in states if int(row["seed"]) == seed]
        control_path = OUT / f"control.s{seed}.json"
        if control_path.exists():
            control = json.loads(control_path.read_text())
            reference = json.loads((STAGE1 / f"{APP}.s{seed}.completion-time.json").read_text())
            if (control.get("completion_status") != "complete" or
                    control.get("arrival_hash") != reference.get("arrival_hash") or
                    control.get("initial_layout_hash") != reference.get("initial_layout_hash") or
                    control.get("event_hash") != event_hash_of(reference)):
                raise RuntimeError(f"saved control failed replay integrity for seed {seed}")
        else:
            try:
                control = run_cell(seed, group)
            except TimeoutError as exc:
                failure = {"seed": seed, "branch": "control", "error": str(exc)}
                failures.append(failure)
                atomic(OUT / f"control.s{seed}.incomplete.json", failure)
                print(json.dumps({"incomplete": failure}), flush=True)
                continue
            atomic(control_path, control)
            print(json.dumps({"control_done": seed, "wall_s": control["wall_s"]}), flush=True)
        for state in group:
            alternative = state["paired_nodes"]["seeded_exploration"]
            alt_path = OUT / f"{state['state_id']}.n{alternative}.json"
            if alt_path.exists():
                old = json.loads(alt_path.read_text())
                if (old.get("completion_status") != "complete" or
                        old.get("arrival_hash") != control.get("arrival_hash") or
                        old.get("initial_layout_hash") != control.get("initial_layout_hash") or
                        old.get("forced_state_id") != state["state_id"] or
                        old.get("forced_node") != alternative or old.get("forced_applied") != 1):
                    raise RuntimeError(f"saved alternative failed replay integrity for {state['state_id']}")
                continue
            try:
                row = run_cell(seed, [state], force_state=state, force_node=alternative)
            except TimeoutError as exc:
                failure = {"seed": seed, "state_id": state["state_id"],
                           "node": alternative, "error": str(exc)}
                failures.append(failure)
                atomic(OUT / f"{state['state_id']}.n{alternative}.incomplete.json", failure)
                print(json.dumps({"incomplete": failure}), flush=True)
                continue
            atomic(alt_path, row)
            print(json.dumps({"alternative_done": state["state_id"],
                              "node": alternative,
                              "task_finish_delay_s": row["state_results"][state["state_id"]]["task"]["finish_delay_from_decision_s"],
                              "request_makespan_s": row["state_results"][state["state_id"]]["request"]["makespan_from_arrival_s"],
                              "wall_s": row["wall_s"]}), flush=True)

    comparisons = []
    for state in states:
        seed = int(state["seed"])
        control = json.loads((OUT / f"control.s{seed}.json").read_text())
        node = state["paired_nodes"]["seeded_exploration"]
        alternative = json.loads((OUT / f"{state['state_id']}.n{node}.json").read_text())
        base = control["state_results"][state["state_id"]]
        alt = alternative["state_results"][state["state_id"]]
        comparisons.append({
            "state_id": state["state_id"], "seed": seed,
            "decision_s": float(state["time_s"]),
            "completion_node": int(state["paired_nodes"]["completion_time"]),
            "alternative_node": int(node),
            "task_finish_delta_s": alt["task"]["finish_delay_from_decision_s"] - base["task"]["finish_delay_from_decision_s"],
            "request_makespan_delta_s": alt["request"]["makespan_from_arrival_s"] - base["request"]["makespan_from_arrival_s"],
            "control_task": base["task"], "alternative_task": alt["task"],
            "control_request": base["request"], "alternative_request": alt["request"],
            "control_estimates": base["route_estimates"],
            "alternative_estimates": alt["route_estimates"],
            "alternative_beats_completion_time_task": (alt["task"]["finish_delay_from_decision_s"] < base["task"]["finish_delay_from_decision_s"]),
            "alternative_beats_completion_time_request": (alt["request"]["makespan_from_arrival_s"] < base["request"]["makespan_from_arrival_s"]),
        })
    result = {**metadata, "comparisons": comparisons, "failures": failures,
              "complete_comparisons": len(comparisons)}
    atomic(OUT / "summary.json", result)
    print(json.dumps({"complete": len(comparisons),
                      "alternative_better_task": sum(x["alternative_beats_completion_time_task"] for x in comparisons),
                      "alternative_better_request": sum(x["alternative_beats_completion_time_request"] for x in comparisons),
                      "mean_task_delta_s": sum(x["task_finish_delta_s"] for x in comparisons) / len(comparisons),
                      "mean_request_delta_s": sum(x["request_makespan_delta_s"] for x in comparisons) / len(comparisons)}, flush=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("run", choices=("all",))
    parser.parse_args()
    run_all()
