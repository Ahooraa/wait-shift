"""Summarize consumed readiness captures; no simulation or fitting."""
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
OLD = ROOT / "results/host-network/readiness-forecast"
NEW = ROOT / "results/host-network/readiness-forecast-corrected"
NAMES = {"660.map-reduce": ["map", "reduce", "shuffle", "split"],
         "680.excamera": ["encode", "rebase", "reencode", "split"]}


def load(directory, app):
    return [json.loads(p.read_text()) for p in sorted(directory.glob(f"{app}*.json"))]


def stats(captures):
    decisions = [d for capture in captures for d in capture["decisions"]]
    actual = np.asarray([d["actual_function_bins"] for d in decisions], dtype=float)
    predictions = {name: np.asarray([d[key] for d in decisions], dtype=float)
                   for name, key in (("simple", "simple_function_bins"),
                                     ("rate_only", "rate_only_function_bins"))}
    result = {}
    for name, pred in predictions.items():
        err = pred - actual
        functions = []
        for f, label in enumerate(NAMES[captures[0]["app"]]):
            bins = []
            for b in range(actual.shape[1]):
                e = err[:, b, f]
                n = actual[:, b, f].sum()
                bins.append({"bin": b, "actual": float(n), "signed_bias_tasks_per_decision": float(e.mean()),
                             "centered_absolute_residual_tasks_per_decision": float(np.abs(e - e.mean()).mean()),
                             "wape": None if n == 0 else float(np.abs(e).sum() / n)})
            denominator = actual[:, :, f].sum()
            peak = []
            for capture in captures:
                a = np.asarray([d["actual_function_bins"] for d in capture["decisions"]]).sum(axis=0)[:, f]
                p = np.asarray([d["simple_function_bins" if name == "simple" else "rate_only_function_bins"]
                                for d in capture["decisions"]]).sum(axis=0)[:, f]
                tied = np.flatnonzero(np.isclose(p, p.max(), rtol=0, atol=1e-9))
                peak.append({"seed": capture["seed"], "actual": int(np.argmax(a)),
                             "predicted": int(tied[0]), "predicted_tie": bool(len(tied) > 1)})
            functions.append({"function": label, "actual": float(denominator),
                              "wape": None if denominator == 0 else float(np.abs(err[:, :, f]).sum() / denominator),
                              "peak_hits": sum(p["actual"] == p["predicted"] for p in peak),
                              "peak_n": len(peak), "peaks": peak, "bins": bins})
        result[name] = {"pooled_wape": float(np.abs(err).sum() / actual.sum()), "functions": functions}
    return result


def main():
    report = {}
    for app in NAMES:
        old, new = load(OLD, app), load(NEW, app)
        if len(old) != 4 or len(new) != 4:
            raise ValueError(f"Expected four old and corrected captures: {app}")
        old_by_seed = {c["seed"]: c for c in old}
        for capture in new:
            previous = old_by_seed[capture["seed"]]
            for key in ("arrival_hash", "native_event_hash", "keyed_draw_sha256", "complete_request_ids_sha256"):
                if capture[key] != previous[key]:
                    raise ValueError(f"Unmatched {key}: {app} {capture['seed']}")
            if not all(capture["parity"].values()) or not capture["readiness_coverage"]["whole_run_task_label_coverage"]:
                raise ValueError(f"Parity or coverage failed: {app} {capture['seed']}")
        report[app] = {"original": stats(old), "corrected": stats(new)}
    path = ROOT / "output/data-analysis/readiness-forecast/consumed-error-breakdown.json"
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(path)


if __name__ == "__main__":
    main()
