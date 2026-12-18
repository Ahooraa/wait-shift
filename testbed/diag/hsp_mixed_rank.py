"""Train with adaptive and fallback-heavy states, then audit on a fresh seed."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import gzip
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.hsp import PlacementModel
from dfps.o3s import clone_scores
from testbed.diag.hsp_closed_loop import ForecastSearch, Selector, scenario, worker, write_report
from testbed.diag.hsp_explore import HORIZON, forecast
from testbed.diag.hsp_imitation import features, tensor
from testbed.diag.hsp_rank import MARGIN, Ranker, TEACHER, fit
from testbed.diag.hsp_record import snapshot
from testbed.sim_sweep import one

APPS = ("690.ml", "660.map-reduce")
TRAIN_SEED = 207
TEST_SEED = 208


def load_model(path):
    model = Ranker(PlacementModel())
    model.load_state_dict(torch.load(path, weights_only=True))
    return model.eval()


def collect(output, checkpoint, app, seed, trajectory):
    torch.set_num_threads(1)
    path = output / f"{app}.s{seed}.{trajectory}.jsonl.gz"
    if path.exists():
        return path
    part = path.with_suffix(".part")
    count = 0
    try:
        with gzip.open(part, "wt") as stream:
            def record(sim, target, rates, options, scores):
                function_rates = np.zeros(len(sim.sc.functions))
                for workflow, rate in zip(sim.sc.workflows, rates):
                    np.add.at(function_rates, workflow.ft, rate)
                row = snapshot(sim, sim.cnt.T, target, rates, function_rates)
                row["rollouts"] = [] if scores is None else [
                    dict(kind=key, layout=layout.tolist(), request_seconds=score)
                    for (key, layout), score in zip(options, scores, strict=True)]
                stream.write(json.dumps(row, allow_nan=False) + "\n")

            if trajectory == "adaptive":
                policy = ForecastSearch(seed, record=record)
            else:
                def observe(sim, options, scores, chosen):
                    _, rates = sim.adjuster.forecast(sim)
                    upcoming = forecast(sim)
                    costs = clone_scores(sim, (x for _, x in options), HORIZON, fc=upcoming)
                    record(sim, options[0][1], rates, options, costs)

                policy = Selector(load_model(checkpoint), seed, observe=observe)
            result = one(scenario(app, seed), placement_policy=policy)
            count = sum(policy.choices.values())
        with gzip.open(part, "rt") as stream:
            if sum(1 for _ in stream) != count or count == 0:
                raise ValueError("Incomplete mixed-state trajectory")
        write_report(output / f"{app}.s{seed}.{trajectory}.summary.json",
                     dict(result=result, choices=dict(policy.choices), snapshots=count))
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


@torch.no_grad()
def compare(path, models):
    details = []
    with gzip.open(path, "rt") as stream:
        for line in stream:
            row = json.loads(line)
            bank = row["rollouts"]
            if not bank:
                # A single feasible option is equivalent to keeping F6.
                details.append(dict(time=row["time"], best_gain=0., old_gain=0., mixed_gain=0.,
                                    old_choice="f6", mixed_choice="f6"))
                continue
            state = features(row)
            changes = tensor([np.array(entry["layout"]) - row["target_layout"] for entry in bank])
            costs = np.array([entry["request_seconds"] for entry in bank])
            gain = (costs[0] - costs) / max(1., costs[0])
            entry = dict(time=row["time"], best_gain=float(gain.max()))
            for key, model in models.items():
                scores = model(state, changes)
                if not torch.isfinite(scores).all():
                    raise ValueError("Non-finite ranker prediction")
                i = int(scores.argmax())
                entry[f"{key}_gain"] = float(gain[i])
                entry[f"{key}_choice"] = bank[i]["kind"]
            details.append(entry)
    return details


def summary(details):
    def rate(key):
        return 100 * float(np.mean([r[key] for r in details]))

    output = dict(states=len(details), material_available=sum(r["best_gain"] >= MARGIN for r in details),
                  best_gain_pct=rate("best_gain"))
    for key in ("old", "mixed"):
        output[key] = dict(mean_gain_pct=rate(f"{key}_gain"),
                           improvements=sum(r[f"{key}_gain"] >= MARGIN for r in details),
                           regressions=sum(r[f"{key}_gain"] <= -MARGIN for r in details),
                           alternatives=sum(r[f"{key}_choice"] != "f6" for r in details))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("prior", type=Path)
    parser.add_argument("imitation", type=Path)
    args = parser.parse_args()
    old_checkpoint = args.prior / "ranker.pt"
    args.output.mkdir(parents=True, exist_ok=True)
    training_specs = list(product(APPS, (TRAIN_SEED,), ("adaptive", "fallback")))
    validation_specs = list(product(APPS, (TEST_SEED,), ("fallback",)))
    all_specs = training_specs + validation_specs
    with ProcessPoolExecutor(4) as pool:
        jobs = {pool.submit(worker, collect, args.output, old_checkpoint, *spec): spec for spec in all_specs}
        paths = {}
        for future in as_completed(jobs):
            paths[jobs[future]] = future.result()
            print(f"Recorded {future.result().name}", flush=True)
    old_teacher = [args.prior / f"{app}.s{seed}.jsonl.gz" for app, seed in product(APPS, TEACHER)]
    new_checkpoint = args.output / "ranker.pt"
    training = fit(old_teacher + [paths[s] for s in training_specs], args.imitation, new_checkpoint, against_f6=True)
    print(f"Frozen ranker: {training['trained']}", flush=True)
    models = {"old": load_model(old_checkpoint), "mixed": load_model(new_checkpoint)}
    per_app = {spec[0]: compare(paths[spec], models) for spec in validation_specs}
    combined = summary([row for rows in per_app.values() for row in rows])
    gate = combined["mixed"]["mean_gain_pct"] >= 1.0 and combined["mixed"]["improvements"] > combined["old"]["improvements"]
    report = dict(training=training, validation=combined, gate_passed=gate,
                  per_app={app: summary(rows) for app, rows in per_app.items()}, details=per_app)
    write_report(args.output / "report.json", report)
    print(report["validation"], "gate", gate, flush=True)


if __name__ == "__main__":
    main()
