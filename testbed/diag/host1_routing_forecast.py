"""Score frozen ML joint-retention layouts with F7-routing simulator forecasts."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
from pathlib import Path
import signal
import sys
import time
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps import o3s
from dfps.sim import Sim
from dfps.root_routing import queue_aware_roots
from testbed.diag.host1_joint_retention import check_layout
from testbed.diag.host1_replica_destinations import PROFILE, SEEDS
from testbed.sim_sweep import one

SAVED = ROOT / "results/host-network/joint-retention"
OUT = ROOT / "results/host-network/routing-forecast"
MODES = ("f7", "locality", "pressure", "balanced")
HORIZON = 60.


def run(seed):
    signal.alarm(1800)
    saved = json.loads((SAVED / f"690.ml.s{seed}.json").read_text())
    bank = []
    seen = 0
    simbox = []

    def recorder(sim, current, target, rates, fn_rates, actions):
        nonlocal seen
        seen += 1
        if seen != 1:
            return
        simbox.append(sim)
        if sim.dispatcher is not queue_aware_roots or not sim.late_bind:
            raise ValueError("F7 routing mismatch")
        first = saved["arms"]["f7"]["decisions"][0]
        if sim.now != first["time"] or not np.array_equal(current, first["current"]) or not np.array_equal(target, first["target"]):
            raise ValueError("Saved shared state mismatch")
        layouts = [np.asarray(saved["arms"][mode]["decisions"][0]["selected"]) for mode in MODES]
        for layout in layouts:
            check_layout(layout, target, current, sim.sc.fw, sim.sc.ecc)
        before = (sim._hash.hexdigest(), sim.now, sim.active, len(sim.events),
                  sim.cnt.tobytes(), sim.exec_sampler, sim.adjuster)
        period = min(sim.now, sim.adjuster.horizon)
        past = sim.adjuster.past_arrivals(sim)
        forecast = [(t + repeat * period, wid, origin)
                    for repeat in range(1, math.ceil(HORIZON / period) + 1)
                    for t, wid, origin in past
                    if sim.now <= t + repeat * period < sim.now + HORIZON]
        if any(t < sim.now for t, _, _ in forecast):
            raise ValueError("Forecast arrival before decision")
        original_score = o3s._score_clone
        original_track = Sim._track_transfer

        for source in ("past_only", "actual_arrivals_hindsight"):
            rows = []
            state = {"clone": None, "same_node": 0.}

            def track(clone, kind, a):
                if clone is state["clone"] and kind == "state":
                    entries = clone.__dict__.get("_xl", [])
                    if entries and entries[-1][0] == entries[-1][1]:
                        state["same_node"] += entries[-1][2]
                return original_track(clone, kind, a)

            def measured_score(clone, layout, horizon, *args, **kwargs):
                state.update(clone=clone, same_node=0.)
                clone.warmup = clone.now
                counters = ("_tr_cross_host_mb", "_tr_same_host_mb", "_tr_reloc_mb", "_tr_state_mb")
                initial = {key: float(getattr(clone, key, 0.)) for key in counters}
                started = time.perf_counter()
                area = original_score(clone, layout, horizon, *args, **kwargs)
                elapsed = time.perf_counter() - started
                volumes = {key: float(getattr(clone, key, 0.)) - initial[key] for key in counters}
                if not np.isclose(volumes["_tr_state_mb"], volumes["_tr_cross_host_mb"] + volumes["_tr_same_host_mb"], atol=1e-6, rtol=1e-8):
                    raise ValueError("Forecast volume accounting mismatch")
                ms = np.asarray(clone.makespans)
                rows.append({
                    "request_seconds": float(area), "cross_host_mb": volumes["_tr_cross_host_mb"],
                    "same_host_mb": volumes["_tr_same_host_mb"], "relocation_mb": volumes["_tr_reloc_mb"],
                    "same_node_handoff_mb": state["same_node"], "completed": len(ms),
                    "arrived": int(clone.n_arrived), "active_at_end": int(clone.active),
                    "mean": float(ms.mean()) if len(ms) else None,
                    "p50": float(np.percentile(ms, 50)) if len(ms) else None,
                    "p99": float(np.percentile(ms, 99)) if len(ms) else None, "wall_s": elapsed})
                return area

            with patch.object(o3s, "_score_clone", measured_score), patch.object(Sim, "_track_transfer", track):
                scores = o3s.clone_scores(sim, layouts, HORIZON, fc=forecast if source == "past_only" else None)
            if len(scores) != 4 or len(rows) != 4 or not np.isfinite(scores).all():
                raise ValueError("Incomplete forecast bank")
            for mode, row in zip(MODES, rows):
                bank.append(dict(source=source, mode=mode, **row))
            print(f"seed {seed}: scored {source}", flush=True)
        after = (sim._hash.hexdigest(), sim.now, sim.active, len(sim.events),
                 sim.cnt.tobytes(), sim.exec_sampler, sim.adjuster)
        if before != after:
            raise ValueError("Forecast modified reference state")

    result = one(("frozen7", "690.ml", seed, 10, "memory", None, 300., None, 1., "HOST-1", PROFILE),
                 placement_recorder=recorder)
    reference = saved["arms"]["f7"]
    for key in ("event_hash", "avg_makespan", "p99_makespan", "resources", "n_completed"):
        if result[key] != reference[key]:
            raise ValueError("Reference replay mismatch: " + key)
    arrival_hash = hashlib.sha256(json.dumps(simbox[0].sc.arrivals).encode()).hexdigest()
    if arrival_hash != reference["arrival_hash"]:
        raise ValueError("Arrival mismatch")
    signal.alarm(0)
    return {"seed": seed, "horizon": HORIZON, "decision_time": 12.,
            "forecasts": bank, "reference_hash": result["event_hash"],
            "actual_full_runs": {mode: {key: saved["arms"][mode][key] for key in
                ("avg_makespan", "p50_makespan", "p99_makespan", "resources", "n_arrived", "n_completed")}
                for mode in MODES}}


def report():
    cells = [json.loads((OUT / f"s{seed}.json").read_text()) for seed in SEEDS]
    lines = ["# Routing-aware forecasts on frozen ML joint placements", "",
             "Development seeds 412–415, first re-layout at 12 s, 60-second horizon. Forecasts use F7 routing and late binding; future mover and re-layout events are skipped. Past-only input repeats the preceding 12 seconds. Actual-arrival scoring is a hindsight diagnostic. Changes below are relative to the F7 layout within the same bank.", "",
             "| Seed | Layout | Forecast cross-host change | Hindsight cross-host change | Full-run cross-host change | Full-run mean change | Full-run P99 change |",
             "|---:|---|---:|---:|---:|---:|---:|"]
    counts = {source: {scope: dict(tp=0, tn=0, fp=0, fn=0, ties=0) for scope in ("locality", "all")}
              for source in ("past_only", "actual_arrivals_hindsight")}
    def relative(a, b):
        return a / b - 1 if b else (0. if not a else float("inf"))
    def sign(x):
        return 0 if abs(x) < .001 else (1 if x > 0 else -1)
    for cell in cells:
        full = cell["actual_full_runs"]
        indexed = {(r["source"], r["mode"]): r for r in cell["forecasts"]}
        for mode in MODES[1:]:
            actual = relative(full[mode]["resources"]["cross_host_mb"], full["f7"]["resources"]["cross_host_mb"])
            predictions = {}
            for source in counts:
                prediction = relative(indexed[source, mode]["cross_host_mb"], indexed[source, "f7"]["cross_host_mb"])
                predictions[source] = prediction
                for scope in ("all",) + (("locality",) if mode == "locality" else ()):
                    stats = counts[source][scope]
                    if sign(prediction) == 0 or sign(actual) == 0:
                        stats["ties"] += 1
                    elif prediction < 0 and actual < 0:
                        stats["tp"] += 1
                    elif prediction > 0 and actual > 0:
                        stats["tn"] += 1
                    elif prediction < 0:
                        stats["fp"] += 1
                    else:
                        stats["fn"] += 1
            mean = relative(full[mode]["avg_makespan"], full["f7"]["avg_makespan"])
            p99 = relative(full[mode]["p99_makespan"], full["f7"]["p99_makespan"])
            lines.append(f"| {cell['seed']} | {mode} | {predictions['past_only']:+.1%} | {predictions['actual_arrivals_hindsight']:+.1%} | {actual:+.1%} | {mean:+.1%} | {p99:+.1%} |")
    lines += ["", "True positive means a predicted traffic reduction that reduced measured full-run traffic. False positive means a predicted reduction that increased measured traffic. These are traffic-direction classifications, not latency safety guarantees.", "",
              "| Input | Comparisons | True positives | True negatives | False positives | False negatives | Ties |",
              "|---|---|---:|---:|---:|---:|---:|"]
    for source, scopes in counts.items():
        for scope, stats in scopes.items():
            lines.append(f"| {source} | {scope} | {stats['tp']} | {stats['tn']} | {stats['fp']} | {stats['fn']} | {stats['ties']} |")
    lines += ["", "## Forecast ranking, latency and completion", "",
              "| Seed | Input | Lowest cross-host forecast | Request-seconds | Completed / arrived | Mean s | P99 s |",
              "|---:|---|---|---:|---|---:|---:|"]
    for cell in cells:
        for source in counts:
            rows = [r for r in cell["forecasts"] if r["source"] == source]
            winner = min(rows, key=lambda r: (r["cross_host_mb"], MODES.index(r["mode"])))
            lines.append(f"| {cell['seed']} | {source} | {winner['mode']} | {winner['request_seconds']:.2f} | {winner['completed']} / {winner['arrived']} | {winner['mean']:.3f} | {winner['p99']:.3f} |")
    lines += ["", "Forecast latency covers only forecast-window arrivals completed before the horizon, so the quantiles can be censored. Request-seconds includes all active work. Traffic measures 12–72 s, whereas measured full-run traffic covers 60–960 s, with later F7 decisions enabled. Actual-arrival scoring therefore still differs from the full run in horizon and future control behavior.", "",
              "All four baseline replays exactly reproduce saved event hashes, completion, latency and resource counters. All 32 forecasts finish, and scoring preserves the checked source-state fields. Layouts and change budgets are validated. These are four previously examined development cases, with no training or formal evaluation."]
    (OUT / "report.md").write_text("\n".join(lines) + "\n")
    (OUT / "summary.json").write_text(json.dumps(counts, indent=2))
    print("\n".join(lines[:25]), flush=True)
    print(json.dumps(counts), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.report:
        report()
        return
    with ProcessPoolExecutor(max_workers=4) as pool:
        jobs = {pool.submit(run, seed): seed for seed in SEEDS if not (OUT / f"s{seed}.json").exists()}
        for future in as_completed(jobs):
            seed = jobs[future]
            data = future.result()
            temp = OUT / f"s{seed}.part"
            temp.write_text(json.dumps(data))
            temp.replace(OUT / f"s{seed}.json")
            print(f"finished seed {seed}", flush=True)
    report()


if __name__ == "__main__":
    main()
