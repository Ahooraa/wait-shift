"""Collect causal-input placement banks and matched full-run simulator outcomes."""
import argparse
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
from dfps import traces
from dfps.sim import Sim, BUSY, COLD
from dfps.nsga2 import PlacementProblem
from testbed import controller_check, sebs_scenario
from testbed.diag.hsp_record import snapshot, validate_actions
from testbed.diag.host1_joint_retention import check_layout, solve_layout
from testbed.diag.host1_replica_destinations import PROFILE

APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
SEEDS = (421, 422, 423, 424, 425, 426)
LEVELS = {"low": .5, "medium": 1., "high": 1.5}
OUT = ROOT / "results/host-network/outcome-labels"
INPUT_FIELDS = frozenset(("time", "node_to_machine", "network", "workflows", "functions",
                          "capacity", "current_layout", "queues", "containers",
                          "target_counts", "target_layout", "arrival_history_4s"))
DURATION = {"680.excamera": 1080.}
WARMUP = {"680.excamera": 180.}


class BankCaptured(Exception):
    pass


def make_scenario(app, seed, level, *, trace_window=None):
    duration = DURATION.get(app, 960.)
    sc, sampler = sebs_scenario.build(
        seed, apps=[app], rho=.5, ne=10, duration_s=duration,
        arrivals="azure", weights="memory", peak_tasks_cap=300.,
        network_model="HOST-1", network_profile=PROFILE, trace_window=trace_window)
    multiplier = LEVELS[level]
    rate = np.asarray(sc.meta["rate_series"], dtype=float) * multiplier
    # Deliberately use an independent stream per demand level.
    stream = seed + 84000 + list(LEVELS).index(level) * 10000
    sc.arrivals = traces.thin_arrivals(rate[None, :], 60., duration, 10,
                                        np.random.default_rng(stream))
    sc.meta["rate_series"] = rate.tolist()
    sc.meta["rho_effective"] *= multiplier
    sc.meta["rho_peak"] *= multiplier
    sc.meta["peak_tasks_per_s"] *= multiplier
    sc.meta["n_arrivals"] = len(sc.arrivals)
    initial = PlacementProblem(sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]),
                               fw=sc.fw).random(np.random.default_rng(seed))
    return sc, sampler, initial


def observed_state(sim, current, target, wf_rate, fn_rate):
    row = snapshot(sim, current, target, wf_rate, fn_rate)
    # The sampled busy_until/warm_at is a future simulator outcome. Supply
    # static nominal duration estimates, independent of the hidden draw.
    for tokens in row["containers"]:
        for token in tokens:
            function, state = int(token[0]), int(token[1])
            token[2] = (float(sim.sc.functions[function].exec_time) if state == BUSY
                        else float(sim.sc.functions[function].cold_start) if state == COLD
                        else 0.)
    past = sim.adjuster.past_arrivals(sim)
    history = np.zeros((3, sim.N), dtype=int)
    for t, _, origin in past:
        if not t < sim.now:
            raise ValueError("Non-past arrival in observation")
        bin_index = min(2, max(0, int((sim.now - 1e-12 - t) // 4.)))
        history[2 - bin_index, origin] += 1
    row["arrival_history_4s"] = history.tolist()
    if frozenset(row) != INPUT_FIELDS:
        raise ValueError("Unexpected input schema")
    if not np.array_equal(np.asarray(row["node_to_machine"]), sim.net.hosts):
        raise ValueError("Host mapping differs from network")
    return row


def candidate_coefficients(sim, target, rates):
    traffic = np.zeros_like(target, dtype=float)
    fractions = target / target.sum(0)[None, :]
    counts = target.sum(0)
    for wf, rate in zip(sim.sc.workflows, rates):
        for (u, v), mb in wf.ss.items():
            producer, consumer = wf.ft[u], wf.ft[v]
            traffic[:, producer] += rate * mb * (sim.net.h @ fractions[:, consumer]) / (counts[producer] * sim.net.bw)
            traffic[:, consumer] += rate * mb * (sim.net.h.T @ fractions[:, producer]) / (counts[consumer] * sim.net.bw)
    queued = np.array([[len(q) for q in row] for row in sim.queue])
    busy = np.array([[sum(ins.state == BUSY for ins in instances) for instances in row] for row in sim.inst])
    nominal_work = (queued + busy) * sim.exec_time[None, :]
    return traffic, -nominal_work / (target + 1.) ** 2


def init_sim(app, seed, level, *, trace_window=None):
    sc, sampler, initial = make_scenario(app, seed, level, trace_window=trace_window)
    build, _, _ = controller_check.systems("frozen7")
    sim, adj = build(sc, initial, seed, warmup=WARMUP.get(app, 60.),
                     duration=DURATION.get(app, 960.), exec_sampler=sampler)
    sim.track_res = True
    return sim, adj


def digest_arrivals(sim):
    return hashlib.sha256(json.dumps(sim.sc.arrivals, separators=(",", ":")).encode()).hexdigest()


def collect_bank(app, seed, level, decision_number=1):
    sim, adj = init_sim(app, seed, level)
    captured = {}
    seen = 0

    def record(s, current, target, wf_rate, fn_rate, actions):
        nonlocal seen
        seen += 1
        if seen != decision_number:
            return
        validate_actions(current, target, actions, s.sc.fw, s.sc.ecc)
        observation = observed_state(s, current, target, wf_rate, fn_rate)
        traffic, pressure = candidate_coefficients(s, target, wf_rate)
        objectives = {
            "locality": traffic,
            "pressure": pressure,
            "balanced": traffic / max(np.abs(traffic).max(), 1e-9) +
                        pressure / max(np.abs(pressure).max(), 1e-9),
        }
        layouts = [target.copy()]
        candidates = [{"id": 0, "sources": ["f7"], "layout": target.tolist()}]
        solver = []
        for name, objective in objectives.items():
            layout, info = solve_layout(current, target, s.sc.fw, s.sc.ecc, objective)
            check_layout(layout, target, current, s.sc.fw, s.sc.ecc)
            solver.append({"source": name, **info})
            same = next((i for i, x in enumerate(layouts) if np.array_equal(x, layout)), None)
            if same is None:
                same = len(layouts)
                layouts.append(layout)
                candidates.append({"id": same, "sources": [], "layout": layout.tolist()})
            candidates[same]["sources"].append(name)
        captured.update(observation=observation, candidates=candidates, solver=solver,
                        decision_hash=s._hash.hexdigest(), current=current.tolist(),
                        target=target.tolist())
        raise BankCaptured

    adj.placement_recorder = record
    try:
        sim.run()
    except BankCaptured:
        pass
    if not captured:
        raise ValueError("No placement decision")
    captured["arrival_hash"] = digest_arrivals(sim)
    captured["decision_number"] = decision_number
    captured["provenance"] = {
        "app": app, "seed": seed, "demand": level,
        "split": "validation" if seed >= 424 else "train",
        "trace_row": sim.sc.meta["trace_row"],
        "trace_offset_min": sim.sc.meta["trace_offset_min"],
        "trace_span": sim.sc.meta["trace_span"],
        "rho_effective": sim.sc.meta["rho_effective"],
        "rho_peak": sim.sc.meta["rho_peak"],
        "peak_tasks_per_s": sim.sc.meta["peak_tasks_per_s"],
        "weights": sim.sc.fw.tolist(),
    }
    return captured


def simulate_candidate(app, seed, level, bank, candidate, *, layout_validator=None):
    sim, adj = init_sim(app, seed, level)
    if layout_validator is None:
        layout_validator = check_layout
    seen = 0
    same_node = 0.
    original_at = Sim._at

    def record(s, current, target, wf_rate, fn_rate, actions):
        nonlocal seen
        seen += 1
        if seen != bank.get("decision_number", 1):
            return
        if s._hash.hexdigest() != bank["decision_hash"]:
            raise ValueError("Pre-decision event hash differs")
        if not np.array_equal(current, bank["current"]) or not np.array_equal(target, bank["target"]):
            raise ValueError("Pre-decision layout differs")
        if observed_state(s, current, target, wf_rate, fn_rate) != bank["observation"]:
            raise ValueError("Pre-decision observation differs")

    def place(s, target):
        if seen != bank.get("decision_number", 1):
            return target
        layout = np.asarray(candidate["layout"], dtype=int)
        layout_validator(layout, target, s.cnt.T, s.sc.fw, s.sc.ecc)
        return layout

    def at(s, t, kind, a=None, b=None, c=None):
        nonlocal same_node
        if s is sim and s.in_window(s.now) and kind == "state":
            entries = s.__dict__.get("_xl", [])
            if entries and entries[-1][0] == entries[-1][1]:
                same_node += entries[-1][2]
        return original_at(s, t, kind, a, b, c)

    adj.placement_recorder, adj.placement_policy = record, place
    started = time.perf_counter()
    with patch.object(Sim, "_at", at):
        result = sim.run()
    sim.check_invariants()
    if seen < 1 or digest_arrivals(sim) != bank["arrival_hash"]:
        raise ValueError("Missing decision or arrival mismatch")
    keys = ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
            "avg_makespan_censored", "p50_makespan", "p99_makespan",
            "cold_starts", "n_moved", "event_hash", "adjust_ms_p95")
    metrics = {key: result.get(key) for key in keys}
    for key, value in metrics.items():
        if isinstance(value, float) and not math.isfinite(value):
            metrics[key] = None
    complete = (metrics["n_arrived"] > 0 and metrics["n_unfinished"] == 0
                and metrics["n_arrived"] == metrics["n_completed"]
                and metrics["avg_makespan"] is not None and metrics["p99_makespan"] is not None)
    return {
        "candidate_id": candidate["id"], "metrics": metrics,
        # Preserve request-level arrival-to-completion observations so
        # preregistered pooled P99s can be computed without approximating from
        # per-run quantiles. This is diagnostic output only; it does not alter
        # simulation decisions or event ordering.
        "request_makespans_s": [float(x) for x in sim.makespans],
        "resources": result["resources"], "same_node_handoff_mb": same_node,
        "cold_starts_total": int(sim.cold_starts_total),
        "creations_including_initial": int(np.asarray(bank["current"]).sum()) + int(sim.cold_starts_total),
        "relayout_history": [{"time": float(r["t"]), "switched": bool(r.get("switched")),
                              "n_wanted": int(r.get("n_wanted", 0)), "n_applied": int(r.get("n_applied", 0))}
                             for r in adj.log],
        "eligible_for_training": bool(complete), "wall_s": time.perf_counter() - started,
    }


def cell(app, seed, level, output):
    signal.alarm(2700)
    output.mkdir(parents=True, exist_ok=True)
    stem = f"{app}.s{seed}.{level}"
    final, pending = output / (stem + ".json"), output / (stem + ".part.json")
    if final.exists():
        return json.loads(final.read_text())
    if pending.exists():
        data = json.loads(pending.read_text())
        if (data["provenance"]["app"], data["provenance"]["seed"],
                data["provenance"]["demand"]) != (app, seed, level):
            raise ValueError("Existing partial file belongs to a different condition")
    else:
        bank = collect_bank(app, seed, level)
        data = {"schema": 1, **bank, "outcomes": []}
        pending.write_text(json.dumps(data, allow_nan=False))
    for candidate in data["candidates"]:
        if any(x["candidate_id"] == candidate["id"] for x in data["outcomes"]):
            continue
        result = simulate_candidate(app, seed, level, data, candidate)
        data["outcomes"].append(result)
        temp = output / (stem + ".tmp.json")
        temp.write_text(json.dumps(data, allow_nan=False))
        temp.replace(pending)
        print(f"{stem} candidate {candidate['id']} completed={result['metrics']['n_completed']}/{result['metrics']['n_arrived']}", flush=True)
    pending.replace(final)
    signal.alarm(0)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", required=True, choices=APPS)
    parser.add_argument("--seed", required=True, type=int, choices=SEEDS)
    parser.add_argument("--level", required=True, choices=LEVELS)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    result = cell(args.app, args.seed, args.level, args.out)
    print(f"finished {args.app} seed {args.seed} {args.level}: {len(result['outcomes'])} outcomes", flush=True)


if __name__ == "__main__":
    main()
