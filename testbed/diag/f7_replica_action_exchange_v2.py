"""Matched keep/remove/convert replays at pressure-driven F7 decisions."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import f7_replica_action_study as base

OUT = Path(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_OUT",
                          str(ROOT / "results/host-network/f7-replica-exchange-v2")))
RESERVATION = OUT / "trace-reservation.json"
FREEZE = OUT / "freeze.json"
PROTOCOL = Path(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_PROTOCOL",
                               str(ROOT / "knowledge/synthesis/f7-replica-exchange-study-v2.md")))
RESERVER = Path(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_RESERVER",
                               str(ROOT / "testbed/diag/reserve_f7_replica_exchange_v2.py")))
RUNNER = Path(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_RUNNER",
                             str(ROOT / "testbed/diag/f7_replica_action_exchange_v2.py")))
_CODE_FILES = {p for folder in (ROOT / "dfps", ROOT / "testbed")
               for p in folder.rglob("*.py")}
_SUPPORT_FILES = {
    RUNNER, RESERVER, PROTOCOL,
    ROOT / "testbed/sebs_profiles.json",
    ROOT / "data/traces_cache/F1_dev_top200_devsel.npy",
    ROOT / "testbed/network_profiles/host1-lan-120.json",
    ROOT / "config/assumptions.yaml", ROOT / "config/paper_constants.yaml",
    ROOT / "output/data-analysis/frozen2.py",
    ROOT / "output/data-analysis/d3s_headroom.py",
    ROOT / "output/data-analysis/frozen_sweep.py",
    ROOT / "output/data-analysis/new_layer_sweep.py",
}
_WORKFLOW_DEFINITIONS = set((ROOT / "input/data/workflows/sebs-flow/600.workflows").glob("*/definition.json"))
SOURCES = tuple(sorted(_CODE_FILES | _SUPPORT_FILES | _WORKFLOW_DEFINITIONS))

base.OUT = OUT
base.RESERVATION = RESERVATION
base.FREEZE = FREEZE
base.SOURCE_FILES = tuple(str(path.relative_to(ROOT)) for path in SOURCES)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes():
    missing = [str(x) for x in SOURCES if not x.is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    return {str(x.relative_to(ROOT)): sha(x) for x in SOURCES}


def reservation():
    data = json.loads(RESERVATION.read_text())
    if data.get("study") != "f7-replica-exchange-v2" or not data.get("training_only"):
        raise RuntimeError("unexpected exchange trace reservation")
    if data.get("evaluation_manifest_created") is not False:
        raise RuntimeError("evaluation traces must remain closed")
    return data


def freeze():
    if FREEZE.exists() or (OUT / "cells").exists():
        raise FileExistsError("study already frozen or has outcomes")
    manifest_hash = sha(RESERVATION)
    settings = {
        "controller": "frozen7", "network": "HOST-1", "capacity": "CAP-W2 rounded",
        "nodes": 10, "arrivals": "Azure 2019 F1 development span", "rho": 0.5,
        "peak_tasks_cap": 0, "warmup_s": 60, "measurement_s": 900, "max_drain_s": 600,
        "decision_sampling": "all existing F7 scheduled and between-relayout decisions",
        "sample_strata": ["scheduled_opportunity_pre", "scheduled_control_pre",
                          "between_opportunity_pre", "between_control_pre",
                          "scheduled_opportunity_post", "scheduled_control_post",
                          "between_opportunity_post", "between_control_post"],
        "max_states_per_trace": 8,
        "recipient_order": "opportunity: descending (local queued, incoming, unfinished-upstream); control: descending (incoming, unfinished-upstream); then node/function index",
        "donor_order": "idle, zero local queued/incoming/unfinished-upstream work, then lowest pressure and function index",
        "choices": ["keep F7 layout", "remove selected idle donor", "convert same donor to queued function on same node"],
        "branch_timeout_s": 2700,
    }
    value = {"study": "f7-replica-exchange-v2", "training_only": True,
             "evaluation_traces_opened": False, "frozen_at": base.time.strftime("%Y-%m-%dT%H:%M:%SZ", base.time.gmtime()),
             "reservation_sha256": manifest_hash, "protocol_sha256": sha(PROTOCOL),
             "sources_sha256": source_hashes(), "settings": settings}
    FREEZE.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps({"frozen": str(FREEZE), "source_count": len(value["sources_sha256"]),
                      "reservation_sha256": manifest_hash}, indent=2))


def refreeze_after_pilot():
    """Preserve the parity-pilot freeze, then freeze the amended outcome reservation."""
    if not FREEZE.exists() or not (OUT / "pilot" / "690.ml.s2344.json").exists():
        raise RuntimeError("expected the completed seed-2344 parity pilot")
    cells = OUT / "cells"
    if cells.exists() and any(cells.iterdir()):
        raise RuntimeError("outcome cell data exists; refusing to change the reservation")
    old_freeze = json.loads(FREEZE.read_text())
    pilot_freeze = OUT / "pilot-freeze.json"
    if not pilot_freeze.exists():
        pilot_freeze.write_text(json.dumps(old_freeze, indent=2) + "\n")
    else:
        old_bytes = FREEZE.read_bytes()
        archive = OUT / f"intermediate-freeze-{hashlib.sha256(old_bytes).hexdigest()[:12]}.json"
        if not archive.exists():
            archive.write_bytes(old_bytes)
    FREEZE.unlink()
    try:
        freeze()
        current = json.loads(FREEZE.read_text())
        reservation_data = reservation()
        current["pilot_only_excluded"] = reservation_data.get("pilot_only_excluded", [])
        current["pre_outcome_amendment"] = (
            "Seed 2344 was used only for the parity pilot. It was replaced from metadata before outcome runs "
            "so the outcome set still contains three traces per workflow.")
        FREEZE.write_text(json.dumps(current, indent=2) + "\n")
    except BaseException:
        # Keep the old freeze recoverable if the amended freeze could not be made.
        if not FREEZE.exists():
            FREEZE.write_text(json.dumps(old_freeze, indent=2) + "\n")
        raise
    print(json.dumps({"pilot_freeze_preserved": str(pilot_freeze),
                      "new_freeze": str(FREEZE),
                      "pilot_seed_excluded": reservation_data.get("pilot_only_excluded"),
                      "reservation_sha256": sha(RESERVATION)}, indent=2))


def verify():
    reservation()
    if not FREEZE.exists():
        raise FileNotFoundError(FREEZE)
    frozen = json.loads(FREEZE.read_text())
    if frozen.get("reservation_sha256") != sha(RESERVATION):
        raise RuntimeError("reservation changed after freeze")
    if frozen.get("protocol_sha256") != sha(PROTOCOL):
        raise RuntimeError("protocol changed after freeze")
    if frozen.get("sources_sha256") != source_hashes():
        raise RuntimeError("source changed after freeze")
    if frozen.get("evaluation_traces_opened") is not False:
        raise RuntimeError("evaluation split must remain closed")
    return frozen


base.reservation = reservation
base.verify = verify

_MODE = None
_EXPECTED = None
_SAMPLED = set()
_SCAN = []
_SAMPLE_STRATUM = {}


def snapshot_with_upstream(sim, kind, current):
    snap = _ORIGINAL_SNAPSHOT(sim, kind, current)
    future = np.zeros((sim.F, sim.N), dtype=int)
    graphs = {int(row["workflow"]): row for row in snap["workflow_graphs"]}
    for req in snap["unfinished_workflows"]:
        graph = graphs[int(req["workflow"])]
        if req["planned_nodes"] is None:
            continue
        for task, count in enumerate(req["parent_counts_pending"]):
            if count > 0:
                function = int(graph["task_functions"][task])
                node = int(req["planned_nodes"][task])
                future[function, node] += 1
    snap["unfinished_upstream_node_function"] = future.T.tolist()
    return snap


_ORIGINAL_SNAPSHOT = base.state_snapshot
base.state_snapshot = snapshot_with_upstream


def layout_ok(layout, sim):
    x = np.asarray(layout, dtype=int)
    return (x.shape == (sim.N, sim.F) and (x >= 0).all() and (x.sum(axis=0) >= 1).all()
            and (x @ sim.sc.fw <= sim.sc.ecc + 1e-9).all())


def action_options(sim, current, proposed, kind, sample_class=None):
    current = np.asarray(current, dtype=int)
    base_layout = np.asarray(proposed, dtype=int)
    if not layout_ok(base_layout, sim):
        raise RuntimeError("F7 proposed an infeasible base layout")
    snap = base.state_snapshot(sim, kind, current)
    queue = snap["donor_pressure_node_function"]
    incoming = {(int(f), int(k)): int(n) for f, k, n in snap["incoming_work"]}
    upstream = np.asarray(snap["unfinished_upstream_node_function"], dtype=int)
    opportunities, controls = [], []
    pressure_targets = 0
    ordinary_targets = 0
    for node in range(sim.N):
        for recipient in range(sim.F):
            q = int(queue[node][recipient]["queued"])
            inc = incoming.get((recipient, node), 0)
            future = int(upstream[node, recipient])
            idle_recipient = int(queue[node][recipient]["idle"])
            if q > 0 and idle_recipient == 0:
                target_class = "opportunity"
                pressure_targets += 1
            elif q == 0 and (inc > 0 or future > 0):
                target_class = "control"
                ordinary_targets += 1
            else:
                continue
            for donor in range(sim.F):
                if donor == recipient or base_layout[node, donor] <= 0:
                    continue
                if int(base_layout[:, donor].sum()) <= 1:
                    continue
                donor_state = queue[node][donor]
                if donor_state["idle"] <= 0 or donor_state["queued"] or incoming.get((donor, node), 0):
                    continue
                if int(upstream[node, donor]) > 0:
                    continue
                instances = snap["containers_node_function"][node][donor]
                if not any(int(item["state"]) == base.IDLE and item["request"] is None
                           and int(item["final_function"]) == donor for item in instances):
                    continue
                removed = base_layout.copy()
                removed[node, donor] -= 1
                converted = removed.copy()
                converted[node, recipient] += 1
                if not layout_ok(removed, sim) or not layout_ok(converted, sim):
                    continue
                pressure = (q, inc, future) if target_class == "opportunity" else (inc, future, q)
                donor_pressure = sum(int(donor_state[key]) for key in ("queued", "cold", "busy"))
                pair = (pressure, donor_pressure, node, recipient, donor, removed, converted)
                (opportunities if target_class == "opportunity" else controls).append(pair)
    _SCAN.append({"time_s": float(sim.now), "kind": kind,
                  "opportunities": len(opportunities), "ordinary_controls": len(controls),
                  "queued_targets_without_idle_replica": pressure_targets,
                  "queued_targets_with_idle_replica": ordinary_targets,
                  "queued_by_function": [sum(row[f]["queued"] for row in queue) for f in range(sim.F)],
                  "incoming_by_function": [sum(n for (f, _), n in incoming.items() if f == j)
                                            for j in range(sim.F)],
                  "unfinished_upstream_by_function": upstream.sum(axis=0).astype(int).tolist()})
    if _MODE != "capture":
        # Replay regenerates the pair from the matched observable state below.
        if _MODE != "replay":
            return [], {}
    kind_class = "between" if kind == "between_mover_tick" else "scheduled"
    half = "pre" if sim.now < base.MIDPOINT_S - base.EPS else "post"
    options = opportunities if opportunities else []
    category = "opportunity"
    if sample_class == "control":
        options, category = controls, "control"
    if sample_class is None:
        # Fill both classes independently, taking the first available state in each stratum.
        if opportunities and f"{kind_class}_opportunity_{half}" not in _SAMPLED:
            category, options = "opportunity", opportunities
        elif controls and f"{kind_class}_control_{half}" not in _SAMPLED:
            category, options = "control", controls
        else:
            return [], {"remove": {"feasible_unique": len(controls) + len(opportunities)}}
    stratum = f"{kind_class}_{category}_{half}"
    if not options or (_MODE == "capture" and stratum in _SAMPLED):
        return [], {"remove": {"feasible_unique": len(controls) + len(opportunities)}}
    options.sort(key=lambda x: (tuple(-v for v in x[0]), x[1], x[2], x[3], x[4]))
    _, _, node, recipient, donor, removed, converted = options[0]
    selected = [
        {"id": f"remove:f{donor}:n{node}", "type": "remove", "function": donor,
         "node": node, "layout_node_function": removed.tolist()},
        {"id": f"convert:f{donor}->f{recipient}:n{node}", "type": "convert",
         "donor_function": donor, "function": recipient, "node": node,
         "layout_node_function": converted.tolist()},
    ]
    _SAMPLED.add(stratum)
    _SAMPLE_STRATUM[(kind, round(float(sim.now), 9))] = stratum
    return selected, {"remove": {"feasible_unique": len(controls) + len(opportunities)},
                      "convert": {"feasible_unique": len(opportunities)}}


def candidates(sim, current, proposed, kind):
    if _MODE == "plain":
        return [], {}
    if _MODE == "replay" and _EXPECTED is not None:
        if (kind == _EXPECTED["state"]["kind"]
                and abs(float(sim.now) - float(_EXPECTED["state"]["time_s"])) <= base.EPS):
            if sim._hash.hexdigest() != _EXPECTED["state"]["event_prefix"]:
                raise RuntimeError("event prefix diverged before replay state")
            pair = action_options(sim, current, proposed, kind, _EXPECTED.get("sample_class"))
            observed = pair[0]
            if [x["id"] for x in observed] != [x["id"] for x in _EXPECTED["alternatives"]]:
                raise RuntimeError("reconstructed action pair differs from captured state")
            for left, right in zip(observed, _EXPECTED["alternatives"]):
                if left["layout_node_function"] != right["layout_node_function"]:
                    raise RuntimeError("reconstructed layout differs from capture")
            return observed, pair[1]
        return [], {}
    return action_options(sim, current, proposed, kind)


def bucket(kind, now):
    return f"{kind}@{float(now):.9f}"


base.candidates = candidates
base._bucket = bucket
_ORIGINAL_RUN_TRACE = base.run_trace


def run_trace(app, seed, *, mode="capture", expected=None, action_id=None):
    global _MODE, _EXPECTED, _SCAN, _SAMPLED, _SAMPLE_STRATUM
    _MODE, _EXPECTED = mode, expected
    _SCAN, _SAMPLED, _SAMPLE_STRATUM = [], set(), {}
    result = _ORIGINAL_RUN_TRACE(app, seed, mode=mode, expected=expected, action_id=action_id)
    result["study"] = "f7-replica-exchange-v2"
    if mode == "capture":
        for sample in result["samples"]:
            state = sample["state"]
            sample["stratum"] = _SAMPLE_STRATUM[(state["kind"], round(float(state["time_s"]), 9))]
            sample["sample_class"] = "opportunity" if "_opportunity_" in sample["stratum"] else "control"
            sample["alternatives"] = sample["alternatives"][:2]
        result["opportunity_scan"] = _SCAN
        result["scan_totals"] = {
            "decision_events": len(_SCAN),
            "opportunity_events": sum(x["opportunities"] > 0 for x in _SCAN),
            "ordinary_control_events": sum(x["ordinary_controls"] > 0 for x in _SCAN),
            "feasible_opportunity_pairs": sum(x["opportunities"] for x in _SCAN),
            "feasible_control_pairs": sum(x["ordinary_controls"] for x in _SCAN),
            "sampled_strata": sorted(_SAMPLED),
        }
    return result


base.run_trace = run_trace


def capture(seed):
    verify()
    row = next((x for x in reservation()["training"] if int(x["seed"]) == seed), None)
    if row is None:
        raise ValueError("seed is not in the training reservation")
    path = OUT / "cells" / f"{row['app']}.s{seed}.capture.json.gz"
    if path.exists():
        raise FileExistsError(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    value = run_trace(row["app"], seed, mode="capture")
    base.write_json(path, value)
    print(f"captured {row['app']} seed={seed}: {len(value['samples'])} representative states, "
          f"{value['scan_totals']['decision_events']} decisions scanned", flush=True)


base.capture = capture


def pilot(seed):
    verify()
    row = next((x for x in reservation()["training"] if int(x["seed"]) == seed), None)
    if row is None:
        raise ValueError("pilot seed is not reserved")
    plain = run_trace(row["app"], seed, mode="plain")
    captured = run_trace(row["app"], seed, mode="capture")
    base.compare_parity(plain, captured)
    selected = next((x for x in captured["samples"] if x["sample_class"] == "opportunity"), None)
    if selected is None:
        selected = next(iter(captured["samples"]), None)
    if selected is None:
        raise RuntimeError("pilot found no replayable three-way decision state")
    index = captured["samples"].index(selected)
    control = run_trace(row["app"], seed, mode="replay", expected=selected, action_id="native")
    base.compare_parity(captured, control)
    branches = {}
    for action in selected["alternatives"]:
        result = run_trace(row["app"], seed, mode="replay", expected=selected, action_id=action["id"])
        if result["scenario"] != captured["scenario"]:
            raise RuntimeError("pilot branch scenario differs")
        if result["service_draw_hash"] != captured["service_draw_hash"]:
            raise RuntimeError("pilot branch service draws differ")
        if base.arrivals_by_id(captured["request_log"]) != base.arrivals_by_id(result["request_log"]):
            raise RuntimeError("pilot branch arrivals differ")
        if result["metrics"]["n_completed"] != captured["metrics"]["n_completed"] or result["metrics"]["n_unfinished"]:
            raise RuntimeError("pilot branch failed to complete the same cohort")
        branches[action["type"]] = result["metrics"]
    result = {"seed": seed, "app": row["app"], "sample_class": selected["sample_class"],
              "state_index": index, "capture_matches_plain": True,
              "native_replay_matches_capture": True,
              "remove_convert_same_state": True, "branch_metrics": branches,
              "scan_totals": captured["scan_totals"]}
    path = OUT / "pilot" / f"{row['app']}.s{seed}.json"
    base.write_json(path, result)
    print(json.dumps(result, indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("freeze")
    subs.add_parser("refreeze-after-pilot")
    subs.add_parser("verify")
    p = subs.add_parser("pilot")
    p.add_argument("--seed", type=int, required=True)
    p = subs.add_parser("capture"); p.add_argument("--seed", type=int, required=True)
    p = subs.add_parser("replay"); p.add_argument("--seed", type=int, required=True)
    p.add_argument("--state", type=int, required=True); p.add_argument("--action", required=True)
    p = subs.add_parser("run-seed"); p.add_argument("--seed", type=int, required=True)
    subs.add_parser("run-grid")
    args = parser.parse_args()
    if args.command == "freeze": freeze()
    elif args.command == "refreeze-after-pilot": refreeze_after_pilot()
    elif args.command == "verify": print(json.dumps(verify(), indent=2))
    elif args.command == "pilot": pilot(args.seed)
    elif args.command == "capture": base.capture(args.seed)
    elif args.command == "replay": base.replay(args.seed, args.state, args.action)
    elif args.command == "run-seed": base.run_seed(args.seed)
    elif args.command == "run-grid": base.run_grid()


if __name__ == "__main__":
    main()
