"""Descriptive per-trace rank correlations using only saved decision-time rates."""
import json
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[3]
directory = ROOT / "results/host-network/readiness-forecast-corrected"
out = []
for app in ("660.map-reduce", "680.excamera"):
    for path in sorted(directory.glob(f"{app}*.json")):
        capture = json.loads(path.read_text())
        decisions = capture["decisions"]
        times = np.asarray([d["time_s"] for d in decisions], dtype=float)
        rates = np.asarray([d["workflow_rates_per_s"][0] for d in decisions], dtype=float)
        actual = np.asarray([np.sum(d["actual_function_bins"]) for d in decisions])
        predicted = np.asarray([np.sum(d["simple_function_bins"]) for d in decisions])
        residual = np.divide(actual - predicted, actual, out=np.full_like(actual, np.nan), where=actual > 0)
        acceleration = np.asarray([((rates[i] - rates[i-1]) / (times[i] - times[i-1])
                                    - (rates[i-1] - rates[i-2]) / (times[i-1] - times[i-2]))
                                   / ((times[i] - times[i-2]) / 2) for i in range(2, len(times))])
        y = residual[2:]
        valid = np.isfinite(acceleration) & np.isfinite(y)
        statistic = spearmanr(acceleration[valid], y[valid])
        out.append({"app": app, "seed": capture["seed"], "trace_row": capture["trace_row"],
                    "n_decisions": int(valid.sum()), "spearman_rho": float(statistic.statistic),
                    "p_unadjusted": float(statistic.pvalue)})
path = ROOT / "output/data-analysis/readiness-forecast/residual-rate-acceleration.json"
path.write_text(json.dumps({"description": "Exploratory: second difference of saved past-only rates vs signed (actual - corrected forecast) / actual, summed over functions and bins. No fitted model or cross-validation.", "rows": out}, indent=2, allow_nan=False) + "\n")
print(path)
