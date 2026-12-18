"""Stage 0 only for the proposed block-SA surrogate study."""
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[name] = "1"

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import placement_near_boundary as near
from testbed.diag import placement_search_probe as search

OUT = search.OUT / "surrogate-stage0-v1"
STATES = ((12104, 12, "low"), (12101, 4, "medium"), (12102, 4, "high"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    report_path = OUT / "preflight.json"
    if report_path.exists():
        raise FileExistsError(report_path)
    rows = {}
    fields = set()
    for path in sorted((search.OUT / "training").glob("660.map-reduce*.d*.json")):
        bank = json.loads(path.read_text())["bank"]
        p = bank["provenance"]
        rows.setdefault(str(p["trace_row"]), {"seed": p["seed"], "demand": p["demand"], "states": 0})["states"] += 1
        fields.update(bank["observation"])
        if bank["observation"]["current_layout"] != bank["current"]:
            raise ValueError(f"Running layout mismatch {path}")
        if bank["observation"]["target_layout"] != bank["target"]:
            raise ValueError(f"Proposal layout mismatch {path}")
    repeats = []
    started = time.perf_counter()
    for seed, decision, demand in STATES:
        bank, _ = search.load_state(seed, decision, demand)
        path = search.OUT / "lns-block-comparison-v1" / f"s{seed}.d{decision}.block.json"
        candidate = json.loads(path.read_text())["records"][0]
        outcomes = []
        for repeat in range(2):
            previous = signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("replay timeout")))
            try:
                result = near.replay_candidate("660.map-reduce", seed, demand, decision, bank,
                                               candidate["layout"], repeat + 1)
            finally:
                signal.alarm(0)
                signal.signal(signal.SIGALRM, previous)
            outcomes.append({"p99_s": result["p99_s"], "hashes": result["hashes"],
                             "event_hash": result["metrics"]["event_hash"]})
        a, b = outcomes
        repeats.append({"seed": seed, "decision": decision, "demand": demand,
                        "layout_sha256": hashlib.sha256(json.dumps(candidate["layout"]).encode()).hexdigest(),
                        "outcomes": outcomes, "spread_pct": 100 * abs(a["p99_s"] - b["p99_s"]) / a["p99_s"],
                        "hashes_match": a["hashes"] == b["hashes"] and a["event_hash"] == b["event_hash"]})
        near.atomic_json(OUT / "noise-progress.json", repeats)
        print(f"Completed repeatability check for {seed}", flush=True)
    report = {"source_rows": rows, "states": sum(r["states"] for r in rows.values()),
              "saved_observation_fields": sorted(fields), "repeatability": repeats,
              "current_layout_check": "all current_layout fields equal bank current; target_layout separately equals bank target",
              "unavailable": ["recent mover activity", "late-binding redirects by function", "queue-depth history",
                              "historical placement persistence", "mover-caused disruptions"],
              "next_relayout": "nominal time can be derived from the fixed schedule; actual timing requires controller state",
              "decision": "hold: required downstream histories absent from saved observations",
              "wall_s": time.perf_counter() - started, "simulator_replays": 2 * len(repeats),
              "training_started": False, "new_windows_opened": False}
    near.atomic_json(report_path, report)
    print(report_path, flush=True)


if __name__ == "__main__":
    main()
