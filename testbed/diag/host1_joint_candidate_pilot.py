"""Evaluate joint locality candidates on saved training-only decision states."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
from pathlib import Path
import signal
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.host1_joint_candidates import generate
from testbed.diag.host1_outcome_labels import simulate_candidate

APPS = ("650.vid", "660.map-reduce")
SEEDS = (421, 422, 423)
LEVELS = ("low", "medium", "high")
BASE = ROOT / "results/host-network/outcome-labels/cells"
OUT = ROOT / "results/host-network/joint-candidate-pilot"
BANKS = OUT / "banks"


def prepare(app, seed, level, banks):
    ident = f"{app}.s{seed}.{level}"
    banks.mkdir(parents=True, exist_ok=True)
    path = banks / f"{ident}.json"
    if path.exists():
        return json.loads(path.read_text())
    source = BASE / f"{ident}.json"
    raw = source.read_bytes()
    bank = json.loads(raw)
    if bank["provenance"]["split"] != "train":
        raise ValueError("Pilot must use training development traces")
    candidates, attempts = generate(bank["observation"], bank["candidates"])
    data = {"condition": ident, "source_bank_sha256": hashlib.sha256(raw).hexdigest(),
            "arrival_hash": bank["arrival_hash"], "decision_hash": bank["decision_hash"],
            "candidates": candidates, "attempts": attempts}
    temp = banks / f"{ident}.tmp"
    temp.write_text(json.dumps(data, allow_nan=False))
    temp.replace(path)
    print(f"prepared {ident}: {len(candidates)} new candidates", flush=True)
    return data


def run(app, seed, level, out, banks=BANKS):
    signal.alarm(2700)
    out.mkdir(parents=True, exist_ok=True)
    ident = f"{app}.s{seed}.{level}"
    final, partial = out / f"{ident}.json", out / f"{ident}.part.json"
    if final.exists():
        return json.loads(final.read_text())
    raw = (BASE / f"{ident}.json").read_bytes()
    bank = json.loads(raw)
    frozen = json.loads((banks / f"{ident}.json").read_text())
    if (frozen["condition"] != ident or frozen["source_bank_sha256"] != hashlib.sha256(raw).hexdigest()
            or frozen["arrival_hash"] != bank["arrival_hash"] or frozen["decision_hash"] != bank["decision_hash"]):
        raise ValueError("Frozen candidate bank mismatch")
    if bank["provenance"]["split"] != "train":
        raise ValueError("Pilot must use training development traces")
    baseline = next(row for row in bank["outcomes"] if row["candidate_id"] == 0)
    if not baseline["eligible_for_training"]:
        raise ValueError("F7 baseline is incomplete")
    if partial.exists():
        data = json.loads(partial.read_text())
        if data["condition"] != ident or data["arrival_hash"] != bank["arrival_hash"]:
            raise ValueError("Partial data mismatch")
    else:
        candidates, attempts = frozen["candidates"], frozen["attempts"]
        data = {"condition": ident, "provenance": bank["provenance"],
                "arrival_hash": bank["arrival_hash"], "decision_hash": bank["decision_hash"],
                "observation": bank["observation"], "f7_outcome": baseline,
                "candidates": candidates, "attempts": attempts, "outcomes": []}
        partial.write_text(json.dumps(data, allow_nan=False))
    for candidate in data["candidates"]:
        if any(result["candidate_id"] == candidate["id"] for result in data["outcomes"]):
            continue
        result = simulate_candidate(app, seed, level, bank, candidate)
        data["outcomes"].append(result)
        temp = out / f"{ident}.tmp.json"
        temp.write_text(json.dumps(data, allow_nan=False))
        temp.replace(partial)
        print(f"{ident} candidate {candidate['id']} completed="
              f"{result['metrics']['n_completed']}/{result['metrics']['n_arrived']}", flush=True)
    partial.replace(final)
    signal.alarm(0)
    return data


def report(out):
    conditions = [(app, seed, level) for app in APPS for seed in SEEDS for level in LEVELS]
    paths = [out / f"{app}.s{seed}.{level}.json" for app, seed, level in conditions]
    completed = [json.loads(path.read_text()) for path in paths if path.exists()]
    lines = ["# Joint locality candidate pilot", "",
             f"{len(completed)}/{len(conditions)} conditions completed. Training development seeds 421–423; "
             "validation traces and existing checkpoints remain untouched. Each F7 baseline is the stored matched full run.",
             "", "| Workflow | Conditions | Solver attempts | New layouts | Complete | Cross-host lower | "
             "Cross-host lower with mean and P99 within 2% |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    totals = []
    for app in APPS:
        rows = [d for d in completed if d["provenance"]["app"] == app]
        attempts = sum(len(d["attempts"]) for d in rows)
        outputs = sum(len(d["outcomes"]) for d in rows)
        complete = better = tradeoff = conditions_with_tradeoff = 0
        for d in rows:
            base = d["f7_outcome"]
            condition_has_tradeoff = False
            for result in d["outcomes"]:
                if not result["eligible_for_training"]:
                    continue
                complete += 1
                saves = result["resources"]["cross_host_mb"] < base["resources"]["cross_host_mb"] - 1e-6
                good = (result["metrics"]["avg_makespan"] <= 1.02 * base["metrics"]["avg_makespan"]
                        and result["metrics"]["p99_makespan"] <= 1.02 * base["metrics"]["p99_makespan"])
                better += int(saves)
                tradeoff += int(saves and good)
                condition_has_tradeoff |= saves and good
            conditions_with_tradeoff += int(condition_has_tradeoff)
        lines.append(f"| {app} | {len(rows)}/9 | {attempts} | {outputs} | {complete} | {better} | {tradeoff} |")
        totals.append({"app": app, "conditions": len(rows), "attempts": attempts,
                       "candidates": outputs, "complete": complete, "cross_lower": better,
                       "cross_lower_latency_within_2pct": tradeoff,
                       "conditions_with_tradeoff": conditions_with_tradeoff})
    lines += ["", "## Solver coverage and condition-level opportunity", "",
              "| Workflow | First-stage not proven optimal | Second-stage not proven optimal | "
              "Conditions with at least one candidate meeting the trade-off |", "|---|---:|---:|---:|"]
    for app, totals_row in zip(APPS, totals):
        attempts = [attempt for d in completed if d["provenance"]["app"] == app for attempt in d["attempts"]]
        first = sum(attempt["first_status"] != 0 for attempt in attempts)
        second = sum(attempt["first_status"] == 0 and attempt["second_status"] not in (None, 0) for attempt in attempts)
        lines.append(f"| {app} | {first} | {second} | {totals_row['conditions_with_tradeoff']}/9 |")
    lines += ["", "The condition-level count is hindsight: it asks whether any measured candidate met the criterion. "
              "No online scorer chose these candidates. Solver status 1 indicates a search limit; these attempts "
              "returned F7 as a fallback rather than an unproven layout."]
    lines += ["", "## Per-candidate outcomes", "",
              "| Condition | Pair | Grouping | Mean s, F7 → candidate | P50 s, F7 → candidate | P99 s, F7 → candidate | "
              "Cross-host MB, F7 → candidate | Relocation MB, F7 → candidate | Completed / arrived |",
              "|---|---|---|---|---|---|---|---|---|"]
    for d in completed:
        base = d["f7_outcome"]
        lookup = {c["id"]: c for c in d["candidates"]}
        for result in d["outcomes"]:
            candidate = lookup[result["candidate_id"]]
            bm, rm = base["metrics"], result["metrics"]
            br, rr = base["resources"], result["resources"]
            def value(v, places=3):
                return "n/a" if v is None else f"{v:,.{places}f}"
            lines.append(f"| {d['condition']} | {candidate['source']['pair']} | {candidate['source']['granularity']} "
                         f"| {value(bm['avg_makespan'])} → {value(rm['avg_makespan'])} "
                         f"| {value(bm['p50_makespan'])} → {value(rm['p50_makespan'])} "
                         f"| {value(bm['p99_makespan'])} → {value(rm['p99_makespan'])} "
                         f"| {value(br['cross_host_mb'],1)} → {value(rr['cross_host_mb'],1)} "
                         f"| {value(br['relocated_mb'],1)} → {value(rr['relocated_mb'],1)} "
                         f"| {rm['n_completed']} / {rm['n_arrived']} |")
    lines += ["", "## Other transfer and resource outcomes", "",
              "| Condition | Candidate | Same-node handoff MB, F7 → candidate | Same-host MB, F7 → candidate | "
              "Window cold starts, F7 → candidate | Creations including initial, F7 → candidate | "
              "Provisioned container-seconds, F7 → candidate |",
              "|---|---:|---|---|---|---|---|"]
    for d in completed:
        base = d["f7_outcome"]
        for result in d["outcomes"]:
            br, rr = base["resources"], result["resources"]
            lines.append(f"| {d['condition']} | {result['candidate_id']} "
                         f"| {base['same_node_handoff_mb']:,.1f} → {result['same_node_handoff_mb']:,.1f} "
                         f"| {br['same_host_mb']:,.1f} → {rr['same_host_mb']:,.1f} "
                         f"| {base['metrics']['cold_starts']} → {result['metrics']['cold_starts']} "
                         f"| {base['creations_including_initial']} → {result['creations_including_initial']} "
                         f"| {br['provisioned_container_s']:,.1f} → {rr['provisioned_container_s']:,.1f} |")
    lines += ["", "The overlap objective uses only known workflow edges and the saved first-decision state. "
              "Full-run measured outcomes follow F7 routing and later F7 decisions on each candidate's own trajectory. "
              "The 2% criterion is descriptive, and the sample consists of correlated candidates within three development traces.",
              "", "At the first decision each alternative matches F7's function counts, weighted node capacities, "
              "total additions and total removals. Later decisions and realized cold starts or relocation may differ. "
              "Inputs and labels are stored in separate directories with matching condition filenames. "
              "Input candidate 0 is F7; paired_against_f7 in the label file provides full-run differences and eligibility masks.",
              "", "HOST-1 omits contention, controller wall time is not charged to simulated makespan, "
              "and high ML/MapReduce demand may exceed the physical testbed cap. "
              "P99 and mean include completed requests; any unfinished requests are visible in the cell files. "
              "The original input/label dataset and all checkpoints remain unchanged."]
    (out / "report.md").write_text("\n".join(lines) + "\n")
    (out / "summary.json").write_text(json.dumps(totals, indent=2))
    print("\n".join(lines[:10]), flush=True)
    return len(completed) == len(conditions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--app", choices=APPS)
    parser.add_argument("--seed", type=int, choices=SEEDS)
    parser.add_argument("--level", choices=LEVELS)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--banks", type=Path, default=BANKS)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.prepare:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(prepare, app, seed, level, args.banks)
                       for app in APPS for seed in SEEDS for level in LEVELS]
            for future in as_completed(futures):
                future.result()
    elif args.report:
        if not report(args.out):
            raise SystemExit(1)
    elif args.app and args.seed and args.level:
        run(args.app, args.seed, args.level, args.out, args.banks)
    else:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(run, app, seed, level, args.out, args.banks)
                       for app in APPS for seed in SEEDS for level in LEVELS]
            for future in as_completed(futures):
                future.result()
        if not report(args.out):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
