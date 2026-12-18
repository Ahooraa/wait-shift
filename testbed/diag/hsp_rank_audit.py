"""Compare frozen-ranker predictions with direct scores on its exact candidate lists."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.hsp import PlacementModel
from dfps.o3s import clone_scores
from testbed.diag.hsp_closed_loop import Selector, scenario, worker, write_report
from testbed.diag.hsp_explore import HORIZON, forecast
from testbed.diag.hsp_rank import MARGIN, VALIDATION, Ranker
from testbed.sim_sweep import one

APPS = ("690.ml", "660.map-reduce")


def audit(reference, output, app, seed):
    torch.set_num_threads(1)
    model = Ranker(PlacementModel())
    model.load_state_dict(torch.load(reference / "ranker.pt", weights_only=True))
    observations = []

    def observe(sim, options, scores, chosen):
        upcoming = forecast(sim)
        costs = clone_scores(sim, (layout for _, layout in options), HORIZON, fc=upcoming)
        if not np.isfinite(costs).all():
            raise ValueError("Non-finite forecast cost")
        best = int(np.argmin(costs))
        scale = max(1., costs[0])
        observations.append(dict(
            time=sim.now, chosen=chosen, best=best,
            available_gain=(costs[0] - costs[best]) / scale,
            missed_gain=(costs[chosen] - costs[best]) / scale,
            bank=[dict(kind=key, layout=x.tolist(), ranker_score=float(value), request_seconds=cost)
                  for (key, x), value, cost in zip(options, scores.tolist(), costs, strict=True)],
        ))

    selector = Selector(model.eval(), seed, observe=observe)
    result = one(scenario(app, seed), placement_policy=selector)
    ref = json.loads((reference / f"{app}.s{seed}.ranker.json").read_text())
    if result["event_hash"] != ref["event_hash"] or selector.choices != ref["ranker"]["choices"]:
        raise ValueError(f"Audit did not reproduce the stored trajectory for {app} seed {seed}")
    if len(observations) != sum(selector.choices.values()):
        raise ValueError("Incomplete candidate audit")
    material = [r for r in observations if r["available_gain"] >= MARGIN]
    row = dict(
        app=app, seed=seed, event_hash=result["event_hash"], snapshots=len(observations),
        alternatives=sum(len(r["bank"]) - 1 for r in observations),
        material_opportunities=len(material),
        missed_material_opportunities=sum(r["missed_gain"] >= MARGIN for r in material),
        mean_available_gain_pct=100 * float(np.mean([r["available_gain"] for r in observations])),
        mean_missed_gain_pct=100 * float(np.mean([r["missed_gain"] for r in observations])),
        max_available_gain_pct=100 * max(r["available_gain"] for r in observations),
        snapshots_detail=observations,
    )
    write_report(output / f"{app}.s{seed}.audit.json", row)
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("reference", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    with ProcessPoolExecutor(4) as pool:
        jobs = [pool.submit(worker, audit, args.reference, args.out, app, seed)
                for app, seed in product(APPS, VALIDATION)]
        for job in as_completed(jobs):
            row = job.result()
            summary = {key: value for key, value in row.items() if key != "snapshots_detail"}
            print(summary, flush=True)
            results.append(summary)
    write_report(args.out / "report.json", sorted(results, key=lambda x: (x["app"], x["seed"])))


if __name__ == "__main__":
    main()
