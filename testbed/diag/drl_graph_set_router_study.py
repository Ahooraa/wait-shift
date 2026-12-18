"""Bounded training and one-time development check for Graph–Set PPO routing."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.drl_router import GraphSetPPOScorer, ppo_group_update  # noqa: E402
from dfps.graph_set_router import GraphSetRouteRanker  # noqa: E402
from dfps.projected_router import CompletionTimeRouter  # noqa: E402
from testbed import frozen_live  # noqa: E402
from testbed.diag.completion_time_router_scenario import (  # noqa: E402
    digest_arrivals, scenario,
)

BASE = ROOT / "results/host-network/drl-graph-set-router-v1"
TRAIN_RESERVATION = BASE / "training-seed-reservation.json"
DEV_RESERVATION = BASE / "development-seed-reservation.json"
TRAIN_DIR = BASE / "training"
DEV_DIR = BASE / "development-check"
MODEL_PATH = TRAIN_DIR / "graph_set_ppo_router.pt"
MODEL_META = TRAIN_DIR / "checkpoint.json"
FREEZE = TRAIN_DIR / "frozen-before-development-check.json"
APP = "660.map-reduce"
SEED_ROLLOUTS = 3
MAX_SAMPLES = 4096
TIMEOUT_S = 1800
CORRECTION_BOUND_S = 0.25
TEMPERATURE_S = 0.25
METRIC_KEYS = (
    "avg_makespan", "p50_makespan", "p95_makespan", "p99_makespan",
    "n_arrived", "n_completed", "n_unfinished", "n_moved",
    "same_node_mb", "same_host_mb", "cross_host_mb", "mb_relocated",
    "event_hash",
)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def bytes_sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def checkpoint_sha_state(model):
    h = hashlib.sha256()
    for key, tensor in sorted(model.state_dict().items()):
        value = tensor.detach().cpu().contiguous().numpy()
        h.update(key.encode())
        h.update(str(value.dtype).encode())
        h.update(value.tobytes())
    return h.hexdigest()


def zero_actor(model):
    layers = [m for m in model.output.modules() if isinstance(m, torch.nn.Linear)]
    if not layers:
        raise RuntimeError("Graph–Set actor has no final linear layer")
    with torch.no_grad():
        layers[-1].weight.zero_()
        layers[-1].bias.zero_()


def timeout(*_):
    raise TimeoutError("registered simulation exceeded the 30-minute cell limit")


def reservation_rows(path: Path, *, evaluation=False):
    reservation = json.loads(path.read_text())
    if reservation.get("metadata_only") is not True or reservation.get("app") != APP:
        raise RuntimeError("seed reservation metadata is invalid")
    expected_split = "development_check" if evaluation else "training"
    if reservation.get("split") != expected_split:
        raise RuntimeError(f"expected {expected_split} seed manifest")
    if evaluation and reservation.get("outcomes_opened") is not False:
        raise RuntimeError("development outcomes were already opened")
    seeds = list(map(int, reservation.get("seeds", [])))
    if len(seeds) != 3 or len(set(seeds)) != 3:
        raise RuntimeError("study requires three distinct seeds per split")
    rows = []
    for seed in seeds:
        segment = reservation.get("segments", {}).get(str(seed))
        if not isinstance(segment, dict):
            raise RuntimeError(f"missing trace-window metadata for seed {seed}")
        rows.append((seed, segment))
    return reservation, rows


def run_sim(seed, segment, arm, *, model=None, training=False, rollout=0):
    started = time.perf_counter()
    sc, sampler, initial = scenario(APP, int(seed))
    observed_segment = (int(sc.meta["trace_row"]), int(sc.meta["trace_offset_min"]))
    expected_segment = (int(segment["trace_row"]), int(segment["trace_offset_min"]))
    if observed_segment != expected_segment:
        raise RuntimeError(f"seed {seed} metadata changed: {observed_segment} != {expected_segment}")
    arrivals = digest_arrivals(sc)
    initial_hash = bytes_sha(initial.tobytes())
    scorer = None
    router = None
    if arm in {"completion-time", "drl"}:
        if arm == "drl":
            if model is None:
                raise ValueError("DRL run requires a policy model")
            scorer = GraphSetPPOScorer(
                sc, model=model, training=training,
                seed=1_300_000 + int(seed) * 10 + int(rollout),
                correction_bound_s=CORRECTION_BOUND_S,
                temperature_s=TEMPERATURE_S, max_samples=MAX_SAMPLES)
        router = CompletionTimeRouter(learned_scorer=scorer)

    sim, _ = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=60.0, duration=960.0,
        exec_sampler=sampler, drain_factor=600.0 / 960.0,
    )
    if router is not None:
        sim.dispatcher = router.roots
        sim.router_policy = router
    sim.track_res = True

    label = f"{arm}.rollout{rollout}" if arm == "drl" and training else arm
    heartbeat = BASE / "heartbeats" / f"{APP}.s{seed}.{label}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "20"
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(TIMEOUT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete run {APP}.s{seed}.{label}: "
                           f"{raw.get('n_completed')}/{raw.get('n_arrived')}")
    if router is not None and router.no_destination:
        raise RuntimeError(f"router had no feasible action: {router.no_destination}")
    if router is not None and (not router.decisions.get("root") or
                               not router.decisions.get("late_bind")):
        raise RuntimeError("router did not exercise both root and late-binding decisions")
    return {
        "study": "drl-graph-set-router-v1", "app": APP,
        "seed": int(seed), "arm": arm, "rollout": int(rollout),
        "trace_row": observed_segment[0], "trace_offset_min": observed_segment[1],
        "arrival_hash": arrivals, "initial_layout_sha256": initial_hash,
        "capacity_model": sc.meta["capacity_model"],
        "network_model": sc.network.model,
        "rho_nominal": float(sc.meta["rho"]),
        "rho_effective": float(sc.meta["rho_effective"]),
        "metrics": {key: raw.get(key) for key in METRIC_KEYS},
        "resources": raw.get("resources"),
        "adjuster": {key: raw.get(key) for key in (
            "n_adjust", "n_noop_adjust", "adjust_ms_p95", "plan_ms_p95")},
        "router_stats": None if router is None else router.stats(),
        "scorer_stats": None if scorer is None else scorer.stats(),
        "_samples": scorer.samples if (scorer is not None and training) else None,
        "wall_s": time.perf_counter() - started,
    }


def write_run(path, row):
    atomic(path, row)
    print(json.dumps({"finished": path.name,
                      "mean": row["metrics"]["avg_makespan"],
                      "p99": row["metrics"]["p99_makespan"],
                      "moves": row["metrics"]["n_moved"],
                      "wall_s": row["wall_s"]}), flush=True)


def train():
    torch.set_num_threads(1)
    train_res, seeds = reservation_rows(TRAIN_RESERVATION)
    TRAIN_DIR.mkdir(parents=True, exist_ok=True)
    progress_path = TRAIN_DIR / "progress.pt"
    report_path = TRAIN_DIR / "training-report.json"
    torch.manual_seed(20261207)
    model = GraphSetRouteRanker(width=32, candidate_dim=8, output_dim=2)
    zero_actor(model)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-4)
    completed = []
    if progress_path.exists():
        saved = torch.load(progress_path, map_location="cpu", weights_only=False)
        model.load_state_dict(saved["model"])
        optimizer.load_state_dict(saved["optimizer"])
        completed = list(saved["completed_seeds"])
    groups_report = []

    for seed, segment in seeds:
        if seed in completed:
            continue
        before_hash = checkpoint_sha_state(model)
        baseline_path = TRAIN_DIR / f"{APP}.s{seed}.completion-time.json"
        if baseline_path.exists():
            baseline = json.loads(baseline_path.read_text())
            if baseline.get("checkpoint_state_sha256") not in (None, before_hash):
                raise RuntimeError("saved training baseline is tied to an unexpected model state")
        else:
            baseline = run_sim(seed, segment, "completion-time")
            baseline["checkpoint_state_sha256"] = before_hash
            write_run(baseline_path, baseline)
        base_p99 = float(baseline["metrics"]["p99_makespan"])
        episodes = []
        graph_functions = graph_edges = None
        for rollout in range(SEED_ROLLOUTS):
            out_path = TRAIN_DIR / f"{APP}.s{seed}.rollout{rollout}.json"
            samples_path = TRAIN_DIR / f"{APP}.s{seed}.rollout{rollout}.samples.pt"
            reusable = out_path.is_file() and samples_path.is_file()
            if reusable:
                row = json.loads(out_path.read_text())
                reusable = (row.get("model_before_sha256") == before_hash and
                            row.get("baseline_p99_s") == base_p99)
            if reusable:
                samples = torch.load(samples_path, map_location="cpu", weights_only=False)
                print(json.dumps({"reused_rollout": out_path.name}), flush=True)
            else:
                row = run_sim(seed, segment, "drl", model=model, training=True,
                              rollout=rollout)
                samples = row.pop("_samples", None)
                if samples is None:
                    raise RuntimeError("training rollout did not return sampled policy states")
                row["model_before_sha256"] = before_hash
                row["baseline_p99_s"] = base_p99
                torch.save(samples, samples_path)
                write_run(out_path, row)
            p99 = float(row["metrics"]["p99_makespan"])
            reward = (base_p99 - p99) / max(base_p99, 1e-9)
            episodes.append({"reward": reward, "samples": samples,
                             "p99_s": p99, "moves": int(row["metrics"]["n_moved"])})
            if graph_functions is None:
                sc, _, _ = scenario(APP, seed)
                from dfps.graph_set_router import graph_inputs
                funcs, edges = graph_inputs(sc)
                graph_functions = funcs.numpy().astype(np.float32)
                graph_edges = edges.numpy().astype(np.float32)

        group = {"seed": seed, "graph_functions": graph_functions,
                 "graph_edges": graph_edges, "episodes": episodes}
        update = ppo_group_update(
            model, optimizer, [group], clip=0.2, entropy_weight=0.01,
            value_weight=0.5, epochs=8, minibatch=64, seed=seed + 2026)
        group_result = {
            "seed": seed, "baseline_p99_s": base_p99,
            "rollout_p99_s": [ep["p99_s"] for ep in episodes],
            "rollout_reward": [ep["reward"] for ep in episodes],
            "rollout_moves": [ep["moves"] for ep in episodes],
            "sampled_states": [len(ep["samples"]) for ep in episodes],
            "ppo": update,
        }
        atomic(TRAIN_DIR / f"{APP}.s{seed}.ppo-group.json", group_result)
        completed.append(seed)
        torch.save({"model": model.state_dict(), "optimizer": optimizer.state_dict(),
                    "completed_seeds": completed}, progress_path)
        groups_report.append(group_result)
        atomic(report_path, {
            "study": "drl-graph-set-router-v1", "status": "training-in-progress",
            "training_seeds": train_res["seeds"],
            "evaluation_outcomes_opened": False,
            "completed_training_seeds": completed,
            "groups": groups_report,
        })

    torch.save(model.state_dict(), MODEL_PATH)
    checkpoint_hash = sha(MODEL_PATH)
    metadata = {
        "study": "drl-graph-set-router-v1", "training_only": True,
        "development_outcomes_opened": False,
        "training_seeds": train_res["seeds"],
        "architecture": {"class": "GraphSetRouteRanker", "width": 32,
                          "candidate_dim": 8, "outputs": ["bounded_finish_correction_s",
                                                               "state_value"]},
        "initialization": "all final output weights and biases zero; greedy route equals completion-time score",
        "algorithm": "group-relative Monte Carlo PPO with terminal full-run P99 reward",
        "reward": "(completion_time_P99 - rollout_P99) / completion_time_P99; centered/scaled among three rollouts of the same training seed",
        "fixed_parameters": {"episodes_per_seed": SEED_ROLLOUTS,
                             "max_sampled_states_per_episode": MAX_SAMPLES,
                             "correction_bound_s": CORRECTION_BOUND_S,
                             "temperature_s": TEMPERATURE_S,
                             "ppo_clip": 0.2, "learning_rate": 1e-4,
                             "entropy_weight": 0.01, "value_weight": 0.5,
                             "update_epochs": 8, "minibatch": 64},
        "greedy_rule": "minimize projected_finish_s - bounded Graph–Set correction; then transfer_s; then node index; no F7 router fallback",
        "checkpoint": str(MODEL_PATH.relative_to(ROOT)),
        "checkpoint_sha256": checkpoint_hash,
    }
    atomic(MODEL_META, metadata)
    frozen_paths = [
        "dfps/drl_router.py", "dfps/graph_set_router.py", "dfps/projected_router.py",
        "dfps/sim.py", "dfps/o3s.py", "testbed/frozen_live.py",
        "testbed/sebs_scenario.py", "testbed/diag/completion_time_router_scenario.py",
        "testbed/diag/drl_graph_set_parity.py",
        "testbed/diag/drl_graph_set_router_study.py",
        "knowledge/synthesis/drl-graph-set-router.md",
        "results/host-network/drl-graph-set-router-v1/training-seed-reservation.json",
    ]
    atomic(FREEZE, {
        "study": "drl-graph-set-router-v1", "status": "frozen-before-development-check",
        "evaluation_manifest_opened": False,
        "checkpoint_sha256": checkpoint_hash,
        "development_reservation_file_sha256": sha(DEV_RESERVATION),
        "source_hashes": {name: sha(ROOT / name) for name in frozen_paths},
        "training_seeds": train_res["seeds"],
        "inference_rule": metadata["greedy_rule"],
        "decision_gate": "P99 ratio geomean<=0.97 vs completion-time; lower in >=2/3 development seeds; P99 geomean<=1.05 vs F7; moves total<=1.10x completion-time and no seed>1.25x",
    })
    final_report = json.loads(report_path.read_text()) if report_path.exists() else {}
    final_report.update({"status": "frozen-before-development-check",
                         "checkpoint": metadata["checkpoint"],
                         "checkpoint_sha256": checkpoint_hash,
                         "development_outcomes_opened": False})
    atomic(report_path, final_report)
    print(json.dumps({"training_complete": True, "training_seeds": train_res["seeds"],
                      "checkpoint_sha256": checkpoint_hash,
                      "development_outcomes_opened": False}, flush=True))


def verify_freeze():
    frozen = json.loads(FREEZE.read_text())
    if frozen.get("status") != "frozen-before-development-check" or frozen.get(
            "evaluation_manifest_opened") is not False:
        raise RuntimeError("DRL model is not frozen before development outcomes")
    if sha(MODEL_PATH) != frozen.get("checkpoint_sha256"):
        raise RuntimeError("frozen DRL checkpoint hash mismatch")
    if sha(DEV_RESERVATION) != frozen.get("development_reservation_file_sha256"):
        raise RuntimeError("development seed reservation changed after freeze")
    for name, digest in frozen["source_hashes"].items():
        if sha(ROOT / name) != digest:
            raise RuntimeError(f"frozen study input changed: {name}")
    model = GraphSetRouteRanker(width=32, candidate_dim=8, output_dim=2)
    model.load_state_dict(torch.load(MODEL_PATH, map_location="cpu", weights_only=True))
    model.eval()
    return frozen, model


def summarize_gate(rows):
    by_seed = {}
    for row in rows:
        by_seed.setdefault(int(row["seed"]), {})[row["arm"]] = row
    if len(by_seed) != 3 or any(set(x) != {"f7", "completion-time", "drl"}
                               for x in by_seed.values()):
        raise RuntimeError("development check is missing a paired arm")
    ratios_ct = []
    ratios_f7 = []
    move_ratios = []
    p99_rows = []
    for seed, arms in sorted(by_seed.items()):
        drl, ct, f7 = arms["drl"]["metrics"], arms["completion-time"]["metrics"], arms["f7"]["metrics"]
        ratios_ct.append(float(drl["p99_makespan"]) / float(ct["p99_makespan"]))
        ratios_f7.append(float(drl["p99_makespan"]) / float(f7["p99_makespan"]))
        ct_moves, drl_moves = int(ct["n_moved"]), int(drl["n_moved"])
        move_ratios.append(float("inf") if ct_moves == 0 and drl_moves > 0 else
                           (1.0 if ct_moves == 0 else drl_moves / ct_moves))
        p99_rows.append({"seed": seed, "f7_p99_s": f7["p99_makespan"],
                         "completion_time_p99_s": ct["p99_makespan"],
                         "drl_p99_s": drl["p99_makespan"],
                         "f7_moves": f7["n_moved"], "completion_time_moves": ct_moves,
                         "drl_moves": drl_moves, "p99_ratio_vs_completion_time": ratios_ct[-1],
                         "p99_ratio_vs_f7": ratios_f7[-1], "move_ratio_vs_completion_time": move_ratios[-1]})
    gm = lambda vals: float(np.exp(np.mean(np.log(np.asarray(vals, dtype=float)))))
    summary = {
        "per_seed": p99_rows,
        "geomean_p99_ratio_vs_completion_time": gm(ratios_ct),
        "lower_p99_seeds_vs_completion_time": sum(x < 1.0 for x in ratios_ct),
        "geomean_p99_ratio_vs_f7": gm(ratios_f7),
        "total_drl_moves": sum(int(x["drl_moves"]) for x in p99_rows),
        "total_completion_time_moves": sum(int(x["completion_time_moves"]) for x in p99_rows),
        "geomean_move_ratio_vs_completion_time": gm(move_ratios),
        "max_seed_move_ratio_vs_completion_time": max(move_ratios),
    }
    summary["gate"] = {
        "p99_improvement_vs_completion_time": summary["geomean_p99_ratio_vs_completion_time"] <= 0.97 and summary["lower_p99_seeds_vs_completion_time"] >= 2,
        "within_5_percent_of_f7": summary["geomean_p99_ratio_vs_f7"] <= 1.05,
        "move_limit": summary["total_drl_moves"] <= 1.10 * summary["total_completion_time_moves"] and
                      summary["max_seed_move_ratio_vs_completion_time"] <= 1.25,
    }
    summary["decision"] = "advance" if all(summary["gate"].values()) else "stop"
    return summary


def evaluate():
    torch.set_num_threads(1)
    frozen, model = verify_freeze()
    # This is the first point that reads the development seed manifest.
    reservation, seeds = reservation_rows(DEV_RESERVATION, evaluation=True)
    training_res, _ = reservation_rows(TRAIN_RESERVATION)
    if set(reservation["seeds"]) & set(training_res["seeds"]):
        raise RuntimeError("training and development-check seeds overlap")
    DEV_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for seed, segment in seeds:
        cell = DEV_DIR / f"{APP}.s{seed}"
        cell.mkdir(parents=True, exist_ok=True)
        cell_rows = {}
        for arm in ("f7", "completion-time", "drl"):
            path = cell / f"{arm}.json"
            if path.exists():
                row = json.loads(path.read_text())
                if row.get("freeze_sha256") != sha(FREEZE):
                    raise RuntimeError("saved development result belongs to another model freeze")
            else:
                row = run_sim(seed, segment, arm,
                              model=model if arm == "drl" else None)
                row["freeze_sha256"] = sha(FREEZE)
                write_run(path, row)
            cell_rows[arm] = row
        if len({x["arrival_hash"] for x in cell_rows.values()}) != 1 or len(
                {x["initial_layout_sha256"] for x in cell_rows.values()}) != 1:
            raise RuntimeError(f"paired input mismatch on seed {seed}")
        rows.extend(cell_rows.values())
        atomic(cell / "paired-cell.json", {
            "seed": seed, "app": APP,
            "arrival_hash": next(iter({x["arrival_hash"] for x in cell_rows.values()})),
            "initial_layout_sha256": next(iter({x["initial_layout_sha256"] for x in cell_rows.values()})),
            "freeze_sha256": sha(FREEZE),
        })
    summary = summarize_gate(rows)
    atomic(DEV_DIR / "development-summary.json", {
        "study": "drl-graph-set-router-v1", "reserved_seeds": reservation["seeds"],
        "freeze_sha256": sha(FREEZE), "runs": rows, "decision": summary,
    })
    print(json.dumps({"development_check_complete": True, "decision": summary}, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("train", "evaluate"))
    args = parser.parse_args()
    if args.stage == "train":
        train()
    else:
        evaluate()


if __name__ == "__main__":
    main()
