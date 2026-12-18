"""Run the frozen SeBS-scale host-preference conflict diagnostic.

This is a static exact-placement feasibility check, not an end-to-end simulator
experiment.  `--dry-run` reads only reserved inputs, `--freeze` records checksums,
and `--run` evaluates the 264 registered subset/draw cells with exact MILPs.
Completed capacity draws are stored atomically so an interrupted run resumes the
same frozen batch without changing its scope.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
import itertools
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import numpy as np
import scipy

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "output" / "data-analysis"))

from sebs_host_preference_optimizer import Workflow, jointly_compatible, solve_optima  # noqa: E402
from dfps.sebsflow import sebsflow_dag  # noqa: E402
from testbed.sebs_scenario import MIN_STATE_MB, load_profiles  # noqa: E402


BASE = ROOT / "results" / "host-network" / "sebs-scale-host-preference"
OUT = BASE / "run-v1"
RESERVATION = BASE / "reservation.json"
CAPACITY_DRAWS = BASE / "capacity-draws.json"
APPS = ("650.vid", "660.map-reduce", "680.excamera", "690.ml")
HOSTS = (0, 0, 0, 1, 1, 2, 2, 2, 3, 3)
EXPECTED_CELLS = 264
EXPECTED_SEEDS = tuple(range(9201, 9225))
EXPECTED_CUTS = (133.75, 149.5, 164.0)
EXPECTED_COMM_MEDIAN = 1.2435528333333332
EXPECTED_PRESSURE_MEDIAN = 0.1072627037392138
FROZEN_FILES = (
    Path(__file__).resolve(),
    ROOT / "output" / "data-analysis" / "sebs_host_preference_optimizer.py",
    ROOT / "dfps" / "sebsflow.py",
    ROOT / "testbed" / "sebs_scenario.py",
    ROOT / "testbed" / "sebs_profiles.json",
    RESERVATION,
    CAPACITY_DRAWS,
)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def atomic_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, sort_keys=True)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)


def load_frozen_inputs():
    reservation = json.loads(RESERVATION.read_text())
    saved = json.loads(CAPACITY_DRAWS.read_text())
    if reservation["scope"]["cells"] != EXPECTED_CELLS:
        raise ValueError(f"registration says {reservation['scope']['cells']} cells, expected {EXPECTED_CELLS}")
    if reservation["scenario_cells_evaluated"] != 0:
        raise ValueError("reservation no longer records a zero-cell pre-run state")
    if reservation["simulations_started"]:
        raise ValueError("reservation indicates the run had already started")
    if tuple(x["seed"] for x in saved["capacity_draws"]) != EXPECTED_SEEDS:
        raise ValueError("capacity draw IDs do not match the registered 9201–9224 batch")

    # Independently regenerate each capacity vector from its registered seed.
    draws = []
    for row in saved["capacity_draws"]:
        expected = np.random.default_rng(int(row["seed"])).integers(5, 26, size=10).tolist()
        if expected != row["capacities"]:
            raise ValueError(f"frozen capacity vector mismatch for seed {row['seed']}")
        draws.append({
            "seed": int(row["seed"]),
            "capacities": [int(x) for x in row["capacities"]],
            "total_capacity": int(sum(row["capacities"])),
            "band": int(row["band"]),
        })

    profiles = load_profiles()["workflows"]
    app_workflows = {app: build_workflow(app, profiles[app]) for app in APPS}
    subsets = [tuple(c) for size in range(2, len(APPS) + 1) for c in itertools.combinations(APPS, size)]
    if len(subsets) != 11 or len(subsets) * len(draws) != EXPECTED_CELLS:
        raise AssertionError("the frozen subset/draw cross-product is not 264 cells")

    communications = {
        subset_id(subset): sum(edge[2] for app in subset for edge in app_workflows[app].edges)
        / sum(len(app_workflows[app].edges) for app in subset)
        for subset in subsets
    }
    communication_median = float(np.median(list(communications.values())))
    packing_pressures = [
        sum(2 * len(app_workflows[app].functions) for app in subset) / draw["total_capacity"]
        for draw in draws for subset in subsets
    ]
    pressure_median = float(np.median(packing_pressures))
    totals = np.asarray([d["total_capacity"] for d in draws], dtype=float)
    cuts = tuple(float(x) for x in np.quantile(totals, [0.25, 0.5, 0.75], method="linear"))
    if cuts != EXPECTED_CUTS:
        raise ValueError(f"capacity quartile boundaries changed: {cuts}")
    for draw in draws:
        total = draw["total_capacity"]
        expected_band = 1 if total <= cuts[0] else 2 if total <= cuts[1] else 3 if total <= cuts[2] else 4
        if draw["band"] != expected_band:
            raise ValueError(f"saved capacity band mismatch for seed {draw['seed']}: {draw['band']} != {expected_band}")
    if not np.isclose(communication_median, EXPECTED_COMM_MEDIAN, rtol=0, atol=1e-12):
        raise ValueError(f"communication cutpoint changed: {communication_median}")
    if not np.isclose(pressure_median, EXPECTED_PRESSURE_MEDIAN, rtol=0, atol=1e-12):
        raise ValueError(f"packing-pressure cutpoint changed: {pressure_median}")

    band_counts = {str(i): sum(1 for d in draws if d["band"] == i) for i in range(1, 5)}
    if band_counts != {"1": 6, "2": 6, "3": 7, "4": 5}:
        raise ValueError(f"capacity-band draw counts changed: {band_counts}")
    return reservation, draws, app_workflows, subsets, communications, packing_pressures, cuts


def build_workflow(app: str, app_profile) -> Workflow:
    dag = sebsflow_dag(app)
    out_degree = [0] * dag["n"]
    for u, _ in dag["edges"]:
        out_degree[u] += 1
    functions = tuple(dict.fromkeys(f"{app}/{name}" for name in dag["names"]))
    edges = []
    for u, v in dag["edges"]:
        source_name, target_name = dag["names"][u], dag["names"][v]
        upload = float(app_profile["functions"][source_name]["blob_upload_bytes_median"])
        edge_mb = max(MIN_STATE_MB, upload / 1e6 / max(out_degree[u], 1))
        edges.append((f"{app}/{source_name}", f"{app}/{target_name}", edge_mb))
    return Workflow(app, functions, tuple(edges))


def subset_id(subset) -> str:
    return "+".join(subset)


def freeze_manifest(static_inputs):
    reservation, draws, app_workflows, subsets, communications, pressures, cuts = static_inputs
    manifest = {
        "study": "sebs-scale-host-preference",
        "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
        "cells": EXPECTED_CELLS,
        "draws": len(draws),
        "subsets_per_draw": len(subsets),
        "scenario_cells_evaluated_at_freeze": 0,
        "inputs": {str(p.relative_to(ROOT)): sha256(p) for p in FROZEN_FILES},
        "environment": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scipy": scipy.__version__,
            "solver": "scipy.optimize.milp / bundled HiGHS wrapper",
        },
        "static_checks": {
            "app_function_counts": {app: len(wf.functions) for app, wf in app_workflows.items()},
            "subset_ids": [subset_id(s) for s in subsets],
            "quartile_boundaries": list(cuts),
            "quartile_draw_counts": {str(i): sum(1 for d in draws if d["band"] == i) for i in range(1, 5)},
            "communication_median_mb_per_edge": float(np.median(list(communications.values()))),
            "packing_pressure_median": float(np.median(pressures)),
            "capacity_vectors_regenerated_from_seeds": True,
        },
    }
    return manifest


def verify_freeze(manifest_path: Path):
    frozen = json.loads(manifest_path.read_text())
    current = {str(p.relative_to(ROOT)): sha256(p) for p in FROZEN_FILES}
    if frozen.get("inputs") != current:
        changed = [k for k in sorted(set(current) | set(frozen.get("inputs", {}))) if current.get(k) != frozen.get("inputs", {}).get(k)]
        raise RuntimeError(f"frozen inputs changed: {changed}")
    if frozen.get("cells") != EXPECTED_CELLS or frozen.get("scenario_cells_evaluated_at_freeze") != 0:
        raise RuntimeError("freeze manifest does not authorize the registered zero-start 264-cell batch")


def evaluate_draw(draw, app_workflows, subsets, communications, packing_median):
    seed = draw["seed"]
    capacities = tuple(draw["capacities"])
    total_capacity = draw["total_capacity"]
    app_optima = {}
    app_errors = {}
    for app, wf in app_workflows.items():
        try:
            opt = solve_optima(wf, capacities, HOSTS, enumerate_all=False)
            app_optima[app] = {
                "score_units": int(opt["score_units"]),
                "score_mb": float(opt["score_mb"]),
                "optimal_allocation_set": "all feasible integer layouts whose exact integer score equals score_units; represented by the equality constraints used in the joint test",
                "explicit_tie_enumeration": False,
            }
        except Exception as exc:  # unresolved inputs are retained as such, never called a conflict
            app_errors[app] = f"{type(exc).__name__}: {exc}"

    cells = []
    for subset in subsets:
        demand = sum(2 * len(app_workflows[app].functions) for app in subset)
        cid = subset_id(subset)
        comm = float(communications[cid])
        pressure = demand / total_capacity
        cell = {
            "capacity_seed": seed,
            "capacity_vector": list(capacities),
            "total_capacity": total_capacity,
            "capacity_band": draw["band"],
            "subset_id": cid,
            "apps": list(subset),
            "fixed_replica_demand": demand,
            "packing_pressure": pressure,
            "packing_pressure_class": "high" if pressure >= packing_median else "low",
            "communication_intensity_mb_per_edge": comm,
            "communication_intensity_class": "heavy" if comm >= float(np.median(list(communications.values()))) else "light",
            "app_optima": {app: app_optima.get(app) for app in subset},
            "capacity_feasible_by_total": demand <= total_capacity,
            "jointly_compatible": None,
            "status": None,
            "error": None,
        }
        failed = {app: app_errors[app] for app in subset if app in app_errors}
        if failed:
            cell["status"] = "unresolved"
            cell["error"] = json.dumps(failed, sort_keys=True)
        elif demand > total_capacity:
            cell["status"] = "capacity-infeasible"
        else:
            try:
                compat = jointly_compatible(
                    tuple(app_workflows[app] for app in subset), capacities, HOSTS,
                    {app: app_optima[app]["score_units"] for app in subset},
                )
                cell["jointly_compatible"] = bool(compat)
                cell["status"] = "compatible" if compat else "conflict"
            except Exception as exc:
                cell["status"] = "unresolved"
                cell["error"] = f"{type(exc).__name__}: {exc}"
        cells.append(cell)
    positive = any(c["status"] == "conflict" for c in cells)
    return {
        "capacity_seed": seed,
        "total_capacity": total_capacity,
        "capacity_band": draw["band"],
        "app_optima": app_optima,
        "app_optimum_errors": app_errors,
        "cells": cells,
        "conflict_positive_draw": positive,
        "unresolved_cells": sum(c["status"] == "unresolved" for c in cells),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }


def write_progress(done_draws, cells, expected=EXPECTED_CELLS):
    statuses = {"compatible": 0, "conflict": 0, "capacity-infeasible": 0, "unresolved": 0}
    draw_conflicts = []
    for path in sorted((OUT / "draws").glob("seed-*.json")):
        obj = json.loads(path.read_text())
        draw_conflicts.append({"seed": obj["capacity_seed"], "positive": obj["conflict_positive_draw"]})
        for cell in obj["cells"]:
            statuses[cell["status"]] = statuses.get(cell["status"], 0) + 1
    progress = {
        "study": "sebs-scale-host-preference",
        "expected_cells": expected,
        "completed_draws": done_draws,
        "completed_cells": cells,
        "cell_status_counts": statuses,
        "draws_with_any_conflict_so_far": sum(x["positive"] for x in draw_conflicts),
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    atomic_json(OUT / "progress.json", progress)
    return progress


def summarize(static_inputs):
    _, draws, _, subsets, communications, pressures, cuts = static_inputs
    draw_paths = sorted((OUT / "draws").glob("seed-*.json"))
    if len(draw_paths) != len(draws):
        raise RuntimeError(f"summary requires all 24 draws; found {len(draw_paths)}")
    results = [json.loads(p.read_text()) for p in draw_paths]
    cells = [c for result in results for c in result["cells"]]
    if len(cells) != EXPECTED_CELLS:
        raise RuntimeError(f"expected 264 cells, found {len(cells)}")

    draw_rows = []
    for result in sorted(results, key=lambda x: x["capacity_seed"]):
        conflicts = [c["subset_id"] for c in result["cells"] if c["status"] == "conflict"]
        draw_rows.append({
            "seed": result["capacity_seed"], "total_capacity": result["total_capacity"],
            "capacity_band": result["capacity_band"], "conflict_subsets": conflicts,
            "conflict_positive": bool(conflicts),
            "unresolved_cells": result["unresolved_cells"],
        })
    n_positive = sum(d["conflict_positive"] for d in draw_rows)
    n_unresolved = sum(c["status"] == "unresolved" for c in cells)
    n_infeasible = sum(c["status"] == "capacity-infeasible" for c in cells)
    if n_unresolved:
        gate = "UNRESOLVED: exact gate cannot be applied until all cells resolve"
    else:
        gate = "PASS" if n_positive >= 3 else "FAIL"

    subset_rows = []
    for subset in subsets:
        cid = subset_id(subset)
        rows = [c for c in cells if c["subset_id"] == cid]
        conflict_draws = [c["capacity_seed"] for c in rows if c["status"] == "conflict"]
        subset_rows.append({
            "subset_id": cid,
            "conflict_draw_count": len(conflict_draws),
            "conflict_draws": conflict_draws,
            "capacity_infeasible_cells": sum(c["status"] == "capacity-infeasible" for c in rows),
            "unresolved_cells": sum(c["status"] == "unresolved" for c in rows),
        })

    band_rows = []
    for band in range(1, 5):
        ds = [d for d in draw_rows if d["capacity_band"] == band]
        positive = sum(d["conflict_positive"] for d in ds)
        band_rows.append({
            "band": band,
            "capacity_range": (
                f"≤{cuts[0]:g}" if band == 1 else
                f"({cuts[0]:g},{cuts[1]:g}]" if band == 2 else
                f"({cuts[1]:g},{cuts[2]:g}]" if band == 3 else f">{cuts[2]:g}"
            ),
            "draws": len(ds),
            "conflict_positive_draws": positive,
            "conflict_positive_rate": positive / len(ds) if ds else None,
            "conflict_cells": sum(c["status"] == "conflict" for c in cells if c["capacity_band"] == band),
        })
    lowest_positive = band_rows[0]["conflict_positive_draws"]
    lowest_concentration = bool(n_positive and lowest_positive > n_positive / 2)

    cross = {}
    for comm in ("light", "heavy"):
        for pressure_class in ("low", "high"):
            subset_cells = [c for c in cells if c["communication_intensity_class"] == comm and c["packing_pressure_class"] == pressure_class]
            positive_seeds = sorted({c["capacity_seed"] for c in subset_cells if c["status"] == "conflict"})
            cross[f"{comm}_communication__{pressure_class}_packing"] = {
                "cells": len(subset_cells),
                "conflict_cells": sum(c["status"] == "conflict" for c in subset_cells),
                "conflict_positive_draws": len(positive_seeds),
                "positive_draw_seeds": positive_seeds,
                "unresolved_cells": sum(c["status"] == "unresolved" for c in subset_cells),
            }

    summary = {
        "study": "sebs-scale-host-preference",
        "cells_expected": EXPECTED_CELLS,
        "cells_completed": len(cells),
        "cell_status_counts": {s: sum(c["status"] == s for c in cells) for s in ("compatible", "conflict", "capacity-infeasible", "unresolved")},
        "independent_capacity_draws": len(draw_rows),
        "draws_with_any_conflict": n_positive,
        "gate_threshold_draws": 3,
        "gate_outcome": gate,
        "draws": draw_rows,
        "subsets": subset_rows,
        "capacity_quartiles": {"boundaries": list(cuts), "bands": band_rows, "lowest_band_holds_more_than_half_of_positive_draws": lowest_concentration},
        "communication_intensity_median_mb_per_edge": float(np.median(list(communications.values()))),
        "packing_pressure_median": float(np.median(pressures)),
        "communication_by_packing_cross_tab": cross,
        "conflicts_on_communication_heavy_cells": sum(c["status"] == "conflict" and c["communication_intensity_class"] == "heavy" for c in cells),
        "conflicts_on_communication_light_cells": sum(c["status"] == "conflict" and c["communication_intensity_class"] == "light" for c in cells),
        "interpretation": "Descriptive classification only; the gate counts positive independent capacity draws, not paired subset cells.",
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    atomic_json(OUT / "summary.json", summary)
    # Compact CSV tables are generated from the same exact results for review.
    import csv
    for name, rows in (("draws.csv", draw_rows), ("subsets.csv", subset_rows), ("capacity-bands.csv", band_rows)):
        if rows:
            with (OUT / name).open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
    return summary


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="validate frozen inputs and print batch shape only")
    mode.add_argument("--freeze", action="store_true", help="write input/code checksums; no optimizer outcomes")
    mode.add_argument("--run", action="store_true", help="run all registered cells after freeze verification")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if args.workers < 1 or args.workers > 4:
        parser.error("workers must be between 1 and 4")

    static_inputs = load_frozen_inputs()
    reservation, draws, app_workflows, subsets, communications, pressures, cuts = static_inputs
    if args.dry_run:
        print(json.dumps({
            "cells": EXPECTED_CELLS,
            "draws": len(draws),
            "subsets": [subset_id(s) for s in subsets],
            "app_function_counts": {a: len(w.functions) for a, w in app_workflows.items()},
            "capacity_quartile_boundaries": cuts,
            "capacity_band_counts": {str(i): sum(d["band"] == i for d in draws) for i in range(1, 5)},
            "communication_median_mb_per_edge": float(np.median(list(communications.values()))),
            "packing_pressure_median": float(np.median(pressures)),
            "outcomes_evaluated": 0,
            "status": "PASS: static batch inputs match the registration",
        }, indent=2))
        return

    freeze_path = OUT / "runner-freeze.json"
    if args.freeze:
        OUT.mkdir(parents=True, exist_ok=True)
        if (OUT / "draws").exists() and any((OUT / "draws").glob("seed-*.json")):
            raise RuntimeError("outcome files already exist; refusing to replace the run freeze")
        manifest = freeze_manifest(static_inputs)
        atomic_json(freeze_path, manifest)
        print(json.dumps({"freeze_file": str(freeze_path), "cells": EXPECTED_CELLS, "checksums": manifest["inputs"], "outcomes_evaluated": 0}, indent=2))
        return

    verify_freeze(freeze_path)
    draws_dir = OUT / "draws"
    draws_dir.mkdir(parents=True, exist_ok=True)
    done = set()
    for path in draws_dir.glob("seed-*.json"):
        data = json.loads(path.read_text())
        seed = int(data["capacity_seed"])
        if seed not in EXPECTED_SEEDS or len(data.get("cells", [])) != 11:
            raise RuntimeError(f"invalid partial output file {path}")
        if seed in done:
            raise RuntimeError(f"duplicate completed seed {seed}")
        done.add(seed)
    todo = [d for d in draws if d["seed"] not in done]
    cell_count = len(done) * 11
    write_progress(len(done), cell_count)
    print(f"Starting frozen batch: {cell_count}/{EXPECTED_CELLS} cells already complete; {len(todo)} draws remain; workers={args.workers}", flush=True)
    futures = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for draw in todo:
            fut = pool.submit(evaluate_draw, draw, app_workflows, subsets, communications, float(np.median(pressures)))
            futures[fut] = draw
        for fut in as_completed(futures):
            draw = futures[fut]
            try:
                result = fut.result()
            except Exception as exc:
                result = {
                    "capacity_seed": draw["seed"], "total_capacity": draw["total_capacity"],
                    "capacity_band": draw["band"], "app_optima": {}, "app_optimum_errors": {},
                    "cells": [{
                        "capacity_seed": draw["seed"], "capacity_vector": draw["capacities"],
                        "total_capacity": draw["total_capacity"], "capacity_band": draw["band"],
                        "subset_id": subset_id(s), "apps": list(s), "fixed_replica_demand": None,
                        "packing_pressure": None, "packing_pressure_class": "unclassified",
                        "communication_intensity_mb_per_edge": communications[subset_id(s)],
                        "communication_intensity_class": "unclassified", "app_optima": {},
                        "capacity_feasible_by_total": None, "jointly_compatible": None,
                        "status": "unresolved", "error": f"worker failure: {type(exc).__name__}: {exc}\n{traceback.format_exc()}"
                    } for s in subsets],
                    "conflict_positive_draw": False, "unresolved_cells": 11,
                    "worker_failure": f"{type(exc).__name__}: {exc}",
                    "completed_at_utc": datetime.now(timezone.utc).isoformat(),
                }
            atomic_json(draws_dir / f"seed-{draw['seed']}.json", result)
            done.add(draw["seed"])
            cell_count = len(done) * 11
            progress = write_progress(len(done), cell_count)
            print(
                f"completed draw {draw['seed']} ({cell_count}/{EXPECTED_CELLS} cells); "
                f"conflict-positive draws so far={progress['draws_with_any_conflict_so_far']}; "
                f"unresolved cells={progress['cell_status_counts']['unresolved']}",
                flush=True,
            )
    if len(done) == len(draws):
        result = summarize(static_inputs)
        progress = write_progress(len(done), EXPECTED_CELLS)
        print(json.dumps({"summary": result, "progress": progress, "output_dir": str(OUT)}, indent=2), flush=True)
    else:
        raise RuntimeError(f"batch ended with {len(done)} of {len(draws)} draws")


if __name__ == "__main__":
    main()
