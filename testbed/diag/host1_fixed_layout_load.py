"""Controlled demand variation with the saved F7 and locality layouts fixed."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import signal
import sys
import time
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from dfps.traces import thin_arrivals
from testbed import controller_check, sebs_scenario
from testbed.diag.host1_replica_destinations import PROFILE, SEEDS

OUT = ROOT / "results/host-network/fixed-layout-load"
SAVED = ROOT / "results/host-network/joint-retention"
DURATION = 960.
WARMUP = 60.
MODES = ("f7", "locality")
LEVELS = ("low", "high")
CATEGORIES = tuple(f"{kind}_{place}" for kind in ("root_input", "dag_handoff", "relocation")
                   for place in ("same_node", "same_host", "cross_host"))


def scenario(seed, level):
    sc, sampler = sebs_scenario.build(
        seed, apps=["690.ml"], rho=.5, ne=10, duration_s=DURATION,
        arrivals="azure", weights="memory", peak_tasks_cap=300.,
        network_model="HOST-1", network_profile=PROFILE)
    high_rate = np.asarray(sc.meta["rate_series"]) * 1.5
    high = thin_arrivals(high_rate[None, :], 60., DURATION, 10,
                         np.random.default_rng(seed + 71000))
    accept = np.random.default_rng(seed + 72000).random(len(high)) < 1. / 3.
    low = [event for event, selected in zip(high, accept) if selected]
    sc.arrivals = high if level == "high" else low
    multiplier = 1.5 if level == "high" else .5
    sc.meta["rho_effective"] *= multiplier
    sc.meta["rho_peak"] *= multiplier
    sc.meta["rate_series"] = (np.asarray(sc.meta["rate_series"]) * multiplier).tolist()
    sc.meta["peak_tasks_per_s"] *= multiplier
    sc.meta["n_arrivals"] = len(sc.arrivals)
    return sc, sampler, high, low


def simulate(seed, level, mode, saved):
    sc, sampler, high, low = scenario(seed, level)
    initial = np.asarray(saved["arms"][mode]["decisions"][0]["selected"], dtype=int)
    other = np.asarray(saved["arms"]["f7"]["decisions"][0]["selected"], dtype=int)
    if not np.array_equal(initial.sum(0), other.sum(0)):
        raise ValueError("Function counts differ between layouts")
    if (initial @ sc.fw > sc.ecc + 1e-9).any():
        raise ValueError("Saved layout exceeds capacity")
    build, _, _ = controller_check.systems("frozen7")
    sim, adjuster = build(sc, initial, seed, warmup=WARMUP, duration=DURATION,
                          exec_sampler=sampler)
    adjuster.churn["no_relayout"] = True
    sim.track_res = True
    volumes = dict.fromkeys(CATEGORIES, 0.)
    queue_samples = []
    checkpoints = []
    original_at, original_adjust, original_apply = Sim._at, Sim._ev_adjust, Sim.apply_placement

    def at(s, t, kind, a=None, b=None, c=None):
        if s is sim and WARMUP <= s.now < DURATION and kind in ("state", "enqueue"):
            entries = s.__dict__.get("_xl", [])
            if kind == "state":
                entries = entries[-1:]
                category = "root_input" if not a.wf.parents[b] else "dag_handoff"
            elif hasattr(a, "sizes") and len(a.sizes) and len(entries) >= len(a.sizes):
                entries = entries[-len(a.sizes):]
                category = "relocation"
            else:
                entries, category = [], "relocation"
            for source, dest, mb in entries:
                locality = ("same_node" if source == dest else
                            "same_host" if s.net.hosts[source] == s.net.hosts[dest] else "cross_host")
                volumes[f"{category}_{locality}"] += mb
        return original_at(s, t, kind, a, b, c)

    def adjust(s, a, b, c):
        if s is sim:
            if not np.array_equal(s.cnt.T, initial):
                raise ValueError("Fixed layout changed before a controller tick")
            if WARMUP <= s.now < DURATION:
                queue_samples.append(sum(len(q) for row in s.queue for q in row))
            value = original_adjust(s, a, b, c)
            if not np.array_equal(s.cnt.T, initial):
                raise ValueError("Fixed layout changed during a controller tick")
            checkpoints.append(float(s.now))
            return value
        return original_adjust(s, a, b, c)

    def apply(s, layout):
        if s is sim:
            raise ValueError("Unexpected re-layout")
        return original_apply(s, layout)

    started = time.perf_counter()
    with patch.object(Sim, "_at", at), patch.object(Sim, "_ev_adjust", adjust), patch.object(Sim, "apply_placement", apply):
        result = sim.run()
    wall = time.perf_counter() - started
    sim.check_invariants()
    if not np.array_equal(sim.cnt.T, initial):
        raise ValueError("Fixed layout changed at run end")
    resources = result["resources"]
    for locality in ("same_host", "cross_host"):
        accounted = sum(volumes[f"{kind}_{locality}"] for kind in ("root_input", "dag_handoff", "relocation"))
        if not np.isclose(accounted, resources[f"{locality}_mb"], atol=1e-6, rtol=1e-8):
            raise ValueError("Transfer-accounting mismatch: " + locality)
    if not np.isclose(volumes["relocation_same_host"] + volumes["relocation_cross_host"],
                      resources["relocated_mb"], atol=1e-6, rtol=1e-8):
        raise ValueError("Relocation-accounting mismatch")
    arrival_hash = hashlib.sha256(json.dumps(sc.arrivals, separators=(",", ":")).encode()).hexdigest()
    high_set = set(high)
    if not all(event in high_set for event in low):
        raise ValueError("Low arrivals are not a subset of high arrivals")
    return {
        "seed": seed, "level": level, "mode": mode, "arrival_hash": arrival_hash,
        "high_count": len(high), "low_count": len(low), "nominal_base_rho": .5,
        "base_peak_task_cap": 300., "rho_effective": sc.meta["rho_effective"],
        "rho_peak": sc.meta["rho_peak"], "peak_tasks_per_s": sc.meta["peak_tasks_per_s"],
        "rate_series": sc.meta["rate_series"], "capacity": sc.ecc.tolist(),
        "weights": sc.fw.tolist(), "layout": initial.tolist(),
        "counts": initial.sum(0).tolist(), "trace_row": sc.meta["trace_row"],
        "trace_offset_min": sc.meta["trace_offset_min"],
        "initial_replicas": int(initial.sum()), "cold_starts_total": int(sim.cold_starts_total),
        "creations_including_initial": int(initial.sum()) + int(sim.cold_starts_total),
        "controller_ticks": len(checkpoints),
        "queue_sample_mean": float(np.mean(queue_samples)) if queue_samples else None,
        "queue_sample_max": int(max(queue_samples)) if queue_samples else None,
        "traffic": volumes, "metrics": controller_check.pick(result),
        "resources": resources, "wall_s": wall}


def run(seed):
    signal.alarm(1800)
    saved = json.loads((SAVED / f"690.ml.s{seed}.json").read_text())
    rows = []
    for level in LEVELS:
        pair = [simulate(seed, level, mode, saved) for mode in MODES]
        if pair[0]["arrival_hash"] != pair[1]["arrival_hash"]:
            raise ValueError("Arrivals differ between layouts")
        for key in ("counts", "capacity", "weights", "rate_series"):
            if pair[0][key] != pair[1][key]:
                raise ValueError("Scenario mismatch: " + key)
        rows.extend(pair)
        print(f"seed {seed}: finished {level} pair", flush=True)
    if rows[0]["layout"] != rows[2]["layout"] or rows[1]["layout"] != rows[3]["layout"]:
        raise ValueError("Layouts differ between demand levels")
    if rows[0]["counts"] != rows[2]["counts"] or rows[0]["weights"] != rows[2]["weights"]:
        raise ValueError("Capacity model differs between demand levels")
    signal.alarm(0)
    return {"seed": seed, "runs": rows}


def report():
    cells = [json.loads((OUT / f"s{seed}.json").read_text()) for seed in SEEDS]
    lines = [
        "# Fixed ML layouts under controlled demand", "",
        "Four development seeds, fixed initial layouts and fixed replica counts, HOST-1 and rounded CAP-W2. Low and high rates are 0.5 and 1.5 times each seed's original capped trace profile; the high profile may exceed 300 tasks/s. Low events are a thinned subset of high events. Within a demand level both layouts share arrivals and task-duration draws. Request IDs, and hence keyed task durations for shared arrivals, can differ across demand levels.", "",
        "| Seed | Demand | Effective mean ρ | Peak ρ | Peak tasks/s | Layout | Arrived / completed | Mean s | P50 s | P99 s | Cross-host MB | Cross-host MB / arrival | Cross-host MB / completion |",
        "|---:|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|---:|"]
    interactions = []
    for cell in cells:
        indexed = {(r["level"], r["mode"]): r for r in cell["runs"]}
        for level in LEVELS:
            for mode in MODES:
                r = indexed[level, mode]
                m, cross = r["metrics"], r["resources"]["cross_host_mb"]
                arrived, completed = m["n_arrived"], m["n_completed"]
                def fmt(key):
                    value = m[key]
                    return "n/a" if value is None or not np.isfinite(value) else f"{value:.3f}"
                lines.append(f"| {cell['seed']} | {level} | {r['rho_effective']:.3f} | {r['rho_peak']:.3f} | {r['peak_tasks_per_s']:.1f} | {mode} | {arrived} / {completed} | {fmt('avg_makespan')} | {fmt('p50_makespan')} | {fmt('p99_makespan')} | {cross:,.1f} | {cross/max(arrived,1):.4f} | {cross/max(completed,1):.4f} |")
        diffs = {}
        for level in LEVELS:
            a, b = indexed[level, "locality"], indexed[level, "f7"]
            diffs[level] = (a["resources"]["cross_host_mb"] / max(a["metrics"]["n_arrived"], 1)
                            - b["resources"]["cross_host_mb"] / max(b["metrics"]["n_arrived"], 1))
        interactions.append({"seed": cell["seed"], "low_delta_mb_per_arrival": diffs["low"],
                             "high_delta_mb_per_arrival": diffs["high"],
                             "interaction_mb_per_arrival": diffs["high"] - diffs["low"],
                             "strict_direction_reversal": diffs["low"] * diffs["high"] < 0})
    lines += ["", "Cross-host MB includes handoffs and relocations scheduled during the measurement window. The primary paired comparison uses MB per arrived request to adjust for different demand volumes. Latency quantiles and means include completed requests only; unfinished requests can bias them. MB per completion is shown for transparency.", "",
              "| Seed | Locality minus F7 at low, MB/arrival | Locality minus F7 at high, MB/arrival | High minus low difference | Strict sign reversal |",
              "|---:|---:|---:|---:|---|"]
    for x in interactions:
        lines.append(f"| {x['seed']} | {x['low_delta_mb_per_arrival']:+.4f} | {x['high_delta_mb_per_arrival']:+.4f} | {x['interaction_mb_per_arrival']:+.4f} | {'yes' if x['strict_direction_reversal'] else 'no'} |")
    lines += ["", "## Pooled descriptive means", "",
              "| Demand | Layout | Mean s | P50 s | P99 s | Cross-host MB/arrival | Completed / arrived |",
              "|---|---|---:|---:|---:|---:|---|"]
    for level in LEVELS:
        for mode in MODES:
            rows = [r for c in cells for r in c["runs"] if r["level"] == level and r["mode"] == mode]
            def avg(key):
                vals = [r["metrics"][key] for r in rows]
                return float(np.mean(vals)) if all(v is not None and np.isfinite(v) for v in vals) else float("nan")
            ratios = [r["resources"]["cross_host_mb"] / max(r["metrics"]["n_arrived"], 1) for r in rows]
            arrived = sum(r["metrics"]["n_arrived"] for r in rows)
            done = sum(r["metrics"]["n_completed"] for r in rows)
            lines.append(f"| {level} | {mode} | {avg('avg_makespan'):.3f} | {avg('p50_makespan'):.3f} | {avg('p99_makespan'):.3f} | {np.mean(ratios):.4f} | {done} / {arrived} |")
    lines += ["", "Means in the pooled table are equal-weight averages of the four per-seed statistics. The initial layouts are pre-existing idle containers; cold-start counts exclude their creation. No re-layout is allowed. HOST-1 has no network contention and modeled latency excludes controller wall time. This is an exploratory simulator intervention, with different initial conditions from the earlier dynamic experiment.", "",
              "## Resources and sampled queues", "",
              "| Seed | Demand | Layout | Same-node handoff MB | Same-host MB | Cross-host DAG handoff MB | Cross-host root-input MB | Relocation MB | Window cold starts | Total cold starts | Queue mean / max |",
              "|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for cell in cells:
        for r in cell["runs"]:
            t, m = r["traffic"], r["metrics"]
            same_node = t["root_input_same_node"] + t["dag_handoff_same_node"]
            lines.append(f"| {cell['seed']} | {r['level']} | {r['mode']} | {same_node:,.1f} | {r['resources']['same_host_mb']:,.1f} | {t['dag_handoff_cross_host']:,.1f} | {t['root_input_cross_host']:,.1f} | {r['resources']['relocated_mb']:,.1f} | {m['cold_starts']} | {r['cold_starts_total']} | {r['queue_sample_mean']:.3f} / {r['queue_sample_max']} |")
    lines += ["", "All layouts, cluster capacities, rate series, arrival hashes, fixed-layout checks and per-run counts are stored in the cell JSON files. Queue values are samples at controller ticks. Relocation MB is a subset of inter-node state volume. No model training or formal evaluation was performed."]
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    (OUT / "summary.json").write_text(json.dumps(interactions, indent=2))
    print("\n".join(lines[:12]), flush=True)
    print("INTERACTIONS", json.dumps(interactions), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.report:
        report()
        return
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run, seed): seed for seed in SEEDS if not (OUT / f"s{seed}.json").exists()}
        for future in as_completed(jobs):
            seed = jobs[future]
            temp = OUT / f"s{seed}.part"
            temp.write_text(json.dumps(future.result(), allow_nan=False))
            temp.replace(OUT / f"s{seed}.json")
            print(f"finished seed {seed}", flush=True)
    report()


if __name__ == "__main__":
    main()
