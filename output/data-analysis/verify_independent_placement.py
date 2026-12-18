"""Engineering checks on archived observations only. Never call Sim or load outcome labels."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps import o3s
from dfps.block_sa_value import BlockValue, SCHEMA
from testbed.diag.independent_placement import IndependentPlacement, graph_scores, propose

OUT = ROOT / "output/data-analysis/independent-placement-v1"
SOURCE = ROOT / "results/host-network/outcome-window-study"
MODELS = SOURCE / "surrogate-reduced-v1"
APPS = ("660.map-reduce", "650.vid", "690.ml", "680.excamera")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def check(ok, why):
    if not ok:
        raise ValueError(why)


def scorer():
    spec = read(MODELS / "freeze.json")
    weights = read(MODELS / "training.json")
    check(digest(ROOT / "dfps/block_sa_value.py") == spec["files"]["dfps/block_sa_value.py"]
          and weights["feature_schema"] == spec["schema"] == SCHEMA, "Wrong schema")
    check([m["seed"] for m in weights["models"]] == [17, 29, 43], "Unexpected ensemble")
    ensemble = []
    for model in weights["models"]:
        path = MODELS / f"graph-{model['seed']}.pt"
        check(digest(path) == model["sha256"], "Checkpoint mismatch")
        net = BlockValue()
        net.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"))
        ensemble.append(net)
    return graph_scores(ensemble)


def check_hook(obs, score, expected):
    # Reconstruct only fields actually read by the callback, with the archived past-only rates.
    current = np.asarray(obs["current_layout"])
    workflows = [SimpleNamespace(n=len(w["functions"]), ft=w["functions"],
                                 ss={(u, v): size for u, v, size in w["edges"]})
                 for w in obs["workflows"]]
    functions = [SimpleNamespace(exec_time=f[0], cold_start=f[1]) for f in obs["functions"]]
    sc = SimpleNamespace(workflows=workflows, functions=functions, ecc=np.asarray(obs["capacity"]),
                         fw=np.asarray(obs["functions"])[:, 2])
    net = SimpleNamespace(hosts=obs["node_to_machine"], h=obs["network"]["hops"])
    adj = o3s.O3SimAdjuster(None, 4., blind=True, cand_mode="nosim")
    adj.forecast = lambda s: ([], np.array([w["rate"] for w in obs["workflows"]]))
    adj.standalone_allocator = IndependentPlacement(score)
    state = SimpleNamespace(now=obs["time"], cnt=current.T, adjuster=adj, sc=sc, net=net,
                            queue=[[range(q) for q in row] for row in obs["queues"]])
    with patch.object(o3s, "bottleneck_first_placement", side_effect=AssertionError("F7 called")), \
            patch.object(o3s, "queue_aware_placement", side_effect=AssertionError("F7 called")):
        names, options, rates, _ = adj.candidates(state)
    check(names == ["keep", "standalone"] and np.array_equal(rates, np.asarray(obs["functions"])[:, 3])
          and np.array_equal(options[1], expected["layouts"][expected["choice"]])
          and adj.standalone_allocator.decisions == [dict(time=obs["time"], **expected)],
          "Callback differs from offline proposal")


def can_pack_request(request, weights, capacities):
    """Independent check of a reported shortage on these nearly full small clusters."""
    goal = np.asarray(request)
    w = np.rint(weights * 100).astype(int)
    caps = np.rint(np.asarray(capacities) * 100).astype(int)
    slack = caps.sum() - goal @ w
    reached = {tuple(np.zeros_like(goal))}
    for cap in caps:
        limits = np.minimum(cap // w, goal)
        patterns = [v for v in product(*(range(k + 1) for k in limits))
                    if 0 <= cap - w @ v <= slack]
        reached = {tuple(np.add(a, b)) for a in reached for b in patterns
                   if np.all(np.add(a, b) <= goal)}
        if not reached:
            return False
    return tuple(goal) in reached


def main():
    torch.set_num_threads(1)
    score = scorer()
    freeze = read(ROOT / "output/data-analysis/graph-set-relative-regret-v1/freeze.json")
    results = []
    for app in APPS:
        for seed, demand in zip((12100, 12101, 12102), ("low", "medium", "high")):
            for d in (1, 4):
                path = SOURCE / "training" / f"{app}.s{seed}.d{d}.json"
                check(digest(path) == freeze["artifacts"][str(path.relative_to(ROOT))], path.name)
                bank = read(path)["bank"]
                p = bank["provenance"]
                check(p["demand"] == demand and p["split"] == "training" and p["app"] == app
                      and p["seed"] == seed and bank["decision_number"] == d, path.name)
                fields = ("current_layout", "node_to_machine", "capacity", "functions", "queues",
                          "workflows", "network", "time")
                obs = {k: bank["observation"][k] for k in fields}
                result = propose(obs, score)
                poisoned = dict(obs, target_layout=object(), target_counts=object())
                check(result == propose(poisoned, score), "F7 dependency " + path.name)
                check_hook(obs, score, result)
                x = np.asarray(result["layouts"])
                w = np.asarray(obs["functions"])[:, 2]
                check(len(set(map(json.dumps, result["layouts"]))) == len(x)
                      and (x.sum(1) >= 1).all() and (x.sum(1) == result["counts"]).all()
                      and (x @ w <= np.asarray(obs["capacity"]) + 1e-9).all()
                      and (x >= 0).all() and (x.sum(1) <= result["requested"]).all()
                      and (np.abs(x - x[0]).sum((1, 2)) <= 4).all(), path.name)
                if any(result["shortfall"]):
                    check(sum(result["shortfall"]) == 1 and
                          not can_pack_request(result["requested"], w, obs["capacity"]),
                          "Unverified count reduction " + path.name)
                results.append(dict(path=path.name, app=app, seed=seed, d=d, size=len(x),
                                    **{k: result[k] for k in ("shortfall", "choice", "counts", "requested")},
                                    anchor=x[0].tolist(), chosen=x[result["choice"]].tolist(),
                                    prediction_sha256=sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()))
        part = [r for r in results if r["app"] == app]
        print(app, [r["size"] for r in part], "non-anchor", sum(r["choice"] > 0 for r in part),
              "shortfall", [sum(r["shortfall"]) for r in part], flush=True)
    files = [OUT / "specification.md", MODELS / "training.json", ROOT / "dfps/block_sa_value.py",
             ROOT / "testbed/diag/independent_placement.py", ROOT / "dfps/o3s.py", Path(__file__)]
    output = dict(files={str(p.relative_to(ROOT)): digest(p) for p in files}, checks=results)
    (OUT / "engineering.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
