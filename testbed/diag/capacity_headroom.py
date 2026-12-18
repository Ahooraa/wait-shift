"""Matched F7 versus trailing-history capacity forecast diagnostic (training seeds only)."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import math
import os
import json
from pathlib import Path
import subprocess
import sys
import time
from types import MethodType

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))

from dfps.nsga2 import PlacementProblem
from dfps.sim import BUSY, COLD, IDLE, Sim
from testbed import controller_check, sebs_scenario

OUT = ROOT / "results/host-network/capacity-headroom-v1"
APPS = ("690.ml", "660.map-reduce")
MODES = ("f7", "history60")
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
WARMUP_S = 60.0
DURATION_S = 960.0
INTERVAL_S = 60.0
FIRST_MEASURED_RELAYOUT_S = 72.0
LAST_FULL_INTERVAL_START_S = 852.0
HISTORY_S = 60.0
UTIL_CAP = 0.8
MAX_DRAIN_S = 600.0


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest_json(value) -> str:
    return sha256(json.dumps(value, separators=(",", ":"), sort_keys=True).encode())


def json_safe(value, path="$", audit=None):
    """Serialize diagnostic NaN/Inf as null while retaining an audit trail."""
    if audit is None:
        audit = {"count": 0, "sample_paths": []}
    if isinstance(value, dict):
        return {str(k): json_safe(v, f"{path}.{k}", audit) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(v, f"{path}[{i}]", audit) for i, v in enumerate(value)]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        audit["count"] += 1
        if len(audit["sample_paths"]) < 20:
            audit["sample_paths"].append(path)
        return None
    return value


def code_provenance():
    def git(*args):
        p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
        return p.stdout.strip() if p.returncode == 0 else None
    return {
        "commit": git("rev-parse", "HEAD"),
        "dirty_tracked": git("status", "--porcelain", "--untracked-files=no"),
        "runner_sha256": sha256(Path(__file__).read_bytes()),
    }


def is_capture_time(t: float) -> bool:
    if t < FIRST_MEASURED_RELAYOUT_S - 1e-8 or t > LAST_FULL_INTERVAL_START_S + 1e-8:
        return False
    n = round((t - FIRST_MEASURED_RELAYOUT_S) / INTERVAL_S)
    return abs(t - (FIRST_MEASURED_RELAYOUT_S + n * INTERVAL_S)) < 1e-7


def scenario(app: str, seed: int):
    sc, sampler = sebs_scenario.build(
        seed, apps=[app], rho=0.5, ne=10, duration_s=DURATION_S,
        arrivals="azure", weights="memory", peak_tasks_cap=0.0,
        network_model="HOST-1", network_profile=str(PROFILE),
    )
    X0 = PlacementProblem(
        sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]), fw=sc.fw
    ).random(np.random.default_rng(seed))
    return sc, sampler, X0


def fn_rate_from_wf(sc, wf_rate):
    fn_rate = np.zeros(len(sc.functions), dtype=float)
    for wf, rate in zip(sc.workflows, np.asarray(wf_rate, dtype=float)):
        for f in wf.ft:
            fn_rate[int(f)] += float(rate)
    return fn_rate


def capacity_options(sim):
    """Decision-time options to host one more replica, using rounded weighted capacity."""
    layout = sim.cnt.T
    used = layout @ sim.sc.fw
    free = np.asarray(sim.sc.ecc, dtype=float) - used
    totals = layout.sum(axis=0)
    idle = np.zeros((sim.N, sim.F), dtype=int)
    for k in range(sim.N):
        for f in range(sim.F):
            idle[k, f] = sum(
                ins.state == IDLE and ins.run is None and ins.swap_to is None
                for ins in sim.inst[k][f]
            )
    direct, via_idle_donor = [], []
    for f in range(sim.F):
        direct_nodes = [int(k) for k in range(sim.N) if free[k] + 1e-9 >= sim.sc.fw[f]]
        donors = []
        for k in range(sim.N):
            if direct_nodes and int(k) in direct_nodes:
                continue
            for g in range(sim.F):
                if g == f or totals[g] <= 1 or idle[k, g] <= 0:
                    continue
                if free[k] + sim.sc.fw[g] + 1e-9 >= sim.sc.fw[f]:
                    donors.append((int(k), int(g)))
        direct.append(direct_nodes)
        via_idle_donor.append(donors)
    return {
        "weighted_free_by_node": free.astype(float).tolist(),
        "idle_replicas_by_node_function": idle.tolist(),
        "direct_add_nodes_by_function": direct,
        "idle_donor_options_by_function": via_idle_donor,
    }


class IntervalObserver:
    """Read-only queue-time integrator attached through Sim's observer callback."""
    def __init__(self, sc):
        self.sc = sc
        self.sim = None
        self.active = None
        self.rows = []

    @staticmethod
    def queue_counts(sim):
        out = np.zeros(sim.F, dtype=int)
        for key in sim.q_active:
            f, k = divmod(int(key), sim.N)
            out[f] += len(sim.queue[k][f])
        return out

    @staticmethod
    def idle_counts(sim):
        if sim._late_idle is not None:
            return np.asarray(sim._late_idle, dtype=int).sum(axis=0)
        out = np.zeros(sim.F, dtype=int)
        for k in range(sim.N):
            for f in range(sim.F):
                out[f] += sum(ins.state == IDLE and ins.run is None and ins.swap_to is None
                              for ins in sim.inst[k][f])
        return out

    @staticmethod
    def busy_counts(sim):
        out = np.zeros(sim.F, dtype=int)
        for k in range(sim.N):
            for f in range(sim.F):
                out[f] += sum(ins.state == BUSY and ins.run is not None for ins in sim.inst[k][f])
        return out

    def state(self, sim, with_busy=False):
        out = {"queue": self.queue_counts(sim), "idle": self.idle_counts(sim)}
        if with_busy:
            out["busy"] = self.busy_counts(sim)
        return out

    def begin(self, sim, decision):
        start = float(decision["time_s"])
        state = self.state(sim, with_busy=True)
        decision["queue_at_start"] = state["queue"].tolist()
        decision["idle_at_start"] = state["idle"].tolist()
        decision["busy_at_start"] = state["busy"].tolist()
        decision["capacity_options"] = capacity_options(sim)
        self.active = {
            "decision": decision, "start": start, "end": start + INTERVAL_S,
            "last_t": start, "queue_task_s": np.zeros(sim.F, dtype=float),
            "capacity_pressure_s": np.zeros(sim.F, dtype=float),
            "pressure_with_direct_free_s": np.zeros(sim.F, dtype=float),
            "max_queue": state["queue"].copy(),
        }

    def advance(self, sim, t):
        rec = self.active
        if rec is None:
            return
        t = min(float(t), rec["end"])
        dt = max(0.0, t - rec["last_t"])
        if dt:
            state = self.state(sim)
            q, idle = state["queue"], state["idle"]
            rec["queue_task_s"] += q * dt
            blocked = (q > 0) & (idle == 0)
            rec["capacity_pressure_s"] += blocked * dt
            opts = rec["decision"]["capacity_options"]
            for f in np.flatnonzero(blocked):
                if opts["direct_add_nodes_by_function"][int(f)]:
                    rec["pressure_with_direct_free_s"][int(f)] += dt
            rec["max_queue"] = np.maximum(rec["max_queue"], q)
        rec["last_t"] = t

    def finish(self, sim):
        rec = self.active
        if rec is None:
            return
        self.advance(sim, rec["end"])
        end_state = self.state(sim, with_busy=True)
        d = rec["decision"]
        d["queue_at_end"] = end_state["queue"].tolist()
        d["idle_at_end"] = end_state["idle"].tolist()
        d["busy_at_end"] = end_state["busy"].tolist()
        d["queue_delta"] = (end_state["queue"] - np.asarray(d["queue_at_start"])).tolist()
        d["max_queue"] = rec["max_queue"].tolist()
        d["queue_task_seconds"] = rec["queue_task_s"].tolist()
        d["capacity_pressure_seconds"] = rec["capacity_pressure_s"].tolist()
        d["pressure_seconds_with_direct_free_capacity"] = rec["pressure_with_direct_free_s"].tolist()
        d["realized"] = realized_interval(self.sc, rec["start"], rec["end"])
        self.rows.append(d)
        self.active = None

    def event_started(self, sim, t, seq, kind, a, b, c):
        if self.active is None:
            return
        self.advance(sim, t)
        if float(t) >= self.active["end"] - 1e-8:
            self.finish(sim)

    def late_bind(self, sim, request, workflow, parent_task, source):
        """Delegate to F7's own late-binding implementation without changing its decision."""
        policy = sim.router_policy
        sim.router_policy = None
        try:
            sim._late_bind(request, workflow, parent_task, source)
        finally:
            sim.router_policy = policy


def realized_interval(sc, lo, hi):
    wf_count = np.zeros(len(sc.workflows), dtype=int)
    fn_tasks = np.zeros(len(sc.functions), dtype=int)
    for t, wid, _origin in sc.arrivals:
        if lo <= t < hi:
            wf_count[int(wid)] += 1
            for f in sc.workflows[int(wid)].ft:
                fn_tasks[int(f)] += 1
    work = fn_tasks * np.asarray([f.exec_time for f in sc.functions], dtype=float)
    return {"workflow_requests": wf_count.tolist(), "function_task_arrivals": fn_tasks.tolist(),
            "function_work_seconds": work.tolist()}


def attach_diagnostics(sim, adj, sc, mode):
    observer = IntervalObserver(sc)
    sim.router_policy = observer       # event callback only; does not select routes or schedule events
    original_forecast = adj.forecast
    original_candidates = adj.candidates
    original_decide = adj.decide
    decisions = []

    def forecast(self, current_sim):
        if mode == "history60":
            wf_rate = self.window_rates(current_sim, HISTORY_S)
            # Independently recompute from strictly-past arrivals as a no-lookahead guard.
            lo = max(0.0, current_sim.now - HISTORY_S)
            past = [(t, wid) for t, wid, _ in current_sim.sc.arrivals if lo <= t < current_sim.now]
            counts = np.zeros(len(current_sim.sc.workflows), dtype=float)
            for _t, wid in past:
                counts[int(wid)] += 1.0
            expected = counts / max(min(HISTORY_S, current_sim.now), 1e-9)
            if not np.allclose(wf_rate, expected, rtol=0, atol=1e-9):
                raise AssertionError("history60 forecast included non-past arrivals or used the wrong window")
            fc = []
        else:
            fc, wf_rate = original_forecast(current_sim)
            L = min(float(self.horizon), float(current_sim.now))
            lo = max(0.0, current_sim.now - L)
            counts = np.zeros(len(current_sim.sc.workflows), dtype=float)
            for t, wid, _ in current_sim.sc.arrivals:
                if lo <= t < current_sim.now:
                    counts[int(wid)] += 1.0
            expected = counts / max(L, 1e-9)
            if not np.allclose(wf_rate, expected, rtol=0, atol=1e-9):
                raise AssertionError("F7 forecast did not match its registered past-only persistence window")
        self._capacity_headroom_wf_rate = np.asarray(wf_rate, dtype=float).copy()
        return fc, wf_rate

    def candidates(self, current_sim):
        names, layouts, fn_rate, n_local = original_candidates(current_sim)
        if is_capture_time(float(current_sim.now)):
            wf_rate = getattr(self, "_capacity_headroom_wf_rate", None)
            if wf_rate is None:
                raise AssertionError("missing past-only workflow-rate snapshot")
            target = np.asarray(layouts[1], dtype=int)
            wf = current_sim.sc.workflows
            f_rate = fn_rate_from_wf(current_sim.sc, wf_rate)
            expected_work = f_rate * INTERVAL_S * current_sim.exec_time
            decisions.append({
                "time_s": float(current_sim.now), "mode": mode,
                "forecast_window_s": float(self.horizon if mode == "f7" else HISTORY_S),
                "workflow_rate_per_s": np.asarray(wf_rate, dtype=float).tolist(),
                "function_rate_per_s": f_rate.tolist(),
                "predicted_function_work_seconds": expected_work.tolist(),
                "function_target_counts": target.sum(axis=0).astype(int).tolist(),
                "target_layout_node_by_function": target.tolist(),
                "current_layout_node_by_function": np.asarray(layouts[0], dtype=int).tolist(),
            })
        return names, layouts, fn_rate, n_local

    def decide(self, current_sim):
        before = len(decisions)
        out = original_decide(current_sim)
        if len(decisions) != before:
            row = decisions[-1]
            row["applied_layout_node_by_function"] = current_sim.cnt.T.astype(int).tolist()
            row["decision"] = dict(adj.log[-1])
            observer.begin(current_sim, row)
        return out

    adj.forecast = MethodType(forecast, adj)
    adj.candidates = MethodType(candidates, adj)
    adj.decide = MethodType(decide, adj)
    return observer, decisions


def run_arm(app, seed, mode):
    if app not in APPS or mode not in MODES:
        raise ValueError(f"unsupported app/mode: {app} / {mode}")
    sc, sampler, X0 = scenario(app, seed)
    builder, _warm, _live_cls = controller_check.systems("frozen7")
    # Sim.t_end = duration * (1 + drain_factor). Keep the registration's
    # 600 s maximum drain explicit; the Sim default is 20x and is not valid here.
    drain_factor = MAX_DRAIN_S / DURATION_S
    sim, adj = builder(sc, X0, seed, warmup=WARMUP_S, duration=DURATION_S,
                       drain_factor=drain_factor, exec_sampler=sampler, record_requests=True)
    if sim.t_end > DURATION_S + MAX_DRAIN_S + 1e-8:
        raise RuntimeError(f"simulator drain exceeds registered maximum: t_end={sim.t_end:.3f}s")
    sim.track_res = True
    observer, decisions = attach_diagnostics(sim, adj, sc, mode)
    service_rows = []
    hb_dir = OUT / "heartbeats"
    hb_dir.mkdir(parents=True, exist_ok=True)
    hb_path = hb_dir / f"{app}.s{int(seed)}.{mode}.{os.getpid()}-{time.time_ns()}.log"
    os.environ["DFPS_HEARTBEAT"] = str(hb_path)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    original_exec = sim._exec_s
    def audited_exec(run):
        value = float(original_exec(run))
        service_rows.append((int(run.req.id), int(run.task), int(run.f), value))
        return value
    sim._exec_s = audited_exec
    start = time.perf_counter()
    result = sim.run()
    wall_s = time.perf_counter() - start
    if observer.active is not None:
        observer.finish(sim)
    sim.check_invariants()
    if result["n_unfinished"] or result["n_completed"] != result["n_arrived"]:
        raise RuntimeError(f"incomplete run {app} s{seed} {mode}: {result['n_completed']}/{result['n_arrived']} done")
    expected_times = [FIRST_MEASURED_RELAYOUT_S + i * INTERVAL_S
                      for i in range(int((LAST_FULL_INTERVAL_START_S - FIRST_MEASURED_RELAYOUT_S) / INTERVAL_S) + 1)]
    got_times = [float(d["time_s"]) for d in decisions]
    if len(got_times) != len(expected_times) or not np.allclose(got_times, expected_times, rtol=0, atol=1e-7):
        raise RuntimeError(f"scheduled re-layout capture mismatch for {app} s{seed} {mode}: {got_times}")
    if len(observer.rows) != len(expected_times):
        raise RuntimeError(f"missing queue interval rows for {app} s{seed} {mode}")
    requests = sorted((int(rid), float(tarr), float(ms)) for rid, tarr, ms, _ok in sim.request_log)
    service_rows.sort(key=lambda x: (x[0], x[1], x[2]))
    service_hash = digest_json(service_rows)
    resources = dict(result.get("resources", {}))
    resources["same_node_mb"] = 0.0  # HOST-1 assigns zero transfer time/data movement inside one logical node.
    return {
        "app": app, "seed": int(seed), "mode": mode,
        "scenario": {
            "trace_row": int(sc.meta["trace_row"]),
            "trace_offset_min": int(sc.meta["trace_offset_min"]),
            "trace_peak_to_mean": float(sc.meta["trace_peak_to_mean"]),
            "rho_effective": float(sc.meta["rho_effective"]),
            "rho_peak": float(sc.meta["rho_peak"]),
            "arrivals_hash": digest_json(sc.arrivals),
            "initial_layout_hash": sha256(np.asarray(X0, dtype=np.int64).tobytes()),
            "network_model": sc.network.model,
            "capacity_model": sc.meta["capacity_model"],
        },
        "metrics": {k: result.get(k) for k in (
            "n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan",
            "p99_makespan", "n_moved", "n_adjust", "cold_starts", "event_hash",
            "adjust_ms_p95", "plan_ms_p95", "late_bind_ms_p95")},
        "resources": resources,
        "service_draw_hash": service_hash,
        "service_draw_count": len(service_rows),
        "requests": requests,
        "re_layout_intervals": observer.rows,
        "decision_rows": decisions,
        "wall_s": float(wall_s),
        "drain_max_s": MAX_DRAIN_S,
        "provenance": code_provenance(),
    }


def run_pair(app, seed):
    dest = OUT / app / f"{app}.s{int(seed)}.pair.json"
    if dest.exists():
        raise FileExistsError(f"refusing to overwrite {dest}")
    print(f"START {app} s{seed}", flush=True)
    reference = run_arm(app, seed, "f7")
    history = run_arm(app, seed, "history60")
    for key in ("arrivals_hash", "initial_layout_hash", "trace_row", "trace_offset_min"):
        if reference["scenario"][key] != history["scenario"][key]:
            raise RuntimeError(f"matched scenario mismatch {key}: {app} s{seed}")
    a, b = reference["metrics"], history["metrics"]
    for label, metrics in (("f7", a), ("history60", b)):
        for key in ("avg_makespan", "p50_makespan", "p99_makespan"):
            value = metrics.get(key)
            if value is None or not math.isfinite(float(value)):
                raise RuntimeError(f"non-finite primary outcome {label}.{key}: {value!r}")
    if (a["n_arrived"], a["n_completed"], a["n_unfinished"]) != (b["n_arrived"], b["n_completed"], b["n_unfinished"]):
        raise RuntimeError(f"completion mismatch: {app} s{seed}")
    if reference["service_draw_hash"] != history["service_draw_hash"] or reference["service_draw_count"] != history["service_draw_count"]:
        raise RuntimeError(f"common service draws differ: {app} s{seed}")
    # CRN must deliver the same task service duration for each request-task pair.
    if [x[0] for x in reference["requests"]] != [x[0] for x in history["requests"]]:
        raise RuntimeError(f"request order/identity mismatch: {app} s{seed}")
    per_request = [{"request_id": int(x[0]), "f7_makespan_s": float(x[2]),
                    "history60_makespan_s": float(y[2]), "delta_history_minus_f7_s": float(y[2] - x[2])}
                   for x, y in zip(reference["requests"], history["requests"])]
    # Forecast accuracy is calculated over identical re-layout windows; their realized arrivals must agree.
    joined = []
    for f7, alt in zip(reference["re_layout_intervals"], history["re_layout_intervals"]):
        if f7["time_s"] != alt["time_s"] or f7["realized"] != alt["realized"]:
            raise RuntimeError(f"interval alignment mismatch: {app} s{seed}")
        actual = np.asarray(f7["realized"]["function_work_seconds"], dtype=float)
        p0 = np.asarray(f7["predicted_function_work_seconds"], dtype=float)
        p1 = np.asarray(alt["predicted_function_work_seconds"], dtype=float)
        joined.append({"time_s": float(f7["time_s"]), "actual_function_work_seconds": actual.tolist(),
                       "f7_abs_error_seconds": np.abs(p0 - actual).tolist(),
                       "history60_abs_error_seconds": np.abs(p1 - actual).tolist(),
                       "f7_signed_error_seconds": (p0 - actual).tolist(),
                       "history60_signed_error_seconds": (p1 - actual).tolist()})
    f7_err = np.asarray([v for row in joined for v in row["f7_abs_error_seconds"]], dtype=float)
    h_err = np.asarray([v for row in joined for v in row["history60_abs_error_seconds"]], dtype=float)
    mean_delta = float(b["avg_makespan"] - a["avg_makespan"])
    p99_delta = float(b["p99_makespan"] - a["p99_makespan"])
    paired_delta = np.asarray([r["delta_history_minus_f7_s"] for r in per_request], dtype=float)
    result = {
        "app": app, "seed": int(seed), "f7": reference, "history60": history,
        "paired": {
            "mean_delta_s": mean_delta,
            "p50_delta_s": float(b["p50_makespan"] - a["p50_makespan"]),
            "p99_delta_s": p99_delta,
            "request_paired_delta_mean_s": float(paired_delta.mean()),
            "history60_mean_improvement_pct": float(100.0 * (a["avg_makespan"] - b["avg_makespan"]) / max(a["avg_makespan"], 1e-12)),
            "history60_p99_improvement_pct": float(100.0 * (a["p99_makespan"] - b["p99_makespan"]) / max(a["p99_makespan"], 1e-12)),
            "all_requests_paired": len(per_request),
        },
        "forecast": {
            "f7_work_mae_s": float(f7_err.mean()),
            "history60_work_mae_s": float(h_err.mean()),
            "history60_mae_improvement_pct": float(100.0 * (f7_err.mean() - h_err.mean()) / max(f7_err.mean(), 1e-12)),
            "intervals": joined,
        },
        "paired_request_deltas": per_request,
    }
    serialization_audit = {"count": 0, "sample_paths": []}
    result = json_safe(result, audit=serialization_audit)
    result["serialization_audit"] = {
        "nonfinite_diagnostic_values_written_as_null": serialization_audit["count"],
        "sample_paths": serialization_audit["sample_paths"],
        "primary_latency_metrics_required_finite": True,
    }
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(dest)
    print(f"DONE {app} s{seed}: mean {a['avg_makespan']:.4f}->{b['avg_makespan']:.4f}s, "
          f"P99 {a['p99_makespan']:.4f}->{b['p99_makespan']:.4f}s, "
          f"work MAE {f7_err.mean():.4f}->{h_err.mean():.4f}s, wall {reference['wall_s']+history['wall_s']:.1f}s", flush=True)
    return result


def aggregate():
    rows = []
    for app in APPS:
        for path in sorted((OUT / app).glob("*.pair.json")):
            rows.append(json.loads(path.read_text(encoding="utf-8")))
    by_app = {}
    per_seed = []
    for app in APPS:
        group = [r for r in rows if r["app"] == app]
        if not group:
            continue
        f7_mae = [r["forecast"]["f7_work_mae_s"] for r in group]
        h_mae = [r["forecast"]["history60_work_mae_s"] for r in group]
        mean_pct = [r["paired"]["history60_mean_improvement_pct"] for r in group]
        p99_pct = [r["paired"]["history60_p99_improvement_pct"] for r in group]
        pressure = []
        actionable = []
        pressure_rows = []
        app_sc, _, _ = scenario(app, int(group[0]["seed"]))
        function_rows = []
        for fid, function_name in enumerate(app_sc.meta["function_names"]):
            by_seed = {}
            all_f7_abs, all_hist_abs, all_f7_signed, all_hist_signed = [], [], [], []
            for r in group:
                f7_abs = [it["f7_abs_error_seconds"][fid] for it in r["forecast"]["intervals"]]
                hist_abs = [it["history60_abs_error_seconds"][fid] for it in r["forecast"]["intervals"]]
                f7_signed = [it["f7_signed_error_seconds"][fid] for it in r["forecast"]["intervals"]]
                hist_signed = [it["history60_signed_error_seconds"][fid] for it in r["forecast"]["intervals"]]
                by_seed[str(r["seed"])] = {
                    "f7_mae_s": float(np.mean(f7_abs)), "history60_mae_s": float(np.mean(hist_abs)),
                    "f7_signed_bias_s": float(np.mean(f7_signed)), "history60_signed_bias_s": float(np.mean(hist_signed)),
                }
                all_f7_abs.extend(f7_abs)
                all_hist_abs.extend(hist_abs)
                all_f7_signed.extend(f7_signed)
                all_hist_signed.extend(hist_signed)
            function_rows.append({
                "function_index": fid, "function": function_name,
                "f7_mae_s": float(np.mean(all_f7_abs)), "history60_mae_s": float(np.mean(all_hist_abs)),
                "f7_signed_bias_s": float(np.mean(all_f7_signed)),
                "history60_signed_bias_s": float(np.mean(all_hist_signed)),
                "per_seed": by_seed,
            })
        for r in group:
            n_pressure = 0
            n_action = 0
            n_pressure_layout = 0
            n_direct = 0
            n_donor = 0
            pressure_task_s = 0.0
            for f7, alt in zip(r["f7"]["re_layout_intervals"], r["history60"]["re_layout_intervals"]):
                qsec = np.asarray(f7["capacity_pressure_seconds"], dtype=float)
                changed = np.asarray(f7["function_target_counts"]) != np.asarray(alt["function_target_counts"])
                pressured_functions = np.flatnonzero(qsec > 0)
                if len(pressured_functions):
                    n_pressure += 1
                    pressure_task_s += float(qsec.sum())
                    options = f7["capacity_options"]
                    if any(options["direct_add_nodes_by_function"][int(f)] for f in pressured_functions):
                        n_direct += 1
                    if any(options["idle_donor_options_by_function"][int(f)] for f in pressured_functions):
                        n_donor += 1
                    f7_layout = np.asarray(f7["target_layout_node_by_function"], dtype=int)
                    alt_layout = np.asarray(alt["target_layout_node_by_function"], dtype=int)
                    if not np.array_equal(f7_layout[:, pressured_functions], alt_layout[:, pressured_functions]):
                        n_pressure_layout += 1
                if np.any((qsec > 0) & changed):
                    n_action += 1
            pressure.append(n_pressure)
            actionable.append(n_action)
            f7 = r["f7"]
            alt = r["history60"]
            fm, hm = f7["metrics"], alt["metrics"]
            fr, hr = f7["resources"], alt["resources"]
            pressure_rows.append({
                "intervals_with_runnable_queue_and_no_idle_replica": n_pressure,
                "pressure_intervals_with_count_change_for_pressured_function": n_action,
                "pressure_intervals_with_target_layout_change_for_pressured_function": n_pressure_layout,
                "pressure_intervals_with_direct_free_capacity": n_direct,
                "pressure_intervals_with_idle_donor_reallocation_option": n_donor,
                "function_queue_task_seconds_across_sampled_intervals": pressure_task_s,
            })
            def arm_row(run, metrics, resources):
                return {
                    "n_arrived": metrics["n_arrived"], "n_completed": metrics["n_completed"],
                    "n_unfinished": metrics["n_unfinished"],
                    "mean_s": metrics["avg_makespan"], "p50_s": metrics["p50_makespan"],
                    "p99_s": metrics["p99_makespan"], "cold_starts": metrics["cold_starts"],
                    "moved_requests": metrics["n_moved"], "adjust_p95_ms": metrics["adjust_ms_p95"],
                    "plan_p95_ms": metrics["plan_ms_p95"], "mean_container_s": resources["provisioned_container_s"],
                    "state_mb": resources["state_mb"], "same_host_mb": resources["same_host_mb"],
                    "cross_host_mb": resources["cross_host_mb"], "trace_row": run["scenario"]["trace_row"],
                    "trace_offset_min": run["scenario"]["trace_offset_min"],
                }
            per_seed.append({
                "app": app, "seed": r["seed"], "f7": arm_row(f7, fm, fr),
                "history60": arm_row(alt, hm, hr), "paired": r["paired"],
                "forecast": {
                    "f7_function_work_mae_s": r["forecast"]["f7_work_mae_s"],
                    "history60_function_work_mae_s": r["forecast"]["history60_work_mae_s"],
                    "history60_mae_improvement_pct": r["forecast"]["history60_mae_improvement_pct"],
                }, "capacity_pressure": pressure_rows[-1],
                "serialization_audit": r.get("serialization_audit", {}),
            })
        by_app[app] = {
            "n_seeds": len(group), "seeds": [r["seed"] for r in group],
            "f7_mae_mean_s": float(np.mean(f7_mae)), "history60_mae_mean_s": float(np.mean(h_mae)),
            "history60_mae_improvement_mean_pct": float(np.mean([r["forecast"]["history60_mae_improvement_pct"] for r in group])),
            "history60_mae_increase_vs_f7_pct": float(100.0 * (np.mean(h_mae) - np.mean(f7_mae)) / max(np.mean(f7_mae), 1e-12)),
            "history60_mean_improvement_pct_by_seed": mean_pct,
            "history60_p99_improvement_pct_by_seed": p99_pct,
            "mean_seed_level_latency_s": {
                "f7": {key: float(np.mean([r["f7"]["metrics"][metric] for r in group]))
                       for key, metric in (("mean", "avg_makespan"), ("p50", "p50_makespan"), ("p99", "p99_makespan"))},
                "history60": {key: float(np.mean([r["history60"]["metrics"][metric] for r in group]))
                              for key, metric in (("mean", "avg_makespan"), ("p50", "p50_makespan"), ("p99", "p99_makespan"))},
            },
            "mean_paired_improvement_pct": {
                "mean": float(np.mean(mean_pct)), "p99": float(np.mean(p99_pct)),
            },
            "function_work_forecast_by_function": function_rows,
            "capacity_pressure_intervals_by_seed": pressure,
            "pressure_with_count_change_intervals_by_seed": actionable,
            "pressure_detail_by_seed": pressure_rows,
            "mae_gate_seeds": sum(r["forecast"]["history60_mae_improvement_pct"] >= 5.0 for r in group),
            "latency_gate_seeds": sum(
                (r["paired"]["history60_mean_improvement_pct"] >= 1.0 or r["paired"]["history60_p99_improvement_pct"] >= 1.0)
                and r["paired"]["history60_mean_improvement_pct"] >= -1.0
                and r["paired"]["history60_p99_improvement_pct"] >= -1.0 for r in group),
        }
    report = {
        "study": "capacity-headroom-v1", "status": "partial" if len(rows) < 8 else "complete",
        "rows": len(rows), "expected_rows": 8, "by_app": by_app,
        "per_seed_results": per_seed,
        "provenance": {
            "run_code_sha256s": sorted({
                arm["provenance"]["runner_sha256"]
                for row in rows for arm in (row["f7"], row["history60"])
            }),
            "analysis_code_sha256": sha256(Path(__file__).read_bytes()),
        },
        "decision": "pending until all eight pairs are complete" if len(rows) < 8 else None,
    }
    if len(rows) == 8:
        advances = []
        for app, v in by_app.items():
            repeat_pressure_action = sum(p >= 2 and a >= 2 for p, a in zip(
                v["capacity_pressure_intervals_by_seed"], v["pressure_with_count_change_intervals_by_seed"]))
            if v["mae_gate_seeds"] >= 3 and repeat_pressure_action >= 3 and v["latency_gate_seeds"] >= 3:
                advances.append(app)
        report["decision"] = {"advance_apps": advances,
                              "advance": bool(advances),
                              "rule": "per app: >=3/4 seeds pass the >=5% work-MAE gate, >=3/4 have >=2 capacity-pressure intervals with count changes, and >=3/4 pass the paired latency gate"}
    dest = OUT / "report.json"
    tmp = dest.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(dest)
    print(json.dumps(report, indent=2), flush=True)


def run_all(seeds, workers):
    jobs = [(app, int(seed)) for app in APPS for seed in seeds
            if not (OUT / app / f"{app}.s{int(seed)}.pair.json").exists()]
    failures = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(run_pair, app, seed): (app, seed) for app, seed in jobs}
        for fut in as_completed(futs):
            app, seed = futs[fut]
            try:
                fut.result()
            except Exception as exc:
                failures.append({"app": app, "seed": seed, "error": repr(exc)})
                print(f"FAILED {app} s{seed}: {exc!r}", flush=True)
    aggregate()
    if failures:
        (OUT / "failures.json").write_text(json.dumps(failures, indent=2) + "\n", encoding="utf-8")
        raise SystemExit(f"{len(failures)} pair(s) failed; see {OUT / 'failures.json'}")
    (OUT / "failures.json").unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run")
    run.add_argument("--seeds", type=int, nargs="+", default=[1600, 1601, 1602, 1603])
    run.add_argument("--workers", type=int, default=2)
    sub.add_parser("report")
    a = p.parse_args()
    if a.cmd == "run":
        if not OUT.exists():
            OUT.mkdir(parents=True)
        reservation = json.loads((OUT / "training-seed-reservation.json").read_text(encoding="utf-8"))
        if a.seeds != reservation["seeds"]:
            raise SystemExit("requested seeds do not match the metadata-only reservation")
        if not reservation["training_only"] or reservation["evaluation_manifest_opened"]:
            raise SystemExit("reservation does not confirm the registered training-only data boundary")
        if not jobs_for(a.seeds):
            raise SystemExit("all registered pairs already have saved results; use report")
        if a.workers < 1:
            raise SystemExit("workers must be at least one")
        run_all(a.seeds, a.workers)
    else:
        aggregate()


def jobs_for(seeds):
    return [(app, int(seed)) for app in APPS for seed in seeds
            if not (OUT / app / f"{app}.s{int(seed)}.pair.json").exists()]


if __name__ == "__main__":
    main()
