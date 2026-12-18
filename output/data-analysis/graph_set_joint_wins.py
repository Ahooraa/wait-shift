"""Descriptive audit of consumed outcome-window results. No simulation or fitting."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import geometric_mean, mean
import sys

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.outcome_window_train import (
    CandidatePlacementScorer, candidate_features, linear_features, read_banks,
)

OUT = ROOT / "results/host-network/outcome-window-study"


def load(path):
    return json.loads(path.read_text())


def gain(ratios):
    return 100 * (1 - geometric_mean(ratios))


def full_runs():
    cases = defaultdict(dict)
    for path in sorted((OUT / "evaluation").glob("*.json")):
        d = load(path)
        case = cases[d["app"], d["seed"]]
        assert d["arm"] not in case
        case[d["arm"]] = d
    by_app = defaultdict(list)
    for (app, seed), case in cases.items():
        assert set(case) == {"graph", "ridge", "f7"}
        for key in ("arrival_hash", "cohort_hash"):
            assert len({d[key] for d in case.values()}) == 1
        by_app[app].append((seed, *(case[a]["metrics"]["p99_makespan"]
                                     for a in ("graph", "f7", "ridge"))))
    assert len(by_app) == 4
    for app, rows in sorted(by_app.items()):
        assert len(rows) == 8
        print(app, "both lower", sum(g < min(f,r) for _,g,f,r in rows),
              "both lower by >=2%", sum(g <= .98*min(f,r) for _,g,f,r in rows))
        for i, arm in enumerate(("f7", "ridge"), 2):
            ratios = [row[1]/row[i] for row in rows]
            omit = [(row[0], gain(ratios[:j]+ratios[j+1:])) for j,row in enumerate(rows)]
            print(arm, "wins", sum(x < 1 for x in ratios), "gain %", gain(ratios),
                  "leave-one-out minimum (omitted seed, %)", min(omit, key=lambda x:x[1]))


@torch.no_grad()
def banks():
    torch.set_num_threads(1)
    models = OUT / "models"
    artifacts = load(models / "freeze.json")["artifacts"]
    for path in (models/"graph-set.pt", models/"ridge.json", ROOT/"dfps/hsp.py",
                 ROOT/"testbed/diag/hsp_imitation.py", ROOT/"testbed/diag/outcome_window_train.py"):
        assert sha256(path.read_bytes()).hexdigest() == artifacts[str(path.relative_to(ROOT))]
    ck = torch.load(models / "graph-set.pt", map_location="cpu", weights_only=True)
    model = CandidatePlacementScorer(width=ck["width"])
    model.load_state_dict(ck["model"])
    model.eval()
    ridge = load(models / "ridge.json")
    regret, first_scores = defaultdict(list), defaultdict(list)
    for split, expected in (("training",384), ("validation",128)):
        grouped = defaultdict(list)
        rows = read_banks(OUT / split)
        assert len(rows) == expected
        for b in rows:
            obs, layouts, y = b["observation"], b["layouts"], b["y"]
            app = b["path"].split(".s")[0]
            first = obs["time"] == 12
            grouped[first].append((len(y)>1, y.min() <= -.02))
            if split != "validation":
                continue
            g = model(candidate_features(obs, layouts))[:,1].argmin().item()
            error = float(y[g]) - float(y.min())
            regret[app].append(error*b["base"])
            if first:
                x = (linear_features(obs, layouts)-ridge["mean"])/ridge["std"]
                r = int(np.argmin(x @ ridge["beta"] + ridge["intercept"]))
                first_scores[app].append([1+float(y[i]) for i in (g,r,y.argmin())])
        for first, items in grouped.items():
            print(split, "first" if first else "later", len(items),
                  "choices, opportunities", np.sum(items, axis=0))
    all_errors = sum(regret.values(), [])
    assert np.isclose(mean(all_errors), load(models/"training.json")["best_regret_s"])
    for app, losses in sorted(regret.items()):
        print(app, "regret share %", 100*sum(losses)/sum(all_errors),
              "first-decision gains % (Graph, Ridge, best available)",
              [gain(col) for col in zip(*first_scores[app])])


if __name__ == "__main__":
    full_runs()
    banks()
