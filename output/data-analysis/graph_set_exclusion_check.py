"""Measure the cost of forcing a different selection in existing decision banks."""
import json

import numpy as np
import torch

from graph_set_relative_regret import (ROOT, DEST, SOURCE, APPS, TIMES, CandidatePlacementScorer,
                                       candidate_features, digest, read, require)

OUT = ROOT / "output/data-analysis/independent-placement-v1"
ARCHIVE = ROOT / "output/data-analysis/graph-set-relative-regret-v1"


def summarize(records):
    part = [r for r in records if r["size"] > 1]
    changes = [r for r in part if r["original"] == 0]

    def count(rows, key):
        d = np.asarray([r["p99"][r[key]] - r["p99"][0] for r in rows])
        material = np.asarray([r["p99"][0] * .02 for r in rows])
        return dict(lower=int(sum(d < -1e-9)), tied=int(sum(abs(d) <= 1e-9)),
                    higher=int(sum(d > 1e-9)), better_2=int(sum(d <= -material)),
                    worse_2=int(sum(d >= material)))

    return dict(total=len(records), only_f7=len(records)-len(part), alternatives=len(part),
                selected_f7=len(changes), original=count(part, "original"),
                forced=count(part, "forced"), best_alternative=count(part, "best"),
                forced_when_changed=count(changes, "forced"),
                best_when_changed=count(changes, "best"))


@torch.no_grad()
def main():
    torch.set_num_threads(1)
    predictions = ARCHIVE / "held-out-decisions.json"
    require(digest(predictions) == "f0ec621509922eb65e364f72e5498aa0a22a1e404a421baa5a208b68c961702d"
            == digest(DEST / "predictions.json"), "Archived picks changed")
    saved = read(predictions)
    lock = read(ARCHIVE / "lock.json")
    require(digest(ARCHIVE / "lock.json") == saved["lock"] and
            digest(ARCHIVE / "freeze.json") == lock["freeze"], "Lock changed")
    freeze = read(ARCHIVE / "freeze.json")
    rows = {r["seed"]: r for r in freeze["rows"] if r["split"] == "training"}
    require(len(rows) == len({r["trace_row"] for r in rows.values()}) == 24, "Training rows")
    for f in ("dfps/hsp.py", "testbed/diag/hsp_imitation.py"):
        require(digest(ROOT / f) == freeze["artifacts"][f], f)
    models = {}
    for fold, settings in lock["folds"].items():
        choice = settings["choices"]["seconds"]
        path = DEST / choice["file"]
        require(digest(path) == choice["sha256"], "Checkpoint mismatch")
        net = CandidatePlacementScorer()
        net.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"))
        models[int(fold)] = net.eval()

    records = []
    for item in saved["banks"]:
        name = f"{item['app']}.s{item['seed']}.d{item['callback']}.json"
        path = SOURCE / "training" / name
        require(item["path"] == name and digest(path) == freeze["artifacts"][str(path.relative_to(ROOT))],
                "Bank changed " + name)
        data = read(path)
        bank = data["bank"]
        obs = bank["observation"]
        ref = rows[item["seed"]]
        p = bank["provenance"]
        require(item["fold"] == ref["fold"] and item["row"] == ref["trace_row"] == p["trace_row"]
                and p["split"] == "training" and p["app"] == item["app"] and p["seed"] == item["seed"]
                and bank["decision_number"] == item["callback"], name)
        layouts = [c["layout"] for c in bank["candidates"]]
        indices = list(range(len(layouts)))
        outcomes = sorted(data["outcomes"], key=lambda o: o["candidate_id"])
        p99 = [o["metrics"]["p99_makespan"] for o in outcomes]
        require(p99 == item["p99"] and layouts[0] == bank["target"] == obs["target_layout"]
                and [c["id"] for c in bank["candidates"]] == indices == [o["candidate_id"] for o in outcomes]
                and len(set(map(json.dumps, layouts))) == len(layouts), name)
        scores = models[item["fold"]](candidate_features(obs, layouts))[:, 1].numpy()
        pick = int(np.argmin(scores))
        require(np.isfinite(scores).all() and pick == item["picks"]["seconds"], "Pick mismatch " + name)
        forced = int(np.argmin(scores[1:])) + 1 if len(layouts) > 1 else None
        best = int(np.argmin(p99[1:])) + 1 if len(layouts) > 1 else None
        records.append(dict(path=name, app=item["app"], row=item["row"], callback=item["callback"],
                            size=len(layouts), p99=p99, original=pick, forced=forced, best=best))
    require(len(records) == 384 and {r["path"] for r in records} ==
            {f"{a}.s{s}.d{d}.json" for a in APPS for s in rows for d in TIMES}, "Coverage mismatch")
    summary = {}
    for label, first in (("first", True), ("later", False)):
        group = [r for r in records if (r["callback"] == 1) == first]
        summary[label] = {"all": summarize(group)}
        for a in APPS:
            summary[label][a] = summarize([r for r in group if r["app"] == a])
        print(label, summary[label]["all"])
    results = dict(spec=digest(OUT / "specification.md"), archive=digest(predictions),
                   summary=summary, records=records)
    (OUT / "exclusion.json").write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
