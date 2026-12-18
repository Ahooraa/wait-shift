"""Run assigned, registered training cells for the direct-outcome router."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import bounded_router_training as base  # noqa: E402

OUT = ROOT / "results/host-network/completion-time-router-v2/training"
CHECKPOINT = OUT / "direct-outcome-checkpoint.pt"
METADATA = OUT / "direct-outcome-checkpoint-metadata.json"


def run(cells):
    metadata = json.loads(METADATA.read_text())
    if (metadata.get("training_only") is not True or
            metadata.get("evaluation_manifest_opened") is not False):
        raise RuntimeError("worker refuses a checkpoint without training-only provenance")
    if (not CHECKPOINT.is_file() or
            base.sha256(CHECKPOINT) != metadata.get("checkpoint_sha256")):
        raise RuntimeError("worker checkpoint hash mismatch")
    if not (set(seed for _, seed in cells) <= set(base.SEEDS) and
            {app for app, _ in cells} <= set(base.APPS)):
        raise RuntimeError("worker received a cell outside the registered training set")
    partial = OUT / "direct-outcome-partial"
    partial.mkdir(parents=True, exist_ok=True)
    for app, seed in cells:
        path = partial / f"{app}.s{seed}.json"
        if path.exists():
            raise FileExistsError(f"refusing to overwrite an existing cell: {path}")
        result, _ = base._run_one(("direct-outcome-graph-set", app, seed,
                                   CHECKPOINT, None, False))
        if (result.get("completion_status") != "complete" or
                result["metrics"].get("n_unfinished") != 0 or
                result["metrics"].get("n_completed") !=
                result["metrics"].get("n_arrived")):
            raise RuntimeError(f"incomplete direct-outcome cell {app}.s{seed}")
        if (result.get("router", {}).get("learned_scorer", {}).get(
                "checkpoint_sha256") != metadata["checkpoint_sha256"]):
            raise RuntimeError("worker result does not identify its frozen checkpoint")
        base.atomic_json(path, {
            "study": "direct-outcome-graph-set-training-cell",
            "training_only": True, "evaluation_manifest_opened": False,
            "app": app, "seed": seed, "direct_outcome": result,
        })
        print(json.dumps({"cell_done": f"{app}.s{seed}",
                          "mean_s": result["metrics"]["avg_makespan"],
                          "p99_s": result["metrics"]["p99_makespan"],
                          "wall_s": round(result["wall_s"], 2),
                          "inference_ms_p95": result["router"].get(
                              "learned_scorer", {}).get("inference_ms_p95"),
                          "checkpoint_sha256": metadata["checkpoint_sha256"]},
                         flush=True))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cell", action="append", required=True,
                        help="registered cell as APP:SEED; repeat for multiple cells")
    args = parser.parse_args()
    cells = []
    for item in args.cell:
        app, sep, seed = item.rpartition(":")
        if not sep:
            parser.error(f"invalid cell {item!r}; expected APP:SEED")
        cells.append((app, int(seed)))
    if len(cells) != len(set(cells)):
        parser.error("duplicate cell assignment")
    run(cells)


if __name__ == "__main__":
    main()
