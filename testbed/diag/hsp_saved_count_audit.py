"""Re-audit direct count packing against saved graph/set sensitivity decisions."""
import argparse
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario
from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator


def audit(data_root, profile):
    files = sorted(p for group in ("load", "nodes", "cold")
                   for p in (data_root / group).rglob("*.graph_set.json"))
    vectors = {}
    scenario_cache = {}
    for path in files:
        row = json.loads(path.read_text())
        sens = row.get("sensitivity", {})
        app, seed = row["app"], int(row["seed"])
        nodes = int(sens.get("nodes", row["scenario"].get("ne", 10)))
        rho = float(sens.get("rho_nominal", row["scenario"].get("rho", 0.5)))
        cap = float(sens.get("peak_tasks_cap", 300.0))
        duration = float(row["scenario"].get("duration_s", 960.0))
        scenario_key = (app, seed, nodes, rho, duration, cap)
        if scenario_key not in scenario_cache:
            scenario_cache[scenario_key], _ = sebs_scenario.build(
                seed, apps=[app], rho=rho, ne=nodes, duration_s=duration,
                arrivals="azure", weights="memory", peak_tasks_cap=cap,
                network_model="HOST-1", network_profile=str(profile))
        sc = scenario_cache[scenario_key]
        for decision in row.get("decisions", []):
            requested = tuple(map(int, decision["requested"]))
            saved = tuple(map(int, decision["feasible_counts"]))
            rec = decision.get("allocator_detail", {}).get("count_reconciliation", {})
            key = (app, seed, nodes, requested)
            item = vectors.setdefault(key, {
                "app": app, "seed": seed, "nodes": nodes,
                "requested": requested, "saved": saved,
                "status": rec.get("solver_status"),
                "capacities": np.asarray(sc.ecc, dtype=float),
                "weights": np.asarray(sc.fw, dtype=float),
                "sources": 0,
            })
            if item["saved"] != saved:
                raise AssertionError(f"saved counts differ for repeated vector {key}")
            item["sources"] += 1

    results = []
    started = time.perf_counter()
    for index, item in enumerate(vectors.values(), 1):
        t0 = time.perf_counter()
        counts, layout, info = CompleteLayoutAllocator._reconcile_counts_milp_free(
            item["capacities"], item["weights"], item["requested"])
        elapsed = time.perf_counter() - t0
        if not np.array_equal(layout.sum(axis=0), counts):
            raise AssertionError("output counts do not match layout")
        if (layout @ item["weights"] > item["capacities"] + 1e-8).any():
            raise AssertionError("packer produced an over-capacity node")
        results.append({
            **{k: item[k] for k in ("app", "seed", "nodes", "sources", "status")},
            "requested": list(item["requested"]), "saved": list(item["saved"]),
            "direct": counts.tolist(), "requested_drop": int(sum(item["requested"]) - sum(counts)),
            "saved_gap": int(sum(item["saved"]) - sum(counts)),
            "exact_saved_counts": bool(np.array_equal(counts, item["saved"])),
            "method": info["packing_method"], "seconds": elapsed,
        })
        if index % 5 == 0 or index == len(vectors):
            print(f"audited {index}/{len(vectors)} vectors", flush=True)

    times = np.asarray([r["seconds"] for r in results], dtype=float)
    summary = {
        "files": len(files), "unique_vectors": len(results),
        "all_layouts_valid": True,
        "exact_saved_count_vectors": sum(r["exact_saved_counts"] for r in results),
        "vectors_with_any_gap_to_saved": sum(r["saved_gap"] > 0 for r in results),
        "total_requested_replicas": sum(sum(r["requested"]) for r in results),
        "total_saved_replicas": sum(sum(r["saved"]) for r in results),
        "total_direct_replicas": sum(sum(r["direct"]) for r in results),
        "total_reduction_vs_saved": sum(r["saved_gap"] for r in results),
        "max_gap_vs_saved": max(r["saved_gap"] for r in results),
        "vectors_by_saved_solver_status": {
            str(status): sum(r["status"] == status for r in results)
            for status in sorted({r["status"] for r in results}, key=lambda x: str(x))
        },
        "time_total_s": float(times.sum()),
        "time_mean_s": float(times.mean()),
        "time_median_s": float(np.median(times)),
        "time_p95_s": float(np.percentile(times, 95)),
        "wall_total_s": time.perf_counter() - started,
        "by_app": {},
    }
    for app in sorted({r["app"] for r in results}):
        subset = [r for r in results if r["app"] == app]
        summary["by_app"][app] = {
            "vectors": len(subset),
            "exact_saved": sum(r["exact_saved_counts"] for r in subset),
            "with_gap": sum(r["saved_gap"] > 0 for r in subset),
            "saved_gap_replicas": sum(r["saved_gap"] for r in subset),
            "max_gap": max(r["saved_gap"] for r in subset),
            "mean_ms": 1000 * float(np.mean([r["seconds"] for r in subset])),
        }
    return summary, results


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path,
                        default=ROOT / "results/host-network/transformer-sensitivity")
    parser.add_argument("--profile", type=Path,
                        default=ROOT / "testbed/network_profiles/host1-lan-120.json")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    summary, results = audit(args.data, args.profile)
    print(json.dumps({"summary": summary, "vectors": results}, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"summary": summary, "vectors": results}, indent=2) + "\n")


if __name__ == "__main__":
    main()
