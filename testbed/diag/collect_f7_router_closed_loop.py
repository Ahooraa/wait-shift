"""Collect on-policy route states and full-run labels with F7 mover/re-layout active."""
import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.graph_set_router import GraphSetF7Router
from testbed import frozen_live
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario

OUT = ROOT / "results/host-network/transformer-router-f7-v2"
CHECKPOINT = ROOT / "results/host-network/transformer-router-f7-v1/training/router_ranker.pt"
APPS = ("690.ml", "660.map-reduce")
RECORD_LIMIT = 5000
N_STATES_PER_STRATUM = 1
PANEL_SIZE = 3


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def timeout(*_):
    raise TimeoutError("closed-loop router cell exceeded 30 minutes")


def run_cell(app, seed, *, record=False, forced_decision=None, forced_node=None):
    sc, sampler, initial = scenario(app, seed)
    arrival_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    sim, _ = frozen_live.build(sc, initial, seed, arm="frozen7", warmup=60.,
                               duration=960., exec_sampler=sampler,
                               drain_factor=600. / 960.)
    router = GraphSetF7Router.from_checkpoint(
        sc, CHECKPOINT, record_seed=seed,
        record_limit=RECORD_LIMIT if record else 0,
        forced_decision=forced_decision, forced_node=forced_node)
    sim.dispatcher = router.roots
    sim._late_bind = MethodType(
        lambda self, req, wf, task, source: router.late_bind(
            self, req, wf, task, source), sim)
    sim.track_res = True
    heartbeat = OUT / "heartbeats" / f"{app}.s{seed}.{'capture' if record else 'counterfactual'}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(1800)
    started = time.perf_counter()
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete run: {raw.get('n_completed')}/{raw.get('n_arrived')}")
    result = {
        "app": app, "seed": int(seed), "arrival_hash": arrival_hash,
        "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest(),
        "event_hash": raw.get("event_hash"), "n_arrived": raw.get("n_arrived"),
        "n_completed": raw.get("n_completed"), "n_unfinished": raw.get("n_unfinished"),
        "mean": raw.get("avg_makespan"), "p50": raw.get("p50_makespan"),
        "p99": raw.get("p99_makespan"), "cold_starts": raw.get("cold_starts"),
        "moved": raw.get("n_moved"), "resources": raw.get("resources"),
        "f7_adjustments": {k: raw.get(k) for k in
                            ("n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router": router.stats(), "forced_applied": router.forced_applied,
        "wall_s": time.perf_counter() - started,
    }
    return result, router.records, router.seen


def load_reservation():
    reservation = json.loads((OUT / "seed-reservation.json").read_text())
    if reservation.get("study") != "transformer-router-f7-v2-closed-loop-training":
        raise ValueError("unexpected reservation")
    if reservation.get("only_training") is not True:
        raise ValueError("refusing to use non-training seeds")
    if len(reservation.get("seeds", [])) != 2:
        raise ValueError("expected two reserved training seeds")
    return reservation


def collect_all(reservation):
    for seed in map(int, reservation["seeds"]):
        for app in APPS:
            base = OUT / "trajectories" / f"{app}.s{seed}"
            meta_path = Path(str(base) + ".meta.json")
            rows_path = Path(str(base) + ".jsonl")
            if meta_path.exists() and rows_path.exists():
                continue
            if meta_path.exists() or rows_path.exists():
                raise RuntimeError(f"partial trajectory files exist for {app}/{seed}; inspect before resuming")
            result, records, seen = run_cell(app, seed, record=True)
            rows_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = Path(str(rows_path) + ".tmp")
            with tmp.open("w") as stream:
                for kind in ("root", "late_bind"):
                    for row in records[kind]:
                        stream.write(json.dumps(row, separators=(",", ":")) + "\n")
            tmp.replace(rows_path)
            result.update({"saved_examples": {k: len(v) for k, v in records.items()},
                           "observed_decisions": seen,
                           "sampling": f"deterministic reservoir, max {RECORD_LIMIT} per decision type",
                           "closed_loop": "frozen Graph-Set route policy with F7 sizing/layout/re-layout/mover/lifecycle active"})
            atomic(meta_path, result)
            print(json.dumps({"collected": f"{app}.s{seed}",
                              "saved": result["saved_examples"],
                              "seen": seen, "mean": result["mean"],
                              "p99": result["p99"], "moved": result["moved"]}), flush=True)


def proxy_scores(row, exec_time):
    values = []
    for candidate in row["candidates"]:
        feat = candidate["features"]
        queued = max(0., float(np.expm1(feat[1])))
        replicas = max(1., float(np.expm1(feat[2])))
        idle = max(0., float(np.expm1(feat[3])))
        wait = 0. if idle > queued else (queued + 1. - idle) * exec_time / replicas
        transfer = float(np.expm1(feat[7])) / 1000.
        values.append({"node": int(candidate["node"]), "proxy_s": wait + transfer,
                       "queue_wait_s": wait, "transfer_s": transfer})
    return values


def select_panels(reservation):
    selected = []
    for seed in map(int, reservation["seeds"]):
        for app in APPS:
            meta = json.loads((OUT / "trajectories" / f"{app}.s{seed}.meta.json").read_text())
            scenario_obj, _, _ = scenario(app, seed)
            means = [float(f.exec_time) for f in scenario_obj.functions]
            path = OUT / "trajectories" / f"{app}.s{seed}.jsonl"
            groups = {"root": [], "late_bind": []}
            for line in path.open():
                row = json.loads(line)
                if len(row["candidates"]) < PANEL_SIZE:
                    continue
                proxy = proxy_scores(row, means[int(row["function"])])
                span = max(x["proxy_s"] for x in proxy) - min(x["proxy_s"] for x in proxy)
                row["_proxy"] = proxy
                row["_span"] = span
                groups[row["kind"]].append(row)
            for kind, rows in groups.items():
                if not rows:
                    continue
                # One pre-outcome state per cell/type: largest observable proxy spread,
                # stable request/task tie-break. No outcome values enter this selection.
                rows.sort(key=lambda x: (-x["_span"], x["time_s"], x["request"], x["task"]))
                row = rows[0]
                nodes = {int(x["node"]) for x in row["candidates"]}
                picks = [int(row["policy_node"]),
                         min(row["_proxy"], key=lambda x: (x["proxy_s"], x["transfer_s"], x["node"]))["node"],
                         max(row["_proxy"], key=lambda x: (x["transfer_s"], x["proxy_s"], -x["node"]))["node"]]
                panel = []
                for node in picks:
                    if node in nodes and node not in panel:
                        panel.append(node)
                for candidate in sorted(row["_proxy"], key=lambda x: (-x["proxy_s"], x["node"])):
                    if len(panel) >= PANEL_SIZE:
                        break
                    if candidate["node"] not in panel:
                        panel.append(candidate["node"])
                selected.append({"app": app, "seed": seed, "kind": kind,
                                 "request": int(row["request"]), "task": int(row["task"]),
                                 "time_s": float(row["time_s"]),
                                 "function": int(row["function"]),
                                 "policy_node": int(row["policy_node"]),
                                 "candidate_nodes": panel,
                                 "all_eligible_nodes": sorted(nodes),
                                 "proxy_spread_s": float(row["_span"]),
                                 "selection_rule": "max decision-time queue-plus-transfer proxy spread; panel = policy choice, minimum proxy, maximum transfer, deterministic fill",
                                 "outcome_read_before_selection": False})
    atomic(OUT / "selection.json", {"selection": selected,
          "states": len(selected), "states_per_stratum": N_STATES_PER_STRATUM,
          "panel_size_max": PANEL_SIZE, "training_only": True})
    print(json.dumps({"selected_states": len(selected),
                      "panels": selected}, indent=2), flush=True)


def label_panels(reservation, max_simulations=None):
    selection_path = OUT / "selection.json"
    if not selection_path.exists():
        raise FileNotFoundError("run --select after collecting trajectories")
    selection = json.loads(selection_path.read_text())["selection"]
    allowed = set(map(int, reservation["seeds"]))
    if any(int(x["seed"]) not in allowed for x in selection):
        raise ValueError("selection contains a non-training seed")
    completed_simulations = 0
    for row in selection:
        app, seed = row["app"], int(row["seed"])
        key = f"{app}.s{seed}.{row['kind']}.{row['request']}.{row['task']}"
        target = (row["kind"], int(row["request"]), int(row["task"]))
        base_path = OUT / "counterfactuals" / f"{app}.s{seed}.baseline.json"
        if not base_path.exists():
            base, _, _ = run_cell(app, seed)
            trajectory = json.loads((OUT / "trajectories" / f"{app}.s{seed}.meta.json").read_text())
            if (base["arrival_hash"], base["initial_layout_hash"], base["event_hash"]) != (
                    trajectory["arrival_hash"], trajectory["initial_layout_hash"], trajectory["event_hash"]):
                raise RuntimeError(f"closed-loop baseline replay mismatch for {app}/{seed}")
            atomic(base_path, base)
            completed_simulations += 1
            if max_simulations is not None and completed_simulations >= max_simulations:
                print(json.dumps({"label_chunk_saved": completed_simulations,
                                  "next_panel": key}), flush=True)
                return
        base = json.loads(base_path.read_text())
        outcomes = []
        for node in row["candidate_nodes"]:
            node = int(node)
            result_path = OUT / "counterfactuals" / f"{key}.node{node}.json"
            if result_path.exists():
                result = json.loads(result_path.read_text())
            elif node == int(row["policy_node"]):
                result = base
                atomic(result_path, result)
            else:
                result, _, _ = run_cell(app, seed, forced_decision=target,
                                        forced_node=node)
                if result["forced_applied"] != 1:
                    raise RuntimeError(f"forced destination was not applied exactly once: {key}/{node}")
                if (result["arrival_hash"] != base["arrival_hash"] or
                        result["initial_layout_hash"] != base["initial_layout_hash"] or
                        result["n_completed"] != base["n_completed"] or result["n_unfinished"]):
                    raise RuntimeError(f"counterfactual integrity failure: {key}/{node}")
                atomic(result_path, result)
                completed_simulations += 1
                if max_simulations is not None and completed_simulations >= max_simulations:
                    print(json.dumps({"label_chunk_saved": completed_simulations,
                                      "next_panel": key}), flush=True)
                    return
            outcomes.append({"node": node, "mean": result["mean"], "p50": result["p50"],
                             "p99": result["p99"], "moved": result["moved"],
                             "resources": result["resources"],
                             "event_hash": result["event_hash"],
                             "forced_applied": result["forced_applied"]})
        atomic(OUT / "counterfactuals" / f"{key}.labels.json", {
            "app": app, "seed": seed,
            "decision": {k: row[k] for k in ("kind", "request", "task", "time_s", "function")},
            "policy_node": int(row["policy_node"]),
            "candidate_nodes": row["candidate_nodes"],
            "baseline_event_hash": base["event_hash"], "outcomes": outcomes,
            "all_non_target_routes": "same frozen Graph-Set router",
            "f7_other_mechanisms": "sizing, layout, re-layout, mover, lifecycle active",
            "labels_split": "training only; no evaluation traces opened"})
        print(json.dumps({"labelled": key, "nodes": row["candidate_nodes"],
                          "mean": [round(x["mean"], 4) for x in outcomes],
                          "p99": [round(x["p99"], 4) for x in outcomes]}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--collect", action="store_true")
    group.add_argument("--select", action="store_true")
    group.add_argument("--label", action="store_true")
    group.add_argument("--all", action="store_true")
    parser.add_argument("--label-max-sims", type=int, default=None,
                        help="stop after this many newly completed full simulations; saved outputs resume on the next invocation")
    args = parser.parse_args()
    reservation = load_reservation()
    if not CHECKPOINT.is_file():
        raise FileNotFoundError(f"frozen router checkpoint missing: {CHECKPOINT}")
    if args.collect or args.all:
        collect_all(reservation)
    if args.select or args.all:
        select_panels(reservation)
    if args.label or args.all:
        label_panels(reservation, max_simulations=args.label_max_sims)
    if args.all:
        atomic(OUT / "complete.json", {"study": reservation["study"],
              "training_only": True, "seed_ids": reservation["seeds"],
              "all_labels_complete": True})
        print("CLOSED_LOOP_TRAINING_LABELS_COMPLETE", flush=True)


if __name__ == "__main__":
    main()
