"""P99 opportunity test for workflow-exposure-aware F7 donor conversion."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
from pathlib import Path
import signal
import sys
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps import sim as sim_module  # noqa: E402
from testbed.diag import f7_donor_swap as donor  # noqa: E402

OUT = ROOT / "results/host-network/f7-workflow-donor-v1"
RESERVATION = OUT / "training-seed-reservation.json"
FROZEN = OUT / "implementation-frozen.json"
APP = "660.map-reduce"
ARMS = ("f7", "f7-donor", "f7-exposure")
HORIZON_S = 60.0
EPS = 1e-9
BOOTSTRAP_REPS = 10_000
BOOTSTRAP_SEED = 20261201
MAX_CELL_S = 45 * 60
donor.OUT = OUT


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value):
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def _read_seeds():
    data = json.loads(RESERVATION.read_text(encoding="utf-8"))
    if data.get("study") != "f7-workflow-donor-v1" or not data.get("metadata_only"):
        raise ValueError("fresh training-seed reservation missing or malformed")
    return tuple(int(s) for s in data["seeds"])


def _verify_implementation_frozen():
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    if frozen.get("study") != "f7-workflow-donor-v1":
        raise ValueError("implementation freeze manifest mismatch")
    for name, expected in frozen["source_sha256"].items():
        actual = sha(ROOT / name)
        if actual != expected:
            raise RuntimeError(f"frozen source changed: {name}")
    if frozen.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("seed reservation changed after implementation freeze")
    return frozen


def _track_arrived_workflows(sim):
    """Track task status using visible task starts/completions, never future draws."""
    original_req = sim_module.Req
    ctx = {"new_req": None}
    active = {}

    class TrackedReq(original_req):
        def __new__(cls):
            obj = original_req.__new__(cls)
            ctx["new_req"] = obj
            return obj

    sim_module.Req = TrackedReq
    native_arrive = sim._ev_arrive

    def wrapped_arrive(_sim, wid, origin, c):
        ctx["new_req"] = None
        result = native_arrive(wid, origin, c)
        req = ctx["new_req"]
        if req is not None and req.left > 0 and req.id is not None:
            active[int(req.id)] = {"req": req, "not_started": set(range(req.wf.n))}
        return result

    sim._ev_arrive = MethodType(wrapped_arrive, sim)
    native_start = sim._start

    def wrapped_start(_sim, ins, run):
        row = active.get(int(run.req.id))
        if row is not None:
            row["not_started"].discard(int(run.task))
        return native_start(ins, run)

    sim._start = MethodType(wrapped_start, sim)
    native_done = sim._ev_done

    def wrapped_done(_sim, ins, token, c):
        run = ins.run
        req = None if run is None else run.req
        result = native_done(ins, token, c)
        if req is not None and req.left <= 0:
            active.pop(int(req.id), None)
        return result

    sim._ev_done = MethodType(wrapped_done, sim)
    sim._active_workflow_tasks = active
    native_run = sim.run

    def tracked_run():
        try:
            return native_run()
        finally:
            sim_module.Req = original_req

    sim.run = tracked_run
    return active


def _work_by_function(sim):
    work = np.zeros(sim.F, dtype=float)
    for row in getattr(sim, "_active_workflow_tasks", {}).values():
        req = row["req"]
        for task in row["not_started"]:
            f = int(req.wf.ft[int(task)])
            work[f] += float(sim.exec_time[f])
    for k in range(sim.N):
        for f in range(sim.F):
            for ins in sim.inst[k][f]:
                if ins.state == sim_module.BUSY and ins.run is not None:
                    elapsed = max(0.0, float(sim.now - ins.run.t_start))
                    work[f] += max(0.0, float(sim.exec_time[f]) - elapsed)
    lam = np.asarray(sim.lam, dtype=float)
    if lam.shape == (sim.F, sim.N):
        work += HORIZON_S * np.maximum(0.0, lam.sum(axis=1)) * np.asarray(sim.exec_time)
    return work


def _feasible_donors(sim, k: int, target_f: int):
    candidates = []
    desired = float(sim.cnt[:, k] @ sim.sc.fw)
    for donor_f in range(sim.F):
        if donor_f == target_f or int(sim.cnt[donor_f].sum()) < 2:
            continue
        if donor.queue_count(sim, donor_f) > 0:
            continue
        if desired - float(sim.sc.fw[donor_f]) + float(sim.sc.fw[target_f]) > float(sim.sc.ecc[k]) + EPS:
            continue
        for ins in sim.inst[k][donor_f]:
            if ins.state == sim_module.IDLE and ins.run is None and ins.swap_to is None:
                margin = float(sim.sc.ecc[k] - desired + sim.sc.fw[donor_f] - sim.sc.fw[target_f])
                candidates.append((donor_f, ins, margin))
                break
    return candidates


def _exposure_choose(sim, k, target_f):
    candidates = _feasible_donors(sim, int(k), int(target_f))
    if not candidates:
        return None
    diag = sim._donor_exposure_diag
    work = _work_by_function(sim)
    n = sim.cnt.sum(axis=1).astype(int)
    nf, wf = int(target_f), float(work[int(target_f)])
    before_target = wf / max(1, int(n[nf]))
    scored = []
    for donor_f, ins, margin in candidates:
        ng = int(n[donor_f])
        if ng <= 1:
            continue
        before = max(before_target, float(work[donor_f]) / ng)
        after = max(wf / (int(n[nf]) + 1), float(work[donor_f]) / (ng - 1))
        gain = float(before - after)
        scored.append((gain, int(donor_f), ins, margin,
                       float(work[nf]), float(work[donor_f]), before, after))
    diag["checks"] += 1
    diag["eligible_action_sets"] += 1
    if not scored:
        return None
    scored.sort(key=lambda row: (-row[0], row[1]))
    best = scored[0]
    diag["scores"].append({"time_s": float(sim.now), "node": int(k),
                           "target_function": nf,
                           "candidates": [{"donor_function": x[1], "gain_work_s": x[0],
                                           "target_work_s": x[4], "donor_work_s": x[5],
                                           "max_pressure_before_s": x[6],
                                           "max_pressure_after_s": x[7]} for x in scored],
                           "selected_donor": best[1] if best[0] > EPS else None})
    if best[0] <= EPS:
        diag["nonpositive_gate_rejects"] += 1
        return None
    diag["workload_samples"].append({"time_s": float(sim.now), "target_function": nf,
                                     "selected_donor": best[1], "target_work_s": best[4],
                                     "donor_work_s": best[5], "estimated_max_pressure_reduction_s": best[0]})
    return best[1], best[2], best[3]


def _run_exposure(seed):
    original_req = sim_module.Req
    native_choose = donor.choose_donor
    native_install = donor.install_donor_policy
    holder = {}

    def install(sim):
        _track_arrived_workflows(sim)
        state = native_install(sim)
        diag = {"checks": 0, "eligible_action_sets": 0, "nonpositive_gate_rejects": 0,
                "scores": [], "workload_samples": []}
        sim._donor_exposure_diag = diag
        holder["diag"], holder["policy_state"] = diag, state
        return state

    donor.choose_donor = _exposure_choose
    donor.install_donor_policy = install
    try:
        result = donor.run_arm(int(seed), "f7-donor")
    finally:
        donor.choose_donor = native_choose
        donor.install_donor_policy = native_install
        sim_module.Req = original_req
    diag = holder.get("diag", {"checks": 0, "eligible_action_sets": 0,
                                "nonpositive_gate_rejects": 0, "scores": [], "workload_samples": []})
    result["donor_policy"]["exposure_diag"] = diag
    skipped = result["donor_policy"]["skip_reasons"].get("no_feasible_idle_donor", 0)
    rejected = min(skipped, diag["nonpositive_gate_rejects"])
    if rejected:
        result["donor_policy"]["skip_reasons"]["no_feasible_idle_donor"] -= rejected
        result["donor_policy"]["skip_reasons"]["projected_work_nonpositive"] = rejected
    return result


def run_cell(job):
    seed, arm = int(job[0]), str(job[1])
    path = OUT / f"{APP}.s{seed}.{arm}.json"
    _verify_implementation_frozen()
    code_hash = sha(Path(__file__))
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("study") != "f7-workflow-donor-v1" or old.get("runner_sha256") != code_hash:
            raise RuntimeError(f"refusing incompatible existing result {path}")
        return old
    start = time.perf_counter()
    signal.alarm(MAX_CELL_S)
    try:
        if arm == "f7-exposure":
            result = _run_exposure(seed)
        else:
            result = donor.run_arm(seed, arm)
    finally:
        signal.alarm(0)
    result["study"] = "f7-workflow-donor-v1"
    result["arm"] = arm
    result["runner_sha256"] = code_hash
    result["wall_s_new_runner"] = float(time.perf_counter() - start)
    atomic_json(path, result)
    m = result["metrics"]
    print(f"done seed={seed} arm={arm}: P99={m['p99_makespan']:.3f}s "
          f"completed={m['n_completed']}/{m['n_arrived']}", flush=True)
    return result


def bootstrap_mean_reduction(rows, arm):
    values = np.asarray([(r["f7_p99_s"] - r[f"{arm}_p99_s"]) / r["f7_p99_s"]
                         for r in rows], dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    reps = np.empty(BOOTSTRAP_REPS)
    for i in range(BOOTSTRAP_REPS):
        reps[i] = float(values[rng.integers(0, len(values), len(values))].mean())
    return float(values.mean()), [float(x) for x in np.percentile(reps, [2.5, 97.5])]


def analyze(seeds):
    rows = []
    for seed in seeds:
        data = {arm: json.loads((OUT / f"{APP}.s{seed}.{arm}.json").read_text()) for arm in ARMS}
        f7, fixed, exposure = (data[a] for a in ARMS)
        for arm in (fixed, exposure):
            for key in ("arrivals_hash", "initial_layout_hash", "service_draw_hash"):
                if f7["scenario"].get(key) != arm["scenario"].get(key):
                    raise ValueError(f"seed {seed}: {key} mismatch")
            met = arm["metrics"]
            if met["n_unfinished"] != 0 or met["n_completed"] != met["n_arrived"]:
                raise ValueError(f"seed {seed} arm {arm['arm']} incomplete")
        for arm in (f7,):
            if arm["metrics"]["n_unfinished"] != 0 or arm["metrics"]["n_completed"] != arm["metrics"]["n_arrived"]:
                raise ValueError(f"seed {seed} F7 incomplete")
        row = {"seed": seed, "requests": int(f7["metrics"]["n_completed"])}
        for arm_name, result in zip(ARMS, (f7, fixed, exposure)):
            m = result["metrics"]
            row[f"{arm_name}_p99_s"] = float(m["p99_makespan"])
            row[f"{arm_name}_mean_s"] = float(m["avg_makespan"])
            row[f"{arm_name}_p50_s"] = float(m["p50_makespan"])
            n = max(1, int(m["n_completed"]))
            row[f"{arm_name}_cross_host_mb_per_workflow"] = float(result.get("resources", {}).get("cross_host_mb", 0.0)) / n
            policy = result.get("donor_policy") or {}
            row[f"{arm_name}_swaps"] = len(policy.get("successful_swaps", []))
        row["f7_arrived"] = int(f7["metrics"]["n_arrived"])
        row["f7_unfinished"] = int(f7["metrics"]["n_unfinished"])
        rows.append(row)
    mean_exp, ci = bootstrap_mean_reduction(rows, "f7-exposure")
    mean_fixed, _ = bootstrap_mean_reduction(rows, "f7-donor")
    gate_seeds = sum((r["f7_p99_s"]-r["f7-exposure_p99_s"])/r["f7_p99_s"] >= 0.01 for r in rows)
    all_valid = len(rows) == len(seeds)
    decision = "advance_to_new_transformer_registration" if (
        all_valid and mean_exp >= 0.01 and ci[0] > 0 and gate_seeds >= 4 and
        mean_exp > mean_fixed
    ) else "stop_before_transformer_training"
    summary = {"study":"f7-workflow-donor-v1", "objective":"arrival-to-completion P99 only",
               "seeds":list(seeds), "rows":rows,
               "equal_trace_mean_p99_reduction_exposure_vs_f7":mean_exp,
               "paired_trace_bootstrap_95pct_ci_reduction":ci,
               "equal_trace_mean_p99_reduction_fixed_donor_vs_f7":mean_fixed,
               "exposure_seed_p99_wins_ge_1pct":int(gate_seeds),
               "decision":decision,
               "formal_evaluation_opened":False,
               "reservation_sha256":sha(RESERVATION), "runner_sha256":sha(Path(__file__))}
    atomic_json(OUT / "report.json", summary)
    lines=["# F7 workflow-aware donor-selection test", "", f"Decision: **{decision}**.",
           "Objective: arrival-to-completion P99; cross-host MB is diagnostic only.", "",
           f"Equal-trace mean P99 reduction: exposure gate {mean_exp:.2%} (paired trace-bootstrap 95% CI {ci[0]:.2%}, {ci[1]:.2%}); fixed donor {mean_fixed:.2%}.",
           f"Exposure gate improved P99 by ≥1% on {gate_seeds}/{len(rows)} traces.", "",
           "| Seed | Requests | F7 P99 (s) | Fixed donor P99 (s) | Exposure-gate P99 (s) | Exposure swaps | Cross-host MB/workflow F7→exposure |",
           "|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(f"| {r['seed']} | {r['requests']} | {r['f7_p99_s']:.3f} | {r['f7-donor_p99_s']:.3f} | {r['f7-exposure_p99_s']:.3f} | {r['f7-exposure_swaps']} | {r['f7_cross_host_mb_per_workflow']:.3f}→{r['f7-exposure_cross_host_mb_per_workflow']:.3f} |")
    (OUT / "report.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print("\n".join(lines[:7]), flush=True)
    return summary


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("run", "report"))
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    seeds = _read_seeds()
    _verify_implementation_frozen()
    if args.command == "report":
        analyze(seeds)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(s, a) for s in seeds for a in ARMS]
    errors = []
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(run_cell, job): job for job in jobs}
        for future in as_completed(futures):
            job = futures[future]
            try:
                future.result()
            except Exception as exc:
                errors.append({"seed": job[0], "arm": job[1], "error": repr(exc)})
                print(f"FAILED seed={job[0]} arm={job[1]}: {exc!r}", flush=True)
    atomic_json(OUT / "run-status.json", {"expected":len(jobs), "errors":errors})
    if errors:
        raise SystemExit(f"{len(errors)} cell(s) failed; preserve results and do not replace")
    analyze(seeds)


if __name__ == "__main__":
    main()
