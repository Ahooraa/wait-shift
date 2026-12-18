"""Training-only trace capture and fitting for the bounded Graph–Set router.

This driver reads the completion-time router's training reservation, its
registered Stage 2 selection/labels, and Stage 1 training references only.
It never opens the separate evaluation reservation or evaluation outputs.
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
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.graph_set_router import (  # noqa: E402
    BOUNDED_CORRECTION_FEATURES,
    HierarchicalGraphSetCorrectionRanker,
    choose_bounded_finish_row,
    graph_inputs,
    score_bounded_candidate_set,
)
from dfps.projected_router import (  # noqa: E402
    CompletionTimeRouter,
    GraphSetBoundedCorrectionScorer,
    GraphSetDirectOutcomeScorer,
)
from dfps.sim import BUSY, COLD, IDLE, Sim  # noqa: E402
from testbed import frozen_live  # noqa: E402
from testbed.diag.completion_time_router_scenario import scenario, digest_arrivals  # noqa: E402


BASE = ROOT / "results/host-network/completion-time-router-v1"
TRAIN_MANIFEST = BASE / "training-seed-reservation.json"
SELECTION_PATH = BASE / "stage2/selection.json"
LABELS_PATH = BASE / "stage2/training-labels.jsonl"
LABELS_META_PATH = BASE / "stage2/training-labels.meta.json"
STAGE1 = BASE / "stage1"
OUT = ROOT / "results/host-network/completion-time-router-v2/training"
APPS = ("690.ml", "660.map-reduce")
SEEDS = (1307, 1308, 1309, 1310)
WARMUP_S = 60.0
DURATION_S = 960.0
INTERVAL_S = 60.0
WALL_LIMIT_S = 1800
WIDTH = 16
INIT_SEED = 1307
EPOCHS = 400
LR = 1e-3
WEIGHT_DECAY = 1e-4
HUBER_DELTA_S = 0.01
PAIRWISE_WEIGHT = 0.5


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def write_jsonl(path: Path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(str(path) + ".tmp")
    with temp.open("w") as stream:
        for row in rows:
            stream.write(json.dumps(row, separators=(",", ":"),
                                    allow_nan=False) + "\n")
    temp.replace(path)


def corrected_target(now, reference_finish, candidate_finish, log_ratio):
    target = now + (reference_finish - now) * math.exp(log_ratio)
    return target, target - candidate_finish


def load_training_sources():
    """Validate and open only explicitly registered training artifacts."""
    manifest = json.loads(TRAIN_MANIFEST.read_text())
    if (manifest.get("study") != "completion-time-router-v1-training" or
            manifest.get("only_training") is not True or
            set(map(int, manifest.get("seeds", []))) != set(SEEDS)):
        raise RuntimeError("training reservation mismatch")
    selection = json.loads(SELECTION_PATH.read_text())
    if (selection.get("training_only") is not True or
            set(map(int, selection.get("seeds", []))) != set(SEEDS) or
            len(selection.get("states", [])) != 32):
        raise RuntimeError("registered training-state selection mismatch")
    label_meta = json.loads(LABELS_META_PATH.read_text())
    if (label_meta.get("training_only") is not True or
            label_meta.get("evaluation_manifest_opened") is not False or
            sha256(LABELS_PATH) != label_meta.get("dataset_sha256")):
        raise RuntimeError("training labels failed provenance/hash checks")
    labels = [json.loads(line) for line in LABELS_PATH.read_text().splitlines() if line]
    if len(labels) != 32 or sum(len(row.get("labels", [])) for row in labels) != 68:
        raise RuntimeError("expected registered 32-state/68-action training labels")
    if any(int(row["seed"]) not in SEEDS or row["app"] not in APPS for row in labels):
        raise RuntimeError("nontraining seed/workload in registered label file")
    return manifest, selection, labels, label_meta


def scenario_for(app, seed):
    manifest, *_ = load_training_sources()
    expected = next((row for row in manifest["segments"][str(int(seed))]
                     if row["app"] == app), None)
    if expected is None:
        raise ValueError(f"unregistered training cell {app}.s{seed}")
    sc, sampler, initial = scenario(app, int(seed))
    actual = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
    reserved = (int(expected["trace_row"]), int(expected["trace_offset_min"]))
    if actual != reserved:
        raise RuntimeError(f"scenario trace does not match training reservation: {app}.s{seed}")
    return sc, sampler, initial, expected


def build_sim(sc, initial, seed, sampler):
    sim, _ = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=WARMUP_S,
        duration=DURATION_S, exec_sampler=sampler,
        drain_factor=600.0 / DURATION_S)
    sim.track_res = True
    return sim


def sim_result(app, seed, sc, initial, sim, raw, router, arrival_hash, mode,
               forced_target=None):
    return {
        "study": ("direct-outcome-graph-set-router-training"
                  if mode == "direct-outcome-graph-set" else
                  "bounded-graph-set-router-training-v2"),
        "training_only": True,
        "evaluation_manifest_opened": False,
        "app": app, "seed": int(seed), "mode": mode,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "arrival_hash": arrival_hash,
        "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest(),
        "event_hash": raw.get("event_hash"),
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
            "n_completed", "n_unfinished", "cold_starts", "n_moved",
            "same_node_mb", "same_host_mb", "cross_host_mb",
            "mb_relocated", "event_hash")},
        "resources": raw.get("resources"),
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router": router.stats(),
        "forced_applied": int(router.forced_applied),
        "forced_target": forced_target,
        "sim_end_t": float(sim.now),
    }


def _same_stage1(reference, observed):
    return (reference.get("arrival_hash") == observed.get("arrival_hash") and
            reference.get("initial_layout_hash") == observed.get("initial_layout_hash") and
            reference.get("metrics") == observed.get("metrics") and
            reference.get("resources") == observed.get("resources") and
            all(reference.get("adjuster", {}).get(key) == observed.get("adjuster", {}).get(key)
                for key in ("n_adjust", "n_noop_adjust")))


class IntervalAndStateTrace:
    """Passive 60-second summaries plus registered/off-policy state capture."""

    def __init__(self, sim, app, seed, mode, target_states=(),
                 arrival_hash=None, initial_layout_hash=None):
        self.sim, self.app, self.seed, self.mode = sim, app, int(seed), mode
        self.arrival_hash = arrival_hash
        self.initial_layout_hash = initial_layout_hash
        self.targets = {(row["kind"], int(row["request"]), int(row["task"])): row
                        for row in target_states}
        self.captured = {}
        self.best = {}
        self.route_counts = Counter()
        self.chosen_nodes = Counter()
        self.move_counts = Counter()
        self.adjust_counts = Counter()
        self.layout_changes = []
        self.in_reroute = False
        self.intervals = []
        self.last_boundary = 0.0
        self.next_boundary = INTERVAL_S
        self.traffic_previous = self.traffic()

    def traffic(self):
        return {key: float(self.sim.__dict__.get(attr, 0.0)) for key, attr in (
            ("state_mb", "_tr_state_mb"),
            ("same_host_mb", "_tr_same_host_mb"),
            ("cross_host_mb", "_tr_cross_host_mb"),
            ("relocated_mb", "_tr_reloc_mb"))}

    def queue_snapshot(self):
        names = [str(x).rsplit("/", 1)[-1] for x in self.sim.sc.meta["function_names"]]
        rows = []
        for node in range(self.sim.N):
            for function in range(self.sim.F):
                instances = self.sim.inst[node][function]
                rows.append({
                    "node": node, "host": int(self.sim.net.hosts[node]),
                    "function": names[function],
                    "queued": len(self.sim.queue[node][function]),
                    "idle": sum(x.state == IDLE and x.run is None for x in instances),
                    "busy": sum(x.state == BUSY for x in instances),
                    "cold": sum(x.state == COLD for x in instances),
                    "replicas_target": int(self.sim.cnt[function, node]),
                })
        return {"by_node_function": rows,
                "active_requests": int(self.sim.active),
                "waiting_requests": len(self.sim.waiting),
                "queued_tasks": int(sum(len(self.sim.queue[k][f])
                                         for k in range(self.sim.N)
                                         for f in range(self.sim.F))),
                "replica_matrix": self.sim.cnt.T.astype(int).tolist()}

    def flush(self, boundary, observed_at):
        now = self.traffic()
        idx = int(round((boundary - INTERVAL_S) / INTERVAL_S))
        phase = ("warmup" if boundary <= WARMUP_S + 1e-9 else
                 "measurement" if boundary <= DURATION_S + 1e-9 else "drain")
        self.intervals.append({
            "app": self.app, "seed": self.seed, "mode": self.mode,
            "interval_start_s": self.last_boundary, "interval_end_s": boundary,
            "phase": phase, "sampled_at_s": float(observed_at),
            "sampling_lag_s": float(observed_at - boundary),
            "route_decisions": {kind: int(self.route_counts[(idx, kind)])
                                for kind in ("root", "late_bind")},
            "chosen_nodes": {f"{kind}:node{node}": int(count)
                             for (bucket, kind, node), count in self.chosen_nodes.items()
                             if bucket == idx},
            "mover_and_reroute_actions": {
                name: int(self.move_counts[(idx, name)]) for name in ("mover", "reroute")},
            "actual_layout_changes": int(sum(
                row["interval"] == idx for row in self.layout_changes)),
            "adjustment_events": {name: int(self.adjust_counts[(idx, name)])
                                  for name in ("adjust", "noop_adjust")},
            "queue_and_layout": self.queue_snapshot(),
            "traffic_delta_mb": {key: now[key] - self.traffic_previous[key]
                                 for key in now},
        })
        self.traffic_previous = now
        self.last_boundary = boundary

    def before_event(self, now):
        while self.next_boundary <= float(now) + 1e-12:
            self.flush(self.next_boundary, float(now))
            self.next_boundary += INTERVAL_S

    @staticmethod
    def _decision_key(row):
        return (str(row["kind"]), int(row["request"]), int(row["task"]))

    def on_decision(self, row):
        t = float(row["time_s"])
        bucket = int(t // INTERVAL_S)
        kind, chosen = str(row["kind"]), int(row["chosen_node"])
        self.route_counts[(bucket, kind)] += 1
        self.chosen_nodes[(bucket, kind, chosen)] += 1
        key = self._decision_key(row)
        if key in self.targets:
            state = self._capture_registered(row)
            self.captured[self.targets[key]["state_id"]] = state
        # Reference replay only enriches the registered decision states and
        # interval summaries. The spread-based state selection belongs to the
        # later bootstrap replay; doing it here adds per-decision feature work
        # without changing any reference-trace artifact.
        if self.mode != "bootstrap":
            return
        if not (WARMUP_S <= t < DURATION_S) or kind not in {"root", "late_bind"}:
            return
        candidates = row["candidates"]
        if len(candidates) < 3:
            return
        spread = max(float(c["projected_finish_s"]) for c in candidates) - min(
            float(c["projected_finish_s"]) for c in candidates)
        rank = (-spread, t, int(row["request"]), int(row["task"]))
        old = self.best.get(kind)
        if old is not None and rank >= old[0]:
            return
        # Use the exact runtime feature rows when a learned scorer produced them.
        learned = row.get("learned_scoring")
        if learned is not None:
            rows = learned["rows"]
        else:
            rows = GraphSetBoundedCorrectionScorer.candidate_rows_from_sim(
                self.sim, int(row["function"]), int(row["source"]), candidates,
                t, self.sim.router_policy)
        state = self._state_record(row, rows)
        state["selection_spread_s"] = float(spread)
        state["selection_rule"] = "largest raw projected-finish spread, >=3 feasible nodes, measured interval only; ties time/request/task"
        self.best[kind] = (rank, state)

    def _state_record(self, row, rows):
        return {
            "app": self.app, "seed": self.seed,
            "arrival_hash": self.arrival_hash,
            "initial_layout_hash": self.initial_layout_hash,
            "kind": str(row["kind"]), "request": int(row["request"]),
            "task": int(row["task"]), "time_s": float(row["time_s"]),
            "event_prefix_sha256": str(row["event_prefix_sha256"]),
            "function": int(row["function"]), "source": int(row["source"]),
            "chosen_node": int(row["chosen_node"]),
            "completion_node": int(row["completion_node"]),
            # Preserve the router's event-time feasible-list order for exact
            # forced-branch identity checks. Feature rows remain node-sorted.
            "candidate_nodes": list(map(int, row["candidate_nodes"])),
            "candidates": rows,
            "outcome_read_before_selection": False,
        }

    def _capture_registered(self, row):
        target = self.targets[self._decision_key(row)]
        if abs(float(row["time_s"]) - float(target["time_s"])) > 1e-10:
            raise RuntimeError(f"registered decision time mismatch: {target['state_id']}")
        if str(row["event_prefix_sha256"]) != str(target["event_prefix_sha256"]):
            raise RuntimeError(f"registered event prefix mismatch: {target['state_id']}")
        if sorted(map(int, row["candidate_nodes"])) != sorted(map(int, target["candidate_nodes"])):
            raise RuntimeError(f"registered feasible set mismatch: {target['state_id']}")
        if (int(row["chosen_node"]) != int(target["chosen_node"]) or
                int(row["completion_node"]) != int(target["completion_node"])):
            raise RuntimeError(f"registered reference choice mismatch: {target['state_id']}")
        by_node = {int(x["node"]): x for x in row["candidates"]}
        for expected in target["candidates"]:
            observed = by_node.get(int(expected["node"]))
            if observed is None or any(abs(float(observed[k]) - float(expected[k])) > 1e-8
                                        for k in ("input_ready_s", "transfer_s",
                                                  "projected_wait_s", "projected_finish_s",
                                                  "service_finish_if_queued_now_s")):
                raise RuntimeError(f"registered candidate projection mismatch: {target['state_id']}")
        rows = GraphSetBoundedCorrectionScorer.candidate_rows_from_sim(
            self.sim, int(row["function"]), int(row["source"]),
            row["candidates"], float(row["time_s"]), self.sim.router_policy)
        state = self._state_record(row, rows)
        state.update({"state_id": target["state_id"], "half": target["half"],
                      "registered_capture": True})
        return state

    def finish(self):
        while self.next_boundary <= float(self.sim.now) + 1e-12:
            self.flush(self.next_boundary, float(self.sim.now))
            self.next_boundary += INTERVAL_S


def install_interval_trace(sim, trace):
    """Observe event boundaries and controller actions without adding events."""
    stack = ExitStack()
    for name in dir(Sim):
        if not name.startswith("_ev_"):
            continue
        original = getattr(Sim, name)
        kind = name[4:]

        def wrapped(target, *args, _original=original, _kind=kind):
            if target is not sim:
                return _original(target, *args)
            trace.before_event(target.now)
            before = ((target.n_adjust, target.n_noop_adjust)
                      if _kind == "adjust" else None)
            result = _original(target, *args)
            if before is not None:
                bucket = int(float(target.now) // INTERVAL_S)
                if target.n_adjust > before[0]:
                    trace.adjust_counts[(bucket, "adjust")] += 1
                if target.n_noop_adjust > before[1]:
                    trace.adjust_counts[(bucket, "noop_adjust")] += 1
            return result

        stack.enter_context(patch.object(Sim, name, wrapped))

    original_apply = sim.apply_placement

    def apply_placement(layout):
        before = sim.cnt.copy()
        result = original_apply(layout)
        after = sim.cnt.copy()
        delta = after - before
        if np.any(delta):
            trace.layout_changes.append({
                "time_s": float(sim.now), "interval": int(float(sim.now) // INTERVAL_S),
                "changed_node_function_entries": int(np.count_nonzero(delta)),
                "replica_count_l1": int(np.abs(delta).sum()),
            })
        return result

    sim.apply_placement = apply_placement
    original_relocate = sim.relocate

    def relocate(run, node_new):
        before = int(run.n_moves)
        out = original_relocate(run, node_new)
        if int(run.n_moves) > before:
            name = "reroute" if trace.in_reroute else "mover"
            trace.move_counts[(int(float(sim.now) // INTERVAL_S), name)] += 1
        return out

    sim.relocate = relocate
    original_reroute = sim._reroute

    def reroute(run):
        trace.in_reroute = True
        try:
            return original_reroute(run)
        finally:
            trace.in_reroute = False

    sim._reroute = reroute
    return stack


def _run_one(args):
    """Worker entry point: (mode, app, seed, checkpoint, force, trace)."""
    mode, app, seed, checkpoint, forced, want_trace = args
    sc, sampler, initial, segment = scenario_for(app, seed)
    arrival_hash = digest_arrivals(sc)
    sim = build_sim(sc, initial, seed, sampler)
    learned = None
    if checkpoint is not None:
        scorer_cls = (GraphSetDirectOutcomeScorer
                      if mode == "direct-outcome-graph-set"
                      else GraphSetBoundedCorrectionScorer)
        learned = scorer_cls(sc, checkpoint, checkpoint.with_name(
            checkpoint.stem + "-metadata.json"))
    trace = None
    if want_trace:
        targets = ()
        if mode == "reference":
            _, selection, _, _ = load_training_sources()
            targets = [x for x in selection["states"]
                       if x["app"] == app and int(x["seed"]) == int(seed)]
        trace = IntervalAndStateTrace(
            sim, app, seed, mode, targets, arrival_hash=arrival_hash,
            initial_layout_hash=hashlib.sha256(initial.tobytes()).hexdigest())
    wait_bins = {}
    def observe_wait(row):
        interval = int(float(row["time_s"]) // 60)
        bucket = wait_bins.setdefault(interval, {"decisions": 0, "over_100ms": 0,
                                                  "max_queue": 0})
        bucket["decisions"] += 1
        bucket["over_100ms"] += (float(row["chosen"]["projected_wait_s"]) -
                                  float(row["candidates"][0]["projected_wait_s"]) > 0.1)
        bucket["max_queue"] = max(bucket["max_queue"],
                                  max(int(c["queue_now"]) for c in row["candidates"]))

    callback = trace.on_decision if trace is not None else (observe_wait if mode == "repaired-graph-set" else None)
    router = CompletionTimeRouter(
        on_decision=callback,
        learned_scorer=learned,
        forced_decision=None if forced is None else forced["target"],
        forced_node=None if forced is None else int(forced["node"]),
    )
    sim.dispatcher = router.roots
    sim.router_policy = router
    stack = install_interval_trace(sim, trace) if trace is not None else None
    forced_tag = ("" if forced is None else
                  f".r{int(forced['target']['request'])}.t{int(forced['target']['task'])}.n{int(forced['node'])}")
    heartbeat = OUT / "heartbeats" / f"{mode}-{app}.s{seed}{forced_tag}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    old_handler = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError(f"{mode} cell exceeded {WALL_LIMIT_S} seconds: {app}.s{seed}")))
    signal.alarm(WALL_LIMIT_S)
    started = time.perf_counter()
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
        if stack is not None:
            stack.close()
    sim.check_invariants()
    complete = (not raw.get("n_unfinished", 0) and
                raw.get("n_completed") == raw.get("n_arrived"))
    # Forced counterfactuals can censor a run when their route overloads the
    # finite drain. Preserve that fact for diagnostics, but do not turn its
    # lower-bound tail into an exact training label.
    if not complete and forced is None:
        raise RuntimeError(f"incomplete training run {app}.s{seed}: "
                           f"{raw.get('n_completed')}/{raw.get('n_arrived')}")
    if trace is not None:
        trace.finish()
    result = sim_result(app, seed, sc, initial, sim, raw, router, arrival_hash,
                        mode, None if forced is None else forced["target"])
    result["wall_s"] = time.perf_counter() - started
    if mode == "repaired-graph-set":
        result["wait_decisions_by_60s"] = wait_bins
    result["completion_status"] = "complete" if complete else "censored"
    result["scenario"] = {"trace_row": int(segment["trace_row"]),
                          "trace_offset_min": int(segment["trace_offset_min"]),
                          "network_model": sc.network.model,
                          "capacity_model": sc.meta["capacity_model"]}
    if trace is not None:
        result["interval_count"] = len(trace.intervals)
        result["captured_registered_states"] = len(trace.captured)
        result["selected_on_policy_states"] = len(trace.best)
    if forced is not None and router.forced_applied != 1:
        raise RuntimeError(f"forced route did not apply exactly once: {app}.s{seed}")
    # Process-pool workers must return plain data: the live trace object holds
    # the simulator and hash contexts, which are not picklable. Keep only the
    # fields consumed by the parent stages.
    trace_payload = None if trace is None else {
        "intervals": trace.intervals,
        "captured": trace.captured,
        "best": {kind: row[1] for kind, row in trace.best.items()},
    }
    return result, trace_payload


def _cell_stem(app, seed):
    return f"{app}.s{int(seed)}"


def trace_reference(workers):
    _, selection, _, _ = load_training_sources()
    jobs = [("reference", app, seed, None, None, True)
            for seed in SEEDS for app in APPS]
    errors = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run_one, job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            mode, app, seed = job[:3]
            result, trace = future.result()
            reference_path = STAGE1 / f"{app}.s{seed}.completion-time.json"
            reference = json.loads(reference_path.read_text())
            if not _same_stage1(reference, result):
                raise RuntimeError(f"instrumented trace differs from Stage 1 reference: {app}.s{seed}")
            if len(trace["captured"]) != 4:
                raise RuntimeError(f"expected four registered states in {app}.s{seed}; got {len(trace['captured'])}")
            cell_dir = OUT / "interval-reference" / app
            cell_dir.mkdir(parents=True, exist_ok=True)
            stem = _cell_stem(app, seed)
            atomic_json(cell_dir / f"{stem}.result.json", result)
            atomic_json(cell_dir / f"{stem}.intervals.json", trace["intervals"])
            write_jsonl(cell_dir / f"{stem}.states.jsonl",
                        [trace["captured"][x["state_id"]] for x in selection["states"]
                         if x["app"] == app and int(x["seed"]) == seed])
            print(json.dumps({"reference_trace": stem, "exact_stage1": True,
                              "intervals": len(trace["intervals"]),
                              "registered_states": len(trace["captured"]),
                              "wall_s": round(result["wall_s"], 2)}), flush=True)
    # The global state count is checked before any model is fitted.
    captured = [json.loads(line) for path in sorted(
        (OUT / "interval-reference").glob("*/*.states.jsonl"))
        for line in path.read_text().splitlines() if line]
    if len(captured) != 32 or {x["state_id"] for x in captured} != {
            x["state_id"] for x in selection["states"]}:
        raise RuntimeError("interval replays did not enrich every registered state exactly once")
    atomic_json(OUT / "interval-reference" / "complete.json", {
        "training_only": True, "evaluation_manifest_opened": False,
        "cells": 8, "states": len(captured), "exact_stage1_cells": 8,
        "interval_seconds": INTERVAL_S})


def _prepare_training_rows():
    import torch

    _, selection, labels, label_meta = load_training_sources()
    captured = {}
    for path in sorted((OUT / "interval-reference").glob("*/*.states.jsonl")):
        for line in path.read_text().splitlines():
            if line:
                row = json.loads(line)
                if row["state_id"] in captured:
                    raise RuntimeError(f"duplicate enriched training state: {row['state_id']}")
                captured[row["state_id"]] = row
    if len(captured) != 32:
        raise RuntimeError("run the exact interval-reference trace before training")
    selection_by_id = {x["state_id"]: x for x in selection["states"]}
    label_by_id = {x["state_id"]: x for x in labels}
    if set(captured) != set(selection_by_id) or set(label_by_id) != set(selection_by_id):
        raise RuntimeError("registered states/labels/enriched features do not join exactly")
    prepared = []
    for state_id in sorted(captured):
        state = captured[state_id]
        selected = selection_by_id[state_id]
        label_row = label_by_id[state_id]
        if (state["app"], int(state["seed"]), state["kind"], int(state["request"]),
                int(state["task"])) != (
                selected["app"], int(selected["seed"]), selected["kind"],
                int(selected["request"]), int(selected["task"])):
            raise RuntimeError(f"state identity mismatch: {state_id}")
        sc, _, _, _ = scenario_for(state["app"], int(state["seed"]))
        functions, edges = graph_inputs(sc)
        rows_by_node = {int(x["node"]): x for x in state["candidates"]}
        nodes = [int(x) for x in state["candidate_nodes"]]
        if set(nodes) != set(map(int, selected["candidate_nodes"])):
            raise RuntimeError(f"candidate set changed after capture: {state_id}")
        if any(int(action["node"]) not in rows_by_node
               for action in label_row["labels"]):
            raise RuntimeError(f"registered labeled action missing from candidate set: {state_id}")
        if int(label_row["completion_node"]) != int(state["completion_node"]):
            raise RuntimeError(f"completion-time reference changed: {state_id}")
        f_ref = float(rows_by_node[int(state["completion_node"])]["projected_finish_s"])
        actions = []
        for action in label_row["labels"]:
            u = 0.5 * (float(action["log_mean_ratio"]) + float(action["log_p99_ratio"]))
            candidate = rows_by_node[int(action["node"])]
            target_finish, raw_target = corrected_target(float(state["time_s"]), f_ref, float(candidate["projected_finish_s"]), u)
            actions.append({"node": int(action["node"]), "u": u,
                            "target_finish_s": target_finish,
                            "raw_correction_s": raw_target,
                            "roles": list(action.get("roles", []))})
        prepared.append({
            "state_id": state_id, "app": state["app"], "seed": int(state["seed"]),
            "function": int(state["function"]), "functions": functions.numpy(),
            "edges": edges.numpy(), "candidate_nodes": nodes,
            "candidates": [rows_by_node[n] for n in nodes],
            "actions": actions, "source": "registered-stage2-counterfactuals",
        })
    if sum(len(x["actions"]) for x in prepared) != 68:
        raise RuntimeError("expected all 68 registered training actions")
    return prepared, {"labels_sha256": label_meta["dataset_sha256"],
                     "selection_sha256": sha256(SELECTION_PATH)}


def _feature_normalization(prepared):
    fn = np.concatenate([row["functions"] for row in prepared], axis=0).astype(np.float32)
    cand = np.concatenate([
        np.asarray([candidate["features"] for candidate in row["candidates"]],
                   dtype=np.float32) for row in prepared], axis=0)
    fn_mean, fn_std = fn.mean(0), fn.std(0)
    cand_mean, cand_std = cand.mean(0), cand.std(0)
    fn_std[fn_std < 1e-6] = 1.0
    cand_std[cand_std < 1e-6] = 1.0
    return {"function_mean": fn_mean, "function_std": fn_std,
            "candidate_mean": cand_mean, "candidate_std": cand_std}


def _train_model(prepared, output_stem, source_hashes):
    import torch
    import torch.nn.functional as F

    out_dir = OUT
    checkpoint = out_dir / f"{output_stem}.pt"
    metadata_path = out_dir / f"{output_stem}-metadata.json"
    log_path = out_dir / f"{output_stem}-training-log.json"
    if any(path.exists() for path in (checkpoint, metadata_path, log_path)):
        raise FileExistsError(f"refusing to overwrite existing {output_stem} training artifacts")
    torch.set_num_threads(1)
    torch.manual_seed(INIT_SEED)
    np.random.seed(INIT_SEED)
    try:
        torch.use_deterministic_algorithms(True)
    except RuntimeError:
        pass
    norm = _feature_normalization(prepared)
    candidate_abs_targets = np.asarray([
        abs(action["raw_correction_s"])
        for row in prepared for action in row["actions"]], dtype=float)
    bound = float(np.percentile(candidate_abs_targets, 95, method="linear"))
    bound = max(0.001, bound)
    model = HierarchicalGraphSetCorrectionRanker(width=WIDTH,
                                                  candidate_dim=len(BOUNDED_CORRECTION_FEATURES))
    # The correction starts at zero, so the initial policy is exactly the
    # deterministic projected-finish rule before any gradient update.
    torch.nn.init.zeros_(model.output[-1].weight)
    torch.nn.init.zeros_(model.output[-1].bias)
    optimizer = torch.optim.Adam(model.parameters(), lr=LR,
                                 weight_decay=WEIGHT_DECAY)
    tensors = []
    for row in prepared:
        fn = torch.as_tensor((row["functions"] - norm["function_mean"]) /
                             norm["function_std"], dtype=torch.float32)
        edges = torch.as_tensor(row["edges"], dtype=torch.float32)
        raw = np.asarray([c["features"] for c in row["candidates"]], dtype=np.float32)
        x = torch.as_tensor((raw - norm["candidate_mean"]) /
                            norm["candidate_std"], dtype=torch.float32)
        hosts = torch.as_tensor([int(c["host"]) for c in row["candidates"]],
                                dtype=torch.long)
        candidate_index = {int(n): i for i, n in enumerate(row["candidate_nodes"])}
        idx = torch.as_tensor([candidate_index[a["node"]] for a in row["actions"]],
                              dtype=torch.long)
        target_corr = torch.as_tensor([
            float(np.clip(a["raw_correction_s"], -bound, bound))
            for a in row["actions"]], dtype=torch.float32)
        target_finish = torch.as_tensor([a["target_finish_s"] for a in row["actions"]],
                                        dtype=torch.float32)
        base_finish = torch.as_tensor([
            float(c["projected_finish_s"]) for c in row["candidates"]],
            dtype=torch.float32)
        tensors.append((fn, edges, int(row["function"]), x, hosts, idx,
                        target_corr, target_finish, base_finish))
    history = []
    model.train()
    for epoch in range(1, EPOCHS + 1):
        epoch_loss = []
        for i in np.random.permutation(len(tensors)):
            fn, edges, function, x, hosts, idx, target_corr, target_finish, base_finish = tensors[i]
            graph = model.encode_functions(fn, edges)
            raw = model.score_encoded(graph, function, x, candidate_hosts=hosts).squeeze(-1)
            corr_all = bound * torch.tanh(raw)
            pred_corr = corr_all[idx]
            regression = F.huber_loss(pred_corr, target_corr, delta=HUBER_DELTA_S)
            pred_finish = base_finish[idx] + pred_corr
            pairs = []
            for a in range(len(target_finish)):
                for b in range(len(target_finish)):
                    if float(target_finish[a] + 1e-9) < float(target_finish[b]):
                        pairs.append(F.softplus((pred_finish[a] - pred_finish[b]) / bound))
            ranking = torch.stack(pairs).mean() if pairs else pred_finish.sum() * 0.0
            loss = regression + PAIRWISE_WEIGHT * ranking
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            epoch_loss.append(float(loss.detach()))
        history.append(float(np.mean(epoch_loss)))
    if not np.isfinite(history).all():
        raise RuntimeError("non-finite training loss; checkpoint not saved")
    model.eval()
    reports = []
    with torch.inference_mode():
        for row, tensors_row in zip(prepared, tensors):
            fn, edges, function, x, hosts, idx, target_corr, target_finish, base_finish = tensors_row
            graph = model.encode_functions(fn, edges)
            raw = model.score_encoded(graph, function, x, candidate_hosts=hosts).squeeze(-1)
            corrected = base_finish + bound * torch.tanh(raw)
            choice = choose_bounded_finish_row(
                row["candidates"], (bound * torch.tanh(raw)).numpy(), bound)
            labeled = {a["node"]: a for a in row["actions"]}
            reports.append({"state_id": row["state_id"], "source": row["source"],
                            "selected_node": choice,
                            "selected_node_labeled": choice in labeled,
                            "selected_target_finish_s": (None if choice not in labeled else
                                labeled[choice]["target_finish_s"]),
                            "best_labeled_node": min(row["actions"],
                                key=lambda a: (a["target_finish_s"], a["node"]))["node"],
                            "scores_s": {str(n): float(corrected[j])
                                         for j, n in enumerate(row["candidate_nodes"])}})
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), checkpoint)
    checkpoint_hash = sha256(checkpoint)
    metadata = {
        "study": "bounded-graph-set-router-v2-training",
        "training_only": True, "evaluation_manifest_opened": False,
        "training_seeds": list(SEEDS), "apps": list(APPS),
        "training_states": len(prepared),
        "labeled_actions": int(sum(len(row["actions"]) for row in prepared)),
        "architecture": {"class": "HierarchicalGraphSetCorrectionRanker",
                         "width": WIDTH, "candidate_dim": len(BOUNDED_CORRECTION_FEATURES),
                         "outputs": ["raw_bounded_finish_correction"],
                         "graph_layers": 2, "host_attention": True,
                         "set_attention": True},
        "candidate_features": list(BOUNDED_CORRECTION_FEATURES),
        "correction_bound_s": bound,
        "bound_rule": "linear-interpolation 95th percentile of absolute raw correction targets in this training set, minimum 0.001 s",
        "target": "F_ref * exp(0.5*(log_mean_ratio+log_p99_ratio)) - candidate_projected_finish_s",
        "runtime_score": "candidate_projected_finish_s + B*tanh(model_raw_correction)",
        "tie_break": "corrected finish, projected finish, transfer seconds, node index",
        "optimizer": {"name": "Adam", "learning_rate": LR,
                      "weight_decay": WEIGHT_DECAY, "epochs": EPOCHS,
                      "seed": INIT_SEED, "huber_delta_s": HUBER_DELTA_S,
                      "pairwise_weight": PAIRWISE_WEIGHT,
                      "gradient_clip_norm": 1.0,
                      "checkpoint_epoch": "final"},
        "normalization": {key: value.astype(float).tolist() for key, value in norm.items()},
        "source_hashes": source_hashes,
        "training_fit_only": {"initial_loss": history[0], "final_loss": history[-1],
                              "selected_labeled_action_count": sum(
                                  bool(x["selected_node_labeled"]) for x in reports),
                              "states": reports},
        "checkpoint": str(checkpoint.relative_to(ROOT)),
        "checkpoint_sha256": checkpoint_hash,
    }
    atomic_json(metadata_path, metadata)
    atomic_json(log_path, {"loss_by_epoch": history, "training_only": True,
                           "evaluation_manifest_opened": False})
    print(json.dumps({"trained": output_stem, "states": len(prepared),
                      "labels": metadata["labeled_actions"],
                      "correction_bound_s": bound,
                      "initial_loss": history[0], "final_loss": history[-1],
                      "checkpoint_sha256": checkpoint_hash}, indent=2), flush=True)


def _training_hashes():
    _, _, _, meta = load_training_sources()
    return {"registered_labels_sha256": meta["dataset_sha256"],
            "registered_selection_sha256": sha256(SELECTION_PATH),
            "training_reservation_sha256": sha256(TRAIN_MANIFEST)}


def fit_bootstrap():
    prepared, hashes = _prepare_training_rows()
    _train_model(prepared, "bootstrap-checkpoint", hashes)


def _run_bootstrap_traces(workers):
    checkpoint = OUT / "bootstrap-checkpoint.pt"
    metadata = OUT / "bootstrap-checkpoint-metadata.json"
    if not checkpoint.is_file() or not metadata.is_file():
        raise FileNotFoundError("bootstrap fit must pass before new-router training traces")
    if json.loads(metadata.read_text()).get("evaluation_manifest_opened") is not False:
        raise RuntimeError("bootstrap checkpoint lacks training-only certification")
    jobs = [("bootstrap", app, seed, checkpoint, None, True)
            for seed in SEEDS for app in APPS]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run_one, job): job for job in jobs}
        for future in as_completed(futures):
            (mode, app, seed, *_), = [futures[future]]
            result, trace = future.result()
            cell_dir = OUT / "interval-bootstrap" / app
            cell_dir.mkdir(parents=True, exist_ok=True)
            stem = _cell_stem(app, seed)
            atomic_json(cell_dir / f"{stem}.result.json", result)
            atomic_json(cell_dir / f"{stem}.intervals.json", trace["intervals"])
            states = [trace["best"][kind] for kind in sorted(trace["best"])]
            write_jsonl(cell_dir / f"{stem}.states.jsonl", states)
            print(json.dumps({"bootstrap_trace": stem,
                              "intervals": len(trace["intervals"]),
                              "on_policy_states": len(states),
                              "choices": {x["kind"]: x["chosen_node"] for x in states},
                              "mean_s": result["metrics"]["avg_makespan"],
                              "p99_s": result["metrics"]["p99_makespan"],
                              "wall_s": round(result["wall_s"], 2)}), flush=True)
    states = [json.loads(line) for path in sorted(
        (OUT / "interval-bootstrap").glob("*/*.states.jsonl"))
        for line in path.read_text().splitlines() if line]
    if len(states) > 16 or any(int(x["seed"]) not in SEEDS or x["app"] not in APPS
                               for x in states):
        raise RuntimeError("on-policy state capture exceeded training reservation")
    if not all((OUT / "interval-bootstrap" / app / f"{_cell_stem(app, seed)}.result.json").is_file()
               for app in APPS for seed in SEEDS):
        raise RuntimeError("missing bootstrap training rollout")
    atomic_json(OUT / "interval-bootstrap" / "complete.json", {
        "training_only": True, "evaluation_manifest_opened": False,
        "cells": 8, "states": len(states), "interval_seconds": INTERVAL_S,
        "selection": "maximum raw projected-finish spread by root/late-bind per cell"})


def _candidate_panel(state):
    rows = state["candidates"]
    by_node = {int(row["node"]): row for row in rows}
    selected = []
    for node in (
        int(state["chosen_node"]),
        int(min(rows, key=lambda r: (float(r["projected_finish_s"]),
                                     float(r["transfer_s"]), int(r["node"])))["node"]),
        int(min(rows, key=lambda r: (float(r["transfer_s"]),
                                     float(r["projected_finish_s"]), int(r["node"])))["node"]),
    ):
        if node not in by_node:
            raise RuntimeError("on-policy panel includes an infeasible node")
        if node not in selected:
            selected.append(node)
    return selected


def freeze_onpolicy_selection():
    completion = OUT / "interval-bootstrap" / "complete.json"
    if not completion.is_file():
        raise FileNotFoundError("all eight bootstrap traces are required before state selection")
    selection_path = OUT / "on-policy-selection.json"
    if selection_path.exists():
        raise FileExistsError("on-policy selection is already frozen; refusing to replace")
    states = [json.loads(line) for path in sorted(
        (OUT / "interval-bootstrap").glob("*/*.states.jsonl"))
        for line in path.read_text().splitlines() if line]
    if any(x.get("outcome_read_before_selection") is not False for x in states):
        raise RuntimeError("on-policy states lack outcome-blind selection certification")
    selected = []
    seen = set()
    for state in sorted(states, key=lambda x: (int(x["seed"]), x["app"], x["kind"])):
        key = (state["app"], int(state["seed"]), state["kind"])
        if key in seen:
            raise RuntimeError("multiple on-policy states selected within a cell/type")
        seen.add(key)
        row = dict(state)
        # Join trace decisions to their exact training rollout identity. This
        # lets counterfactual branches prove they replay the same arrivals and
        # initial placement, while keeping outcomes out of the selection rule.
        baseline_path = (OUT / "interval-bootstrap" / row["app"] /
                         f"{_cell_stem(row['app'], row['seed'])}.result.json")
        baseline = json.loads(baseline_path.read_text())
        row["arrival_hash"] = baseline["arrival_hash"]
        row["initial_layout_hash"] = baseline["initial_layout_hash"]
        row["state_id"] = (f"{row['app']}.s{int(row['seed'])}.{row['kind']}"
                            f".r{int(row['request'])}.t{int(row['task'])}")
        row["panel_nodes"] = _candidate_panel(row)
        row["panel_rule"] = "bootstrap choice, minimum projected finish, minimum transfer; deduplicated"
        selected.append(row)
    atomic_json(selection_path, {
        "study": "bounded-graph-set-router-v2-on-policy-training-selection",
        "training_only": True, "evaluation_manifest_opened": False,
        "seeds": list(SEEDS), "apps": list(APPS),
        "states": selected, "state_count": len(selected),
        "selection_outcome_blind": True,
        "source": "bootstrap router own decisions on eight registered training traces",
    })
    print(json.dumps({"frozen_selection": str(selection_path.relative_to(ROOT)),
                      "states": len(selected),
                      "branch_actions": sum(len(x["panel_nodes"]) for x in selected)}, indent=2),
          flush=True)


def label_onpolicy(workers):
    selection_path = OUT / "on-policy-selection.json"
    selection_doc = json.loads(selection_path.read_text())
    if (selection_doc.get("training_only") is not True or
            selection_doc.get("evaluation_manifest_opened") is not False):
        raise RuntimeError("on-policy selection is not certified training-only")
    checkpoint = OUT / "bootstrap-checkpoint.pt"
    metadata = OUT / "bootstrap-checkpoint-metadata.json"
    labels_dir = OUT / "on-policy-labels"
    labels_dir.mkdir(parents=True, exist_ok=True)
    selection = selection_doc["states"]
    jobs = []
    baselines = {}
    for state in selection:
        app, seed = state["app"], int(state["seed"])
        if seed not in SEEDS or app not in APPS:
            raise RuntimeError("on-policy selection contains a nontraining cell")
        base_path = OUT / "interval-bootstrap" / app / f"{_cell_stem(app, seed)}.result.json"
        base = json.loads(base_path.read_text())
        if (base["arrival_hash"] != state["arrival_hash"] or
                base["initial_layout_hash"] != state["initial_layout_hash"]):
            raise RuntimeError("on-policy state/base trace identity mismatch")
        key = state["state_id"]
        baselines[key] = base
        for node in state["panel_nodes"]:
            if int(node) == int(state["chosen_node"]):
                continue
            outpath = labels_dir / f"{key}.node{int(node)}.json"
            if outpath.exists():
                cached = json.loads(outpath.read_text())
                if (cached.get("state_id") != key or
                        int(cached.get("forced_node", -1)) != int(node) or
                        cached.get("arrival_hash") != base["arrival_hash"] or
                        cached.get("initial_layout_hash") != base["initial_layout_hash"]):
                    raise RuntimeError(f"cached branch identity mismatch: {key}/node{node}")
                if cached.get("label_status") in ("usable", "censored", "failed"):
                    if cached.get("label_status") in ("usable", "censored"):
                        continue
                    archive = outpath.with_name(outpath.stem + ".attempt1.failed.json")
                    if archive.exists():
                        raise FileExistsError(f"failed branch attempt already archived: {archive}")
                    outpath.replace(archive)
            force = {"node": int(node), "target": {
                "kind": state["kind"], "request": int(state["request"]),
                "task": int(state["task"]), "time_s": float(state["time_s"]),
                "event_prefix_sha256": state["event_prefix_sha256"],
                "candidate_nodes": list(state["candidate_nodes"]),
                "completion_node": int(state["completion_node"]),
            }}
            jobs.append(("branch", app, seed, checkpoint, force, False, key))
    # Each branch is a new run from the registered initial state. Existing
    # training outputs are resumed only when their recorded route target agrees.
    if jobs:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(_run_one, job[:6]): job for job in jobs}
            for future in as_completed(futures):
                job = futures[future]
                key = job[6]
                node = int(job[4]["node"])
                baseline = baselines[key]
                outpath = labels_dir / f"{key}.node{node}.json"
                try:
                    result, _ = future.result()
                    if result["forced_applied"] != 1:
                        raise RuntimeError("forced route did not apply exactly once")
                    paired = (result["arrival_hash"] == baseline["arrival_hash"] and
                              result["initial_layout_hash"] == baseline["initial_layout_hash"])
                    if not paired:
                        raise RuntimeError("arrival/layout pairing mismatch")
                    usable = (result.get("completion_status") == "complete" and
                              not result["metrics"]["n_unfinished"] and
                              result["metrics"]["n_completed"] ==
                              baseline["metrics"]["n_completed"])
                    result.update({"state_id": key, "forced_node": node,
                                   "paired": True,
                                   "label_status": "usable" if usable else "censored",
                                   "usable_for_training": bool(usable),
                                   "forced_reference_choice": result.get("router", {}).get(
                                       "forced_reference_choice"),
                                   "training_only": True,
                                   "evaluation_manifest_opened": False})
                    atomic_json(outpath, result)
                    print(json.dumps({"branch_done": key, "node": node,
                                      "status": result["label_status"],
                                      "completed": result["metrics"]["n_completed"],
                                      "arrived": result["metrics"]["n_arrived"],
                                      "mean_s": result["metrics"]["avg_makespan"],
                                      "p99_s": result["metrics"]["p99_makespan"]}), flush=True)
                except Exception as exc:
                    failure = {"state_id": key, "forced_node": node,
                               "arrival_hash": baseline["arrival_hash"],
                               "initial_layout_hash": baseline["initial_layout_hash"],
                               "label_status": "failed", "usable_for_training": False,
                               "error_type": type(exc).__name__, "error": str(exc),
                               "training_only": True,
                               "evaluation_manifest_opened": False}
                    atomic_json(outpath, failure)
                    print(json.dumps({"branch_failed": key, "node": node,
                                      "error": failure["error"]}), flush=True)

    complete_rows = []
    excluded_count = 0
    usable_branch_count = 0
    for state in selection:
        key = state["state_id"]
        baseline = baselines[key]
        outcomes = []
        excluded = []
        by_node = {int(row["node"]): row for row in state["candidates"]}
        for node in state["panel_nodes"]:
            node = int(node)
            if node == int(state["chosen_node"]):
                result = baseline
                role = "bootstrap_choice"
            else:
                path = labels_dir / f"{key}.node{node}.json"
                if not path.is_file():
                    raise RuntimeError(f"missing branch label: {key}/node{node}")
                result = json.loads(path.read_text())
                if result.get("label_status") != "usable":
                    excluded.append({"node": node,
                                     "status": result.get("label_status", "unmarked"),
                                     "error": result.get("error"),
                                     "completed": result.get("metrics", {}).get("n_completed"),
                                     "arrived": result.get("metrics", {}).get("n_arrived")})
                    continue
                usable_branch_count += 1
                min_finish_node = int(min(
                    state["candidates"], key=lambda r: (
                        float(r["projected_finish_s"]), float(r["transfer_s"]),
                        int(r["node"])))["node"])
                role = ("minimum_projected_finish" if node == min_finish_node
                        else "minimum_transfer")
            mean_ratio = float(result["metrics"]["avg_makespan"]) / max(
                float(baseline["metrics"]["avg_makespan"]), 1e-12)
            p99_ratio = float(result["metrics"]["p99_makespan"]) / max(
                float(baseline["metrics"]["p99_makespan"]), 1e-12)
            u = 0.5 * (math.log(mean_ratio) + math.log(p99_ratio))
            f_ref = float(by_node[int(state["chosen_node"])]["projected_finish_s"])
            f_candidate = float(by_node[node]["projected_finish_s"])
            outcomes.append({"node": node, "role": role,
                             "log_mean_ratio": math.log(mean_ratio),
                             "log_p99_ratio": math.log(p99_ratio),
                             "u": u,
                             "target_finish_s": corrected_target(float(state["time_s"]), f_ref, f_candidate, u)[0],
                             "raw_correction_s": corrected_target(float(state["time_s"]), f_ref, f_candidate, u)[1],
                             "mean": result["metrics"]["avg_makespan"],
                             "p99": result["metrics"]["p99_makespan"],
                             "event_hash": result["event_hash"],
                             "forced_applied": result["forced_applied"]})
        complete_rows.append({"state": state, "outcomes": outcomes,
                              "baseline_event_hash": baseline["event_hash"]})
        excluded_count += len(excluded)
        atomic_json(labels_dir / f"{key}.labels.json", {
            "state_id": key, "app": state["app"], "seed": int(state["seed"]),
            "decision": {k: state[k] for k in ("kind", "request", "task", "time_s", "function")},
            "chosen_node": int(state["chosen_node"]),
            "panel_nodes": state["panel_nodes"], "outcomes": outcomes,
            "excluded_branches": excluded,
            "baseline_event_hash": baseline["event_hash"],
            "training_only": True, "evaluation_manifest_opened": False,
            "all_other_routes": "same frozen bootstrap scorer",
            "f7_mover_relayout_lifecycle": "active",
        })
    atomic_json(labels_dir / "complete.json", {
        "training_only": True, "evaluation_manifest_opened": False,
        "states": len(complete_rows),
        "labeled_actions": sum(len(x["outcomes"]) for x in complete_rows),
        "counterfactual_branches": sum(max(0, len(x["outcomes"]) - 1)
                                        for x in complete_rows),
        "usable_counterfactual_branches": usable_branch_count,
        "excluded_counterfactual_branches": excluded_count,
        "selection_sha256": sha256(selection_path),
    })
    print(json.dumps({"on_policy_training_labels_complete": len(complete_rows),
                      "states": len(complete_rows),
                      "actions": sum(len(x["outcomes"]) for x in complete_rows),
                      "usable_counterfactual_branches": usable_branch_count,
                      "excluded_counterfactual_branches": excluded_count}, indent=2),
          flush=True)


def _prepare_final_rows():
    import torch

    base_rows, hashes = _prepare_training_rows()
    selection_doc = json.loads((OUT / "on-policy-selection.json").read_text())
    if selection_doc.get("training_only") is not True:
        raise RuntimeError("on-policy state selection is not training only")
    labels_dir = OUT / "on-policy-labels"
    if not (labels_dir / "complete.json").is_file():
        raise FileNotFoundError("new-router same-state branch labels are incomplete")
    extra = []
    for state in selection_doc["states"]:
        label_path = labels_dir / f"{state['state_id']}.labels.json"
        labeled = json.loads(label_path.read_text())
        if int(state["seed"]) not in SEEDS or labeled.get("training_only") is not True:
            raise RuntimeError("nontraining new-router branch label")
        sc, _, _, _ = scenario_for(state["app"], int(state["seed"]))
        functions, edges = graph_inputs(sc)
        outcomes = labeled["outcomes"]
        if not outcomes:
            continue
        finishes = {int(c["node"]): float(c["projected_finish_s"])
                    for c in state["candidates"]}
        reference_finish = finishes[int(state["chosen_node"])]
        actions = []
        for outcome in outcomes:
            node = int(outcome["node"])
            target, correction = corrected_target(float(state["time_s"]),
                                                    reference_finish, finishes[node],
                                                    float(outcome["u"]))
            actions.append({"node": node, "u": float(outcome["u"]),
                            "target_finish_s": target, "raw_correction_s": correction,
                            "roles": [outcome["role"]]})
        extra.append({
            "state_id": state["state_id"], "app": state["app"],
            "seed": int(state["seed"]), "function": int(state["function"]),
            "functions": functions.numpy(), "edges": edges.numpy(),
            "candidate_nodes": list(map(int, state["candidate_nodes"])),
            "candidates": state["candidates"],
            "actions": actions,
            "source": "bootstrap-router-on-policy-branch-outcomes",
        })
    combined = base_rows + extra
    if len(combined) != 32 + len(extra) or any(
            int(row["seed"]) not in SEEDS for row in combined):
        raise RuntimeError("final training set contains invalid state provenance")
    hashes.update({"on_policy_selection_sha256": sha256(OUT / "on-policy-selection.json"),
                   "on_policy_labels_complete_sha256": sha256(labels_dir / "complete.json")})
    return combined, hashes


def fit_final():
    prepared, hashes = _prepare_final_rows()
    _train_model(prepared, "repaired-checkpoint", hashes)


def compare_final_training(workers):
    """Run the frozen router on registered training traces only."""
    checkpoint = OUT / "repaired-checkpoint.pt"
    metadata_path = OUT / "repaired-checkpoint-metadata.json"
    label_complete = OUT / "on-policy-labels" / "complete.json"
    compare_dir = OUT / "repaired-training-comparison"
    if not checkpoint.is_file() or not metadata_path.is_file():
        raise FileNotFoundError("final Graph–Set checkpoint must be trained first")
    if not label_complete.is_file():
        raise FileNotFoundError("completed on-policy training labels are required")
    metadata = json.loads(metadata_path.read_text())
    labels = json.loads(label_complete.read_text())
    if (metadata.get("training_only") is not True or
            metadata.get("evaluation_manifest_opened") is not False or
            labels.get("training_only") is not True or
            labels.get("evaluation_manifest_opened") is not False):
        raise RuntimeError("checkpoint or labels are not certified training-only")
    if sha256(checkpoint) != metadata.get("checkpoint_sha256"):
        raise RuntimeError("final checkpoint checksum mismatch")
    if compare_dir.exists():
        raise FileExistsError(f"training comparison already exists: {compare_dir}")

    jobs = [("repaired-graph-set", app, seed, checkpoint, None, False)
            for seed in SEEDS for app in APPS]
    results = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run_one, job): job for job in jobs}
        for future in as_completed(futures):
            _, app, seed, *_ = futures[future]
            result, _ = future.result()
            reference = json.loads((STAGE1 / f"{app}.s{seed}.completion-time.json").read_text())
            f7 = json.loads((STAGE1 / f"{app}.s{seed}.f7.json").read_text())
            for label, row in (("completion-time", reference), ("F7", f7)):
                if (result["arrival_hash"] != row["arrival_hash"] or
                        result["initial_layout_hash"] != row["initial_layout_hash"]):
                    raise RuntimeError(f"{app}.s{seed} does not match its {label} reference inputs")
            metrics = ("avg_makespan", "p50_makespan", "p99_makespan")
            paired = {label: {
                metric: float(result["metrics"][metric]) - float(row["metrics"][metric])
                for metric in metrics
            } for label, row in (("completion-time", reference), ("F7", f7))}
            results.append({"app": app, "seed": int(seed), "learned": result,
                            "paired_delta_s": paired,
                            "arrival_hash": result["arrival_hash"],
                            "initial_layout_hash": result["initial_layout_hash"]})
            atomic_json(OUT / "repaired-partial" / f"{app}.s{seed}.json", results[-1])
            print(json.dumps({"training_cell_done": f"{app}.s{seed}",
                              "mean_s": result["metrics"]["avg_makespan"],
                              "p99_s": result["metrics"]["p99_makespan"],
                              "delta_mean_vs_completion": paired["completion-time"]["avg_makespan"],
                              "delta_p99_vs_completion": paired["completion-time"]["p99_makespan"]}),
                  flush=True)

    compare_dir.mkdir(parents=True)
    rows_path = compare_dir / "training-cells.json"
    atomic_json(rows_path, {"study": "bounded-graph-set-router-v2-training-cell-comparison",
        "training_only": True, "evaluation_manifest_opened": False,
        "checkpoint_sha256": metadata["checkpoint_sha256"],
        "training_labels_complete_sha256": sha256(label_complete),
        "cells": results})
    summary = {"study": "bounded-graph-set-router-v2-training-cell-comparison",
        "training_only": True, "evaluation_manifest_opened": False,
        "cells": len(results), "complete_cells": sum(
            row["learned"].get("completion_status") == "complete" for row in results),
        "checkpoint_sha256": metadata["checkpoint_sha256"],
        "paired_mean_delta_s": {}, "paired_p99_delta_s": {}}
    for baseline in ("completion-time", "F7"):
        for metric, field in (("avg_makespan", "paired_mean_delta_s"),
                              ("p99_makespan", "paired_p99_delta_s")):
            deltas = [row["paired_delta_s"][baseline][metric] for row in results]
            summary[field][baseline] = {"mean": float(np.mean(deltas)),
                                        "per_cell": deltas}
    atomic_json(compare_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2), flush=True)


def compare_direct_outcome_training(workers):
    """Compare a frozen direct-outcome scorer on the registered training cells."""
    checkpoint = OUT / "direct-outcome-checkpoint.pt"
    metadata_path = OUT / "direct-outcome-checkpoint-metadata.json"
    metadata = json.loads(metadata_path.read_text())
    if (metadata.get("training_only") is not True or
            metadata.get("evaluation_manifest_opened") is not False or
            sha256(checkpoint) != metadata.get("checkpoint_sha256")):
        raise RuntimeError("direct-outcome checkpoint failed provenance/hash gate")
    compare_dir = OUT / "direct-outcome-training-comparison"
    partial_dir = OUT / "direct-outcome-partial"
    if compare_dir.exists():
        raise FileExistsError(f"training comparison already exists: {compare_dir}")
    partial_dir.mkdir(parents=True, exist_ok=True)

    repaired_doc = json.loads((OUT / "repaired-training-comparison" /
                               "training-cells.json").read_text())
    if (repaired_doc.get("training_only") is not True or
            repaired_doc.get("evaluation_manifest_opened") is not False or
            repaired_doc.get("checkpoint_sha256") !=
            json.loads((OUT / "repaired-checkpoint-metadata.json").read_text())
            .get("checkpoint_sha256")):
        raise RuntimeError("repaired-router training comparison failed provenance check")
    repaired_by_key = {(x["app"], int(x["seed"])): x["learned"]
                       for x in repaired_doc["cells"]}
    if set(repaired_by_key) != {(app, seed) for app in APPS for seed in SEEDS}:
        raise RuntimeError("expected all eight repaired Graph–Set training cells")
    jobs = [("direct-outcome-graph-set", app, seed, checkpoint, None, False)
            for seed in SEEDS for app in APPS]
    cells = []
    pending = []

    def assemble(app, seed, result):
        if (result.get("completion_status") != "complete" or
                result["metrics"].get("n_unfinished") != 0 or
                result["metrics"].get("n_completed") !=
                result["metrics"].get("n_arrived")):
            raise RuntimeError(f"incomplete direct-outcome cell: {app}.s{seed}")
        repaired = repaired_by_key[(app, int(seed))]
        refs = {}
        for label, path in (
                ("completion-time", STAGE1 / f"{app}.s{seed}.completion-time.json"),
                ("F7", STAGE1 / f"{app}.s{seed}.f7.json")):
            refs[label] = json.loads(path.read_text())
        for label, baseline in [("repaired Graph–Set", repaired), *refs.items()]:
            if (result["arrival_hash"] != baseline.get("arrival_hash") or
                    result["initial_layout_hash"] != baseline.get("initial_layout_hash")):
                raise RuntimeError(f"{app}.s{seed} input mismatch vs {label}")
        metrics = ("avg_makespan", "p50_makespan", "p99_makespan")
        baselines = {"repaired-Graph–Set": repaired,
                     "completion-time": refs["completion-time"], "F7": refs["F7"]}
        deltas = {name: {metric: float(result["metrics"][metric]) -
                         float(baseline["metrics"][metric])
                         for metric in metrics}
                  for name, baseline in baselines.items()}
        return {"app": app, "seed": int(seed), "direct_outcome": result,
                "baselines": baselines, "paired_delta_s": deltas,
                "matched_arrival_and_initial_layout": True}

    for job in jobs:
        _, app, seed, *_ = job
        saved = partial_dir / f"{app}.s{seed}.json"
        if saved.is_file():
            saved_row = json.loads(saved.read_text())
            result = saved_row.get("direct_outcome", {})
            if (saved_row.get("app") != app or
                    int(saved_row.get("seed", -1)) != int(seed) or
                    result.get("router", {}).get("learned_scorer", {}).get(
                        "checkpoint_sha256") != metadata["checkpoint_sha256"]):
                raise RuntimeError(f"saved direct-outcome cell failed resume validation: {saved}")
            row = assemble(app, seed, result)
            cells.append(row)
            atomic_json(saved, row)
        else:
            pending.append(job)

    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_run_one, job): job for job in pending}
        for future in as_completed(futures):
            _, app, seed, *_ = futures[future]
            result, _ = future.result()
            row = assemble(app, seed, result)
            cells.append(row)
            atomic_json(partial_dir / f"{app}.s{seed}.json", row)
            print(json.dumps({
                "direct_outcome_cell_done": f"{app}.s{seed}",
                "mean_s": result["metrics"]["avg_makespan"],
                "p99_s": result["metrics"]["p99_makespan"],
                "delta_mean_vs_repaired": row["paired_delta_s"]["repaired-Graph–Set"]["avg_makespan"],
                "delta_p99_vs_repaired": row["paired_delta_s"]["repaired-Graph–Set"]["p99_makespan"],
                "inference_ms_p95": result["router"].get("learned_scorer", {}).get("inference_ms_p95")
            }), flush=True)

    cells.sort(key=lambda x: (x["app"], x["seed"]))
    compare_dir.mkdir(parents=True)
    atomic_json(compare_dir / "training-cells.json", {
        "study": "direct-outcome-graph-set-training-cell-comparison",
        "training_only": True, "evaluation_manifest_opened": False,
        "checkpoint_sha256": metadata["checkpoint_sha256"],
        "cells": cells})
    summary = {"study": "direct-outcome-graph-set-training-cell-comparison",
        "training_only": True, "evaluation_manifest_opened": False,
        "cells": len(cells), "complete_cells": len(cells),
        "checkpoint_sha256": metadata["checkpoint_sha256"],
        "by_app": {}}
    for app in APPS:
        app_rows = [x for x in cells if x["app"] == app]
        summary["by_app"][app] = {"routers": {}}
        for label, getter in (
                ("direct-outcome Graph–Set", lambda x: x["direct_outcome"]),
                ("repaired Graph–Set", lambda x: x["baselines"]["repaired-Graph–Set"]),
                ("completion-time", lambda x: x["baselines"]["completion-time"]),
                ("F7", lambda x: x["baselines"]["F7"])):
            records = [getter(x) for x in app_rows]
            summary["by_app"][app]["routers"][label] = {
                metric: float(np.mean([float(r["metrics"][metric]) for r in records]))
                for metric in ("avg_makespan", "p50_makespan", "p99_makespan")}
        summary["by_app"][app]["paired_delta_mean_s"] = {
            label: float(np.mean([x["paired_delta_s"][label]["avg_makespan"]
                                  for x in app_rows]))
            for label in ("repaired-Graph–Set", "completion-time", "F7")}
        summary["by_app"][app]["paired_delta_p99_s"] = {
            label: float(np.mean([x["paired_delta_s"][label]["p99_makespan"]
                                  for x in app_rows]))
            for label in ("repaired-Graph–Set", "completion-time", "F7")}
    atomic_json(compare_dir / "summary.json", summary)
    print(json.dumps(summary, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("trace-reference", "fit-bootstrap",
        "trace-bootstrap", "freeze-onpolicy-selection", "label-onpolicy", "fit-final",
        "compare-final-training", "compare-direct-outcome-training"))
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    if args.workers < 1 or args.workers > 8:
        parser.error("--workers must be in 1..8")
    OUT.mkdir(parents=True, exist_ok=True)
    if args.stage == "trace-reference":
        trace_reference(args.workers)
    elif args.stage == "fit-bootstrap":
        fit_bootstrap()
    elif args.stage == "trace-bootstrap":
        _run_bootstrap_traces(args.workers)
    elif args.stage == "freeze-onpolicy-selection":
        freeze_onpolicy_selection()
    elif args.stage == "label-onpolicy":
        label_onpolicy(args.workers)
    elif args.stage == "fit-final":
        fit_final()
    elif args.stage == "compare-final-training":
        compare_final_training(args.workers)
    elif args.stage == "compare-direct-outcome-training":
        compare_direct_outcome_training(args.workers)


if __name__ == "__main__":
    main()
