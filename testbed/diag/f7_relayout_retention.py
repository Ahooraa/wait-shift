"""Matched, descriptive F7 re-layout retention replay on consumed training traces."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
from types import MethodType

import numpy as np

from testbed.diag import conversion_capture_policy as capture
from testbed.diag import f7_conversion_replication as study
from testbed.diag import f7_accepted_conversion_replay as accepted

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/host-network/f7-relayout-retention-v1"
EPS = 1e-9


def retained_layout(current, proposal, queues, weights, capacities, node, target):
    """Apply the registered one-replica exchange, or return no feasible donor."""
    current, proposal = np.asarray(current), np.asarray(proposal)
    options = []
    for f in range(proposal.shape[1]):
        if f == target or proposal[node, f] <= current[node, f] or queues[node][f]:
            continue
        if proposal[:, f].sum() <= 1:
            continue
        candidate = proposal.copy()
        candidate[node, target] += 1
        candidate[node, f] -= 1
        if float(candidate[node] @ weights) <= float(capacities[node]) + EPS:
            options.append((-float(weights[f]), f, candidate))
    return min(options, key=lambda x: (x[0], x[1]))[1:] if options else (None, None)


def clear_removed_cooldowns(state, before, after, now, shuffle, cooldown_s):
    """Clear only active shuffle cooldowns whose local count was reduced."""
    cleared = []
    for (node, function), last in sorted(list(state["last_by_node_target"].items())):
        if (function == shuffle and before[node, function] > after[node, function]
                and -EPS <= now - last < cooldown_s - EPS):
            del state["last_by_node_target"][(node, function)]
            cleared.append({"time_s": float(now), "node": int(node), "function": int(function),
                            "last_conversion_s": float(last),
                            "before": int(before[node, function]), "after": int(after[node, function])})
    return cleared


def run(seed, mode, *, reset_cooldown=False):
    if seed not in [int(x["seed"]) for x in study.reservation()["training"]]:
        raise ValueError("only registered training traces are permitted")
    if mode not in ("release", "retain"):
        raise ValueError(mode)
    audit = {"events": [], "intervention": None, "blocked_conversions": 0,
             "cooldown_resets": []}
    original_install = capture.install_capture_policy

    def install(sim):
        state = original_install(sim)
        names = sim.sc.meta["function_names"]
        shuffle = names.index("660.map-reduce/shuffle")
        previous_count = 0
        protection = None
        native_decide = sim.adjuster.decide
        native_hook = sim._conversion_decision_hook

        def guarded_hook(s, node, function, run, policy_state, scored):
            nonlocal protection
            if protection is not None and node == protection["node"]:
                kept = [x for x in scored if not (
                    int(x["donor_function"]) == shuffle and
                    int(s.cnt[shuffle, node]) <= protection["floor"])]
                audit["blocked_conversions"] += len(scored) - len(kept)
                scored = kept
            return native_hook(s, node, function, run, policy_state, scored)

        sim._conversion_decision_hook = guarded_hook

        def decide(_adj, s):
            nonlocal previous_count, protection
            protection = None  # The next scheduled re-layout ends the retention interval.
            current = s.cnt.T.copy()
            pending = state["successful_swaps"][previous_count:]
            previous_count = len(state["successful_swaps"])
            nodes = {int(x["node"]) for x in pending if int(x["target_function"]) == shuffle}
            native_apply = s.apply_placement
            calls = 0

            def apply(proposal):
                nonlocal calls, protection
                calls += 1
                if calls != 1:
                    raise RuntimeError("multiple placement applications at a re-layout")
                proposal = np.asarray(proposal, dtype=int)
                candidates = [k for k in nodes if proposal[k, shuffle] < current[k, shuffle]
                              and len(s.queue[k][shuffle]) > 0]
                if candidates:
                    ordered = sorted(candidates, key=lambda k: (-len(s.queue[k][shuffle]), k))
                    for k in ordered:
                        donor, altered = retained_layout(current, proposal, s.queue, s.sc.fw, s.sc.ecc, k, shuffle)
                        event = {"time_s": float(s.now), "node": k,
                                 "shuffle_queue": len(s.queue[k][shuffle]),
                                 "donor": donor, "prefix": s._hash.hexdigest(),
                                 "current": current.tolist(), "proposal": proposal.tolist(),
                                 "queues": [[[int(r.req.id), int(r.task), float(r.t_enq)] for r in s.queue[n][f]]
                                            for n in range(s.N) for f in range(s.F)]}
                        audit["events"].append(event)
                    first = audit["events"][0]
                    if audit["intervention"] is None and first is audit["events"][-len(ordered)]:
                        audit["intervention"] = first
                        if mode == "retain" and first["donor"] is not None:
                            k = first["node"]
                            donor, altered = retained_layout(current, proposal, s.queue, s.sc.fw, s.sc.ecc, k, shuffle)
                            assert donor == first["donor"]
                            protection = {"node": k, "floor": int(altered[k, shuffle])}
                            return native_apply(altered)
                return native_apply(proposal)

            s.apply_placement = apply
            try:
                result = native_decide(s)
                if reset_cooldown:
                    audit["cooldown_resets"].extend(clear_removed_cooldowns(
                        state, current, s.cnt.T, s.now, shuffle, capture.COOLDOWN_S))
                return result
            finally:
                s.apply_placement = native_apply

        sim.adjuster.decide = MethodType(decide, sim.adjuster)
        return state

    capture.install_capture_policy = install
    try:
        value = study.run_instrumented(seed)
    finally:
        capture.install_capture_policy = original_install
    return {"seed": seed, "mode": mode, "reset_cooldown": reset_cooldown, "audit": audit, **value}


def verify_pair(release, retain):
    if release["mode"] != "release" or retain["mode"] != "retain" or release["seed"] != retain["seed"]:
        raise ValueError("branches have wrong mode or seed")
    a, b = release["result"], retain["result"]
    for key in ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash"):
        if a["scenario"][key] != b["scenario"][key]:
            raise ValueError(f"scenario mismatch: {key}")
    if a["service_draw_hash"] != b["service_draw_hash"]:
        raise ValueError("service draws differ")
    x, y = release["audit"]["intervention"], retain["audit"]["intervention"]
    if x != y:
        raise ValueError("pre-intervention state differs")
    if x is None or x["donor"] is None:
        raise ValueError("no actionable re-layout")
    sc, _, _ = study.checked_scenario(release["seed"])
    shuffle = sc.meta["function_names"].index("660.map-reduce/shuffle")
    node, donor = int(x["node"]), int(x["donor"])
    snapshots = []
    for arm in (a, b):
        matches = [z for z in arm["layout_snapshots"] if abs(z["time_s"] - x["time_s"]) < EPS]
        if len(matches) != 1:
            raise ValueError("missing or ambiguous applied-layout snapshot")
        snapshots.append(np.asarray(matches[0]["layout_node_by_function"], dtype=int))
    expected = np.asarray(x["proposal"], dtype=int)
    amended = expected.copy()
    amended[node, shuffle] += 1
    amended[node, donor] -= 1
    if not np.array_equal(snapshots[0], expected) or not np.array_equal(snapshots[1], amended):
        raise ValueError("applied layouts do not match the registered exchange")
    if np.any(amended @ sc.fw > sc.ecc + EPS) or np.any(amended.sum(axis=0) < 1):
        raise ValueError("retained layout is infeasible")
    aa, bb = accepted._request_map(release), accepted._request_map(retain)
    if aa.keys() != bb.keys() or any(aa[i][0] != bb[i][0] for i in aa):
        raise ValueError("completed workflow cohorts differ")
    for result in (a, b):
        m = result["metrics"]
        if m["n_unfinished"] or m["n_completed"] != m["n_arrived"] or len(aa) != m["n_completed"]:
            raise ValueError("incomplete workflow cohort")
    return {"workflow_count": len(aa), "request_deltas_s": [[i, aa[i][1], bb[i][1]] for i in sorted(aa)]}


def verify_reference(release):
    """The observation-only release run must reproduce the archived gated run."""
    reference = accepted.load_capture(release["seed"])
    a, b = reference["result"], release["result"]
    for key in ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash"):
        if a["scenario"][key] != b["scenario"][key]:
            raise ValueError(f"reference scenario differs: {key}")
    if a["service_draw_hash"] != b["service_draw_hash"]:
        raise ValueError("reference service draws differ")
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan", "p50_makespan", "p99_makespan"):
        if a["metrics"][key] != b["metrics"][key]:
            raise ValueError(f"reference outcome differs: {key}")
    if accepted._request_map(reference) != accepted._request_map(release):
        raise ValueError("reference workflow outcomes differ")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--mode", choices=("release", "retain", "verify"), required=True)
    args = ap.parse_args()
    if args.mode == "verify":
        with gzip.open(OUT / f"s{args.seed}.release.json.gz", "rt") as stream:
            release = json.load(stream)
        with gzip.open(OUT / f"s{args.seed}.retain.json.gz", "rt") as stream:
            retain = json.load(stream)
        verify_reference(release)
        paired = verify_pair(release, retain)
        path = OUT / f"s{args.seed}.paired.json.gz"
        if path.exists():
            raise FileExistsError(path)
        with gzip.open(path, "wt") as stream:
            json.dump(paired, stream, separators=(",", ":"), allow_nan=False)
        print(f"verified seed={args.seed} workflows={paired['workflow_count']}", flush=True)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / f"s{args.seed}.{args.mode}.json.gz"
    if dest.exists():
        raise FileExistsError(dest)
    value = run(args.seed, args.mode)
    with gzip.open(dest, "wt") as stream:
        json.dump(value, stream, separators=(",", ":"), allow_nan=False)
    print(f"finished seed={args.seed} mode={args.mode} events={len(value['audit']['events'])}", flush=True)


if __name__ == "__main__":
    main()
