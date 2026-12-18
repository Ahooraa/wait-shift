"""Capture training-only decision states and generate verified route labels.

The evaluation reservation is never opened by this script.  The selection
subcommand reads decision-state JSONL only; branch outcomes are read only after
the selection manifest has been frozen.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import signal
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.projected_router import CompletionTimeRouter
from testbed import frozen_live
from testbed.diag.completion_time_router_compare import same_control
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario

OUT = ROOT / "results/host-network/completion-time-router-v1/stage2"
STAGE1 = OUT.parent / "stage1"
TRAIN_MANIFEST = OUT.parent / "training-seed-reservation.json"
APPS = ("690.ml", "660.map-reduce")
HALVES = (("early", 60.0, 510.0), ("late", 510.0, 960.0))
KINDS = ("root", "late_bind")
MAX_STATES_PER_STRATUM = 1
MAX_ACTIONS_PER_STATE = 4
WALL_LIMIT_S = 1800


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def digest_json(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"),
                     allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def timeout(*_):
    raise TimeoutError("same-state completion-router branch exceeded 30 minutes")


class StateSampler:
    """Keep only the max forecast-spread decision in each registered stratum."""

    def __init__(self, app, seed):
        self.app, self.seed = app, int(seed)
        self.best = {}

    def __call__(self, row):
        now = float(row["time_s"])
        half = next((name for name, lo, hi in HALVES if lo <= now < hi), None)
        if half is None or row["kind"] not in KINDS or len(row["candidates"]) < 3:
            return
        finishes = [float(c["projected_finish_s"]) for c in row["candidates"]]
        spread = max(finishes) - min(finishes)
        key = (row["kind"], half)
        rank = (-spread, now, int(row["request"]), int(row["task"]))
        old = self.best.get(key)
        if old is None or rank < old[0]:
            saved = dict(row)
            saved.update(app=self.app, seed=self.seed, half=half,
                         projected_completion_spread_s=float(spread))
            self.best[key] = (rank, saved)

    def rows(self):
        return [self.best[key][1] for key in sorted(self.best)]


def reservation():
    if not TRAIN_MANIFEST.is_file():
        raise FileNotFoundError("training seed reservation is missing")
    value = json.loads(TRAIN_MANIFEST.read_text())
    if value.get("study") != "completion-time-router-v1-training" or value.get("only_training") is not True:
        raise RuntimeError("refusing to read a non-training reservation")
    return value


def scenario_for(app, seed):
    res = reservation()
    expected = next((x for x in res["segments"][str(seed)] if x["app"] == app), None)
    if expected is None:
        raise ValueError(f"{app}.s{seed} is not a reserved training cell")
    sc, sampler, initial = scenario(app, int(seed))
    if (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"])) != (
            int(expected["trace_row"]), int(expected["trace_offset_min"])):
        raise RuntimeError("scenario differs from training-only reservation")
    return sc, sampler, initial, expected


def build_sim(sc, initial, seed, sampler):
    sim, _ = frozen_live.build(sc, initial, int(seed), arm="frozen7",
                               warmup=60.0, duration=960.0,
                               exec_sampler=sampler, drain_factor=600.0 / 960.0)
    sim.track_res = True
    return sim


def run_capture(app, seed):
    state_path = OUT / "captures" / f"{app}.s{seed}.jsonl"
    meta_path = OUT / "captures" / f"{app}.s{seed}.meta.json"
    if state_path.exists() or meta_path.exists():
        raise FileExistsError(f"capture output already exists: {app}.s{seed}")
    sc, sampler, initial, seg = scenario_for(app, seed)
    initial_hash = hashlib.sha256(initial.tobytes()).hexdigest()
    arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    sampler_states = StateSampler(app, seed)
    router = CompletionTimeRouter(on_decision=sampler_states,
                                  include_f7_candidate=True)
    sim = build_sim(sc, initial, seed, sampler)
    sim.dispatcher = router.roots
    sim.router_policy = router
    heartbeat = OUT / "heartbeats" / f"capture-{app}.s{seed}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(WALL_LIMIT_S)
    t0 = time.perf_counter()
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError("capture trajectory did not complete")
    rows = sampler_states.rows()
    reference_path = STAGE1 / f"{app}.s{seed}.completion-time.json"
    reference = json.loads(reference_path.read_text())
    actual = {
        "arrival_hash": arrival_hash,
        "initial_layout_hash": initial_hash,
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
            "n_completed", "n_unfinished", "cold_starts", "n_moved",
            "same_node_mb", "same_host_mb", "cross_host_mb",
            "mb_relocated", "event_hash")},
        "resources": raw.get("resources"),
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
    }
    if not same_control(reference, {**reference, **actual}):
        raise RuntimeError("state-capture rollout differs from the Stage 1 CT reference")
    # The candidate-state file contains decision metadata only; it is the sole
    # input to action-panel selection and contains no run outcome metrics.
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(state_path) + ".tmp")
    with tmp.open("w") as stream:
        for row in rows:
            stream.write(json.dumps(row, separators=(",", ":"), allow_nan=False) + "\n")
    tmp.replace(state_path)
    meta = {
        "study": "completion-time-router-v1-stage2-capture",
        "app": app, "seed": int(seed), "trace_row": int(seg["trace_row"]),
        "trace_offset_min": int(seg["trace_offset_min"]),
        "arrival_hash": arrival_hash, "initial_layout_hash": initial_hash,
        "event_hash": raw.get("event_hash"), "matches_stage1_reference": True,
        "strata_captured": len(rows), "strata_expected_max": 4,
        "router_stats": router.stats(), "wall_s": time.perf_counter() - t0,
        "selection_used_outcomes": False,
    }
    atomic(meta_path, meta)
    print(json.dumps({"captured": f"{app}.s{seed}", "strata": len(rows),
                      "event_hash_matches": True, "wall_s": meta["wall_s"]}), flush=True)


def load_capture_rows():
    res = reservation()
    rows = []
    missing = []
    for seed in map(int, res["seeds"]):
        for app in APPS:
            path = OUT / "captures" / f"{app}.s{seed}.jsonl"
            if not path.is_file():
                missing.append(f"{app}.s{seed}")
                continue
            for line in path.read_text().splitlines():
                if line:
                    rows.append(json.loads(line))
    if missing:
        raise RuntimeError("missing training captures: " + ", ".join(missing))
    return rows


def seeded_alternative(nodes, excluded, key):
    pool = sorted(set(map(int, nodes)) - set(map(int, excluded)))
    if not pool:
        return None
    seed = int.from_bytes(hashlib.sha256(key.encode()).digest()[:8], "big")
    return int(np.random.default_rng(seed).choice(pool))


def freeze_selection():
    path = OUT / "selection.json"
    if path.exists():
        raise FileExistsError(f"frozen selection already exists: {path}")
    rows = load_capture_rows()
    frozen = []
    seen = set()
    for row in rows:
        key = (row["app"], int(row["seed"]), row["kind"], row["half"])
        if key in seen:
            raise RuntimeError(f"duplicate state stratum: {key}")
        seen.add(key)
        by_node = {int(c["node"]): c for c in row["candidates"]}
        candidates = sorted(by_node)
        completion = int(row["completion_node"])
        f7_node = row.get("f7_candidate_node")
        if f7_node is not None and int(f7_node) not in by_node:
            raise RuntimeError("offline F7 choice is not in the captured feasible set")
        min_transfer = min(candidates, key=lambda n: (float(by_node[n]["transfer_s"]), n))
        roles = {}

        def add(node, role):
            if node is None:
                return
            node = int(node)
            roles.setdefault(node, []).append(role)

        add(completion, "completion_time")
        add(f7_node, "offline_f7")
        add(min_transfer, "minimum_transfer")
        alt = seeded_alternative(
            candidates, {completion, f7_node, min_transfer},
            f"{row['app']}|{row['seed']}|{row['kind']}|{row['request']}|{row['task']}")
        # If min-transfer duplicated a reference choice, ensure the panel still
        # contains an exploratory action outside both reference actions.
        if alt is None:
            alt = seeded_alternative(candidates, {completion, f7_node},
                                     f"explore|{row['app']}|{row['seed']}|{row['kind']}|{row['request']}|{row['task']}")
        add(alt, "seeded_exploration")
        actions = [{"node": node, "roles": action_roles,
                    "features": by_node[node]}
                   for node, action_roles in sorted(roles.items())]
        if len(actions) > MAX_ACTIONS_PER_STATE:
            raise RuntimeError("action panel exceeds registered size")
        if len(candidates) >= 3 and any(n not in {completion, f7_node} for n in candidates):
            if not any(a["node"] not in {completion, f7_node} for a in actions):
                raise RuntimeError("panel lacks a non-F7/non-completion alternative")
        state = {k: row[k] for k in (
            "app", "seed", "kind", "half", "request", "task", "time_s",
            "arrival_time_s", "event_prefix_sha256", "candidate_nodes",
            "completion_node", "f7_candidate_node", "function", "source",
            "chosen_node", "projected_completion_spread_s", "candidates")}
        state["state_id"] = (f"{row['app']}.s{row['seed']}.{row['kind']}."
                             f"{row['half']}.r{row['request']}.t{row['task']}")
        state["actions"] = actions
        state["selection_rule"] = "largest decision-time projected-finish spread in app/seed/kind/time-half stratum; stable chronological/request/task tie-break"
        frozen.append(state)
    frozen.sort(key=lambda r: (r["app"], int(r["seed"]), r["kind"], r["half"]))
    payload = {
        "study": "completion-time-router-v1-stage2-selection",
        "training_only": True,
        "seeds": list(map(int, reservation()["seeds"])),
        "apps": list(APPS), "max_states": 32,
        "states_per_stratum": MAX_STATES_PER_STRATUM,
        "max_actions_per_state": MAX_ACTIONS_PER_STATE,
        "max_alternative_branches": 96,
        "captured_state_count": len(frozen),
        "captured_input_hashes": {
            f"{app}.s{seed}": hashlib.sha256(
                (OUT / "captures" / f"{app}.s{seed}.jsonl").read_bytes()).hexdigest()
            for seed in map(int, reservation()["seeds"]) for app in APPS},
        "selection_read_outcome_fields": False,
        "states": frozen,
    }
    payload["selection_sha256"] = digest_json(payload)
    atomic(path, payload)
    print(json.dumps({"frozen_selection": len(frozen),
                      "branch_jobs": sum(sum(a["node"] != row["completion_node"]
                                               for a in row["actions"])
                                          for row in frozen),
                      "selection_sha256": payload["selection_sha256"]}), flush=True)


def branch_jobs(selection):
    jobs = []
    for state in selection["states"]:
        for action in state["actions"]:
            if int(action["node"]) == int(state["completion_node"]):
                continue
            jobs.append((state, action))
    return jobs


def run_branch(index):
    selection_path = OUT / "selection.json"
    if not selection_path.is_file():
        raise FileNotFoundError("selection must be frozen before outcome branches")
    selection = json.loads(selection_path.read_text())
    expected_digest = selection.pop("selection_sha256", None)
    if expected_digest != digest_json(selection):
        raise RuntimeError("frozen selection checksum mismatch")
    selection["selection_sha256"] = expected_digest
    if selection.get("training_only") is not True:
        raise RuntimeError("refusing branches without training-only selection")
    jobs = branch_jobs(selection)
    if not 0 <= int(index) < len(jobs):
        raise IndexError(f"branch index {index} outside 0..{len(jobs)-1}")
    state, action = jobs[int(index)]
    label = f"{state['state_id']}.n{action['node']}"
    result_path = OUT / "branches" / f"{label}.json"
    if result_path.exists():
        print(json.dumps({"already_finished": label}), flush=True)
        return
    app, seed = state["app"], int(state["seed"])
    sc, sampler, initial, seg = scenario_for(app, seed)
    initial_hash = hashlib.sha256(initial.tobytes()).hexdigest()
    arrivals_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    capture_meta = json.loads((OUT / "captures" / f"{app}.s{seed}.meta.json").read_text())
    if capture_meta["initial_layout_hash"] != initial_hash or capture_meta["arrival_hash"] != arrivals_hash:
        raise RuntimeError("branch scenario differs from frozen training capture")
    forced = {k: state[k] for k in (
        "kind", "request", "task", "time_s", "event_prefix_sha256",
        "candidate_nodes", "completion_node")}
    router = CompletionTimeRouter(forced_decision=forced, forced_node=int(action["node"]))
    sim = build_sim(sc, initial, seed, sampler)
    sim.dispatcher = router.roots
    sim.router_policy = router
    heartbeat = OUT / "heartbeats" / f"branch-{index}-{label}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(WALL_LIMIT_S)
    t0 = time.perf_counter()
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if router.forced_applied != 1:
        raise RuntimeError(f"forced action applied {router.forced_applied} times")
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError("counterfactual branch did not complete")
    ref_path = STAGE1 / f"{app}.s{seed}.completion-time.json"
    ref = json.loads(ref_path.read_text())
    base = ref["metrics"]
    mean = float(raw["avg_makespan"])
    p99 = float(raw["p99_makespan"])
    base_mean, base_p99 = float(base["avg_makespan"]), float(base["p99_makespan"])
    log_mean = math.log(mean / base_mean)
    log_p99 = math.log(p99 / base_p99)
    outcome = {
        "study": "completion-time-router-v1-stage2-branch",
        "training_only": True, "selection_sha256": expected_digest,
        "branch_index": int(index), "branch_id": label,
        "app": app, "seed": seed, "state_id": state["state_id"],
        "target": forced, "forced_node": int(action["node"]),
        "action_roles": action["roles"], "forced_applied": router.forced_applied,
        "arrival_hash": arrivals_hash, "initial_layout_hash": initial_hash,
        "trace_row": int(seg["trace_row"]),
        "trace_offset_min": int(seg["trace_offset_min"]),
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
            "n_completed", "n_unfinished", "same_node_mb", "same_host_mb",
            "cross_host_mb", "mb_relocated", "event_hash")},
        "resources": raw.get("resources"),
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "n_moved", "adjust_ms_p95", "plan_ms_p95")},
        "reference_completion_time": {"mean": base_mean, "p99": base_p99,
                                      "event_hash": base.get("event_hash")},
        "targets": {"log_mean_ratio": log_mean, "log_p99_ratio": log_p99,
                    "joint_win": bool(log_mean < 0 and log_p99 < 0)},
        "router_stats": router.stats(),
        "wall_s": time.perf_counter() - t0,
    }
    atomic(result_path, outcome)
    print(json.dumps({"branch_done": label,
                      "mean_s": mean, "p99_s": p99,
                      "log_mean_ratio": log_mean, "log_p99_ratio": log_p99,
                      "wall_s": outcome["wall_s"]}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    cap = sub.add_parser("capture")
    cap.add_argument("--cell", nargs=2, metavar=("APP", "SEED"), required=True)
    sub.add_parser("freeze-selection")
    ls = sub.add_parser("list-branches")
    br = sub.add_parser("branch")
    br.add_argument("--index", type=int, required=True)
    args = parser.parse_args()
    if args.command == "capture":
        app, seed = args.cell[0], int(args.cell[1])
        if app not in APPS:
            raise ValueError(f"app must be one of {APPS}")
        run_capture(app, seed)
    elif args.command == "freeze-selection":
        freeze_selection()
    elif args.command == "list-branches":
        selection = json.loads((OUT / "selection.json").read_text())
        expected = selection.pop("selection_sha256", None)
        if expected != digest_json(selection):
            raise RuntimeError("selection checksum mismatch")
        selection["selection_sha256"] = expected
        for i, (state, action) in enumerate(branch_jobs(selection)):
            print(json.dumps({"index": i, "state_id": state["state_id"],
                              "node": action["node"], "roles": action["roles"]}))
    else:
        run_branch(args.index)


if __name__ == "__main__":
    main()
