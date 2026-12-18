"""Collect and score the fixed 12-row exploratory test. No fitting."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from statistics import geometric_mean

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.outcome_window_replay import parity, run_state
from testbed.diag import host1_outcome_labels as old
import numpy as np
import torch

spec = importlib.util.spec_from_file_location("ranking", ROOT / "output/data-analysis/feature-matched-ranking.py")
ranking = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ranking)
OUT = ROOT / "output/data-analysis/feature-matched-fresh-ranking"
CHECKPOINT = ranking.OUT


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def frozen_inputs():
    from dfps.traces import load_counts
    counts = load_counts("F1", "dev").astype(float)
    reservation = json.loads((OUT/"reservation.json").read_text())
    if reservation["source_cache_sha256"] != sha(ROOT/"data/traces_cache/F1_dev_top200_devsel.npy"):
        raise ValueError("Source cache changed")
    for row in reservation["rows"]:
        n, off = row["trace_row"], row["trace_offset_min"]
        values = counts[n, off:off+16].astype("<f8").tobytes()
        if hashlib.sha256(values).hexdigest() != row["source_slice_sha256"]:
            raise ValueError("Source slice mismatch")
    checkpoint_freeze = json.loads((CHECKPOINT/"checkpoint-freeze.json").read_text())
    for name, digest in checkpoint_freeze.items():
        if sha(CHECKPOINT/name) != digest:
            raise ValueError(f"Checkpoint artifact changed {name}")
    files = ("dfps/hsp.py", "testbed/diag/hsp_imitation.py", "testbed/diag/outcome_window_train.py",
             "testbed/diag/host1_outcome_labels.py", "testbed/diag/host1_joint_retention.py",
             "testbed/diag/outcome_window_replay.py", "testbed/sebs_scenario.py", "dfps/sim.py",
             "dfps/o3s.py", "dfps/network.py", "dfps/traces.py", "output/data-analysis/feature-matched-ranking.py")
    return dict(reservation_sha256=sha(OUT/"reservation.json"), runner_sha256=sha(Path(__file__)),
                registration_sha256=sha(ROOT/"knowledge/synthesis/feature-matched-fresh-ranking-registration.md"),
                code={f:sha(ROOT/f) for f in files}, checkpoints=checkpoint_freeze)


def collect(row):
    root = OUT/"banks"
    root.mkdir(exist_ok=True)
    ref = root/f"{row['seed']}.reference.json"
    dest = root/f"{row['seed']}.d1.json"
    if dest.exists() and ref.exists():
        return row["seed"]
    if not ref.exists():
        write(ref, parity("660.map-reduce", row))
    run_state("660.map-reduce", row, 1, dest, json.loads(ref.read_text()))
    return row["seed"]


def evaluate(rows):
    torch.set_num_threads(1)
    model = ranking.FeatureGraphSet()
    cp = torch.load(CHECKPOINT/"selected.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(cp["state"])
    ridge = {k:np.asarray(v) for k,v in json.loads((CHECKPOINT/"ridge.json").read_text()).items()}
    output = []
    with torch.inference_mode():
        model.eval()
        for row in rows:
            path = OUT/"banks"/f"{row['seed']}.d1.json"
            ref = json.loads(path.with_name(f"{row['seed']}.reference.json").read_text())
            data = json.loads(path.read_text())
            bank = data["bank"]
            candidates = bank["candidates"]
            outcomes = {o["candidate_id"]:o for o in data["outcomes"]}
            base = outcomes[0]["metrics"]["p99_makespan"]
            if (outcomes[0]["metrics"]["event_hash"] != ref["event_hash"] or
                    bank["arrival_hash"] != ref["arrival_hash"] or
                    outcomes[0]["completed_ids_sha256"] != ref["cohort_hash"]):
                raise ValueError("Reference mismatch")
            if set(outcomes) != {c["id"] for c in candidates}:
                raise ValueError("Missing candidate")
            for o in outcomes.values():
                if not o["eligible_for_training"] or o["completed_ids_sha256"] != ref["cohort_hash"]:
                    raise ValueError("Incomplete cohort")
            layouts = [c["layout"] for c in candidates]
            x = ranking.linear_features(bank["observation"], layouts)
            z = (x-ridge["mean"])/ridge["std"]
            gs = model(ranking.candidate_features(bank["observation"], layouts),
                       torch.tensor(z, dtype=torch.float32)).numpy()
            rs = z @ ridge["beta"] + ridge["intercept"]
            if not np.isfinite(gs).all() or not np.isfinite(rs).all():
                raise ValueError("Nonfinite score")
            gi, ri = int(gs.argmin()), int(rs.argmin())
            y = np.array([outcomes[c["id"]]["metrics"]["p99_makespan"] for c in candidates])
            output.append(dict(row=row["trace_row"], seed=row["seed"], demand=row["demand"],
                f7_s=base, best_s=float(y.min()), graph_id=candidates[gi]["id"], ridge_id=candidates[ri]["id"],
                graph_s=float(y[gi]), ridge_s=float(y[ri]), graph_regret_s=float(y[gi]-y.min()),
                ridge_regret_s=float(y[ri]-y.min())))
    diff = np.array([r["graph_s"]-r["ridge_s"] for r in output])
    logs = np.log([r["graph_s"]/r["ridge_s"] for r in output])
    rng = np.random.default_rng(20261217)
    boot = np.exp(logs[rng.integers(0, len(logs), size=(20000, len(logs)))].mean(axis=1))
    result = dict(n=len(output), strict_wins=int(sum(diff < -1e-10)),
                  ties=int(sum(abs(diff) <= 1e-10)), losses=int(sum(diff > 1e-10)),
                  graph_to_ridge_geometric_ratio=float(np.exp(logs.mean())),
                  descriptive_bootstrap_95ci=np.quantile(boot,[.025,.975]).tolist(),
                  gate="PASS" if sum(diff < -1e-10) >= 8 else "FAIL",
                  provenance="Limited, exploratory. Unresolved historical rowless outcomes may overlap.")
    for name in ("graph", "ridge"):
        ratios = [r[name+"_s"]/r["f7_s"] for r in output]
        result[name] = dict(geometric_gain_vs_f7_pct=100*(1-geometric_mean(ratios)),
            wins=sum(v <= .98 for v in ratios), harms=sum(v >= 1.02 for v in ratios),
            largest_regression_pct=100*(max(ratios)-1),
            mean_regret_s=float(np.mean([r[name+"_regret_s"] for r in output])))
    write(OUT/"metrics.json", result)
    with (OUT/"windows.csv").open("w", newline="") as stream:
        writer=csv.DictWriter(stream, fieldnames=list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode", choices=("freeze", "parity", "collect", "score"))
    parser.add_argument("--workers", type=int, default=4)
    args=parser.parse_args()
    protocol=frozen_inputs()
    freeze=OUT/"run-freeze.json"
    if args.mode=="freeze":
        if freeze.exists():
            raise ValueError("Already frozen")
        write(freeze, protocol)
        print("Frozen", sha(freeze))
        return
    if json.loads(freeze.read_text()) != protocol:
        raise ValueError("Frozen inputs changed")
    if args.mode=="parity":
        oldref=ROOT/"results/host-network/outcome-window-study/training/660.map-reduce.s12100.reference.json"
        oldbank=ROOT/"results/host-network/outcome-window-study/training/660.map-reduce.s12100.d1.json"
        p=json.loads(oldbank.read_text())["bank"]["provenance"]
        window=dict(seed=p["seed"], demand=p["demand"], trace_row=p["trace_row"],
                    trace_offset_min=p["trace_offset_min"])
        actual=parity("660.map-reduce", window)
        expected=json.loads(oldref.read_text())
        for key in ("event_hash", "arrival_hash", "cohort_hash", "metrics"):
            if actual[key] != expected[key]:
                raise ValueError(f"Consumed reference parity mismatch {key}")
        write(OUT/"parity.json", dict(status="passed", reference=actual))
        print("Consumed F7 parity passed", flush=True)
        return
    if not (OUT/"parity.json").exists():
        raise ValueError("Parity required")
    rows=json.loads((OUT/"reservation.json").read_text())["rows"]
    if len(rows)!=12 or len({r["trace_row"] for r in rows})!=12:
        raise ValueError("Invalid reservation")
    if args.mode=="collect":
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            jobs=[pool.submit(collect, row) for row in rows]
            for job in as_completed(jobs):
                print("Completed", job.result(), flush=True)
    else:
        if (OUT/"metrics.json").exists():
            raise ValueError("Already scored")
        if not all((OUT/"banks"/f"{r['seed']}.d1.json").exists() for r in rows):
            raise ValueError("Incomplete collection")
        evaluate(rows)


if __name__=="__main__":
    main()
