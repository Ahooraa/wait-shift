"""Descriptive, outcome-blind medium-demand split audit and seed reservation."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.solution import BUSY, COLD, IDLE
from testbed.diag import host1_outcome_labels as collector

DATA = ROOT / "results/host-network/joint-win-candidate-expansion"
OUT = DATA / "medium-split-diagnostic.json"
APPS = ("650.vid", "680.excamera")
TRAIN = set(range(600, 612))
CONSUMED_VALID = set(range(620, 626))
RESERVE_START = 630
N_RESERVE = 6
MIN_SEPARATION_MIN = 30


def median_range(values):
    x = np.asarray(values, dtype=float)
    return {"median": float(np.median(x)), "min": float(np.min(x)),
            "max": float(np.max(x))}


def features(observation, provenance, candidates, sc):
    q = np.asarray(observation["queues"], dtype=float)
    containers = observation["containers"]
    nfunc = q.shape[1]
    state_n = np.zeros((nfunc, 3), dtype=int)  # IDLE, COLD, BUSY
    for node in containers:
        for item in node:
            f, state = int(item[0]), int(item[1])
            state_n[f, {IDLE: 0, COLD: 1, BUSY: 2}[state]] += 1

    hist = np.asarray(observation["arrival_history_4s"], dtype=float).sum(axis=0)
    hist_total = float(hist.sum())
    hist_share = hist / hist_total if hist_total else hist
    current = np.asarray(observation["current_layout"], dtype=float)
    target = np.asarray(observation["target_layout"], dtype=float)
    layouts = [np.asarray(x["layout"], dtype=float) for x in candidates]
    edits = [np.abs(x - target).sum() / 2.0 for x in layouts]
    hops = np.asarray(observation["network"]["hops"], dtype=float)
    hosts = np.asarray(observation["node_to_machine"])
    same = (hosts[:, None] == hosts[None, :]) & ~np.eye(len(hosts), dtype=bool)
    cross = hosts[:, None] != hosts[None, :]
    rates = np.asarray(sc.meta["rate_series"], dtype=float)
    cap = np.asarray(observation["capacity"], dtype=float)
    return {
        "trace_row": int(provenance["trace_row"]),
        "trace_offset_min": int(provenance["trace_offset_min"]),
        "trace_peak_to_mean": float(sc.meta["trace_peak_to_mean"]),
        "rho_effective": float(provenance["rho_effective"]),
        "rho_peak": float(provenance["rho_peak"]),
        "peak_tasks_per_s": float(provenance["peak_tasks_per_s"]),
        "rate_cv": float(np.std(rates) / np.mean(rates)),
        "rate_min_mean": float(np.min(rates) / np.mean(rates)),
        "rate_max_mean": float(np.max(rates) / np.mean(rates)),
        "past_workflow_rate": float(observation["workflows"][0]["rate"]),
        "recent_origins_total": hist_total,
        "recent_origin_max_share": float(hist_share.max()) if hist_total else 0.0,
        "recent_origin_active_nodes": int(np.count_nonzero(hist)),
        "queue_total": float(q.sum()),
        "queue_nodes_nonempty": int(np.count_nonzero(q.sum(axis=1))),
        "queue_by_function": q.sum(axis=0).tolist(),
        "container_idle_by_function": state_n[:, 0].tolist(),
        "container_cold_by_function": state_n[:, 1].tolist(),
        "container_busy_by_function": state_n[:, 2].tolist(),
        "target_counts": target.sum(axis=0).tolist(),
        "current_target_l1_edits": float(np.abs(current - target).sum() / 2.0),
        "candidate_count": len(layouts),
        "candidate_edits_median": float(np.median(edits)),
        "candidate_edits_max": float(np.max(edits)),
        "capacity_total": float(cap.sum()),
        "capacity_cv": float(np.std(cap) / np.mean(cap)),
        "host_count": int(len(np.unique(hosts))),
        "same_host_hops_mean": float(hops[same].mean()) if same.any() else 0.0,
        "cross_host_hops_mean": float(hops[cross].mean()) if cross.any() else 0.0,
        "network_bandwidth_mb_s": float(observation["network"]["bandwidth_mb_s"]),
        "network_propagation_s": float(observation["network"]["propagation_s"]),
    }


def describe(records):
    fields = ("trace_peak_to_mean", "rho_effective", "rho_peak", "peak_tasks_per_s",
              "rate_cv", "rate_min_mean", "rate_max_mean", "past_workflow_rate",
              "recent_origins_total", "recent_origin_max_share", "recent_origin_active_nodes",
              "queue_total", "queue_nodes_nonempty", "candidate_count",
              "candidate_edits_median", "candidate_edits_max", "capacity_total",
              "capacity_cv", "same_host_hops_mean", "cross_host_hops_mean",
              "network_bandwidth_mb_s", "network_propagation_s", "current_target_l1_edits")
    out = {}
    for app in APPS:
        out[app] = {}
        for split in ("train", "consumed_validation"):
            rows = [r for r in records if r["app"] == app and r["split"] == split]
            out[app][split] = {"n": len(rows), "features": {
                f: median_range([r["features"][f] for r in rows]) for f in fields}}
            for name in ("queue_by_function", "target_counts", "container_idle_by_function",
                         "container_cold_by_function", "container_busy_by_function"):
                matrix = np.asarray([r["features"][name] for r in rows], dtype=float)
                out[app][split][name] = {"median": np.median(matrix, axis=0).tolist(),
                                         "min": np.min(matrix, axis=0).tolist(),
                                         "max": np.max(matrix, axis=0).tolist()}
    # Standardized mean differences are descriptive effect-size summaries, not tests.
    smd = {}
    for app in APPS:
        a = [r["features"] for r in records if r["app"] == app and r["split"] == "train"]
        b = [r["features"] for r in records if r["app"] == app and r["split"] == "consumed_validation"]
        smd[app] = {}
        for f in fields:
            xa = np.asarray([x[f] for x in a], dtype=float)
            xb = np.asarray([x[f] for x in b], dtype=float)
            pooled = np.sqrt((xa.var(ddof=1) + xb.var(ddof=1)) / 2.0)
            smd[app][f] = float((xb.mean() - xa.mean()) / pooled) if pooled else 0.0
    return {"summary": out, "validation_minus_training_smd": smd}


def trace_metadata(app, seed):
    # This call constructs arrivals and a starting placement only; it runs no simulator.
    sc, _, _ = collector.make_scenario(app, seed, "medium")
    return {"app": app, "seed": int(seed), "trace_row": int(sc.meta["trace_row"]),
            "trace_offset_min": int(sc.meta["trace_offset_min"]),
            "trace_span_min": int(np.ceil(sc.duration_s / 60.0)) if hasattr(sc, "duration_s") else
                              int(np.ceil(collector.DURATION.get(app, 960.0) / 60.0))}


def scan_prior():
    names = subprocess.run(["rg", "--no-ignore", "-l", '"trace_row"', "results",
                            "--glob", "*.json"], cwd=ROOT, capture_output=True,
                           text=True, check=True).stdout.splitlines()
    out_prefix = str(OUT.relative_to(ROOT))
    prior, unreadable = set(), 0
    for name in names:
        if name == out_prefix or name.startswith(out_prefix + "/"):
            continue
        try:
            data = json.loads((ROOT / name).read_text())
        except (OSError, json.JSONDecodeError):
            unreadable += 1
            continue
        stack = [data]
        while stack:
            x = stack.pop()
            if isinstance(x, dict):
                if "trace_row" in x and "trace_offset_min" in x:
                    try:
                        prior.add((int(x["trace_row"]), int(x["trace_offset_min"])))
                    except (TypeError, ValueError):
                        pass
                stack.extend(x.values())
            elif isinstance(x, list):
                stack.extend(x)
    return len(names), prior, unreadable


def reserve_seeds():
    nfiles, prior, unreadable = scan_prior()
    accepted, scanned = [], []
    seed = RESERVE_START
    while len(accepted) < N_RESERVE and seed < RESERVE_START + 5000:
        pair = [trace_metadata(app, seed) for app in APPS]
        collisions = []
        for item in pair:
            for row, off in prior:
                if row == item["trace_row"] and abs(off - item["trace_offset_min"]) < MIN_SEPARATION_MIN:
                    collisions.append({"app": item["app"], "row": row, "offset": item["trace_offset_min"],
                                       "prior_offset": off})
            for other in accepted:
                for old in other["segments"]:
                    if old["trace_row"] == item["trace_row"] and abs(
                            old["trace_offset_min"] - item["trace_offset_min"]) < MIN_SEPARATION_MIN:
                        collisions.append({"app": item["app"], "row": item["trace_row"],
                                           "offset": item["trace_offset_min"], "reserved_seed": other["seed"],
                                           "reserved_offset": old["trace_offset_min"]})
            for old in pair:
                if old is not item and old["trace_row"] == item["trace_row"] and abs(
                        old["trace_offset_min"] - item["trace_offset_min"]) < MIN_SEPARATION_MIN:
                    collisions.append({"app": item["app"], "row": item["trace_row"],
                                       "offset": item["trace_offset_min"], "paired_app": old["app"],
                                       "paired_offset": old["trace_offset_min"]})
        scanned.append({"seed": seed, "segments": pair, "collisions": collisions})
        if not collisions:
            accepted.append({"seed": seed, "segments": pair})
        seed += 1
    if len(accepted) != N_RESERVE:
        raise RuntimeError("Could not reserve six collision-free seeds within scan range")
    return {"existing_json_files_with_trace_metadata": nfiles,
            "prior_unique_trace_row_offsets": len(prior), "unreadable_json_files": unreadable,
            "separation_min": MIN_SEPARATION_MIN, "accepted": accepted, "scanned": scanned,
            "note": "Metadata-only scenario construction; no candidate banks, labels, or simulator outcomes generated."}


def main():
    records = []
    for app in APPS:
        for split, seeds in (("train", TRAIN), ("consumed_validation", CONSUMED_VALID)):
            for seed in sorted(seeds):
                ident = f"{app}.s{seed}.medium.json"
                inp_path, prov_path = DATA / "inputs" / ident, DATA / "provenance" / ident
                inp = json.loads(inp_path.read_text())
                prov = json.loads(prov_path.read_text())
                # Reconstruct only the deterministic arrival-rate series and trace metadata.
                sc, _, _ = collector.make_scenario(app, seed, "medium")
                rec = {"app": app, "seed": seed, "split": split,
                       "trace_row": int(prov["trace_row"]),
                       "trace_offset_min": int(prov["trace_offset_min"]),
                       "features": features(inp["observation"], prov, inp["candidates"], sc)}
                records.append(rec)
    reservation = reserve_seeds()
    result = {"protocol": "descriptive pre-decision features only; no labels/predictions/full-run outcomes read",
              "source": str(DATA.relative_to(ROOT)), "n_records": len(records),
              "records": records, **describe(records), "fresh_validation_reservation": reservation}
    OUT.write_text(json.dumps(result, indent=2, allow_nan=False))
    print(json.dumps({"n_records": len(records), "groups": {
        app: {split: result["summary"][app][split]["n"]
              for split in ("train", "consumed_validation")} for app in APPS},
        "smd": result["validation_minus_training_smd"],
        "reserved_seeds": [x["seed"] for x in reservation["accepted"]],
        "scanned": len(reservation["scanned"]), "prior_files": reservation["existing_json_files_with_trace_metadata"],
        "output": str(OUT)}, indent=2))


if __name__ == "__main__":
    main()
