"""Frozen bounded MapReduce D3QN comparison: Graph--Set versus information-matched MLP."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import signal
import sys
from time import perf_counter

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.modrl_d3qn import (GraphSetDuelingQ, ObservationNormalizer,
                             PaddedMLPDuelingQ, PrioritizedReplay,
                             TailExcessReward, d3qn_update, polyak_update)
from dfps.modrl_router import (ModRLGraphSetScorer,
                               build_runtime_observation)
from dfps.projected_router import CompletionTimeRouter
from testbed import frozen_live
from testbed.diag.completion_time_router_scenario import digest_arrivals, scenario

STUDY = "modrl-graph-set-mlp-mapreduce-pilot-v1"
APP = "660.map-reduce"
RESERVATION_DIR = ROOT / "results/host-network/modrl-graph-set-mlp-pilot-v1"
OUT = ROOT / "output/data-analysis/modrl-graph-set-mlp-pilot-v1"
TRAIN_RESERVATION = RESERVATION_DIR / "training-reservation.json"
DEV_RESERVATION = RESERVATION_DIR / "development-reservation.json"
TRAIN_REFS = OUT / "training-reference"
NORMALIZER_DIR = OUT / "normalizer-capture"
TRAIN_DIR = OUT / "training"
DEV_DIR = OUT / "development"
FREEZE_FILE = OUT / "frozen-study-inputs.json"
NORMALIZER_FILE = OUT / "training-normalizer.json"
TAU_FILE = OUT / "training-reward-threshold.json"

# Frozen pilot protocol. These are learning-budget choices, not tuned outcomes.
GRAPH = {"width": 32, "heads": 4, "graph_layers": 2}
# MapReduce expands to 10 DAG tasks and 9 function types; exact padding avoids
# giving the MLP an unnecessarily sparse 64-task input while retaining every
# raw Graph--Set observation field.
MLP = {"max_tasks": 10, "max_functions": 9, "max_nodes": 10, "width": 32}
ANALYTIC_SCALE_S = 0.25
TRAINING_EPISODE_LIMIT = 400_000
TRANSITIONS_PER_ROW = 4096
REPLAY_CAPACITY = 3 * TRANSITIONS_PER_ROW
REPLAY_ALPHA = 0.6
REPLAY_PRIORITY_FLOOR = 0.001
REPLAY_PROBABILITY_FLOOR = 1e-6
BATCH_SIZE = 32
UPDATES_PER_ROW = 256
LEARNING_RATE = 1e-4
TARGET_POLYAK = 0.005
PRIORITY_BETA = 0.4
LAMBDA_PER_S = 0.0
GRADIENT_CLIP = 10.0
EPSILON = 0.10
BASE_TORCH_SEED = 20_261_214
BOOTSTRAP_SEED = 20_261_214
BOOTSTRAP_REPLICATES = 10_000
TIMEOUT_S = 10_800
DURATION_S = 960.0
WARMUP_S = 60.0
MAX_DRAIN_S = 600.0
METRICS = ("avg_makespan", "p50_makespan", "p95_makespan", "p99_makespan",
           "n_arrived", "n_completed", "n_unfinished", "n_moved",
           "same_node_mb", "same_host_mb", "cross_host_mb", "mb_relocated",
           "event_hash")
FREEZE_SOURCES = (
    "knowledge/synthesis/modrl-graph-set-mlp-mapreduce-pilot.md",
    "testbed/diag/modrl_graph_set_mlp_pilot.py",
    "testbed/diag/reserve_modrl_graph_set_mlp_pilot.py",
    "testbed/diag/index_modrl_trace_metadata.py",
    "testbed/diag/completion_time_router_scenario.py",
    "testbed/diag/modrl_router_parity_map_reduce.py",
    "testbed/sebs_scenario.py", "testbed/frozen_live.py",
    "testbed/sebs_profiles.json",
    "data/traces_cache/F1_dev_top200_devsel.npy",
    "output/data-analysis/frozen2.py", "config/assumptions.yaml",
    "config/paper_constants.yaml",
    "dfps/model.py", "dfps/sebsflow.py", "dfps/traces.py", "dfps/nsga2.py",
    "dfps/solution.py", "dfps/root_routing.py", "dfps/queue_transfer.py",
    "dfps/variants.py",
    "dfps/modrl_d3qn.py", "dfps/modrl_router.py",
    "dfps/projected_router.py", "dfps/sim.py",
    "dfps/dispatchers.py", "dfps/o3s.py", "dfps/controllers.py",
    "dfps/network.py", "dfps/dispatch_priority.py",
    "output/data-analysis/d3s_headroom.py",
    "output/data-analysis/frozen_sweep.py",
    "output/data-analysis/new_layer_sweep.py",
    "testbed/network_profiles/host1-lan-120.json",
    "input/data/workflows/sebs-flow/600.workflows/660.map-reduce/definition.json",
    "output/data-analysis/modrl-graph-set-mlp-pilot-v1/identifiable-exclusions.json",
    "tests/test_modrl_online_router.py",
    "tests/test_modrl_episode_reservoir.py",
    "output/data-analysis/modrl-router-parity-v1/full-forward-mapreduce-v7/parity-summary.json",
) + tuple(str(path.relative_to(ROOT)) for path in sorted((ROOT / "dfps").glob("*.py")))


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha_json(value) -> str:
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()).hexdigest()


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def reservation(path: Path, split: str):
    value = json.loads(path.read_text(encoding="utf-8"))
    if (value.get("study") != STUDY or value.get("metadata_only") is not True or
            value.get("outcomes_opened") is not False or value.get("split") != split):
        raise RuntimeError(f"invalid metadata-only {split} reservation")
    seeds = list(map(int, value.get("seeds", [])))
    segments = value.get("segments", {})
    if len(seeds) != 3 or len(set(seeds)) != 3 or set(map(str, seeds)) != set(segments):
        raise RuntimeError(f"{split} split must contain three complete reserved windows")
    rows = []
    for seed in seeds:
        segment = segments[str(seed)]
        rows.append((seed, segment))
    return value, rows


def freeze_inputs():
    if FREEZE_FILE.exists():
        raise SystemExit(f"freeze already exists; refusing overwrite: {FREEZE_FILE}")
    train, train_rows = reservation(TRAIN_RESERVATION, "training")
    dev, dev_rows = reservation(DEV_RESERVATION, "development")
    train_source_rows = {int(row["trace_row"]) for _, row in train_rows}
    dev_source_rows = {int(row["trace_row"]) for _, row in dev_rows}
    if train_source_rows & dev_source_rows:
        raise RuntimeError("training and development source rows overlap")
    source_hashes = {path: sha(ROOT / path) for path in FREEZE_SOURCES}
    record = {
        "study": STUDY, "frozen_before_outcomes": True,
        "training_reservation_sha256": sha(TRAIN_RESERVATION),
        "development_reservation_sha256": sha(DEV_RESERVATION),
        "same_state_parity_summary_sha256": sha(
            ROOT / "output/data-analysis/modrl-router-parity-v1/full-forward-mapreduce-v7/parity-summary.json"),
        "source_code_sha256": source_hashes,
        "training_rows": train_source_rows and sorted(train_source_rows),
        "development_rows": sorted(dev_source_rows),
        "train_seeds": [seed for seed, _ in train_rows],
        "development_seeds": [seed for seed, _ in dev_rows],
        "single_workload": APP,
        "scenario": {"arrival_source": "Azure F1", "rho_nominal": 0.5,
                     "nodes": 10, "capacity": "CAP-W2 rounded",
                     "network": "HOST-1", "warmup_s": WARMUP_S,
                     "measurement_duration_s": DURATION_S,
                     "maximum_drain_s": MAX_DRAIN_S,
                     "task_draws": "common keyed service draws by function/request/task"},
        "arms": ["native-F7", "completion-time", "Graph-Set-D3QN", "information-matched-MLP-D3QN"],
        "shared_controller_components": [
            "F7 sizing", "F7 scheduled re-layout", "F7 mover", "F7 lifecycle",
            "same workflow and task inputs", "same feasible action mask"],
        "model": {"graph_set": GRAPH, "mlp": MLP,
                  "analytic_scale_s": ANALYTIC_SCALE_S,
                  "same decision-time observation schema, normalizer, action mask, reward, optimizer, update budget and rows": True,
                  "raw node IDs": "excluded from learned features; only deterministic tie-break",
                  "training initializations": {"Graph-Set": BASE_TORCH_SEED,
                                               "MLP": BASE_TORCH_SEED + 1}},
        "training": {"episodes_per_model": 3,
                     "training_rows_order": [seed for seed, _ in train_rows],
                     "epsilon": EPSILON, "transitions_sampled_per_row": TRANSITIONS_PER_ROW,
                     "sampling": "uniform Algorithm-R reservoir over all episode transitions; distinct RNG from epsilon-greedy actions",
                     "episode_transition_limit": TRAINING_EPISODE_LIMIT,
                     "prioritized_replay_capacity": REPLAY_CAPACITY,
                     "prioritized_replay_alpha": REPLAY_ALPHA,
                     "priority_floor": REPLAY_PRIORITY_FLOOR,
                     "probability_floor": REPLAY_PROBABILITY_FLOOR,
                     "optimizer": "Adam", "learning_rate": LEARNING_RATE,
                     "batch_size": BATCH_SIZE, "updates_per_training_row": UPDATES_PER_ROW,
                     "priority_beta": PRIORITY_BETA,
                     "target_polyak": TARGET_POLYAK,
                     "elapsed_time_discount_lambda_per_s": LAMBDA_PER_S,
                     "gradient_clip": GRADIENT_CLIP,
                     "checkpoint": "final after third row; no checkpoint selection"},
        "reward": {"implementation": "TailExcessReward (unchanged)",
                   "tau_and_scale": "median native-F7 training-row P99, frozen before model training",
                   "lambda_per_s": LAMBDA_PER_S,
                   "no development outcomes used for reward or normalization": True},
        "normalizer": "fit from all completion-time observations on the three training rows; frozen and shared by both models",
        "normalizer_observation_sampling": "deterministically capture every 100th router callback in chronological order per training row; this only estimates training-feature statistics and the capture scorer still returns the exact completion-time choice at every callback",
        "development": {"one_time_rows": [seed for seed, _ in dev_rows],
                        "no hyperparameter/checkpoint selection": True,
                        "execution": "run all four arms of each matched source row on one host; independent source rows may be distributed across helpers",
                        "formal evaluation data": "closed; none used"},
        "primary_metric": "paired geometric-mean arrival-to-completion workflow P99 ratio Graph-Set / MLP across 3 source-disjoint development rows",
        "primary_pass_gate": "Graph-Set geometric-mean P99 ratio <= 0.98 and Graph-Set has lower P99 on at least 2 of 3 development rows",
        "performance_reference_gate": "Graph-Set geometric-mean P99 ratio to native F7 <= 1.05 and no individual row > 1.10",
        "secondary_reference": "completion-time router; per-row P99 and all completion/move/traffic metrics",
        "uncertainty": "report all three independent row pairs and source-row bootstrap interval descriptively; n=3 is exploratory, not confirmatory",
        "bootstrap": {"resamples": BOOTSTRAP_REPLICATES,
                      "seed": BOOTSTRAP_SEED,
                      "sampling_unit": "source row, paired within row",
                      "interpretation": "descriptive only at n=3"},
        "decision_overhead": "report scorer mean and P95 per callback, total scorer CPU, and end-to-end wall time; no hard cutoff",
        "provenance": "documented limited-provenance development evidence; prior audit certified 0/200 globally clean under conservative rule and left 14,110 outcome-marked files unresolved; no confirmatory/generalization claim",
        "no_tuning_after_development_open": True,
        "simulation_cell_budget": 24,
        "cell_count": {"native_F7_training": 3,
                       "completion_time_normalizer_capture_training": 3,
                       "Graph_Set_training": 3, "MLP_training": 3,
                       "development_all_four_arms": 12},
        "metadata_only": True,
    }
    record["frozen_payload_sha256"] = sha_json(record)
    atomic(FREEZE_FILE, record)
    return record


def verify_frozen_inputs():
    frozen = json.loads(FREEZE_FILE.read_text(encoding="utf-8"))
    payload = dict(frozen)
    recorded_payload_hash = payload.pop("frozen_payload_sha256", None)
    if recorded_payload_hash != sha_json(payload):
        raise RuntimeError("frozen study-input record checksum mismatch")
    if sha(TRAIN_RESERVATION) != frozen["training_reservation_sha256"]:
        raise RuntimeError("training reservation changed after freeze")
    if sha(DEV_RESERVATION) != frozen["development_reservation_sha256"]:
        raise RuntimeError("development reservation changed after freeze")
    current = {path: sha(ROOT / path) for path in FREEZE_SOURCES}
    if current != frozen["source_code_sha256"]:
        changed = sorted(key for key in current
                         if current[key] != frozen["source_code_sha256"].get(key))
        raise RuntimeError(f"frozen study code/input changed: {changed}")
    return frozen


class DrawLedger:
    """Record one duration per task key and hash independently of execution order."""
    def __init__(self, base):
        if not hasattr(base, "for_run"):
            raise TypeError("matched study requires keyed task service draws")
        self.base = base
        self.values = {}
        self.calls = 0

    def for_run(self, function, request_id, task_id):
        key = (int(function), int(request_id), int(task_id))
        value = float(self.base.for_run(*key))
        old = self.values.setdefault(key, value)
        if old != value:
            raise RuntimeError(f"keyed duration changed within a run at {key}")
        self.calls += 1
        return value

    def digest(self):
        h = hashlib.sha256()
        for key, value in sorted(self.values.items()):
            h.update(json.dumps([*key, value], separators=(",", ":"),
                                allow_nan=False).encode())
            h.update(b"\n")
        return h.hexdigest()


class NormalizerCaptureScorer:
    """Fit training-only feature statistics while returning exact CT choices."""
    name = "completion_time_normalizer_capture"
    requires_live_state = True

    def __init__(self, normalizer, *, stride=100):
        self.normalizer = normalizer
        self.calls = 0
        self.stride = int(stride)
        self.captured = 0

    def rank_state(self, sim, function, source, candidates, decision_time, *,
                   request=None, task_id=None, decision_kind=None,
                   planned_plan=None, router=None):
        self.calls += 1
        if self.calls % self.stride == 0:
            obs = build_runtime_observation(
                sim, request=request, task_id=task_id, candidates=candidates,
                router=router, planned_plan=planned_plan)
            self.normalizer.update(obs)
            self.captured += 1
        return int(min(candidates, key=lambda row: (
            float(row["projected_finish_s"]), float(row["transfer_s"]),
            int(row["node"])))["node"])

    def stats(self):
        return {"name": self.name, "router_callbacks": self.calls,
                "normalizer_observations": self.captured,
                "capture_stride": self.stride}


def timeout(*_):
    raise TimeoutError(f"pilot simulation exceeded {TIMEOUT_S}s")


def model_for(kind):
    if kind == "graph-set":
        return GraphSetDuelingQ(**GRAPH, analytic_scale_s=ANALYTIC_SCALE_S)
    if kind == "mlp":
        return PaddedMLPDuelingQ(**MLP, analytic_scale_s=ANALYTIC_SCALE_S)
    raise ValueError(f"unknown model {kind}")


def run_sim(seed, segment, arm, *, normalizer=None, fit_normalizer=False,
            model=None, training=False, replay=None, reward=None,
            scorer_seed=0):
    started = perf_counter()
    sc, sampler, initial = scenario(APP, int(seed))
    actual_segment = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
    expected_segment = (int(segment["trace_row"]), int(segment["trace_offset_min"]))
    if actual_segment != expected_segment:
        raise RuntimeError(f"reserved source window changed: {actual_segment} != {expected_segment}")
    draw = DrawLedger(sampler)
    arrival_hash = digest_arrivals(sc)
    initial_hash = hashlib.sha256(np.asarray(initial).tobytes()).hexdigest()
    router = None
    scorer = None
    if arm == "completion-time-capture":
        if normalizer is None or normalizer.frozen:
            raise RuntimeError("normalizer capture requires a mutable normalizer")
        scorer = NormalizerCaptureScorer(normalizer)
        router = CompletionTimeRouter(learned_scorer=scorer)
    elif arm == "completion-time":
        router = CompletionTimeRouter()
    elif arm in {"graph-set", "mlp"}:
        if model is None or normalizer is None or not normalizer.frozen:
            raise RuntimeError("learned routing requires a model and frozen normalizer")
        scorer = ModRLGraphSetScorer(
            model, training=training, epsilon=EPSILON if training else None,
            seed=int(scorer_seed), replay=replay,
            tail_reward=reward if training else None,
            normalizer=normalizer,
            max_episode_transitions=(TRAINING_EPISODE_LIMIT if training else None),
            episode_replay_sample_size=(TRANSITIONS_PER_ROW if training else None))
        if training:
            scorer.reset_episode()
        router = CompletionTimeRouter(learned_scorer=scorer)
    elif arm != "native-F7":
        raise ValueError(f"unknown arm {arm}")

    sim, adjuster = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=WARMUP_S,
        duration=DURATION_S, exec_sampler=draw,
        drain_factor=MAX_DRAIN_S / DURATION_S)
    if router is not None:
        sim.dispatcher = router.roots
        sim.router_policy = router
    sim.track_res = True
    label = f"{arm}.s{seed}"
    heartbeat = OUT / "heartbeats" / f"{label}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "20"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(TIMEOUT_S)
    before_replay = len(replay) if replay is not None else 0
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if int(raw.get("n_unfinished", 0)) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete run {label}: {raw.get('n_completed')}/{raw.get('n_arrived')}")
    if router is not None and router.no_destination:
        raise RuntimeError(f"no feasible router action in {label}: {router.no_destination}")
    scorer_stats = None if scorer is None else scorer.stats()
    if training:
        if scorer.episode_status != "complete" or scorer.episode_discard_reason:
            raise RuntimeError(f"training trajectory invalid in {label}: {scorer.episode_status}")
        if len(replay) - before_replay != TRANSITIONS_PER_ROW:
            raise RuntimeError(
                f"balanced transition reservoir mismatch in {label}: "
                f"{len(replay) - before_replay} != {TRANSITIONS_PER_ROW}")
        scorer_stats["episode_transition_count"] = int(scorer.episode_transition_count)
        scorer_stats["episode_transitions_retained_before_release"] = TRANSITIONS_PER_ROW
    return {
        "study": STUDY, "app": APP, "seed": int(seed), "arm": arm,
        "frozen_inputs_sha256": sha(FREEZE_FILE),
        "trace_row": actual_segment[0], "trace_offset_min": actual_segment[1],
        "arrival_sha256": arrival_hash, "initial_layout_sha256": initial_hash,
        "keyed_draw_calls": draw.calls,
        "keyed_draw_unique_tasks": len(draw.values),
        "keyed_draw_values_sha256": draw.digest(),
        "metrics": {key: raw.get(key) for key in METRICS},
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router_stats": None if router is None else router.stats(),
        "scorer_stats": scorer_stats,
        "wall_s": perf_counter() - started,
        "runtime_environment": {
            "hostname": platform.node(), "platform": platform.platform(),
            "machine": platform.machine(), "processor": platform.processor(),
            "python": platform.python_version(), "numpy": np.__version__,
            "torch": torch.__version__, "torch_threads": torch.get_num_threads(),
        },
        "training": bool(training),
    }


def cell_path(folder: Path, arm: str, seed: int):
    return folder / f"{APP}.s{seed}.{arm}.json"


def run_references():
    verify_frozen_inputs()
    _, rows = reservation(TRAIN_RESERVATION, "training")
    if NORMALIZER_FILE.exists():
        norm = load_normalizer()
        if not TAU_FILE.exists():
            f7_rows = [json.loads(cell_path(TRAIN_REFS, "native-F7", seed).read_text())
                       for seed, _ in rows]
            tau = float(np.median([row["metrics"]["p99_makespan"] for row in f7_rows]))
            if not math.isfinite(tau) or tau <= 0:
                raise RuntimeError("invalid training-only native-F7 P99 reward threshold")
            atomic(TAU_FILE, {"study": STUDY, "derived_from": "native-F7 training rows only",
                              "seed_order": [seed for seed, _ in rows],
                              "p99_s_by_seed": {str(row["seed"]): row["metrics"]["p99_makespan"]
                                                for row in f7_rows},
                              "tau_s": tau, "scale_s": tau,
                              "lambda_per_s": LAMBDA_PER_S})
        tau_record = json.loads(TAU_FILE.read_text(encoding="utf-8"))
        return {"f7_cells": len(rows), "normalizer_capture_cells": len(rows),
                "tau_s": float(tau_record["tau_s"]),
                "normalizer_sha256": json.loads(NORMALIZER_FILE.read_text())["state_sha256"],
                "resumed_from_frozen_normalizer": norm.frozen}
    normalizer = ObservationNormalizer()
    accumulator_path = NORMALIZER_DIR / "running-statistics.json"
    captured_seeds = []
    if accumulator_path.exists():
        accumulator = json.loads(accumulator_path.read_text(encoding="utf-8"))
        for key, row in accumulator["stats"].items():
            count, mean, m2 = row
            normalizer._stats[key] = (int(count), np.asarray(mean, dtype=np.float64),
                                      np.asarray(m2, dtype=np.float64))
        captured_seeds = list(map(int, accumulator["captured_seeds"]))
    for seed, segment in rows:
        f7_path = cell_path(TRAIN_REFS, "native-F7", seed)
        if not f7_path.exists():
            atomic(f7_path, run_sim(seed, segment, "native-F7"))
        cap_path = cell_path(NORMALIZER_DIR, "completion-time-capture", seed)
        if cap_path.exists() and seed not in captured_seeds:
            orphan = cap_path.with_name(cap_path.stem + ".unindexed.json")
            cap_path.replace(orphan)
        elif seed in captured_seeds and not cap_path.exists():
            raise RuntimeError(
                f"normalizer accumulator has seed {seed} but its capture result is missing")
        if not cap_path.exists():
            atomic(cap_path, run_sim(seed, segment, "completion-time-capture",
                                     normalizer=normalizer))
            captured_seeds.append(seed)
            atomic(accumulator_path, {
                "study": STUDY, "captured_seeds": captured_seeds,
                "stats": {key: [int(count), mean.tolist(), m2.tolist()]
                          for key, (count, mean, m2) in normalizer._stats.items()}})
    if normalizer.frozen:
        raise RuntimeError("normalizer should not already be frozen before capture")
    normalizer.freeze()
    state = normalizer.state_dict()
    atomic(NORMALIZER_FILE, {"study": STUDY, "fit_split": "training",
                             "seed_order": [seed for seed, _ in rows],
                             "state": state, "state_sha256": sha_json(state)})
    f7_rows = [json.loads(cell_path(TRAIN_REFS, "native-F7", seed).read_text())
               for seed, _ in rows]
    capture_rows = [json.loads(cell_path(NORMALIZER_DIR, "completion-time-capture", seed).read_text())
                    for seed, _ in rows]
    for seed, f7, capture in zip((s for s, _ in rows), f7_rows, capture_rows):
        matched = lambda item: (item["arrival_sha256"], item["initial_layout_sha256"],
                               item["keyed_draw_values_sha256"],
                               item["metrics"]["n_arrived"],
                               item["metrics"]["n_completed"])
        if matched(f7) != matched(capture):
            raise RuntimeError(f"training reference inputs/cohorts do not match for seed {seed}")
    tau = float(np.median([row["metrics"]["p99_makespan"] for row in f7_rows]))
    if not math.isfinite(tau) or tau <= 0:
        raise RuntimeError("invalid training-only native-F7 P99 reward threshold")
    atomic(TAU_FILE, {"study": STUDY, "derived_from": "native-F7 training rows only",
                      "seed_order": [seed for seed, _ in rows],
                      "p99_s_by_seed": {str(row["seed"]): row["metrics"]["p99_makespan"]
                                        for row in f7_rows},
                      "tau_s": tau, "scale_s": tau, "lambda_per_s": LAMBDA_PER_S})
    return {"f7_cells": len(rows), "normalizer_capture_cells": len(rows),
            "tau_s": tau, "normalizer_sha256": sha_json(state)}


def load_normalizer():
    record = json.loads(NORMALIZER_FILE.read_text(encoding="utf-8"))
    if record.get("study") != STUDY or record.get("fit_split") != "training":
        raise RuntimeError("normalizer is not from this study's training split")
    if record.get("state_sha256") != sha_json(record["state"]):
        raise RuntimeError("normalizer checksum mismatch")
    return ObservationNormalizer.from_state_dict(record["state"])


def load_model_checkpoint(kind):
    path = TRAIN_DIR / f"{kind}.pt"
    meta = json.loads((TRAIN_DIR / f"{kind}.json").read_text(encoding="utf-8"))
    if meta.get("file_sha256") != sha(path):
        raise RuntimeError(f"{kind} checkpoint checksum mismatch")
    model = model_for(kind)
    state = torch.load(path, map_location="cpu", weights_only=True)
    model.load_state_dict(state)
    model.eval()
    return model, meta


def train_model(kind):
    if not FREEZE_FILE.is_file():
        raise RuntimeError("frozen study-input record is required before training")
    frozen = verify_frozen_inputs()
    _, rows = reservation(TRAIN_RESERVATION, "training")
    normalizer = load_normalizer()
    tau_record = json.loads(TAU_FILE.read_text(encoding="utf-8"))
    tau = float(tau_record["tau_s"])
    model_seed = BASE_TORCH_SEED if kind == "graph-set" else BASE_TORCH_SEED + 1
    torch.manual_seed(model_seed)
    model = model_for(kind)
    target = copy.deepcopy(model)
    target.eval()
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    replay = PrioritizedReplay(
        REPLAY_CAPACITY, alpha=REPLAY_ALPHA,
        priority_floor=REPLAY_PRIORITY_FLOOR,
        probability_floor=REPLAY_PROBABILITY_FLOOR,
        seed=BASE_TORCH_SEED + (11 if kind == "graph-set" else 29))
    reward = TailExcessReward({0: tau}, {0: tau}, lambda_per_s=LAMBDA_PER_S)
    history = []
    update_index = 0
    progress_path = TRAIN_DIR / f"{kind}.progress.pt"
    TRAIN_DIR.mkdir(parents=True, exist_ok=True)
    if progress_path.exists():
        saved = torch.load(progress_path, map_location="cpu", weights_only=False)
        if saved.get("frozen_inputs_sha256") != sha(FREEZE_FILE):
            raise RuntimeError("training progress belongs to a different frozen study")
        model.load_state_dict(saved["model"])
        target.load_state_dict(saved["target"])
        optimizer.load_state_dict(saved["optimizer"])
        replay = saved["replay"]
        history = saved["history"]
        update_index = int(saved["update_index"])
        completed_seeds = set(map(int, saved["completed_seeds"]))
    else:
        completed_seeds = set()
    for index, (seed, segment) in enumerate(rows):
        if seed in completed_seeds:
            continue
        sample_seed = BASE_TORCH_SEED + (1000 if kind == "graph-set" else 2000) + index
        result = run_sim(seed, segment, kind, normalizer=normalizer,
                         model=model, training=True, replay=replay,
                         reward=reward, scorer_seed=sample_seed)
        updates = []
        for _ in range(UPDATES_PER_ROW):
            stats = d3qn_update(
                model, target, optimizer, replay, batch_size=BATCH_SIZE,
                beta=PRIORITY_BETA, lambda_per_s=LAMBDA_PER_S,
                gradient_clip=GRADIENT_CLIP)
            polyak_update(target, model, TARGET_POLYAK)
            updates.append(stats)
            update_index += 1
        record = {
            "episode_index": index, "seed": seed,
            "source_row": int(segment["trace_row"]),
            "simulation": result,
            "replay_size_after_episode": len(replay),
            "updates": UPDATES_PER_ROW,
            "mean_loss": float(np.mean([x["loss"] for x in updates])),
            "mean_abs_td": float(np.mean([x["mean_abs_td"] for x in updates])),
            "update_index_total": update_index,
        }
        history.append(record)
        atomic(TRAIN_DIR / f"{kind}.episode{index}.json", record)
        completed_seeds.add(seed)
        tmp_progress = progress_path.with_suffix(".pt.tmp")
        torch.save({"frozen_inputs_sha256": sha(FREEZE_FILE),
                    "model": model.state_dict(), "target": target.state_dict(),
                    "optimizer": optimizer.state_dict(), "replay": replay,
                    "history": history, "update_index": update_index,
                    "completed_seeds": sorted(completed_seeds)}, tmp_progress)
        tmp_progress.replace(progress_path)
    if len(completed_seeds) != len(rows):
        raise RuntimeError("training did not complete every registered row")
    checkpoint = TRAIN_DIR / f"{kind}.pt"
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    tmp = checkpoint.with_suffix(".pt.tmp")
    torch.save({k: v.detach().cpu().contiguous() for k, v in model.state_dict().items()}, tmp)
    tmp.replace(checkpoint)
    metadata = {
        "study": STUDY, "model": kind, "training_rows": [s for s, _ in rows],
        "training_source_rows": [int(seg["trace_row"]) for _, seg in rows],
        "model_seed": model_seed,
        "parameter_count": sum(p.numel() for p in model.parameters()),
        "file_sha256": sha(checkpoint),
        "normalizer_sha256": json.loads(NORMALIZER_FILE.read_text())["state_sha256"],
        "frozen_inputs_sha256": sha(FREEZE_FILE),
        "replay_capacity": REPLAY_CAPACITY,
        "replay_final_size": len(replay),
        "updates_total": update_index,
        "training_episodes": history,
    }
    atomic(TRAIN_DIR / f"{kind}.json", metadata)
    return metadata


def evaluate_seed(seed: int):
    if not FREEZE_FILE.is_file():
        raise RuntimeError("frozen study-input record is missing")
    verify_frozen_inputs()
    _, rows = reservation(DEV_RESERVATION, "development")
    selected = [(s, segment) for s, segment in rows if int(s) == int(seed)]
    if len(selected) != 1:
        raise ValueError(f"seed {seed} is not a unique reserved development row")
    seed, segment = selected[0]
    normalizer = load_normalizer()
    models = {kind: load_model_checkpoint(kind)[0]
              for kind in ("graph-set", "mlp")}
    arms = ("native-F7", "completion-time", "graph-set", "mlp")
    rows_for_seed = {}
    for arm in arms:
        path = cell_path(DEV_DIR, arm, seed)
        if path.exists():
            result = json.loads(path.read_text(encoding="utf-8"))
        else:
            result = run_sim(seed, segment, arm, normalizer=normalizer,
                             model=models.get(arm), training=False)
            atomic(path, result)
        rows_for_seed[arm] = result
    common = {(x["arrival_sha256"], x["initial_layout_sha256"],
               x["keyed_draw_values_sha256"], x["metrics"]["n_arrived"],
               x["metrics"]["n_completed"]) for x in rows_for_seed.values()}
    if len(common) != 1:
        raise RuntimeError(f"matched input/cohort parity failed on development seed {seed}")
    return rows_for_seed


def summarize_development():
    verify_frozen_inputs()
    _, rows = reservation(DEV_RESERVATION, "development")
    arms = ("native-F7", "completion-time", "graph-set", "mlp")
    paired = {}
    for seed, _ in rows:
        paired[str(seed)] = {
            arm: json.loads(cell_path(DEV_DIR, arm, seed).read_text(encoding="utf-8"))
            for arm in arms
        }
        common = {(x["arrival_sha256"], x["initial_layout_sha256"],
                   x["keyed_draw_values_sha256"], x["metrics"]["n_arrived"],
                   x["metrics"]["n_completed"]) for x in paired[str(seed)].values()}
        if len(common) != 1:
            raise RuntimeError(f"matched input/cohort parity failed on development seed {seed}")

    ratios, f7_ratios, per_row = [], [], []
    for seed, _ in rows:
        case = paired[str(seed)]
        graph_p99 = float(case["graph-set"]["metrics"]["p99_makespan"])
        mlp_p99 = float(case["mlp"]["metrics"]["p99_makespan"])
        f7_p99 = float(case["native-F7"]["metrics"]["p99_makespan"])
        ratio = graph_p99 / mlp_p99
        f7_ratio = graph_p99 / f7_p99
        ratios.append(ratio)
        f7_ratios.append(f7_ratio)
        per_row.append({"seed": seed,
                        "source_row": case["graph-set"]["trace_row"],
                        "p99_s": {arm: case[arm]["metrics"]["p99_makespan"]
                                  for arm in arms},
                        "graph_set_over_mlp": ratio,
                        "graph_set_over_f7": f7_ratio,
                        "graph_set_win_vs_mlp": graph_p99 < mlp_p99,
                        "completed": {arm: case[arm]["metrics"]["n_completed"]
                                      for arm in arms},
                        "moves": {arm: case[arm]["metrics"]["n_moved"]
                                  for arm in arms},
                        "cross_host_mb": {arm: case[arm]["metrics"].get("cross_host_mb")
                                          for arm in arms},
                        "runtime_environment": {
                            arm: case[arm].get("runtime_environment") for arm in arms},
                        "wall_s": {arm: case[arm]["wall_s"] for arm in arms},
                        "scorer_overhead": {
                            arm: (None if case[arm].get("scorer_stats") is None else {
                                "decisions": case[arm]["scorer_stats"]["timing"]["total_scorer"]["n"],
                                "mean_ms": case[arm]["scorer_stats"]["timing"]["total_scorer"]["mean_ms"],
                                "p95_ms": case[arm]["scorer_stats"]["timing"]["total_scorer"]["p95_ms"],
                                "total_scorer_cpu_s": (
                                    case[arm]["scorer_stats"]["timing"]["total_scorer"]["n"] *
                                    case[arm]["scorer_stats"]["timing"]["total_scorer"]["mean_ms"] / 1000.0),
                            }) for arm in arms}})
    gm_ratio = float(math.exp(np.mean(np.log(np.asarray(ratios)))))
    gm_f7 = float(math.exp(np.mean(np.log(np.asarray(f7_ratios)))))
    wins = int(sum(row["graph_set_win_vs_mlp"] for row in per_row))
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    ratio_array = np.asarray(ratios, dtype=float)
    f7_array = np.asarray(f7_ratios, dtype=float)
    boot_index = rng.integers(0, len(ratio_array),
                             size=(BOOTSTRAP_REPLICATES, len(ratio_array)))
    boot_gm = np.exp(np.mean(np.log(ratio_array[boot_index]), axis=1))
    boot_f7 = np.exp(np.mean(np.log(f7_array[boot_index]), axis=1))
    report = {
        "study": STUDY, "split": "development; one-time exploratory pilot",
        "frozen_inputs_sha256": sha(FREEZE_FILE),
        "development_rows": per_row,
        "graph_set_over_mlp_geometric_mean_p99_ratio": gm_ratio,
        "graph_set_wins_vs_mlp": wins,
        "graph_set_over_f7_geometric_mean_p99_ratio": gm_f7,
        "source_row_bootstrap_95pct_interval_graph_set_over_mlp": [
            float(x) for x in np.percentile(boot_gm, [2.5, 97.5], method="linear")],
        "source_row_bootstrap_95pct_interval_graph_set_over_f7": [
            float(x) for x in np.percentile(boot_f7, [2.5, 97.5], method="linear")],
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_resamples": BOOTSTRAP_REPLICATES,
        "primary_pass": bool(gm_ratio <= 0.98 and wins >= 2),
        "f7_reference_guard_pass": bool(gm_f7 <= 1.05 and max(f7_ratios) <= 1.10),
        "primary_rule": "Graph--Set geometric-mean P99 ratio <= 0.98 and lower P99 on at least 2/3 source-disjoint rows",
        "f7_guard": "Graph--Set geometric-mean P99 ratio <= 1.05 and no row > 1.10",
        "formal_evaluation_opened": False,
        "interpretation_limit": "n=3 development rows; exploratory only, no claim of generalization or confirmatory statistical evidence",
    }
    atomic(OUT / "development-summary.json", report)
    return report


def evaluate():
    _, rows = reservation(DEV_RESERVATION, "development")
    for seed, _ in rows:
        evaluate_seed(seed)
    return summarize_development()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("freeze", "references", "train-graph-set",
                                           "train-mlp", "evaluate-seed", "summarize",
                                           "evaluate", "all"))
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    torch.set_num_threads(1)
    OUT.mkdir(parents=True, exist_ok=True)
    if args.stage == "freeze":
        print(json.dumps(freeze_inputs(), indent=2))
    elif args.stage == "references":
        print(json.dumps(run_references(), indent=2))
    elif args.stage == "train-graph-set":
        print(json.dumps(train_model("graph-set"), indent=2))
    elif args.stage == "train-mlp":
        print(json.dumps(train_model("mlp"), indent=2))
    elif args.stage == "evaluate-seed":
        if args.seed is None:
            raise SystemExit("evaluate-seed requires --seed from the frozen development reservation")
        print(json.dumps(evaluate_seed(args.seed), indent=2))
    elif args.stage == "summarize":
        print(json.dumps(summarize_development(), indent=2))
    elif args.stage == "evaluate":
        print(json.dumps(evaluate(), indent=2))
    else:
        raise SystemExit("run stages explicitly; all is disabled to preserve gates")


if __name__ == "__main__":
    main()
