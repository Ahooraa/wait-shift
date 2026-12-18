"""Evaluate the original frozen selectors on first-decision saved banks only."""
import hashlib
import importlib.util
import json
import sys
import csv
from pathlib import Path
from statistics import geometric_mean

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.hsp import CandidatePlacementScorer
from testbed.diag.hsp_imitation import candidate_features
from testbed.diag.outcome_window_train import linear_features

BASE = ROOT / "results/host-network/outcome-window-study"
OUT = ROOT / "output/data-analysis/first-relayout-selectors"
spec = importlib.util.spec_from_file_location("bank_audit", ROOT / "output/data-analysis/first-relayout-opportunity.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def classify(value, reference):
    change = value / reference - 1
    return "win" if change <= -.02 else "harm" if change >= .02 else "near_tie"


def main():
    frozen = json.loads((BASE / "models/freeze.json").read_text())["artifacts"]

    def verify(path):
        name = str(path.relative_to(ROOT))
        if frozen.get(name) != digest(path):
            raise ValueError(f"Frozen artifact mismatch: {name}")

    for name in ("dfps/hsp.py", "testbed/diag/hsp_imitation.py",
                 "testbed/diag/outcome_window_train.py"):
        verify(ROOT / name)
    for name in ("graph-set.pt", "ridge.json"):
        verify(BASE / "models" / name)
    torch.set_num_threads(1)
    ckpt = torch.load(BASE / "models/graph-set.pt", map_location="cpu", weights_only=True)
    graph = CandidatePlacementScorer(width=ckpt["width"])
    graph.load_state_dict(ckpt["model"])
    graph.eval()
    ridge = json.loads((BASE / "models/ridge.json").read_text())
    mean, std, beta = (np.asarray(ridge[k]) for k in ("mean", "std", "beta"))
    records = []
    for split, expected in (("training", 24), ("validation", 8)):
        for app in ("map-reduce", "excamera"):
            paths = [p for p in sorted((BASE / split).glob("*.d1.json"))
                     if p.name.split(".")[1] == app]
            if len(paths) != expected:
                raise ValueError(f"Unexpected bank count {split} {app}")
            for path in paths:
                verify(path)
                verify(Path(str(path).replace(".d1.json", ".reference.json")))
                audit.check_and_measure(path)
                data = json.loads(path.read_text())
                b = data["bank"]
                candidates = b["candidates"]
                layouts = [c["layout"] for c in candidates]
                outcomes = {o["candidate_id"]: o["metrics"]["p99_makespan"] for o in data["outcomes"]}
                y = np.asarray([outcomes[c["id"]] for c in candidates])
                with torch.inference_mode():
                    gs = graph(candidate_features(b["observation"], layouts))[:, 1].numpy()
                rs = ((linear_features(b["observation"], layouts) - mean) / std) @ beta + ridge["intercept"]
                if not np.isfinite(gs).all() or not np.isfinite(rs).all():
                    raise ValueError(f"Nonfinite scores {path}")
                gi, ri = int(np.argmin(gs)), int(np.argmin(rs))
                base, best = outcomes[0], float(y.min())
                records.append(dict(split=split, workload=app, row=b["provenance"]["trace_row"],
                    seed=b["provenance"]["seed"], demand=b["provenance"]["demand"],
                    candidates=len(y), f7_s=base, best_s=best, opportunity=int(best <= .98*base),
                    graph_id=candidates[gi]["id"], ridge_id=candidates[ri]["id"],
                    graph_s=float(y[gi]), ridge_s=float(y[ri]),
                    graph_class=classify(y[gi], base), ridge_class=classify(y[ri], base),
                    graph_regret_s=float(y[gi]-best), ridge_regret_s=float(y[ri]-best),
                    graph_best=int(np.isclose(y[gi], best, rtol=1e-10, atol=1e-10)),
                    ridge_best=int(np.isclose(y[ri], best, rtol=1e-10, atol=1e-10))))
    summaries = []
    rng = np.random.default_rng(20261217)
    for split in ("training", "validation"):
        for app in ("map-reduce", "excamera"):
            rows = [r for r in records if r["split"] == split and r["workload"] == app]
            if len({r["row"] for r in rows}) != len(rows):
                raise ValueError("Repeated source row requires grouped resampling")
            summary = dict(split=split, workload=app, n=len(rows),
                           opportunities=sum(r["opportunity"] for r in rows))
            for model in ("graph", "ridge"):
                ratios = [r[model+"_s"]/r["f7_s"] for r in rows]
                summary[model] = dict(geometric_gain_pct=100*(1-geometric_mean(ratios)),
                    mean_regret_s=float(np.mean([r[model+"_regret_s"] for r in rows])),
                    best=sum(r[model+"_best"] for r in rows),
                    f7_choices=sum(r[model+"_id"] == 0 for r in rows),
                    missed_opportunities=sum(r["opportunity"] and r[model+"_class"] != "win" for r in rows),
                    **{label:sum(r[model+"_class"] == label for r in rows) for label in ("win","near_tie","harm")})
            logs = np.log([r["graph_s"]/r["ridge_s"] for r in rows])
            boot = np.exp(logs[rng.integers(0, len(rows), size=(20000, len(rows)))].mean(axis=1))
            summary["graph_vs_ridge"] = dict(geometric_ratio=float(np.exp(logs.mean())),
                descriptive_95ci=np.quantile(boot, [.025,.975]).tolist(),
                lower=int(sum(x < -1e-10 for x in logs)), higher=int(sum(x > 1e-10 for x in logs)),
                equal=int(sum(abs(x) <= 1e-10 for x in logs)))
            summaries.append(summary)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/"summary.json").write_text(json.dumps(summaries, indent=2)+"\n")
    with (OUT/"windows.csv").open("w", newline="") as stream:
        writer=csv.DictWriter(stream, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    print(json.dumps(summaries, indent=2))


if __name__ == "__main__":
    main()
