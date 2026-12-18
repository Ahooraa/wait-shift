"""Capture and replay the registered MapReduce conversion study."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import gzip
import json
from pathlib import Path
import signal
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from testbed.diag import conversion_capture_policy, conversion_recorder
from testbed.diag import conversion_replay_checks
from testbed.diag import f7_donor_swap as donor
from testbed.diag import f7_node_join_bottleneck_v1 as gate
from testbed.diag import f7_node_join_capacity as node_join

OUT = ROOT / "results/host-network/f7-conversion-replays-v1"
RESERVATION = OUT / "trace-reservation.json"
FREEZE = OUT / "implementation-frozen.json"
THRESHOLD = OUT / "training-tail-threshold.json"
ARMS = ("f7", "f7-node-join", "f7-node-join-bottleneck")
APP = "660.map-reduce"


def json_default(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(f"not JSON serializable: {type(value).__name__}")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reservation():
    data = json.loads(RESERVATION.read_text())
    if data.get("study") != "f7-conversion-replays-v1" or not data.get("metadata_only"):
        raise RuntimeError("invalid reservation")
    return data


def paths():
    names = list(gate.SOURCE_FILES) + [
        "testbed/diag/f7_conversion_replication.py", "testbed/diag/conversion_recorder.py",
        "testbed/diag/conversion_capture_policy.py", "testbed/diag/conversion_replay_checks.py",
        "testbed/diag/reserve_f7_conversion_replays.py", "testbed/diag/audit_conversion_trace_metadata.py",
        "knowledge/synthesis/f7-conversion-replication-replays.md"]
    return {name: sha(ROOT / name) for name in sorted(set(names))}


def freeze():
    gate.verify_frozen()
    audit_path = OUT / "historical-metadata-audit.json"
    audit = json.loads(audit_path.read_text())
    if audit["failures"] or audit["confirmed_conflicts"]:
        raise RuntimeError("historical metadata audit has unresolved failures or conflicts")
    existing = list(OUT.glob("660.map-reduce.s*.json*"))
    if existing or FREEZE.exists():
        raise RuntimeError("refusing to freeze over existing study results or freeze")
    data = {"reservation_sha256": sha(RESERVATION), "source_sha256": paths(),
            "historical_metadata_audit_sha256": sha(audit_path),
            "prior_freeze_sha256": sha(gate.FROZEN), "created_before_outcome_runs": True}
    FREEZE.write_text(json.dumps(data, indent=2) + "\n")
    print("freeze recorded", flush=True)


def verify():
    data = json.loads(FREEZE.read_text())
    if not data.get("created_before_outcome_runs") or data["reservation_sha256"] != sha(RESERVATION):
        raise RuntimeError("invalid freeze or changed reservation")
    if data["historical_metadata_audit_sha256"] != sha(OUT / "historical-metadata-audit.json"):
        raise RuntimeError("historical metadata audit changed")
    if data["source_sha256"] != paths() or data["prior_freeze_sha256"] != sha(gate.FROZEN):
        raise RuntimeError("frozen sources changed")
    gate.verify_frozen()


def attach_trace(sim):
    sim.trace = {"tasks": [], "reqs": []}
    transfers = []
    inflight = {}
    sim._observable_inflight = inflight
    native_at = sim._at
    def traced_at(t, kind, a=None, b=None, c=None):
        if kind in ("state", "enqueue") and a is not None:
            req = a if kind == "state" else getattr(a, "req", None)
            task = b if kind == "state" else getattr(a, "task", None)
            entries = sim.__dict__.get("_xl", [])
            count = 1 if kind == "state" else len(getattr(a, "sizes", ()))
            if req is not None and task is not None:
                key = (kind, int(req.id), int(task), float(t))
                inflight.setdefault(key, []).append({"request_id": int(req.id), "task": int(task),
                    "kind": kind, "start_s": float(sim.now),
                    "states": [list(x) for x in entries[-count:]] if count else []})
            if req is not None and task is not None and sim.in_window(req.t_arr) and count:
                transfers.append({"request_id": int(req.id), "task": int(task), "kind": kind,
                                  "start_s": float(sim.now), "end_s": float(t),
                                  "states": [list(x) for x in entries[-count:]]})
        return native_at(t, kind, a, b, c)
    sim._at = traced_at
    native_state, native_enqueue = sim._ev_state, sim._ev_enqueue
    def finish(kind, req, task):
        key = (kind, int(req.id), int(task), float(sim.now))
        records = inflight.get(key)
        if records:
            records.pop(0)
            if not records:
                del inflight[key]
    def traced_state(req, task, c):
        finish("state", req, task)
        return native_state(req, task, c)
    def traced_enqueue(run, node, c):
        finish("enqueue", run.req, run.task)
        return native_enqueue(run, node, c)
    sim._ev_state, sim._ev_enqueue = traced_state, traced_enqueue
    return transfers


def checked_scenario(seed):
    entry = next((x for x in reservation()["training"] if x["seed"] == seed), None)
    if entry is None:
        raise ValueError("seed is outside the training split")
    sc, sampler, initial = donor.scenario(seed)
    if (sc.meta["trace_row"], sc.meta["trace_offset_min"]) != (entry["trace_row"], entry["trace_offset_min"]):
        raise RuntimeError("reserved trace mismatch")
    return sc, sampler, initial


def run_instrumented(seed, target=None, forced_action=None, *, pilot=False):
    recorder = conversion_recorder.Recorder(target, forced_action)
    original_scenario = donor.scenario
    original_install = donor.install_donor_policy
    original_systems = donor.controller_check.systems
    original_out = donor.OUT
    holder = {}
    def install(sim):
        sim._conversion_decision_hook = recorder
        return conversion_capture_policy.install_capture_policy(sim)
    def systems(arm):
        builder, warmup, cls = original_systems(arm)
        def capture_builder(*args, **kwargs):
            sim, adj = builder(*args, **kwargs)
            holder["transfers"] = attach_trace(sim)
            holder["sim"] = sim
            return sim, adj
        return capture_builder, warmup, cls
    def scenario(requested):
        return original_scenario(requested) if pilot else checked_scenario_direct(requested, original_scenario)
    donor.scenario = scenario
    donor.install_donor_policy = install
    donor.controller_check.systems = systems
    donor.OUT = OUT
    try:
        result = donor.run_arm(seed, "f7-donor")
        sim = holder["sim"]
        if target is not None and recorder.forced_action_count != 1:
            raise RuntimeError("forced decision was not reached exactly once")
        return {"result": result, "selected": recorder.selected, "counts": recorder.counts,
                "forced_action_count": recorder.forced_action_count,
                "replayed_decision": recorder.replayed_decision,
                "request_log": sim.request_log, "task_trace": sim.trace["tasks"],
                "task_moves": sim.trace.get("moves", []), "transfers": holder["transfers"]}
    finally:
        donor.scenario = original_scenario
        donor.install_donor_policy = original_install
        donor.controller_check.systems = original_systems
        donor.OUT = original_out


def checked_scenario_direct(seed, scenario):
    entry = next((x for x in reservation()["training"] if x["seed"] == seed), None)
    if entry is None:
        raise ValueError("seed is outside the training split")
    sc, sampler, initial = scenario(seed)
    if (sc.meta["trace_row"], sc.meta["trace_offset_min"]) != (entry["trace_row"], entry["trace_offset_min"]):
        raise RuntimeError("reserved trace mismatch")
    return sc, sampler, initial


def run_reference(seed, arm, *, pilot=False):
    original_systems = donor.controller_check.systems
    native_scenario = donor.scenario
    holder = {}
    def systems(name):
        builder, warmup, cls = original_systems(name)
        def capture_builder(*args, **kwargs):
            sim, adj = builder(*args, **kwargs)
            holder["transfers"] = attach_trace(sim)
            holder["sim"] = sim
            return sim, adj
        return capture_builder, warmup, cls
    donor.controller_check.systems = systems
    donor.scenario = (native_scenario if pilot else lambda s: checked_scenario_direct(s, native_scenario))
    try:
        result = donor.run_arm(seed, "f7") if arm == "f7" else node_join._run_predictor(seed)
        return {"result": result, "request_log": holder["sim"].request_log,
                "task_trace": holder["sim"].trace["tasks"],
                "task_moves": holder["sim"].trace.get("moves", []), "transfers": holder["transfers"]}
    finally:
        donor.controller_check.systems = original_systems
        donor.scenario = native_scenario


def run_cell(seed, arm):
    verify()
    output = OUT / f"{APP}.s{seed}.{arm}.json.gz"
    if output.exists():
        raise RuntimeError(f"refusing to overwrite {output}")
    status = OUT / "cell-status" / f"{APP}.s{seed}.{arm}.json"
    status.parent.mkdir(exist_ok=True)
    if status.exists():
        raise RuntimeError(f"existing cell status requires review: {status}")
    status.write_text(json.dumps({"seed": seed, "arm": arm, "state": "running",
                                  "started_epoch_s": time.time()}) + "\n")
    def timeout(_signum, _frame):
        raise TimeoutError("registered 45-minute cell limit")
    old_handler = signal.signal(signal.SIGALRM, timeout)
    signal.alarm(2700)
    started = time.monotonic()
    donor.OUT = OUT
    try:
        if arm == "f7-node-join-bottleneck":
            value = run_instrumented(seed)
        else:
            value = run_reference(seed, arm)
        value["study"] = "f7-conversion-replays-v1"
        value["seed"] = seed
        value["arm"] = arm
        value["freeze_sha256"] = sha(FREEZE)
        value["wall_s"] = time.monotonic() - started
        temp = output.with_suffix(".gz.tmp")
        with gzip.open(temp, "wt", encoding="utf-8") as stream:
            json.dump(value, stream, allow_nan=False, default=json_default, separators=(",", ":"))
            stream.write("\n")
        temp.replace(output)
        status.write_text(json.dumps({"seed": seed, "arm": arm, "state": "complete",
                                      "wall_s": value["wall_s"]}) + "\n")
        print(f"completed {seed} {arm}", flush=True)
        return str(output)
    except BaseException as exc:
        status.write_text(json.dumps({"seed": seed, "arm": arm, "state": "failed",
                                      "error": f"{type(exc).__name__}: {exc}"}) + "\n")
        raise
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)


def comparable(value, decision, forced=False):
    result = value["result"]
    metrics = {k: result["metrics"][k] for k in ("event_hash", "n_arrived", "n_completed",
                                                    "n_unfinished", "avg_makespan", "p50_makespan",
                                                    "p99_makespan")}
    return {"scenario": result["scenario"], "decision": decision,
            "service_draw_hash": result["service_draw_hash"],
            "n_unfinished": metrics["n_unfinished"],
            "completed_request_ids": [int(row[0]) for row in value["request_log"]],
            "invariants_passed": True, "event_hash": metrics["event_hash"], "metrics": metrics,
            "forced_action_count": value["forced_action_count"], "forced_action_feasible": forced}


def run_replay(seed, stratum, action):
    verify()
    threshold = json.loads(THRESHOLD.read_text())
    if threshold.get("freeze_sha256") != sha(FREEZE):
        raise RuntimeError("training tail threshold was not frozen for this implementation")
    with gzip.open(OUT / f"{APP}.s{seed}.f7-node-join-bottleneck.json.gz", "rt") as stream:
        capture = json.load(stream)
    decision = capture["selected"][stratum]
    baseline = comparable(capture, decision)
    replay_dir = OUT / "replays"
    replay_dir.mkdir(exist_ok=True)
    control = replay_dir / f"{APP}.s{seed}.{stratum.replace(':', '-')}.native.json.gz"
    if action != "native" and not control.exists():
        raise RuntimeError("native replay parity control must pass before forced actions")
    if action == "native":
        replay = run_instrumented(seed)
        observed = comparable(replay, replay["selected"][stratum])
        conversion_replay_checks.check_replay(baseline, observed, parity=True)
    else:
        replay = run_instrumented(seed, decision, action)
        observed = comparable(replay, replay["replayed_decision"], forced=True)
        conversion_replay_checks.check_replay(baseline, observed)
    path = replay_dir / f"{APP}.s{seed}.{stratum.replace(':', '-')}.{action}.json.gz"
    if path.exists():
        raise RuntimeError(f"refusing to overwrite {path}")
    with gzip.open(path, "xt", encoding="utf-8") as stream:
        json.dump(replay, stream, allow_nan=False, default=json_default, separators=(",", ":"))
        stream.write("\n")
    print("replay matched", seed, stratum, action, flush=True)


def replay_state(seed, stratum, donors):
    def replay_timeout(_signum, _frame):
        raise TimeoutError("registered 45-minute replay limit")
    old_handler = signal.signal(signal.SIGALRM, replay_timeout)
    try:
        for action in ("native", "keep", *donors):
            signal.alarm(2700)
            try:
                run_replay(seed, stratum, action)
            finally:
                signal.alarm(0)
    finally:
        signal.signal(signal.SIGALRM, old_handler)


def compare_replays(seed, stratum, action):
    verify()
    threshold = json.loads(THRESHOLD.read_text())
    if threshold.get("freeze_sha256") != sha(FREEZE):
        raise RuntimeError("training tail threshold freeze mismatch")
    directory = OUT / "replays"
    prefix = f"{APP}.s{seed}.{stratum.replace(':', '-')}"
    with gzip.open(directory / f"{prefix}.keep.json.gz", "rt") as stream:
        keep = json.load(stream)
    with gzip.open(directory / f"{prefix}.{action}.json.gz", "rt") as stream:
        branch = json.load(stream)
    a = {int(row[0]): float(row[2]) for row in keep["request_log"]}
    b = {int(row[0]): float(row[2]) for row in branch["request_log"]}
    if len(a) != len(keep["request_log"]) or len(b) != len(branch["request_log"]) or a.keys() != b.keys():
        raise RuntimeError("request cohort mismatch")
    sc, _, _ = checked_scenario(seed)
    functions = sc.workflows[0].ft
    tasks_a = {(int(row[0]), int(row[2])): row for row in keep["task_trace"]}
    tasks_b = {(int(row[0]), int(row[2])): row for row in branch["task_trace"]}
    if len(tasks_a) != len(keep["task_trace"]) or len(tasks_b) != len(branch["task_trace"]) or tasks_a.keys() != tasks_b.keys():
        raise RuntimeError("task identity mismatch")
    per_function = {}
    donor_requests = set()
    def move_delays(value):
        moves = {}
        for rid, task, started, duration, _ in value["task_moves"]:
            moves.setdefault((int(rid), int(task)), []).append((float(started), float(duration)))
        return moves
    moves_a, moves_b = move_delays(keep), move_delays(branch)
    def queue_wait(row, moves, key):
        first, started = float(row[5]), float(row[6])
        moving = sum(delay for when, delay in moves.get(key, []) if first <= when < started)
        result = started - first - moving
        if result < -1e-8:
            raise RuntimeError("recorded move time exceeds task wait")
        return max(0.0, result)
    for key, row in tasks_a.items():
        other = tasks_b[key]
        f = int(functions[key[1]])
        if f == action:
            donor_requests.add(key[0])
        record = per_function.setdefault(str(f), {"task_count": 0, "queue_delta_sum_s": 0.0,
                                                    "completion_delta_sum_s": 0.0})
        record["task_count"] += 1
        record["queue_delta_sum_s"] += queue_wait(other, moves_b, key) - queue_wait(row, moves_a, key)
        record["completion_delta_sum_s"] += float(other[7]) - float(row[7])
    delta = np.asarray([b[k] - a[k] for k in sorted(a)])
    with gzip.open(OUT / f"{APP}.s{seed}.f7-node-join-bottleneck.json.gz", "rt") as stream:
        capture = json.load(stream)
    promoted = int(capture["selected"][stratum]["observable_state"]["request_id"])
    groups = {"promoted_request": {promoted}, "donor_task_requests": donor_requests,
              "other_requests": set(a) - donor_requests, "all_requests": set(a)}
    group_effects = {}
    for name, ids in groups.items():
        values = [b[rid] - a[rid] for rid in ids if rid in a]
        group_effects[name] = {"requests": len(values), "seconds_saved": -sum(x for x in values if x < 0),
                               "seconds_lost": sum(x for x in values if x > 0)}
    t = float(threshold["threshold_s"])
    label = sum(max(0.0, value - t) for value in a.values()) - sum(max(0.0, value - t) for value in b.values())
    report = {"seed": seed, "stratum": stratum, "donor": action, "threshold_s": t,
              "tail_seconds_saved": label, "requests": len(delta),
              "workflow_wins": int(np.count_nonzero(delta < -1e-12)),
              "workflow_ties": int(np.count_nonzero(abs(delta) <= 1e-12)),
              "workflow_losses": int(np.count_nonzero(delta > 1e-12)),
              "workflow_seconds_saved": float(-delta[delta < 0].sum()),
              "workflow_seconds_lost": float(delta[delta > 0].sum()),
              "largest_workflow_loss_s": float(max(0.0, delta.max())),
              "keep_p99_s": float(np.percentile(list(a.values()), 99)),
              "action_p99_s": float(np.percentile(list(b.values()), 99)),
              "function_task_effects": per_function,
              "workflow_group_effects": group_effects,
              "keep_cross_host_mb_per_workflow": float(keep["result"]["resources"].get("cross_host_mb", 0))/len(a),
              "action_cross_host_mb_per_workflow": float(branch["result"]["resources"].get("cross_host_mb", 0))/len(b)}
    path = directory / f"{prefix}.{action}.comparison.json"
    if path.exists():
        raise RuntimeError("comparison already exists")
    path.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)


def freeze_threshold():
    verify()
    if THRESHOLD.exists():
        raise RuntimeError("training tail threshold is already frozen")
    durations = []
    for entry in reservation()["training"]:
        results = []
        for arm in ARMS:
            path = OUT / f"{APP}.s{entry['seed']}.{arm}.json.gz"
            with gzip.open(path, "rt") as stream:
                value = json.load(stream)
            if value.get("freeze_sha256") != sha(FREEZE):
                raise RuntimeError("result freeze mismatch")
            result = value["result"]
            meta, metrics = result["scenario"], result["metrics"]
            if (meta["trace_row"], meta["trace_offset_min"]) != (entry["trace_row"], entry["trace_offset_min"]):
                raise RuntimeError("trace window mismatch")
            if metrics["n_unfinished"] or metrics["n_completed"] != metrics["n_arrived"]:
                raise RuntimeError("incomplete cell")
            if len(value["request_log"]) != metrics["n_completed"]:
                raise RuntimeError("request capture count mismatch")
            results.append(value)
        ref = results[0]["result"]
        reference_ids = [int(row[0]) for row in results[0]["request_log"]]
        if len(set(reference_ids)) != len(reference_ids):
            raise RuntimeError("duplicate reference request IDs")
        for value in results[1:]:
            result = value["result"]
            if any(result["scenario"][k] != ref["scenario"][k] for k in ("arrivals_hash", "initial_layout_hash")):
                raise RuntimeError("scenario hash mismatch")
            if result["service_draw_hash"] != ref["service_draw_hash"]:
                raise RuntimeError("service draw mismatch")
            ids = [int(row[0]) for row in value["request_log"]]
            if len(set(ids)) != len(ids) or set(ids) != set(reference_ids):
                raise RuntimeError("completed request IDs differ")
        durations.extend(float(row[2]) for row in results[0]["request_log"])
    if not durations:
        raise RuntimeError("no training workflow durations")
    data = {"threshold_s": float(np.percentile(durations, 95)), "quantile": 95,
            "n_workflows": len(durations), "freeze_sha256": sha(FREEZE),
            "training_seeds": [x["seed"] for x in reservation()["training"]]}
    THRESHOLD.write_text(json.dumps(data, indent=2) + "\n")
    print(json.dumps(data, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("freeze", "pilot", "pilot-reference", "run", "threshold", "replay", "replay-all", "compare-replay"))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--stratum")
    parser.add_argument("--action")
    parser.add_argument("--arm", choices=("f7", "f7-node-join"))
    args = parser.parse_args()
    if args.command == "freeze":
        freeze()
    elif args.command == "threshold":
        freeze_threshold()
    elif args.command == "pilot":
        old = json.loads((gate.OUT / f"{APP}.s2100.f7-node-join-bottleneck.json").read_text())
        fresh = run_instrumented(2100, pilot=True)
        for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan", "p99_makespan"):
            if old["metrics"][key] != fresh["result"]["metrics"][key]:
                raise RuntimeError(f"pilot parity failure: {key}")
        decision = next((x for x in fresh["selected"].values() if x["feasible_donors"]), None)
        if decision is None:
            raise RuntimeError("pilot captured no eligible donor")
        for action in ("keep", decision["feasible_donors"][0]):
            branch = run_instrumented(2100, decision, action, pilot=True)
            conversion_replay_checks.check_replay(comparable(fresh, decision),
                comparable(branch, branch["replayed_decision"], forced=True))
            print("pilot forced action matched", action, flush=True)
        print("pilot parity passed", len(fresh["selected"]), "sampled strata", flush=True)
    elif args.command == "pilot-reference":
        if args.arm is None:
            parser.error("pilot-reference requires --arm")
        old = json.loads((gate.OUT / f"{APP}.s2100.{args.arm}.json").read_text())
        fresh = run_reference(2100, args.arm, pilot=True)
        for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan", "p99_makespan"):
            if old["metrics"][key] != fresh["result"]["metrics"][key]:
                raise RuntimeError(f"reference pilot parity failure: {key}")
        with gzip.open(OUT / f"pilot-{args.arm}.json.gz", "wt") as stream:
            json.dump(fresh, stream, allow_nan=False, default=json_default, separators=(",", ":"))
        print("reference pilot and serialization passed", args.arm, flush=True)
    elif args.command == "replay":
        if args.seed is None or args.stratum is None or args.action is None:
            parser.error("replay requires --seed, --stratum and --action")
        action = args.action if args.action in ("keep", "native") else int(args.action)
        def replay_timeout(_signum, _frame):
            raise TimeoutError("registered 45-minute replay limit")
        old_handler = signal.signal(signal.SIGALRM, replay_timeout)
        signal.alarm(2700)
        try:
            run_replay(args.seed, args.stratum, action)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old_handler)
    elif args.command == "compare-replay":
        if args.seed is None or args.stratum is None or args.action is None:
            parser.error("compare-replay requires --seed, --stratum and --action")
        compare_replays(args.seed, args.stratum, int(args.action))
    elif args.command == "replay-all":
        verify()
        expected = [OUT / f"{APP}.s{x['seed']}.{arm}.json.gz"
                    for x in reservation()["training"] for arm in ARMS]
        if not all(path.exists() for path in expected):
            raise RuntimeError("all training replication cells must finish before replay")
        jobs = []
        for entry in reservation()["training"]:
            seed = entry["seed"]
            with gzip.open(OUT / f"{APP}.s{seed}.f7-node-join-bottleneck.json.gz", "rt") as stream:
                capture = json.load(stream)
            for stratum, decision in capture["selected"].items():
                jobs.append((seed, stratum, decision["feasible_donors"]))
        failures = []
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(replay_state, *job): job for job in jobs}
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as exc:
                    failures.append({"state": futures[future], "error": repr(exc)})
                    print("FAILED replay", failures[-1], flush=True)
        (OUT / "replay-status.json").write_text(json.dumps({"failures": failures}, indent=2) + "\n")
        if failures:
            raise SystemExit(f"{len(failures)} replay states failed")
    else:
        verify()
        jobs = [(x["seed"], arm) for x in reservation()["training"] for arm in ARMS]
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = {pool.submit(run_cell, seed, arm): (seed, arm) for seed, arm in jobs}
            failures = []
            for f in as_completed(futures):
                try:
                    f.result()
                except Exception as exc:
                    failures.append({"cell": futures[f], "error": repr(exc)})
                    print("FAILED", failures[-1], flush=True)
        (OUT / "run-status.json").write_text(json.dumps({"failures": failures}, indent=2) + "\n")
        if failures:
            raise SystemExit(f"{len(failures)} cells failed")


if __name__ == "__main__":
    main()
