"""One-decision independent placement pilot on consumed training states."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np
import torch

from testbed.diag import host1_outcome_labels as old
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes
from testbed.diag.independent_placement import propose, graph_scores
from dfps.block_sa_value import BlockValue, candidate_arrays

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "results/host-network/outcome-window-study/training"
MODELS = ROOT / "results/host-network/outcome-window-study/surrogate-reduced-v1"
OUT = ROOT / "output/data-analysis/independent-placement-pilot"
APPS = ("660.map-reduce", "650.vid", "690.ml", "680.excamera")
SEEDS = (12100, 12101, 12102)
ARMS = ("anchor", "graph", "analytical")


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text())


def write(p, data):
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    tmp.replace(p)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def score_models():
    training = read(MODELS / "training.json")
    models = []
    for m in training["models"]:
        p = MODELS / f"graph-{m['seed']}.pt"
        require(digest(p) == m["sha256"], "Checkpoint changed")
        model = BlockValue()
        model.load_state_dict(torch.load(p, weights_only=True, map_location="cpu"))
        models.append(model)
    return graph_scores(models)


def analytical(state, layouts):
    _, linear = candidate_arrays(state, layouts)
    return linear[:, 5] + linear[:, 2] / 120.


def freeze():
    require(not (OUT / "freeze.json").exists(), "Already frozen")
    prior = read(ROOT / "output/data-analysis/graph-set-relative-regret-v1/freeze.json")
    files = [OUT / "protocol.md", Path(__file__).resolve(), ROOT / "testbed/diag/independent_placement.py",
             ROOT / "dfps/block_sa_value.py", ROOT / "dfps/o3s.py", ROOT / "dfps/sim.py",
             ROOT / "testbed/diag/host1_outcome_labels.py", ROOT / "testbed/diag/placement_near_boundary.py",
             ROOT / "testbed/sebs_scenario.py", MODELS / "training.json", MODELS / "freeze.json"]
    files += [MODELS / f"graph-{s}.pt" for s in (17, 29, 43)]
    cases = []
    for app in APPS:
        for seed in SEEDS:
            path = SOURCE / f"{app}.s{seed}.d1.json"
            rel = str(path.relative_to(ROOT))
            require(digest(path) == prior["artifacts"][rel], "Bank changed")
            b = read(path)["bank"]
            require(b["provenance"]["split"] == "training" and b["decision_number"] == 1, "Wrong split")
            files.append(path)
            cases.append(dict(app=app, seed=seed, demand=b["provenance"]["demand"]))
    write(OUT / "freeze.json", dict(cases=cases, files={str(p.relative_to(ROOT)): digest(p) for p in files}))


def verify():
    spec = read(OUT / "freeze.json")
    for p, h in spec["files"].items():
        require(digest(ROOT / p) == h, "Frozen input changed " + p)
    return spec


def cell(case, arm):
    torch.set_num_threads(1)
    app, seed, demand = (case[k] for k in ("app", "seed", "demand"))
    dest = OUT / f"{app}.s{seed}.{arm}.json"
    if dest.exists():
        require(read(dest)["freeze"] == digest(OUT / "freeze.json"), "Stale result")
        return
    b = read(SOURCE / f"{app}.s{seed}.d1.json")["bank"]
    obs = b["observation"]
    fields = ("current_layout", "node_to_machine", "capacity", "functions", "queues", "workflows", "network")
    obs = {k: obs[k] for k in fields}
    proposal = None
    if arm != "native":
        score = score_models() if arm == "graph" else analytical if arm == "analytical" else lambda s,x: np.zeros(len(x))
        proposal = propose(obs, score)
        layout = np.array(proposal["layouts"][proposal["choice"]], dtype=int)
        counts = proposal["counts"]
    else:
        layout = None
        counts = None
    _, _, make, init, sims, draws = _track_context(app, seed, demand, b)
    applied = []
    def tracked_init(a, s, level):
        sim, adj = init(a, s, level)
        decide = adj.decide
        def log_decide(state):
            before = len(applied)
            changed = decide(state)
            applied.append(dict(time=float(state.now), counts=state.cnt.sum(1).tolist()))
            return changed
        adj.decide = log_decide
        return sim, adj
    def validate(x, target, cur, weights, capacity):
        require((x >= 0).all() and (x.sum(0) >= 1).all() and
                np.array_equal(x.sum(0), counts) and (x @ weights <= capacity + 1e-9).all(),
                "Invalid independent layout")
    started = time.perf_counter()
    cpu = time.process_time()
    with patch.object(old, "make_scenario", make), patch.object(old, "init_sim", tracked_init):
        # The existing replay verifies the archived prefix using the native callback.
        # The independent layout has already been computed without the target.
        candidate = dict(id=0, layout=(b["target"] if arm == "native" else layout.tolist()))
        result = old.simulate_candidate(app, seed, demand, b, candidate,
                                        layout_validator=(lambda *args: None) if arm == "native" else validate)
    require(result["eligible_for_training"] and sims, "Incomplete replay")
    sim = sims[-1]
    require(applied and applied[0]["time"] == 12., "Missing first decision")
    if counts is not None:
        require(applied[0]["counts"] == counts, "Applied counts differ")
    hashes = _finish_hashes(sim, draws)
    result.pop("request_makespans_s", None)
    write(dest, dict(freeze=digest(OUT / "freeze.json"), case=case, arm=arm, result=result,
                     hashes=hashes, applied=applied[0], counts=counts,
                     choice=None if proposal is None else proposal["choice"],
                     layouts=None if proposal is None else len(proposal["layouts"]),
                     cpu_s=time.process_time()-cpu, wall_s=time.perf_counter()-started))


def run(workers):
    spec = verify()
    jobs = [(c, arm) for c in spec["cases"] for arm in ARMS]
    jobs += [(c, "native") for c in spec["cases"] if c["seed"] == SEEDS[0]]
    start = time.perf_counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(cell, c, a): (c, a) for c, a in jobs}
        for f in as_completed(futures):
            f.result()
            c, a = futures[f]
            print(c["app"], c["seed"], a, "complete", flush=True)
    write(OUT / "execution.json", dict(cells=len(jobs), wall_s=time.perf_counter()-start))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("stage", choices=("freeze", "run"))
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()
    freeze() if args.stage == "freeze" else run(args.workers)
