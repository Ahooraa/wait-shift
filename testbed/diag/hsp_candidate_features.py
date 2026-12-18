"""Offline ablation of explicit candidate-level queue and transfer features."""
import gzip
from itertools import product
import json
from pathlib import Path

import numpy as np

ROOT = Path("results")
APPS = ("690.ml", "660.map-reduce")
MARGIN = .005


def proxies(row, layout):
    queue = np.asarray(row["queues"])
    execution = np.asarray(row["functions"])[:, 0]
    hops = np.asarray(row["network"]["hops"])
    # Soft host probabilities proportional to capacity and proximity.
    attraction = np.exp(-hops)
    weights = attraction[:, :, None] * layout[None, :, :]
    weighted_hops = (weights * hops[:, :, None]).sum(axis=1) / weights.sum(axis=1)
    fractions = layout / layout.sum(axis=0)
    transfer = 0.
    for w in row["workflows"]:
        for u, v, size in w["edges"]:
            f, g = w["functions"][u], w["functions"][v]
            transfer += w["rate"] * size * (fractions[:, f] @ weighted_hops[:, g])
    return np.array([(queue * execution / (1 + layout)).sum(),
                     (queue * execution * (layout == 0)).sum(), transfer])


def read(paths):
    for path in paths:
        with gzip.open(path, "rt") as stream:
            for row in map(json.loads, stream):
                bank = row["rollouts"]
                if not bank:
                    continue
                base = np.asarray(bank[0]["layout"])
                scale = max(1., bank[0]["request_seconds"])
                baseline = proxies(row, base)
                features, gains = [], []
                for option in bank[1:]:
                    layout = np.asarray(option["layout"])
                    delta = np.abs(layout - base)
                    features.append([delta.sum(), np.count_nonzero(delta), delta.max(),
                                     *((baseline - proxies(row, layout)) / np.maximum(1., baseline))])
                    gains.append((bank[0]["request_seconds"] - option["request_seconds"]) / scale)
                if features:
                    yield np.asarray(features), np.asarray(gains)


def fit(banks, width):
    columns = list(range(width)) if isinstance(width, int) else list(width)
    x = np.concatenate([x[:, columns] for x, _ in banks])
    y = np.concatenate([y for _, y in banks])
    mu, sd = x.mean(0), x.std(0)
    sd[sd == 0] = 1
    z = (x - mu) / sd
    beta = np.linalg.solve(z.T @ z + np.eye(len(columns)), z.T @ (y - y.mean()))
    return lambda x: ((x[:, columns] - mu) / sd) @ beta + y.mean()


def evaluate(predict, banks):
    chosen, best = [], []
    tp = fp = pos = neg = 0
    for x, y in banks:
        scores = predict(x)
        choice = int(np.argmax(np.r_[0., scores]))
        chosen.append(np.r_[0., y][choice])
        best.append(max(0., y.max()))
        pos += int((y >= MARGIN).sum())
        neg += int((y <= -MARGIN).sum())
        tp += int(((scores > 0) & (y >= MARGIN)).sum())
        fp += int(((scores > 0) & (y <= -MARGIN)).sum())
    return dict(states=len(chosen), mean_gain_pct=100 * float(np.mean(chosen)),
                regret_pct=100 * float(np.mean(np.subtract(best, chosen))),
                improvements=int((np.asarray(chosen) >= MARGIN).sum()),
                regressions=int((np.asarray(chosen) <= -MARGIN).sum()), recall=[tp, pos],
                false_positives=[fp, neg])


def main():
    mixed = ROOT / "hsp-mixed-rank"
    adaptive = ROOT / "hsp-adaptive-rank"
    train = list(read([adaptive / f"{a}.s{s}.jsonl.gz" for a,s in product(APPS,(203,204))]
                      + sorted(mixed.glob("*.s207.*.jsonl.gz"))))
    test = {a: list(read([mixed / f"{a}.s208.fallback.jsonl.gz"])) for a in APPS}
    report = {}
    for key, width in (("move_only", 3), ("explicit", 6)):
        model = fit(train, width)
        report[key] = dict(combined=evaluate(model, [b for rows in test.values() for b in rows]),
                           per_app={a: evaluate(model, rows) for a, rows in test.items()})
    out = ROOT / "hsp-candidate-features"
    out.mkdir(exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
