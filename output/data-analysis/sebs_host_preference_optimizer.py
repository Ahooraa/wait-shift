"""Exact HOST-1 co-location optimizer for the SeBS-scale structural screen.

This module deliberately has no scenario-batch runner. Its CLI runs only a
small, hand-checkable optimizer self-check; the registered capacity/subset
cells stay gated until that result is reviewed.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from itertools import combinations
from math import isfinite
from typing import Iterable

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


REPLICAS_PER_FUNCTION = 2
SCORE_SCALE = 1_000_000  # edge MB to integer micro-MB; common /4 is applied on output
SOLVER_TIME_LIMIT_S = 60.0


@dataclass(frozen=True)
class Workflow:
    """One app DAG: functions are unique within the app; edges hold MB."""

    name: str
    functions: tuple[str, ...]
    edges: tuple[tuple[str, str, float], ...]


@dataclass
class _Model:
    names: list[str]
    lower: list[float]
    upper: list[float]
    integer: list[int]
    rows: list[tuple[dict[int, float], float, float]]
    x: dict[tuple[str, int], int]
    p: dict[tuple[str, int, int], int] | None
    score_terms: dict[str, dict[int, float]]

    def var(self, name: str, lower: float, upper: float, integer: int = 1) -> int:
        idx = len(self.names)
        self.names.append(name)
        self.lower.append(lower)
        self.upper.append(upper)
        self.integer.append(integer)
        return idx

    def row(self, terms: dict[int, float], lower: float, upper: float) -> None:
        self.rows.append((terms, lower, upper))


def _build(workflows: Iterable[Workflow], capacities, node_hosts, *, enumerate_layouts=False) -> _Model:
    workflows = tuple(workflows)
    capacities = tuple(int(v) for v in capacities)
    node_hosts = tuple(int(v) for v in node_hosts)
    if not capacities or len(capacities) != len(node_hosts):
        raise ValueError("capacities and node_hosts must have equal nonzero length")
    if any(v < 0 for v in capacities):
        raise ValueError("node capacities must be nonnegative")
    hosts = tuple(sorted(set(node_hosts)))
    if hosts != tuple(range(len(hosts))):
        raise ValueError("physical host IDs must be contiguous from zero")

    fn_to_wf: dict[str, str] = {}
    edges: list[tuple[str, str, str, int]] = []
    for wf in workflows:
        if len(set(wf.functions)) != len(wf.functions):
            raise ValueError(f"duplicate function IDs in {wf.name}")
        for fn in wf.functions:
            if fn in fn_to_wf:
                raise ValueError(f"function ID {fn!r} must be unique across workflows")
            fn_to_wf[fn] = wf.name
        for u, v, size_mb in wf.edges:
            if u not in wf.functions or v not in wf.functions:
                raise ValueError(f"edge endpoint missing from workflow {wf.name}")
            if not isfinite(float(size_mb)) or float(size_mb) < 0:
                raise ValueError("edge sizes must be finite and nonnegative")
            edges.append((wf.name, u, v, int(round(float(size_mb) * SCORE_SCALE))))

    model = _Model([], [], [], [], [], {}, {} if enumerate_layouts else None, {wf.name: {} for wf in workflows})
    replicas = REPLICAS_PER_FUNCTION

    # Integer replica counts on logical nodes.
    for fn in fn_to_wf:
        for node in range(len(capacities)):
            model.x[fn, node] = model.var(f"x:{fn}:{node}", 0, replicas)
        model.row({model.x[fn, n]: 1 for n in range(len(capacities))}, replicas, replicas)

    # Node-level capacity constraints.
    for node, cap in enumerate(capacities):
        model.row({model.x[fn, node]: 1 for fn in fn_to_wf}, -np.inf, cap)

    # q[f,h,k] is the one-hot count of function f's replicas on physical host h.
    q: dict[tuple[str, int, int], int] = {}
    for fn in fn_to_wf:
        for host in hosts:
            for count in range(replicas + 1):
                q[fn, host, count] = model.var(f"q:{fn}:{host}:{count}", 0, 1)
            model.row({q[fn, host, count]: 1 for count in range(replicas + 1)}, 1, 1)
            terms = {model.x[fn, node]: 1 for node, h in enumerate(node_hosts) if h == host}
            terms.update({q[fn, host, count]: -count for count in range(replicas + 1)})
            model.row(terms, 0, 0)

    if enumerate_layouts:
        # p[f,n,k] exposes each node allocation as a unique binary pattern so
        # all tied optima can be enumerated without replica-label symmetry.
        assert model.p is not None
        for fn in fn_to_wf:
            for node in range(len(capacities)):
                for count in range(replicas + 1):
                    model.p[fn, node, count] = model.var(f"p:{fn}:{node}:{count}", 0, 1)
                model.row({model.p[fn, node, count]: 1 for count in range(replicas + 1)}, 1, 1)
                terms = {model.x[fn, node]: 1}
                terms.update({model.p[fn, node, count]: -count for count in range(replicas + 1)})
                model.row(terms, 0, 0)

    # Exact linearization of host-count products. For each edge and host,
    # z[k,l] = q[u,h,k] AND q[v,h,l], so its contribution is size*k*l.
    for wf_name, u, v, weight in edges:
        terms = model.score_terms[wf_name]
        for host in hosts:
            for ku in range(replicas + 1):
                for kv in range(replicas + 1):
                    z = model.var(f"z:{wf_name}:{u}:{v}:{host}:{ku}:{kv}", 0, 1)
                    qu, qv = q[u, host, ku], q[v, host, kv]
                    model.row({z: 1, qu: -1}, -np.inf, 0)
                    model.row({z: 1, qv: -1}, -np.inf, 0)
                    model.row({z: 1, qu: -1, qv: -1}, -1, np.inf)
                    if weight and ku and kv:
                        terms[z] = terms.get(z, 0) + weight * ku * kv
    return model


def _solve(model: _Model, objective: dict[int, float] | None = None, extra_rows=()):
    nvars = len(model.names)
    c = np.zeros(nvars, dtype=float)
    if objective:
        for idx, coef in objective.items():
            c[idx] = coef
    rows = list(model.rows) + list(extra_rows)
    ri: list[int] = []
    ci: list[int] = []
    data: list[float] = []
    lows, highs = [], []
    for rid, (terms, low, high) in enumerate(rows):
        for idx, coef in terms.items():
            if coef:
                ri.append(rid)
                ci.append(idx)
                data.append(float(coef))
        lows.append(low)
        highs.append(high)
    matrix = coo_matrix((data, (ri, ci)), shape=(len(rows), nvars)).tocsr()
    constraint = LinearConstraint(matrix, np.asarray(lows), np.asarray(highs))
    return milp(
        c,
        integrality=np.asarray(model.integer, dtype=np.uint8),
        bounds=Bounds(model.lower, model.upper),
        constraints=constraint,
        options={"mip_rel_gap": 0.0, "time_limit": SOLVER_TIME_LIMIT_S},
    )


def _score_from_layout(wf: Workflow, layout, node_hosts) -> int:
    node_hosts = tuple(node_hosts)
    by_fn = {fn: tuple(layout[fn]) for fn in wf.functions}
    score = 0
    for u, v, size_mb in wf.edges:
        weight = int(round(float(size_mb) * SCORE_SCALE))
        for host in set(node_hosts):
            xu = sum(by_fn[u][n] for n, h in enumerate(node_hosts) if h == host)
            xv = sum(by_fn[v][n] for n, h in enumerate(node_hosts) if h == host)
            score += weight * xu * xv
    return score


def solve_optima(wf: Workflow, capacities, node_hosts, *, enumerate_all=True):
    """Return exact max score and (optionally) every tied logical-node layout.

    The score is in integer micro-MB times four. A solver timeout or nonzero
    MIP gap raises RuntimeError; callers must treat it as unresolved.
    """
    model = _build((wf,), capacities, node_hosts, enumerate_layouts=enumerate_all)
    objective = {idx: -coef for idx, coef in model.score_terms[wf.name].items()}
    first = _solve(model, objective)
    if first.status != 0 or first.mip_gap not in (0, 0.0):
        raise RuntimeError(f"optimizer unresolved: status={first.status}, message={first.message}, gap={first.mip_gap}")
    best = int(round(-float(first.fun)))
    if not enumerate_all:
        return {"score_units": best, "score_mb": best / (4 * SCORE_SCALE), "layouts": None, "complete": False}

    assert model.p is not None
    objective_row = (model.score_terms[wf.name], best, best)
    cuts = []
    layouts = set()
    while True:
        res = _solve(model, extra_rows=(*cuts, objective_row))
        if res.status == 2:
            break
        if res.status != 0 or res.mip_gap not in (0, 0.0):
            raise RuntimeError(f"tie enumeration unresolved: status={res.status}, message={res.message}, gap={res.mip_gap}")
        layout = {
            fn: tuple(int(round(res.x[model.x[fn, node]])) for node in range(len(capacities)))
            for fn in wf.functions
        }
        direct = _score_from_layout(wf, layout, node_hosts)
        if direct != best:
            raise RuntimeError(f"objective/layout mismatch: solver={best}, direct={direct}")
        canonical = tuple((fn, layout[fn]) for fn in wf.functions)
        layouts.add(canonical)
        selected = {}
        for fn in wf.functions:
            for node, count in enumerate(layout[fn]):
                selected[model.p[fn, node, count]] = 1
        cuts.append((selected, -np.inf, len(wf.functions) * len(capacities) - 1))
    if not layouts:
        raise RuntimeError("optimizer returned no optimal layout")
    return {"score_units": best, "score_mb": best / (4 * SCORE_SCALE), "layouts": layouts, "complete": True}


def jointly_compatible(workflows, capacities, node_hosts, optimum_units):
    """Test if every workflow can simultaneously attain its individual optimum."""
    workflows = tuple(workflows)
    model = _build(workflows, capacities, node_hosts)
    rows = []
    for wf in workflows:
        target = int(optimum_units[wf.name])
        rows.append((model.score_terms[wf.name], target, target))
    res = _solve(model, extra_rows=rows)
    if res.status == 0 and res.mip_gap in (0, 0.0):
        return True
    if res.status == 2:
        return False
    raise RuntimeError(f"compatibility unresolved: status={res.status}, message={res.message}, gap={res.mip_gap}")


def self_check():
    """A 3-node case with four hand-enumerable tied optimal layouts."""
    wf = Workflow(
        name="toy",
        functions=("A", "B"),
        edges=(("A", "B", 4.0),),
    )
    capacities = (2, 2, 4)
    node_hosts = (0, 0, 1)
    result = solve_optima(wf, capacities, node_hosts, enumerate_all=True)
    expected = {
        (("A", (0, 2, 0)), ("B", (2, 0, 0))),
        (("A", (1, 1, 0)), ("B", (1, 1, 0))),
        (("A", (2, 0, 0)), ("B", (0, 2, 0))),
        (("A", (0, 0, 2)), ("B", (0, 0, 2))),
    }
    if result["score_mb"] != 4.0 or result["layouts"] != expected or not result["complete"]:
        raise AssertionError(f"self-check mismatch: {result!r}")
    compatible = jointly_compatible((wf,), capacities, node_hosts, {"toy": result["score_units"]})
    if not compatible:
        raise AssertionError("single workflow should be compatible with its own optimum")
    return {
        "case": "two functions, one 4 MB edge, two replicas/function, three logical nodes; nodes 0 and 1 share host 0",
        "node_capacities": list(capacities),
        "node_to_host": list(node_hosts),
        "expected_optimal_same_host_mb": 4.0,
        "actual_optimal_same_host_mb": result["score_mb"],
        "expected_tied_layout_count": 4,
        "actual_tied_layout_count": len(result["layouts"]),
        "tied_layouts": [
            [{"function": fn, "replicas_by_node": list(counts)} for fn, counts in layout]
            for layout in sorted(result["layouts"])
        ],
        "single_workflow_joint_compatibility": compatible,
        "result": "PASS",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--self-check", action="store_true", help="run only the hand-checkable optimizer verification")
    args = parser.parse_args()
    if not args.self_check:
        parser.error("only --self-check is available; scenario evaluation is intentionally gated")
    import json

    print(json.dumps(self_check(), indent=2))


if __name__ == "__main__":
    main()
