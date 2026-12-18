"""Frozen node-join policy with a single capture/forced-action hook.

Derived verbatim from f7_node_join_capacity._install_node_join_policy, except
for the hook directly after candidate scoring and its explicit force flag.
"""
from types import MethodType
import math
import time
from testbed.diag import f7_node_join_capacity as original
from testbed.diag import f7_donor_swap as donor
from testbed.diag import f7_workflow_donor as workflow

EPS = original.EPS
COOLDOWN_S = original.COOLDOWN_S
_local_idle_can_serve = original._local_idle_can_serve
_has_target_pending = original._has_target_pending
_function_work = original._function_work
_feasible_candidates = original._feasible_candidates
_pressure = original._pressure

def install_capture_policy(sim):
    active = workflow._track_arrived_workflows(sim)
    native_enqueue = sim._enqueue

    def tracked_enqueue(_sim, run, node):
        result = native_enqueue(run, node)
        row = active.get(int(run.req.id))
        if row is not None:
            row.setdefault("assigned", {})[int(run.task)] = int(run.node)
        return result

    sim._enqueue = MethodType(tracked_enqueue, sim)
    native_relocate = sim.relocate

    def tracked_relocate(_sim, run, node):
        result = native_relocate(run, node)
        row = active.get(int(run.req.id))
        if row is not None:
            row.setdefault("assigned", {})[int(run.task)] = int(run.node)
        return result

    sim.relocate = MethodType(tracked_relocate, sim)
    state = {"opportunities": 0, "join_queue_decisions": 0, "eligible_action_sets": 0,
             "successful_swaps": [], "skip_reasons": {}, "seen": set(),
             "last_by_node_target": {}, "check_ms": [], "layout_snapshots": [], "scores": []}
    native_dispatch = sim._dispatch
    native_decide = sim.adjuster.decide

    def bump(reason):
        state["skip_reasons"][reason] = state["skip_reasons"].get(reason, 0) + 1

    def wrapped_dispatch(_sim, k, f):
        native_dispatch(k, f)
        if _sim.now < donor.WARMUP_S - EPS or _sim.now >= donor.DURATION_S - EPS:
            return
        queue = _sim.queue[k][f]
        if not queue:
            return
        joins = [run for run in queue if len(run.req.wf.parents[int(run.task)]) >= 2]
        if not joins:
            return
        run = min(joins, key=lambda x: (float(x.t_enq), int(x.req.id), int(x.task)))
        key = (round(float(_sim.now), 9), int(k), int(f), int(run.req.id), int(run.task))
        if key in state["seen"]:
            return
        state["seen"].add(key)
        state["opportunities"] += 1
        state["join_queue_decisions"] += 1
        started = time.perf_counter()
        try:
            if _local_idle_can_serve(_sim, int(k), int(f), run):
                bump("usable_idle_target_on_same_node")
                return
            if _has_target_pending(_sim, int(f)):
                bump("target_cold_or_pending")
                return
            cooldown_key = (int(k), int(f))
            previous = state["last_by_node_target"].get(cooldown_key, -math.inf)
            if _sim.now - previous < COOLDOWN_S - EPS:
                bump("node_target_cooldown")
                return

            target_work, target_unstarted, target_join_work = _function_work(_sim, int(k), int(f))
            target_n = int(_sim.cnt[int(f), int(k)])
            scored = []
            feasible = _feasible_candidates(_sim, int(k), int(f))
            state["eligible_action_sets"] += 1
            for donor_f, ins, margin in feasible:
                donor_work, donor_unstarted, donor_join_work = _function_work(_sim, int(k), donor_f)
                donor_n = int(_sim.cnt[donor_f, int(k)])
                before = max(_pressure(target_work, target_n), _pressure(donor_work, donor_n))
                target_after = float(_sim.cold_start[int(f)]) + _pressure(target_work, target_n + 1)
                after = max(target_after, _pressure(donor_work, donor_n - 1))
                gain = before - after
                scored.append({"gain_work_s": float(gain), "donor_function": donor_f,
                               "instance": ins, "capacity_margin_after": margin,
                               "target_work_s": float(target_work), "target_unstarted_tasks": target_unstarted,
                               "target_join_work_s": float(target_join_work),
                               "donor_work_s": float(donor_work), "donor_unstarted_tasks": donor_unstarted,
                               "donor_join_work_s": float(donor_join_work),
                               "target_replicas_before": target_n, "donor_replicas_before": donor_n,
                               "pressure_before_s": float(before),
                               "target_pressure_after_s": float(target_after),
                               "pressure_after_s": float(after)})
            scored.sort(key=lambda x: (-x["gain_work_s"], x["donor_function"]))
            scored, force_conversion = sim._conversion_decision_hook(_sim, int(k), int(f), run, state, scored)
            state["scores"].append({"time_s": float(_sim.now), "node": int(k), "target_function": int(f),
                                    "queued_join_request": int(run.req.id), "queued_join_task": int(run.task),
                                    "queued_join_wait_s": max(0.0, float(_sim.now - run.t_enq)),
                                    "target_work_s": float(target_work), "target_join_work_s": float(target_join_work),
                                    "candidates": [{key: value for key, value in item.items() if key != "instance"}
                                                   for item in scored]})
            if not scored or (scored[0]["gain_work_s"] <= EPS and not force_conversion):
                bump("no_positive_feasible_local_conversion")
                return

            best = scored[0]
            donor_f, ins = int(best["donor_function"]), best["instance"]
            counts_before = int(_sim.cnt[:, int(k)].sum())
            _sim.swap_instance(int(k), donor_f, int(f))
            _sim._fst_cache = {}
            if int(_sim.cnt[:, int(k)].sum()) != counts_before:
                raise AssertionError("node join conversion changed the per-node replica count")
            if int(_sim.cnt[donor_f, int(k)]) < 1:
                raise AssertionError("node join conversion removed the donor's last local replica")
            if float(_sim.cnt[:, int(k)] @ _sim.sc.fw) > float(_sim.sc.ecc[int(k)]) + EPS:
                raise AssertionError("node join conversion exceeded rounded weighted capacity")
            _sim.check_invariants()
            state["last_by_node_target"][cooldown_key] = float(_sim.now)
            state["successful_swaps"].append({
                "time_s": float(_sim.now), "node": int(k), "target_function": int(f),
                "donor_function": donor_f, "queued_join_request_id": int(run.req.id),
                "queued_join_task": int(run.task), "join_queue_len": sum(
                    1 for q in _sim.queue[int(k)][int(f)]
                    if len(q.req.wf.parents[int(q.task)]) >= 2),
                "target_work_s": best["target_work_s"], "target_join_work_s": best["target_join_work_s"],
                "donor_work_s": best["donor_work_s"], "gain_work_s": best["gain_work_s"],
                "pressure_before_s": best["pressure_before_s"], "pressure_after_s": best["pressure_after_s"],
                "capacity_margin_after": best["capacity_margin_after"],
                "cold_start_s": float(_sim.cold_start[int(f)])})
        finally:
            state["check_ms"].append((time.perf_counter() - started) * 1e3)

    def wrapped_decide(_adjuster, _sim):
        result = native_decide(_sim)
        state["layout_snapshots"].append({"time_s": float(_sim.now),
                                          "layout_node_by_function": _sim.cnt.T.astype(int).tolist(),
                                          "switch_log": dict(_adjuster.log[-1]) if _adjuster.log else None})
        return result

    sim._dispatch = MethodType(wrapped_dispatch, sim)
    sim.adjuster.decide = MethodType(wrapped_decide, sim.adjuster)
    return state
