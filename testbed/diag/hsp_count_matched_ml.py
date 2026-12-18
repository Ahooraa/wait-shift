"""Count-matched F7 versus Graph–Set placement replay on saved ML cells.

The saved F7 per-function count schedule is an offline oracle. The comparison
isolates node allocation while keeping arrivals, task draws, initial layout,
re-layout times, counts, router, mover, and lifecycle fixed.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
import time

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.nsga2 import PlacementProblem
from testbed import controller_check, sebs_scenario
from testbed.diag import hsp_complete_compare as compare

SOURCE = ROOT / "results/host-network/transformer-sensitivity"
OUT = ROOT / "results/host-network/count-matched-ml-placement"
CHECKPOINT = ROOT / "results/host-network/complete-layout-training/model.pt"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
SEEDS = (447, 448)
CELLS = (
    ("load", "cap05", .5, 300., None),
    ("load", "uncap05", .5, 0., None),
)


def source_file(factor: str, condition: str, seed: int, arm: str = "f7") -> Path:
    return SOURCE / factor / condition / f"690.ml.s{seed}.{arm}.json"


def build_sim(seed: int, nodes: int, rho: float, cap: float, cold_s: float | None):
    duration, warmup = 960., 60.
    sc, sampler = sebs_scenario.build(
        seed, apps=["690.ml"], rho=rho, ne=nodes, duration_s=duration,
        arrivals="azure", weights="memory", peak_tasks_cap=cap,
        network_model="HOST-1", network_profile=str(PROFILE))
    if cold_s is not None:
        sc.functions = [replace(fn, cold_start=float(cold_s)) for fn in sc.functions]
    initial = PlacementProblem(
        sc.network, sc.ecc,
        np.array([fn.exec_time for fn in sc.functions]), fw=sc.fw
    ).random(np.random.default_rng(seed))
    build, _, _ = controller_check.systems("frozen7")
    sim, _adjuster = build(sc, initial, seed, warmup=warmup, duration=duration,
                           exec_sampler=sampler)
    sim.track_res = True
    return sim, _adjuster


def same_number(a, b, tol=1e-9):
    a, b = float(a), float(b)
    return math.isclose(a, b, rel_tol=tol, abs_tol=tol)


def recursive_equal(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(recursive_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(recursive_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return same_number(a, b)
    return a == b


def make_cell(factor: str, condition: str, seed: int, rho: float, cap: float,
              cold_s: float | None, force: bool = False):
    torch.set_num_threads(1)
    ref_path = source_file(factor, condition, seed)
    candidate_path = source_file(factor, condition, seed, "graph_set")
    if not ref_path.is_file() or not candidate_path.is_file():
        raise FileNotFoundError(f"missing saved sensitivity pair for {factor}/{condition}/s{seed}")
    saved_f7 = json.loads(ref_path.read_text())
    saved_gs = json.loads(candidate_path.read_text())
    if saved_f7["arm"] != "f7" or saved_gs["arm"] != "graph_set":
        raise ValueError("unexpected saved arm labels")
    if saved_f7["arrival_hash"] != saved_gs["arrival_hash"] or saved_f7["initial_layout_sha256"] != saved_gs["initial_layout_sha256"]:
        raise ValueError("saved pair did not share arrivals and initial layout")
    if saved_f7["checkpoint_sha256"] != saved_gs["checkpoint_sha256"]:
        raise ValueError("saved pair used different checkpoints")
    if hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest() != saved_gs["checkpoint_sha256"]:
        raise ValueError("current checkpoint differs from the frozen sensitivity checkpoint")

    cell = f"{factor}-{condition}-s{seed}"
    out_dir = OUT / cell
    out_dir.mkdir(parents=True, exist_ok=True)
    done_path = out_dir / "pair.json"
    if done_path.exists() and not force:
        return json.loads(done_path.read_text())

    # First reproduce native F7. It is the parity gate for the reused trace.
    f7_sim_init = lambda _app, _seed, _level: build_sim(seed, int(saved_f7["scenario"]["ne"]), rho, cap, cold_s)
    started = time.monotonic()
    f7_now = compare.run("690.ml", seed, "f7", online_fill=True,
                         sim_init=f7_sim_init, allow_incomplete=True)
    f7_elapsed = time.monotonic() - started
    for key in ("arrival_hash", "initial_layout_sha256"):
        if f7_now[key] != saved_f7[key]:
            raise RuntimeError(f"F7 parity gate failed: {key}")
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished"):
        if f7_now["metrics"][key] != saved_f7["metrics"][key]:
            raise RuntimeError(f"F7 parity gate failed: metrics.{key}")
    for key in ("avg_makespan", "p50_makespan", "p99_makespan", "cold_starts", "n_moved", "resources"):
        if not recursive_equal(f7_now["metrics"][key], saved_f7["metrics"][key]):
            raise RuntimeError(f"F7 parity gate failed: metrics.{key}")
    if f7_now["metrics"]["n_unfinished"] != 0:
        raise RuntimeError("F7 parity gate produced an incomplete run")

    # hsp_complete_compare's matched-count interface reads a saved F7 file
    # through its module-level OUT path. Isolate that lookup per cell.
    schedule_dir = out_dir / "schedule"
    schedule_dir.mkdir(exist_ok=True)
    shutil.copyfile(ref_path, schedule_dir / f"690.ml-s{seed}-f7.json")
    compare.OUT = schedule_dir
    candidate_sim_init = lambda _app, _seed, _level: build_sim(seed, int(saved_f7["scenario"]["ne"]), rho, cap, cold_s)
    started = time.monotonic()
    gs_now = compare.run(
        "690.ml", seed, "graph_set", matched_counts=True, online_fill=True,
        packing_repair=True, reconcile_counts=True,
        sim_init=candidate_sim_init, allow_incomplete=True,
        cache_reconciliation_matrix=True)
    gs_elapsed = time.monotonic() - started

    schedule = saved_f7["applied"]
    if len(schedule) != 16 or len(gs_now["decisions"]) != len(schedule) or len(gs_now["applied"]) != len(schedule):
        raise RuntimeError("re-layout schedule length mismatch")
    for i, (expected, decision, applied) in enumerate(zip(schedule, gs_now["decisions"], gs_now["applied"])):
        if not same_number(expected["time"], decision["time"], tol=0.0):
            raise RuntimeError(f"decision timestamp mismatch at re-layout {i}")
        if not same_number(expected["time"], applied["time"], tol=0.0):
            raise RuntimeError(f"applied timestamp mismatch at re-layout {i}")
        exp_counts = list(map(int, expected["counts"]))
        got_decision = list(map(int, decision["feasible_counts"]))
        got_applied = list(map(int, applied["counts"]))
        if exp_counts != got_decision or exp_counts != got_applied:
            raise RuntimeError(f"per-function count mismatch at re-layout {i}: expected={exp_counts}; decision={got_decision}; applied={got_applied}")
        layout = np.asarray(applied["layout"], dtype=int)
        if not np.array_equal(layout.sum(axis=0), np.asarray(exp_counts)):
            raise RuntimeError(f"layout count mismatch at re-layout {i}")
        sc, _sampler = sebs_scenario.build(
            seed, apps=["690.ml"], rho=rho, ne=int(saved_f7["scenario"]["ne"]),
            duration_s=960., arrivals="azure", weights="memory", peak_tasks_cap=cap,
            network_model="HOST-1", network_profile=str(PROFILE))
        if (layout @ sc.fw > sc.ecc + 1e-8).any():
            raise RuntimeError(f"capacity infeasible layout at re-layout {i}")
    for key in ("arrival_hash", "initial_layout_sha256"):
        if gs_now[key] != saved_f7[key]:
            raise RuntimeError(f"candidate input mismatch: {key}")
    if gs_now["metrics"]["n_unfinished"] != 0 or gs_now["metrics"]["n_completed"] != f7_now["metrics"]["n_completed"]:
        raise RuntimeError("paired completion cohorts differ")

    result = {
        "cell": cell, "factor": factor, "condition": condition, "seed": seed,
        "status": "complete", "count_schedule_source": str(ref_path.relative_to(ROOT)),
        "count_schedule_is_offline_oracle": True,
        "frozen_checkpoint_sha256": saved_gs["checkpoint_sha256"],
        "f7_saved_metrics": saved_f7["metrics"], "f7_reproduced_metrics": f7_now["metrics"],
        "candidate_metrics": gs_now["metrics"],
        "f7_event_hash": f7_now["metrics"]["event_hash"],
        "candidate_event_hash": gs_now["metrics"]["event_hash"],
        "arrival_hash": gs_now["arrival_hash"], "initial_layout_sha256": gs_now["initial_layout_sha256"],
        "f7_elapsed_s": f7_elapsed, "candidate_elapsed_s": gs_elapsed,
        "n_relayouts": len(schedule),
        "different_layouts": sum(np.asarray(a["layout"], dtype=int).tolist() != np.asarray(b["layout"], dtype=int).tolist()
                                 for a, b in zip(schedule, gs_now["applied"])),
        "fallback_decisions": sum(bool(d.get("fallback")) for d in gs_now["decisions"]),
        "all_counts_exact": True, "all_capacities_feasible": True,
        "same_completed_cohort": True,
        "f7_decisions": f7_now["decisions"], "f7_applied": f7_now["applied"],
        "candidate_decisions": gs_now["decisions"], "candidate_applied": gs_now["applied"],
    }
    tmp = done_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=1, allow_nan=False))
    tmp.replace(done_path)
    return result


def all_cells():
    for factor, condition, rho, cap, cold_s in CELLS:
        for seed in SEEDS:
            yield factor, condition, seed, rho, cap, cold_s


def summarize():
    rows = []
    for p in sorted(OUT.glob("*/pair.json")):
        r = json.loads(p.read_text())
        f, g = r["f7_saved_metrics"], r["candidate_metrics"]
        fr, gr = f.get("resources", {}), g.get("resources", {})
        rows.append({
            "factor": r["factor"], "condition": r["condition"], "seed": r["seed"],
            "f7_p99_s": f["p99_makespan"], "candidate_p99_s": g["p99_makespan"],
            "delta_p99_pct": 100 * (g["p99_makespan"] / f["p99_makespan"] - 1),
            "f7_mean_s": f["avg_makespan"], "candidate_mean_s": g["avg_makespan"],
            "f7_cross_host_mb_per_completed": fr.get("cross_host_mb", 0) / max(1, f["n_completed"]),
            "candidate_cross_host_mb_per_completed": gr.get("cross_host_mb", 0) / max(1, g["n_completed"]),
            "f7_relocated_mb": fr.get("relocated_mb"), "candidate_relocated_mb": gr.get("relocated_mb"),
            "f7_moves": f.get("n_moved"), "candidate_moves": g.get("n_moved"),
            "different_layouts": r["different_layouts"], "fallback_decisions": r["fallback_decisions"],
            "count_matched": r["all_counts_exact"], "complete": r["same_completed_cohort"],
        })
    if not rows:
        return rows
    import csv
    path = OUT / "summary.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cell", nargs=3, metavar=("FACTOR", "CONDITION", "SEED"))
    p.add_argument("--all", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--summary", action="store_true")
    a = p.parse_args()
    if a.summary:
        rows = summarize(); print(f"saved summary for {len(rows)} cells to {OUT / 'summary.csv'}")
        return
    if a.cell:
        factor, condition, seed = a.cell
        cell = next((x for x in all_cells() if x[0] == factor and x[1] == condition and x[2] == int(seed)), None)
        if cell is None: raise SystemExit("unknown registered cell")
        r = make_cell(*cell, force=a.force); print(json.dumps({k: r[k] for k in ("cell", "status", "f7_elapsed_s", "candidate_elapsed_s", "fallback_decisions")}, indent=2))
        return
    if a.all:
        OUT.mkdir(parents=True, exist_ok=True)
        for cell in all_cells():
            try:
                r = make_cell(*cell, force=a.force)
                print(f"DONE {r['cell']} p99={r['candidate_metrics']['p99_makespan']:.6g}s fallbacks={r['fallback_decisions']}", flush=True)
            except Exception as exc:
                fail = OUT / (f"{cell[0]}-{cell[1]}-s{cell[2]}.failed.json")
                fail.write_text(json.dumps({"cell": cell, "error": repr(exc)}, indent=2))
                print(f"FAILED {cell[0]}-{cell[1]}-s{cell[2]}: {exc}", flush=True)
                break
        rows = summarize()
        print(f"SUMMARY {len(rows)} complete cells")
        return
    p.error("choose --cell FACTOR CONDITION SEED, --all, or --summary")


if __name__ == "__main__":
    main()
