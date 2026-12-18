"""Optional observer for F7 workflow readiness and routing diagnostics.

Install before the simulator starts. Observation reads only current state;
reference readiness records are collected separately after events occur.
"""

from types import MethodType
from collections import defaultdict, deque


class WorkflowObserver:
    def __init__(self):
        self.active = {}
        self.completed_tasks = {}
        self.ready_events = []
        self._ready_by_task = {}
        self.plan_times = {}
        self.n_planned_requests = 0
        self.n_expected_tasks = 0
        self.ready_delays = defaultdict(lambda: deque(maxlen=256))

    def install(self, sim):
        if hasattr(sim, "forecast_headroom_observer"):
            raise ValueError("An observer is already installed")
        if sim.now != 0 or sim.active:
            raise ValueError("Install before the simulation starts")
        sim.forecast_headroom_observer = self
        original_plan = sim._plan
        original_state = sim._ev_state
        original_enqueue = sim._enqueue
        original_done = sim._ev_done

        def plan(s, req):
            self.active[req.id] = req
            self.completed_tasks.setdefault(req.id, {})
            planned = original_plan(req)
            if planned:
                self.plan_times[req.id] = float(s.now)
                self.n_planned_requests += 1
                self.n_expected_tasks += int(req.wf.n)
            return planned

        def state(s, req, task, extra):
            if req.pending[task] == 1:
                key = (req.id, task)
                if key in self._ready_by_task:
                    raise ValueError("Duplicate task readiness")
                record = {"request_id": req.id, "workflow_id": req.wf.id,
                          "task_id": task, "function": req.wf.ft[task],
                          "ready_time": float(s.now), "node": None,
                          "route_time": None}
                self.ready_events.append(record)
                self._ready_by_task[key] = record
                self.ready_delays[(int(req.wf.id), int(task))].append(
                    max(0.0, float(s.now - req.t_arr)))
            return original_state(req, task, extra)

        def enqueue(s, run, node):
            # _enqueue recursively reroutes if this node lacks capacity. Only
            # the first actual queue destination counts as the routed node.
            if run.t_first is None and s.cnt[run.f, node] > 0:
                record = self._ready_by_task[(run.req.id, run.task)]
                if record["node"] is None:
                    record["node"] = int(node)
                    record["route_time"] = float(s.now)
            return original_enqueue(run, node)

        def done(s, instance, token, extra):
            run = instance.run
            if run is None:
                return original_done(instance, token, extra)
            req, task, node = run.req, run.task, instance.node
            result = original_done(instance, token, extra)
            self.completed_tasks[req.id][task] = {"node": int(node), "time": float(s.now)}
            if req.t_done is not None:
                self.active.pop(req.id, None)
                self.completed_tasks.pop(req.id, None)
                self.plan_times.pop(req.id, None)
            return result

        sim._plan = MethodType(plan, sim)
        sim._ev_state = MethodType(state, sim)
        sim._enqueue = MethodType(enqueue, sim)
        sim._ev_done = MethodType(done, sim)
        return self

    def snapshot(self, sim):
        """Return observable active tasks without sampled completion times."""
        running = {}
        queued = {}
        for node_index, functions in enumerate(sim.queue):
            for queue in functions:
                for run in queue:
                    queued[(run.req.id, run.task)] = {
                        "node": int(node_index),
                        "queued_since": float(run.t_enq),
                    }
        for node in sim.inst:
            for instances in node:
                for instance in instances:
                    run = instance.run
                    if run is not None:
                        running[(run.req.id, run.task)] = {
                            "node": int(instance.node),
                            "elapsed_s": max(0.0, float(sim.now - run.t_start)),
                        }
        requests = []
        for req in sorted(self.active.values(), key=lambda item: item.id):
            requests.append({
                "request_id": req.id, "workflow_id": req.wf.id,
                "arrival_time": float(req.t_arr), "origin": int(req.origin),
                "plan_time": self.plan_times.get(req.id),
                "plan": None if req.plan is None else [int(req.plan[t]) for t in range(req.wf.n)],
                "pending": list(req.pending),
                "completed": dict(self.completed_tasks[req.id]),
                "running": {task: data for (rid, task), data in running.items() if rid == req.id},
                "queued": {task: data for (rid, task), data in queued.items() if rid == req.id},
            })
        return {"time": float(sim.now), "requests": requests}
