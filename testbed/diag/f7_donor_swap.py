"""Matched MapReduce F7 vs event-triggered idle-donor conversion study."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))

from dfps.nsga2 import PlacementProblem  # noqa: E402
from dfps.sim import COLD, IDLE  # noqa: E402
from testbed import controller_check, sebs_scenario  # noqa: E402

OUT = ROOT / "results/host-network/f7-donor-swap-v1"
RESERVATION = OUT / "training-seed-reservation.json"
APP = "660.map-reduce"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
WARMUP_S = 60.0
DURATION_S = 960.0
MAX_DRAIN_S = 600.0
COOLDOWN_S = 60.0
EPS = 1e-9


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_json(value) -> str:
    return sha256_bytes(json.dumps(value, separators=(",", ":"), sort_keys=True).encode())


def safe(value):
    if isinstance(value, dict):
        return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [safe(v) for v in value]
    if isinstance(value, np.generic):
        return safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def git(*args):
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def provenance():
    files = ("dfps/sim.py", "dfps/o3s.py", "dfps/network.py", "testbed/frozen_live.py",
             "testbed/sebs_scenario.py", "testbed/diag/f7_donor_swap.py")
    return {
        "commit": git("rev-parse", "HEAD"),
        "dirty_tracked": git("status", "--porcelain", "--untracked-files=no"),
        "source_sha256": {name: sha256_bytes((ROOT / name).read_bytes()) for name in files},
    }


def scenario(seed: int):
    sc, sampler = sebs_scenario.build(
        int(seed), apps=[APP], rho=0.5, ne=10, duration_s=DURATION_S,
        arrivals="azure", weights="memory", peak_tasks_cap=0.0,
        network_model="HOST-1", network_profile=str(PROFILE),
    )
    initial = PlacementProblem(
        sc.network, sc.ecc, np.asarray([f.exec_time for f in sc.functions]), fw=sc.fw
    ).random(np.random.default_rng(int(seed)))
    return sc, sampler, initial


def idle_instance(sim, k: int, f: int, run):
    total = run.total
    for node in range(sim.N):
        room = float(sim.esc[node] - sim.storage_used[node])
        if node == run.node:
            room += total
        if room + EPS < total:
            continue
        for ins in sim.inst[node][f]:
            if ins.state == IDLE and ins.run is None and ins.swap_to is None:
                return ins
    return None


def has_target_in_progress(sim, f: int) -> bool:
    if any(int(f) in row for row in sim.pending_add):
        return True
    for k in range(sim.N):
        for g in range(sim.F):
            for ins in sim.inst[k][g]:
                final_f = ins.swap_to if ins.swap_to is not None else ins.f
                if final_f == f and (ins.state == COLD or ins.swap_to is not None):
                    return True
    return False


def queue_count(sim, f: int) -> int:
    return sum(len(sim.queue[k][f]) for k in range(sim.N))


def choose_donor(sim, k: int, target_f: int):
    candidates = []
    desired = sim.cnt[:, k] @ sim.sc.fw
    for donor_f in range(sim.F):
        if donor_f == target_f or int(sim.cnt[donor_f].sum()) < 2:
            continue
        if queue_count(sim, donor_f) > 0:
            continue
        if desired - float(sim.sc.fw[donor_f]) + float(sim.sc.fw[target_f]) > float(sim.sc.ecc[k]) + EPS:
            continue
        for ins in sim.inst[k][donor_f]:
            if ins.state == IDLE and ins.run is None and ins.swap_to is None:
                candidates.append((-int(sim.cnt[donor_f].sum()), donor_f, ins))
                break
    if not candidates:
        return None
    candidates.sort(key=lambda x: (x[0], x[1]))
    _neg_count, donor_f, ins = candidates[0]
    return donor_f, ins, float(sim.sc.ecc[k] - desired + sim.sc.fw[donor_f] - sim.sc.fw[target_f])


def install_donor_policy(sim):
    state = {
        "opportunities": 0,
        "successful_swaps": [],
        "skip_reasons": {},
        "seen": set(),
        "last_by_target": {},
        "check_ms": [],
        "layout_snapshots": [],
    }
    native_dispatch = sim._dispatch
    native_decide = sim.adjuster.decide

    def bump(reason):
        reasons = state["skip_reasons"]
        reasons[reason] = reasons.get(reason, 0) + 1

    def wrapped_dispatch(_sim, k, f):
        native_dispatch(k, f)
        if _sim.now < WARMUP_S - EPS or _sim.now >= DURATION_S - EPS:
            return
        q = _sim.queue[k][f]
        if not q:
            return
        run = q[0]
        key = (round(float(_sim.now), 9), int(k), int(f), int(run.req.id), int(run.task))
        if key in state["seen"]:
            return
        state["seen"].add(key)
        state["opportunities"] += 1
        t0 = time.perf_counter()
        try:
            if idle_instance(_sim, int(k), int(f), run) is not None:
                bump("usable_idle_target_exists")
                return
            if has_target_in_progress(_sim, int(f)):
                bump("target_cold_or_pending")
                return
            previous = state["last_by_target"].get(int(f), -math.inf)
            if _sim.now - previous < COOLDOWN_S - EPS:
                bump("target_cooldown")
                return
            donor = choose_donor(_sim, int(k), int(f))
            if donor is None:
                bump("no_feasible_idle_donor")
                return
            donor_f, ins, margin = donor
            before_total = int(_sim.cnt[:, int(k)].sum())
            donor_n_before = int(_sim.cnt[donor_f, int(k)])
            target_n_before = int(_sim.cnt[int(f), int(k)])
            donor_global_before = int(_sim.cnt[donor_f].sum())
            target_global_before = int(_sim.cnt[int(f)].sum())
            _sim.swap_instance(int(k), int(donor_f), int(f))
            _sim._fst_cache = {}
            if int(_sim.cnt[:, int(k)].sum()) != before_total:
                raise AssertionError("donor conversion changed the per-node replica count")
            if int(_sim.cnt[donor_f].sum()) < 1 or int(_sim.cnt[int(f)].sum()) < 1:
                raise AssertionError("conversion removed the last cluster-wide replica of a function")
            if float(_sim.cnt[:, int(k)] @ _sim.sc.fw) > float(_sim.sc.ecc[int(k)]) + EPS:
                raise AssertionError("donor conversion exceeded weighted node capacity")
            _sim.check_invariants()
            state["last_by_target"][int(f)] = float(_sim.now)
            state["successful_swaps"].append({
                "time_s": float(_sim.now), "node": int(k),
                "target_function": int(f), "target_function_name": f"f{int(_sim.sc.functions[int(f)].id)}",
                "donor_function": int(donor_f), "donor_function_name": f"f{int(_sim.sc.functions[donor_f].id)}",
                "queued_request_id": int(run.req.id), "queued_task": int(run.task),
                "target_queue_len": int(len(q)), "donor_queue_len_cluster": int(queue_count(_sim, donor_f)),
                "target_replicas_node_before": target_n_before,
                "target_replicas_cluster_before": target_global_before,
                "donor_replicas_node_before": donor_n_before,
                "donor_replicas_cluster_before": donor_global_before,
                "weighted_capacity_margin_after": margin,
                "cold_start_s": float(_sim.cold_start[int(f)]),
                "donor_idle_instance_token": int(ins.token),
                "next_relayout_snapshot": None,
            })
        finally:
            state["check_ms"].append((time.perf_counter() - t0) * 1e3)

    def wrapped_decide(_adj, _sim):
        result = native_decide(_sim)
        state["layout_snapshots"].append({
            "time_s": float(_sim.now),
            "layout_node_by_function": _sim.cnt.T.astype(int).tolist(),
            "switch_log": dict(_adj.log[-1]) if _adj.log else None,
        })
        return result

    sim._dispatch = MethodType(wrapped_dispatch, sim)
    sim.adjuster.decide = MethodType(wrapped_decide, sim.adjuster)
    return state


def summarize(values):
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {"n": 0, "mean_s": None, "p50_s": None, "p99_s": None}
    return {"n": int(len(a)), "mean_s": float(a.mean()),
            "p50_s": float(np.percentile(a, 50)), "p99_s": float(np.percentile(a, 99))}


def summarize_ms(values):
    a = np.asarray(values, dtype=float)
    if not len(a):
        return {"n": 0, "mean_ms": None, "p50_ms": None, "p99_ms": None}
    return {"n": int(len(a)), "mean_ms": float(a.mean()),
            "p50_ms": float(np.percentile(a, 50)), "p99_ms": float(np.percentile(a, 99))}


def run_arm(seed: int, arm: str):
    if arm not in ("f7", "f7-donor"):
        raise ValueError(f"unknown arm {arm}")
    sc, sampler, initial = scenario(seed)
    builder, _, _ = controller_check.systems("frozen7")
    sim, adj = builder(
        sc, initial, seed, warmup=WARMUP_S, duration=DURATION_S,
        drain_factor=MAX_DRAIN_S / DURATION_S, exec_sampler=sampler,
        record_requests=True, debug=True,
    )
    sim.track_res = True
    policy_state = install_donor_policy(sim) if arm == "f7-donor" else None
    function_waits = [[] for _ in range(sim.F)]
    function_moved_before_start = np.zeros(sim.F, dtype=int)
    service_rows = []
    original_exec = sim._exec_s
    def audited_exec(run):
        duration = float(original_exec(run))
        service_rows.append((int(run.req.id), int(run.task), int(run.f), duration))
        return duration
    sim._exec_s = audited_exec
    original_start = sim._start
    def audited_start(ins, run):
        if sim.in_window(run.req.t_arr):
            function_waits[int(run.f)].append(max(0.0, float(sim.now - run.t_enq)))
            if run.n_moves > 0:
                function_moved_before_start[int(run.f)] += 1
        return original_start(ins, run)
    sim._start = audited_start

    hb = OUT / "heartbeats" / f"{APP}.s{int(seed)}.{arm}.{os.getpid()}.log"
    hb.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(hb)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    start = time.perf_counter()
    result = sim.run()
    wall_s = time.perf_counter() - start
    sim.check_invariants()
    if result["n_unfinished"] or result["n_completed"] != result["n_arrived"]:
        raise RuntimeError(f"incomplete run {APP} s{seed} {arm}: {result['n_completed']}/{result['n_arrived']} done")

    service_rows.sort(key=lambda x: (x[0], x[1], x[2]))
    if policy_state is not None:
        for swap in policy_state["successful_swaps"]:
            later = next((s for s in policy_state["layout_snapshots"] if s["time_s"] > swap["time_s"] + EPS), None)
            if later is not None:
                layout = later["layout_node_by_function"]
                swap["next_relayout_snapshot"] = {
                    "time_s": later["time_s"],
                    "target_replicas_at_node": int(layout[swap["node"]][swap["target_function"]]),
                    "donor_replicas_at_node": int(layout[swap["node"]][swap["donor_function"]]),
                    "f7_relayout_switched": bool((later.get("switch_log") or {}).get("switched", False)),
                }

    fns = []
    for f, profile in enumerate(sc.functions):
        fns.append({"function": f, "name": f"f{int(profile.id)}",
                    "queue_wait": summarize(function_waits[f]),
                    "tasks_moved_before_start": int(function_moved_before_start[f])})
    metrics = {k: result.get(k) for k in (
        "n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan",
        "p99_makespan", "n_moved", "n_rerouted", "cold_starts", "cold_starts_total",
        "event_hash", "adjust_ms_p95", "plan_ms_p95", "late_bind_ms_p95")}
    output = {
        "study": "f7-donor-swap-v1", "app": APP, "seed": int(seed), "arm": arm,
        "scenario": {
            "trace_row": int(sc.meta["trace_row"]),
            "trace_offset_min": int(sc.meta["trace_offset_min"]),
            "trace_peak_to_mean": float(sc.meta["trace_peak_to_mean"]),
            "rho_effective": float(sc.meta["rho_effective"]),
            "rho_peak": float(sc.meta["rho_peak"]),
            "arrivals_hash": digest_json(sc.arrivals),
            "initial_layout_hash": sha256_bytes(np.asarray(initial, dtype=np.int64).tobytes()),
            "network_model": sc.network.model,
            "capacity_model": sc.meta["capacity_model"],
        },
        "service_draw_hash": digest_json(service_rows),
        "service_draw_count": len(service_rows),
        "metrics": metrics,
        "function_queue_wait": fns,
        "resources": result.get("resources", {}),
        "donor_policy": None if policy_state is None else {
            "opportunities": policy_state["opportunities"],
            "successful_swaps": policy_state["successful_swaps"],
            "skip_reasons": policy_state["skip_reasons"],
            "check_time_ms": summarize_ms(policy_state["check_ms"]),
        },
        "relayouts": [dict(x) for x in adj.log],
        "layout_snapshots": None if policy_state is None else policy_state["layout_snapshots"],
        "wall_s": float(wall_s), "max_drain_s": MAX_DRAIN_S,
        "provenance": provenance(),
    }
    return safe(output)


def atomic_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def run_one(job):
    seed, arm = job
    path = OUT / f"{APP}.s{seed}.{arm}.json"
    if path.exists():
        prior = json.loads(path.read_text(encoding="utf-8"))
        if prior.get("study") != "f7-donor-swap-v1" or prior.get("arm") != arm:
            raise RuntimeError(f"refusing incompatible existing result: {path}")
        return prior, "existing"
    row = run_arm(seed, arm)
    atomic_json(path, row)
    return row, "new"


def summarize_pairs(seeds):
    pairs = []
    for seed in seeds:
        base_path = OUT / f"{APP}.s{seed}.f7.json"
        alt_path = OUT / f"{APP}.s{seed}.f7-donor.json"
        if not base_path.exists() or not alt_path.exists():
            continue
        base = json.loads(base_path.read_text(encoding="utf-8"))
        alt = json.loads(alt_path.read_text(encoding="utf-8"))
        for key in ("arrivals_hash", "initial_layout_hash"):
            if base["scenario"][key] != alt["scenario"][key]:
                raise RuntimeError(f"seed {seed}: paired {key} mismatch")
        if base["service_draw_hash"] != alt["service_draw_hash"]:
            raise RuntimeError(f"seed {seed}: paired service draws differ")
        policy = dict(alt["donor_policy"])
        timing = policy.get("check_time_ms") or {}
        if "mean_ms" not in timing and "mean_s" in timing:
            policy["check_time_ms"] = {
                "n": timing.get("n"), "mean_ms": timing.get("mean_s"),
                "p50_ms": timing.get("p50_s"), "p99_ms": timing.get("p99_s"),
                "source_note": "Values were measured in milliseconds; the first result writer mislabeled these field suffixes as seconds.",
            }
        row = {"seed": int(seed), "requests": int(base["metrics"]["n_arrived"]),
               "completed_f7": int(base["metrics"]["n_completed"]),
               "completed_donor": int(alt["metrics"]["n_completed"]),
               "f7": base["metrics"], "f7_donor": alt["metrics"],
               "delta_donor_minus_f7_s": {
                   key: float(alt["metrics"][key] - base["metrics"][key])
                   for key in ("avg_makespan", "p50_makespan", "p99_makespan")},
               "donor_policy": policy,
               "function_queue_wait": {"f7": base["function_queue_wait"], "f7_donor": alt["function_queue_wait"]},
               "resources": {"f7": base["resources"], "f7_donor": alt["resources"]},
               "parity": {"arrivals": True, "initial_layout": True, "service_draws": True}}
        pairs.append(row)
    if not pairs:
        return {"completed_pairs": 0, "pairs": []}
    aggregate = {}
    for key in ("avg_makespan", "p50_makespan", "p99_makespan"):
        ds = [x["delta_donor_minus_f7_s"][key] for x in pairs]
        bs = [x["f7"][key] for x in pairs]
        aggregate[key] = {
            "mean_f7_seed_metric_s": float(np.mean(bs)),
            "mean_paired_delta_s": float(np.mean(ds)),
            "mean_paired_delta_percent": float(np.mean([d / b * 100.0 for d, b in zip(ds, bs)])),
            "improved_seeds": int(sum(d < 0 for d in ds)),
        }
    return {"study": "f7-donor-swap-v1", "app": APP,
            "training_seeds": list(map(int, seeds)), "completed_pairs": len(pairs),
            "aggregate_equal_seed_weight": aggregate, "pairs": pairs,
            "evaluation_opened": False}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args()
    if not RESERVATION.exists():
        ap.error(f"missing metadata-only reservation: {RESERVATION}")
    manifest = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if manifest.get("study") != "f7-donor-swap-v1" or not manifest.get("metadata_only"):
        ap.error("reservation manifest does not match the preregistered study")
    seeds = [int(x) for x in manifest["seeds"]]
    if len(seeds) != 4 or len(set(seeds)) != 4:
        ap.error("expected four distinct reserved training seeds")
    OUT.mkdir(parents=True, exist_ok=True)
    if a.report_only:
        report = summarize_pairs(seeds)
        atomic_json(OUT / "report.json", report)
        print(json.dumps({"completed_pairs": report["completed_pairs"],
                          "aggregate": report.get("aggregate_equal_seed_weight")}, indent=2))
        return
    jobs = [(seed, arm) for seed in seeds for arm in ("f7", "f7-donor")
            if not (OUT / f"{APP}.s{seed}.{arm}.json").exists()]
    print(f"reserved pairs: {len(seeds)}; runs remaining: {len(jobs)}; workers: {a.workers}", flush=True)
    failures = []
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        futures = {pool.submit(run_one, job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            try:
                row, status = future.result()
                m = row["metrics"]
                swaps = len((row.get("donor_policy") or {}).get("successful_swaps", []))
                print(f"{status} {APP} s{job[0]} {job[1]}: mean {m['avg_makespan']:.3f}s, "
                      f"P99 {m['p99_makespan']:.3f}s, complete {m['n_completed']}/{m['n_arrived']}, swaps {swaps}, "
                      f"wall {row['wall_s']:.1f}s", flush=True)
            except Exception as exc:  # noqa: BLE001 - record each failed registered cell
                failures.append({"seed": job[0], "arm": job[1], "error": repr(exc)})
                print(f"FAILED {APP} s{job[0]} {job[1]}: {exc!r}", flush=True)
    if failures:
        atomic_json(OUT / "failures.json", failures)
        raise SystemExit(f"{len(failures)} registered cell(s) failed; see {OUT / 'failures.json'}")
    report = summarize_pairs(seeds)
    atomic_json(OUT / "report.json", report)
    print(json.dumps({"completed_pairs": report["completed_pairs"],
                      "aggregate": report.get("aggregate_equal_seed_weight")}, indent=2))


if __name__ == "__main__":
    main()
