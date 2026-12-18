---
title: "Mixed-Poisson DAG co-location conflict diagnostic"
type: synthesis
created: 2026-12-10
updated: 2026-12-11
status: review
author: llm
---

# Mixed-Poisson DAG co-location conflict diagnostic

## Evidence base

This diagnostic tests whether independently optimal DAG co-location choices conflict under the existing mixed-Poisson generator. It uses synthetic Alibaba-like DAGs, distinct function types per task, four logical nodes mapped one-to-one to four HOST-1 groups, and Poisson arrivals. It does not use workflow identity or request origins to define preference.

## Frozen design

Use seeds 9101–9124, `build_scenario(kind="uniform", scale=1, ne=4, n_workflows=2, duration_s=240, synthetic_max_tasks=8, function_mapping="distinct")`. Freeze one replica for every distinct task function. Retain generated node capacities and DAG edge volumes. Configure HOST-1 with the repository profile. A workflow host allocation assigns every fixed replica to one of the four hosts and must satisfy each node's weighted capacity.

For each workflow, enumerate feasible allocations and score the sum of DAG edge volumes whose endpoint replicas share a host. Keep every allocation attaining the maximum. Ties are ordered lexicographically by function ID and host ID only when an arm must choose one. A scenario has a genuine conflict only if no combination of the workflows' individually optimal allocations satisfies all node capacities. If fewer than 3 of 24 scenarios conflict, stop and close this setting as lacking recurring coordination opportunity in this batch.

Only if the conflict gate passes, compare two deterministic arms on those same scenarios. Sequential places workflows in descending total internal edge volume, ties by workflow ID, choosing its highest-scoring feasible allocation under remaining capacity. Joint chooses the combination maximizing total same-host edge volume subject to the same capacities and counts. Use identical DAGs, capacities, Poisson arrivals, service draws, HOST-1 rates, and fixed routing. Report cross-host MB per completed workflow and completion counts for each arm. The difference measures coordination value; within-workflow co-location is available to both.

## Results

The exact host-allocation enumeration found **0 conflicted scenarios out of 24**. Every scenario had at least one capacity-feasible combination of individually optimal workflow placements. The number of distinct optimal node-occupancy patterns per workflow ranged from 2 to 64. Checking all tied patterns prevented arbitrary tie-breaking from creating a false conflict.

| Measure | Result |
| --- | ---: |
| Scenarios checked | 24 |
| Scenarios with any feasible joint combination of individual optima | 24/24 |
| Genuine capacity conflicts | 0/24 |
| Sequential/joint simulation pairs | 0 |

The first check was underpowered for the coordination question: at 2 workflows × 4 hosts × 1 replica/function (6–16 replicas per scenario), preferred placements are mechanically unlikely to conflict regardless of whether conflict exists at realistic scale. The 0/24 result is therefore not evidence about multi-workflow placement conflict at SeBS scale. A realistic-scale structural check was registered separately.

**Decision: CLOSE the original setting as run.** Its preregistered conflict gate was not met, so sequential-versus-joint simulation was not run and cross-host MB or latency was not measured. This closure applies to the small parameterization only; the 0/24 result is not evidence about SeBS-scale coordination.

**Research-direction status:** the user confirmed on 10 Dec 2026 that this coordination idea is closed for this setup. Reopening it would require a materially different, independently justified problem setting and a new registration.

## Limitations

- **Scale:** The 0/24 result applies to two workflows, four hosts, one replica per distinct task function, and DAGs of 3–8 tasks (6–16 replicas per scenario). Because preferred placements are mechanically unlikely to conflict at this scale, it is underpowered for the SeBS-scale coordination question. Larger replica counts or tighter capacities were not tested here.
- **Transfer-rate homogeneity:** HOST-1 assigns the same local and remote transfer rates across all host groups. The tested objective can reveal capacity-packing conflict, but it cannot test preference caused by topological network differences.

The reproducible enumerator is [`mixed_poisson_host_conflict.py`](../../output/data-analysis/mixed_poisson_host_conflict.py). Its saved scenario-level capacities, workflow sizes, and tie-set counts are in the ignored result directory `results/host-network/mixed-poisson-host-preference/`.
