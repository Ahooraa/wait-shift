"""Evaluate fixed candidate feature ablations on fresh simulator state banks."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from itertools import product
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from testbed.diag.hsp_candidate_features import APPS, ROOT, evaluate, fit, read
from testbed.diag.hsp_closed_loop import worker, write_report
from testbed.diag.hsp_mixed_rank import collect

SEEDS = (209, 210)
FEATURES = {"move_only": (0, 1, 2), "queue": (0, 1, 2, 3, 4),
            "transfer": (0, 1, 2, 5), "combined": (0, 1, 2, 3, 4, 5)}


def main():
    mixed = ROOT / "hsp-mixed-rank"
    adaptive = ROOT / "hsp-adaptive-rank"
    out = ROOT / "hsp-fresh-features"
    out.mkdir(exist_ok=True)
    train = list(read([adaptive / f"{app}.s{seed}.jsonl.gz" for app, seed in product(APPS, (203, 204))]
                      + sorted(mixed.glob("*.s207.*.jsonl.gz"))))
    models = {key: fit(train, columns) for key, columns in FEATURES.items()}
    with ProcessPoolExecutor(4) as pool:
        work = {pool.submit(worker, collect, out, adaptive / "ranker.pt", app, seed, "fallback"): (app, seed)
                for app, seed in product(APPS, SEEDS)}
        test = {}
        for future in as_completed(work):
            path = future.result()
            rows = list(read([path]))
            if not rows:
                raise ValueError("No candidate lists on validation trajectory")
            test[work[future]] = rows
            print(f"Recorded {path.name}", flush=True)
    report = {key: dict(overall=evaluate(model, [row for rows in test.values() for row in rows]),
                        per_app={app: evaluate(model, [row for seed in SEEDS for row in test[app, seed]]) for app in APPS},
                        per_cell={f"{app}.s{seed}": evaluate(model, rows) for (app, seed), rows in sorted(test.items())})
              for key, model in models.items()}
    write_report(out / "report.json", report)
    print({key: val["overall"] for key, val in report.items()}, flush=True)


if __name__ == "__main__":
    main()
