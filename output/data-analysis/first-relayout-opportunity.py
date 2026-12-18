"""Audit saved first scheduled re-layout outcomes. Never reads evaluation banks."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path
from statistics import geometric_mean
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BANK = ROOT / "results/host-network/outcome-window-study"
OUT = ROOT / "output/data-analysis/first-relayout-opportunity"
WORKLOADS = ("map-reduce", "vid", "ml", "excamera")
SPLITS = ("training", "validation")


def check_and_measure(path):
    data = json.loads(path.read_text())
    bank = data["bank"]
    prov = bank["provenance"]
    ref = json.loads(Path(str(path).replace(".d1.json", ".reference.json")).read_text())
    candidates = {c["id"]: c for c in bank["candidates"]}
    outcomes = {o["candidate_id"]: o for o in data["outcomes"]}
    if len(candidates) != len(bank["candidates"]) or len(outcomes) != len(data["outcomes"]):
        raise ValueError("duplicate candidate or outcome")
    if set(candidates) != set(outcomes) or "f7" not in candidates[0]["sources"]:
        raise ValueError("missing outcome or F7 candidate")
    current, target = np.asarray(bank["current"]), np.asarray(bank["target"])
    weights = np.asarray(prov["weights"])
    capacity = np.asarray(bank["observation"]["capacity"])
    if not np.array_equal(np.asarray(candidates[0]["layout"]), target):
        raise ValueError("F7 layout differs from target")
    seen_layouts = set()
    for candidate in candidates.values():
        layout = np.asarray(candidate["layout"])
        if (layout.shape != target.shape or (layout < 0).any() or
                not np.array_equal(layout, np.rint(layout)) or
                not np.array_equal(layout.sum(0), target.sum(0)) or
                (layout @ weights > capacity + 1e-9).any() or
                any(np.maximum(sign * (layout-current), 0).sum() !=
                    np.maximum(sign * (target-current), 0).sum() for sign in (-1, 1))):
            raise ValueError("candidate violates count, capacity or change constraints")
        key = layout.tobytes()
        if key in seen_layouts:
            raise ValueError("duplicate layout")
        seen_layouts.add(key)
    native = outcomes[0]["metrics"]
    if (native["event_hash"] != ref["event_hash"] or
            bank["arrival_hash"] != ref["arrival_hash"] or
            outcomes[0]["completed_ids_sha256"] != ref["cohort_hash"] or
            native["n_completed"] != ref["completed"] or
            not math.isclose(native["p99_makespan"], ref["p99_s"], rel_tol=1e-10, abs_tol=1e-10)):
        raise ValueError("native reference parity mismatch")
    base = native["p99_makespan"]
    if not math.isfinite(base) or base <= 0:
        raise ValueError("invalid native P99")
    for cid, outcome in outcomes.items():
        m = outcome["metrics"]
        if (not outcome["eligible_for_training"] or
                m["n_arrived"] != ref["completed"] or
                m["n_completed"] != ref["completed"] or m["n_unfinished"] != 0 or
                outcome["completed_ids_sha256"] != ref["cohort_hash"] or
                not isinstance(m["p99_makespan"], (float, int)) or
                not math.isfinite(m["p99_makespan"]) or m["p99_makespan"] <= 0):
            raise ValueError(f"incomplete or invalid candidate {cid}")
        if not np.array_equal(outcome["applied_counts"], target.sum(0)):
            raise ValueError(f"applied function counts differ for candidate {cid}")
    best = min(outcomes, key=lambda i: (outcomes[i]["metrics"]["p99_makespan"], i != 0, i))
    p99 = outcomes[best]["metrics"]["p99_makespan"]
    gain = (base - p99) / base
    return dict(split=path.parent.name, workload=prov["app"].split(".", 1)[-1], seed=prov["seed"],
                row=prov["trace_row"], demand=prov["demand"], candidates=len(candidates),
                f7_p99_s=base, best_p99_s=p99, best_id=best,
                best_sources="|".join(candidates[best]["sources"]),
                saved_s=base-p99, gain_pct=100*gain, material=int(gain >= .02),
                f7_tie=int(math.isclose(base, p99, rel_tol=1e-12, abs_tol=1e-12)),
                alternative_harms=sum(o["metrics"]["p99_makespan"] >= 1.02*base
                                      for i, o in outcomes.items() if i != 0))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    rows, invalid = [], []
    for split in SPLITS:
        paths = sorted((BANK / split).glob("*.d1.json"))
        for path in paths:
            try:
                row = check_and_measure(path)
                if row["workload"] not in WORKLOADS:
                    raise ValueError("unknown workload")
                rows.append(row)
            except (KeyError, ValueError, TypeError, OSError) as exc:
                invalid.append(dict(file=str(path.relative_to(ROOT)), error=str(exc)))
    summaries = []
    for workload in WORKLOADS:
        groups = {}
        for split in SPLITS:
            subset = [r for r in rows if r["workload"] == workload and r["split"] == split]
            wins = [r for r in subset if r["material"]]
            groups[split] = dict(valid=len(subset), distinct_rows=len({r["row"] for r in subset}),
                opportunities=len(wins), winning_rows=len({r["row"] for r in wins}),
                winning_demands=dict(Counter(r["demand"] for r in wins)),
                candidates=sum(r["candidates"] for r in subset),
                f7_ties=sum(r["f7_tie"] for r in subset),
                harmful_alternatives=sum(r["alternative_harms"] for r in subset),
                geometric_gain_pct=(100*(1-geometric_mean(r["best_p99_s"]/r["f7_p99_s"]
                                                     for r in subset)) if subset else None))
        tr, va = groups["training"], groups["validation"]
        if tr["valid"] != 24 or va["valid"] != 8 or tr["distinct_rows"] != 24 or va["distinct_rows"] != 8:
            gate = "UNASSESSED"
        elif (tr["winning_rows"] >= 3 and len(tr["winning_demands"]) >= 2
              and va["winning_rows"] >= 3):
            gate = "PASS"
        else:
            gate = "FAIL"
        summaries.append(dict(workload=workload, gate=gate, **groups))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "summary.json").write_text(json.dumps(
        dict(summaries=summaries, invalid=invalid), indent=2) + "\n")
    if rows:
        with (args.out / "windows.csv").open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    print(json.dumps(dict(summaries=summaries, invalid_count=len(invalid)), indent=2))


if __name__ == "__main__":
    main()
