"""Matched F7 versus frozen graph/set sensitivity runs (HOST-1, CAP-W2)."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.nsga2 import PlacementProblem
from testbed import controller_check, sebs_scenario
from testbed.diag import hsp_complete_compare as compare

APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
SEEDS = (447, 448)
ARMS = ("f7", "graph_set")
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
OUT = ROOT / "results/host-network/transformer-sensitivity"
DURATION = {"680.excamera": 1080.0}
WARMUP = {"680.excamera": 180.0}


def scenarios():
    rows = []
    for app in APPS:
        for seed in SEEDS:
            for condition, rho, peak_cap in (("cap05", .5, 300.),
                                             ("uncap05", .5, 0.),
                                             ("rho07", .7, 0.),
                                             ("rho09", .9, 0.)):
                rows.append(("load", condition, app, seed, 10, rho, peak_cap, None))
            for nodes in (20, 40):
                rows.append(("nodes", f"n{nodes}", app, seed, nodes, .5, 0., None))
            for cold_s in (2., 5., 10.):
                rows.append(("cold", f"cs{int(cold_s)}", app, seed, 10, .5, 300., cold_s))
    return rows


def output_path(out, factor, condition, app, seed, arm):
    return Path(out) / factor / condition / f"{app}.s{seed}.{arm}.json"


def one(app, seed, factor, condition, nodes, rho, peak_cap, cold_s, arm, out=OUT,
        cache_reconciliation_matrix=False):
    torch.set_num_threads(1)
    duration = DURATION.get(app, 960.)
    warmup = WARMUP.get(app, 60.)

    def sim_init(_app, _seed, _level):
        sc, sampler = sebs_scenario.build(
            seed, apps=[app], rho=rho, ne=nodes, duration_s=duration,
            arrivals="azure", weights="memory", peak_tasks_cap=peak_cap,
            network_model="HOST-1", network_profile=str(PROFILE))
        if cold_s is not None:
            sc.functions = [replace(fn, cold_start=float(cold_s)) for fn in sc.functions]
        initial = PlacementProblem(
            sc.network, sc.ecc,
            np.array([fn.exec_time for fn in sc.functions]), fw=sc.fw
        ).random(np.random.default_rng(seed))
        build, _, _ = controller_check.systems("frozen7")
        sim, adj = build(sc, initial, seed, warmup=warmup, duration=duration,
                         exec_sampler=sampler)
        sim.track_res = True
        return sim, adj

    started = time.monotonic()
    result = compare.run(
        app, seed, arm, online_fill=True,
        packing_repair=(arm in ("graph_set", "graph_set_stable", "graph_set_stable_joint")),
        reconcile_counts=(arm == "graph_set" or arm.startswith("graph_set_stable")),
        stable_allocator=arm.startswith("graph_set_stable"),
        sim_init=sim_init, allow_incomplete=True,
        cache_reconciliation_matrix=cache_reconciliation_matrix)
    result["sensitivity"] = {
        "factor": factor, "condition": condition, "app": app, "seed": seed,
        "nodes": nodes, "rho_nominal": rho, "peak_tasks_cap": peak_cap,
        "cold_start_s": cold_s, "network_model": "HOST-1",
        "network_profile": json.loads(PROFILE.read_text()),
        "capacity_model": "CAP-W2",
        "controller": ("F7" if arm == "f7" else
                       "graph/set stable exchange allocator" if arm.startswith("graph_set_stable_exchange_model") else
                       "graph/set + deterministic reconciliation + stable queue-aware allocator"
                       if arm in ("graph_set_stable", "graph_set_stable_joint") else
                       "frozen graph/set + count reconciliation + bounded repair"),
        "sparse_graph_neighbors": 4 if arm.endswith(("_sparsegraph", "_sparseboth")) else None,
        "exchange_neighbor_nodes": 4 if arm.endswith(("_sparsepair", "_sparseboth")) else None,
        "checkpoint_sha256": result["checkpoint_sha256"],
    }
    result["wall_elapsed_s"] = time.monotonic() - started
    path = output_path(out, factor, condition, app, seed, arm)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(result, indent=1, allow_nan=False))
    temp.replace(path)
    return result


def run_child(argv):
    _, out, factor, condition, app, seed, nodes, rho, peak_cap, cold_s, arm = argv
    return one(app, int(seed), factor, condition, int(nodes), float(rho),
               float(peak_cap), None if cold_s == "none" else float(cold_s),
               arm, out=Path(out))


def dispatch(out=OUT, workers=4, timeout_s=2700, only_factor=None):
    out = Path(out)
    jobs = []
    for factor, condition, app, seed, nodes, rho, cap, cold_s in scenarios():
        if only_factor and factor != only_factor:
            continue
        for arm in ARMS:
            path = output_path(out, factor, condition, app, seed, arm)
            if not path.exists():
                jobs.append((factor, condition, app, seed, nodes, rho, cap, cold_s, arm))
    # Put long node-count and high-load cells first; the executor then keeps
    # all available local CPU slots useful through the end of the queue.
    def cost(job):
        factor, condition, app, seed, nodes, rho, _, cold_s, _ = job
        return (nodes == 40, rho >= .9, nodes == 20, app == "680.excamera",
                rho >= .7, cold_s in (5., 10.))
    jobs.sort(key=cost, reverse=True)
    print(f"{len(jobs)} sensitivity runs pending; {workers} hub workers", flush=True)
    log = out / "dispatch.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        env[name] = "1"

    def launch(job):
        factor, condition, app, seed, nodes, rho, cap, cold_s, arm = job
        args = [sys.executable, str(Path(__file__).resolve()), "--single",
                factor, condition, app, str(seed), str(nodes), str(rho), str(cap),
                "none" if cold_s is None else str(cold_s), arm, "--out", str(out)]
        started = time.monotonic()
        try:
            proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                                  timeout=timeout_s, env=env)
            return job, proc.returncode, proc.stdout, proc.stderr, time.monotonic() - started
        except subprocess.TimeoutExpired as exc:
            return job, 124, exc.stdout or "", "cell exceeded registered time limit", time.monotonic() - started

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(launch, job) for job in jobs]
        for future in as_completed(futures):
            job, rc, stdout, stderr, elapsed = future.result()
            status = "done" if rc == 0 else f"FAILED rc={rc}"
            detail = (stdout.strip().splitlines()[-1] if stdout.strip() else
                      stderr.strip().splitlines()[-1] if stderr.strip() else "")
            line = f"{status} {job[0]}/{job[1]} {job[2]} s{job[3]} {job[8]} {elapsed:.1f}s {detail}"
            print(line, flush=True)
            with log.open("a") as stream:
                stream.write(line + "\n")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--workers", type=int, default=4)
    p.add_argument("--timeout", type=int, default=2700)
    p.add_argument("--factor", choices=("load", "nodes", "cold"))
    p.add_argument("--single", nargs=9, metavar=("FACTOR", "CONDITION", "APP", "SEED", "NODES", "RHO", "CAP", "COLD", "ARM"))
    a = p.parse_args()
    if a.single:
        factor, condition, app, seed, nodes, rho, cap, cold_s, arm = a.single
        one(app, int(seed), factor, condition, int(nodes), float(rho), float(cap),
            None if cold_s == "none" else float(cold_s), arm, out=a.out)
        print("saved", output_path(a.out, factor, condition, app, int(seed), arm), flush=True)
        return
    dispatch(out=a.out, workers=a.workers, timeout_s=a.timeout, only_factor=a.factor)


if __name__ == "__main__":
    main()
