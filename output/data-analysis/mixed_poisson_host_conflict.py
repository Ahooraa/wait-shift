"""Exact DAG-co-location conflict check for the frozen mixed-Poisson batch."""

from __future__ import annotations

import json
from itertools import product
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.workload import build_scenario


SEEDS = tuple(range(9101, 9125))
N_NODES = 4
MAX_DAG_TASKS = 8
DEFAULT_OUT = ROOT / "results/host-network/mixed-poisson-host-preference/conflicts.json"


def best_host_allocations(sc, workflow_id):
    """Return all capacity-feasible host assignments with maximal same-host edge volume."""
    workflow = sc.workflows[workflow_id]
    functions = tuple(dict.fromkeys(workflow.ft))
    best_score = float("-inf")
    best = []

    for nodes in product(range(len(sc.ecc)), repeat=len(functions)):
        function_node = dict(zip(functions, nodes))
        used = np.zeros(len(sc.ecc), dtype=float)
        for function, node in function_node.items():
            used[node] += float(sc.fw[function])
        if np.any(used > sc.ecc + 1e-9):
            continue

        score = sum(
            float(size)
            for (parent, child), size in workflow.ss.items()
            if function_node[workflow.ft[parent]] == function_node[workflow.ft[child]]
        )
        occupancy = tuple(int(round(value)) for value in used)
        if score > best_score + 1e-9:
            best_score = score
            best = {occupancy}
        elif abs(score - best_score) <= 1e-9:
            best.add(occupancy)

    if not best:
        raise RuntimeError(f"workflow {workflow_id} has no feasible host allocation")
    return best_score, sorted(best)


def scenario_record(seed):
    scenario = build_scenario(
        seed,
        kind="uniform",
        scale=1.0,
        ne=N_NODES,
        n_workflows=2,
        pool_size=1,
        duration_s=240.0,
        synthetic_max_tasks=MAX_DAG_TASKS,
        function_mapping="distinct",
    )
    network_profile = json.loads(
        (ROOT / "testbed/network_profiles/host1-lan-120.json").read_text(encoding="utf-8")
    )
    scenario.network.use_hosts(
        np.arange(N_NODES),
        network_profile["local_mb_s"],
        network_profile["remote_mb_s"],
    )
    if any(len(set(workflow.ft)) != workflow.n for workflow in scenario.workflows):
        raise RuntimeError("the frozen distinct-function assumption was violated")

    optima = [best_host_allocations(scenario, workflow_id) for workflow_id in range(2)]
    joint_optima_fit = any(
        np.all(np.asarray(left) + np.asarray(right) <= scenario.ecc + 1e-9)
        for left in optima[0][1]
        for right in optima[1][1]
    )
    return {
        "seed": seed,
        "workflow_task_counts": [workflow.n for workflow in scenario.workflows],
        "node_capacities": [int(value) for value in scenario.ecc],
        "arrival_counts": [sum(wid == workflow_id for _, wid, _ in scenario.arrivals) for workflow_id in range(2)],
        "arrival_count_used_for_outcome": False,
        "individual_optimum_same_host_mb": [score for score, _ in optima],
        "optimal_occupancy_patterns": [len(patterns) for _, patterns in optima],
        "has_feasible_combination_of_individual_optima": joint_optima_fit,
        "conflict": not joint_optima_fit,
    }


def main():
    records = [scenario_record(seed) for seed in SEEDS]
    report = {
        "study": "mixed-poisson-host-preference",
        "seeds": list(SEEDS),
        "settings": {
            "arrival_process": "existing independent uniform-Poisson workflow arrivals",
            "logical_nodes_and_hosts": N_NODES,
            "workflows_per_scenario": 2,
            "maximum_tasks_per_dag": MAX_DAG_TASKS,
            "replicas_per_distinct_task_function": 1,
            "preference": "sum of DAG edge MB whose endpoint replicas share a host",
            "tie_handling": "retain all individually optimal occupancy patterns",
        },
        "scenario_count": len(records),
        "conflict_count": sum(record["conflict"] for record in records),
        "records": records,
    }
    output = DEFAULT_OUT
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"scenarios={report['scenario_count']} conflicts={report['conflict_count']} output={output}")


if __name__ == "__main__":
    main()
