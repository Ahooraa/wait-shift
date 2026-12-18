"""Development router rules at F7's root and single-parent decision points."""
from collections import Counter
from time import perf_counter

import numpy as np

from .root_routing import queue_aware_roots
from .sim import Sim
from .solution import Sol


def select_node(sim, function, nodes, source, size, assigned, rule):
    """Score only nodes already holding a replica; ties use transfer and node."""
    sol = Sol(sim) if rule == 'service' else None
    def score(k):
        k = int(k)
        transfer = float(sim.net.stt(size, source, k))
        queued = len(sim.queue[k][function]) + assigned[function, k]
        idle = sim._late_idle[k][function]
        wait = (0.0 if idle > queued else
                (queued + 1 - idle) * float(sim.exec_time[function]) / sim.cnt[function, k])
        if rule == 'transfer': value = transfer
        elif rule == 'queue': value = wait
        elif rule == 'service': value = transfer + sol.service_estimate(function, k, queued)
        else: raise ValueError(rule)
        return (value, transfer, k)
    return min(map(int, nodes), key=score)


def alternate_roots(sim, request):
    # Start from the unchanged complete F7 plan, then revise roots only.
    plan = queue_aware_roots(sim, request)
    if plan is None: return None
    start = perf_counter()
    wf = request.wf
    free = np.array(sim.esc - sim.storage_used, copy=True)
    for task, node in plan.items(): free[node] -= wf.input_total(task)
    assigned = Counter()
    for task in wf.roots:
        f, size, old = wf.ft[task], wf.input_total(task), plan[task]
        free[old] += size
        nodes = np.flatnonzero((sim.cnt[f] > 0) & (free >= size - 1e-9))
        node = select_node(sim, f, nodes, request.origin, size, assigned, sim.router_rule) if len(nodes) else old
        plan[task] = node
        assigned[f, node] += 1
        free[node] -= size
    sim.router_ms.append((perf_counter() - start) * 1000)
    return plan


class RouterComparisonSim(Sim):
    """F7 simulator with a replaceable late-binding node scorer."""
    def _late_bind(self, r, wf, task, source):
        start = perf_counter()
        assigned = Counter()
        for child in wf.children[task]:
            if len(wf.parents[child]) != 1: continue
            f, size = wf.ft[child], wf.input_total(child)
            old = int(r.plan[child])
            nodes = [k for k, count in enumerate(self.cnt[f]) if count > 0 and
                     self.esc[k] - self.storage_used[k] + (size if k == old else 0.0) >= size - 1e-9]
            node = select_node(self, f, nodes, source, wf.ss[(task, child)], assigned, self.router_rule) if nodes else old
            assigned[f, node] += 1
            if node != old:
                self.storage_used[old] -= size
                self.storage_used[node] += size
                r.plan[child] = node
        elapsed = (perf_counter() - start) * 1000
        self.late_bind_ms.append(elapsed)
        self.router_ms.append(elapsed)
