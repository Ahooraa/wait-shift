"""Retrospective within-state ranking analysis of saved placement searches.

This script reads consumed outcome files only. It does not import/run a
simulator, train a neural model, or reserve/open new traces. Its simple Ridge
fits are computed with stdlib arithmetic and source-row holdout.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/host-network/outcome-window-study"
NEAR = ROOT / "results/host-network/outcome-window-study/near-boundary"
REG_PATH = NEAR / "registration.json"
FROZEN_RIDGE = DATA / "models/ridge.json"
FREEZE_PATH = DATA / "models/freeze.json"
OUT = NEAR / "within-state-ranking.json"
STRUCTURAL_NAMES = (
    "host_assignment_distance_delta",
    "critical_path_same_host_mb_delta",
    "expected_cross_host_mb_delta",
)
ALPHA = 10.0


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def layout_key(layout) -> str:
    canonical = json.dumps([[int(x) for x in row] for row in layout],
                           separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()


def structural_features(obs, layout, target):
    hosts = [int(x) for x in obs["node_to_machine"]]
    n_hosts = max(hosts) + 1

    def host_counts(x):
        out = [[0.0] * n_hosts for _ in range(len(x[0]))]
        for node, host in enumerate(hosts):
            for f, count in enumerate(x[node]):
                out[f][host] += float(count)
        return out

    candidate_host, target_host = host_counts(layout), host_counts(target)
    total_replicas = max(float(sum(sum(row) for row in target)), 1.0)
    host_distance = sum(abs(candidate_host[f][h] - target_host[f][h])
                        for f in range(len(candidate_host))
                        for h in range(n_hosts)) / (2.0 * total_replicas)

    wf = obs["workflows"][0]
    task_functions = [int(x) for x in wf["functions"]]
    durations = [float(f[0]) + float(f[1]) for f in obs["functions"]]
    task_duration = [durations[f] for f in task_functions]
    edges = [(int(u), int(v), float(mb)) for u, v, mb in wf["edges"]]
    parents = [[] for _ in task_functions]
    children = [[] for _ in task_functions]
    for u, v, _ in edges:
        parents[v].append(u)
        children[u].append(v)
    forward = [0.0] * len(task_functions)
    for v in range(len(task_functions)):
        forward[v] = task_duration[v] + max((forward[u] for u in parents[v]), default=0.0)
    backward = [0.0] * len(task_functions)
    for u in reversed(range(len(task_functions))):
        backward[u] = task_duration[u] + max((backward[v] for v in children[u]), default=0.0)
    critical = max(forward, default=0.0)

    def locality_abs(hosts_by_function):
        cross_mb = 0.0
        critical_same_mb = 0.0
        for u, v, mb in edges:
            fu, fv = task_functions[u], task_functions[v]
            a, b = hosts_by_function[fu], hosts_by_function[fv]
            sa, sb = sum(a), sum(b)
            same = (sum((a[h] / sa) * (b[h] / sb) for h in range(n_hosts))
                    if sa > 0 and sb > 0 else 0.0)
            cross_mb += mb * (1.0 - same)
            if abs(forward[u] + backward[v] - critical) <= 1e-8:
                critical_same_mb += mb * same
        return critical_same_mb, cross_mb

    critical_candidate, cross_candidate = locality_abs(candidate_host)
    critical_target, cross_target = locality_abs(target_host)
    return [host_distance, critical_candidate - critical_target,
            cross_candidate - cross_target]


def full_features(obs, layouts):
    current = obs["current_layout"]
    queues = obs["queues"]
    hosts = obs["node_to_machine"]
    capacity = [float(x) for x in obs["capacity"]]
    weights = [float(f[2]) for f in obs["functions"]]
    execution = [float(f[0]) for f in obs["functions"]]
    history = obs["arrival_history_4s"]
    result = []
    for layout in layouts:
        diff = [[abs(float(layout[n][f]) - float(current[n][f]))
                 for f in range(len(weights))] for n in range(len(capacity))]
        move_sum = sum(sum(row) for row in diff)
        move_cells = sum(x != 0 for row in diff for x in row)
        queue_work = [[float(queues[n][f]) * execution[f]
                       for f in range(len(weights))] for n in range(len(capacity))]
        queue_per_replica = sum(queue_work[n][f] / (1.0 + float(layout[n][f]))
                                for n in range(len(capacity)) for f in range(len(weights)))
        queue_no_replica = sum(queue_work[n][f] for n in range(len(capacity))
                               for f in range(len(weights)) if float(layout[n][f]) == 0)
        traffic = 0.0
        for wf in obs["workflows"]:
            for u, v, size in wf["edges"]:
                fu = int(wf["functions"][int(u)])
                fv = int(wf["functions"][int(v)])
                a = [float(layout[n][fu]) for n in range(len(capacity))]
                b = [float(layout[n][fv]) for n in range(len(capacity))]
                denominator = sum(a) * sum(b)
                cross = (sum(a[i] * b[j] for i in range(len(capacity))
                             for j in range(len(capacity)) if int(hosts[i]) != int(hosts[j]))
                         / denominator if denominator > 0 else 0.0)
                traffic += float(wf["rate"]) * float(size) * cross
        free = [capacity[n] - sum(float(layout[n][f]) * weights[f]
                                  for f in range(len(weights))) for n in range(len(capacity))]
        free_mean = sum(free) / len(free)
        free_std = math.sqrt(sum((x - free_mean) ** 2 for x in free) / len(free))
        overlap = sum(float(layout[n][f]) * float(current[n][f])
                      for n in range(len(capacity)) for f in range(len(weights)))
        history_sum = sum(sum(float(x) for x in row) for row in history)
        queue_layout = sum(float(queues[n][f]) * float(layout[n][f])
                           for n in range(len(capacity)) for f in range(len(weights)))
        result.append([move_sum, move_cells, queue_per_replica, queue_no_replica,
                       traffic, min(free), free_std, overlap, history_sum, queue_layout])
    return result


def solve_linear(a, b):
    n = len(b)
    matrix = [list(map(float, a[i])) + [float(b[i])] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda row: abs(matrix[row][col]))
        if abs(matrix[pivot][col]) < 1e-14:
            raise ValueError("Singular ridge normal equations")
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        scale = matrix[col][col]
        for j in range(col, n + 1):
            matrix[col][j] /= scale
        for row in range(n):
            if row == col:
                continue
            factor = matrix[row][col]
            for j in range(col, n + 1):
                matrix[row][j] -= factor * matrix[col][j]
    return [matrix[i][n] for i in range(n)]


def fit_ridge(banks, feature_key):
    samples = []
    for bank in banks:
        x_rows, y_rows = bank[feature_key], bank["y"]
        if len(x_rows) != len(y_rows):
            raise ValueError("Feature/outcome bank size mismatch")
        weight = 1.0 / len(y_rows)
        samples.extend((x, y, weight) for x, y in zip(x_rows, y_rows))
    total_weight = sum(w for _, _, w in samples)
    weight_scale = len(samples) / total_weight
    samples = [(x, y, w * weight_scale) for x, y, w in samples]
    total_weight = sum(w for _, _, w in samples)
    n_features = len(samples[0][0])
    mean = [sum(x[j] * w for x, _, w in samples) / total_weight for j in range(n_features)]
    variance = [sum((x[j] - mean[j]) ** 2 * w for x, _, w in samples) / total_weight
                for j in range(n_features)]
    std = [math.sqrt(max(0.0, v)) for v in variance]
    std = [value if value >= 1e-12 else 1.0 for value in std]
    intercept = sum(y * w for _, y, w in samples) / total_weight
    normal = [[0.0] * n_features for _ in range(n_features)]
    rhs = [0.0] * n_features
    for x, y, weight in samples:
        z = [(x[j] - mean[j]) / std[j] for j in range(n_features)]
        for i in range(n_features):
            rhs[i] += z[i] * weight * (y - intercept)
            for j in range(n_features):
                normal[i][j] += z[i] * weight * z[j]
    for i in range(n_features):
        normal[i][i] += ALPHA
    beta = solve_linear(normal, rhs)
    return {"mean": mean, "std": std, "beta": beta, "intercept": intercept}


def predict(model, x_rows):
    return [sum((row[j] - model["mean"][j]) / model["std"][j] * model["beta"][j]
                for j in range(len(model["beta"]))) + model["intercept"] for row in x_rows]


def average_rank(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start + 1
        while end < len(order) and values[order[end]] == values[order[start]]:
            end += 1
        average = ((start + 1) + end) / 2.0
        for pos in range(start, end):
            ranks[order[pos]] = average
        start = end
    return ranks


def rank_metrics(actual, predicted, baseline):
    relevance = [max(0.0, (baseline - value) / baseline) for value in actual]
    order = sorted(range(len(predicted)), key=lambda i: predicted[i])
    ideal = sorted(relevance, reverse=True)
    dcg = sum((2.0 ** relevance[order[i]] - 1.0) / math.log2(i + 2.0)
              for i in range(min(3, len(order))))
    idcg = sum((2.0 ** ideal[i] - 1.0) / math.log2(i + 2.0)
               for i in range(min(3, len(ideal))))
    actual_ranks, predicted_ranks = average_rank(actual), average_rank(predicted)
    mean_a = sum(actual_ranks) / len(actual_ranks)
    mean_p = sum(predicted_ranks) / len(predicted_ranks)
    numerator = sum((a - mean_a) * (p - mean_p) for a, p in zip(actual_ranks, predicted_ranks))
    denominator = math.sqrt(sum((a - mean_a) ** 2 for a in actual_ranks)
                            * sum((p - mean_p) ** 2 for p in predicted_ranks))
    spearman = numerator / denominator if denominator else None
    chosen = order[0]
    return {"ndcg_at_3": dcg / idcg if idcg else None,
            "spearman": spearman,
            "top1_correct": actual[chosen] <= min(actual) + 1e-10,
            "chosen_index": chosen}


def load_training_banks():
    banks = []
    for path in sorted((DATA / "training").glob("*.d*.json")):
        value = json.loads(path.read_text())
        bank = value["bank"]
        provenance = bank["provenance"]
        if provenance.get("split") != "training":
            raise ValueError(f"Non-training bank in training directory: {path}")
        outcomes = {int(row["candidate_id"]): row for row in value["outcomes"]}
        candidates = bank["candidates"]
        ids = {int(candidate["id"]) for candidate in candidates}
        if ids != set(outcomes):
            raise ValueError(f"Incomplete outcome bank: {path}")
        if not candidates or int(candidates[0]["id"]) != 0:
            raise ValueError(f"F7 candidate is not first: {path}")
        if layout_key(candidates[0]["layout"]) != layout_key(bank["target"]):
            raise ValueError(f"Candidate 0 is not the F7 target: {path}")
        if not all(outcomes[i].get("eligible_for_training") for i in ids):
            raise ValueError(f"Training outcome marked ineligible: {path}")
        baseline = float(outcomes[0]["metrics"]["p99_makespan"])
        if baseline <= 0:
            raise ValueError(f"Invalid F7 baseline: {path}")
        layouts = [candidate["layout"] for candidate in candidates]
        p99 = [float(outcomes[int(candidate["id"])]["metrics"]["p99_makespan"])
               for candidate in candidates]
        obs = bank["observation"]
        banks.append({
            "path": path,
            "row": int(provenance["trace_row"]),
            "x_full": full_features(obs, layouts),
            "x_struct": [structural_features(obs, layout, bank["target"]) for layout in layouts],
            "y": [(x - baseline) / baseline for x in p99],
        })
    if len(banks) != 384:
        raise ValueError(f"Expected 384 saved training banks, found {len(banks)}")
    return banks


def main():
    registration = json.loads(REG_PATH.read_text())
    freeze = json.loads(FREEZE_PATH.read_text())
    expected_hash = freeze["artifacts"].get("results/host-network/outcome-window-study/models/ridge.json")
    actual_hash = digest(FROZEN_RIDGE)
    if expected_hash != actual_hash:
        raise ValueError("Frozen Ridge checkpoint hash differs from its freeze manifest")

    training = load_training_banks()
    rows = sorted(set(bank["row"] for bank in training))
    row_fold = {}
    fold_models = {}
    for row in rows:
        train = [bank for bank in training if bank["row"] != row]
        fold_models[row] = {
            "full": fit_ridge(train, "x_full"),
            "structural": fit_ridge(train, "x_struct"),
            "train_banks": len(train),
            "train_rows": len(set(bank["row"] for bank in train)),
        }
        row_fold[row] = row

    ridge_data = json.loads(FROZEN_RIDGE.read_text())
    ridge_frozen = {key: ridge_data[key] for key in ("mean", "std", "beta", "intercept")}
    states, excluded = [], []
    for selected in registration["step3_selection"]:
        app, seed, decision = selected["app"], int(selected["seed"]), int(selected["decision"])
        bank_path = DATA / "training" / f"{app}.s{seed}.d{decision}.json"
        bank_data = json.loads(bank_path.read_text())
        bank = bank_data["bank"]
        row = int(bank["provenance"]["trace_row"])
        if row != int(selected["trace_row"]):
            raise ValueError(f"Trace-row mismatch in {bank_path}")
        base_outcome = next(x for x in bank_data["outcomes"] if int(x["candidate_id"]) == 0)
        baseline = float(base_outcome["metrics"]["p99_makespan"])
        target = bank["target"]
        alternatives = {}
        hashes = []
        for arm in ("f7_start", "one_random_start"):
            path = NEAR / "step3" / f"{app}.s{seed}.d{decision}.{arm}.json"
            search = json.loads(path.read_text())
            if search.get("status") not in ("complete", "generator_exhausted") or search.get("replays_used") != 12:
                raise ValueError(f"Incomplete saved search: {path}")
            if abs(float(search["baseline_p99_s"]) - baseline) > 1e-10:
                raise ValueError(f"Search baseline differs from native F7: {path}")
            hashes.append(search["matched_hashes"])
            for record in search["records"]:
                record_hashes = record.get("hashes", {})
                if any(record_hashes.get(key) != search["matched_hashes"].get(key)
                       for key in ("arrival_hash", "cohort_hash", "service_draw_hash")):
                    raise ValueError(f"Candidate branch hash differs from its search manifest: {path}")
                sig = layout_key(record["layout"])
                item = {"layout": record["layout"], "p99": float(record["p99_s"]),
                        "layout_hash": sig, "ids": [int(record["candidate_id"])], "arms": [arm]}
                if sig in alternatives:
                    old = alternatives[sig]
                    if abs(old["p99"] - item["p99"]) > 1e-10:
                        raise ValueError(f"Duplicate layout has different P99: {path}")
                    old["ids"].extend(item["ids"])
                    old["arms"].extend(item["arms"])
                else:
                    alternatives[sig] = item
        if any(h != hashes[0] for h in hashes[1:]):
            raise ValueError(f"Two search arms do not share matched inputs at {app} s{seed} d{decision}")
        f7_key = layout_key(target)
        f7 = alternatives.pop(f7_key, None)
        if f7 and abs(f7["p99"] - baseline) > 1e-10:
            raise ValueError(f"Saved F7 layout outcome does not match native baseline at {app} s{seed} d{decision}")
        candidates = [{"layout": target, "p99": baseline, "layout_hash": f7_key, "ids": ["F7"], "arms": ["native-F7"]}]
        candidates += sorted(alternatives.values(), key=lambda item: item["layout_hash"])
        best_alt = min((item["p99"] for item in candidates[1:]), default=baseline)
        state_meta = {
            "app": app, "seed": seed, "trace_row": row, "decision": decision,
            "demand": selected["demand"], "n_unique_non_f7_candidates": len(candidates) - 1,
            "best_alternative_delta_vs_f7_pct": 100.0 * (best_alt / baseline - 1.0),
            "eligible": len(candidates) - 1 >= 2 and best_alt <= .98 * baseline,
            "baseline_p99_s": baseline,
        }
        if not state_meta["eligible"]:
            excluded.append(state_meta)
            continue
        obs = bank["observation"]
        layouts = [x["layout"] for x in candidates]
        actual = [float(x["p99"]) for x in candidates]
        full_x = full_features(obs, layouts)
        struct_x = [structural_features(obs, layout, target) for layout in layouts]
        fold = row_fold[row]
        model = fold_models[fold]
        predictions = {
            "structural_loro": predict(model["structural"], struct_x),
            "ridge_loro": predict(model["full"], full_x),
            "ridge_frozen_descriptive": predict(ridge_frozen, full_x),
        }
        state_metrics = {}
        for name, scores in predictions.items():
            metric = rank_metrics(actual, scores, baseline)
            chosen = metric.pop("chosen_index")
            state_metrics[name] = {**metric,
                                   "chosen_layout_hash": candidates[chosen]["layout_hash"],
                                   "chosen_p99_s": actual[chosen],
                                   "chosen_delta_vs_f7_pct": 100.0 * (actual[chosen] / baseline - 1.0)}
        state_meta.update({
            "n_candidates_including_f7": len(candidates),
            "best_p99_s": min(actual),
            "best_improvement_pct": 100.0 * (1.0 - min(actual) / baseline),
            "held_out_source_row": fold,
            "metrics": state_metrics,
            "matched_hashes": hashes[0],
        })
        states.append(state_meta)
    if not states:
        raise ValueError("No Step 3 state met the registered within-state eligibility rule")

    aggregate = {}
    for name in ("structural_loro", "ridge_loro", "ridge_frozen_descriptive"):
        aggregate[name] = {
            "n_states": len(states),
            "mean_ndcg_at_3": sum(s["metrics"][name]["ndcg_at_3"] for s in states) / len(states),
            "mean_spearman": sum(s["metrics"][name]["spearman"] for s in states) / len(states),
            "top1_correct": sum(bool(s["metrics"][name]["top1_correct"]) for s in states),
            "top1_rate": sum(bool(s["metrics"][name]["top1_correct"]) for s in states) / len(states),
        }
    struct, ridge = aggregate["structural_loro"], aggregate["ridge_loro"]
    structural_beats = (struct["mean_ndcg_at_3"] > ridge["mean_ndcg_at_3"] + 1e-12
                        or struct["top1_rate"] > ridge["top1_rate"] + 1e-12)
    ties = (abs(struct["mean_ndcg_at_3"] - ridge["mean_ndcg_at_3"]) <= 1e-12
            and abs(struct["top1_rate"] - ridge["top1_rate"]) <= 1e-12)
    decision = (
        "structural-ranking-signal; a bounded enriched-bank study may be considered, but is not authorized"
        if structural_beats else
        "report Ridge; structural features tie Ridge on nDCG@3 and top-1"
        if ties else
        "close the transformer angle for this saved candidate family; structural ranking is worse than Ridge"
    )
    output = {
        "schema": 1,
        "study": "retrospective within-state ranking on consumed saved searches",
        "status": "descriptive; not preregistered validation; no new replays or training runs",
        "method": {
            "eligible_state_rule": "at least two unique non-F7 layouts and best non-F7 P99 <= 0.98 * F7 P99",
            "candidate_pool": "F7 target plus unique layouts from the two Step 3 search arms; duplicates collapsed by exact integer-layout hash and duplicate outcomes required to agree within 1e-10 s",
            "target": "full-run P99 delta relative to native F7 P99",
            "structural_features": list(STRUCTURAL_NAMES),
            "structural_scorer": "Ridge alpha=10 using only the three structural features; fitted on saved training banks outside the held-out source-row fold",
            "ridge_guard": "Ridge alpha=10 using the registered ten linear layout/state features; fitted on the same fold training banks",
            "folding": "Leave-one-source-row-out: every bank from the evaluated row is excluded from fitting; scaling uses remaining training rows only; equal total weight per bank; sample weights are normalized to mean 1 to match the frozen Ridge recipe.",
            "metrics": "Macro nDCG@3 with positive fractional P99 saving vs F7 as relevance; per-state Spearman of predicted and realized candidate ranks; top-1 hit if selected candidate is within 1e-10 s of the observed minimum.",
            "frozen_ridge": "Reported descriptively only; the original frozen checkpoint was fit on the broad training pool including these source rows and does not determine the primary decision.",
            "decision_rule": "Structural beats the cross-fitted full Ridge if nDCG@3 OR top-1 rate is strictly higher. Exact ties on both report Ridge. Otherwise close this structural ranking direction for the saved family.",
        },
        "integrity": {
            "training_banks": len(training),
            "training_source_rows": len(rows),
            "frozen_ridge_sha256": actual_hash,
            "frozen_ridge_hash_matches_freeze": actual_hash == expected_hash,
            "leave_one_row_out_fits": len(fold_models),
            "training_bank_range": [min(x["train_banks"] for x in fold_models.values()),
                                    max(x["train_banks"] for x in fold_models.values())],
            "training_row_range": [min(x["train_rows"] for x in fold_models.values()),
                                   max(x["train_rows"] for x in fold_models.values())],
        },
        "n_step3_states": len(registration["step3_selection"]),
        "effective_n": len(states),
        "excluded_states": excluded,
        "aggregate_metrics": aggregate,
        "per_state": states,
        "decision": decision,
        "analysis_script_sha256": digest(Path(__file__)),
    }
    OUT.write_text(json.dumps(output, indent=2, sort_keys=True, allow_nan=False) + "\n")
    print(json.dumps({"output": str(OUT), "effective_n": len(states),
                      "metrics": aggregate, "decision": decision,
                      "script_sha256": output["analysis_script_sha256"]}, indent=2))


if __name__ == "__main__":
    main()
