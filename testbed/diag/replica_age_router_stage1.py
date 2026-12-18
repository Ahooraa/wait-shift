"""Training-only MapReduce study of replica-age residual estimates.

Usage: capture SEED | replay SEED | report
Only the four registered development seeds (1307--1310) are accepted.
"""
from __future__ import annotations

import hashlib
import json
import signal
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.projected_router import CompletionTimeRouter, completion_candidate_features
from dfps.sim import BUSY, Sim
from dfps.solution import service_estimate_reference
from testbed import frozen_live
from testbed.diag import mapreduce_route_opportunity as paired

APP = "660.map-reduce"
SEEDS = (1307, 1308, 1309, 1310)
MEASURE_START, MEASURE_END = 60.0, 960.0
TIME_BINS = ((60.0, 285.0), (285.0, 510.0), (510.0, 735.0), (735.0, 960.0))
NEAR_TIE_S = 0.05
IMMEDIATE_WAIT_S = 0.001
SHRINK_PRIOR_N = 5.0
MATERIAL_ABS_S = 0.25
MATERIAL_REL = 0.05
WALL_LIMIT_S = 1800
OUT = ROOT / "results/host-network/completion-time-router-v2/training/replica-age-stage1"


def atomic(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    tmp.replace(path)


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def jsonable(value):
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dict):
        return {str(k): jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(v) for v in value]
    if hasattr(value, "detach"):
        return value.detach().cpu().numpy().tolist()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def workflow_graph(wf):
    return {
        "workflow_id": int(wf.id), "task_count": int(wf.n),
        "tasks": [{"task": t, "function": int(wf.ft[t]),
                   "parents": list(map(int, wf.parents[t])),
                   "children": list(map(int, wf.children[t]))}
                  for t in range(wf.n)],
        "state_edges": [{"parent": int(i), "child": int(j),
                         "state_mb": float(size)}
                        for (i, j), size in sorted(wf.ss.items())],
        "root_input_mb": float(wf.input_size),
    }


class AgeTraceSim(Sim):
    """No-op observational hooks: cache request objects and realized durations."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._req_objects = {}
        self.completed_durations = defaultdict(list)

    def _plan(self, req):
        self._req_objects[int(req.id)] = req
        return super()._plan(req)

    def _ev_done(self, ins, token, c):
        run = ins.run
        if run is not None and MEASURE_START <= float(run.req.t_arr) < MEASURE_END:
            self.completed_durations[int(run.f)].append(float(self.now - run.t_start))
        return super()._ev_done(ins, token, c)


def direct_replica_inputs(sim, f, node):
    rows = []
    for g, instances in enumerate(sim.inst[int(node)]):
        for ins in instances:
            final = ins.swap_to if ins.swap_to is not None else ins.f
            if int(final) != int(f):
                continue
            row = {"instance_function": int(ins.f), "final_function": int(final),
                   "state": int(ins.state), "swap_to": (None if ins.swap_to is None else int(ins.swap_to))}
            if ins.run is not None:
                row["running_function"] = int(ins.run.f)
                row["elapsed_s"] = max(0.0, float(sim.now - ins.run.t_start))
                row["running_task"] = int(ins.run.task)
                row["running_request"] = int(ins.run.req.id)
            if ins.state != BUSY:
                row["remaining_warm_s"] = max(0.0, float(ins.warm_at - sim.now)) if ins.state else 0.0
            rows.append(row)
    return rows


def candidate_capture(sim, router, decision, candidate, f, request):
    node = int(candidate["node"])
    ready_at = float(candidate["input_ready_s"])
    inbound = router._inflight_before(f, node, ready_at)
    queue = sim.queue[node][f]
    avails = sim.live_availability(f, node)
    return {
        "node": node,
        "projected_wait_s": float(candidate["projected_wait_s"]),
        "projected_finish_s": float(candidate["projected_finish_s"]),
        "transfer_s": float(candidate["transfer_s"]),
        "input_ready_s": ready_at,
        "queue_length": len(queue),
        "queued_work": [{"request": int(run.req.id), "task": int(run.task),
                         "enqueued_s": float(run.t_enq),
                         "elapsed_queue_s": max(0.0, float(sim.now - run.t_enq)),
                         "moves": int(run.n_moves)} for run in queue],
        "incoming_work": [{"function": int(item[0]), "node": int(item[1]),
                            "ready_s": float(item[2]),
                            "ready_in_s": max(0.0, float(item[2] - sim.now)),
                            "event_kind": str(item[4])}
                           for item in inbound],
        "incoming_count": len(inbound),
        "availability_inputs": [{"availability_s": float(a), "kind": int(kind)}
                                 for a, kind in avails],
        "replicas": direct_replica_inputs(sim, f, node),
        "candidate_features": completion_candidate_features(candidate, sim.now, sim.N).tolist(),
        "service_mean_s": float(sim.exec_time[f]),
        "function_weight": float(sim.sc.fw[f]),
        "node_capacity": float(sim.sc.ecc[node]),
        "request_origin": int(request.origin),
    }


def capture(seed):
    if int(seed) not in SEEDS:
        raise ValueError("only registered training seeds 1307--1310 are allowed")
    path = OUT / f"capture.s{seed}.json"
    if path.exists():
        raise FileExistsError(f"refusing to overwrite frozen capture: {path}")
    sc, sampler, initial, _ = paired.scenario_for(APP, int(seed))
    sim, _ = frozen_live.build(
        sc, initial, int(seed), arm="frozen7", warmup=MEASURE_START,
        duration=MEASURE_END, drain_factor=600.0 / MEASURE_END,
        exec_sampler=sampler, sim_cls=AgeTraceSim,
    )
    counts = Counter()
    observed_count = 0
    tie_best = {}
    control_best = defaultdict(list)
    workflow_graphs = {str(wf.id): workflow_graph(wf) for wf in sc.workflows}
    fgraph, edges = __import__("dfps.graph_set_router", fromlist=["graph_inputs"]).graph_inputs(sc)

    def observe(row):
        nonlocal observed_count
        now = float(row["time_s"])
        if not MEASURE_START <= now < MEASURE_END or row["kind"] not in ("root", "late_bind"):
            return
        bin_id = next((i for i, (lo, hi) in enumerate(TIME_BINS) if lo <= now < hi), None)
        if bin_id is None:
            return
        counts[f"decisions.bin{bin_id}.{row['kind']}"] += 1
        observed_count += 1
        f = int(row["function"])
        candidates = row["candidates"]
        if len(candidates) < 2:
            return
        counts[f"eligible_two_plus.bin{bin_id}.{row['kind']}"] += 1
        req = sim._req_objects.get(int(row["request"]))
        if req is None:
            raise RuntimeError(f"request graph missing for {row['request']}")
        gap = float(candidates[1]["projected_finish_s"] - candidates[0]["projected_finish_s"])
        top_busy = any(
            ins.f == f and ins.swap_to is None and ins.state == BUSY and ins.run is not None
            for cand in candidates[:2] for ins in sim.inst[int(cand["node"])][f])
        near = gap <= NEAR_TIE_S and top_busy
        immediate = float(candidates[0]["projected_wait_s"]) <= IMMEDIATE_WAIT_S
        if near:
            counts[f"near_tie_busy.bin{bin_id}"] += 1
        if immediate:
            counts[f"immediate_control.bin{bin_id}"] += 1
        state_id = f"s{seed}.{row['kind']}.r{row['request']}.t{row['task']}"
        observed_count += 1
        rank_tie = sha("tie|" + state_id)
        rank_control = sha("control|" + state_id)
        def materialize(role):
            candidate_inputs = [candidate_capture(sim, router, row, c, f, req)
                                for c in candidates]
            return {
                "state_id": state_id, "seed": int(seed), "app": APP,
                "kind": row["kind"], "request": int(row["request"]),
                "task": int(row["task"]), "workflow_id": int(req.wf.id),
                "half": f"bin{bin_id}",
                "time_s": now, "arrival_time_s": float(row["arrival_time_s"]),
                "time_bin": int(bin_id), "event_prefix_sha256": row["event_prefix_sha256"],
                "candidate_nodes": list(map(int, row["candidate_nodes"])),
                "completion_node": int(row["completion_node"]),
                "chosen_node": int(row["chosen_node"]), "function": f,
                "source": int(row["source"]), "sample_role": role,
                "projected_finish_gap_s": gap,
                "classification": {"busy_near_tie": near,
                                    "immediate_start_control": immediate,
                                    "near_tie_threshold_s": NEAR_TIE_S,
                                    "immediate_wait_threshold_s": IMMEDIATE_WAIT_S},
                "workflow_graph": workflow_graph(req.wf),
                "candidate_inputs": candidate_inputs,
                "function_graph_inputs": jsonable(fgraph),
                "function_graph_edges": jsonable(edges),
                "functions": [{"id": int(fn.id), "mean_exec_s": float(fn.exec_time),
                               "cold_start_s": float(fn.cold_start),
                               "weight": float(sc.fw[fn.id])} for fn in sc.functions],
                "network": {"model": str(sc.network.model), "host_ids": jsonable(sc.network.hosts),
                            "effective_hops": jsonable(sc.network.h),
                            "bandwidth_mb_s": float(sc.network.bw),
                            "propagation_delay_s": float(sc.network.epd)},
            }
        if near:
            old = tie_best.get(bin_id)
            if old is None or rank_tie < old[0]:
                tie_best[bin_id] = (rank_tie, materialize("busy_near_tie"))
        if immediate:
            half = "early" if now < 510.0 else "late"
            bucket = control_best[half]
            if len(bucket) < 3 or rank_control < bucket[-1][0]:
                bucket.append((rank_control, state_id,
                               materialize("immediate_start_control")))
                bucket.sort(key=lambda x: x[0])
                del bucket[3:]

    router = CompletionTimeRouter(on_decision=observe)
    sim.dispatcher, sim.router_policy = router.roots, router
    previous = signal.getsignal(signal.SIGALRM)
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(
        TimeoutError(f"capture exceeded {WALL_LIMIT_S}s for seed {seed}")))
    signal.alarm(WALL_LIMIT_S)
    try:
        raw = sim.run()
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)
    sim.check_invariants()
    reference = json.loads((paired.STAGE1 / f"{APP}.s{seed}.completion-time.json").read_text())
    if raw.get("event_hash") != paired.event_hash_of(reference):
        raise RuntimeError(f"capture changed baseline event hash for seed {seed}")
    # Fixed, outcome-blind selection: 1 hashed busy near-tie per 225 s bin;
    # 1 hashed immediate-start control in each half-window, distinct from ties.
    selected = []
    chosen_ids = set()
    for bin_id in range(len(TIME_BINS)):
        pick = tie_best.get(bin_id)
        counts[f"sample_frame.busy_near_tie.bin{bin_id}"] = int(pick is not None)
        if pick:
            selected.append(pick[1])
            chosen_ids.add(pick[1]["state_id"])
    for half in ("early", "late"):
        pool = [row for row in control_best[half] if row[1] not in chosen_ids]
        counts[f"sample_frame.immediate_control.{half}"] = int(bool(pool))
        if pool:
            pick = pool[0][2]
            selected.append(pick)
            chosen_ids.add(pick["state_id"])
    if len({r["state_id"] for r in selected}) != len(selected):
        raise RuntimeError("sampling produced duplicate decision states")
    payload = {
        "study": "replica-age-router-stage1", "training_only": True,
        "evaluation_manifest_opened": False, "app": APP, "seed": int(seed),
        "arrival_hash": paired.digest_arrivals(type("S", (), {"sc": sc})()),
        "initial_layout_hash": hashlib.sha256(initial.tobytes()).hexdigest(),
        "event_hash": raw.get("event_hash"),
        "metrics": {key: raw.get(key) for key in (
            "avg_makespan", "p50_makespan", "p99_makespan", "n_arrived",
            "n_completed", "n_unfinished", "n_moved")},
        "decision_counts": dict(counts),
        "duration_observations": {str(f): values for f, values in sorted(sim.completed_durations.items())},
        "state_count_observed": observed_count,
        "selected_states": selected,
        "sample_rule": {
            "time_bins_s": [list(x) for x in TIME_BINS],
            "near_tie_s": NEAR_TIE_S, "requires_busy_replica_in_top_two": True,
            "immediate_wait_s": IMMEDIATE_WAIT_S,
            "tie_sample": "minimum SHA256 of stable state ID per time bin",
            "control_sample": "minimum SHA256 of stable state ID per half-window, excluding selected tie states",
        },
        "max_states": 6,
        "decision_prefix_control_hash_checked": True,
    }
    atomic(path, payload)
    print(json.dumps({"captured": seed, "states_seen": observed_count,
                      "selected": len(selected), "selected_ties": sum(x["sample_role"] == "busy_near_tie" for x in selected),
                      "selected_controls": sum(x["sample_role"] == "immediate_start_control" for x in selected),
                      "event_hash_match": True}), flush=True)


def duration_folds(captures):
    """Precompute each leave-one-seed-out duration vector once."""
    functions = sorted({int(f) for cap in captures.values()
                        for f in cap["duration_observations"]})
    folds = {}
    for heldout in SEEDS:
        for function in functions:
            parts = [np.asarray(captures[other]["duration_observations"].get(str(function), []),
                                dtype=np.float64)
                     for other in SEEDS if other != heldout]
            folds[(heldout, function)] = np.concatenate(parts) if parts else np.empty(0)
    return folds


def age_estimate(seed, function, age, mu, duration_cache):
    samples = duration_cache[(int(seed), int(function))]
    residuals = samples[samples > float(age)] - float(age)
    n = int(residuals.size)
    conditional = float(residuals.mean()) if n else float(mu)
    shrunk = (n * conditional + SHRINK_PRIOR_N * float(mu)) / (n + SHRINK_PRIOR_N)
    return {"estimate_s": shrunk, "eligible_duration_count": n,
            "training_duration_count": int(samples.size), "conditional_mean_s": conditional,
            "function_mean_s": float(mu), "prior_strength_n": SHRINK_PRIOR_N}


def score_state(state, captures, duration_cache=None):
    duration_cache = duration_cache or duration_folds(captures)
    f = int(state["function"])
    mu = float(state["candidate_inputs"][0]["service_mean_s"])
    now = float(state["time_s"])
    scored = []
    for cand in state["candidate_inputs"]:
        avail = [float(x["availability_s"]) for x in cand["availability_inputs"]]
        kinds = [int(x["kind"]) for x in cand["availability_inputs"]]
        ages = [float(r["elapsed_s"]) for r in cand["replicas"]
                if r.get("state") == BUSY and r.get("swap_to") is None
                and int(r.get("instance_function", -1)) == f]
        busy_idx = [i for i, k in enumerate(kinds) if k == BUSY]
        if len(ages) != len(busy_idx):
            raise RuntimeError(f"busy-age/availability mismatch in {state['state_id']} node {cand['node']}")
        age_rows = []
        for i, age in zip(busy_idx, ages):
            est = age_estimate(int(state["seed"]), f, age, mu, duration_cache)
            avail[i] = est["estimate_s"]
            age_rows.append({"age_s": age, **est})
        ahead = int(cand["queue_length"]) + int(cand["incoming_count"])
        service_finish = service_estimate_reference(avail, mu, ahead)
        ready = float(cand["input_ready_s"])
        start = max(ready, now + service_finish - mu)
        finish = start + mu
        scored.append({"node": int(cand["node"]), "projected_start_s": start,
                       "projected_finish_s": finish,
                       "projected_wait_s": max(0.0, start - ready),
                       "transfer_s": float(cand["transfer_s"]),
                       "age_estimates": age_rows,
                       "eligibility_ahead_count": ahead})
    return sorted(scored, key=lambda x: (x["projected_finish_s"], x["transfer_s"], x["node"]))


def replay_seed(seed):
    capture_path = OUT / f"capture.s{seed}.json"
    payload = json.loads(capture_path.read_text())
    states = payload["selected_states"]
    all_caps = {s: json.loads((OUT / f"capture.s{s}.json").read_text()) for s in SEEDS}
    duration_cache = duration_folds(all_caps)
    scored_states = []
    for state in states:
        age_scores = score_state(state, all_caps, duration_cache)
        baseline_node = int(state["completion_node"])
        age_choice = int(age_scores[0]["node"])
        # Two fixed, feasible branches: the age score's best nonbaseline node,
        # then the best remaining age-ranked nonbaseline node.
        alternatives = [x["node"] for x in age_scores if x["node"] != baseline_node][:2]
        state = dict(state)
        state["age_scores"] = age_scores
        state["age_choice_node"] = age_choice
        state["alternative_nodes"] = alternatives
        scored_states.append(state)
    control = paired.run_cell(seed, scored_states)
    control_path = OUT / f"control.s{seed}.json"
    atomic(control_path, control)
    branches = []
    for state in scored_states:
        for node in state["alternative_nodes"]:
            alt = paired.run_cell(seed, [state], force_state=state, force_node=node)
            result = {"state_id": state["state_id"], "node": int(node),
                      "age_choice_node": state["age_choice_node"],
                      "control": control["state_results"][state["state_id"]],
                      "alternative": alt["state_results"][state["state_id"]],
                      "event_hash": alt["event_hash"],
                      "forced_applied": alt["forced_applied"],
                      "decision_prefix_verified": True}
            branches.append(result)
            atomic(OUT / f"partial.replay.s{seed}.json", {"seed": seed, "branches": branches})
            print(json.dumps({"branch_done": state["state_id"], "node": node,
                              "age_choice": state["age_choice_node"],
                              "workflow_makespan_s": result["alternative"]["request"]["makespan_from_arrival_s"]}),
                  flush=True)
    atomic(OUT / f"replay.s{seed}.json", {"seed": seed, "states": scored_states,
                                             "control": control, "branches": branches,
                                             "training_only": True,
                                             "evaluation_manifest_opened": False})


def report():
    captures = {s: json.loads((OUT / f"capture.s{s}.json").read_text()) for s in SEEDS}
    outcomes = {s: json.loads((OUT / f"replay.s{s}.json").read_text()) for s in SEEDS}
    # Candidate-rank agreement compares predicted finish ordering to observed
    # target task completion delay across baseline and replayed alternatives.
    seed_rows = {}
    all_pair = []
    for seed in SEEDS:
        doc = outcomes[seed]
        branches_by_state = defaultdict(dict)
        for b in doc["branches"]:
            branches_by_state[b["state_id"]][int(b["node"])] = b["alternative"]
        picks = []
        for state in doc["states"]:
            control = doc["control"]["state_results"][state["state_id"]]
            outcomes_by_node = {int(state["completion_node"]): control}
            outcomes_by_node.update(branches_by_state[state["state_id"]])
            ranked = [r for r in state["age_scores"] if int(r["node"]) in outcomes_by_node]
            pairs = []
            for i, a in enumerate(ranked):
                for b in ranked[i + 1:]:
                    # Predicted order is lower projected task finish first.
                    pa, pb = float(a["projected_finish_s"]), float(b["projected_finish_s"])
                    oa = outcomes_by_node[int(a["node"])]["task"]["finish_delay_from_decision_s"]
                    ob = outcomes_by_node[int(b["node"])]["task"]["finish_delay_from_decision_s"]
                    if oa is None or ob is None:
                        continue
                    d_pred, d_obs = pa - pb, float(oa) - float(ob)
                    concord = 0.5 if abs(d_pred) <= 1e-12 or abs(d_obs) <= 1e-12 else float(d_pred * d_obs > 0)
                    pairs.append(concord)
                    all_pair.append(concord)
            baseline_ms = control["request"]["makespan_from_arrival_s"]
            age_node = int(state["age_choice_node"])
            chosen_obs = outcomes_by_node.get(age_node, control)
            chosen_ms = chosen_obs["request"]["makespan_from_arrival_s"]
            delta = None if baseline_ms is None or chosen_ms is None else float(baseline_ms - chosen_ms)
            threshold = max(MATERIAL_ABS_S, MATERIAL_REL * float(baseline_ms or 0.0))
            picks.append({"state_id": state["state_id"], "role": state["sample_role"],
                          "baseline_node": int(state["completion_node"]), "age_choice_node": age_node,
                          "selected_alternative": age_node != int(state["completion_node"]),
                          "age_choice_replayed": age_node in outcomes_by_node,
                          "workflow_saving_s": delta, "material_threshold_s": threshold,
                          "control_workflow_makespan_s": baseline_ms,
                          "material_help": bool(delta is not None and delta >= threshold),
                          "material_harm": bool(delta is not None and delta <= -threshold),
                          "pairwise_order_concordance": float(np.mean(pairs)) if pairs else None,
                          "paired_candidate_pairs": len(pairs)})
        deltas = [x["workflow_saving_s"] for x in picks if x["workflow_saving_s"] is not None]
        seed_rows[seed] = {
            "occurrences": captures[seed]["decision_counts"],
            "occurrence_rates": {
                "busy_near_tie_per_eligible_decision": (
                    sum(v for k, v in captures[seed]["decision_counts"].items()
                        if k.startswith("near_tie_busy.")) /
                    max(1, sum(v for k, v in captures[seed]["decision_counts"].items()
                               if k.startswith("eligible_two_plus.")))),
                "immediate_start_per_eligible_decision": (
                    sum(v for k, v in captures[seed]["decision_counts"].items()
                        if k.startswith("immediate_control.")) /
                    max(1, sum(v for k, v in captures[seed]["decision_counts"].items()
                               if k.startswith("eligible_two_plus.")))),
            },
            "selected_states": len(picks), "busy_ties": sum(x["role"] == "busy_near_tie" for x in picks),
            "immediate_controls": sum(x["role"] == "immediate_start_control" for x in picks),
            "workflow_saving_s_per_state": deltas,
            "mean_workflow_saving_s": float(np.mean(deltas)) if deltas else None,
            "wins": sum(x["workflow_saving_s"] > 1e-12 for x in picks if x["workflow_saving_s"] is not None),
            "losses": sum(x["workflow_saving_s"] < -1e-12 for x in picks if x["workflow_saving_s"] is not None),
            "ties": sum(abs(x["workflow_saving_s"]) <= 1e-12 for x in picks if x["workflow_saving_s"] is not None),
            "material_helps": sum(x["material_help"] for x in picks),
            "material_harms": sum(x["material_harm"] for x in picks),
            "age_selected_alternatives": sum(x["selected_alternative"] for x in picks),
            "age_selected_workflow_wins": sum(x["selected_alternative"] and x["workflow_saving_s"] > 1e-12 for x in picks if x["workflow_saving_s"] is not None),
            "age_selected_workflow_losses": sum(x["selected_alternative"] and x["workflow_saving_s"] < -1e-12 for x in picks if x["workflow_saving_s"] is not None),
            "mean_age_selected_loss_s": float(np.mean([-x["workflow_saving_s"] for x in picks
                if x["selected_alternative"] and x["workflow_saving_s"] < -1e-12])) if any(
                    x["selected_alternative"] and x["workflow_saving_s"] < -1e-12 for x in picks
                    if x["workflow_saving_s"] is not None) else 0.0,
            "worst_age_selected_loss_s": max((-
                x["workflow_saving_s"] for x in picks if x["selected_alternative"]
                and x["workflow_saving_s"] is not None and x["workflow_saving_s"] < 0), default=0.0),
            "pairwise_order_concordance": float(np.mean([x["pairwise_order_concordance"] for x in picks if x["pairwise_order_concordance"] is not None])) if any(x["pairwise_order_concordance"] is not None for x in picks) else None,
            "picks": picks,
        }
    busy_seed_gates = {}
    for s in SEEDS:
        busy = [x for x in seed_rows[s]["picks"] if x["role"] == "busy_near_tie"
                and x["workflow_saving_s"] is not None]
        if busy:
            mean_save = float(np.mean([x["workflow_saving_s"] for x in busy]))
            mean_base = float(np.mean([x["control_workflow_makespan_s"] for x in busy]))
            threshold = max(MATERIAL_ABS_S, MATERIAL_REL * mean_base)
            busy_seed_gates[s] = {"states": len(busy), "mean_saving_s": mean_save,
                                  "mean_control_makespan_s": mean_base,
                                  "required_saving_s": threshold,
                                  "passes": mean_save >= threshold}
        else:
            busy_seed_gates[s] = {"states": 0, "passes": False}
    seed_repeat = sum(bool(busy_seed_gates[s]["passes"]) for s in SEEDS)
    rank_score = float(np.mean(all_pair)) if all_pair else None
    enough = sum(seed_rows[s]["busy_ties"] for s in SEEDS) >= 8
    pass_rank = rank_score is not None and rank_score >= 0.60
    pass_savings = seed_repeat >= 3
    decision = "advance" if enough and pass_rank and pass_savings else "stop"
    tested_rows = []
    for seed in SEEDS:
        for b in outcomes[seed]["branches"]:
            base_ms = b["control"]["request"]["makespan_from_arrival_s"]
            alt_ms = b["alternative"]["request"]["makespan_from_arrival_s"]
            saving = None if base_ms is None or alt_ms is None else float(base_ms - alt_ms)
            threshold = max(MATERIAL_ABS_S, MATERIAL_REL * float(base_ms or 0.0))
            tested_rows.append({"seed": seed, "state_id": b["state_id"], "node": b["node"],
                                "workflow_saving_s": saving,
                                "task_start_delay_s": b["alternative"]["task"]["start_delay_from_decision_s"],
                                "task_finish_delay_s": b["alternative"]["task"]["finish_delay_from_decision_s"],
                                "last_enqueue_queue_wait_s": (None if b["alternative"]["task"]["start_s"] is None or b["alternative"]["task"]["enqueue_s"] is None else max(0.0, b["alternative"]["task"]["start_s"] - b["alternative"]["task"]["enqueue_s"])),
                                "moved_before_execution": b["alternative"]["task"]["moved_before_start"],
                                "moves_before_execution": b["alternative"]["task"]["moves_before_start"],
                                "material_help": bool(saving is not None and saving >= threshold),
                                "material_harm": bool(saving is not None and saving <= -threshold),
                                "tie": bool(saving is not None and abs(saving) <= 1e-12)})
    result = {
        "study": "replica-age-router-stage1", "training_only": True,
        "evaluation_manifest_opened": False, "age_estimator": {
            "formula": "(n*mean(T-a | T>a) + 5*mean(T))/(n+5)",
            "duration_training": "all completed in-window tasks from the other three registered seeds",
            "leave_one_seed_out": True, "prior_strength_n": SHRINK_PRIOR_N},
        "preregistered_thresholds": {"busy_near_tie_s": NEAR_TIE_S,
            "immediate_wait_s": IMMEDIATE_WAIT_S,
            "material_workflow_saving": "max(0.25s, 5% of control workflow makespan)",
            "minimum_busy_tie_states": 8, "rank_concordance": 0.60,
            "repeatability": "mean saving >=0.25 s on at least 3 seeds with busy-tie states"},
        "pairwise_task_finish_order_concordance": rank_score,
        "pairs_scored": len(all_pair), "busy_tie_states_total": sum(seed_rows[s]["busy_ties"] for s in SEEDS),
        "seeds_with_material_seed_mean_saving": seed_repeat,
        "tested_alternative_summary": {
            "branches": len(tested_rows),
            "workflow_helped": sum(x["workflow_saving_s"] > 1e-12 for x in tested_rows if x["workflow_saving_s"] is not None),
            "workflow_harmed": sum(x["workflow_saving_s"] < -1e-12 for x in tested_rows if x["workflow_saving_s"] is not None),
            "ties": sum(x["tie"] for x in tested_rows),
            "material_helped": sum(x["material_help"] for x in tested_rows),
            "material_harmed": sum(x["material_harm"] for x in tested_rows),
            "largest_workflow_saving_s": max((x["workflow_saving_s"] for x in tested_rows if x["workflow_saving_s"] is not None), default=None),
            "largest_workflow_loss_s": min((x["workflow_saving_s"] for x in tested_rows if x["workflow_saving_s"] is not None), default=None),
            "rows": tested_rows,
        },
        "gate": {"enough_tie_states": enough, "rank_pass": pass_rank,
                 "repeatable_saving_pass": pass_savings, "decision": decision},
        "per_seed_busy_tie_gate": busy_seed_gates,
        "by_seed": seed_rows,
        "paired_branches": sum(len(outcomes[s]["branches"]) for s in SEEDS),
    }
    atomic(OUT / "report.json", result)
    print(json.dumps({"decision": decision, "rank_concordance": rank_score,
                      "busy_tie_states": result["busy_tie_states_total"],
                      "repeatable_seeds": seed_repeat,
                      "branches": result["paired_branches"]}, indent=2))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if len(sys.argv) < 2:
        raise SystemExit("usage: replica_age_router_stage1.py capture SEED | replay SEED | report")
    if sys.argv[1] == "capture" and len(sys.argv) == 3:
        capture(int(sys.argv[2]))
    elif sys.argv[1] == "replay" and len(sys.argv) == 3:
        replay_seed(int(sys.argv[2]))
    elif sys.argv[1] == "report" and len(sys.argv) == 2:
        report()
    else:
        raise SystemExit("invalid command")


if __name__ == "__main__":
    main()
