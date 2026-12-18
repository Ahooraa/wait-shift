"""Balance F6-relative training and report candidate-level errors."""
import argparse
from collections import Counter
import gzip
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from testbed.diag.hsp_closed_loop import write_report
from testbed.diag.hsp_imitation import features, tensor
from testbed.diag.hsp_mixed_rank import APPS, TEST_SEED, TRAIN_SEED, load_model
from testbed.diag.hsp_rank import MARGIN, TEACHER, fit


@torch.no_grad()
def compare(paths, models):
    metrics = {key: Counter() for key in models}
    states = 0
    for path in paths:
        with gzip.open(path, "rt") as stream:
            for line in stream:
                row = json.loads(line)
                bank = row["rollouts"]
                states += 1
                if not bank:
                    continue
                costs = np.array([r["request_seconds"] for r in bank])
                gains = (costs[0] - costs) / max(1., costs[0])
                positive = gains[1:] >= MARGIN
                negative = gains[1:] <= -MARGIN
                neutral = ~(positive | negative)
                best, worst = costs == costs.min(), costs == costs.max()
                material_span = float(gains.max() - gains.min()) >= MARGIN
                state = features(row)
                changes = tensor([np.array(r["layout"]) - row["target_layout"] for r in bank])
                for key, model in models.items():
                    scores = model(state, changes)
                    if not torch.isfinite(scores).all():
                        raise ValueError("Non-finite ranker predictions")
                    outranks = (scores[1:] > scores[0]).numpy()
                    choice = int(scores.argmax())
                    m = metrics[key]
                    m.update(dict(positives=int(positive.sum()), negatives=int(negative.sum()),
                                  neutral=int(neutral.sum()), true_positives=int((outranks & positive).sum()),
                                  false_positives=int((outranks & negative).sum()),
                                  neutral_above_f6=int((outranks & neutral).sum()),
                                  alternatives=int(choice != 0), selected_improvements=int(gains[choice] >= MARGIN),
                                  selected_regressions=int(gains[choice] <= -MARGIN)))
                    m.update(dict(material_lists=int(material_span), best_above_worst=int(
                        material_span and scores[best].max() > scores[worst].max()),
                        near_best=int(gains.max() - gains[choice] < MARGIN)))
                    m["regret_sum"] += float(gains.max() - gains[choice])
                    m["gain_sum"] += float(gains[choice])
    return {key: dict(m, states=states,
                      recall=m["true_positives"] / m["positives"] if m["positives"] else None,
                      false_positive_rate=m["false_positives"] / m["negatives"] if m["negatives"] else None,
                      mean_gain_pct=100 * m["gain_sum"] / states,
                      mean_regret_pct=100 * m["regret_sum"] / states,
                      best_above_worst_rate=m["best_above_worst"] / m["material_lists"] if m["material_lists"] else None)
            for key, m in metrics.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("mixed", type=Path)
    parser.add_argument("adaptive", type=Path)
    parser.add_argument("imitation", type=Path)
    parser.add_argument("--extremes-vs", type=Path,
                        help="Train on best/worst pairs and compare with this balanced checkpoint")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    files = [args.adaptive / f"{app}.s{seed}.jsonl.gz" for app, seed in product(APPS, TEACHER)]
    files += [args.mixed / f"{app}.s{TRAIN_SEED}.{state}.jsonl.gz"
              for app, state in product(APPS, ("adaptive", "fallback"))]
    test = {app: args.mixed / f"{app}.s{TEST_SEED}.fallback.jsonl.gz" for app in APPS}
    checkpoint = args.output / "ranker.pt"
    extremes = args.extremes_vs is not None
    training = fit(files, args.imitation, checkpoint, against_f6=not extremes,
                   balance_classes=not extremes, focus_extremes=extremes)
    models = {"mixed": load_model(args.mixed / "ranker.pt")}
    if extremes:
        models["balanced"] = load_model(args.extremes_vs)
        models["extremes"] = load_model(checkpoint)
    else:
        models["balanced"] = load_model(checkpoint)
    report = dict(training=training, training_errors=compare(files, models),
                  validation=compare(test.values(), models),
                  per_app={app: compare([path], models) for app, path in test.items()})
    write_report(args.output / "report.json", report)
    print(json.dumps(report["validation"], indent=2), flush=True)


if __name__ == "__main__":
    main()
