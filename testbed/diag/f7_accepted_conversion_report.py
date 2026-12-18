"""Summarize paired accepted-conversion replays; traces are the independent units."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT / "results/host-network/f7-accepted-conversions-v1"


def load(directory):
    rows = [json.loads(p.read_text()) for p in directory.glob("s*.o*.summary.json")]
    keys = [(x["seed"], x["ordinal"]) for x in rows]
    if len(keys) != len(set(keys)):
        raise RuntimeError("duplicate replay results")
    expected = {}
    for path in directory.glob("s*.accepted.json"):
        meta = json.loads(path.read_text())
        if not meta.get("native_parity"):
            raise RuntimeError(f"native parity absent in {path}")
        expected[meta["seed"]] = {x["ordinal"] for x in meta["accepted"]}
    done = defaultdict(set)
    for row in rows:
        done[row["seed"]].add(row["ordinal"])
        if row["ordinal"] not in expected.get(row["seed"], set()):
            raise RuntimeError("replay has no enumerated accepted decision")
    missing = {s: sorted(orders-done[s]) for s, orders in expected.items() if orders-done[s]}
    return rows, expected, missing


def benefit(row, key):
    group = row["groups"]["all"]
    if key == "p99":
        return group["keep_p99_s"]-group["convert_p99_s"]
    if key == "mean":
        return group["keep_mean_s"]-group["convert_mean_s"]
    if key == "tail":
        return group["threshold_excess_seconds_saved"]
    raise ValueError(key)


def describe(rows):
    if not rows:
        return {"n": 0}
    return {"n": len(rows), "p99_help": sum(benefit(r, "p99") > 1e-8 for r in rows),
            "p99_harm": sum(benefit(r, "p99") < -1e-8 for r in rows),
            "p99_tie": sum(abs(benefit(r, "p99")) <= 1e-8 for r in rows),
            "median_p99_s": median(benefit(r, "p99") for r in rows),
            "median_mean_s": median(benefit(r, "mean") for r in rows),
            "median_tail_seconds": median(benefit(r, "tail") for r in rows)}


def report(directory):
    rows, expected, missing = load(directory)
    print(f"accepted: {sum(map(len, expected.values()))} across {len(expected)} seeds; replayed: {len(rows)}")
    if missing:
        print("missing:", {s: len(v) for s, v in missing.items()})
    print("all", describe(rows))
    for label, chosen in (("near_relayout", lambda x: x["near_relayout"]),
                          ("before_burst", lambda x: x["pre_burst"]),
                          ("target_survives_relayout", lambda x: x["target_advantage_survives"])):
        print(label, describe([r for r in rows if chosen(r)]),
              "other", describe([r for r in rows if not chosen(r)]))
    for seed in sorted(expected):
        group = [r for r in rows if r["seed"] == seed]
        print("seed", seed, describe(group))
    for node in sorted({r["node"] for r in rows}):
        print("node", node, describe([r for r in rows if r["node"] == node]))
    for title, chosen in (("largest_p99_help", sorted(rows, key=lambda x: benefit(x, "p99"), reverse=True)[:8]),
                          ("largest_p99_harm", sorted(rows, key=lambda x: benefit(x, "p99"))[:8])):
        print(title)
        for r in chosen:
            print(r["seed"], r["ordinal"], "t", round(r["time_s"], 2),
                  "node", r["node"], "donor", r["donor_function"],
                  "p99_s", round(benefit(r, "p99"), 4),
                  "mean_s", round(benefit(r, "mean"), 5),
                  "next_relayout_s", round(r["seconds_to_relayout"], 2) if r["seconds_to_relayout"] is not None else None,
                  "burst", r["pre_burst"], "survives", r["target_advantage_survives"])
    if missing or len(expected) != 12 or sum(map(len, expected.values())) != 99:
        print("INCOMPLETE: descriptive partial results only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=DEFAULT)
    report(parser.parse_args().dir)
