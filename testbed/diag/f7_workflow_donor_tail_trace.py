"""Post-hoc request/task trace replay for selected F7 donor-study seeds.

This is descriptive only: it uses the frozen arms and consumed development
traces, writes to an ignored subdirectory, and refuses any replay whose event
hash differs from the original outcome.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "testbed"))
from dfps import sim as sim_module  # noqa: E402
from testbed import controller_check, sebs_scenario  # noqa: E402
from testbed.diag import f7_donor_swap as donor  # noqa: E402
from testbed.diag import f7_workflow_donor as study  # noqa: E402

OUT = ROOT / "results/host-network/f7-workflow-donor-v1/tail-trace-replay"
ARMS = ("f7", "f7-exposure")
SEEDS = (1802, 1803, 1804)


def build_trace_arm(seed: int, arm: str):
    original_systems = controller_check.systems
    original_run = sim_module.Sim.run
    captured = {}

    def trace_systems(*args, **kwargs):
        builder, *rest = original_systems(*args, **kwargs)

        def traced_builder(sc, initial, local_seed, **extra):
            extra["trace"] = True
            sim, adj = builder(sc, initial, local_seed, **extra)
            captured["function_names"] = list(sc.meta["function_names"])
            captured["workflow_ft"] = [list(map(int, wf.ft)) for wf in sc.workflows]
            return sim, adj

        return (traced_builder, *rest)

    def trace_run(sim):
        result = original_run(sim)
        captured["trace"] = sim.trace
        return result

    controller_check.systems = trace_systems
    sim_module.Sim.run = trace_run
    try:
        if arm == "f7":
            result = donor.run_arm(seed, "f7")
        else:
            result = study._run_exposure(seed)
    finally:
        controller_check.systems = original_systems
        sim_module.Sim.run = original_run
    result["trace"] = captured["trace"]
    result["function_names"] = captured["function_names"]
    result["workflow_ft"] = captured["workflow_ft"]
    return result


def compact(result):
    reqs = {int(rid): {"wf": int(wf), "arrival": float(tarr), "done": float(tdone),
                       "makespan": float(tdone - tarr)}
            for rid, wf, tarr, tdone in result["trace"]["reqs"]}
    moves = {}
    for rid, task, time_s, delay, _t_first in result["trace"].get("moves", []):
        moves.setdefault((int(rid), int(task)), []).append((float(time_s), float(delay)))
    tasks = {}
    for rid, wf, tid, planned, node, first, start, done, n_moves in result["trace"]["tasks"]:
        f = int(result["workflow_ft"][int(wf)][int(tid)])
        mvs = moves.get((int(rid), int(tid)), [])
        elapsed_before_start = max(0.0, float(start) - float(first))
        move_delay = sum(delay for _t, delay in mvs)
        tasks.setdefault(int(rid), []).append({
            "task": int(tid), "function": result["function_names"][f].split("/")[-1],
            "node": int(node), "planned_node_at_done": int(planned),
            "first_enqueue": float(first), "start": float(start), "done": float(done),
            "queue_after_first_enqueue_s": max(0.0, elapsed_before_start - move_delay),
            "move_transfer_s": float(move_delay), "execution_s": float(done - start),
            "moves": int(n_moves),
        })
    return reqs, tasks


def summarize_pair(seed, base, alt):
    b_req, b_tasks = base["compact"]["requests"], base["compact"]["tasks"]
    a_req, a_tasks = alt["compact"]["requests"], alt["compact"]["tasks"]
    b_req = {int(k): v for k, v in b_req.items()}
    a_req = {int(k): v for k, v in a_req.items()}
    b_tasks = {int(k): v for k, v in b_tasks.items()}
    a_tasks = {int(k): v for k, v in a_tasks.items()}
    if b_req.keys() != a_req.keys():
        raise ValueError(f"seed {seed}: request IDs differ")
    p99 = {"f7": float(base["metrics"]["p99_makespan"]),
           "f7-exposure": float(alt["metrics"]["p99_makespan"])}
    n_tail = max(1, math.ceil(len(b_req) * 0.01))
    tail_b = {rid for rid, _ in sorted(b_req.items(), key=lambda kv: kv[1]["makespan"], reverse=True)[:n_tail]}
    tail_a = {rid for rid, _ in sorted(a_req.items(), key=lambda kv: kv[1]["makespan"], reverse=True)[:n_tail]}
    ids = sorted(tail_b | tail_a,
                 key=lambda rid: max(b_req[rid]["makespan"], a_req[rid]["makespan"]), reverse=True)
    paired_delta = np.asarray([a_req[rid]["makespan"] - b_req[rid]["makespan"] for rid in b_req])
    rows = []
    for rid in ids[:30]:
        bs = max(b_tasks.get(rid, []), key=lambda x: x["done"], default=None)
        ass = max(a_tasks.get(rid, []), key=lambda x: x["done"], default=None)
        rows.append({"request_id": rid, "f7_s": b_req[rid]["makespan"],
                     "exposure_s": a_req[rid]["makespan"],
                     "delta_s": a_req[rid]["makespan"] - b_req[rid]["makespan"],
                     "in_f7_top1pct": rid in tail_b, "in_exposure_top1pct": rid in tail_a,
                     "f7_last_task": bs, "exposure_last_task": ass})
    return {
        "seed": seed, "requests": len(b_req), "p99_saved_f7_s": p99["f7"],
        "p99_saved_exposure_s": p99["f7-exposure"],
        "computed_p99_f7_s": float(np.percentile([x["makespan"] for x in b_req.values()], 99)),
        "computed_p99_exposure_s": float(np.percentile([x["makespan"] for x in a_req.values()], 99)),
        "paired_request_mean_delta_exposure_minus_f7_s": float(paired_delta.mean()),
        "paired_request_p99_delta_s": float(np.percentile(paired_delta, 99)),
        "top1pct_overlap": len(tail_b & tail_a), "top1pct_n": n_tail,
        "tail_pairs": rows,
    }


def main():
    study._verify_implementation_frozen()
    OUT.mkdir(parents=True, exist_ok=True)
    summary = {"type": "post-hoc descriptive trace replay", "seeds": list(SEEDS),
               "arms": list(ARMS), "formal_evaluation_opened": False, "cells": []}
    for seed in SEEDS:
        pair = {}
        for arm in ARMS:
            saved_path = study.OUT / f"{study.APP}.s{seed}.{arm}.json"
            saved = json.loads(saved_path.read_text())
            trace_path = OUT / f"660.map-reduce.s{seed}.{arm}.trace.json"
            if trace_path.exists():
                cached = json.loads(trace_path.read_text())
                if cached.get("event_hash") != saved["metrics"]["event_hash"]:
                    raise ValueError(f"seed {seed} {arm}: cached trace hash mismatch")
                pair[arm] = {"metrics": saved["metrics"], "compact": cached}
                continue
            fresh = build_trace_arm(seed, arm)
            for key, actual in (("event_hash", fresh["metrics"]["event_hash"]),
                                ("arrivals_hash", fresh["scenario"]["arrivals_hash"]),
                                ("initial_layout_hash", fresh["scenario"]["initial_layout_hash"]),
                                ("service_draw_hash", fresh["service_draw_hash"])):
                expected = saved["metrics"].get(key) if key == "event_hash" else saved.get("scenario", {}).get(key)
                if key == "service_draw_hash":
                    expected = saved.get(key)
                if actual != expected:
                    raise ValueError(f"seed {seed} {arm}: trace replay mismatch for {key}")
            compact_reqs, compact_tasks = compact(fresh)
            cached = {"event_hash": fresh["metrics"]["event_hash"],
                      "function_names": fresh["function_names"],
                      "requests": compact_reqs, "tasks": compact_tasks}
            trace_path.write_text(json.dumps(cached, separators=(",", ":")) + "\n")
            pair[arm] = {"metrics": fresh["metrics"], "compact": cached}
            print(f"trace replay exact: seed={seed} arm={arm} P99={fresh['metrics']['p99_makespan']:.3f}s", flush=True)
        row = summarize_pair(seed, pair["f7"], pair["f7-exposure"])
        summary["cells"].append(row)
        (OUT / "tail-trace-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        print(f"seed={seed} top1% overlap={row['top1pct_overlap']}/{row['top1pct_n']} "
              f"paired mean delta={row['paired_request_mean_delta_exposure_minus_f7_s']:.4f}s", flush=True)
    (OUT / "tail-trace-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"wrote {OUT / 'tail-trace-summary.json'}", flush=True)


if __name__ == "__main__":
    main()
