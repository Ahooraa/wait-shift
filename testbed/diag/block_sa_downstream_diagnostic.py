"""Post-training descriptive analysis of saved downstream counters only."""
import os

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

import numpy as np
from scipy.stats import spearmanr

from testbed.diag import block_sa_surrogate_study as study


def correlation(a, b):
    if len(set(a)) < 2 or len(set(b)) < 2:
        return None
    return float(spearmanr(a, b).statistic)


def main():
    spec = study.verify()
    score = study.models()
    rows, within = [], []
    for entry, _, state, layouts, actual, records in study.banks(spec, "test"):
        predicted = score(state, layouts, "graph")
        within.append({"row": entry["row"], "rho": correlation(predicted.tolist(), actual.tolist())})
        for i, (p, y, record) in enumerate(zip(predicted, actual, records)):
            a = record["activity"]
            # Intervals are recorded when the mover callback returns a solution,
            # including zero-move solutions. No simulated end timestamp was saved.
            bins = len(a["intervals"])
            rows.append({"row": entry["row"], "state": entry["seed"], "candidate": i,
                         "predicted": float(p), "actual": float(y), "error": float(p-y),
                         "moves_per_recorded_interval": a["moved"] / bins if bins else None,
                         "redirect_rate": a["redirects"] / a["late_choices"] if a["late_choices"] else None})
    rng = np.random.default_rng(study.SEED)
    groups = sorted({r["row"] for r in rows})
    correlations = {}
    for feature in ("moves_per_recorded_interval", "redirect_rate"):
        usable = [r for r in rows if r[feature] is not None]
        def measure(items):
            return correlation([r["error"] for r in items], [r[feature] for r in items])
        boot = []
        for _ in range(2000):
            sampled = rng.choice(groups, len(groups), replace=True)
            sample = [r for g in sampled for r in usable if r["row"] == g]
            value = measure(sample)
            if value is not None and np.isfinite(value):
                boot.append(value)
        correlations[feature] = {"rho": measure(usable), "records": len(usable),
            "row_bootstrap_95ci": np.percentile(boot, [2.5, 97.5]).tolist() if boot else None}
    study.write(study.OUT / "heldout-diagnostic.json", {
        "rows": rows, "correlations": correlations, "within_state_spearman": within,
        "pooled_spearman": correlation([r["predicted"] for r in rows], [r["actual"] for r in rows]),
        "log_rmse": float(np.sqrt(np.mean([r["error"]**2 for r in rows]))),
        "mean_within_state_spearman": float(np.mean([r["rho"] or 0 for r in within])),
        "diagnostic_note": "Moves are divided by recorded 60-second bins with a mover solution, not elapsed time. "
            "No end timestamp was saved. Correlations use post-decision outcomes and cannot establish causation "
            "or distinguish missing features from model capacity. Candidate records are clustered by source row."})


if __name__ == "__main__":
    main()
