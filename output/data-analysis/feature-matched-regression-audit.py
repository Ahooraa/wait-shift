"""Decompose the saved feature-matched ranking result without refitting."""
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "output/data-analysis/feature-matched-ranking"
OUT = ROOT / "output/data-analysis/feature-matched-regression-audit"


def gain(rows, field):
    return 100 * (1 - math.exp(sum(math.log(float(r[field])/float(r["f7_s"]))
                                  for r in rows) / len(rows)))


def main():
    with (BASE / "windows.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    train = [r for r in rows if r["split"] == "train"]
    if len(train) != 16 or len({r["row"] for r in train}) != 16:
        raise ValueError("Unexpected training rows")
    train.sort(key=lambda r: float(r["graph_s"])/float(r["f7_s"]), reverse=True)
    total_log = sum(math.log(float(r["graph_s"])/float(r["f7_s"])) for r in train)
    details = []
    for r in train:
        ratio = float(r["graph_s"])/float(r["f7_s"])
        details.append(dict(row=int(r["row"]), demand=r["demand"],
                            f7_s=float(r["f7_s"]), graph_s=float(r["graph_s"]),
                            change_pct=100*(ratio-1), log_ratio=math.log(ratio),
                            material_harm=ratio >= 1.02))
    result = dict(training_gain_pct=gain(train, "graph_s"), rows=details,
                  total_log_ratio=total_log,
                  leave_worst_out_gain_pct=gain(train[1:], "graph_s"),
                  leave_three_worst_out_gain_pct=gain(train[3:], "graph_s"),
                  exclusion_note="Post-hoc sensitivity only. All 16 rows remain in the primary result.",
                  splits={})
    for split in ("train", "validation", "test"):
        group = [r for r in rows if r["split"] == split]
        diff = [float(r["graph_s"])-float(r["ridge_s"]) for r in group]
        result["splits"][split] = dict(n=len(group), graph_gain_pct=gain(group, "graph_s"),
            ridge_gain_pct=gain(group, "ridge_s"),
            graph_lower=sum(d < -1e-10 for d in diff),
            equal=sum(abs(d) <= 1e-10 for d in diff),
            graph_higher=sum(d > 1e-10 for d in diff))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k:v for k,v in result.items() if k != "rows"}, indent=2))


if __name__ == "__main__":
    main()
