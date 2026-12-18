"""Test count-preserving Video placement using decode/analyse pressure and HOST-1 locality."""
import argparse
import hashlib
import json
import signal
import sys
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim, BUSY
from testbed.diag.host1_outcome_labels import init_sim, digest_arrivals

PROFILE = "testbed/network_profiles/host1-lan-120.json"
SAVED = ROOT / "results/host-network/video-decode-sensitivity/runs"
OUT = ROOT / "results/host-network/video-joint-pressure"
SEEDS = (421, 422, 423)
ARMS = ("f7", "queue", "locality", "joint")
MAX_EXCHANGES = 3
PRESSURE_FUNCTIONS = ("analyse", "decode")


def make_objective(sim, layout, rates):
    """Build a cheap state-specific proxy from queues and past-only transfer demand."""
    layout = np.asarray(layout, dtype=int)
    names = sim.sc.meta["function_names"]
    fids = {name.rsplit("/", 1)[-1]: i for i, name in enumerate(names)}
    queue_work = np.zeros_like(layout, dtype=float)
    for f_name in PRESSURE_FUNCTIONS:
        f = fids[f_name]
        for k in range(sim.N):
            queued = len(sim.queue[k][f])
            busy = sum(ins.state == BUSY for ins in sim.inst[k][f])
            # Nominal work avoids using hidden realized remaining service time.
            queue_work[k, f] = (queued + busy) * float(sim.exec_time[f])
    edges = []
    for wf, rate in zip(sim.sc.workflows, rates, strict=True):
        for (u, v), size in wf.ss.items():
            fu, fv = int(wf.ft[u]), int(wf.ft[v])
            edges.append((fu, fv, float(rate), float(size), sim.net.stt_matrix(float(size))))

    def evaluate(candidate):
        pressure = 0.0
        for f_name in PRESSURE_FUNCTIONS:
            f = fids[f_name]
            pressure += float(np.sum(queue_work[:, f] / np.maximum(candidate[:, f], 1)))
        traffic_s = same_node = same_host = cross_host = 0.0
        host_equal = sim.net.hosts[:, None] == sim.net.hosts[None, :]
        for fu, fv, rate, size, stt in edges:
            cu, cv = int(candidate[:, fu].sum()), int(candidate[:, fv].sum())
            if not cu or not cv:
                continue
            pu, pv = candidate[:, fu] / cu, candidate[:, fv] / cv
            joint = pu[:, None] * pv[None, :]
            traffic_s += rate * float(np.sum(joint * stt))
            same_node += rate * size * float(np.trace(joint))
            same_host += rate * size * (float(np.sum(joint * host_equal)) - float(np.trace(joint)))
            cross_host += rate * size * float(np.sum(joint * ~host_equal))
        return {"queue_work_s": pressure, "expected_transfer_s_per_s": traffic_s,
                "expected_same_node_mb_per_s": same_node,
                "expected_same_host_mb_per_s": same_host,
                "expected_cross_host_mb_per_s": cross_host}
    return evaluate


def feasible_swap(sim, layout, a, f, b, g):
    if a == b or f == g or layout[a, f] <= 0 or layout[b, g] <= 0:
        return None
    candidate = layout.copy()
    candidate[a, f] -= 1
    candidate[b, g] -= 1
    candidate[a, g] += 1
    candidate[b, f] += 1
    if (candidate @ sim.sc.fw > sim.sc.ecc + 1e-9).any():
        return None
    return candidate


def improve(sim, target, rates, mode):
    """Apply at most three strictly improving one-for-one exchanges."""
    layout = np.asarray(target, dtype=int).copy()
    counts = layout.sum(axis=0).copy()
    parts = make_objective(sim, layout, rates)
    base = parts(layout)
    q0 = max(base["queue_work_s"], 1e-12)
    l0 = max(base["expected_transfer_s_per_s"], 1e-12)
    pressure_ids = {sim.sc.meta["function_names"].index(f"650.vid/{name}")
                    for name in PRESSURE_FUNCTIONS}

    def value(x):
        p = parts(x)
        if mode == "queue":
            return p["queue_work_s"] / q0
        if mode == "locality":
            return p["expected_transfer_s_per_s"] / l0
        return .5 * p["queue_work_s"] / q0 + .5 * p["expected_transfer_s_per_s"] / l0

    initial_value = value(layout)
    history = []
    for _ in range(MAX_EXCHANGES):
        best_value = value(layout)
        best = None
        best_move = None
        for a in range(sim.N):
            for b in range(sim.N):
                if a == b:
                    continue
                for f in range(sim.F):
                    if layout[a, f] <= 0:
                        continue
                    for g in range(sim.F):
                        if f == g or layout[b, g] <= 0:
                            continue
                        if f not in pressure_ids and g not in pressure_ids:
                            continue
                        candidate = feasible_swap(sim, layout, a, f, b, g)
                        if candidate is None:
                            continue
                        candidate_value = value(candidate)
                        move = (a, f, b, g)
                        if (candidate_value < best_value - 1e-12 or
                            (abs(candidate_value - best_value) <= 1e-12 and best_move is not None and move < best_move)):
                            best_value, best, best_move = candidate_value, candidate, move
        if best is None or best_value >= value(layout) - 1e-12:
            break
        layout = best
        history.append({"source_node": best_move[0], "source_function": best_move[1],
                        "destination_node": best_move[2], "destination_function": best_move[3],
                        "objective_after": float(best_value)})
    if not np.array_equal(layout.sum(axis=0), counts):
        raise ValueError("function replica counts changed")
    if (layout @ sim.sc.fw > sim.sc.ecc + 1e-9).any():
        raise ValueError("weighted node capacity exceeded")
    return layout, {"mode": mode, "count_vector": counts.tolist(),
                    "exchanges": history, "before": base,
                    "after": parts(layout),
                    "normalized_objective_before": float(initial_value),
                    "normalized_objective_after": float(value(layout))}


def run(seed, arm):
    signal.alarm(1800)
    prior = json.loads((SAVED / f"s{seed}.f7.json").read_text())
    policy = {"sim": None, "decisions": [], "waits": {}, "apps": []}
    original_apply, original_start = Sim.apply_placement, Sim._start

    def place(sim, target):
        policy["sim"] = sim
        proposed = np.asarray(target, dtype=int)
        if not sim.in_window(sim.now) or arm == "f7":
            chosen = proposed
        else:
            chosen, record = improve(sim, proposed, sim.adjuster.forecast(sim)[1], arm)
            record.update(time=float(sim.now), target=proposed.tolist(), chosen=chosen.tolist(),
                          current=sim.cnt.T.tolist())
            policy["decisions"].append(record)
        return chosen

    def apply(sim, layout):
        x = np.asarray(layout, dtype=int)
        policy["apps"].append({"time": float(sim.now), "counts": x.sum(axis=0).tolist(),
                               "n_added": int(np.maximum(x - sim.cnt.T, 0).sum()),
                               "n_removed": int(np.maximum(sim.cnt.T - x, 0).sum())})
        return original_apply(sim, layout)

    def start(sim, instance, task_run):
        if sim.in_window(task_run.req.t_arr) and task_run.t_first is not None:
            key = f"{task_run.req.id}:{task_run.task}"
            policy["waits"][key] = {"function": int(task_run.f), "task": int(task_run.task),
                                    "wait_s": float(sim.now - task_run.t_first)}
        return original_start(sim, instance, task_run)

    sim, adjuster = init_sim("650.vid", seed, "high")
    sim.track_res = True
    adjuster.placement_policy = place
    same_node = 0.0
    original_at = Sim._at

    def at(s, t, kind, a=None, b=None, c=None):
        nonlocal same_node
        if s is sim and s.in_window(s.now) and kind == "state":
            transfers = s.__dict__.get("_xl", [])
            if transfers and transfers[-1][0] == transfers[-1][1]:
                same_node += float(transfers[-1][2])
        return original_at(s, t, kind, a, b, c)

    with patch.object(Sim, "apply_placement", apply), patch.object(Sim, "_start", start), patch.object(Sim, "_at", at):
        result = sim.run()
    policy["sim"] = sim
    sim.check_invariants()
    if result["n_completed"] != result["n_arrived"] or result["n_unfinished"]:
        raise ValueError("incomplete run")
    arrival_hash = digest_arrivals(sim)
    if arrival_hash != prior["arrival_hash"]:
        raise ValueError("arrival hash differs from saved F7 trace")
    if arm == "f7":
        for key in ("event_hash", "avg_makespan", "p50_makespan", "p99_makespan", "n_completed"):
            if result[key] != prior["result"]["metrics"][key]:
                raise ValueError("saved F7 replay mismatch: " + key)
    # Check every selected layout against its own F7 count proposal.
    for row in policy["decisions"]:
        if not np.array_equal(np.asarray(row["chosen"]).sum(axis=0),
                              np.asarray(row["target"]).sum(axis=0)):
            raise ValueError("per-function target counts changed")
    waits_by_function = {}
    for record in policy["waits"].values():
        name = sim.sc.meta["function_names"][record["function"]].rsplit("/", 1)[-1]
        waits_by_function.setdefault(name, []).append(record["wait_s"])
    summary_waits = {name: {"mean_s": float(np.mean(values)),
                            "p99_s": float(np.percentile(values, 99)), "n": len(values)}
                     for name, values in waits_by_function.items()}
    compact = {key: result.get(key) for key in ("n_arrived", "n_completed", "n_unfinished", "avg_makespan",
               "p50_makespan", "p99_makespan", "event_hash", "cold_starts", "n_moved")}
    compact.update(capacity_model=sim.sc.meta["capacity_model"], rho_effective=sim.sc.meta["rho_effective"],
                   same_node_handoff_mb=same_node, resources=result.get("resources"))
    return {"seed": seed, "arm": arm, "arrival_hash": arrival_hash, "metrics": compact,
            "waits_by_function": summary_waits, "decisions": policy["decisions"],
            "applications": policy["apps"], "decision_count": len(policy["decisions"]),
            "relayout_history": [{"time": float(row["t"]), "switched": bool(row.get("switched")),
                                  "n_applied": int(row.get("n_applied", 0))} for row in adjuster.log]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, choices=SEEDS, required=True)
    parser.add_argument("--arm", choices=ARMS, required=True)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"s{args.seed}.{args.arm}.json"
    if dest.exists():
        raise SystemExit(f"refusing to overwrite {dest}")
    record = run(args.seed, args.arm)
    temp = dest.with_suffix(".part")
    temp.write_text(json.dumps(record, indent=2, allow_nan=False))
    temp.replace(dest)
    print(json.dumps({"saved": str(dest), "arm": args.arm, "seed": args.seed,
                      "metrics": record["metrics"], "decisions": record["decision_count"]}), flush=True)


if __name__ == "__main__":
    main()
