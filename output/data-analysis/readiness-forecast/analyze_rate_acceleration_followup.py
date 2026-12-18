"""Saved-data diagnostics for the readiness forecast rate-acceleration signal.

No simulator is run. Frozen scenario inputs are reconstructed only to recover
the exact arrival timestamp for each saved request ID; the regenerated arrival
hash must match the archived capture before any delay is calculated.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from testbed.diag import host1_outcome_labels as native

CAPTURE_DIR = ROOT / "results/host-network/readiness-forecast-corrected"
OUT = ROOT / "output/data-analysis/readiness-forecast/rate-acceleration-followup.json"
NAMES = {
    "660.map-reduce": ["map", "reduce", "shuffle", "split"],
    "680.excamera": ["encode", "rebase", "reencode", "split"],
}
TARGETS = {"660.map-reduce": ["shuffle", "reduce"],
           "680.excamera": ["encode", "reencode"]}


def sha_arrivals(rows) -> str:
    data = json.dumps(rows, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def accel(rates: np.ndarray, times: np.ndarray) -> np.ndarray:
    # Second derivative from three consecutive past-only 30-second estimates.
    slope_now = (rates[2:] - rates[1:-1]) / (times[2:] - times[1:-1])
    slope_prev = (rates[1:-1] - rates[:-2]) / (times[1:-1] - times[:-2])
    return (slope_now - slope_prev) / ((times[2:] - times[:-2]) / 2.0)


def rho(x, y):
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    valid = np.isfinite(x) & np.isfinite(y)
    if valid.sum() < 3 or np.ptp(x[valid]) == 0 or np.ptp(y[valid]) == 0:
        return {"rho": None, "p_unadjusted": None, "n": int(valid.sum())}
    result = spearmanr(x[valid], y[valid])
    return {"rho": float(result.statistic), "p_unadjusted": float(result.pvalue),
            "n": int(valid.sum())}


def load_captures(app):
    paths = sorted(CAPTURE_DIR.glob(f"{app}*.json"))
    captures = [json.loads(p.read_text()) for p in paths]
    if len(captures) != 4:
        raise ValueError(f"Expected four saved captures for {app}; found {len(captures)}")
    return captures


def recover_arrival_times(capture):
    # Construct only the input scenario's arrival list, not a simulator run.
    sc, _, _ = native.make_scenario(
        capture["app"], int(capture["seed"]), capture["demand"],
        trace_window=capture["trace_window"])
    rows = sc.arrivals
    observed_hash = sha_arrivals(rows)
    if observed_hash != capture["arrival_hash"]:
        raise ValueError(
            f"Arrival reconstruction mismatch for seed {capture['seed']}: "
            f"{observed_hash} != {capture['arrival_hash']}")
    # Sim schedules this sorted list in order and assigns monotonically
    # increasing request IDs as arrival events are handled.
    return np.asarray([float(row[0]) for row in rows], dtype=float), observed_hash


def trace_arrays(capture):
    decisions = capture["decisions"]
    times = np.asarray([d["time_s"] for d in decisions], dtype=float)
    rates = np.asarray([d["workflow_rates_per_s"][0] for d in decisions], dtype=float)
    acc = accel(rates, times)
    actual = np.asarray([d["actual_function_bins"] for d in decisions], dtype=float)
    simple = np.asarray([d["simple_function_bins"] for d in decisions], dtype=float)
    rate_only = np.asarray([d["rate_only_function_bins"] for d in decisions], dtype=float)
    # The first two decisions do not have a three-point acceleration estimate.
    return {"times": times[2:], "rates": rates[2:], "accel": acc,
            "actual": actual[2:], "simple": simple[2:], "rate_only": rate_only[2:]}


def error_table(captures, predictor_key):
    rows = []
    for app, caps in captures.items():
        names = NAMES[app]
        pred_all, actual_all = [], []
        by_function = {name: {"pred_abs": 0.0, "actual": 0.0,
                              "trace_wape": []} for name in names}
        for cap in caps:
            d = trace_arrays(cap)
            pred = d[predictor_key]
            truth = d["actual"]
            pred_all.append(pred)
            actual_all.append(truth)
            for f, name in enumerate(names):
                abs_err = float(np.abs(pred[:, :, f] - truth[:, :, f]).sum())
                total = float(truth[:, :, f].sum())
                by_function[name]["pred_abs"] += abs_err
                by_function[name]["actual"] += total
                by_function[name]["trace_wape"].append(
                    {"seed": cap["seed"], "trace_row": cap["trace_row"],
                     "wape": None if total == 0 else abs_err / total})
        for name, result in by_function.items():
            result["wape"] = (None if result["actual"] == 0 else
                              result["pred_abs"] / result["actual"])
            result.pop("pred_abs")
        rows.append({"app": app, "predictor": predictor_key,
                     "pooled_wape": float(np.abs(np.concatenate(pred_all) -
                                                   np.concatenate(actual_all)).sum() /
                                           np.concatenate(actual_all).sum()),
                     "functions": by_function})
    return rows


def fit_loto_accel(captures):
    """Cross-fitted additive linear correction to each frozen baseline.

    For each function and bin, fit y - baseline = beta * z(acceleration),
    with beta estimated on the other three source rows only. Predictions are
    clipped at zero. The primary augmented baseline starts from the corrected
    simple forecast, preserving its original feature classes, and adds only
    rate acceleration. A rate-only-plus-acceleration version is also reported.
    """
    report = {}
    for app, caps in captures.items():
        names = NAMES[app]
        report[app] = {}
        for baseline_key in ("simple", "rate_only"):
            fold_rows, pred_by_seed = [], {}
            for held in caps:
                train = [c for c in caps if c["trace_row"] != held["trace_row"]]
                if len(train) != 3:
                    raise ValueError("LOO split must hold out exactly one distinct source row")
                train_data = [trace_arrays(c) for c in train]
                held_data = trace_arrays(held)
                train_a = np.concatenate([d["accel"] for d in train_data])
                mean_a, std_a = float(train_a.mean()), float(train_a.std())
                if std_a <= 1e-14:
                    raise ValueError("Rate acceleration is constant in training fold")
                z_train = (train_a - mean_a) / std_a
                z_test = (held_data["accel"] - mean_a) / std_a
                train_base = np.concatenate([d[baseline_key] for d in train_data], axis=0)
                train_actual = np.concatenate([d["actual"] for d in train_data], axis=0)
                residual = train_actual - train_base
                pred = held_data[baseline_key].copy()
                coefficients = []
                for f, name in enumerate(names):
                    for b in range(pred.shape[1]):
                        x = z_train
                        r = residual[:, b, f]
                        beta = float(np.dot(x, r) / np.dot(x, x))
                        pred[:, b, f] = np.maximum(0.0, pred[:, b, f] + beta * z_test)
                        coefficients.append({"function": name, "bin": b,
                                             "beta_per_training_sd": beta})
                pred_by_seed[held["seed"]] = (pred, held_data["actual"])
                fold_rows.append({"held_out_seed": held["seed"],
                                  "held_out_trace_row": held["trace_row"],
                                  "training_rows": [c["trace_row"] for c in train],
                                  "acceleration_train_mean": mean_a,
                                  "acceleration_train_sd": std_a,
                                  "coefficients": coefficients})
            total_actual = np.zeros(len(names), dtype=float)
            total_abs_err = np.zeros(len(names), dtype=float)
            trace_metrics = []
            for cap in caps:
                pred, truth = pred_by_seed[cap["seed"]]
                row = {"seed": cap["seed"], "trace_row": cap["trace_row"], "functions": {}}
                for f, name in enumerate(names):
                    num = float(np.abs(pred[:, :, f] - truth[:, :, f]).sum())
                    den = float(truth[:, :, f].sum())
                    total_abs_err[f] += num
                    total_actual[f] += den
                    row["functions"][name] = {"wape": None if den == 0 else num / den,
                                              "actual_tasks": den}
                trace_metrics.append(row)
            function_metrics = {name: {"wape": None if total_actual[f] == 0 else
                                              float(total_abs_err[f] / total_actual[f]),
                                       "actual_tasks": float(total_actual[f])}
                                for f, name in enumerate(names)}
            report[app][baseline_key] = {"method": f"LOO by source row; {baseline_key} + beta*standardized acceleration",
                                         "function_wape": function_metrics,
                                         "trace_metrics": trace_metrics,
                                         "folds": fold_rows}
    return report


def fit_loto_rate_accel(captures):
    """Fit the requested two-feature linear baseline, grouped by source row.

    At each function/bin, estimate y = beta_rate * rate_only_count +
    beta_accel * standardized_rate_acceleration on three traces and predict
    the fourth. This is a consumed-data diagnostic; it is not the final
    training/evaluation split for the registered fresh study.
    """
    report = {}
    for app, caps in captures.items():
        names = NAMES[app]
        predicted, truth_by_seed, folds = {}, {}, []
        for held in caps:
            train = [c for c in caps if c["trace_row"] != held["trace_row"]]
            if len(train) != 3:
                raise ValueError("Rate+acceleration LOO requires three training source rows")
            train_data = [trace_arrays(c) for c in train]
            test = trace_arrays(held)
            train_acc = np.concatenate([d["accel"] for d in train_data])
            acc_mean, acc_sd = float(train_acc.mean()), float(train_acc.std())
            if acc_sd <= 1e-14:
                raise ValueError("Rate acceleration is constant in training fold")
            z_train, z_test = (train_acc - acc_mean) / acc_sd, (test["accel"] - acc_mean) / acc_sd
            rates = np.concatenate([d["rate_only"] for d in train_data], axis=0)
            actual = np.concatenate([d["actual"] for d in train_data], axis=0)
            pred = np.zeros_like(test["actual"])
            coefs = []
            for f, name in enumerate(names):
                for b in range(pred.shape[1]):
                    x = np.column_stack((rates[:, b, f], z_train))
                    beta, *_ = np.linalg.lstsq(x, actual[:, b, f], rcond=None)
                    pred[:, b, f] = np.maximum(
                        0.0, beta[0] * test["rate_only"][:, b, f] + beta[1] * z_test)
                    coefs.append({"function": name, "bin": b,
                                  "beta_rate": float(beta[0]),
                                  "beta_acceleration_per_training_sd": float(beta[1])})
            predicted[held["seed"]] = pred
            truth_by_seed[held["seed"]] = test["actual"]
            folds.append({"held_out_seed": held["seed"],
                          "held_out_trace_row": held["trace_row"],
                          "training_rows": [c["trace_row"] for c in train],
                          "acceleration_train_mean": acc_mean,
                          "acceleration_train_sd": acc_sd,
                          "coefficients": coefs})
        function_wape, trace_metrics = {}, []
        for f, name in enumerate(names):
            num = den = 0.0
            for cap in caps:
                yp, yt = predicted[cap["seed"]][:, :, f], truth_by_seed[cap["seed"]][:, :, f]
                num += float(np.abs(yp - yt).sum())
                den += float(yt.sum())
            function_wape[name] = {"wape": None if den == 0 else num / den,
                                   "actual_tasks": den}
        for cap in caps:
            row = {"seed": cap["seed"], "trace_row": cap["trace_row"], "functions": {}}
            for f, name in enumerate(names):
                yp, yt = predicted[cap["seed"]][:, :, f], truth_by_seed[cap["seed"]][:, :, f]
                den = float(yt.sum())
                num = float(np.abs(yp - yt).sum())
                row["functions"][name] = {"wape": None if den == 0 else num / den,
                                          "actual_tasks": den}
            trace_metrics.append(row)
        report[app] = {"method": "LOO by source row; OLS y=beta_rate*rate+beta_acceleration*standardized_acceleration, no intercept",
                       "function_wape": function_wape,
                       "trace_metrics": trace_metrics,
                       "folds": folds}
    return report


def run():
    captures = {app: load_captures(app) for app in NAMES}
    results = {"scope": "consumed saved windows only; no simulator outcome run",
               "arrival_reconstruction": [], "pipeline_delay": {},
               "correlations": {}, "significance_note": {},
               "acceleration_augmented_baseline": fit_loto_accel(captures),
               "rate_plus_acceleration_linear_baseline": fit_loto_rate_accel(captures),
               "existing_baselines": {}}

    # Delay distributions use full-run readiness events and exact replayed
    # input arrivals, after verifying the archived arrival digest.
    for app, caps in captures.items():
        delays = {name: [] for name in NAMES[app]}
        per_trace = []
        for cap in caps:
            arrivals, digest = recover_arrival_times(cap)
            results["arrival_reconstruction"].append({"app": app,
                "seed": cap["seed"], "trace_row": cap["trace_row"],
                "n_arrivals": len(arrivals), "hash_matches": digest == cap["arrival_hash"]})
            trace_delays = {name: [] for name in NAMES[app]}
            for event in cap["readiness_events"]:
                rid = int(event["request_id"])
                if rid < 0 or rid >= len(arrivals):
                    raise ValueError(f"request ID outside reconstructed arrivals: {rid}")
                delay = float(event["ready_time"]) - float(arrivals[rid])
                if delay < -1e-8:
                    raise ValueError(f"negative arrival-to-readiness delay: {delay}")
                fname = NAMES[app][int(event["function"])]
                delays[fname].append(max(0.0, delay))
                trace_delays[fname].append(max(0.0, delay))
            per_trace.append({"seed": cap["seed"], "trace_row": cap["trace_row"],
                "functions": {name: {"n": len(v),
                    "median_s": None if not v else float(np.median(v))}
                    for name, v in trace_delays.items()}})
        results["pipeline_delay"][app] = {"per_function": {
            name: {"n": len(values), "median_s": None if not values else float(np.median(values)),
                   "p90_s": None if not values else float(np.quantile(values, .9))}
            for name, values in delays.items()}, "per_trace": per_trace}

    # Per-trace residual correlations, aggregated over bins but separated by
    # function. Three total-workload residual formulations test stability.
    for app, caps in captures.items():
        app_rows = []
        for cap in caps:
            d = trace_arrays(cap)
            actual, forecast = d["actual"], d["simple"]
            actual_total = actual.sum(axis=(1, 2))
            forecast_total = forecast.sum(axis=(1, 2))
            residuals = {
                "absolute_signed": actual_total - forecast_total,
                "log_stabilized": np.log1p(actual_total) - np.log1p(forecast_total),
                "normalized_signed": np.divide(actual_total - forecast_total, actual_total,
                    out=np.zeros_like(actual_total), where=actual_total > 0),
            }
            overall = {}
            for key, resid in residuals.items():
                overall[key] = rho(d["accel"], resid)
            by_function = {}
            for f, name in enumerate(NAMES[app]):
                by_function[name] = {}
                y_actual = actual[:, :, f].sum(axis=1)
                y_forecast = forecast[:, :, f].sum(axis=1)
                function_residuals = {
                    "absolute_signed": y_actual - y_forecast,
                    "log_stabilized": np.log1p(y_actual) - np.log1p(y_forecast),
                    "normalized_signed": np.divide(y_actual - y_forecast, y_actual,
                        out=np.zeros_like(y_actual), where=y_actual > 0),
                }
                for key, y in function_residuals.items():
                    by_function[name][key] = rho(d["accel"], y)
            app_rows.append({"seed": cap["seed"], "trace_row": cap["trace_row"],
                             "n_decisions": len(d["accel"]),
                             "overall": overall, "per_function": by_function})
        results["correlations"][app] = app_rows

    # Existing WAPE is summarized for all functions using decision indices
    # where acceleration is defined, matching the cross-fitted augmentation.
    for app, caps in captures.items():
        app_result = {}
        for predkey in ("simple", "rate_only"):
            numerator = np.zeros(len(NAMES[app]), dtype=float)
            denominator = np.zeros(len(NAMES[app]), dtype=float)
            for cap in caps:
                d = trace_arrays(cap)
                numerator += np.abs(d[predkey] - d["actual"]).sum(axis=(0, 1))
                denominator += d["actual"].sum(axis=(0, 1))
            app_result[predkey] = {name: {"wape": None if denominator[f] == 0 else
                                                 float(numerator[f] / denominator[f]),
                                          "actual_tasks": float(denominator[f])}
                                   for f, name in enumerate(NAMES[app])}
        results["existing_baselines"][app] = app_result

    # Exact sign-count probabilities under independent, symmetric trace signs.
    # This is not a p-value for the observed correlations, especially because
    # within-trace decisions are serially dependent and the analysis is post hoc.
    results["significance_note"] = {
        "observed_previous_excamera_nominal_p_lt_0_05": 2,
        "four_trace_sign_count": "3 negative, 1 positive (one magnitude below 0.15)",
        "probability_at_least_3_of_4_same_specified_direction": 5 / 16,
        "probability_at_least_3_of_4_same_in_either_direction": 10 / 16,
        "joint_p_approx_0_0005_claim": "not supported: only two supplied unadjusted p-values are <0.05; their tests use n=13 serial decision points and are exploratory",
    }

    OUT.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    print(OUT)


if __name__ == "__main__":
    run()
