"""Controlled first-relayout destinations for required F7 replicas."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import signal
from pathlib import Path
import sys
import time
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.sim import Sim
from testbed.diag.hsp_record import validate_actions
from testbed.sim_sweep import one

OUT = ROOT / "results/host-network/replica-destinations"
APPS = ("650.vid", "690.ml")
SEEDS = (412, 413, 414, 415)
PROFILE = "testbed/network_profiles/host1-lan-120.json"


def check_layout(layout, target, current, weights, capacity):
    retained = np.minimum(current, target)
    if (layout < 0).any() or not np.array_equal(layout.sum(0), target.sum(0)):
        raise ValueError("Replica counts changed")
    if not np.array_equal(np.minimum(layout, current), retained):
        raise ValueError("Retained replicas or removals changed")
    if (layout @ weights > capacity + 1e-9).any():
        raise ValueError("Capacity exceeded")


def alternative(sim, current, target, rates, mode):
    """Optimize destinations using observed state and nominal graph costs."""
    retained = np.minimum(current, target)
    weights, capacity = sim.sc.fw, sim.sc.ecc
    queue_counts = np.array([[len(q) for q in row] for row in sim.queue])
    backlog = np.sum(queue_counts * sim.exec_time[None, :], axis=1)
    for row in sim.inst:
        for instances in row:
            for ins in instances:
                if ins.run is not None:
                    backlog[ins.node] += max(0., ins.busy_until - sim.now)
    edges = []
    for wf, rate in zip(sim.sc.workflows, rates):
        for (u, v), mb in wf.ss.items():
            edges.append((wf.ft[u], wf.ft[v], float(rate) * mb))
    def components(layout):
        fractions = layout / np.maximum(layout.sum(0), 1)[None, :]
        traffic = sum(rate_mb * float(fractions[:, a] @ sim.net.h @ fractions[:, b])
                      / sim.net.bw for a, b, rate_mb in edges)
        pressure = float(np.sum(backlog / np.maximum(layout.sum(1), 1)))
        return traffic, pressure
    initial = components(target)
    def score(layout):
        traffic, pressure = components(layout)
        if mode == "locality":
            return traffic
        if mode == "pressure":
            return pressure
        return traffic / max(initial[0], 1e-9) + pressure / max(initial[1], 1e-9)
    layout = target.copy()
    changes = 0
    for _ in range(8):
        best, best_score = layout, score(layout)
        added = np.argwhere(layout > retained)
        # Only destinations where F7 did not remove this function can receive it.
        for source, f in added:
            for dest in range(sim.N):
                if dest == source or current[dest, f] > target[dest, f]:
                    continue
                candidate = layout.copy()
                candidate[source, f] -= 1
                candidate[dest, f] += 1
                if (candidate @ weights > capacity + 1e-9).any():
                    continue
                value = score(candidate)
                if value < best_score - 1e-10:
                    best, best_score = candidate, value
            for dest, g in added:
                if source >= dest or f == g:
                    continue
                if current[dest, f] > target[dest, f] or current[source, g] > target[source, g]:
                    continue
                candidate = layout.copy()
                candidate[source, f] -= 1
                candidate[dest, f] += 1
                candidate[dest, g] -= 1
                candidate[source, g] += 1
                if (candidate @ weights > capacity + 1e-9).any():
                    continue
                value = score(candidate)
                if value < best_score - 1e-10:
                    best, best_score = candidate, value
        if best is layout:
            break
        layout = best
        changes += 1
    check_layout(layout, target, current, weights, capacity)
    return layout, changes, initial, components(layout)


def run(app, seed):
    signal.alarm(1800)
    outputs = {}
    reference_first = None
    for mode in ("f7", "locality", "pressure", "balanced"):
        records, applied, simbox = [], [], []
        cross_by_function = None
        same_node_mb = 0.
        original_at, original_apply = Sim._at, Sim.apply_placement

        def recorder(sim, current, target, wf_rates, fn_rates, actions):
            nonlocal cross_by_function
            if not simbox:
                simbox.append(sim)
                cross_by_function = np.zeros(sim.F)
            validate_actions(current, target, actions, sim.sc.fw, sim.sc.ecc)
            records.append({"time": float(sim.now), "current": current.copy(),
                            "target": target.copy(), "rates": list(wf_rates)})

        def place(sim, target):
            nonlocal reference_first
            start = time.perf_counter()
            selected = target
            row = records[-1]
            row["changes"] = 0
            if len(records) == 1:
                fingerprint = hashlib.sha256(row["current"].tobytes() + target.tobytes()).hexdigest()
                if mode == "f7":
                    reference_first = fingerprint
                elif fingerprint != reference_first:
                    raise ValueError("Starting state/proposal mismatch")
                if mode != "f7":
                    selected, steps, before, after = alternative(
                        sim, row["current"], target, row["rates"], mode)
                    row.update(changes=steps, proxy_before=before, proxy_after=after)
                check_layout(selected, target, row["current"], sim.sc.fw, sim.sc.ecc)
            row["selected"] = selected.copy()
            row["wall_s"] = time.perf_counter() - start
            return selected

        def observe_at(sim, t, kind, a=None, b=None, c=None):
            nonlocal same_node_mb
            if simbox and sim is simbox[0] and kind == "state" and sim.in_window(sim.now):
                entries = sim.__dict__.get("_xl", [])
                if entries:
                    source, dest, mb = entries[-1]
                    if source == dest:
                        same_node_mb += mb
                    elif sim.net.hosts[source] != sim.net.hosts[dest]:
                        cross_by_function[a.wf.ft[b]] += mb
            return original_at(sim, t, kind, a, b, c)

        def observe_apply(sim, layout):
            if simbox and sim is simbox[0]:
                applied.append({"time": float(sim.now),
                                "additions": int(np.maximum(layout - sim.cnt.T, 0).sum()),
                                "layout": np.asarray(layout).tolist()})
            return original_apply(sim, layout)

        job = ("frozen7", app, seed, 10, "memory", None, 300., None, 1., "HOST-1", PROFILE)
        with patch.object(Sim, "_at", observe_at), patch.object(Sim, "apply_placement", observe_apply):
            result = one(job, placement_recorder=recorder, placement_policy=place)
        sim = simbox[0]
        sim.check_invariants()
        if result["n_completed"] != result["n_arrived"] or result["n_unfinished"]:
            raise ValueError("Incomplete run")
        result["arrival_hash"] = hashlib.sha256(json.dumps(sim.sc.arrivals).encode()).hexdigest()
        result["initial_replicas"] = int(records[0]["current"].sum())
        result["creations_including_initial"] = int(sim.cold_starts_total) + result["initial_replicas"]
        result["applied"] = applied
        result["cold_starts_total"] = int(sim.cold_starts_total)
        result["same_node_handoff_mb"] = same_node_mb
        result["cross_handoff_by_destination_function"] = cross_by_function.tolist()
        result["function_names"] = sim.sc.meta["function_names"]
        for row in records:
            for key in ("current", "target", "selected"):
                row[key] = row[key].tolist()
        result["decisions"] = records
        outputs[mode] = result
    if len({r["arrival_hash"] for r in outputs.values()}) != 1:
        raise ValueError("Arrival mismatch")
    signal.alarm(0)
    return {"app": app, "seed": seed, "arms": outputs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        jobs = {pool.submit(run, app, seed): (app, seed)
                for app in APPS for seed in SEEDS
                if not (OUT / f"{app}.s{seed}.json").exists()}
        for future in as_completed(jobs):
            app, seed = jobs[future]
            data = future.result()
            (OUT / f"{app}.s{seed}.json").write_text(json.dumps(data))
            print(f"finished {app} seed {seed}", flush=True)


if __name__ == "__main__":
    main()
