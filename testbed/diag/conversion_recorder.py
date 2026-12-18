"""Capture registered local conversion choices using observable simulator state."""
from __future__ import annotations

import hashlib

from testbed.diag import conversion_replay_checks as checks
from testbed.diag import f7_node_join_bottleneck_v1 as gate


def visible_state(sim, node, function, run, policy_state):
    workflows = []
    for request_id, row in sorted(sim._active_workflow_tasks.items()):
        req = row["req"]
        workflows.append({"request_id": int(request_id), "arrival_s": float(req.t_arr),
                          "origin": int(req.origin), "not_started": sorted(map(int, row["not_started"])),
                          "assigned": {str(k): int(v) for k, v in row.get("assigned", {}).items()},
                          "plan": None if req.plan is None else list(map(int, req.plan)),
                          "pending": list(map(int, req.pending)),
                          "functions": list(map(int, req.wf.ft)),
                          "parents": [list(map(int, parents)) for parents in req.wf.parents],
                          "edge_sizes_mb": [[int(a), int(b), float(size)]
                                            for (a, b), size in sorted(req.wf.ss.items())],
                          "held": {str(task): [[int(k), float(size)] for k, size in pieces]
                                   for task, pieces in req.held.items()}})
    return {"time_s": float(sim.now), "node": node, "function": function,
            "request_id": int(run.req.id), "task": int(run.task),
            "counts": sim.cnt.tolist(), "rates": sim.lam.tolist(),
            "node_capacity": sim.sc.ecc.tolist(), "function_weights": sim.sc.fw.tolist(),
            "cold_start_s": sim.cold_start.tolist(),
            "inflight_transfers": [record for records in sim._observable_inflight.values()
                                   for record in records],
            "cooldowns": [[int(k), int(f), float(t)] for (k, f), t in sorted(
                policy_state["last_by_node_target"].items())],
            "hosts": None if sim.net.hosts is None else sim.net.hosts.tolist(),
            "queues": [[[int(item.req.id), int(item.task), float(item.t_enq)]
                        for item in sim.queue[k][f]] for k in range(sim.N) for f in range(sim.F)],
            "busy_elapsed_s": [[[max(0.0, float(sim.now - ins.run.t_start))
                                  for ins in sim.inst[k][f]
                                  if ins.state == gate.node_join.sim_module.BUSY and ins.run is not None]
                                 for f in range(sim.F)] for k in range(sim.N)],
            "active_workflows": workflows}


class Recorder:
    def __init__(self, target=None, forced_action=None):
        self.target = target
        self.forced_action = forced_action
        self.selected = {}
        self.counts = {f"{b}:{kind}": 0 for b in range(4) for kind in ("agreement", "disagreement")}
        self.ordinal = 0
        self.forced_action_count = 0
        self.replayed_decision = None

    def __call__(self, sim, node, function, run, policy_state, scored):
        self.ordinal += 1
        target_pressure = gate._pressure(sim, function, node)
        maximum = max(gate._pressure(sim, f, k) for f in range(sim.F) for k in range(sim.N))
        passes = target_pressure + gate.EPS >= maximum
        ungated = int(scored[0]["donor_function"]) if scored and scored[0]["gain_work_s"] > gate.EPS else None
        gated = ungated if passes else None
        category = "agreement" if ungated == gated else "disagreement"
        bucket = min(3, max(0, int((sim.now - 60.0) // 225.0)))
        stratum = f"{bucket}:{category}"
        self.counts[stratum] += 1
        is_target = self.target is not None and self.ordinal == self.target["ordinal"]
        prior = self.selected.get(stratum)
        ordering = (float(sim.now), int(run.req.id), int(run.task), node)
        replace = prior is None or ordering < tuple(prior["selection_order"])
        if replace or is_target:
            visible = visible_state(sim, node, function, run, policy_state)
            prefix = sim._hash.hexdigest()
            state_hash = checks.signature(visible)
            state_id = hashlib.sha256(f"{self.ordinal}|{prefix}|{state_hash}".encode()).hexdigest()
            record = {"state_id": state_id, "ordinal": self.ordinal, "event_prefix_hash": prefix,
                      "observable_state_hash": state_hash, "observable_state": visible,
                      "category": category, "stratum": stratum, "gated_choice": gated,
                      "selection_order": list(ordering),
                      "ungated_choice": ungated, "feasible_donors": [int(x["donor_function"]) for x in scored],
                      "scores": [{k: v for k, v in x.items() if k != "instance"} for x in scored]}
            if replace:
                self.selected[stratum] = record
            if is_target:
                for key in ("state_id", "event_prefix_hash", "observable_state_hash"):
                    if record[key] != self.target[key]:
                        raise RuntimeError(f"reconstructed decision mismatch: {key}")
                self.forced_action_count += 1
                self.replayed_decision = record
                if self.forced_action == "keep":
                    return [], False
                matches = [item for item in scored if item["donor_function"] == self.forced_action]
                if len(matches) != 1:
                    raise RuntimeError("forced donor is no longer feasible")
                return matches, True
        return (scored if passes else []), False
