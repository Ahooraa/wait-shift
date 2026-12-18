"""Full-run zero-head parity gate for the online MODRL Graph--Set router.

This is an implementation check, not a performance comparison.  The reference
is deterministic projected completion-time routing; F7 remains the later
performance comparator. The inference-only exact zero-head shortcut avoids
recomputing neural features when the advantage head is provably zero; the
ordinary learned path remains unchanged. Each pair is rebuilt from the same
deterministic scenario seed and uses keyed execution draws.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
from time import perf_counter

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.modrl_d3qn import GraphSetDuelingQ  # noqa: E402
from dfps.modrl_router import ModRLGraphSetScorer  # noqa: E402
from dfps.nsga2 import PlacementProblem  # noqa: E402
from dfps.projected_router import CompletionTimeRouter  # noqa: E402
from dfps import traces  # noqa: E402
from testbed import frozen_live, sebs_scenario  # noqa: E402


APPS = ("660.map-reduce",)
SEED = 1307
RHO = 0.5
N_NODES = 10
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
DURATION_S = {"680.excamera": 1080.0}
WARMUP_S = {"680.excamera": 180.0}
DEFAULT_DURATION_S = 960.0
DEFAULT_WARMUP_S = 60.0
MAX_DRAIN_S = 600.0
TIMEOUT_S = int(os.environ.get("MODRL_PARITY_TIMEOUT_S", "1800"))
OUT = Path(os.environ.get(
    "MODRL_PARITY_OUT",
    str(ROOT / "results/host-network/modrl-router-parity-v2-fastpath-map-reduce")))
FULL_NEURAL = os.environ.get("MODRL_PARITY_FULL_NEURAL", "0") == "1"
EQUIVALENCE_AUDIT_DECISIONS = int(os.environ.get(
    "MODRL_ZERO_HEAD_AUDIT_DECISIONS", "0"))
FEATURE_CACHE_AUDIT_DECISIONS = int(os.environ.get(
    "MODRL_FEATURE_CACHE_AUDIT_DECISIONS", "0"))
FEATURE_CACHE_AUDIT = {"requested": FEATURE_CACHE_AUDIT_DECISIONS,
                       "checked": 0, "first_mismatch": None}
METRICS = (
    "avg_makespan", "p50_makespan", "p95_makespan", "p99_makespan",
    "n_arrived", "n_completed", "n_unfinished", "n_moved",
    "same_node_mb", "same_host_mb", "cross_host_mb", "mb_relocated",
    "event_hash",
)


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temp.replace(path)


def alarm_timeout(*_):
    raise TimeoutError("parity run exceeded the 30-minute cell limit")


class DrawRecorder:
    """Record common task-keyed execution draws without changing their values."""

    def __init__(self, base):
        if not hasattr(base, "for_run"):
            raise TypeError("parity requires a task-keyed execution sampler")
        self.base = base
        self.digest = hashlib.sha256()
        self.count = 0

    def for_run(self, function, request_id, task_id):
        value = float(self.base.for_run(function, request_id, task_id))
        record = [int(function), int(request_id), int(task_id), value]
        self.digest.update(json.dumps(
            record, separators=(",", ":"), allow_nan=False).encode())
        self.digest.update(b"\n")
        self.count += 1
        return value


def make_scenario(app: str, seed: int):
    if app not in APPS:
        raise ValueError(f"unsupported application: {app}")
    duration = DURATION_S.get(app, DEFAULT_DURATION_S)
    sc, sampler = sebs_scenario.build(
        seed, rho=RHO, ne=N_NODES, duration_s=duration, apps=[app],
        arrivals="azure", weights="memory", peak_tasks_cap=0.0,
        network_model="HOST-1", network_profile=str(PROFILE))
    rate = np.asarray(sc.meta["rate_series"], dtype=float)
    sc.arrivals = traces.thin_arrivals(
        rate[None, :], 60.0, duration, N_NODES,
        np.random.default_rng(seed + 94000))
    sc.meta.update(rho=RHO, rho_nominal=RHO, rate_series=rate.tolist(),
                   peak_tasks_cap=None, n_arrivals=len(sc.arrivals))
    initial = PlacementProblem(
        sc.network, sc.ecc,
        np.array([function.exec_time for function in sc.functions]),
        fw=sc.fw).random(np.random.default_rng(seed))
    return sc, sampler, initial


def arrival_digest(sc) -> str:
    payload = json.dumps(sc.arrivals, separators=(",", ":"), allow_nan=False)
    return sha_bytes(payload.encode())


def make_router(*, learned: bool, seed: int, decision_hasher):
    def record(row):
        compact = [
            str(row["kind"]), int(row["request"]), int(row["task"]),
            float(row["time_s"]), list(map(int, row["candidate_nodes"])),
            int(row["chosen_node"]),
        ]
        decision_hasher.update(json.dumps(
            compact, separators=(",", ":"), allow_nan=False).encode())
        decision_hasher.update(b"\n")

    scorer = None
    if learned:
        # The advantage head is zero-initialized by GraphSetDuelingQ.  The
        # shared value term cannot change action ordering; the analytic prior
        # therefore reproduces completion-time choice at every callback.
        torch.manual_seed(seed + 70000)
        model = GraphSetDuelingQ(
            width=32, heads=4, graph_layers=2, analytic_scale_s=0.25)
        scorer = ModRLGraphSetScorer(
            model, training=False, epsilon=None, seed=seed + 80000,
            zero_head_fastpath=not FULL_NEURAL,
            zero_head_equivalence_audit_decisions=(
                EQUIVALENCE_AUDIT_DECISIONS if FULL_NEURAL else 0))
    return CompletionTimeRouter(on_decision=record, learned_scorer=scorer), scorer


def install_feature_cache_audit():
    """Compare cached and archived uncached features on identical live states."""
    if FEATURE_CACHE_AUDIT_DECISIONS <= 0:
        return
    reference_path = (ROOT / "output/data-analysis/modrl-router-parity-v1/"
                     "full-forward-source/dfps/modrl_router.py")
    if not reference_path.is_file():
        raise FileNotFoundError(f"uncached reference feature builder missing: {reference_path}")
    module_name = "dfps.modrl_router_uncached_reference"
    spec = importlib.util.spec_from_file_location(module_name, reference_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load the preserved uncached feature builder")
    reference = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = reference
    spec.loader.exec_module(reference)

    import dfps.modrl_router as router_module
    cached_builder = router_module.build_runtime_observation
    reference_builder = reference.build_runtime_observation
    fields = (
        "task_features", "task_functions", "function_features", "edge_index",
        "edge_features", "node_function_features", "node_features", "same_host",
        "candidate_features", "projected_finish_s", "transfer_s", "action_mask",
    )

    def checked_builder(*args, **kwargs):
        actual = cached_builder(*args, **kwargs)
        if FEATURE_CACHE_AUDIT["checked"] < FEATURE_CACHE_AUDIT_DECISIONS:
            expected = reference_builder(*args, **kwargs)
            for name in fields:
                left, right = getattr(actual, name), getattr(expected, name)
                if not np.array_equal(left, right):
                    delta = np.asarray(left, dtype=np.float64) - np.asarray(right, dtype=np.float64)
                    flat_index = int(np.argmax(np.abs(delta))) if delta.size else 0
                    mismatch_index = (list(np.unravel_index(flat_index, delta.shape))
                                      if delta.size else [])
                    FEATURE_CACHE_AUDIT["first_mismatch"] = {
                        "decision": FEATURE_CACHE_AUDIT["checked"], "field": name,
                        "max_abs_delta": float(np.max(np.abs(delta))),
                        "index": mismatch_index,
                        "actual": (np.asarray(left)[tuple(mismatch_index)].item()
                                   if mismatch_index else None),
                        "reference": (np.asarray(right)[tuple(mismatch_index)].item()
                                      if mismatch_index else None)}
                    raise RuntimeError(
                        f"cached feature differs from uncached reference at "
                        f"decision {FEATURE_CACHE_AUDIT['checked']}: "
                        f"{FEATURE_CACHE_AUDIT['first_mismatch']}")
            FEATURE_CACHE_AUDIT["checked"] += 1
        return actual

    router_module.build_runtime_observation = checked_builder


def run_one(app: str, *, learned: bool):
    started = perf_counter()
    sc, sampler, initial = make_scenario(app, SEED)
    draw_recorder = DrawRecorder(sampler)
    initial_hash = sha_bytes(np.asarray(initial).tobytes())
    arrivals_hash = arrival_digest(sc)
    decisions_hash = hashlib.sha256()
    router, scorer = make_router(
        learned=learned, seed=SEED, decision_hasher=decisions_hash)
    duration = DURATION_S.get(app, DEFAULT_DURATION_S)
    warmup = WARMUP_S.get(app, DEFAULT_WARMUP_S)
    sim, _ = frozen_live.build(
        sc, initial, SEED, arm="frozen7", warmup=warmup, duration=duration,
        exec_sampler=draw_recorder, drain_factor=MAX_DRAIN_S / duration)
    sim.dispatcher = router.roots
    sim.router_policy = router
    sim.track_res = True

    heartbeat = OUT / "heartbeats" / f"{app}.s{SEED}.{'zero' if learned else 'completion'}.log"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    heartbeat.unlink(missing_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "20"
    signal.signal(signal.SIGALRM, alarm_timeout)
    signal.alarm(TIMEOUT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(
            f"incomplete run for {app}: {raw.get('n_completed')}/{raw.get('n_arrived')}")
    if router.no_destination:
        raise RuntimeError(f"router had no feasible destination: {router.no_destination}")
    return {
        "app": app, "seed": SEED,
        "trace_row": int(sc.meta["trace_row"]),
        "trace_offset_min": int(sc.meta["trace_offset_min"]),
        "arrival_hash": arrivals_hash,
        "initial_layout_sha256": initial_hash,
        "metrics": {key: raw.get(key) for key in METRICS},
        "router_stats": router.stats(),
        "scorer_stats": None if scorer is None else scorer.stats(),
        "decision_count": sum(router.decisions.values()),
        "decision_stream_sha256": decisions_hash.hexdigest(),
        "keyed_draw_count": draw_recorder.count,
        "keyed_draws_sha256": draw_recorder.digest.hexdigest(),
        "wall_s": perf_counter() - started,
    }


def compare(reference, zero):
    checks = {
        "trace_metadata": (reference["trace_row"], reference["trace_offset_min"]) ==
                          (zero["trace_row"], zero["trace_offset_min"]),
        "arrivals": reference["arrival_hash"] == zero["arrival_hash"],
        "initial_layout": reference["initial_layout_sha256"] == zero["initial_layout_sha256"],
        "every_route_choice": (
            reference["decision_count"] == zero["decision_count"] and
            reference["decision_stream_sha256"] == zero["decision_stream_sha256"]),
        "keyed_execution_draws": (
            reference["keyed_draw_count"] == zero["keyed_draw_count"] and
            reference["keyed_draws_sha256"] == zero["keyed_draws_sha256"]),
        "metrics_and_event_hash": reference["metrics"] == zero["metrics"],
        "same_state_full_forward_audit": (
            zero["scorer_stats"]["zero_head_equivalence_audit"]["complete"]),
        "live_feature_cache_exact_audit": (
            zero.get("feature_cache_audit", {}).get("checked", 0) ==
            zero.get("feature_cache_audit", {}).get("requested", 0) and
            zero.get("feature_cache_audit", {}).get("first_mismatch") is None),
    }
    return {"pass": all(checks.values()), "checks": checks}


def main():
    if OUT.exists() and any(OUT.iterdir()):
        raise FileExistsError(f"parity output already exists: {OUT}")
    OUT.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    install_feature_cache_audit()
    reports = {}
    source_files = (
        "dfps/modrl_d3qn.py", "dfps/modrl_router.py",
        "dfps/projected_router.py", "dfps/sim.py", "dfps/traces.py",
        "dfps/sebsflow.py", "dfps/nsga2.py", "dfps/solution.py", "dfps/network.py",
        "dfps/controllers.py", "dfps/dispatchers.py",
        "dfps/dispatch_priority.py", "dfps/root_routing.py",
        "dfps/o3s.py", "dfps/variants.py",
        "output/data-analysis/frozen2.py", "config/assumptions.yaml",
        "testbed/frozen_live.py", "testbed/sebs_scenario.py",
        "testbed/sebs_profiles.json",
        "testbed/network_profiles/host1-lan-120.json",
        "data/traces_cache/F1_dev_top200_devsel.npy",
        "input/data/workflows/sebs-flow/600.workflows/660.map-reduce/definition.json",
        "input/data/workflows/sebs-flow/600.workflows/690.ml/definition.json",
        "input/data/workflows/sebs-flow/600.workflows/650.vid/definition.json",
        "input/data/workflows/sebs-flow/600.workflows/680.excamera/definition.json",
        "testbed/diag/modrl_router_parity_map_reduce.py",
        "output/data-analysis/modrl-router-parity-v1/full-forward-source/dfps/modrl_router.py",
    )
    for app in APPS:
        reference = run_one(app, learned=False)
        atomic(OUT / f"{app}.s{SEED}.completion-time.json", reference)
        zero = run_one(app, learned=True)
        zero["feature_cache_audit"] = dict(FEATURE_CACHE_AUDIT)
        atomic(OUT / f"{app}.s{SEED}.zero-head.json", zero)
        result = compare(reference, zero)
        reports[app] = result
        atomic(OUT / f"{app}.s{SEED}.parity.json", {
            "study": "modrl-router-v2-exact-zero-head-parity",
            "reference": reference, "zero_head": zero, "parity": result,
        })
        print(json.dumps({"app": app, **result,
                          "decisions": reference["decision_count"],
                          "event_hash": reference["metrics"].get("event_hash")},
                         allow_nan=False), flush=True)
        if not result["pass"]:
            break
    overall = len(reports) == len(APPS) and all(x["pass"] for x in reports.values())
    atomic(OUT / "parity-summary.json", {
        "study": "modrl-router-v2-exact-zero-head-parity",
        "reference_policy": "deterministic completion-time routing",
        "zero_head_execution": ("full neural forward with same-state shortcut audit" if FULL_NEURAL else
                                "verified exact analytic fast path; neural advantage head is exactly zero"),
        "performance_reference": "native F7, not used as the parity target",
        "apps": list(APPS), "seed": SEED, "results": reports,
        "full_neural_path": FULL_NEURAL,
        "same_state_audit_decisions_requested": EQUIVALENCE_AUDIT_DECISIONS,
        "feature_cache_audit": dict(FEATURE_CACHE_AUDIT),
        "pass": overall, "training_started": False,
        "source_sha256": {name: file_sha(ROOT / name) for name in source_files},
    })
    print(json.dumps({"overall_pass": overall, "training_started": False,
                      "summary": str((OUT / "parity-summary.json").relative_to(ROOT))},
                     allow_nan=False), flush=True)
    if not overall:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
