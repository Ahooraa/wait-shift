"""Exploratory abstention check on the frozen 12-row candidate bank."""
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np
from scipy.stats import pearsonr, spearmanr
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
source = ROOT / "output/data-analysis/feature-matched-ranking.py"
spec = importlib.util.spec_from_file_location("ranking", source)
ranking = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ranking)
BASE = ROOT / "output/data-analysis/feature-matched-fresh-ranking"
OUT = ROOT / "output/data-analysis/placement-abstention"
REG = ROOT / "knowledge/synthesis/placement-abstention-test.md"
THRESHOLDS = (1, 3, 5, 10)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n")


def freeze_inputs():
    checkpoint = ranking.OUT
    for name, digest in json.loads((checkpoint/"checkpoint-freeze.json").read_text()).items():
        if sha(checkpoint/name) != digest:
            raise ValueError(f"Checkpoint hash mismatch {name}")
    run = json.loads((BASE/"run-freeze.json").read_text())
    for name, digest in run["code"].items():
        if sha(ROOT/name) != digest:
            raise ValueError(f"Source changed {name}")
    if sha(BASE/"reservation.json") != run["reservation_sha256"]:
        raise ValueError("Reservation changed")
    files = sorted((BASE/"banks").glob("*.json"))
    if len(files) != 24:
        raise ValueError("Expected 12 banks and references")
    return dict(script_sha256=sha(Path(__file__)), registration_sha256=sha(REG),
                checkpoint_sha256=sha(checkpoint/"selected.pt"),
                reservation_sha256=sha(BASE/"reservation.json"),
                banks={p.name:sha(p) for p in files}, thresholds=list(THRESHOLDS))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    protocol = OUT/"freeze.json"
    frozen = freeze_inputs()
    if sys.argv[1] == "freeze":
        if protocol.exists():
            raise ValueError("Already frozen")
        write(protocol, frozen)
        print("Frozen", sha(protocol))
        return
    if sys.argv[1] != "run" or json.loads(protocol.read_text()) != frozen:
        raise ValueError("Frozen inputs changed")
    if (OUT/"summary.json").exists():
        raise ValueError("Results already exist")
    torch.set_num_threads(1)
    ck = torch.load(ranking.OUT/"selected.pt", map_location="cpu", weights_only=True)
    model = ranking.FeatureGraphSet()
    model.load_state_dict(ck["state"])
    model.eval()
    ridge = {k:np.asarray(v) for k,v in json.loads((ranking.OUT/"ridge.json").read_text()).items()}
    reference = {int(r["row"]):r for r in csv.DictReader((BASE/"windows.csv").open())}
    rows, scores = [], []
    with torch.inference_mode():
        for entry in json.loads((BASE/"reservation.json").read_text())["rows"]:
            data = json.loads((BASE/"banks"/f"{entry['seed']}.d1.json").read_text())
            b = data["bank"]
            candidates = b["candidates"]
            outcomes = {o["candidate_id"]:o["metrics"]["p99_makespan"] for o in data["outcomes"]}
            layouts = [c["layout"] for c in candidates]
            x = ranking.linear_features(b["observation"], layouts)
            z = torch.tensor((x-ridge["mean"])/ridge["std"], dtype=torch.float32)
            g = model(ranking.candidate_features(b["observation"], layouts), z).numpy()
            if not np.isfinite(g).all():
                raise ValueError("Nonfinite score")
            i = int(g.argmin())
            base, chosen = outcomes[0], outcomes[candidates[i]["id"]]
            ref = reference[entry["trace_row"]]
            if (int(ref["graph_id"]) != candidates[i]["id"] or
                    not np.isclose(float(ref["graph_s"]), chosen, rtol=0, atol=1e-10)):
                raise ValueError("Prior selection mismatch")
            proxy = 100*float(g[0]-g[i])
            actual = 100*(1-chosen/base)
            rows.append(dict(row=entry["trace_row"], demand=entry["demand"], chosen=candidates[i]["id"],
                f7_s=base, chosen_s=chosen, proxy=proxy, actual_gain_pct=actual,
                predicted_sign=int(np.sign(proxy)), actual_sign=int(np.sign(actual))))
    if len(rows) != 12:
        raise ValueError("Expected 12 rows")
    p = np.array([r["proxy"] for r in rows])
    a = np.array([r["actual_gain_pct"] for r in rows])
    def finite(v):
        return float(v) if np.isfinite(v) else None
    rho = finite(spearmanr(p, a).statistic) if np.ptp(p) and np.ptp(a) else None
    pearson = finite(pearsonr(p, a).statistic) if np.ptp(p) and np.ptp(a) else None
    bins = []
    for lo,hi in ((0,2),(2,5),(5,10),(10,float("inf"))):
        subset = [r for r in rows if (r["proxy"] >= lo if lo == 0 else r["proxy"] > lo)
                  and r["proxy"] <= hi]
        bins.append(dict(bin=f"{lo}–{hi if np.isfinite(hi) else 'inf'}", n=len(subset),
            mean_actual_gain_pct=float(np.mean([r["actual_gain_pct"] for r in subset])) if subset else None))
    result = dict(exploratory=True, score_units="100 × uncalibrated score margin, not predicted P99 percent",
                  spearman=rho, pearson=pearson, bins=bins,
                  sign_correct=sum(r["predicted_sign"]==r["actual_sign"] for r in rows),
                  sign_incorrect=sum(r["predicted_sign"]!=r["actual_sign"] for r in rows),
                  rows=rows, stage1=None)
    def evaluate(threshold):
        acted = [r for r in rows if threshold is None or r["proxy"] > threshold]
        ids = {r["row"] for r in acted}
        ratios = [r["chosen_s"]/r["f7_s"] if r["row"] in ids else 1. for r in rows]
        wins = sum(r["actual_gain_pct"] >= 2 for r in acted)
        harms = sum(r["actual_gain_pct"] <= -2 for r in acted)
        return dict(threshold=threshold, acted=len(acted), abstained=12-len(acted),
            wins=wins, harms=harms, win_rate=wins/len(acted) if acted else None,
            harm_rate=harms/len(acted) if acted else None,
            geometric_gain_pct=100*(1-float(np.exp(np.log(ratios).mean()))),
            worst_acted_regression_pct=max((-r["actual_gain_pct"] for r in acted),default=None),
            worst_all_regression_pct=100*(max(ratios)-1),
            rows=[dict(row=r["row"], act=r["row"] in ids,
                selected_p99_s=r["chosen_s"] if r["row"] in ids else r["f7_s"],
                gain_pct=r["actual_gain_pct"] if r["row"] in ids else 0.) for r in rows])
    result["always_act"] = evaluate(None)
    result["always_abstain"] = dict(acted=0, abstained=12, wins=0, harms=0, geometric_gain_pct=0.)
    if rho is not None and rho >= .2:
        result["stage1"] = [evaluate(t) for t in THRESHOLDS]
        for x in result["stage1"]:
            x["passes"] = (x["harm_rate"] is not None and x["harm_rate"] <= .05 and
                            x["win_rate"] >= .5 and x["geometric_gain_pct"] >= 1)
            x["partial"] = (x["harm_rate"] is not None and x["harm_rate"] < .25 and
                             x["geometric_gain_pct"] >= 0)
        points = result["stage1"] + [result["always_act"], result["always_abstain"]]
        for x in points:
            x["pareto"] = not any(
                y["harms"]/12 <= x["harms"]/12 and
                y["geometric_gain_pct"] >= x["geometric_gain_pct"] and
                (y["harms"] < x["harms"] or y["geometric_gain_pct"] > x["geometric_gain_pct"])
                for y in points)
        result["decision"] = ("exploratory_pass" if any(x["passes"] for x in result["stage1"]) else
                              "partial" if any(x["partial"] for x in result["stage1"]) else "fail")
    else:
        result["decision"] = "calibration_gate_stop"
    write(OUT/"summary.json", result)
    with (OUT/"rows.csv").open("w", newline="") as stream:
        writer=csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({k:v for k,v in result.items() if k not in ("rows","stage1")}, indent=2))
    if result["stage1"]:
        for x in result["stage1"]:
            print({k:v for k,v in x.items() if k != "rows"})


if __name__ == "__main__":
    main()
