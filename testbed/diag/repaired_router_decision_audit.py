"""Training-only trace audit of repaired Graph–Set route overrides."""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.projected_router import CompletionTimeRouter, GraphSetBoundedCorrectionScorer
from testbed.diag.bounded_router_training import build_sim, scenario_for
from testbed.diag.evaluate_completion_time_router import atomic

BASE = ROOT / "results/host-network/completion-time-router-v2/training"
OUT = BASE / "repaired-decision-audit"
CHECKPOINT = BASE / "repaired-checkpoint.pt"
METADATA = BASE / "repaired-checkpoint-metadata.json"
CELLS = BASE / "repaired-training-comparison/training-cells.json"
APPS = ("690.ml", "660.map-reduce")
SEED = 1307
INTERVAL_S = 60.0
WALL_LIMIT_S = 1800


class DecisionTrace:
    def __init__(self, sim):
        self.sim = sim
        self.eligible_override_decisions = 0
        self.best_by_interval = defaultdict(list)
        self.by_task = defaultdict(list)
        self.latest_route = {}
        self.layouts = []
        self.cause = "mover"

    @staticmethod
    def task_key(req, task):
        return int(req), int(task)

    def on_decision(self, row):
        key = self.task_key(row["request"], row["task"])
        self.latest_route[key] = {
            "kind": str(row["kind"]), "time_s": float(row["time_s"]),
            "node": int(row["chosen_node"]),
        }
        chosen = int(row["chosen_node"])
        baseline = int(row["completion_node"])
        by_node = {int(x["node"]): x for x in row["candidates"]}
        if chosen == baseline:
            return
        chosen_row, baseline_row = by_node[chosen], by_node[baseline]
        wait_delta = (float(chosen_row["projected_wait_s"])
                      - float(baseline_row["projected_wait_s"]))
        finish_delta = (float(chosen_row["projected_finish_s"])
                        - float(baseline_row["projected_finish_s"]))
        if finish_delta < 0.1 and wait_delta < 0.1:
            return
        self.eligible_override_decisions += 1

        scoring = row.get("learned_scoring") or {}
        score_rows = scoring.get("rows", [])
        corrections = scoring.get("corrections_s", [])
        corrected = scoring.get("corrected_finish_s", [])
        by_score = {}
        for i, score_row in enumerate(score_rows):
            node = int(score_row["node"])
            by_score[node] = {
                "features": score_row,
                "learned_correction_s": (float(corrections[i])
                                          if i < len(corrections) else None),
                "corrected_finish_s": (float(corrected[i])
                                       if i < len(corrected) else None),
            }
        rows = []
        for node in sorted(by_node):
            cand = by_node[node]
            rows.append({
                "node": node,
                "queue_now": int(cand["queue_now"]),
                "inflight_before_input_ready": int(cand["inflight_before_input_ready"]),
                "projected_wait_s": float(cand["projected_wait_s"]),
                "transfer_s": float(cand["transfer_s"]),
                "projected_finish_s": float(cand["projected_finish_s"]),
                **by_score.get(node, {}),
            })
        decision_id = self.eligible_override_decisions
        rec = {
            "decision_id": decision_id,
            "kind": str(row["kind"]), "request": key[0], "task": key[1],
            "function": int(row["function"]), "source_node": int(row["source"]),
            "decision_time_s": float(row["time_s"]),
            "arrival_time_s": (None if row.get("arrival_time_s") is None
                               else float(row["arrival_time_s"])),
            "chosen_node": chosen, "completion_time_node": baseline,
            "chosen_minus_completion_projected_finish_s": finish_delta,
            "chosen_minus_completion_projected_wait_s": wait_delta,
            "eligible_nodes": sorted(by_node), "candidates": rows,
            "task_start": None, "task_completion": None,
            "request_completion_time_s": None, "moves": [],
        }
        interval = int(float(row["time_s"]) // INTERVAL_S)
        pool = self.best_by_interval[interval]
        replaced = [x for x in pool if (x["request"], x["task"]) == key]
        for old in replaced:
            self.by_task[key] = [x for x in self.by_task[key]
                                 if x["decision_id"] != old["decision_id"]]
        pool[:] = [x for x in pool if (x["request"], x["task"]) != key]
        pool.append(rec)
        pool.sort(key=lambda x: (
            -float(x["chosen_minus_completion_projected_finish_s"]),
            -float(x["chosen_minus_completion_projected_wait_s"]),
            float(x["decision_time_s"]), int(x["request"]), int(x["task"])))
        kept = pool[:2]
        removed = pool[2:]
        self.best_by_interval[interval] = kept
        for old in removed:
            old_key = self.task_key(old["request"], old["task"])
            self.by_task[old_key] = [x for x in self.by_task[old_key]
                                     if x["decision_id"] != old["decision_id"]]
        if rec in kept:
            self.by_task[key].append(rec)

    def task_started(self, sim, ins, run):
        key = self.task_key(run.req.id, run.task)
        if key not in self.by_task:
            return
        final_route = self.latest_route.get(key)
        common = {
            "start_time_s": float(sim.now), "actual_node": int(run.node),
            "first_enqueue_s": (None if run.t_first is None else float(run.t_first)),
            "last_enqueue_s": (None if run.t_enq is None else float(run.t_enq)),
            "enqueue_to_start_wait_s": (None if run.t_enq is None else
                                         max(0.0, float(sim.now) - float(run.t_enq))),
            "first_enqueue_to_start_s": (None if run.t_first is None else
                                          max(0.0, float(sim.now) - float(run.t_first))),
            "moves_before_start": int(run.n_moves),
            "final_route_before_start": final_route,
        }
        for rec in self.by_task[key]:
            rec["task_start"] = dict(common)

    def wrap_sim(self):
        sim = self.sim
        original_relocate = sim.relocate
        original_reroute = sim._reroute
        original_done = sim._ev_done
        original_apply = sim.apply_placement

        def relocate(run, destination):
            src, before = int(run.node), int(run.n_moves)
            out = original_relocate(run, destination)
            if int(run.n_moves) > before:
                for rec in self.by_task.get(self.task_key(run.req.id, run.task), ()):
                    rec["moves"].append({
                        "time_s": float(sim.now), "source_node": src,
                        "destination_node": int(destination),
                        "cause": self.cause, "move_number": int(run.n_moves),
                    })
            return out

        def reroute(run):
            previous, self.cause = self.cause, "orphan-reroute"
            try:
                return original_reroute(run)
            finally:
                self.cause = previous

        def done(ins, token, c):
            run = ins.run
            key = self.task_key(run.req.id, run.task)
            records = self.by_task.get(key, ())
            end = float(sim.now)
            task_event = {
                "completion_time_s": end, "final_node": int(ins.node),
                "task_duration_s": (None if run.t_start is None else
                                    max(0.0, end - float(run.t_start))),
                "total_moves": int(run.n_moves),
            }
            for rec in records:
                rec["task_completion"] = dict(task_event)
            completes_request = int(run.req.left) == 1
            out = original_done(ins, token, c)
            if completes_request:
                for rec in records:
                    rec["request_completion_time_s"] = float(run.req.t_done)
                    rec["request_makespan_s"] = float(run.req.t_done - run.req.t_arr)
            return out

        def apply_placement(layout):
            before = sim.cnt.copy()
            out = original_apply(layout)
            delta = sim.cnt - before
            if (delta != 0).any():
                self.layouts.append({
                    "time_s": float(sim.now),
                    "replica_count_l1": int(abs(delta).sum()),
                    "changed_function_node_entries": int((delta != 0).sum()),
                })
            return out

        sim.relocate = relocate
        sim._reroute = reroute
        sim._ev_done = done
        sim.apply_placement = apply_placement


def choose_samples(trace):
    selected = [rec for interval in sorted(trace.best_by_interval)
                for rec in trace.best_by_interval[interval]]
    for rec in selected:
        rec["selected_for_report"] = True
    return selected


def run(app):
    sc, sampler, initial, segment = scenario_for(app, SEED)
    metadata = json.loads(METADATA.read_text())
    digest = hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest()
    if (digest != metadata.get("checkpoint_sha256")
            or metadata.get("training_only") is not True
            or metadata.get("evaluation_manifest_opened") is not False
            or SEED not in metadata.get("training_seeds", [])):
        raise RuntimeError("refusing a nontraining or changed checkpoint")
    expected_doc = json.loads(CELLS.read_text())
    expected_row = next(x for x in expected_doc["cells"]
                        if x["app"] == app and int(x["seed"]) == SEED)["learned"]
    if expected_row.get("training_only") is not True:
        raise RuntimeError("saved comparison row is not marked training-only")

    sim = build_sim(sc, initial, SEED, sampler)
    scorer = GraphSetBoundedCorrectionScorer(sc, CHECKPOINT, METADATA)
    trace = DecisionTrace(sim)
    router = CompletionTimeRouter(on_decision=trace.on_decision,
                                  learned_scorer=scorer)
    sim.dispatcher = router.roots
    sim.router_policy = router
    sim.route_observer = trace
    trace.wrap_sim()

    heartbeat = OUT / f"{app}.s{SEED}.heartbeat"
    heartbeat.parent.mkdir(parents=True, exist_ok=True)
    os.environ["DFPS_HEARTBEAT"] = str(heartbeat)
    os.environ["DFPS_HEARTBEAT_EVERY"] = "30"
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError(f"decision audit exceeded {WALL_LIMIT_S}s for {app}.s{SEED}")))
    signal.alarm(WALL_LIMIT_S)
    started = time.perf_counter()
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
    sim.check_invariants()
    if raw.get("n_unfinished", 0) or raw.get("n_completed") != raw.get("n_arrived"):
        raise RuntimeError(f"incomplete audit replay: {raw.get('n_completed')}/{raw.get('n_arrived')}")

    metrics = {k: raw.get(k) for k in (
        "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
        "n_completed", "n_unfinished", "n_moved", "cold_starts", "event_hash")}
    parity = {
        "event_hash": metrics["event_hash"] == expected_row["event_hash"],
        "arrival_hash": hashlib.sha256(json.dumps(
            sc.arrivals, separators=(",", ":")).encode()).hexdigest()
            == expected_row["arrival_hash"],
        "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest()
            == expected_row["initial_layout_hash"],
    }
    for key in ("avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
                "n_completed", "n_unfinished", "n_moved", "cold_starts"):
        parity[key] = metrics[key] == expected_row["metrics"].get(key)
    samples = choose_samples(trace)
    layout_for_sample = {}
    for rec in samples:
        t0 = float(rec["decision_time_s"])
        end = (float(rec["task_completion"]["completion_time_s"])
               if rec.get("task_completion") else t0)
        layout_for_sample[rec["decision_id"]] = [x for x in trace.layouts
                                                  if t0 <= float(x["time_s"]) <= end]
    result = {
        "study": "repaired-graph-set-decision-audit-v1",
        "training_only": True, "evaluation_manifest_opened": False,
        "app": app, "seed": SEED,
        "trace_row": int(segment["trace_row"]),
        "trace_offset_min": int(segment["trace_offset_min"]),
        "checkpoint_sha256": digest,
        "replay_metrics": metrics,
        "saved_metrics": expected_row["metrics"],
        "parity": parity, "exact_parity_pass": all(parity.values()),
        "runtime_s": time.perf_counter() - started,
        "router_stats": router.stats(),
        "eligible_override_decisions": trace.eligible_override_decisions,
        "selected_decisions": [
            {**rec, "scheduled_layout_changes_until_task_completion":
             layout_for_sample[rec["decision_id"]]} for rec in samples],
        "sample_rule": "at most two per 60-second interval; decision-time penalties only; no outcome-based ranking",
        "all_schedule_layout_changes": trace.layouts,
    }
    atomic(OUT / f"{app}.s{SEED}.json", result)
    print(json.dumps({
        "finished": f"{app}.s{SEED}", "requests": metrics["n_completed"],
        "eligible_overrides": trace.eligible_override_decisions, "reported_samples": len(samples),
        "exact_parity": result["exact_parity_pass"],
        "event_hash": metrics["event_hash"], "runtime_s": result["runtime_s"],
    }), flush=True)
    if not result["exact_parity_pass"]:
        raise RuntimeError(f"instrumented replay failed exact parity: {parity}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for app in APPS:
        run(app)


if __name__ == "__main__":
    main()
