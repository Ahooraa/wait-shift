"""Matched keep / single / paired local replica-conversion replays."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import f7_replica_action_exchange_v2_corrected as corrected
from testbed.diag import f7_replica_action_exchange_v2 as exchange

base = exchange.base
OUT = ROOT / "results/host-network/f7-paired-location-v1"
RESERVATION = OUT / "trace-reservation.json"
FREEZE = OUT / "freeze.json"
PROTOCOL = ROOT / "knowledge/synthesis/f7-paired-location-replay.md"
RESERVER = ROOT / "testbed/diag/reserve_f7_paired_location.py"
RUNNER = Path(__file__).resolve()

_CODE_FILES = {p for folder in (ROOT / "dfps", ROOT / "testbed") for p in folder.rglob("*.py")}
_SUPPORT_FILES = {
    RESERVER, RUNNER, PROTOCOL,
    ROOT / "input/description/project-description.md",
    ROOT / "knowledge/synthesis/problem-scope.md",
    ROOT / "testbed/sebs_profiles.json",
    ROOT / "data/traces_cache/F1_dev_top200_devsel.npy",
    ROOT / "testbed/network_profiles/host1-lan-120.json",
    ROOT / "config/assumptions.yaml", ROOT / "config/paper_constants.yaml",
    ROOT / "output/data-analysis/frozen2.py",
    ROOT / "output/data-analysis/d3s_headroom.py",
    ROOT / "output/data-analysis/frozen_sweep.py",
    ROOT / "output/data-analysis/new_layer_sweep.py",
    ROOT / "tests/test_f7_paired_conversion.py",
}
_WORKFLOW_DEFINITIONS = set((ROOT / "input/data/workflows/sebs-flow/600.workflows").glob("*/definition.json"))
SOURCES = tuple(sorted(_CODE_FILES | _SUPPORT_FILES | _WORKFLOW_DEFINITIONS))

base.OUT = OUT
base.RESERVATION = RESERVATION
base.FREEZE = FREEZE

_MODE = None
_EXPECTED = None
_CAPTURED = False
_CAPTURE_PAIR = None
_SCAN = []
_APP = None


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes() -> dict[str, str]:
    missing = [str(p) for p in SOURCES if not p.is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return {str(p.relative_to(ROOT)): sha(p) for p in SOURCES}


def reservation() -> dict:
    value = json.loads(RESERVATION.read_text())
    if value.get("study") != "f7-paired-location-v1" or value.get("training_only") is not True:
        raise RuntimeError("unexpected paired-location reservation")
    if value.get("evaluation_manifest_created") is not False:
        raise RuntimeError("evaluation traces must remain closed")
    return value


base.reservation = reservation


def freeze() -> dict:
    if FREEZE.exists() or (OUT / "cells").exists():
        raise FileExistsError("study already frozen or has outcomes")
    manifest_sha = sha(RESERVATION)
    protocol_sha = sha(PROTOCOL)
    value = {
        "study": "f7-paired-location-v1", "training_only": True,
        "evaluation_traces_opened": False,
        "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "reservation_sha256": manifest_sha, "protocol_sha256": protocol_sha,
        "sources_sha256": source_hashes(),
        "settings": {
            "controller": "frozen7", "network": "HOST-1", "capacity": "CAP-W2 rounded",
            "nodes": 10, "rho_nominal": 0.5, "peak_tasks_cap": 0,
            "warmup_s": 60, "measurement_s": 900, "max_drain_s": 600,
            "traces_per_workload": 4,
            "selection": "earliest decision with two distinct feasible same-target conversions; no outcomes used",
            "excamera_direction": "encode function 0 -> rebase function 1",
            "mapreduce_target": "shuffle function 2; lowest local-pressure eligible donor per node",
            "branches": ["keep", "conversion_a", "conversion_b", "both"],
            "material_p99_change": 0.01,
            "branch_timeout_s": 2700,
        },
    }
    FREEZE.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps({"freeze": str(FREEZE), "source_count": len(value["sources_sha256"]),
                      "reservation_sha256": manifest_sha}, indent=2))
    return value


def verify() -> dict:
    reservation()
    if not FREEZE.exists():
        raise FileNotFoundError(FREEZE)
    value = json.loads(FREEZE.read_text())
    if value.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("trace reservation changed after freeze")
    if value.get("protocol_sha256") != sha(PROTOCOL):
        raise RuntimeError("registration changed after freeze")
    if value.get("sources_sha256") != source_hashes():
        raise RuntimeError("frozen sources changed")
    if value.get("evaluation_traces_opened") is not False:
        raise RuntimeError("evaluation traces must remain closed")
    return value


def layout_ok(layout, sim) -> bool:
    x = np.asarray(layout, dtype=int)
    return bool(x.shape == (sim.N, sim.F) and (x >= 0).all()
                and (x.sum(axis=0) >= 1).all()
                and (x @ sim.sc.fw <= sim.sc.ecc + 1e-9).all())


def _recipient_function(app: str) -> int:
    return 1 if app == "680.excamera" else 2


def _donor_functions(app: str, recipient: int, snap: dict, node: int,
                     layout: np.ndarray, incoming: dict[tuple[int, int], int],
                     upstream: np.ndarray) -> list[int]:
    row = snap["donor_pressure_node_function"][node]
    choices = []
    allowed = (0,) if app == "680.excamera" else range(layout.shape[1])
    for donor in allowed:
        if donor == recipient or layout[node, donor] <= 0 or int(layout[:, donor].sum()) <= 1:
            continue
        pressure = row[donor]
        if pressure["idle"] <= 0 or pressure["queued"] or incoming.get((donor, node), 0):
            continue
        if upstream[node, donor] > 0:
            continue
        has_idle = any(int(item["state"]) == base.IDLE and item["request"] is None
                       and int(item["final_function"]) == donor
                       for item in snap["containers_node_function"][node][donor])
        if not has_idle:
            continue
        # MapReduce uses the least loaded eligible donor; ExCamera's donor is fixed.
        donor_rank = (int(pressure["queued"]), int(incoming.get((donor, node), 0)),
                      int(upstream[node, donor]), int(pressure["busy"] + pressure["cold"]), donor)
        choices.append((donor_rank, int(donor)))
    return [donor for _, donor in sorted(choices)]


def _pair_actions(sim, current, proposed, kind):
    proposed = np.asarray(proposed, dtype=int)
    if not layout_ok(proposed, sim):
        raise RuntimeError("F7 proposed an infeasible base layout")
    snap = base.state_snapshot(sim, kind, current)
    incoming = {(int(f), int(k)): int(n) for f, k, n in snap["incoming_work"]}
    upstream = np.asarray(snap["unfinished_upstream_node_function"], dtype=int)
    recipient = _recipient_function(_APP)
    sites = []
    for node in range(sim.N):
        pressure = snap["donor_pressure_node_function"][node][recipient]
        inc = incoming.get((recipient, node), 0)
        future = int(upstream[node, recipient])
        rec_total = int(pressure["queued"]) + inc + future
        if rec_total <= 0 or int(pressure["idle"]) > 0:
            continue
        donors = _donor_functions(_APP, recipient, snap, node, proposed, incoming, upstream)
        if not donors:
            continue
        donor = donors[0]
        donor_state = snap["donor_pressure_node_function"][node][donor]
        site = {"node": int(node), "donor": int(donor), "recipient": recipient,
                "recipient_pressure": (int(pressure["queued"]), int(inc), future),
                "donor_pressure": (int(donor_state["queued"]), int(incoming.get((donor, node), 0)),
                                   int(upstream[node, donor]), int(donor_state["busy"] + donor_state["cold"]))}
        sites.append(site)
    sites.sort(key=lambda x: (tuple(-v for v in x["recipient_pressure"]),
                              tuple(x["donor_pressure"]), x["node"]))

    selected = None
    for i, a in enumerate(sites):
        for b in sites[i + 1:]:
            if a["node"] == b["node"] or a["recipient"] != b["recipient"]:
                continue
            if _APP == "680.excamera" and (a["donor"], b["donor"]) != (0, 0):
                continue
            both_layout = proposed.copy()
            for loc in (a, b):
                both_layout[loc["node"], loc["donor"]] -= 1
                both_layout[loc["node"], loc["recipient"]] += 1
            if not layout_ok(both_layout, sim):
                continue
            selected = (a, b, both_layout)
            break
        if selected:
            break
    if selected is None:
        return None, {"pair_sites": len(sites), "eligible_pair": False,
                      "decision_kind": kind, "time_s": float(sim.now)}

    a, b, both_layout = selected
    single_layouts = []
    for loc in (a, b):
        layout = proposed.copy()
        layout[loc["node"], loc["donor"]] -= 1
        layout[loc["node"], loc["recipient"]] += 1
        if not layout_ok(layout, sim):
            raise RuntimeError("single conversion failed weighted capacity or coverage")
        single_layouts.append(layout)
    actions = []
    for label, loc, layout in (("a", a, single_layouts[0]), ("b", b, single_layouts[1])):
        actions.append({"id": f"convert_{label}:f{loc['donor']}->f{loc['recipient']}:n{loc['node']}",
                        "type": "convert", "donor_function": loc["donor"],
                        "function": loc["recipient"], "node": loc["node"],
                        "location": loc, "layout_node_function": layout.tolist()})
    both = {"id": (f"convert_both:f{a['donor']}->f{a['recipient']}:n{a['node']}+"
                    f"f{b['donor']}->f{b['recipient']}:n{b['node']}"),
            "type": "convert_pair", "donor_function": a["donor"],
            "function": a["recipient"], "node": a["node"],
            "second_node": b["node"], "second_donor_function": b["donor"],
            "locations": [a, b], "layout_node_function": both_layout.tolist()}
    meta = {"eligible_pair": True, "decision_kind": kind, "time_s": float(sim.now),
            "locations": [a, b], "single_layouts_feasible": True,
            "joint_layout_feasible": True, "counts_before": proposed.tolist(),
            "layout_both": both_layout.tolist()}
    return (actions, both, meta), {"pair_sites": len(sites), "eligible_pair": True,
                                    "decision_kind": kind, "time_s": float(sim.now)}


def _action_candidates(sim, current, proposed, kind):
    global _CAPTURED, _CAPTURE_PAIR
    if _MODE == "plain":
        return [], {}
    if not (base.WARMUP_S - base.EPS <= sim.now < base.DURATION_S - base.EPS):
        return [], {}
    if _MODE == "capture":
        if _CAPTURED:
            return [], {}
        selected, audit = _pair_actions(sim, current, proposed, kind)
        _SCAN.append(audit)
        if selected is None:
            return [], audit
        actions, both, meta = selected
        _CAPTURED, _CAPTURE_PAIR = True, (both, meta)
        return actions, audit
    if _MODE == "replay":
        target = _EXPECTED["state"]
        if kind != target["kind"] or abs(float(sim.now) - float(target["time_s"])) > base.EPS:
            return [], {}
        if sim._hash.hexdigest() != target["event_prefix"]:
            raise RuntimeError("event prefix diverged before paired replay state")
        selected, audit = _pair_actions(sim, current, proposed, kind)
        if selected is None:
            raise RuntimeError("captured paired conversion is no longer feasible")
        singles, both, _meta = selected
        regenerated = singles + [both]
        archived = _EXPECTED["alternatives"]
        if [x["id"] for x in regenerated] != [x["id"] for x in archived]:
            raise RuntimeError("paired action IDs changed at replay state")
        for left, right in zip(regenerated, archived):
            if left["layout_node_function"] != right["layout_node_function"]:
                raise RuntimeError("paired action layout changed at replay state")
        return regenerated, audit
    raise ValueError(f"unknown run mode: {_MODE}")


base.candidates = _action_candidates


def run_trace(app: str, seed: int, *, mode="capture", expected=None, action_id=None):
    global _MODE, _EXPECTED, _CAPTURED, _CAPTURE_PAIR, _SCAN, _APP
    _MODE, _EXPECTED, _CAPTURED, _CAPTURE_PAIR, _SCAN, _APP = mode, expected, False, None, [], app
    result = exchange._ORIGINAL_RUN_TRACE(app, seed, mode=mode,
                                          expected=expected, action_id=action_id)
    result["study"] = "f7-paired-location-v1"
    if mode == "capture":
        result["pair_scan"] = _SCAN
        result["pair_found"] = bool(_CAPTURED)
        if _CAPTURED:
            both, meta = _CAPTURE_PAIR
            if len(result["samples"]) != 1:
                raise RuntimeError("expected exactly one sampled paired state")
            sample = result["samples"][0]
            sample["alternatives"].append(both)
            sample["pair_metadata"] = meta
            sample["sample_class"] = "paired_pressure_opportunity"
    return result


def _safe_id(value: str) -> str:
    return value.replace(":", "_").replace("/", "-").replace(">", "-").replace("+", "_")


def _row(seed: int) -> dict:
    row = next((x for x in reservation()["training"] if int(x["seed"]) == int(seed)), None)
    if row is None:
        raise ValueError(f"seed {seed} is not in the frozen training set")
    return row


def capture(seed: int) -> dict:
    verify()
    row = _row(seed)
    path = OUT / "cells" / f"{row['app']}.s{seed}.capture.json.gz"
    if path.exists():
        raise FileExistsError(path)
    result = run_trace(row["app"], seed, mode="capture")
    base.write_json(path, result)
    return result


def _validate_branch(captured: dict, branch: dict, action_id: str) -> None:
    if branch["scenario"] != captured["scenario"]:
        raise RuntimeError("scenario, arrivals or initial layout differ")
    if branch["service_draw_hash"] != captured["service_draw_hash"]:
        raise RuntimeError("keyed service-duration draws differ")
    if base.arrivals_by_id(branch["request_log"]) != base.arrivals_by_id(captured["request_log"]):
        raise RuntimeError("request IDs or arrival timestamps differ")
    if {int(row[0]) for row in branch["request_log"]} != {int(row[0]) for row in captured["request_log"]}:
        raise RuntimeError("request cohort differs")
    if branch["metrics"]["n_completed"] != captured["metrics"]["n_completed"] or branch["metrics"]["n_unfinished"]:
        raise RuntimeError("branch did not complete the captured cohort")
    sample = captured["samples"][0]
    expected_match = [{"id": sample["id"], "prefix": sample["state"]["event_prefix"],
                       "signature": sample["state_signature"], "time_s": sample["state"]["time_s"]}]
    if branch["matched_state"] != expected_match:
        raise RuntimeError(f"{action_id} did not start at the captured state")
    if action_id != "native" and branch["action_applied"] != 1:
        raise RuntimeError("registered layout intervention was not applied exactly once")
    if action_id == "native" and branch["action_applied"] != 0:
        raise RuntimeError("keep branch unexpectedly applied an intervention")


def run_seed(seed: int) -> None:
    verify()
    row = _row(seed)
    directory = OUT / "cells"
    directory.mkdir(parents=True, exist_ok=True)
    status_path = directory / f"{row['app']}.s{seed}.status.json"
    if status_path.exists() and json.loads(status_path.read_text()).get("state") == "complete":
        print(f"already complete {row['app']} s{seed}", flush=True)
        return
    status = {"app": row["app"], "seed": seed, "state": "running", "branches_done": 0,
              "branches_total": 5, "updated_epoch_s": time.time()}
    status_path.write_text(json.dumps(status) + "\n")
    try:
        capture_path = directory / f"{row['app']}.s{seed}.capture.json.gz"
        if capture_path.exists():
            with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
                captured = json.load(stream)
            if captured.get("freeze_sha256") != sha(FREEZE):
                raise RuntimeError("capture came from a different source freeze")
        else:
            captured = capture(seed)
        if not captured.get("pair_found"):
            status.update(state="no_feasible_pair", branches_total=1, branches_done=1,
                          finished_epoch_s=time.time())
            status_path.write_text(json.dumps(status) + "\n")
            print(f"no eligible paired locations {row['app']} s{seed}", flush=True)
            return
        branches = {}
        expected = captured["samples"][0]
        for action_id in ("native", *[x["id"] for x in expected["alternatives"]]):
            out_path = directory / f"{row['app']}.s{seed}.{_safe_id(action_id)}.json.gz"
            if out_path.exists():
                with gzip.open(out_path, "rt", encoding="utf-8") as stream:
                    branch = json.load(stream)
            else:
                branch = run_trace(row["app"], seed, mode="replay", expected=expected,
                                   action_id=action_id)
                _validate_branch(captured, branch, action_id)
                base.write_json(out_path, branch)
            _validate_branch(captured, branch, action_id)
            branches[action_id] = branch
            status["branches_done"] += 1
            status["updated_epoch_s"] = time.time()
            status_path.write_text(json.dumps(status) + "\n")
        base.compare_parity(captured, branches["native"])
        summary = {"study": "f7-paired-location-v1", "app": row["app"], "seed": seed,
                   "trace_row": row["trace_row"], "trace_offset_min": row["trace_offset_min"],
                   "freeze_sha256": sha(FREEZE), "pair_metadata": expected["pair_metadata"],
                   "branches": {name: {"metrics": value["metrics"], "resources": value["resources"]}
                                for name, value in branches.items()},
                   "same_state_all_branches": True, "complete_cohort_all_branches": True}
        summary_path = directory / f"{row['app']}.s{seed}.summary.json"
        summary_path.write_text(json.dumps(summary, indent=2) + "\n")
        status.update(state="complete", finished_epoch_s=time.time())
        status_path.write_text(json.dumps(status) + "\n")
        print(f"completed {row['app']} s{seed}: keep, A, B, both", flush=True)
    except BaseException as exc:
        status.update(state="failed", error=f"{type(exc).__name__}: {exc}", updated_epoch_s=time.time())
        status_path.write_text(json.dumps(status) + "\n")
        raise


def run_grid():
    verify()
    for row in reservation()["training"]:
        run_seed(int(row["seed"]))


def summarize() -> None:
    verify()
    rows = []
    for row in reservation()["training"]:
        path = OUT / "cells" / f"{row['app']}.s{row['seed']}.summary.json"
        status = OUT / "cells" / f"{row['app']}.s{row['seed']}.status.json"
        if not path.exists():
            state = json.loads(status.read_text()).get("state") if status.exists() else "pending"
            rows.append({"app": row["app"], "seed": row["seed"], "status": state})
            continue
        value = json.loads(path.read_text())
        branches = value["branches"]
        capture_path = OUT / "cells" / f"{row['app']}.s{row['seed']}.capture.json.gz"
        with gzip.open(capture_path, "rt", encoding="utf-8") as stream:
            captured = json.load(stream)
        names = ["native", *[x["id"] for x in captured["samples"][0]["alternatives"]]]
        keep = branches["native"]["metrics"]["p99_makespan"]
        p99 = {name: branches[name]["metrics"]["p99_makespan"] for name in names}
        cross = {name: branches[name]["resources"]["cross_host_mb"] /
                 branches[name]["metrics"]["n_completed"] for name in names}
        rows.append({"app": row["app"], "seed": row["seed"], "status": "complete",
                     "p99_s": p99, "delta_p99_pct_vs_keep":
                     {name: 100.0 * (v - keep) / keep for name, v in p99.items()},
                     "cross_host_mb_per_completed": cross})
    out = OUT / "summary.json"
    out.write_text(json.dumps({"study": "f7-paired-location-v1", "traces": rows}, indent=2) + "\n")
    print(json.dumps({"summary": str(out), "traces": rows}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("freeze")
    sub.add_parser("verify")
    p = sub.add_parser("run-seed"); p.add_argument("--seed", type=int, required=True)
    sub.add_parser("run-grid")
    sub.add_parser("summary")
    args = parser.parse_args()
    if args.cmd == "freeze": freeze()
    elif args.cmd == "verify": print(json.dumps(verify(), indent=2))
    elif args.cmd == "run-seed": run_seed(args.seed)
    elif args.cmd == "run-grid": run_grid()
    elif args.cmd == "summary": summarize()


if __name__ == "__main__":
    main()
