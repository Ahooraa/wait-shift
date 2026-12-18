"""Frozen observer, structural per-node selector and matched replay runner.

This study changes only F7's existing cumulative-release selection hook.  It
does not train a model.  Fresh outcome commands require the implementation
freeze created after the consumed-seed parity gate passes.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import inspect
import json
import math
import os
import platform
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.cumulative_release import CumulativeRelease, Hold  # noqa: E402
from dfps.nsga2 import PlacementProblem  # noqa: E402
from dfps.sim import BUSY, COLD, IDLE  # noqa: E402
from testbed import frozen_live as FL  # noqa: E402
from testbed import queue_runs as QR  # noqa: E402
from testbed import sebs_scenario as S  # noqa: E402

OUT = ROOT / "results/host-network/f7-per-node-floor-v2"
RESERVATION = OUT / "trace-reservation.json"
REGISTRATION = ROOT / "knowledge/synthesis/f7-per-node-floor-selection.md"
FREEZE = OUT / "implementation-freeze.json"
PARITY = OUT / "parity-gate.json"
PROFILE = ROOT / "testbed/network_profiles/host1-lan-120.json"
ARCHIVE = ROOT / "results/host-network/audit-hop-comparison"
APPS = ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
WINDOW_S = 900.0
DRAIN_S = 600.0
EPS = 1e-9

SOURCE_FILES = (
    "testbed/diag/f7_per_node_floor.py",
    "knowledge/synthesis/f7-per-node-floor-selection.md",
    "results/host-network/f7-per-node-floor-v2/trace-reservation.json",
    "dfps/cumulative_release.py", "dfps/sim.py", "dfps/o3s.py",
    "dfps/solution.py", "dfps/network.py", "dfps/controllers.py",
    "dfps/dispatchers.py", "dfps/dispatch_priority.py", "dfps/root_routing.py",
    "dfps/nsga2.py", "dfps/traces.py", "dfps/sebsflow.py", "dfps/mover_kernel.py",
    "testbed/frozen_live.py", "testbed/sebs_scenario.py", "testbed/queue_runs.py",
    "testbed/sebs_profiles.json", "testbed/network_profiles/host1-lan-120.json",
    "output/data-analysis/frozen2.py", "config/assumptions.yaml",
    "data/traces_cache/F1_dev_top200_devsel.npy",
)


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value) -> str:
    return sha(json.dumps(value, sort_keys=True, separators=(",", ":"),
                          allow_nan=False, default=json_default).encode())


def json_default(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)


def safe(value):
    if isinstance(value, dict):
        return {str(k): safe(v) for k, v in value.items()}
    if isinstance(value, (tuple, list, deque)):
        return [safe(v) for v in value]
    if isinstance(value, np.ndarray):
        return safe(value.tolist())
    if isinstance(value, np.generic):
        return safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def reservation():
    value = json.loads(RESERVATION.read_text())
    if value.get("study") != "f7-per-node-floor-v2" or not value.get("metadata_only"):
        raise RuntimeError("active reservation is not the corrected metadata-only v2 set")
    if value.get("exclusions", {}).get("held_out_seeds") != [7, 8, 9, 10]:
        raise RuntimeError("held-out seeds must remain excluded")
    if len(value.get("matched_seed_windows", [])) != 6:
        raise RuntimeError("v2 reservation must contain six source windows")
    return value


def source_hashes():
    missing = [p for p in SOURCE_FILES if not (ROOT / p).is_file()]
    if missing:
        raise FileNotFoundError("missing frozen input(s): " + ", ".join(missing))
    return {p: sha((ROOT / p).read_bytes()) for p in SOURCE_FILES}


def freeze():
    reservation()
    if not PARITY.exists():
        raise RuntimeError("consumed-seed parity gate must pass before freezing")
    gate = json.loads(PARITY.read_text())
    if gate.get("status") != "pass" or gate.get("fresh_outcomes_run") is not False:
        raise RuntimeError("parity gate is incomplete or used fresh outcomes")
    if FREEZE.exists():
        raise FileExistsError(FREEZE)
    if (OUT / "cells").exists():
        raise RuntimeError("fresh outcome directory already exists; freeze must precede outcomes")
    versions = {"python": platform.python_version(), "numpy": np.__version__}
    value = {
        "study": "f7-per-node-floor-v2",
        "frozen_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "training_only": True,
        "formal_evaluation_opened": False,
        "transformer_training": "not started and not authorized by this study",
        "reservation_sha256": sha(RESERVATION.read_bytes()),
        "registration_sha256": sha(REGISTRATION.read_bytes()),
        "parity_gate_sha256": sha(PARITY.read_bytes()),
        "source_sha256": source_hashes(),
        "runtime": versions,
        "settings": {"arms": ["native_f7", "global_release", "structural_release"],
                     "apps": list(APPS), "seeds": [x["seed"] for x in reservation()["matched_seed_windows"]],
                     "rho": 0.5, "peak_cap_tasks_per_s": 300, "nodes": 10,
                     "capacity": "CAP-W2 rounded", "network": "HOST-1",
                     "window_s": WINDOW_S, "drain_max_s": DRAIN_S,
                     "budget": 12, "per_callback": 4, "retention_s": 180,
                     "sample_rule": "earliest eligible callback in each 300-second measured stratum; no substitute",
                     "no_future_inputs": True},
    }
    FREEZE.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps({"freeze": str(FREEZE), "source_count": len(value["source_sha256"]),
                      "reservation_sha256": value["reservation_sha256"]}, indent=2))


def verify_freeze():
    reservation()
    if not FREEZE.exists():
        raise RuntimeError("implementation is not frozen")
    value = json.loads(FREEZE.read_text())
    checks = {
        "reservation_sha256": sha(RESERVATION.read_bytes()),
        "registration_sha256": sha(REGISTRATION.read_bytes()),
        "parity_gate_sha256": sha(PARITY.read_bytes()),
        "source_sha256": source_hashes(),
    }
    for key, actual in checks.items():
        if value.get(key) != actual:
            raise RuntimeError(f"frozen {key} mismatch")
    return sha(FREEZE.read_bytes())


def source_window(app, seed):
    manifest = reservation()
    row = next((x for x in manifest["matched_seed_windows"] if int(x["seed"]) == int(seed)), None)
    if row is None:
        raise ValueError(f"seed {seed} is not in the active v2 reservation")
    if app not in manifest["apps"]:
        raise ValueError(f"unregistered workload: {app}")
    return row


def make_scenario(app, seed, *, reserved):
    rho, warm, window, drain = QR.AZURE_CELLS[app]
    expected = source_window(app, seed) if reserved else None
    kw = dict(seed=int(seed), apps=[app], rho=float(rho), ne=10,
              duration_s=float(warm + window), arrivals="azure", weights="memory",
              peak_tasks_cap=300.0, network_model="HOST-1", network_profile=str(PROFILE))
    if expected is not None:
        # All arms consume the exact reserved 18-minute source segment. The
        # 60-second-warm-up workloads use its 16-minute prefix.
        kw["trace_window"] = {"trace_row": int(expected["trace_row"]),
                              "trace_offset_min": int(expected["trace_offset_min"])}
    sc, sampler = S.build(**kw)
    if sc.meta.get("capacity_model") != "CAP-W2" or float(sc.meta.get("fw_rounding", 0.0)) != 0.01:
        raise RuntimeError("scenario did not build with CAP-W2 rounded weights")
    if sc.meta.get("network_model") != "HOST-1":
        raise RuntimeError("scenario did not build with HOST-1")
    if expected is not None:
        for key in ("trace_row", "trace_offset_min"):
            if int(sc.meta[key]) != int(expected[key]):
                raise RuntimeError(f"reserved trace {key} mismatch: {sc.meta[key]} != {expected[key]}")
    return sc, sampler, float(warm), float(window), float(drain), expected


def initial_layout(sc, seed):
    return PlacementProblem(sc.network, sc.ecc,
                            np.asarray([f.exec_time for f in sc.functions]),
                            fw=sc.fw).random(np.random.default_rng(int(seed)))


class DecisionObserver:
    """Decision-time-only features; never reads sim.events, future arrivals or busy_until."""
    def __init__(self, sim):
        self.sim = sim
        self.active: dict[int, object] = {}
        self.done = defaultdict(set)
        self.output_hosts = defaultdict(dict)
        self.route_claims = deque()
        self._attach()

    def _attach(self):
        sim = self.sim
        old_plan = sim._plan
        old_late_bind = sim._late_bind
        old_done = sim._ev_done

        def plan(req):
            self.active[int(req.id)] = req
            ok = old_plan(req)
            if ok and req.plan is not None:
                for task, node in enumerate(plan_nodes(req.plan, req.wf.n)):
                    self.route_claims.append((float(sim.now), int(req.wf.ft[task]), int(node), int(req.id), int(task)))
            return ok

        def late_bind(req, wf, task, parent_node):
            before = plan_nodes(req.plan, req.wf.n)
            result = old_late_bind(req, wf, task, parent_node)
            after = plan_nodes(req.plan, req.wf.n)
            for child, (old_node, new_node) in enumerate(zip(before, after)):
                if old_node != new_node:
                    self.route_claims.append((float(sim.now), int(wf.ft[child]), int(new_node), int(req.id), int(child)))
            return result

        def done(ins, token, c):
            valid = (ins.run is not None and token == ins.token and ins.state == BUSY)
            run = ins.run if valid else None
            if run is not None:
                req_id, task = int(run.req.id), int(run.task)
                self.done[req_id].add(task)
                self.output_hosts[req_id][task] = int(sim.net.hosts[int(ins.node)])
            result = old_done(ins, token, c)
            if run is not None and int(run.req.left) == 0:
                self.active.pop(req_id, None)
            return result

        sim._plan = plan
        sim._late_bind = late_bind
        sim._ev_done = done

    @staticmethod
    def _plan_node(plan, task):
        return int(plan[task]) if isinstance(plan, dict) else int(plan[task])

    def _running_hosts(self):
        out = {}
        for node in range(self.sim.N):
            for f in range(self.sim.F):
                for ins in self.sim.inst[node][f]:
                    if ins.state == BUSY and ins.run is not None:
                        out[(int(ins.run.req.id), int(ins.run.task))] = int(node)
        return out

    def prune_claims(self, now):
        cut = float(now) - 60.0
        while self.route_claims and self.route_claims[0][0] < cut - EPS:
            self.route_claims.popleft()

    def feature(self, node, f, proposal, need):
        sim = self.sim
        host = int(sim.net.hosts[node])
        unfinished_workflows = set()
        ready_or_parent_running = set()
        known_parent_locality = set()
        running_hosts = self._running_hosts()
        for req_id, req in self.active.items():
            tasks = [t for t, tf in enumerate(req.wf.ft)
                     if int(tf) == int(f) and t not in self.done[req_id]]
            if not tasks:
                continue
            unfinished_workflows.add(req_id)
            for task in tasks:
                parents = req.wf.parents[task]
                if int(req.pending[task]) == 0 or any((req_id, int(parent)) in running_hosts for parent in parents):
                    ready_or_parent_running.add(req_id)
                if parents:
                    known = self.output_hosts[req_id]
                    parent_hosts = [known[int(parent)] for parent in parents if int(parent) in known]
                    parent_hosts.extend(int(sim.net.hosts[running_hosts[(req_id, int(parent))]])
                                        for parent in parents if (req_id, int(parent)) in running_hosts)
                    if any(parent_host == host for parent_host in parent_hosts):
                        same_host_replicas_after = sum(
                            int(proposal[k2, f]) - (1 if k2 == node else 0)
                            for k2 in range(sim.N) if int(sim.net.hosts[k2]) == host)
                        if same_host_replicas_after <= 0:
                            known_parent_locality.add(req_id)
        busy_cold_s = 0.0
        for ins in sim.inst[node][f]:
            if ins.swap_to is not None:
                continue
            if ins.state == BUSY and ins.run is not None:
                # Use nominal execution time minus observed elapsed service;
                # never inspect the sampled duration or scheduled finish.
                elapsed = max(0.0, float(sim.now - ins.run.t_start))
                busy_cold_s += max(0.0, float(sim.exec_time[f]) - elapsed)
            elif ins.state == COLD:
                busy_cold_s += max(0.0, float(ins.warm_at - sim.now))
        n_other = max(1, int(proposal[:, f].sum()) - 1)
        recent_claims = sum(1 for t, ff, nn, _rid, _task in self.route_claims
                            if sim.now - 60.0 - EPS <= t <= sim.now + EPS and ff == f and nn == node)
        after = int(proposal[:, f].sum()) - 1
        slack = after - int(need[f])
        return {
            "node": int(node), "function": int(f),
            "active_workflows": len(unfinished_workflows),
            "ready_or_parent_running_workflows": len(ready_or_parent_running),
            "local_parent_support_lost": len(known_parent_locality),
            "busy_cold_service_s_per_other_replica": float(busy_cold_s / n_other),
            "route_claims_60s": int(recent_claims),
            "remaining_global_slack": int(slack),
            "weight": float(sim.sc.fw[f]),
        }

    def snapshot(self, sim, proposal):
        self.prune_claims(sim.now)
        queues = []
        containers = []
        for node in range(sim.N):
            qrow, crow = [], []
            for f in range(sim.F):
                qrow.append([[int(r.req.id), int(r.task), round(float(r.t_enq), 9), int(r.n_moves)]
                             for r in sim.queue[node][f]])
                instances = []
                for ins in sim.inst[node][f]:
                    run = ins.run
                    instances.append({"state": int(ins.state), "function": int(ins.f),
                                      "swap_to": None if ins.swap_to is None else int(ins.swap_to),
                                      "request": None if run is None else int(run.req.id),
                                      "task": None if run is None else int(run.task),
                                      "busy_elapsed_s": None if run is None else max(0.0, float(sim.now - run.t_start))})
                crow.append(instances)
            queues.append(qrow); containers.append(crow)
        active = []
        for req_id, req in sorted(self.active.items()):
            active.append({"request": req_id, "workflow": int(req.wf.id),
                           "arrival_s": float(req.t_arr), "tasks_left": int(req.left),
                           "pending": list(map(int, req.pending)),
                           "done_tasks": sorted(self.done[req_id]),
                           "output_hosts": {str(k): int(v) for k, v in sorted(self.output_hosts[req_id].items())},
                           "plan": [self._plan_node(req.plan, t) for t in range(req.wf.n)] if req.plan is not None else None})
        return {
            "time_s": float(sim.now), "event_prefix": sim._hash.hexdigest(),
            "counts_node_function": sim.cnt.T.tolist(), "proposal_node_function": np.asarray(proposal, dtype=int).tolist(),
            "node_capacity": sim.sc.ecc.tolist(), "function_weights": sim.sc.fw.tolist(),
            "node_to_host": sim.net.hosts.tolist(), "queues": queues, "containers": containers,
            "storage_used": sim.storage_used.tolist(), "active_workflows": active,
            "recent_route_claims": [[round(float(t), 9), int(f), int(n), int(r), int(task)]
                                     for t, f, n, r, task in self.route_claims],
            "time_to_next_scheduled_relayout_s": max(0.0, float(sim.adjuster.next_dec - sim.now)),
        }


def plan_nodes(plan, n_tasks):
    if isinstance(plan, dict):
        return [int(plan[t]) for t in range(int(n_tasks))]
    values = list(map(int, plan))
    if len(values) != int(n_tasks):
        raise ValueError("request plan length mismatch")
    return values


class PerNodeRelease(CumulativeRelease):
    """Cumulative release with a frozen global or structural pair ranking."""
    def __init__(self, mode, observer, *, budget=12, per_callback=4, retention_s=180.0,
                 replay_record=None, replay_action=None):
        super().__init__(budget=budget, per_callback=per_callback, retention_s=retention_s)
        if mode not in {"observe", "zero", "global", "structural", "replay"}:
            raise ValueError(mode)
        self.mode, self.observer = mode, observer
        self.replay_record, self.replay_action = replay_record, replay_action
        self.callback_log = []
        self.samples = []
        self._sampled_strata = set()
        self.callback_index = 0
        self.replay_applied = False
        self.replay_match = None
        self.cpu_ms = []

    def _features(self, sim, proposal, need, used):
        options = []
        for node in range(sim.N):
            for f in range(sim.F):
                if (node, f) in used or proposal[node, f] != sim.cnt[f, node] or proposal[node, f] < 1:
                    continue
                if self._queued(sim, f) or not self._idle_removable(sim, node, f):
                    continue
                after = int(proposal[:, f].sum()) - 1
                if after < int(need[f]) + 1:
                    continue
                row = self.observer.feature(node, f, proposal, need)
                row["global_key"] = [-int(row["remaining_global_slack"]),
                                     -float(row["weight"]), int(node), int(f)]
                row["structural_key"] = [int(row["active_workflows"]),
                                         int(row["ready_or_parent_running_workflows"]),
                                         int(row["local_parent_support_lost"]),
                                         float(row["busy_cold_service_s_per_other_replica"]),
                                         int(row["route_claims_60s"]),
                                         *row["global_key"]]
                options.append(row)
        return options

    @staticmethod
    def _order(options, mode):
        key = "global_key" if mode == "global" else "structural_key"
        return sorted(options, key=lambda x: tuple(x[key]))

    def _preview(self, sim, proposal, need, mode, slots):
        tmp = proposal.copy()
        used = set(self.holds)
        selected = []
        for _ in range(max(0, int(slots))):
            options = self._order(self._features(sim, tmp, need, used), mode)
            if not options:
                break
            row = options[0]
            pair = (int(row["node"]), int(row["function"]))
            selected.append(pair); used.add(pair); tmp[pair[0], pair[1]] -= 1
        return selected, tmp, used

    def _make_sample_bundles(self, sim, target, need, slots):
        global_bundle, _, _ = self._preview(sim, target, need, "global", slots)
        structural_bundle, after_structural, used = self._preview(sim, target, need, "structural", slots)
        next_rows = self._order(self._features(sim, after_structural, need, used), "structural")
        next_pairs = [(int(x["node"]), int(x["function"])) for x in next_rows]
        bundles = [("keep", [])]
        if global_bundle:
            bundles.append(("global", global_bundle))
        if structural_bundle:
            bundles.append(("structural", structural_bundle))
        for idx in range(min(4, len(structural_bundle), len(next_pairs))):
            exchange = list(structural_bundle)
            exchange[idx] = next_pairs[idx]
            if len(set(exchange)) != len(exchange):
                continue
            if self._bundle_feasible(sim, target, need, exchange):
                bundles.append((f"exchange{idx + 1}", exchange))
        unique, seen = [], set()
        for name, pairs in bundles:
            key = tuple(pairs)
            if key not in seen:
                unique.append({"id": name, "pairs": [[n, f] for n, f in pairs]})
                seen.add(key)
        return unique

    def _bundle_feasible(self, sim, target, need, pairs):
        tmp = target.copy(); used = set(self.holds)
        for node, f in pairs:
            options = self._features(sim, tmp, need, used)
            if (node, f) not in {(x["node"], x["function"]) for x in options}:
                return False
            tmp[node, f] -= 1; used.add((node, f))
        return True

    def _apply_pair(self, sim, target, need, pair, selected):
        node, f = map(int, pair)
        options = self._features(sim, target, need, set(self.holds))
        row = next((x for x in options if (x["node"], x["function"]) == (node, f)), None)
        if row is None:
            raise RuntimeError(f"requested action became infeasible: node={node}, function={f}")
        target[node, f] -= 1
        self.holds[(node, f)] = Hold(int(target[node, f]), float(sim.now) + self.retention_s)
        selected.append((node, f))

    def __call__(self, sim, proposal, wf_rate, lam_f):
        started = time.perf_counter()
        raw = np.asarray(proposal, dtype=int)
        target = raw.copy()
        now = float(sim.now)
        rates = np.asarray(lam_f, dtype=float)
        need = np.array([self._need(rates[f], sim.exec_time[f]) for f in range(sim.F)], dtype=int)
        exits, suppressed = [], []
        for pair, hold in list(self.holds.items()):
            node, f = pair
            cause = ("expired" if now + EPS >= hold.expires else
                     "pressure" if self._queued(sim, f) or int(raw[:, f].sum()) <= need[f] else None)
            if cause:
                del self.holds[pair]
                exits.append([node, f, cause])
                if cause == "expired": self.expiries += 1
                else: self.safety_exits += 1
                continue
            target[node, f] = min(int(target[node, f]), int(hold.ceiling))
            if target[node, f] < raw[node, f]: suppressed.append([node, f])

        self.observer.prune_claims(now)
        callback_idx = self.callback_index
        self.callback_index += 1
        available_slots = min(self.per_callback, max(0, self.budget - len(self.holds)))
        initial_options = self._features(sim, target, need, set(self.holds))
        bundles = self._make_sample_bundles(sim, target, need, available_slots)
        snap = self.observer.snapshot(sim, target)
        signature = digest({"event_prefix": snap["event_prefix"], "time_s": round(now, 9),
                            "counts": snap["counts_node_function"], "proposal": snap["proposal_node_function"],
                            "queues": snap["queues"], "containers": snap["containers"],
                            "storage": snap["storage_used"], "active": snap["active_workflows"],
                            "route_claims": snap["recent_route_claims"]})
        entry = {"callback_index": callback_idx, "time_s": now, "event_prefix": snap["event_prefix"],
                 "state_signature": signature, "raw_proposal": raw.tolist(), "target_before_actions": target.tolist(),
                 "need_by_function": need.tolist(), "eligible_count": len(initial_options),
                 "eligible_candidates": initial_options, "bundles": bundles,
                 "exits": exits, "suppressed": suppressed, "selected": [], "realized": [],
                 "active_holds": len(self.holds), "available_slots": available_slots}

        selected = []
        if self.mode in {"global", "structural"} and available_slots:
            bundle, _, _ = self._preview(sim, target, need, self.mode, available_slots)
            for pair in bundle:
                self._apply_pair(sim, target, need, pair, selected)
        elif self.mode == "replay":
            rec = self.replay_record
            if callback_idx == int(rec["callback_index"]):
                if abs(now - float(rec["time_s"])) > EPS or snap["event_prefix"] != rec["event_prefix"]:
                    raise RuntimeError("replay event prefix/time mismatch at target callback")
                if signature != rec["state_signature"]:
                    raise RuntimeError("replay pre-decision state signature mismatch")
                self.replay_match = {"callback_index": callback_idx, "time_s": now,
                                     "event_prefix": snap["event_prefix"], "state_signature": signature}
                if self.replay_action != "keep":
                    bundle = next((x["pairs"] for x in rec["bundles"] if x["id"] == self.replay_action), None)
                    if bundle is None:
                        raise RuntimeError(f"unknown replay action {self.replay_action}")
                    for pair in bundle:
                        self._apply_pair(sim, target, need, pair, selected)
                self.replay_applied = True

        entry["selected"] = [[n, f] for n, f in selected]
        entry["target"] = target.tolist()
        self.peak_holds = max(self.peak_holds, len(self.holds))
        if len(self.holds) > self.budget or (target < 0).any() or (target.sum(axis=0) < 1).any():
            raise AssertionError("release budget or function coverage invariant failed")
        if (target @ sim.sc.fw > sim.sc.ecc + 1e-9).any():
            raise AssertionError("release target exceeds node capacity")
        self.log.append({"t": now, "selected": selected, "suppressed": suppressed, "exits": exits,
                         "active": len(self.holds), "target_changed": not np.array_equal(target, raw)})
        entry["cpu_ms"] = (time.perf_counter() - started) * 1000.0
        self.cpu_ms.append(entry["cpu_ms"])
        self.callback_log.append(entry)
        if self.mode == "observe" and initial_options:
            measured = now - float(sim.warmup)
            if 0.0 <= measured < WINDOW_S:
                stratum = min(2, int(measured // 300.0))
                if stratum not in self._sampled_strata and len(initial_options) >= 2:
                    entry["sampled_stratum"] = stratum
                    self._sampled_strata.add(stratum)
                    self.samples.append({**entry, "state": snap})
        return target


def prepare_run(app, seed, mode, *, reserved=True, replay_record=None, replay_action=None):
    sc, sampler, warm, window, drain, expected = make_scenario(app, seed, reserved=reserved)
    X0 = initial_layout(sc, seed)
    duration = warm + window
    sim, adjuster = FL.build(sc, X0, int(seed), arm="frozen7", warmup=warm, duration=duration,
                             drain_factor=drain / duration, exec_sampler=sampler,
                             record_requests=True, debug=True)
    sim.track_res = True
    observer = DecisionObserver(sim)
    policy = PerNodeRelease(mode, observer, replay_record=replay_record, replay_action=replay_action)
    adjuster.placement_policy = policy
    original_apply = sim.apply_placement

    def audited_apply(layout):
        before = sim.cnt.copy()
        original_apply(layout)
        if not policy.callback_log:
            return
        entry = policy.callback_log[-1]
        if abs(float(sim.now) - entry["time_s"]) > EPS:
            return
        if not np.array_equal(np.asarray(layout, dtype=int), np.asarray(entry["target"], dtype=int)):
            return
        after = sim.cnt.T
        selected = [tuple(x) for x in entry["selected"]]
        entry["realized"] = [[n, f] for n, f in selected
                              if int(after[n, f]) == int(entry["target"][n][f])
                              and int(entry["target"][n][f]) < int(entry["raw_proposal"][n][f])]
        if selected and len(entry["realized"]) != len(selected):
            raise RuntimeError("one or more selected count-floor releases were not realized")

    sim.apply_placement = audited_apply
    return sim, observer, policy, sc, X0, sampler, warm, window, drain, expected


def run_once(app, seed, mode, *, reserved=True, replay_record=None, replay_action=None):
    sim, observer, policy, sc, X0, sampler, warm, window, drain, expected = prepare_run(
        app, seed, mode, reserved=reserved, replay_record=replay_record, replay_action=replay_action)
    draw_log = []
    native_draw = sim._exec_s

    def draw(run):
        value = float(native_draw(run))
        draw_log.append((int(run.req.id), int(run.task), int(run.f), value))
        return value

    sim._exec_s = draw
    result = sim.run()
    if mode == "replay" and not policy.replay_applied:
        raise RuntimeError("replay target callback was not reached")
    if result["n_unfinished"] != 0:
        raise RuntimeError(f"cell exceeded the drain or has unfinished workflows: {result['n_unfinished']}")
    request_ids = sorted(int(row[0]) for row in sim.request_log)
    if len(request_ids) != int(result["n_completed"]):
        raise RuntimeError("completed request IDs do not match simulator completion count")
    arrivals = [[round(float(t), 9), int(w), int(origin)] for t, w, origin in sc.arrivals]
    out = {
        "study": "f7-per-node-floor-v2", "app": app, "seed": int(seed), "mode": mode,
        "trace_row": sc.meta.get("trace_row"), "trace_offset_min": sc.meta.get("trace_offset_min"),
        "trace_source_span_min": 18 if reserved else int(math.ceil((warm + window) / 60.0)),
        "scenario": {k: sc.meta.get(k) for k in ("capacity_model", "fw_rounding", "network_model", "rho",
                      "rho_effective", "rho_peak", "peak_tasks_per_s", "trace_row", "trace_offset_min",
                      "duration_s", "apps")},
        "arrival_hash": digest(arrivals), "initial_layout_hash": digest(X0),
        "service_draw_hash": digest(sorted(draw_log)), "service_draw_count": len(draw_log),
        "request_ids_hash": digest(request_ids), "request_ids": request_ids,
        "metrics": {k: result[k] for k in ("event_hash", "n_arrived", "n_completed", "n_unfinished",
                     "avg_makespan", "p50_makespan", "p99_makespan", "n_moved", "n_rerouted",
                     "cold_starts", "n_placements_applied", "adjust_ms_p95", "plan_ms_mean")},
        "resources": result.get("resources", {}),
        "capacity_seconds_per_completion": (float(result["resources"]["provisioned_capacity_s"] / result["n_completed"])
                                               if result.get("resources") and result["n_completed"] else None),
        "observer": {"callbacks": policy.callback_log, "samples": policy.samples,
                     "decision_cpu_ms_mean": float(np.mean(policy.cpu_ms)) if policy.cpu_ms else 0.0,
                     "decision_cpu_ms_p95": float(np.percentile(policy.cpu_ms, 95)) if policy.cpu_ms else 0.0,
                     "decision_cpu_ms_max": float(max(policy.cpu_ms)) if policy.cpu_ms else 0.0},
        "release": {"mode": mode, "budget": policy.budget, "per_callback": policy.per_callback,
                    "retention_s": policy.retention_s,
                    "selected": sum(len(x["selected"]) for x in policy.callback_log),
                    "realized": sum(len(x.get("realized", [])) for x in policy.callback_log),
                    "expiries": policy.expiries, "safety_exits": policy.safety_exits,
                    "peak_holds": policy.peak_holds, "replay_match": policy.replay_match},
    }
    if expected is not None:
        out["reserved_source_window"] = {k: expected[k] for k in ("seed", "trace_row", "trace_offset_min", "trace_span_min")}
    return safe(out)


def compare_metrics(left, right, *, fields=None, atol=1e-6):
    fields = fields or ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                        "p50_makespan", "p99_makespan", "n_moved", "cold_starts", "n_placements_applied")
    for field in fields:
        a, b = left["metrics"][field], right["metrics"][field]
        if isinstance(a, (float, int)) and isinstance(b, (float, int)):
            if abs(float(a) - float(b)) > atol:
                raise RuntimeError(f"parity mismatch {field}: {a} != {b}")
        elif a != b:
            raise RuntimeError(f"parity mismatch {field}: {a} != {b}")
    for field in ("arrival_hash", "initial_layout_hash", "request_ids_hash", "service_draw_hash"):
        if left[field] != right[field]:
            raise RuntimeError(f"parity mismatch {field}")
    for field in ("provisioned_capacity_s", "cross_host_mb", "same_host_mb"):
        if field in left.get("resources", {}) and field in right.get("resources", {}):
            if abs(float(left["resources"][field]) - float(right["resources"][field])) > atol:
                raise RuntimeError(f"resource parity mismatch {field}")


def archived_parity(app, seed, run):
    path = ARCHIVE / f"HOST-1.{app}.s{seed}.frozen7.json"
    saved = json.loads(path.read_text())
    for field in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "n_moved", "cold_starts"):
        if run["metrics"][field] != saved[field]:
            raise RuntimeError(f"archive parity mismatch {app} seed={seed} field={field}")
    for field in ("avg_makespan", "p50_makespan", "p99_makespan"):
        if abs(float(run["metrics"][field]) - float(saved[field])) > 1e-6:
            raise RuntimeError(f"archive parity mismatch {app} seed={seed} field={field}")
    for field in ("provisioned_capacity_s", "cross_host_mb", "same_host_mb"):
        if field in saved.get("resources", {}) and abs(float(run["resources"][field]) - float(saved["resources"][field])) > 1e-6:
            raise RuntimeError(f"archive parity mismatch {app} seed={seed} resource={field}")
    return path


def write_gzip(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def parity_all():
    """Only old, already-consumed seed 1 cells; never reads the v2 outcomes."""
    checks = []
    parity_dir = OUT / "implementation-parity"
    parity_dir.mkdir(parents=True, exist_ok=True)
    observed = {}
    for app in APPS:
        baseline = run_once(app, 1, "observe", reserved=False)
        archive = archived_parity(app, 1, baseline)
        observed[app] = baseline
        checks.append({"app": app, "seed": 1, "check": "observer_zero_action_vs_archive", "status": "pass",
                       "event_hash": baseline["metrics"]["event_hash"], "archive": str(archive)})
        # Replay the first registered eligible state for MapReduce. This is a
        # keep-control parity run on a consumed trace, not a study outcome.
        if app == "660.map-reduce":
            if not baseline["observer"]["samples"]:
                raise RuntimeError("MapReduce parity cell has no eligible replay state")
            record = baseline["observer"]["samples"][0]
            kept = run_once(app, 1, "replay", reserved=False, replay_record=record, replay_action="keep")
            compare_metrics(baseline, kept)
            checks.append({"app": app, "seed": 1, "check": "keep_replay_full_run_parity", "status": "pass",
                           "callback_index": record["callback_index"], "time_s": record["time_s"]})

    # The global comparator must reproduce the existing frozen cumulative rule.
    mr_global = run_once("660.map-reduce", 1, "global", reserved=False)
    from testbed.diag.f7_cumulative_release import run_one as legacy_global_run
    legacy = legacy_global_run("660.map-reduce", 1, budget=12)
    for field in ("event_hash", "n_arrived", "n_completed", "n_unfinished", "avg_makespan",
                  "p50_makespan", "p99_makespan", "n_moved", "cold_starts"):
        if mr_global["metrics"][field] != legacy[field]:
            if not (isinstance(mr_global["metrics"][field], (float, int)) and
                    abs(float(mr_global["metrics"][field]) - float(legacy[field])) <= 1e-6):
                raise RuntimeError(f"global-selector parity mismatch: {field}")
    if mr_global["release"]["selected"] != legacy["release"]["selected"] or mr_global["release"]["realized"] != legacy["release"]["realized"]:
        raise RuntimeError("global-selector release action log differs from frozen comparator")
    checks.append({"app": "660.map-reduce", "seed": 1, "check": "global_selector_vs_frozen_cumulative_rule", "status": "pass",
                   "event_hash": mr_global["metrics"]["event_hash"],
                   "selected": mr_global["release"]["selected"], "realized": mr_global["release"]["realized"]})

    # A nonzero structural action is repeated on a consumed trace to prove
    # deterministic choices, capacity invariants and identical common draws.
    structural_a = run_once("660.map-reduce", 1, "structural", reserved=False)
    structural_b = run_once("660.map-reduce", 1, "structural", reserved=False)
    compare_metrics(structural_a, structural_b)
    if structural_a["release"]["selected"] <= 0 or structural_a["release"]["selected"] != structural_a["release"]["realized"]:
        raise RuntimeError("structural selector did not produce and realize a feasible action")
    checks.append({"app": "660.map-reduce", "seed": 1, "check": "structural_selector_repeat_and_invariants", "status": "pass",
                   "event_hash": structural_a["metrics"]["event_hash"],
                   "selected": structural_a["release"]["selected"], "realized": structural_a["release"]["realized"]})
    value = {"study": "f7-per-node-floor-v2", "status": "pass", "fresh_outcomes_run": False,
             "formal_evaluation_opened": False, "transformer_training": False,
             "seed_scope": "already-consumed development seed 1 only",
             "checks": checks}
    PARITY.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps(value, indent=2))


def parity_replay_action():
    """Exercise one non-keep matched-state replay on a consumed MapReduce cell."""
    if not PARITY.exists() or json.loads(PARITY.read_text()).get("status") != "pass":
        raise RuntimeError("run parity-all first")
    baseline = run_once("660.map-reduce", 1, "observe", reserved=False)
    record = baseline["observer"]["samples"][0]
    action = next((x for x in record["bundles"] if x["id"] == "structural"), None)
    if action is None or not action["pairs"]:
        raise RuntimeError("no structural action was available for consumed-seed replay parity")
    branch = run_once("660.map-reduce", 1, "replay", reserved=False,
                      replay_record=record, replay_action="structural")
    match = branch["release"]["replay_match"]
    if not match or match["event_prefix"] != record["event_prefix"] or match["state_signature"] != record["state_signature"]:
        raise RuntimeError("structural replay did not start at the exact captured state")
    if branch["arrival_hash"] != baseline["arrival_hash"] or branch["initial_layout_hash"] != baseline["initial_layout_hash"]:
        raise RuntimeError("structural replay changed arrivals or initial layout")
    if branch["request_ids_hash"] != baseline["request_ids_hash"] or branch["service_draw_hash"] != baseline["service_draw_hash"]:
        raise RuntimeError("structural replay changed the completed cohort or keyed service draws")
    if branch["release"]["selected"] != len(action["pairs"]) or branch["release"]["realized"] != branch["release"]["selected"]:
        raise RuntimeError("structural replay action was not realized exactly")

    scorer_sources = "\n".join(inspect.getsource(fn) for fn in
                                 (DecisionObserver.feature, PerNodeRelease._features, PerNodeRelease.__call__))
    forbidden = ("sim.events", "sim.sc.arrivals", "busy_until", "future_arrivals", "t_end_effective",
                 "sim.makespans", "sim.request_log", "final_tail")
    leaked = [token for token in forbidden if token in scorer_sources]
    if leaked:
        raise RuntimeError("decision-time scorer source contains forbidden outcome/future access: " + ", ".join(leaked))

    # Equal-risk candidates must preserve the registered global tie-break and
    # produce a stable choice independent of dictionary/list insertion order.
    tied = [{"global_key": [0, -1.0, 3, 0], "structural_key": [0, 0, 0, 0.0, 0, 0, -1.0, 3, 0]},
            {"global_key": [0, -1.0, 1, 0], "structural_key": [0, 0, 0, 0.0, 0, 0, -1.0, 1, 0]}]
    if PerNodeRelease._order(tied, "structural") != sorted(tied, key=lambda x: tuple(x["structural_key"])):
        raise RuntimeError("structural tie ordering is nondeterministic")

    value = json.loads(PARITY.read_text())
    value["checks"].append({"app": "660.map-reduce", "seed": 1,
                            "check": "structural_nonkeep_replay_prefix_cohort_invariants",
                            "status": "pass", "callback_index": match["callback_index"],
                            "time_s": match["time_s"], "action_pairs": action["pairs"],
                            "selected": branch["release"]["selected"],
                            "realized": branch["release"]["realized"]})
    value["checks"].append({"check": "decision_input_leakage_source_audit", "status": "pass",
                            "forbidden_fields_absent": list(forbidden)})
    value["checks"].append({"check": "structural_order_tie_determinism", "status": "pass"})
    PARITY.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps(value["checks"][-3:], indent=2))


def capture_fresh(app, seed):
    verify_freeze()
    row = source_window(app, seed)
    path = OUT / "cells" / f"{app}.s{seed}.capture.json.gz"
    if path.exists():
        raise FileExistsError(path)
    data = run_once(app, seed, "observe", reserved=True)
    if data["trace_row"] != row["trace_row"] or data["trace_offset_min"] != row["trace_offset_min"]:
        raise RuntimeError("capture did not use the exact reserved trace window")
    if len(data["observer"]["samples"]) > 3:
        raise RuntimeError("sample rule exceeded three callback strata")
    data["freeze_sha256"] = verify_freeze()
    write_gzip(path, data)
    print(f"captured observer trace: {app} seed={seed}, callbacks={len(data['observer']['callbacks'])}, sampled={len(data['observer']['samples'])}")


def replay_fresh(app, seed, sample_index, action_id):
    freeze_hash = verify_freeze()
    source = OUT / "cells" / f"{app}.s{seed}.capture.json.gz"
    if not source.exists():
        raise FileNotFoundError(source)
    with gzip.open(source, "rt", encoding="utf-8") as stream:
        captured = json.load(stream)
    if captured.get("freeze_sha256") != freeze_hash:
        raise RuntimeError("capture belongs to a different source freeze")
    samples = captured["observer"]["samples"]
    record = next((x for x in samples if int(x["sampled_stratum"]) == int(sample_index)), None)
    if record is None:
        raise ValueError("requested sample stratum was empty; no substitution is permitted")
    if action_id not in {x["id"] for x in record["bundles"]}:
        raise ValueError("action is not in the frozen candidate bank")
    path = OUT / "cells" / f"{app}.s{seed}.stratum{sample_index}.{action_id}.json.gz"
    if path.exists():
        raise FileExistsError(path)
    branch = run_once(app, seed, "replay", reserved=True, replay_record=record, replay_action=action_id)
    if branch["arrival_hash"] != captured["arrival_hash"] or branch["initial_layout_hash"] != captured["initial_layout_hash"]:
        raise RuntimeError("replay arrivals or initial layout differ from captured native F7")
    if branch["metrics"]["n_arrived"] != captured["metrics"]["n_arrived"]:
        raise RuntimeError("replay arrived cohort differs from native F7")
    data = {"freeze_sha256": freeze_hash, "action": action_id, "capture_metrics": captured["metrics"],
            "capture_request_ids_hash": captured["request_ids_hash"], "capture_service_draw_hash": captured["service_draw_hash"],
            "branch": branch, "paired_complete_workflow_ids_match": branch["request_ids_hash"] == captured["request_ids_hash"],
            "paired_service_draws_match": branch["service_draw_hash"] == captured["service_draw_hash"]}
    if not data["paired_complete_workflow_ids_match"] or not data["paired_service_draws_match"]:
        raise RuntimeError("replay did not preserve the complete request cohort and keyed service draws")
    write_gzip(path, data)
    print(f"replayed {app} seed={seed} stratum={sample_index} action={action_id}; P99={branch['metrics']['p99_makespan']:.6g}s")


def run_cell(app, seed, arm):
    freeze_hash = verify_freeze()
    arms = {"native_f7": "zero", "global_release": "global", "structural_release": "structural"}
    if arm not in arms:
        raise ValueError(f"arm must be one of {sorted(arms)}")
    source_window(app, seed)
    outpath = OUT / "cells" / f"{app}.s{seed}.{arm}.json.gz"
    if outpath.exists():
        raise FileExistsError(outpath)
    result = run_once(app, seed, arms[arm], reserved=True)
    result["freeze_sha256"] = freeze_hash
    write_gzip(outpath, result)
    print(f"completed {app} seed={seed} arm={arm}: n={result['metrics']['n_completed']} P99={result['metrics']['p99_makespan']:.6g}s")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("parity-all", help="consumed development seed parity and deterministic selector checks")
    sub.add_parser("parity-replay-action", help="matched non-keep replay and decision-input audit on a consumed cell")
    sub.add_parser("freeze", help="freeze source and input checksums after parity passes")
    sub.add_parser("verify", help="verify the frozen checksums")
    c = sub.add_parser("capture", help="capture a frozen native-F7 trajectory on a reserved trace")
    c.add_argument("--app", choices=APPS, required=True); c.add_argument("--seed", type=int, required=True)
    r = sub.add_parser("replay", help="replay one frozen candidate bundle from a captured state")
    r.add_argument("--app", choices=APPS, required=True); r.add_argument("--seed", type=int, required=True)
    r.add_argument("--stratum", type=int, choices=(0, 1, 2), required=True); r.add_argument("--action", required=True)
    x = sub.add_parser("run-cell", help="run one registered full-run arm after freeze")
    x.add_argument("--app", choices=APPS, required=True); x.add_argument("--seed", type=int, required=True)
    x.add_argument("--arm", choices=("native_f7", "global_release", "structural_release"), required=True)
    args = ap.parse_args()
    if args.command == "parity-all": parity_all()
    elif args.command == "parity-replay-action": parity_replay_action()
    elif args.command == "freeze": freeze()
    elif args.command == "verify": print(json.dumps({"verified": True, "freeze_sha256": verify_freeze()}, indent=2))
    elif args.command == "capture": capture_fresh(args.app, args.seed)
    elif args.command == "replay": replay_fresh(args.app, args.seed, args.stratum, args.action)
    elif args.command == "run-cell": run_cell(args.app, args.seed, args.arm)


if __name__ == "__main__":
    main()
