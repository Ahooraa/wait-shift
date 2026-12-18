---
title: "SeBS-scale host-preference conflict diagnostic"
type: synthesis
created: 2026-12-10
updated: 2026-12-11
status: review
author: llm
---

# SeBS-scale host-preference conflict diagnostic

## Evidence base

The earlier [[mixed-poisson-host-preference]] check found 0/24 conflicts at two workflows, four hosts, one replica per function, and DAGs of 3–8 tasks. That run remains closed as executed; it is a record of an underpowered check, not a prior result to confirm or overturn. This is the first real test of the multi-workflow coordination hypothesis at SeBS scale, using the repository's measured SeBS-Flow application DAGs, more logical nodes, and multiple replicas per function.

## Preregistration

**Registered on 10 Dec 2026, before calculating any preferred placements or conflicts. The user authorized the frozen 264-cell run on 11 Dec 2026 after reviewing the optimizer check and scope clarifications. At authorization, no scenario cell had been evaluated.**

### Question and scope

At a larger SeBS-Flow scale, do individual DAG-locality optima repeatedly conflict when they share the physical-host capacity budget? This tests capacity packing only. The HOST-1 transfer rates are homogeneous across physical host pairs, so this cannot test a preference caused by topological network heterogeneity. It is a static placement-feasibility diagnostic, not an end-to-end latency or realized-traffic comparison.

### Frozen workload and capacity batch

- The six SeBS-Flow templates in the earlier 57-subset scope were Video, Trip Booking, MapReduce, ExCamera, ML, and 1000Genome. This study uses the four core workloads in the main F7 comparisons: Video (`650.vid`), MapReduce (`660.map-reduce`), ExCamera (`680.excamera`), and ML (`690.ml`), with their existing measured state-volume profiles. Trip Booking is excluded because it was dropped from the core comparison plan; 1000Genome was added as a supplementary simulator comparison, not as one of the four core workloads. This keeps the registered question aligned with the project's primary workload set.
- Test every subset of these four apps containing at least two apps: six pairs, four triples, and the all-four set, for **11 subsets total**. No single-app subsets are included because a single app cannot have an inter-workflow coordination conflict. The earlier 57 counted all subsets of size 2–6 from the six SeBS templates (`C(6,2)+…+C(6,6)`); it is not derived from 11. The 11 are the complete multi-app subsets of the four core workloads (`C(4,2)+C(4,3)+C(4,4)`). The six-template scope was the wrong app universe for this study and is superseded before outcomes.
- Reserve 24 capacity draws, seeds 9201–9224. A metadata-only scan of 16,707 result/manifest headers found no collision with these seed IDs. These are **independently generated pseudorandom capacity realizations, not a structured grid**: for each seed `s`, generate 10 node capacities as `numpy.random.default_rng(s).integers(5, 26, size=10)`, i.e. iid discrete-uniform values from 5 through 25. The 24 seeds are the independent-draw denominator for the recurrence gate. The capacity vector for each seed is reused across all 11 subsets for paired comparisons; these 11 cells within one draw are not independent.
- Use 10 logical nodes mapped to four physical hosts in the existing HOST-1 grouping 3/2/3/2. Each logical node receives an integer unit capacity drawn uniformly from 5 through 25, inclusive. Enforce each node's capacity separately; do not replace node capacities with host-aggregate constraints.
- Give each distinct SeBS function type in an active subset exactly two unit replicas. Each replica is assigned to one logical node; replicas of a function may be split across nodes and hosts. Counts and capacities are fixed; no sizing or routing choice is part of this diagnostic.
- Use the existing SeBS-Flow DAG and profile conversion in `dfps/sebsflow.py` and `testbed/sebs_scenario.py`: edge MB is `max(0.001, producer median blob-upload bytes / 1e6 / producer out-degree)`. For edge `e=(u,v)` of size `s`, let `x[f,n]` be the integer number of replicas of function `f` on logical node `n`, and `X[f,H]` the sum over nodes on physical host `H`. Score potential same-host traffic as `s * sum_H(X[u,H] * X[v,H]) / 4`. This is the fraction of equally likely producer/consumer replica pairs that share a host, multiplied by edge MB. It is a structural preference score, not measured execution traffic.
- Origins, arrivals, workflow identity preferences, and network rates do not define a workflow's preferred host assignment. DAG edges and their measured state volumes are the only preference signal.

### Exact preference and conflict test

For each application separately, find its maximum structural preference score under the full node-capacity vector. Return the complete set of tied optimal logical-node allocations. For each active subset, test whether one joint assignment can attain every selected application's individual maximum at the same time under the shared node capacities.

- A **genuine conflict** requires both: (1) the combined fixed replica counts fit within total cluster capacity, and (2) no shared-capacity assignment attains all selected apps' individual maxima.
- If fixed counts exceed total capacity, classify the subset as **capacity-infeasible**, not conflicted. Do not reduce counts, alter capacities, or replace its seed.
- Use an exact mixed-integer linear formulation with node-level capacity constraints. The host-count products are linearized with one-hot host counts and exact product indicators; the same-host score is represented in integer micro-MB units. Require solver status optimal and zero MIP gap. A timeout, nonzero gap, or failed implementation check is **unresolved**, never a conflict. The hand-check explicitly enumerates tied optima as a set; the full batch uses the same exact optimum constraints and compatibility test.

### Optimizer verification gate

On 11 Dec 2026, the optimizer passed this hand-check before any registered scenario cell was evaluated:

- **Case:** two functions `A` and `B`, one directed edge `A→B` of 4 MB, two replicas per function, three logical nodes with capacities `[2,2,4]`, and node-to-host map `[0,0,1]`.
- **Expected:** maximum potential same-host transfer is 4 MB. There are exactly four optimal node-allocation layouts: the two replicas of both functions on node 2; or both functions on host 0, distributed across nodes 0 and 1 as `(A0,B0)=(0,2),(1,1),(2,0)`.
- **Actual:** 4.0 MB and exactly those four tied layouts; exhaustive tie enumeration completed. The one-workflow joint-compatibility check returned true. **PASS.**
- **Frozen implementation:** Python 3.12.3, SciPy 1.13.1 `scipy.optimize.milp`, `mip_rel_gap=0`, 60 s solver limit. Optimizer SHA-256 `f298a8cbcc6def54e039a6c8944f6af90250da1472977108d3f1a184bd48c106`; SciPy HiGHS wrapper SHA-256 `59dc07280c885616bcc6aabf91e841d1b025a9aacab7499d5c6850fc8a669aa4`. Input SHA-256: `dfps/sebsflow.py` `9c6b116397d4d9541ee854b08a79372717e46732132f34475f35531045211f3c`; `testbed/sebs_scenario.py` `905eeccf1115bfe63297b243b7c72d6096833e51c8f09d5acb5d05d166b0a077`; `testbed/sebs_profiles.json` `d83b5b8bc444742afa629a2275ed6fd1601fc88cb635e906eb7291a30013d8d9`.
- **Gate status:** optimizer verified, reviewed, and accepted. The user authorized the corrected 264-cell batch on 11 Dec 2026. No scenario cell had been evaluated before that authorization.

### Frozen gate and reporting

Evaluate all 11 subsets for each of the 24 reserved capacity seeds: **264 cells total**. All 11 subsets and all 24 seeds will be evaluated; no reduction is planned. This is a pre-outcome scope correction from 1,368 to 264 cells because the intended universe is the four core workloads, not all six SeBS templates. The 24 seeds are independent capacity realizations; within each realization the same 10-node capacity vector is reused across all 11 subsets, so those cells are paired and are not independent capacity draws. **Actual evaluated so far: 0/264.** Do not reduce the count after partial results.

The final recurrence gate is frozen: **a conflict counts as evidence only if it appears in at least 3 of the 24 independent capacity draws** (a draw counts once if any of its 11 subsets conflicts). A conflict appearing in fewer than 3 draws is reported as an outlier realization and does not authorize the headroom study. Zero conflicts across all draws, or conflicts confined to fewer than 3 draws, closes the direction permanently. No third scale, parameter change, or subset adjustment is permitted. Conflicts in at least 3 draws authorize a sequential-versus-joint headroom study only; they do not authorize training or imply that a learned model would help. No performance comparison is part of this registration. The gate is applied only after all cells are evaluated exactly; any unresolved cell is reported as an implementation failure, not silently counted as zero conflict. **Gate passes authorize the sequential-versus-joint headroom study; they do not establish that the conflict is coordination-relevant. The communication-intensity × packing-pressure cross-tab classifies the conflicts and is reported alongside the gate outcome.**

For computation, each app's full set of individually optimal allocations is represented exactly by the integer node-allocation constraints plus an equality fixing its structural score to the independently solved optimum. The joint test intersects these exact optimal sets in one feasibility problem; it does not enumerate every tied layout, which can be a large set. This representation preserves the registered conflict definition without selecting one arbitrary optimum.

For a secondary capacity-pressure analysis, report the conflict rate by quartile of the 24 draws' total node capacity. Compute Q1/Q2/Q3 by NumPy's linear quantile method on the 24 totals before solving any placement cell; use bands `total ≤ Q1`, `Q1 < total ≤ Q2`, `Q2 < total ≤ Q3`, and `total > Q3`. Frozen boundaries are **Q1=133.75, Q2=149.5, Q3=164.0** capacity units; band draw counts are **6, 6, 7, and 5**, respectively. If the gate passes and more than half of conflict-positive draws fall in the lowest-capacity band, state explicitly that the gate pass is driven by tight-capacity draws and does not establish coordination value at realistic capacity. This classification does not change the gate; it classifies the gate outcome.

Before opening conflict results, calculate and freeze two descriptive classifications from the fixed inputs: (1) communication intensity per subset = total measured edge MB divided by edge count; its median cutpoint is **1.2435528333 MB/edge**, with “communication-heavy” defined as at or above this value; (2) packing pressure per cell = fixed replica demand divided by total node capacity; its median cutpoint is **0.1072627037**, with high/low pressure split at this value. Report conflicts by independent draw (denominator 24), by subset, and in the communication-intensity × packing-pressure cross-tab. State whether conflicts recur in the same subsets or spread across subsets within draws. These descriptions do not alter the recurrence gate.

Report, by subset and seed: capacity-feasible status, each application's individual optimum score, the set of tied optimal logical-node allocations, whether those optima jointly fit, and conflict/unresolved status. Summarize conflict frequency by independent capacity draw and by application subset; repeated subsets under one capacity vector are not independent replicates. Do not report P99 or cross-host MB as measured outcomes.

## Results (11 Dec 2026)

All 264 registered cells completed with the frozen runner and inputs. **Every cell was compatible:** 264 compatible, 0 conflicts, 0 capacity-infeasible, and 0 unresolved. Thus none of the 24 independent capacity draws was conflict-positive (0/24); no subset conflict recurred because no subset conflicted.

### Conflict counts by independent draw

`Conflict subsets` is empty for every draw; the independent-draw denominator is 24.

| Capacity seed | Total capacity | Band | Conflicting subsets |
|---:|---:|:---:|:---|
| 9201 | 151 | Q3 | none |
| 9202 | 134 | Q2 | none |
| 9203 | 175 | Q4 | none |
| 9204 | 153 | Q3 | none |
| 9205 | 161 | Q3 | none |
| 9206 | 150 | Q3 | none |
| 9207 | 149 | Q2 | none |
| 9208 | 173 | Q4 | none |
| 9209 | 137 | Q2 | none |
| 9210 | 127 | Q1 | none |
| 9211 | 168 | Q4 | none |
| 9212 | 164 | Q3 | none |
| 9213 | 156 | Q3 | none |
| 9214 | 130 | Q1 | none |
| 9215 | 127 | Q1 | none |
| 9216 | 148 | Q2 | none |
| 9217 | 174 | Q4 | none |
| 9218 | 134 | Q2 | none |
| 9219 | 144 | Q2 | none |
| 9220 | 122 | Q1 | none |
| 9221 | 164 | Q3 | none |
| 9222 | 170 | Q4 | none |
| 9223 | 119 | Q1 | none |
| 9224 | 133 | Q1 | none |

Each of the 11 app subsets had 0 conflict-positive draws out of 24: Video+MapReduce, Video+ExCamera, Video+ML, MapReduce+ExCamera, MapReduce+ML, ExCamera+ML, Video+MapReduce+ExCamera, Video+MapReduce+ML, Video+ExCamera+ML, MapReduce+ExCamera+ML, and all four apps.

### Capacity-band classification

| Band | Total-capacity range | Draws | Conflict-positive draws | Conflict cells |
|:---:|:---|---:|---:|---:|
| Q1 | ≤133.75 | 6 | 0/6 | 0 |
| Q2 | (133.75, 149.5] | 6 | 0/6 | 0 |
| Q3 | (149.5, 164] | 7 | 0/7 | 0 |
| Q4 | >164 | 5 | 0/5 | 0 |

There were no conflict-positive draws in any quartile, including Q1. The lowest-quartile concentration condition is therefore not applicable; the result is not a gate pass driven by tight-capacity draws.

### Communication × packing-pressure classification

| Communication intensity | Packing pressure | Cells | Conflict cells | Draws with a conflict |
|:---|:---|---:|---:|---:|
| light | low | 60 | 0 | 0/24 |
| light | high | 60 | 0 | 0/24 |
| heavy | low | 72 | 0 | 0/24 |
| heavy | high | 72 | 0 | 0/24 |

No conflict appeared in communication-heavy subsets or in either packing-pressure group. The finding is not concentrated in a subset or a capacity band: every independently optimal set could be jointly realized in all tested cells.

### Registered decision

**Gate: FAIL (0/24; threshold 3/24). Close the multi-workflow coordination direction permanently under this registered SeBS-scale setting.** No sequential-versus-joint headroom study, rescale, altered subset, or training is authorized or started. This is a static capacity-packing result; it makes no claim about end-to-end P99 or realized cross-host traffic. The exact per-draw and per-subset scores and compatibility records are in the ignored local output `results/host-network/sebs-scale-host-preference/run-v1/`; the runner and optimizer are `output/data-analysis/run_sebs_host_preference_batch.py` and `output/data-analysis/sebs_host_preference_optimizer.py`.

## Limitations

- This study tests a fixed two-replica CAP-U placement abstraction over the four core repository SeBS-Flow DAG templates and their 11 multi-app subsets. It does not cover Trip Booking, 1000Genome, every possible workflow composition, or other replica-count policies.
- The objective uses equal selection probability over replica pairs to define structural locality potential. It does not model F7 routing, queueing, request moves, re-layout, or the actual fraction of state transferred across hosts.
- HOST-1 has homogeneous inter-host rates. Any detected conflict is a capacity-packing conflict, not a topological preference conflict.
- The negative result applies to this fixed two-replica CAP-U abstraction and the sampled 24 capacity vectors. It says that no multi-workflow capacity-packing conflict was found in the 264 registered cells; it does not measure realized cross-host MB or workflow P99.
