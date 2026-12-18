"""Stage A.1: steady-mixed diagnostic paired with the frozen Stage A runs.

Registration and decision rules are in
knowledge/synthesis/f7-multi-workflow-burst-p99.md. This runner adds B arrivals
only before t=13; all Stage A post-13 A/B arrivals and their keyed service draws
are checked for exact parity. It does not expose a Stage B entry point.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "testbed" / "diag"))

import numpy as np  # noqa: E402
import f7_multi_workflow_burst as base  # noqa: E402
from testbed import frozen_live as FL  # noqa: E402

OUT = base.OUT / "steady-mixed-v1"
PREFLIGHT = OUT / "preflight.json"
WINDOW_START, END = base.STEP_S, base.END_S
RUNS = [(pair, int(seed))
        for pair, seeds in json.loads(base.RESERVATION.read_text())["pair_trace_assignment"].items()
        for seed in seeds]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def canonical(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def source_hashes(pair: str, seed: int) -> dict[str, str]:
    d = base.OUT / "inputs" / pair / f"s{seed}"
    paths = [base.PRECHECK, base.RESERVATION,
             base.OUT / "runs" / pair / f"s{seed}" / "mixed.json",
             d / "preflight.json"]
    paths.extend(sorted(d.glob("arrivals-*.jsonl")))
    return {str(p.relative_to(ROOT)): file_hash(p) for p in paths}


def make_steady_records(pair: str, seed: int, data: dict):
    """Keep Stage A records and add an independent, stable-keyed B prefix."""
    a_app, b_app = data["apps"]
    b_rate = float(data["rates"][b_app])
    # A separate deterministic substream prevents changing the frozen B stream.
    rng = np.random.default_rng(np.random.SeedSequence(
        [int(seed), base.APP_CODE[b_app], 0x57EA2026]))
    t = float(rng.exponential(1.0 / b_rate))
    prefix = []
    while t < WINDOW_START:
        ordinal = 1_000_000 + len(prefix)
        prefix.append({"t": t, "wid": 1, "app": b_app,
                       "ordinal": ordinal,
                       "origin": int(rng.integers(0, base.N_LOGICAL)),
                       "stable_req": base.stable_request_key(1, ordinal)})
        t += float(rng.exponential(1.0 / b_rate))
    records = sorted(data["streams"][a_app] + data["streams"][b_app] + prefix,
                     key=lambda r: (r["t"], r["wid"], r["ordinal"]))
    shared = {a_app: [], b_app: []}
    for rec in records:
        if rec["t"] >= WINDOW_START:
            shared[rec["app"]].append(rec)
    for app in (a_app, b_app):
        expected = [r for r in data["streams"][app] if r["t"] >= WINDOW_START]
        actual = shared[app]
        enc = lambda rows: b"".join(canonical(
            [r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
            for r in rows)
        if enc(actual) != enc(expected):
            raise RuntimeError(f"post-step {app} arrival records differ from Stage A")
    if not prefix or max(r["t"] for r in prefix) >= WINDOW_START:
        raise RuntimeError("steady-mixed arm did not create a valid B prefix before t=13")
    return records, prefix


def expected_draw_xor(data: dict, records: list[dict]) -> tuple[int, int]:
    xor = 0
    count = 0
    for rec in records:
        wf = data["scenario"].workflows[int(rec["wid"])]
        for task, f in enumerate(wf.ft):
            val = float(data["sampler"].for_run(int(f), int(rec["stable_req"]), int(task)))
            payload = (int(rec["stable_req"]).to_bytes(4, "little") +
                       int(task).to_bytes(4, "little") + int(f).to_bytes(4, "little") +
                       np.asarray(val, dtype="<f8").tobytes())
            xor ^= int.from_bytes(hashlib.sha256(payload).digest(), "big")
            count += 1
    return xor, count


def stage_a_draw_signatures(data: dict, app: str, records: list[dict]) -> tuple[str, int]:
    xor = 0
    count = 0
    wf = data["scenario"].workflows[0 if app == data["apps"][0] else 1]
    for rec in records:
        if rec["app"] != app:
            continue
        for task, f in enumerate(wf.ft):
            val = float(data["sampler"].for_run(int(f), int(rec["stable_req"]), int(task)))
            payload = (int(base.APP_CODE[app]).to_bytes(4, "little") +
                       int(rec["ordinal"]).to_bytes(4, "little") + int(task).to_bytes(4, "little") +
                       int(f).to_bytes(4, "little") + np.asarray(val, dtype="<f8").tobytes())
            xor ^= int.from_bytes(hashlib.sha256(payload).digest(), "big")
            count += 1
    return f"{xor:064x}", count


def code_hashes() -> dict[str, str]:
    frozen = base.code_hashes()
    frozen["testbed/diag/f7_multi_workflow_burst_steady.py"] = file_hash(Path(__file__).resolve())
    return frozen


def preflight() -> dict:
    if not base.PRECHECK.exists() or json.loads(base.PRECHECK.read_text()).get("preflight") != "PASS":
        raise RuntimeError("Stage A preflight is missing or failed")
    old_pre = json.loads(base.PRECHECK.read_text())
    if base.code_hashes() != old_pre["code_sha256"]:
        raise RuntimeError("Stage A frozen simulator/scenario/controller code has changed")
    if len(list(base.OUT.glob("runs/*/s*/*.json"))) < 12:
        raise RuntimeError("all 12 Stage A output records are required")
    cases = []
    for pair, seed in RUNS:
        data = base.make_inputs(pair, seed)
        source = json.loads((base.OUT / "runs" / pair / f"s{seed}" / "mixed.json").read_text())
        if source["status"] != "complete":
            raise RuntimeError(f"Stage A mixed run incomplete: {pair}/{seed}")
        if source["scenario_hash"] != data["scenario_hash"] or source["initial_layout_hash"] != data["initial_layout_hash"]:
            raise RuntimeError(f"reconstructed scenario/layout differs from Stage A: {pair}/{seed}")
        records, prefix = make_steady_records(pair, seed, data)
        a_app, b_app = data["apps"]
        a_bytes = b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                           for r in data["streams"][a_app])
        b_post_bytes = b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                                for r in data["streams"][b_app] if r["t"] >= WINDOW_START)
        # Compare the source input artifacts as well as deterministic reconstruction.
        input_dir = base.OUT / "inputs" / pair / f"s{seed}"
        for app, raw in ((a_app, a_bytes), (b_app, b"".join(canonical(
                [r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                for r in data["streams"][b_app]))):
            if (input_dir / f"arrivals-{app}.jsonl").read_bytes() != raw:
                raise RuntimeError(f"saved Stage A arrivals differ for {app}, {pair}/{seed}")
        # Compare each shared app's keyed draws with the Stage A mixed-arm manifest.
        shared_draw_signatures = {}
        for app in (a_app, b_app):
            shared_records = ([r for r in data["streams"][app] if app == a_app or r["t"] >= WINDOW_START])
            signature, count = stage_a_draw_signatures(data, app, shared_records)
            old_signature = data["arm_service_draw_multiset_xors"]["mixed"][app]
            old_count = data["arm_service_draw_counts"]["mixed"][app]
            if signature != old_signature or count != old_count:
                raise RuntimeError(f"shared keyed service draws differ from Stage A for {app}, {pair}/{seed}")
            shared_draw_signatures[app] = {"xor": signature, "count": count}
        # All Stage A post-step IDs must remain the same and prefix IDs must be disjoint.
        stable_ids = [int(r["stable_req"]) for r in records]
        if len(stable_ids) != len(set(stable_ids)):
            raise RuntimeError(f"duplicate stable request key in {pair}/{seed}")
        outdir = OUT / "inputs" / pair / f"s{seed}"
        outdir.mkdir(parents=True, exist_ok=True)
        prefix_raw = b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                             for r in prefix)
        post_raw = b_post_bytes
        (outdir / "B-prefix-before-13.jsonl").write_bytes(prefix_raw)
        (outdir / "B-post-13.jsonl").write_bytes(post_raw)
        case = {
            "pair": pair, "seed": seed, "apps": data["apps"],
            "scenario_hash": data["scenario_hash"], "initial_layout_hash": data["initial_layout_hash"],
            "stage_a_mixed_arrival_hash": source["arrival_hash"],
            "A_stream_hash": data["arrival_hashes"][a_app],
            "B_post13_stream_hash": sha(post_raw),
            "B_prefix_sha256": sha(prefix_raw), "B_prefix_count": len(prefix),
            "B_prefix_last_arrival_s": max(r["t"] for r in prefix),
            "shared_keyed_draw_signatures": shared_draw_signatures,
            "source_sha256": source_hashes(pair, seed),
            "saved_A_records_match": True, "saved_B_post13_records_match": True,
            "shared_service_draws_match": True,
        }
        cases.append(case)
    out = {
        "study": "f7-multi-workflow-burst-stage-a1-steady-mixed",
        "status": "PASS", "outcomes_started": False, "runs_authorized": 4,
        "stage_b_authorized": False,
        "registered_pairing": "Reuse exactly the four Stage A pair/seed cases; these are paired diagnostic runs, not new independent traces.",
        "steady_mixed_load": "Both workflows rho=0.4 from t=0; total offered rho=0.8 throughout.",
        "timing_intervention": "Preserve all Stage A A arrivals and every B arrival at t>=13; add a separate seed-keyed B Poisson prefix on [0,13).",
        "measurement_window_s": [WINDOW_START, END], "drain_to_completion": True,
        "comparison": "post-13 cohort P99 in steady-mixed versus existing Stage A step-mixed; descriptive only, no additional gate.",
        "stage_a_code_sha256": old_pre["code_sha256"],
        "code_sha256": code_hashes(), "cases": cases,
    }
    write_json(PREFLIGHT, out)
    return out


def run_cell(pair: str, seed: int) -> dict:
    pre = json.loads(PREFLIGHT.read_text())
    if pre.get("status") != "PASS" or pre.get("runs_authorized") != 4:
        raise RuntimeError("Stage A.1 preflight has not passed")
    if code_hashes() != pre["code_sha256"]:
        raise RuntimeError("frozen Stage A.1 code changed after preflight")
    if (pair, seed) not in RUNS:
        raise ValueError(f"unregistered Stage A.1 cell {pair}/{seed}")
    dest = OUT / "runs" / pair / f"s{seed}" / "steady-mixed.json"
    if dest.exists():
        raise FileExistsError(f"refusing to overwrite {dest}")
    data = base.make_inputs(pair, seed)
    case = next(c for c in pre["cases"] if c["pair"] == pair and c["seed"] == seed)
    if source_hashes(pair, seed) != case["source_sha256"]:
        raise RuntimeError("a frozen Stage A source input changed after the Stage A.1 preflight")
    if data["scenario_hash"] != case["scenario_hash"] or data["initial_layout_hash"] != case["initial_layout_hash"]:
        raise RuntimeError("scenario/layout differs from frozen preflight")
    records, prefix = make_steady_records(pair, seed, data)
    prefix_raw = b"".join(canonical(
        [r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
        for r in prefix)
    if sha(prefix_raw) != case["B_prefix_sha256"] or len(prefix) != case["B_prefix_count"]:
        raise RuntimeError("generated B prefix differs from the frozen preflight")
    rid_map = {i: int(r["stable_req"]) for i, r in enumerate(records)}
    sampler = base.StableSampler(data["sampler"], rid_map)
    sc = data["scenario"]
    sc.arrivals = [(float(r["t"]), int(r["wid"]), int(r["origin"])) for r in records]
    sc.meta.update(arrivals="paired-steady-mixed", duration_s=END,
                   n_arrivals=len(records), workflows=list(data["apps"]),
                   rho=0.8, rho_effective=0.8,
                   rate_per_s=sum(data["rates"].values()))
    sim, adj = FL.build(sc, data["X0"], seed, arm="frozen7",
                        warmup=base.WARMUP_S, duration=END,
                        exec_sampler=sampler, record_requests=False)
    snapshots = []
    sim._ev_stage_a1_snapshot = lambda label, _b, _c: snapshots.append(base.idle_snapshot(sim, str(label)))
    for t, label in ((12.999, "before_13"), (13.001, "after_13"),
                     (69.999, "before_relayout_70"), (70.001, "after_relayout_70")):
        sim._at(t, "stage_a1_snapshot", label)
    cohort_expected = {app: set() for app in data["apps"]}
    for rec in records:
        if WINDOW_START <= rec["t"] < END:
            cohort_expected[rec["app"]].add(int(rec["stable_req"]))
    completed = {app: [] for app in data["apps"]}
    orig_done = sim._ev_done

    def done(ins, token, c):
        run = ins.run
        req = run.req if run is not None else None
        last = req is not None and int(req.left) == 1
        orig_done(ins, token, c)
        if last and req.t_done is not None and WINDOW_START <= float(req.t_arr) < END:
            stable = int(rid_map[int(req.id)])
            app = data["apps"][int(req.wf.id)]
            completed[app].append({"stable_req": stable,
                                   "makespan_s": float(req.t_done - req.t_arr)})
    sim._ev_done = done

    heartbeat = dest.with_suffix(".heartbeat.log")
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    write_json(dest.with_suffix(".running.json"), {
        "pair": pair, "seed": seed, "arm": "steady-mixed",
        "pid": os.getpid(), "started_unix": time.time(),
        "frozen_code_sha256": pre["code_sha256"]})
    wall0 = time.monotonic()
    try:
        metrics = sim.run()
    except Exception as exc:
        dest.with_suffix(".running.json").unlink(missing_ok=True)
        write_json(dest.with_suffix(".failed.json"), {
            "pair": pair, "seed": seed, "arm": "steady-mixed", "status": "failed",
            "error": f"{type(exc).__name__}: {exc}"})
        raise
    wall_s = time.monotonic() - wall0
    dest.with_suffix(".running.json").unlink(missing_ok=True)
    per_workflow = {}
    for app in data["apps"]:
        rows = sorted(completed[app], key=lambda x: x["stable_req"])
        got = {int(x["stable_req"]) for x in rows}
        expected = cohort_expected[app]
        lat = np.asarray([x["makespan_s"] for x in rows], dtype=float)
        per_workflow[app] = {
            "n_arrived_post13": len(expected), "n_completed_post13": len(rows),
            "n_unfinished_post13": len(expected - got),
            "arrived_ids_sha256": sha(canonical(sorted(expected))),
            "completed_ids_sha256": sha(canonical(sorted(got))),
            "p99_makespan_s": float(np.percentile(lat, 99)) if len(lat) else None,
            "mean_makespan_s": float(np.mean(lat)) if len(lat) else None,
            "p50_makespan_s": float(np.percentile(lat, 50)) if len(lat) else None,
        }
    draw_xor = f"{sampler.xor:064x}"
    expected_xor, expected_count = expected_draw_xor(data, records)
    result = {
        "study": pre["study"], "pair": pair, "seed": seed, "arm": "steady-mixed",
        "status": "complete" if all(v["n_unfinished_post13"] == 0 for v in per_workflow.values()) else "censored",
        "arrival_window_s": [WINDOW_START, END],
        "scenario_hash": data["scenario_hash"], "initial_layout_hash": data["initial_layout_hash"],
        "source_arrival_hashes": {app: data["arrival_hashes"][app] for app in data["apps"]},
        "B_prefix_sha256": case["B_prefix_sha256"], "B_prefix_count": len(prefix),
        "post13_arrivals_match_stage_a": True,
        "keyed_draw_actual_count": sampler.calls,
        "keyed_draw_expected_count": expected_count,
        "keyed_draw_actual_xor": draw_xor,
        "keyed_draw_expected_xor": f"{expected_xor:064x}",
        "keyed_draws_match": bool(sampler.calls == expected_count and sampler.xor == expected_xor),
        "per_workflow": per_workflow,
        "idle_provisioned_snapshots": snapshots,
        "completion_metrics": {k: metrics.get(k) for k in
                               ("n_arrived", "n_completed", "n_unfinished", "p99_makespan", "avg_makespan", "n_moved", "n_adjust", "n_noop_adjust")},
        "wall_s": wall_s, "event_hash": metrics.get("event_hash"),
        "frozen_code_sha256": pre["code_sha256"],
        "adjuster_next_interval_s": getattr(adj, "next_interval", None),
    }
    write_json(dest, result)
    return {"path": str(dest), "pair": pair, "seed": seed, "status": result["status"],
            "wall_s": wall_s, "keyed_draws_match": result["keyed_draws_match"]}


def summarize() -> dict:
    rows = []
    for pair, seed in RUNS:
        path = OUT / "runs" / pair / f"s{seed}" / "steady-mixed.json"
        if path.exists():
            rows.append(json.loads(path.read_text()))
    bykey = {(x["pair"], int(x["seed"])): x for x in rows}
    cases = []
    for pair, seed in RUNS:
        steady = bykey.get((pair, seed))
        step = json.loads((base.OUT / "runs" / pair / f"s{seed}" / "mixed.json").read_text())
        if steady is None:
            cases.append({"pair": pair, "seed": seed, "status": "missing"})
            continue
        apps = base.PAIR[pair]
        per = {}
        for role, app in apps.items():
            sv = steady["per_workflow"][app]["p99_makespan_s"]
            st = step["per_workflow"][app]["p99_makespan_s"]
            per[app] = {
                "step_mixed_p99_s": st, "steady_mixed_p99_s": sv,
                "steady_minus_step_s": sv - st,
                "steady_minus_step_pct": (100.0 * (sv / st - 1.0)) if st else None,
                "step_n": step["per_workflow"][app]["n_completed_poststep"],
                "steady_n": steady["per_workflow"][app]["n_completed_post13"],
                "same_poststep_arrival_cohort": (
                    step["per_workflow"][app]["arrived_ids_sha256"] ==
                    steady["per_workflow"][app]["arrived_ids_sha256"]),
                "all_steady_completed": steady["per_workflow"][app]["n_unfinished_post13"] == 0,
            }
        cases.append({"pair": pair, "seed": seed, "status": steady["status"],
                      "scenario_match": steady["scenario_hash"] == step["scenario_hash"],
                      "initial_layout_match": steady["initial_layout_hash"] == step["initial_layout_hash"],
                      "keyed_draws_match": steady["keyed_draws_match"],
                      "per_workflow": per})
    out = {"study": "f7-multi-workflow-burst-stage-a1-steady-mixed",
           "n_outcomes": len(rows), "expected_outcomes": 4,
           "all_four_present": len(rows) == 4,
           "all_complete": len(rows) == 4 and all(x["status"] == "complete" for x in rows),
           "stage_b_authorized": False, "cases": cases}
    write_json(OUT / "summary.json", out)
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("preflight")
    run = sub.add_parser("run")
    run.add_argument("--pair", choices=tuple(base.PAIR), required=True)
    run.add_argument("--seed", type=int, required=True)
    batch = sub.add_parser("batch")
    batch.add_argument("--workers", type=int, default=4)
    sub.add_parser("summary")
    args = p.parse_args()
    if args.cmd == "preflight":
        print(json.dumps(preflight(), indent=2), flush=True)
    elif args.cmd == "run":
        print(json.dumps(run_cell(args.pair, args.seed), indent=2), flush=True)
    elif args.cmd == "batch":
        done = []
        with ProcessPoolExecutor(max_workers=max(1, min(args.workers, 4))) as pool:
            futures = {pool.submit(run_cell, pair, seed): (pair, seed) for pair, seed in RUNS}
            for f in as_completed(futures):
                result = f.result()
                done.append(result)
                print(json.dumps({"finished": len(done), "total": 4, **result}), flush=True)
        print(json.dumps(summarize(), indent=2), flush=True)
    else:
        print(json.dumps(summarize(), indent=2), flush=True)


if __name__ == "__main__":
    main()
