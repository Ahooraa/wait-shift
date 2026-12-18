"""One-dispatch, paired workflow-impact study for F7's waiting-task order.

Usage:
  reserve
  capture SEED
  replay SEED STATE_ID
  report

The seed reservation and study protocol live in
knowledge/synthesis/f7-queue-order-headroom.md. This driver does not train a
model or read evaluation outputs.
"""
from __future__ import annotations

import hashlib
import json
import math
import signal
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.sim import BUSY, COLD, IDLE, Sim  # noqa: E402
from testbed import frozen_live  # noqa: E402
from testbed.diag.host1_outcome_labels import digest_arrivals  # noqa: E402
from testbed.diag.host1_routing_headroom import scenario  # noqa: E402

OUT = ROOT / "results/host-network/f7-queue-order-headroom-v1"
RESERVATION = OUT / "training-seed-reservation.json"
APP = "660.map-reduce"
MEASURE_START, MEASURE_END = 60.0, 960.0
WARMUP, DURATION, DRAIN_MAX = 60.0, 960.0, 600.0
WALL_LIMIT_S = 1800
RESULT_KEYS = ("avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
               "n_completed", "n_unfinished", "n_moved", "n_rerouted", "event_hash")


class RunTimeout(Exception):
    pass


def _timeout(_signum, _frame):
    raise RunTimeout(f"simulation exceeded {WALL_LIMIT_S}s wall limit")


def timed_run(sim):
    old_handler = signal.signal(signal.SIGALRM, _timeout)
    signal.alarm(WALL_LIMIT_S)
    started = time.perf_counter()
    try:
        result = sim.run()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old_handler)
    return result, time.perf_counter() - started


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def load_reservation():
    if not RESERVATION.is_file():
        raise FileNotFoundError("metadata-only training reservation is required")
    doc = json.loads(RESERVATION.read_text())
    if (doc.get("study") != "f7-queue-order-headroom-v1" or
            doc.get("metadata_only") is not True or
            doc.get("training_only") is not True or
            doc.get("evaluation_manifest_created") is not False or
            doc.get("evaluation_manifest_opened") is not False or
            doc.get("app") != APP or len(doc.get("seeds", [])) != 4):
        raise RuntimeError("study reservation is invalid or not training-only")
    return doc


def scenario_for(seed):
    doc = load_reservation()
    seed = int(seed)
    if seed not in set(map(int, doc["seeds"])):
        raise ValueError("seed is outside the registered training reservation")
    sc, sampler, initial = scenario(APP, seed)
    reserved = doc["segments"][str(seed)]
    if (int(sc.meta["trace_row"]) != int(reserved["trace_row"]) or
            int(sc.meta["trace_offset_min"]) != int(reserved["trace_offset_min"])):
        raise RuntimeError("scenario trace window differs from reservation")
    return sc, sampler, initial, reserved


def json_key(value):
    if isinstance(value, tuple):
        return [json_key(x) for x in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    return value


def task_token(run):
    return [int(run.req.id), int(run.task)]


def sibling_progress(sim, run):
    wf, task, rid = run.req.wf, int(run.task), int(run.req.id)
    cache_key = (id(wf), task)
    peers = sim._sibling_peers.get(cache_key)
    if peers is None:
        parents = tuple(map(int, wf.parents[task]))
        peers = tuple(j for j, p in enumerate(wf.parents)
                      if j != task and tuple(map(int, p)) == parents)
        sim._sibling_peers[cache_key] = peers
    done = sim.completed_tasks.get(rid, set())
    completed = sum(j in done for j in peers)
    ready = sum(run.req.pending[j] == 0 for j in peers)
    return {
        "fraction": float(completed / len(peers)) if peers else 0.0,
        "peer_count": len(peers), "completed_peers": int(completed),
        "input_ready_peers": int(ready),
    }


class QueueOrderSim(Sim):
    """F7-equivalent dispatch with decision-state capture and one forced choice."""

    def __init__(self, *args, forced_state=None, forced_token=None, **kwargs):
        self.forced_state = forced_state
        self.forced_token = None if forced_token is None else tuple(map(int, forced_token))
        self.forced_count = 0
        self.dispatch_ordinal = 0
        self.completed_tasks = defaultdict(set)
        self._sibling_peers = {}
        self.all_request_outcomes = {}
        self.opportunity_counts = Counter()
        self.progress_spread_sum = 0.0
        self.progress_spread_max = 0.0
        self.selected_states = {}
        self.priority = None
        super().__init__(*args, **kwargs)
        self.priority = self.queue_priority

    def _burst(self, now):
        rates = np.asarray(self.sc.meta.get("rate_series", []), dtype=float).reshape(-1)
        index = int(math.floor(float(now) / 60.0))
        if not len(rates) or index < 0 or index >= len(rates):
            return None, None, None
        threshold = float(np.percentile(rates, 75))
        return bool(rates[index] >= threshold), index, threshold

    def _state_signature(self, q, keys, progress):
        rows = [[int(run.req.id), int(run.task), json_key(keys[run]),
                 progress[run]["fraction"], progress[run]["peer_count"]]
                for run in q]
        blob = json.dumps(rows, separators=(",", ":"), sort_keys=False).encode()
        return hashlib.sha256(blob).hexdigest(), rows

    def _dispatch(self, k, f):
        q = self.queue[k][f]
        for replica_index, ins in enumerate(self.inst[k][f]):
            if not q:
                return
            if ins.state != IDLE or ins.swap_to is not None:
                continue
            if self.queue_priority is None:
                chosen = q.popleft()
                self._start(ins, chosen)
                continue

            keys = {}

            def priority_key(run):
                if run not in keys:
                    keys[run] = self.queue_priority(self, run)
                return keys[run]

            native = max(q, key=priority_key)  # same stable first-on-tie rule as Sim._dispatch
            progress = {run: sibling_progress(self, run) for run in q}
            by_request = defaultdict(list)
            for run in q:
                by_request[int(run.req.id)].append(progress[run]["fraction"])
            request_progress = {rid: max(vals) for rid, vals in by_request.items()}
            spread = (max(request_progress.values()) - min(request_progress.values())
                      if len(request_progress) >= 2 else 0.0)
            progress_choice = max(
                enumerate(q),
                key=lambda pair: (progress[pair[1]]["fraction"],
                                  priority_key(pair[1]), -pair[0]),
            )[1]

            eligible_time = MEASURE_START <= self.now < MEASURE_END
            is_target_point, signature = False, None
            if eligible_time:
                is_burst, trace_bin, burst_threshold = self._burst(self.now)
                bucket = "burst" if is_burst else "nonburst"
                half = 0 if self.now < (MEASURE_START + MEASURE_END) / 2 else 1
                stratum = f"h{half}-{bucket}"
                n_requests = len(by_request)
                is_real_choice = n_requests >= 2
                differs = spread > 1e-12
                progress_request = {str(rid): value for rid, value in request_progress.items()}
                self.opportunity_counts["dispatches"] += 1
                self.opportunity_counts[f"dispatches_{bucket}"] += 1
                if is_real_choice:
                    self.opportunity_counts["multi_request"] += 1
                    self.opportunity_counts[f"multi_request_{bucket}"] += 1
                    self.opportunity_counts[f"multi_request_ge3_{bucket}"] += int(n_requests >= 3)
                    self.opportunity_counts[f"multi_request_ge5_{bucket}"] += int(n_requests >= 5)
                    self.opportunity_counts[f"progress_diff_{bucket}"] += int(differs)
                    self.progress_spread_sum += spread
                    self.progress_spread_max = max(self.progress_spread_max, spread)
                differs_from_native = progress_choice is not native
                if differs_from_native:
                    self.opportunity_counts[f"sibling_rule_diff_{bucket}"] += 1

                sample_key = stratum
                target = self.forced_state
                is_target_point = (target is not None and
                                   self.dispatch_ordinal == int(target["dispatch_ordinal"]) and
                                   int(k) == int(target["node"]) and int(f) == int(target["function"]) and
                                   float(self.now) == float(target["time_s"]))
                should_save = (is_real_choice and differs and differs_from_native and
                               int(progress_choice.req.id) != int(native.req.id) and
                               sample_key not in self.selected_states)
                if should_save or is_target_point:
                    key_list = {run: json_key(value) for run, value in keys.items()}
                    signature, signature_rows = self._state_signature(q, key_list, progress)
                if should_save:
                    state_id = hashlib.sha256(
                        f"{self.now:.9f}|{self.dispatch_ordinal}|{k}|{f}|{signature}".encode()
                    ).hexdigest()[:20]
                    self.selected_states[sample_key] = {
                        "state_id": state_id, "stratum": sample_key,
                        "time_s": float(self.now), "trace_bin": trace_bin,
                        "burst_rate_threshold": burst_threshold,
                        "node": int(k), "function": int(f),
                        "dispatch_ordinal": int(self.dispatch_ordinal),
                        "replica_index": int(replica_index),
                        "event_prefix_sha256": self._hash.hexdigest(),
                        "queue_signature_sha256": signature,
                        "n_queued_runs": len(q), "n_distinct_requests": n_requests,
                        "progress_range": float(spread),
                        "request_sibling_progress": progress_request,
                        "native_token": task_token(native),
                        "sibling_rule_token": task_token(progress_choice),
                        "native_priority_key": json_key(keys[native]),
                        "candidates": [
                            {"queue_position": i, "token": task_token(run),
                             "request_arrival_s": float(run.req.t_arr),
                             "request_workflow": int(run.req.wf.id),
                             "task": int(run.task), "function": int(run.f),
                             "node": int(run.node), "priority_key": key_list[run],
                             "sibling_progress": progress[run],
                             "first_enqueued_s": (None if run.t_first is None else float(run.t_first)),
                             "queue_age_s": (None if run.t_first is None else float(self.now-run.t_first))}
                            for i, run in enumerate(q)
                        ],
                        "signature_rows": signature_rows,
                    }

            chosen = native
            if is_target_point:
                checks = {
                    "prefix": self._hash.hexdigest() == target["event_prefix_sha256"],
                    "queue_signature": signature == target["queue_signature_sha256"],
                    "time": float(self.now) == float(target["time_s"]),
                    "native_pick": task_token(native) == list(map(int, target["native_token"])),
                    "sibling_pick": task_token(progress_choice) == list(map(int, target["sibling_rule_token"])),
                }
                if not all(checks.values()):
                    raise RuntimeError("intervention state mismatch: " +
                                       ", ".join(name for name, ok in checks.items() if not ok))
                token = self.forced_token
                candidates = {tuple(task_token(run)): run for run in q}
                if token not in candidates:
                    raise RuntimeError("forced task is not in the current waiting queue")
                chosen = candidates[token]
                self.forced_count += 1

            self.dispatch_ordinal += 1
            self.n_priority_overrides = getattr(self, "n_priority_overrides", 0) + (chosen is not q[0])
            if hasattr(self.queue_priority, "won"):
                self.queue_priority.won(self, chosen)
            q.remove(chosen)
            self._start(ins, chosen)

    def _ev_done(self, ins, token, c):
        run = ins.run
        if run is None:
            return super()._ev_done(ins, token, c)
        req = run.req
        rid, task = int(req.id), int(run.task)
        last = req.left == 1
        self.completed_tasks[rid].add(task)
        result = super()._ev_done(ins, token, c)
        if last:
            self.all_request_outcomes[rid] = {
                "arrival_s": float(req.t_arr),
                "makespan_s": float(self.now - req.t_arr),
                "workflow_id": int(req.wf.id),
                "in_measurement_window": bool(self.in_window(req.t_arr)),
            }
        return result


def build_sim(seed, *, instrumented=False, forced_state=None, forced_token=None):
    sc, sampler, initial, segment = scenario_for(seed)
    arrivals_hash = digest_arrivals(type("ScenarioView", (), {"sc": sc})())
    initial_hash = hashlib.sha256(np.ascontiguousarray(initial).tobytes()).hexdigest()
    cls = QueueOrderSim if instrumented else Sim
    extra = {}
    if instrumented:
        extra.update(forced_state=forced_state, forced_token=forced_token)
    sim, _ = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=WARMUP, duration=DURATION,
        exec_sampler=sampler, sim_cls=cls, drain_factor=DRAIN_MAX / DURATION,
        record_requests=True, **extra)
    return sim, sc, arrivals_hash, initial_hash, segment


def run_one(sim):
    result, wall_s = timed_run(sim)
    sim.check_invariants()
    return result, wall_s


def run_capture(seed):
    seed = int(seed)
    path = OUT / "captures" / f"{APP}.s{seed}.json"
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing capture {path}")

    stock, sc, arrivals_hash, initial_hash, segment = build_sim(seed)
    stock_result, stock_wall = run_one(stock)
    observed, sc2, arrivals2, initial2, _ = build_sim(seed, instrumented=True)
    observed_result, observed_wall = run_one(observed)
    if arrivals_hash != arrivals2 or initial_hash != initial2:
        raise RuntimeError("stock and instrumented F7 scenario hashes differ")
    parity_keys = ("event_hash", "avg_makespan", "p50_makespan", "p99_makespan",
                   "n_arrived", "n_completed", "n_unfinished", "n_moved", "n_rerouted")
    parity = {key: stock_result.get(key) == observed_result.get(key) for key in parity_keys}
    if not all(parity.values()):
        raise RuntimeError("instrumented native F7 parity failed: " +
                           ", ".join(key for key, ok in parity.items() if not ok))
    if int(observed_result["n_unfinished"]) != 0:
        raise RuntimeError("native capture has unfinished requests")

    capture = {
        "study": "f7-queue-order-headroom-v1", "training_only": True,
        "evaluation_manifest_opened": False, "app": APP, "seed": seed,
        "trace_segment": segment,
        "scenario": {key: sc.meta.get(key) for key in (
            "rho", "rho_nominal", "rho_effective", "trace_row", "trace_offset_min",
            "trace_span", "rho_peak", "peak_tasks_per_s", "network_model",
            "capacity_model", "fw_rounding", "fw_load_error", "n_arrivals")},
        "arrival_hash": arrivals_hash, "initial_layout_sha256": initial_hash,
        "native_f7_metrics": {key: stock_result.get(key) for key in RESULT_KEYS},
        "instrumented_f7_metrics": {key: observed_result.get(key) for key in RESULT_KEYS},
        "parity": parity,
        "wall_s": {"stock": stock_wall, "instrumented": observed_wall},
        "dispatch_opportunity_counts": dict(observed.opportunity_counts),
        "mean_sibling_progress_range": (
            observed.progress_spread_sum /
            max(1, observed.opportunity_counts["multi_request"])),
        "max_sibling_progress_range": observed.progress_spread_max,
        "sampled_states": observed.selected_states,
        "all_request_outcomes": observed.all_request_outcomes,
    }
    atomic(path, capture)
    return capture


def request_metrics(outcomes, window_only=False):
    rows = [row for row in outcomes.values()
            if not window_only or row["in_measurement_window"]]
    vals = np.asarray([row["makespan_s"] for row in rows], dtype=float)
    return {
        "n_requests": len(rows),
        "mean_makespan_s": float(vals.mean()) if len(vals) else None,
        "p50_makespan_s": float(np.percentile(vals, 50)) if len(vals) else None,
        "p99_makespan_s": float(np.percentile(vals, 99)) if len(vals) else None,
    }


def run_replay(seed, state_id):
    seed = int(seed)
    capture_path = OUT / "captures" / f"{APP}.s{seed}.json"
    if not capture_path.is_file():
        raise FileNotFoundError(f"capture must finish before replay: {capture_path}")
    capture = json.loads(capture_path.read_text())
    matches = [state for state in capture["sampled_states"].values()
               if state["state_id"] == state_id]
    if len(matches) != 1:
        raise ValueError("state id must match exactly one preregistered sampled state")
    state = matches[0]
    path = OUT / "replays" / f"{APP}.s{seed}.{state_id}.json"
    if path.exists():
        raise FileExistsError(f"refusing to overwrite existing replay {path}")

    sim, sc, arrivals_hash, initial_hash, _ = build_sim(
        seed, instrumented=True, forced_state=state,
        forced_token=state["sibling_rule_token"])
    if arrivals_hash != capture["arrival_hash"] or initial_hash != capture["initial_layout_sha256"]:
        raise RuntimeError("replay scenario hash differs from registered capture")
    result, wall_s = run_one(sim)
    if sim.forced_count != 1:
        raise RuntimeError(f"expected exactly one forced dispatch, observed {sim.forced_count}")
    if int(result["n_unfinished"]) != 0:
        raise RuntimeError("replay left unfinished requests")
    base_result = capture["native_f7_metrics"]
    baseline = capture["all_request_outcomes"]
    branch = sim.all_request_outcomes
    if set(map(int, baseline)) != set(map(int, branch)):
        raise RuntimeError("completed workflow request IDs differ between native and replay")

    deltas = []
    target_request = int(state["sibling_rule_token"][0])
    for rid_text, base in baseline.items():
        rid = int(rid_text)
        delta = float(branch[rid]["makespan_s"] - base["makespan_s"])
        deltas.append({"request": rid, "arrival_s": float(base["arrival_s"]),
                       "in_measurement_window": bool(base["in_measurement_window"]),
                       "native_makespan_s": float(base["makespan_s"]),
                       "replay_makespan_s": float(branch[rid]["makespan_s"]),
                       "delta_s": delta, "is_promoted_request": rid == target_request})
    peers = [row for row in deltas if row["request"] != target_request]
    measured = [row for row in deltas if row["in_measurement_window"]]
    peer_positive = [row["delta_s"] for row in peers if row["delta_s"] > 1e-12]
    peer_negative = [row["delta_s"] for row in peers if row["delta_s"] < -1e-12]
    promoted_row = next(row for row in deltas if row["request"] == target_request)
    target_saving = -promoted_row["delta_s"]
    mean_delta = float(np.mean([row["delta_s"] for row in measured])) if measured else 0.0
    mean_base = request_metrics(baseline, True)["mean_makespan_s"]
    material_floor = max(0.05, 0.05 * float(promoted_row["native_makespan_s"]))
    material = (target_saving >= material_floor and mean_delta < -1e-12 and
                max(peer_positive, default=0.0) <= 0.25 + 1e-12)
    record = {
        "study": "f7-queue-order-headroom-v1", "training_only": True,
        "evaluation_manifest_opened": False, "app": APP, "seed": seed,
        "state_id": state_id, "stratum": state["stratum"],
        "native_token": state["native_token"],
        "sibling_rule_token": state["sibling_rule_token"],
        "event_prefix_sha256": state["event_prefix_sha256"],
        "queue_signature_sha256": state["queue_signature_sha256"],
        "forced_dispatch_count": sim.forced_count,
        "scenario_hashes_match": {
            "arrivals": arrivals_hash == capture["arrival_hash"],
            "initial_layout": initial_hash == capture["initial_layout_sha256"],
        },
        "completion_and_invariants": {
            "n_unfinished": int(result["n_unfinished"]),
            "request_id_sets_match": True,
        },
        "native_metrics": base_result,
        "replay_metrics": {key: result.get(key) for key in RESULT_KEYS},
        "all_arrivals_paired_metrics": {
            "native": request_metrics(baseline, False),
            "replay": request_metrics(branch, False),
        },
        "measured_window_paired_metrics": {
            "native": request_metrics(baseline, True),
            "replay": request_metrics(branch, True),
            "paired_mean_delta_s": mean_delta,
            "paired_p99_delta_s": float(result["p99_makespan"] - base_result["p99_makespan"]),
        },
        "workflow_cost_accounting": {
            "promoted_request": target_request,
            "promoted_request_saving_s": target_saving,
            "other_workflow_total_losses_s": float(sum(peer_positive)),
            "other_workflow_total_gains_s": float(-sum(peer_negative)),
            "net_all_request_saving_s": float(-sum(row["delta_s"] for row in deltas)),
            "net_measured_window_saving_s": float(-sum(row["delta_s"] for row in measured)),
            "largest_other_workflow_loss_s": float(max(peer_positive, default=0.0)),
            "mean_makespan_change_s": mean_delta,
            "mean_makespan_relative_change": (mean_delta / mean_base if mean_base else None),
            "affected_request_count": sum(abs(row["delta_s"]) > 1e-12 for row in deltas),
            "measured_window_affected_request_count": sum(
                row["in_measurement_window"] and abs(row["delta_s"]) > 1e-12 for row in deltas),
        },
        "material_net_win": bool(material),
        "material_threshold": {
            "promoted_request_saving_s": material_floor,
            "measured_window_net_saving_required": True,
            "maximum_peer_loss_s": 0.25,
        },
        "wall_s": wall_s,
        "paired_workflow_deltas": deltas,
    }
    atomic(path, record)
    return record


def summarize_capture(capture):
    counts = capture["dispatch_opportunity_counts"]
    return {"seed": capture["seed"], "counts": counts,
            "mean_progress_range": capture["mean_sibling_progress_range"],
            "max_progress_range": capture["max_sibling_progress_range"],
            "sampled_states": {
                key: {"state_id": value["state_id"], "time_s": value["time_s"],
                      "trace_bin": value["trace_bin"], "n_queued_runs": value["n_queued_runs"],
                      "n_distinct_requests": value["n_distinct_requests"],
                      "progress_range": value["progress_range"],
                      "native_token": value["native_token"],
                      "sibling_rule_token": value["sibling_rule_token"]}
                for key, value in capture["sampled_states"].items()},
            "parity": capture["parity"], "metrics": capture["native_f7_metrics"],
            "wall_s": capture["wall_s"]}


def report():
    doc = load_reservation()
    captures = []
    replay_rows = []
    for seed in map(int, doc["seeds"]):
        path = OUT / "captures" / f"{APP}.s{seed}.json"
        if path.exists():
            captures.append(json.loads(path.read_text()))
        replay_rows.extend(json.loads(p.read_text()) for p in sorted(
            (OUT / "replays").glob(f"{APP}.s{seed}.*.json")) if p.is_file())
    aggregate = Counter()
    progress_spread_weighted = 0.0
    for capture in captures:
        aggregate.update(capture["dispatch_opportunity_counts"])
        progress_spread_weighted += capture["mean_sibling_progress_range"] * capture[
            "dispatch_opportunity_counts"].get("multi_request", 0)
    by_seed = {}
    for seed in map(int, doc["seeds"]):
        rows = [row for row in replay_rows if int(row["seed"]) == seed]
        if not rows:
            by_seed[str(seed)] = {"branches": 0, "passes": False}
            continue
        material_n = sum(bool(row["material_net_win"]) for row in rows)
        mean_branch_delta = float(np.mean([
            row["workflow_cost_accounting"]["mean_makespan_change_s"] for row in rows]))
        by_seed[str(seed)] = {
            "branches": len(rows), "material_net_wins": material_n,
            "mean_of_branch_mean_makespan_changes_s": mean_branch_delta,
            "passes": (material_n >= math.ceil(len(rows) / 2) and mean_branch_delta < -1e-12),
        }
    seed_passes = sum(bool(row.get("passes")) for row in by_seed.values())
    final = {
        "study": "f7-queue-order-headroom-v1", "training_only": True,
        "evaluation_manifest_opened": False, "registered_seeds": doc["seeds"],
        "completed_captures": len(captures), "completed_replays": len(replay_rows),
        "opportunity_counts": dict(aggregate),
        "mean_sibling_progress_range_over_multi_request_choices": (
            progress_spread_weighted / aggregate["multi_request"]
            if aggregate["multi_request"] else None),
        "per_seed_capture": [summarize_capture(c) for c in captures],
        "replays": replay_rows,
        "per_seed_gate": by_seed,
        "seeds_passing": seed_passes,
        "advance_to_learned_priority_design": seed_passes >= 3,
    }
    atomic(OUT / "report.json", final)
    print(json.dumps({
        "registered_seeds": doc["seeds"], "captures": len(captures),
        "replays": len(replay_rows), "opportunity_counts": dict(aggregate),
        "mean_sibling_progress_range": final[
            "mean_sibling_progress_range_over_multi_request_choices"],
        "per_seed_gate": by_seed,
        "advance_to_learned_priority_design": final["advance_to_learned_priority_design"],
    }, indent=2))


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    command = argv[1]
    if command == "capture" and len(argv) == 3:
        capture = run_capture(int(argv[2]))
        print(json.dumps(summarize_capture(capture), indent=2))
    elif command == "replay" and len(argv) == 4:
        record = run_replay(int(argv[2]), argv[3])
        print(json.dumps({key: record[key] for key in (
            "seed", "state_id", "stratum", "workflow_cost_accounting",
            "measured_window_paired_metrics", "material_net_win", "wall_s")}, indent=2))
    elif command == "report" and len(argv) == 2:
        report()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
