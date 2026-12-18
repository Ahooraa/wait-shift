"""Matched HOST-1 F7 and frozen cumulative-release development cells.

Registration: knowledge/synthesis/f7-cumulative-release-policy.md.
Run one cell per process; no validation or held-out traces are selected here.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.cumulative_release import CumulativeRelease  # noqa: E402
from dfps.nsga2 import PlacementProblem  # noqa: E402
from testbed import frozen_live as FL  # noqa: E402
from testbed import queue_runs as QR  # noqa: E402
from testbed import sebs_scenario as S  # noqa: E402

PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
ARCHIVE = ROOT / "results/host-network/audit-hop-comparison"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")


def run_one(app: str, seed: int, budget: int, expected_trace=None, per_callback=4):
    rho, warm, window, _ = QR.AZURE_CELLS[app]
    sc, sampler = S.build(seed, apps=[app], rho=rho, ne=10, duration_s=warm + window,
                          arrivals="azure", weights="memory", peak_tasks_cap=300.0,
                          network_model="HOST-1", network_profile=str(PROFILE))
    if expected_trace is not None:
        assert int(sc.meta["trace_row"]) == int(expected_trace["trace_row"])
        assert int(sc.meta["trace_offset_min"]) == int(expected_trace["trace_offset_min"])
    X0 = PlacementProblem(sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]),
                          fw=sc.fw).random(np.random.default_rng(seed))
    sim, adj = FL.build(sc, X0, seed, arm="frozen7", warmup=warm, duration=warm + window,
                        exec_sampler=sampler, record_requests=True)
    sim.track_res = True
    policy = CumulativeRelease(budget=budget, per_callback=per_callback)
    class ObservedPolicy:
        takes_rates = True

        def __init__(self):
            self.last = None

        def __call__(self, sim_, proposal, wf_rate, lam_f):
            target = policy(sim_, proposal, wf_rate, lam_f)
            self.last = (float(sim_.now), target.copy(), len(policy.log) - 1)
            return target

    observer = ObservedPolicy()
    adj.placement_policy = observer
    original_apply = sim.apply_placement

    def observed_apply(target):
        before = sim.cnt.copy()
        original_apply(target)
        last = observer.last
        if last is None:
            return
        t, expected, index = last
        entry = policy.log[index]
        if entry.get("applied") is not None or abs(float(sim.now) - t) > 1e-8:
            return
        if not np.array_equal(np.asarray(target), expected):
            return
        entry["applied"] = True
        entry["realized"] = [(k, f) for k, f in entry["selected"]
                             if int(sim.cnt[f, k]) == int(before[f, k]) - 1]

    sim.apply_placement = observed_apply
    result = sim.run()
    request_ids = sorted(int(x[0]) for x in sim.request_log)
    assert len(request_ids) == result["n_completed"]
    out = {k: result[k] for k in ("event_hash", "n_arrived", "n_completed", "n_unfinished",
                                     "avg_makespan", "p50_makespan", "p99_makespan",
                                     "n_moved", "cold_starts", "n_placements_applied")}
    out["resources"] = result["resources"]
    out["request_ids_sha256"] = hashlib.sha256(json.dumps(request_ids).encode()).hexdigest()
    out["release"] = dict(budget=budget, per_callback=policy.per_callback,
                          retention_s=policy.retention_s,
                          selected=sum(len(x["selected"]) for x in policy.log),
                          realized=sum(len(x.get("realized", [])) for x in policy.log),
                          applied_callbacks=sum(x.get("applied", False) for x in policy.log),
                          suppressed=sum(len(x["suppressed"]) for x in policy.log),
                          peak_holds=policy.peak_holds, expiries=policy.expiries,
                          safety_exits=policy.safety_exits, log=policy.log)
    return out


def parity(app: str, seed: int, baseline: dict):
    path = ARCHIVE / f"HOST-1.{app}.s{seed}.frozen7.json"
    saved = json.loads(path.read_text())
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished"):
        assert baseline[key] == saved[key], (app, seed, key, baseline[key], saved[key])
    for key in ("p99_makespan",):
        assert abs(baseline[key] - saved[key]) <= 1e-6, (app, seed, key)
    assert abs(baseline["resources"]["provisioned_capacity_s"] -
               saved["resources"]["provisioned_capacity_s"]) <= 1e-6


def cell(app: str, seed: int, parity_only=False, expected_trace=None, budget=12, per_callback=4):
    base = run_one(app, seed, budget=0, expected_trace=expected_trace)
    if seed in (1, 2, 3):
        parity(app, seed, base)
        parity_status = "archive_parity_pass"
    else:
        assert expected_trace is not None, "fresh runs require a reserved source-window record"
        parity_status = "matched_f7_baseline"
    if parity_only:
        return {"app": app, "seed": seed, "parity": parity_status, "baseline": base}
    variant = run_one(app, seed, budget=budget, expected_trace=expected_trace, per_callback=per_callback)
    assert variant["n_arrived"] == base["n_arrived"]
    assert variant["n_completed"] == base["n_completed"]
    assert variant["n_unfinished"] == base["n_unfinished"] == 0
    assert variant["request_ids_sha256"] == base["request_ids_sha256"]
    bs = base["resources"]["provisioned_capacity_s"] / base["n_completed"]
    vs = variant["resources"]["provisioned_capacity_s"] / variant["n_completed"]
    saving = float(1 - vs / bs)
    ratio = float(variant["p99_makespan"] / base["p99_makespan"])
    return {"app": app, "seed": seed, "parity": parity_status, "baseline": base,
            "variant": variant, "saving_fraction": saving, "p99_ratio": ratio,
            "joint_pass": bool(saving >= 0.05 and ratio <= 1.05)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", choices=APPS, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--parity-only", action="store_true")
    ap.add_argument("--check-previous", type=Path)
    ap.add_argument("--reservation", type=Path)
    ap.add_argument("--budget", type=int, default=12)
    ap.add_argument("--per-callback", type=int, default=4)
    args = ap.parse_args()
    expected = None
    if args.reservation:
        manifest = json.loads(args.reservation.read_text())
        expected = next((x for x in manifest["matched_seed_pairs"] if int(x["seed"]) == args.seed), None)
        assert expected is not None and args.app in manifest["apps"]
    result = cell(args.app, args.seed, args.parity_only, expected, args.budget, args.per_callback)
    if args.check_previous:
        old = json.loads(args.check_previous.read_text())
        for arm in ("baseline", "variant"):
            for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished",
                        "avg_makespan", "p50_makespan", "p99_makespan", "n_moved", "cold_starts"):
                assert result[arm][key] == old[arm][key], (arm, key)
            for key in ("provisioned_capacity_s", "cross_host_mb"):
                assert result[arm]["resources"][key] == old[arm]["resources"][key], (arm, key)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(args.app, args.seed, "baseline", result["parity"],
          "saving", result.get("saving_fraction"), "p99_ratio", result.get("p99_ratio"), flush=True)


if __name__ == "__main__":
    main()
