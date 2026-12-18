"""Descriptive, paired keep-vs-convert replays of actual accepted decisions.

Run only on the already consumed training seeds of f7-conversion-replays-v1.
The saved full gated capture is immutable; output here is compact and separate.
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

import numpy as np

from testbed.diag import conversion_recorder as recmod
from testbed.diag import conversion_replay_checks as checks
from testbed.diag import f7_conversion_replication as study
from testbed.diag import f7_node_join_bottleneck_v1 as gate

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "results/host-network/f7-conversion-replays-v1"
OUT = ROOT / "results/host-network/f7-accepted-conversions-v1"
APP = "660.map-reduce"


class AcceptedRecorder(recmod.Recorder):
    latest = None

    def __init__(self, target=None, forced_action=None):
        super().__init__(target, forced_action)
        self.accepted = []
        AcceptedRecorder.latest = self

    def __call__(self, sim, node, function, run, policy_state, scored):
        choice, forced = super().__call__(sim, node, function, run, policy_state, scored)
        pressure = gate._pressure(sim, function, node)
        maximum = max(gate._pressure(sim, f, k) for f in range(sim.F) for k in range(sim.N))
        native_accept = (pressure + gate.EPS >= maximum and bool(scored)
                         and scored[0]["gain_work_s"] > gate.EPS)
        if native_accept:
            visible = recmod.visible_state(sim, node, function, run, policy_state)
            prefix = sim._hash.hexdigest()
            state_hash = checks.signature(visible)
            import hashlib
            state_id = hashlib.sha256(f"{self.ordinal}|{prefix}|{state_hash}".encode()).hexdigest()
            self.accepted.append({"ordinal": self.ordinal, "state_id": state_id,
                "event_prefix_hash": prefix, "observable_state_hash": state_hash,
                "time_s": float(sim.now), "node": int(node),
                "donor_function": int(scored[0]["donor_function"]),
                "target_function": int(function), "request_id": int(run.req.id),
                "task": int(run.task)})
        return choice, forced


def load_capture(seed):
    path = SOURCE / f"{APP}.s{seed}.f7-node-join-bottleneck.json.gz"
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def run_with_accepted(seed, target=None, action=None):
    native = study.conversion_recorder.Recorder
    original_out = study.OUT
    try:
        study.conversion_recorder.Recorder = AcceptedRecorder
        study.OUT = OUT
        value = study.run_instrumented(seed, target, action)
        return value, AcceptedRecorder.latest.accepted
    finally:
        study.conversion_recorder.Recorder = native
        study.OUT = original_out


def validate_accepts(accepted, swaps):
    if len(accepted) != len(swaps):
        raise RuntimeError(f"accepted decision count {len(accepted)} != swaps {len(swaps)}")
    for decision, swap in zip(accepted, swaps):
        for a, b in ((decision["node"], swap["node"]),
                     (decision["donor_function"], swap["donor_function"]),
                     (decision["target_function"], swap["target_function"]),
                     (decision["request_id"], swap["queued_join_request_id"])):
            if a != b:
                raise RuntimeError("accepted decision differs from successful swap")
        if abs(decision["time_s"] - swap["time_s"]) > 1e-8:
            raise RuntimeError("accepted decision time differs from successful swap")


def enumerate_seed(seed):
    OUT.mkdir(parents=True, exist_ok=True)
    target_file = OUT / f"s{seed}.accepted.json"
    if target_file.exists():
        raise FileExistsError(target_file)
    capture = load_capture(seed)
    native, accepted = run_with_accepted(seed)
    swaps = capture["result"]["donor_policy"]["successful_swaps"]
    validate_accepts(accepted, swaps)
    for key in ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash"):
        if capture["result"]["scenario"].get(key) != native["result"]["scenario"].get(key):
            raise RuntimeError(f"native scenario parity failed: {key}")
    if capture["result"]["service_draw_hash"] != native["result"]["service_draw_hash"]:
        raise RuntimeError("native service-draw parity failed")
    deterministic = ("event_hash", "n_arrived", "n_completed", "n_unfinished",
                     "avg_makespan", "p50_makespan", "p99_makespan")
    if any(capture["result"]["metrics"][key] != native["result"]["metrics"][key]
           for key in deterministic):
        raise RuntimeError("native event hash or summary parity failed")
    if set(_request_map(capture)) != set(_request_map(native)):
        raise RuntimeError("native completed request-ID parity failed")
    payload = {"seed": seed, "native_parity": True, "accepted": accepted,
               "capture_event_hash": capture["result"]["metrics"]["event_hash"]}
    target_file.write_text(json.dumps(payload, separators=(",", ":")) + "\n")
    print(f"enumerated seed={seed} accepted={len(accepted)} parity=exact", flush=True)


def _request_map(value):
    rows = {int(row[0]): (float(row[1]), float(row[2])) for row in value["request_log"]}
    if len(rows) != len(value["request_log"]):
        raise RuntimeError("duplicate request ID")
    return rows


def _task_map(value):
    rows = {(int(row[0]), int(row[2])): row for row in value["task_trace"]}
    if len(rows) != len(value["task_trace"]):
        raise RuntimeError("duplicate task ID")
    return rows


def _summarize(ids, convert, keep, threshold):
    deltas = np.asarray([keep[i][1] - convert[i][1] for i in ids], dtype=float)
    return {"n": len(ids), "convert_p99_s": float(np.percentile([convert[i][1] for i in ids], 99)) if ids else None,
            "keep_p99_s": float(np.percentile([keep[i][1] for i in ids], 99)) if ids else None,
            "convert_mean_s": float(np.mean([convert[i][1] for i in ids])) if ids else None,
            "keep_mean_s": float(np.mean([keep[i][1] for i in ids])) if ids else None,
            "wins": int(np.count_nonzero(deltas > 1e-12)),
            "ties": int(np.count_nonzero(np.abs(deltas) <= 1e-12)),
            "losses": int(np.count_nonzero(deltas < -1e-12)),
            "seconds_saved": float(deltas[deltas > 0].sum()),
            "seconds_lost": float(-deltas[deltas < 0].sum()),
            "largest_loss_s": float(max(0.0, -deltas.min())) if len(deltas) else 0.0,
            "threshold_excess_seconds_saved": float(sum(max(0, keep[i][1]-threshold) - max(0, convert[i][1]-threshold) for i in ids))}


def _task_effects(convert, keep, functions):
    a, b = _task_map(convert), _task_map(keep)
    if a.keys() != b.keys():
        raise RuntimeError("task cohorts differ")
    by_function = {}
    def moving(value):
        rows = {}
        for rid, task, started, duration, _ in value["task_moves"]:
            rows.setdefault((int(rid), int(task)), []).append((float(started), float(duration)))
        return rows
    moves_a, moves_b = moving(convert), moving(keep)
    def pure_queue(row, moves, key):
        first, started = float(row[5]), float(row[6])
        moving_s = sum(duration for when, duration in moves.get(key, []) if first <= when < started)
        if started - first - moving_s < -1e-8:
            raise RuntimeError("pre-start move duration exceeds queue-to-start time")
        return max(0.0, started-first-moving_s)
    for key, row in a.items():
        other = b[key]
        f = int(functions[key[1]])
        entry = by_function.setdefault(str(f), {"task_count": 0, "queue_wait_delta_sum_s": 0.0,
                                                "move_wait_delta_sum_s": 0.0,
                                                "task_finish_delta_sum_s": 0.0})
        entry["task_count"] += 1
        entry["queue_wait_delta_sum_s"] += pure_queue(other, moves_b, key) - pure_queue(row, moves_a, key)
        move_a = float(row[6])-float(row[5])-pure_queue(row, moves_a, key)
        move_b = float(other[6])-float(other[5])-pure_queue(other, moves_b, key)
        entry["move_wait_delta_sum_s"] += move_b-move_a
        entry["task_finish_delta_sum_s"] += float(other[7])-float(row[7])
    return by_function


def compare(seed, decision, capture, keep):
    convert = _request_map(capture)
    alternative = _request_map(keep)
    if convert.keys() != alternative.keys():
        raise RuntimeError("request cohorts differ")
    ids = sorted(convert)
    t = float(decision["time_s"])
    snap_a = next((s for s in capture["result"]["layout_snapshots"] if s["time_s"] > t+1e-8), None)
    snap_b = next((s for s in keep["result"]["layout_snapshots"] if s["time_s"] > t+1e-8), None)
    if (snap_a is None) != (snap_b is None) or (snap_a and snap_a["time_s"] != snap_b["time_s"]):
        raise RuntimeError("next scheduled re-layout differs between branches")
    next_t = float(snap_a["time_s"]) if snap_a else None
    before = sum(1 for arrival, _ in convert.values() if t-30 <= arrival < t)
    after = sum(1 for arrival, _ in convert.values() if t <= arrival < t+30)
    burst = after >= 10 and after >= 1.5 * before
    pre = [i for i in ids if next_t is not None and t <= convert[i][0] < next_t]
    post = [i for i in ids if next_t is not None and convert[i][0] >= next_t]
    sc, _, _ = study.checked_scenario(seed)
    functions = sc.workflows[0].ft
    donor = int(decision["donor_function"])
    queued = int(decision["request_id"])
    donor_ids = {int(row[0]) for row in capture["task_trace"] if int(functions[int(row[2])]) == donor}
    shuffle_ids = {int(row[0]) for row in capture["task_trace"] if int(functions[int(row[2])]) == int(decision["target_function"])}
    donor_later = {int(row[0]) for row in capture["task_trace"]
                   if int(functions[int(row[2])]) == donor and float(row[5]) >= t}
    shuffle_later = {int(row[0]) for row in capture["task_trace"]
                     if int(functions[int(row[2])]) == int(decision["target_function"]) and float(row[5]) >= t}
    threshold = json.loads((SOURCE / "training-tail-threshold.json").read_text())["threshold_s"]
    groups = {"all": ids, "queued_join": [queued], "donor_task": sorted(donor_ids),
              "donor_task_queued_later": sorted(donor_later),
              "shuffle_task": sorted(shuffle_ids), "shuffle_task_queued_later": sorted(shuffle_later),
              "other": sorted(set(ids)-donor_later-shuffle_later),
              "before_next_relayout": pre, "after_next_relayout": post}
    k, f = decision["node"], decision["target_function"]
    delta_target = (snap_a["layout_node_by_function"][k][f] - snap_b["layout_node_by_function"][k][f]) if snap_a else None
    delta_donor = (snap_a["layout_node_by_function"][k][donor] - snap_b["layout_node_by_function"][k][donor]) if snap_a else None
    row = {"seed": seed, "ordinal": decision["ordinal"], "state_id": decision["state_id"],
           "time_s": t, "node": k, "donor_function": donor, "target_function": f,
           "queued_request_id": queued, "next_relayout_s": next_t,
           "seconds_to_relayout": next_t-t if next_t is not None else None,
           "near_relayout": next_t is not None and next_t-t <= 10,
           "arrivals_30s_before": before, "arrivals_30s_after": after, "pre_burst": burst,
           "target_replica_delta_after_relayout": delta_target,
           "donor_replica_delta_after_relayout": delta_donor,
           "target_advantage_survives": delta_target is not None and delta_target > 0,
           "groups": {name: _summarize(g, convert, alternative, threshold) for name, g in groups.items()},
           "task_effects": _task_effects(capture, keep, functions),
           "convert_moves": capture["result"]["metrics"]["n_moved"],
           "keep_moves": keep["result"]["metrics"]["n_moved"],
           "convert_cold_starts": capture["result"]["metrics"]["cold_starts"],
           "keep_cold_starts": keep["result"]["metrics"]["cold_starts"],
           "convert_cross_host_mb": capture["result"]["resources"].get("cross_host_mb"),
           "keep_cross_host_mb": keep["result"]["resources"].get("cross_host_mb"),
           "convert_swaps": len(capture["result"]["donor_policy"]["successful_swaps"]),
           "keep_swaps": len(keep["result"]["donor_policy"]["successful_swaps"]),
           "integrity": "prefix,state,scenario,draws,complete-ids,one-forced-action,feasibility passed"}
    return row, [[i, convert[i][0], convert[i][1], alternative[i][1]] for i in ids]


def replay(seed, ordinal):
    meta = json.loads((OUT / f"s{seed}.accepted.json").read_text())
    decision = next(x for x in meta["accepted"] if x["ordinal"] == ordinal)
    target = OUT / f"s{seed}.o{ordinal}.summary.json"
    detail = OUT / f"s{seed}.o{ordinal}.requests.json.gz"
    if target.exists() or detail.exists():
        raise FileExistsError("refusing to overwrite an existing replay")
    capture = load_capture(seed)
    keep, _ = run_with_accepted(seed, decision, "keep")
    checks.check_replay(study.comparable(capture, decision),
                        study.comparable(keep, keep["replayed_decision"], forced=True))
    row, requests = compare(seed, decision, capture, keep)
    with gzip.open(detail, "wt") as stream:
        json.dump(requests, stream, separators=(",", ":"))
    target.write_text(json.dumps(row, separators=(",", ":")) + "\n")
    print(f"replayed seed={seed} ordinal={ordinal} delta_p99={row['groups']['all']['keep_p99_s']-row['groups']['all']['convert_p99_s']:.4f}s", flush=True)


def batch(seed):
    meta_path = OUT / f"s{seed}.accepted.json"
    if not meta_path.exists():
        subprocess.run([sys.executable, "-m", "testbed.diag.f7_accepted_conversion_replay",
                        "enumerate", "--seed", str(seed)], check=True)
    meta = json.loads(meta_path.read_text())
    if not meta.get("native_parity"):
        raise RuntimeError("native capture parity gate did not pass")
    for decision in meta["accepted"]:
        ordinal = int(decision["ordinal"])
        summary = OUT / f"s{seed}.o{ordinal}.summary.json"
        requests = OUT / f"s{seed}.o{ordinal}.requests.json.gz"
        if summary.exists() and requests.exists():
            continue
        if summary.exists() or requests.exists():
            raise RuntimeError(f"partial replay output needs review: {seed}/{ordinal}")
        subprocess.run([sys.executable, "-m", "testbed.diag.f7_accepted_conversion_replay",
                        "replay", "--seed", str(seed), "--ordinal", str(ordinal)], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("enumerate", "replay", "batch"))
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--ordinal", type=int)
    args = parser.parse_args()
    if args.seed not in [x["seed"] for x in study.reservation()["training"]]:
        raise SystemExit("only consumed training seeds are allowed")
    def timeout(*_):
        raise TimeoutError("45-minute diagnostic cell limit")
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(2700)
    try:
        if args.command == "enumerate":
            enumerate_seed(args.seed)
        elif args.command == "replay":
            if args.ordinal is None:
                raise SystemExit("replay needs --ordinal")
            replay(args.seed, args.ordinal)
        else:
            signal.alarm(0)  # each child cell owns its 45-minute limit
            batch(args.seed)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
