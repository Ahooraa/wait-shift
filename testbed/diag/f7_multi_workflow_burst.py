"""Stage A matched F7 multi-workflow burst test.

Registration: knowledge/synthesis/f7-multi-workflow-burst-p99.md.
Only Stage A's 12 cells are implemented here. There is deliberately no Stage B
entry point. Arrival and keyed service-draw parity are a mandatory preflight.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from dfps.nsga2 import PlacementProblem  # noqa: E402
from dfps.sim import COLD, IDLE  # noqa: E402
from testbed import frozen_live as FL  # noqa: E402
from testbed import sebs_scenario as S  # noqa: E402

OUT = ROOT / "results/host-network/f7-multi-workflow-burst-v1"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
RESERVATION = OUT / "trace-reservation.json"
PRECHECK = OUT / "preflight.json"
INPUTS = OUT / "inputs"
WARMUP_S, STEP_S, END_S = 13.0, 13.0, 613.0
RHO_PER_APP = 0.4
N_LOGICAL = 10
HELD_OUT = {7, 8, 9, 10}
START_SEED = 10000
N_TRACES = 4
EXTENSIONS = (".json", ".json.gz", ".jsonl", ".jsonl.gz")
FILENAME_SEED = re.compile(r"(?:^|[._-])s(\d+)(?:[._-]|$)")
SEED_FIELD = re.compile(rb'"(?:seed|trace_seed|seed_id|reserved_seed)"\s*:\s*(-?\d+)')
SEED_LIST = re.compile(rb'"(?:seeds|reserved_seeds|training_seeds|evaluation_seeds)"\s*:\s*\[([^\]]{0,65536})\]')
INT = re.compile(rb"-?\d+")
PAIR = {
    "mr-video": {"A": "660.map-reduce", "B": "650.vid"},
    "ml-excamera": {"A": "690.ml", "B": "680.excamera"},
}
APP_CODE = {"660.map-reduce": 17, "650.vid": 23, "690.ml": 31, "680.excamera": 47}
ARMS = ("mixed", "A-alone", "B-alone")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def digest_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_ids_from_manifest(path: Path, used: set[int]) -> None:
    # Reservation/manifest files are metadata, not simulator outcome records.
    opener = __import__("gzip").open if path.name.endswith(".gz") else open
    with opener(path, "rb") as stream:
        raw = stream.read()
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        for hit in SEED_FIELD.finditer(raw):
            used.add(int(hit.group(1)))
        for hit in SEED_LIST.finditer(raw):
            used.update(int(x) for x in INT.findall(hit.group(1)))
        return

    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                k = str(key).lower()
                if k in {"seed", "trace_seed", "seed_id", "reserved_seed"}:
                    try:
                        used.add(int(child))
                    except (TypeError, ValueError):
                        pass
                elif k in {"seeds", "reserved_seeds", "training_seeds", "evaluation_seeds", "held_out_seeds"}:
                    vals = child if isinstance(child, (list, tuple)) else [child]
                    for item in vals:
                        try:
                            used.add(int(item))
                        except (TypeError, ValueError):
                            pass
                visit(child)
        elif isinstance(value, (list, tuple)):
            for child in value:
                visit(child)
    visit(obj)


def reserve_metadata_only() -> dict:
    if OUT.exists():
        if RESERVATION.exists():
            return json.loads(RESERVATION.read_text())
        raise FileExistsError(f"study output exists without its reservation: {OUT}")
    used: set[int] = set(HELD_OUT)
    roots = [ROOT / "results", Path.home() / "testbed-results"]
    files_scanned = manifests_scanned = header_bytes = 0
    for root in roots:
        if not root.exists():
            continue
        for base, _dirs, names in os.walk(root):
            for name in names:
                if not name.endswith(EXTENSIONS):
                    continue
                path = Path(base) / name
                if path.is_relative_to(OUT):
                    continue
                m = FILENAME_SEED.search(name)
                if m:
                    used.add(int(m.group(1)))
                if "reservation" in name.lower() or "manifest" in name.lower():
                    read_ids_from_manifest(path, used)
                    manifests_scanned += 1
                else:
                    opener = __import__("gzip").open if name.endswith(".gz") else open
                    with opener(path, "rb") as stream:
                        prefix = stream.read(65536)
                    header_bytes += len(prefix)
                    used.update(int(x) for x in SEED_FIELD.findall(prefix))
                    for hit in SEED_LIST.finditer(prefix):
                        used.update(int(x) for x in INT.findall(hit.group(1)))
                files_scanned += 1

    chosen: list[int] = []
    seed = START_SEED
    while len(chosen) < N_TRACES:
        if seed not in used:
            chosen.append(seed)
        seed += 1
    manifest = {
        "study": "f7-multi-workflow-burst-v1",
        "status": "reserved-before-outcomes",
        "reserved_on": "2026-12-11",
        "metadata_only": True,
        "outcomes_read_for_selection": False,
        "held_out_seeds_excluded": sorted(HELD_OUT),
        "selection_rule": f"First {N_TRACES} unused integer seeds from {START_SEED}, after scanning result/manifest identifiers only.",
        "roots_scanned": [str(p) for p in roots],
        "files_scanned": files_scanned,
        "reservation_manifests_scanned": manifests_scanned,
        "result_header_bytes_read": header_bytes,
        "reserved_seeds": chosen,
        "trace_design": "Four distinct Poisson/capacity RNG seeds; two per fixed workload pair. Distinct seeds define independent realizations.",
        "pair_trace_assignment": {
            "mr-video": chosen[:2],
            "ml-excamera": chosen[2:],
        },
    }
    OUT.mkdir(parents=True, exist_ok=False)
    RESERVATION.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def scenario(pair: str, seed: int):
    apps = [PAIR[pair]["A"], PAIR[pair]["B"]]
    sc, sampler = S.build(seed, rho=RHO_PER_APP, ne=N_LOGICAL, duration_s=END_S,
                          mix="uniform", weights="memory", apps=apps,
                          arrivals="poisson", network_model="HOST-1",
                          network_profile=str(PROFILE))
    if sc.meta.get("capacity_model") != "CAP-W2" or sc.meta.get("network_model") != "HOST-1":
        raise RuntimeError("scenario did not build with the registered CAP-W2/HOST-1 model")
    X0 = PlacementProblem(sc.network, sc.ecc,
                          np.asarray([f.exec_time for f in sc.functions]),
                          fw=sc.fw).random(np.random.default_rng(int(seed)))
    if np.any(np.asarray(X0).sum(axis=0) == 0):
        raise RuntimeError(f"random initial layout omits a function for {pair}, seed {seed}")
    if not np.all(np.asarray(X0, dtype=int) @ np.asarray(sc.fw) <= sc.ecc + 1e-9):
        raise RuntimeError("initial layout violates capacity")
    return sc, sampler, X0


def stable_request_key(wid: int, ordinal: int) -> int:
    # The pair-local workflow ordinal is stable when the other workflow is absent.
    return (wid + 1) * 1_000_000 + int(ordinal)


def make_stream(sc, wid: int, app: str, seed: int, start: float, rate: float):
    rng = np.random.default_rng(np.random.SeedSequence([int(seed), APP_CODE[app], 0xF7B017]))
    out = []
    t = float(start) + float(rng.exponential(1.0 / rate))
    ordinal = 0
    while t < END_S:
        out.append({"t": float(t), "wid": int(wid), "app": app,
                    "ordinal": ordinal, "origin": int(rng.integers(0, N_LOGICAL)),
                    "stable_req": stable_request_key(wid, ordinal)})
        ordinal += 1
        t += float(rng.exponential(1.0 / rate))
    return out


def make_inputs(pair: str, seed: int):
    sc, sampler, X0 = scenario(pair, seed)
    a_app, b_app = PAIR[pair]["A"], PAIR[pair]["B"]
    work = list(map(float, sc.meta["work_per_request_s"]))
    rates = [RHO_PER_APP * float(sc.ecc.sum()) / w for w in work]
    streams = {
        a_app: make_stream(sc, 0, a_app, seed, 0.0, rates[0]),
        b_app: make_stream(sc, 1, b_app, seed, STEP_S, rates[1]),
    }
    arm_records = {
        "mixed": sorted(streams[a_app] + streams[b_app], key=lambda x: (x["t"], x["wid"], x["ordinal"])),
        "A-alone": list(streams[a_app]),
        "B-alone": list(streams[b_app]),
    }
    for arm, recs in arm_records.items():
        recs.sort(key=lambda x: (x["t"], x["wid"], x["ordinal"]))
    # Construct stable per-arm simulation request IDs in the exact insertion order
    # that Sim uses when scheduling these sorted arrival events.
    rid_maps = {arm: {i: int(rec["stable_req"]) for i, rec in enumerate(recs)}
                for arm, recs in arm_records.items()}
    # Hash every potential keyed task draw, independently of scheduling order.
    draw_hashes = {}
    draw_counts = {}
    draw_xors = {}
    for app, records in streams.items():
        wid = 0 if app == a_app else 1
        wf = sc.workflows[wid]
        h = hashlib.sha256()
        xor = 0
        n = 0
        for rec in records:
            for task, f in enumerate(wf.ft):
                val = float(sampler.for_run(int(f), int(rec["stable_req"]), int(task)))
                payload = struct.pack("<IIII", APP_CODE[app], int(rec["ordinal"]), int(task), int(f)) + struct.pack("<d", val)
                h.update(payload)
                xor ^= int.from_bytes(hashlib.sha256(payload).digest(), "big")
                n += 1
        draw_hashes[app] = h.hexdigest()
        draw_counts[app] = n
        draw_xors[app] = f"{xor:064x}"
    arm_draw_hashes = {}
    arm_draw_counts = {}
    arm_draw_xors = {}
    arm_runtime_xors = {}
    for arm, records in arm_records.items():
        per_app = {}
        per_count = {}
        per_xor = {}
        per_runtime_xor = {}
        for app in (a_app, b_app):
            h = hashlib.sha256()
            xor = 0
            runtime_xor = 0
            n = 0
            for rid, rec in enumerate(records):
                if rec["app"] != app:
                    continue
                wid = int(rec["wid"])
                wf = sc.workflows[wid]
                for task, f in enumerate(wf.ft):
                    val = float(sampler.for_run(int(f), int(rec["stable_req"]), int(task)))
                    payload = struct.pack("<IIII", APP_CODE[app], int(rec["ordinal"]), int(task), int(f)) + struct.pack("<d", val)
                    h.update(payload)
                    xor ^= int.from_bytes(hashlib.sha256(payload).digest(), "big")
                    runtime_payload = struct.pack("<III", int(rec["stable_req"]), int(task), int(f)) + struct.pack("<d", val)
                    runtime_xor ^= int.from_bytes(hashlib.sha256(runtime_payload).digest(), "big")
                    n += 1
            per_app[app] = h.hexdigest()
            per_count[app] = n
            per_xor[app] = f"{xor:064x}"
            per_runtime_xor[app] = f"{runtime_xor:064x}"
        arm_draw_hashes[arm], arm_draw_counts[arm], arm_draw_xors[arm] = per_app, per_count, per_xor
        arm_runtime_xors[arm] = per_runtime_xor
    # Input bytes have a fixed canonical form; the same bytes are used for hashes and saved JSONL.
    stream_bytes = {}
    for app, records in streams.items():
        stream_bytes[app] = b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n" for r in records)
    arm_hashes = {}
    for arm, records in arm_records.items():
        arm_hashes[arm] = sha(b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n" for r in records))
    # Exact shared-stream, CRN, and input-identity preflight assertions.
    assert stream_bytes[a_app] == b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                                                    for r in arm_records["mixed"] if r["app"] == a_app)
    assert stream_bytes[b_app] == b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                                                    for r in arm_records["mixed"] if r["app"] == b_app)
    assert stream_bytes[a_app] == b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                                                    for r in arm_records["A-alone"])
    assert stream_bytes[b_app] == b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n"
                                                    for r in arm_records["B-alone"])
    assert arm_draw_hashes["mixed"][a_app] == arm_draw_hashes["A-alone"][a_app]
    assert arm_draw_hashes["mixed"][b_app] == arm_draw_hashes["B-alone"][b_app]
    assert min((r["t"] for r in streams[b_app]), default=math.inf) > STEP_S
    assert all(r["t"] < END_S for r in arm_records["mixed"])
    assert len(set(sc.ecc.tolist())) > 0
    layout_hash = sha(np.asarray(X0, dtype="<i8").tobytes())
    scenario_hash = sha(canonical({
        "functions": [[f.id, f.exec_time, f.cold_start] for f in sc.functions],
        "workflows": [{"id": w.id, "n": w.n, "parents": w.parents, "children": w.children,
                       "ft": w.ft, "ss": sorted([[u, v, s] for (u, v), s in w.ss.items()]),
                       "input_size": w.input_size} for w in sc.workflows],
        "ecc": sc.ecc.tolist(), "esc": sc.esc.tolist(), "fw": sc.fw.tolist(),
        "network_model": sc.network.model, "hosts": sc.network.hosts.tolist(),
        "h": np.asarray(sc.network.h).tolist(), "edge": sc.network.edges,
    }))
    return {
        "pair": pair, "seed": int(seed), "apps": [a_app, b_app],
        "scenario": sc, "sampler": sampler, "X0": X0,
        "streams": streams, "arm_records": arm_records, "rid_maps": rid_maps,
        "arrival_hashes": {app: sha(data) for app, data in stream_bytes.items()},
        "arm_arrival_hashes": arm_hashes,
        "service_draw_hashes": draw_hashes, "service_draw_counts": draw_counts,
        "service_draw_multiset_xors": draw_xors,
        "arm_service_draw_hashes": arm_draw_hashes,
        "arm_service_draw_counts": arm_draw_counts,
        "arm_service_draw_multiset_xors": arm_draw_xors,
        "arm_service_draw_runtime_xors": arm_runtime_xors,
        "rates": {a_app: rates[0], b_app: rates[1]},
        "scenario_hash": scenario_hash, "initial_layout_hash": layout_hash,
        "initial_layout": np.asarray(X0, dtype=int).tolist(),
    }


def code_hashes():
    rels = sorted(str(p.relative_to(ROOT)) for p in (ROOT / "dfps").glob("*.py"))
    rels += [
        "testbed/frozen_live.py", "testbed/sebs_scenario.py", "testbed/sebs_profiles.json",
        "output/data-analysis/frozen2.py", "output/data-analysis/frozen_sweep.py",
        "output/data-analysis/d3s_headroom.py", "testbed/network_profiles/host1-lan-120.json",
        "testbed/diag/f7_multi_workflow_burst.py",
    ]
    return {rel: digest_file(ROOT / rel) for rel in rels}


def write_json(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def preflight() -> dict:
    reservation = json.loads(RESERVATION.read_text())
    cases = []
    for pair, seeds in reservation["pair_trace_assignment"].items():
        for seed in seeds:
            data = make_inputs(pair, int(seed))
            out_dir = INPUTS / pair / f"s{seed}"
            out_dir.mkdir(parents=True, exist_ok=True)
            for app, records in data["streams"].items():
                raw = b"".join(canonical([r["t"].hex(), r["wid"], r["origin"], r["ordinal"], r["stable_req"]]) + b"\n" for r in records)
                (out_dir / f"arrivals-{app}.jsonl").write_bytes(raw)
            arms = []
            for arm in ARMS:
                arms.append({
                    "arm": arm,
                    "arrival_count": len(data["arm_records"][arm]),
                    "arrival_hash": data["arm_arrival_hashes"][arm],
                    "rid_to_stable_key_hash": sha(canonical(sorted(data["rid_maps"][arm].items()))),
                    "scenario_hash": data["scenario_hash"],
                    "initial_layout_hash": data["initial_layout_hash"],
                    "A_stream_hash": data["arrival_hashes"][data["apps"][0]],
                    "B_stream_hash": data["arrival_hashes"][data["apps"][1]],
                    "keyed_service_draw_hashes": data["service_draw_hashes"],
                    "keyed_service_draw_counts": data["service_draw_counts"],
                    "keyed_service_draw_multiset_xors": data["service_draw_multiset_xors"],
                    "per_arm_keyed_service_draw_hashes": data["arm_service_draw_hashes"],
                    "per_arm_keyed_service_draw_counts": data["arm_service_draw_counts"],
                    "per_arm_keyed_service_draw_multiset_xors": data["arm_service_draw_multiset_xors"],
                    "per_arm_runtime_draw_xors": data["arm_service_draw_runtime_xors"],
                })
            assert len({x["scenario_hash"] for x in arms}) == 1
            assert len({x["initial_layout_hash"] for x in arms}) == 1
            assert len({x["A_stream_hash"] for x in arms}) == 1
            assert len({x["B_stream_hash"] for x in arms}) == 1
            assert all(x["B_stream_hash"] == data["arrival_hashes"][data["apps"][1]] for x in arms)
            assert all(x["A_stream_hash"] == data["arrival_hashes"][data["apps"][0]] for x in arms)
            rates = data["rates"]
            arm_loads = {"mixed": sum(rates.values()), "A-alone": rates[data["apps"][0]], "B-alone": rates[data["apps"][1]]}
            meta = {
                "pair": pair, "seed": int(seed), "apps": data["apps"],
                "A_rate_per_s": rates[data["apps"][0]], "B_rate_per_s": rates[data["apps"][1]],
                "arm_expected_rate_per_s": arm_loads,
                "A_stream_arrivals": len(data["streams"][data["apps"][0]]),
                "B_stream_arrivals": len(data["streams"][data["apps"][1]]),
                "A_first_arrival_s": data["streams"][data["apps"][0]][0]["t"] if data["streams"][data["apps"][0]] else None,
                "B_first_arrival_s": data["streams"][data["apps"][1]][0]["t"] if data["streams"][data["apps"][1]] else None,
                "capacity_units": int(data["scenario"].ecc.sum()),
                "scenario_hash": data["scenario_hash"], "initial_layout_hash": data["initial_layout_hash"],
                "arms": arms,
                "all_checks_pass": True,
            }
            write_json(out_dir / "preflight.json", meta)
            cases.append(meta)
    result = {
        "study": "f7-multi-workflow-burst-v1", "preflight": "PASS",
        "runs_authorized": 12, "outcomes_started": False,
        "arrival_window_s": [STEP_S, END_S], "warmup_s": WARMUP_S,
        "draw_keying": "(trace seed, pair-local stable workflow request key, task, function); equal across matched arms",
        "code_sha256": code_hashes(), "cases": cases,
    }
    write_json(PRECHECK, result)
    return result


class StableSampler:
    def __init__(self, base, rid_to_key):
        self.base = base
        self.rid_to_key = rid_to_key
        self.calls = 0
        self.xor = 0
        self.digest = hashlib.sha256()

    def for_run(self, f, req_id, task):
        try:
            stable = int(self.rid_to_key[int(req_id)])
        except KeyError as exc:
            raise RuntimeError(f"unmapped simulator request id {req_id}") from exc
        val = float(self.base.for_run(int(f), stable, int(task)))
        payload = struct.pack("<III", stable, int(task), int(f)) + struct.pack("<d", val)
        self.digest.update(payload)
        self.xor ^= int.from_bytes(hashlib.sha256(payload).digest(), "big")
        self.calls += 1
        return val


def idle_snapshot(sim, label):
    counts = np.zeros((sim.F, sim.N), dtype=int)
    idle_counts = np.zeros((sim.F, sim.N), dtype=int)
    idle_weight = np.zeros((sim.F, sim.N), dtype=float)
    actual_counts = np.zeros((sim.F, sim.N), dtype=int)
    pending = {}
    for k in range(sim.N):
        for f in range(sim.F):
            for ins in sim.inst[k][f]:
                actual_counts[f, k] += 1
                if ins.swap_to is not None:
                    continue
                counts[f, k] += 1
                if ins.state == IDLE and ins.run is None:
                    idle_counts[f, k] += 1
                    idle_weight[f, k] += float(sim.sc.fw[f])
    total_replicas = int(counts.sum())
    total_idle = int(idle_counts.sum())
    total_weight = float(np.sum(counts * sim.sc.fw[:, None]))
    weighted_idle = float(idle_weight.sum())
    return {
        "label": label, "time_s": float(sim.now),
        "workflow_names": list(sim.sc.meta["workflows"]),
        "idle_replicas_by_function_node": idle_counts.tolist(),
        "provisioned_replicas_by_function_node": counts.tolist(),
        "actual_instance_counts_by_function_node": actual_counts.tolist(),
        "idle_weight_by_function_node": idle_weight.tolist(),
        "function_names": list(sim.sc.meta["function_names"]),
        "target_counts_by_node_function": sim.cnt.T.tolist(),
        "idle_replicas": total_idle, "provisioned_replicas": total_replicas,
        "idle_replica_fraction": (total_idle / total_replicas if total_replicas else None),
        "idle_capacity_units": weighted_idle, "provisioned_capacity_units": total_weight,
        "idle_capacity_fraction": (weighted_idle / total_weight if total_weight else None),
        "node_capacity_units": sim.sc.ecc.tolist(),
        "pending_add": [[int(f) for f in row] for row in sim.pending_add],
    }


def run_cell(pair: str, seed: int, arm: str) -> dict:
    if not RESERVATION.exists() or not PRECHECK.exists():
        raise RuntimeError("reservation and passing preflight are required before outcome runs")
    pre = json.loads(PRECHECK.read_text())
    if pre.get("preflight") != "PASS" or pre.get("runs_authorized") != 12:
        raise RuntimeError("preflight gate is not PASS")
    expected_hashes = pre["code_sha256"]
    if code_hashes() != expected_hashes:
        raise RuntimeError("frozen input/code checksums changed after preflight")
    if pair not in PAIR or arm not in ARMS:
        raise ValueError((pair, arm))
    expected_seeds = json.loads(RESERVATION.read_text())["pair_trace_assignment"][pair]
    if int(seed) not in [int(s) for s in expected_seeds]:
        raise ValueError(f"seed {seed} is not reserved for {pair}")
    dest = OUT / "runs" / pair / f"s{seed}" / f"{arm}.json"
    if dest.exists():
        raise FileExistsError(f"refusing to overwrite outcome {dest}")
    data = make_inputs(pair, int(seed))
    expected_case = next(c for c in pre["cases"] if c["pair"] == pair and int(c["seed"]) == int(seed))
    if data["scenario_hash"] != expected_case["scenario_hash"] or data["initial_layout_hash"] != expected_case["initial_layout_hash"]:
        raise RuntimeError("reconstructed scenario or initial layout differs from preflight")
    records = data["arm_records"][arm]
    stream = StableSampler(data["sampler"], data["rid_maps"][arm])
    sc = data["scenario"]
    sc.arrivals = [(float(r["t"]), int(r["wid"]), int(r["origin"])) for r in records]
    sc.meta.update(arrivals="paired-independent-poisson-burst", duration_s=END_S,
                   n_arrivals=len(records), workflows=list(data["apps"]),
                   rho=RHO_PER_APP * (2 if arm == "mixed" else 1),
                   rho_effective=RHO_PER_APP * (2 if arm == "mixed" else 1),
                   rate_per_s=sum(data["rates"].values()) if arm == "mixed" else data["rates"][data["apps"][0 if arm == "A-alone" else 1]])
    sim, adj = FL.build(sc, data["X0"], int(seed), arm="frozen7",
                        warmup=WARMUP_S, duration=END_S,
                        exec_sampler=stream, record_requests=False)
    # Read-only snapshots around the burst and the first post-burst re-layout.
    snapshots = []
    def snap_event(label, _b, _c):
        snapshots.append(idle_snapshot(sim, str(label)))
    sim._ev_stage_a_snapshot = snap_event
    for t, label in ((12.999, "before_burst"), (13.001, "after_burst_start"),
                     (69.999, "before_next_relayout"), (70.001, "after_next_relayout")):
        sim._at(t, "stage_a_snapshot", label)
    completed = {app: [] for app in data["apps"]}
    cohort_expected = {app: set() for app in data["apps"]}
    for rec in records:
        if STEP_S <= float(rec["t"]) < END_S:
            cohort_expected[rec["app"]].add(int(rec["stable_req"]))
    orig_done = sim._ev_done
    def done(ins, token, c):
        run = ins.run
        req = run.req if run is not None else None
        is_last = req is not None and int(req.left) == 1
        orig_done(ins, token, c)
        if is_last and req.t_done is not None and STEP_S <= float(req.t_arr) < END_S:
            stable_key = int(data["rid_maps"][arm][int(req.id)])
            app = data["apps"][int(req.wf.id)]
            completed[app].append({"stable_req": stable_key, "arrival_s": float(req.t_arr),
                                   "done_s": float(req.t_done), "makespan_s": float(req.t_done - req.t_arr)})
    sim._ev_done = done
    wall0 = time.monotonic()
    marker = dest.with_suffix(".running.json")
    heartbeat = dest.with_suffix(".heartbeat.log")
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    write_json(marker, {"pair": pair, "seed": int(seed), "arm": arm,
                        "pid": os.getpid(), "started_unix": time.time(),
                        "frozen_code_sha256": expected_hashes})
    try:
        metrics = sim.run()
    except Exception as exc:
        marker.unlink(missing_ok=True)
        fail = {"pair": pair, "seed": int(seed), "arm": arm, "status": "failed",
                "error": f"{type(exc).__name__}: {exc}", "wall_s": time.monotonic() - wall0}
        write_json(dest.with_suffix(".failed.json"), fail)
        raise
    wall_s = time.monotonic() - wall0
    marker.unlink(missing_ok=True)
    by_app = {}
    for app in data["apps"]:
        rows = sorted(completed[app], key=lambda x: x["stable_req"])
        actual = {int(x["stable_req"]) for x in rows}
        expected = cohort_expected[app]
        lat = np.asarray([x["makespan_s"] for x in rows], dtype=float)
        by_app[app] = {
            "n_arrived_poststep": len(expected), "n_completed_poststep": len(rows),
            "n_unfinished_poststep": len(expected - actual),
            "completed_ids_sha256": sha(canonical(sorted(actual))),
            "arrived_ids_sha256": sha(canonical(sorted(expected))),
            "p99_makespan_s": float(np.percentile(lat, 99)) if len(lat) else None,
            "mean_makespan_s": float(np.mean(lat)) if len(lat) else None,
            "p50_makespan_s": float(np.percentile(lat, 50)) if len(lat) else None,
        }
    expected_runtime_xor = 0
    for value in data["arm_service_draw_runtime_xors"][arm].values():
        expected_runtime_xor ^= int(value, 16)
    expected_draw_calls = int(sum(data["arm_service_draw_counts"][arm].values()))
    result = {
        "study": "f7-multi-workflow-burst-v1", "pair": pair, "seed": int(seed), "arm": arm,
        "status": "complete" if all(v["n_unfinished_poststep"] == 0 for v in by_app.values() if v["n_arrived_poststep"] > 0) else "censored",
        "arrival_window_s": [STEP_S, END_S], "warmup_s": WARMUP_S,
        "scenario_hash": data["scenario_hash"], "initial_layout_hash": data["initial_layout_hash"],
        "arrival_hash": data["arm_arrival_hashes"][arm],
        "arrival_stream_hashes": data["arrival_hashes"],
        "keyed_service_draw_potential_hashes": data["service_draw_hashes"],
        "keyed_service_draw_potential_counts": data["service_draw_counts"],
        "keyed_service_draw_actual_call_count": stream.calls,
        "keyed_service_draw_expected_call_count": expected_draw_calls,
        "keyed_service_draw_actual_multiset_xor": f"{stream.xor:064x}",
        "keyed_service_draw_expected_multiset_xor": f"{expected_runtime_xor:064x}",
        "keyed_service_draw_runtime_match": bool(stream.calls == expected_draw_calls and stream.xor == expected_runtime_xor),
        "keyed_service_draw_actual_sequence_hash": stream.digest.hexdigest(),
        "completion_metrics": {k: metrics.get(k) for k in ("n_arrived", "n_completed", "n_unfinished", "p99_makespan", "avg_makespan", "n_moved", "n_adjust", "n_noop_adjust")},
        "per_workflow": by_app,
        "idle_provisioned_snapshots": snapshots,
        "wall_s": float(wall_s), "event_hash": metrics.get("event_hash"),
        "frozen_code_sha256": expected_hashes,
        "adjuster_next_interval_s": getattr(adj, "next_interval", None),
    }
    write_json(dest, result)
    return {"path": str(dest), "pair": pair, "seed": int(seed), "arm": arm,
            "status": result["status"], "wall_s": wall_s,
            "n_arrived": metrics.get("n_arrived"), "n_completed": metrics.get("n_completed"),
            "n_unfinished": metrics.get("n_unfinished")}


def summarize() -> dict:
    rows = []
    for pair in PAIR:
        for seed in json.loads(RESERVATION.read_text())["pair_trace_assignment"][pair]:
            for arm in ARMS:
                path = OUT / "runs" / pair / f"s{seed}" / f"{arm}.json"
                if path.exists():
                    rows.append(json.loads(path.read_text()))
    bykey = {(x["pair"], int(x["seed"]), x["arm"]): x for x in rows}
    pairs = {}
    for pair, seeds in json.loads(RESERVATION.read_text())["pair_trace_assignment"].items():
        a, b = PAIR[pair]["A"], PAIR[pair]["B"]
        cases = []
        for seed in seeds:
            case = {"seed": int(seed), "workflow_p99_s": {}}
            for app in (a, b):
                vals = {}
                for arm in ARMS:
                    r = bykey.get((pair, int(seed), arm))
                    vals[arm] = (r["per_workflow"][app]["p99_makespan_s"] if r else None)
                    case.setdefault("arm_status", {})[arm] = r["status"] if r else "missing"
                case["workflow_p99_s"][app] = vals
            case["A_completed_set_matches"] = bool(
                bykey.get((pair, int(seed), "mixed")) and bykey.get((pair, int(seed), "A-alone")) and
                bykey[(pair, int(seed), "mixed")]["per_workflow"][a]["completed_ids_sha256"] ==
                bykey[(pair, int(seed), "A-alone")]["per_workflow"][a]["completed_ids_sha256"])
            case["B_completed_set_matches"] = bool(
                bykey.get((pair, int(seed), "mixed")) and bykey.get((pair, int(seed), "B-alone")) and
                bykey[(pair, int(seed), "mixed")]["per_workflow"][b]["completed_ids_sha256"] ==
                bykey[(pair, int(seed), "B-alone")]["per_workflow"][b]["completed_ids_sha256"])
            cases.append(case)
        gate = {}
        for app in (a, b):
            penalized_both = []
            for seed in seeds:
                mixed = bykey.get((pair, int(seed), "mixed"))
                solo_arm = "A-alone" if app == a else "B-alone"
                solo = bykey.get((pair, int(seed), solo_arm))
                if not mixed or not solo:
                    continue
                if mixed["status"] != "complete" or solo["status"] != "complete":
                    continue
                if mixed["per_workflow"][app]["completed_ids_sha256"] != mixed["per_workflow"][app]["arrived_ids_sha256"]:
                    continue
                if solo["per_workflow"][app]["completed_ids_sha256"] != solo["per_workflow"][app]["arrived_ids_sha256"]:
                    continue
                mv = mixed["per_workflow"][app]["p99_makespan_s"]
                sv = solo["per_workflow"][app]["p99_makespan_s"]
                if mv is not None and sv is not None and mv >= 1.05 * sv:
                    penalized_both.append(int(seed))
            gate[app] = {"penalty_seeds": penalized_both,
                         "both_independent_traces_pass": len(penalized_both) == len(seeds) == 2}
        pairs[pair] = {"cases": cases, "stage_a_gate_by_workflow": gate,
                       "pair_pass": any(v["both_independent_traces_pass"] for v in gate.values())}
    out = {"study": "f7-multi-workflow-burst-v1", "n_outcomes": len(rows),
           "expected_outcomes": 12, "pair_summaries": pairs,
           "all_12_present": len(rows) == 12,
           "stage_b_authorized": False,
           "all_completed_uncensored": all(x["status"] == "complete" for x in rows)}
    write_json(OUT / "stage-a-summary.json", out)
    return out


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("reserve")
    sub.add_parser("preflight")
    runp = sub.add_parser("run")
    runp.add_argument("--pair", choices=tuple(PAIR), required=True)
    runp.add_argument("--seed", type=int, required=True)
    runp.add_argument("--arm", choices=ARMS, required=True)
    bp = sub.add_parser("batch")
    bp.add_argument("--workers", type=int, default=4)
    sub.add_parser("summary")
    args = parser.parse_args()
    if args.cmd == "reserve":
        print(json.dumps(reserve_metadata_only(), indent=2))
    elif args.cmd == "preflight":
        print(json.dumps(preflight(), indent=2))
    elif args.cmd == "run":
        print(json.dumps(run_cell(args.pair, args.seed, args.arm), indent=2), flush=True)
    elif args.cmd == "batch":
        from concurrent.futures import ProcessPoolExecutor, as_completed
        manifest = json.loads(RESERVATION.read_text())
        jobs = [(pair, int(seed), arm) for pair, seeds in manifest["pair_trace_assignment"].items()
                for seed in seeds for arm in ARMS]
        done = []
        with ProcessPoolExecutor(max_workers=max(1, min(int(args.workers), 4))) as pool:
            futures = {pool.submit(run_cell, *job): job for job in jobs}
            for fut in as_completed(futures):
                job = futures[fut]
                try:
                    ans = fut.result()
                    done.append(ans)
                    print(json.dumps({"finished": len(done), "total": len(jobs), **ans}), flush=True)
                except Exception as exc:
                    print(json.dumps({"failed_job": job, "error": f"{type(exc).__name__}: {exc}"}), flush=True)
                    raise
        print(json.dumps(summarize(), indent=2), flush=True)
    elif args.cmd == "summary":
        print(json.dumps(summarize(), indent=2))


if __name__ == "__main__":
    main()
