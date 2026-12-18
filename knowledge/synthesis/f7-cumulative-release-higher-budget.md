---
title: "F7 cumulative release higher-budget development study"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 cumulative release higher-budget development study

## Evidence base

The first cumulative-release study passed the registered capacity and P99 gates on three ML and three MapReduce development traces. A descriptive inspection of its existing logs, before reserving these traces, found all 18 prior traces reached the 12-hold maximum; the callbacks selected the maximum four releases when eligible. This suggests the fixed budget could limit further capacity savings. This study tests a **single doubled budget**, without changing retention or action ranking. It is not a formal evaluation and excludes held-out seeds 7–10.

## Preregistration

**Registered on 9 Dec 2026 after metadata-only reservation and before opening any v2 outcomes.**

### Reserved traces

Three matched ML/MapReduce source-trace pairs are reserved: seeds 5003, 5005 and 5006. The scanner read 19,085 result/metadata files and 63 reservation manifests across repository and local testbed results; it used only seed/window identifiers and excluded known seeds, reserved windows, source windows within 60 minutes on the same Azure row, and held-out seeds 7–10. No performance fields or outcome values were used. The reservation manifest is `results/host-network/f7-cumulative-release-v2/trace-reservation.json`.

| Seed | Azure row | Offset (min) | Peak-to-mean |
|---:|---:|---:|---:|
| 5003 | 73 | 1,568 | 1.854 |
| 5005 | 173 | 8,184 | 1.702 |
| 5006 | 107 | 1,033 | 2.375 |

### Fixed comparison

Run all 18 cells: two workloads × three seeds × three arms. Arms are native F7, the already registered release policy (budget 12, at most four new releases per callback), and the **higher-budget policy** (budget 24 concurrent holds, at most eight new releases per callback). Both release policies retain the same 180-second term, same queue and past-rate safety exits, minimum-count reserve, ranking and tie-break, F7 controller components, scenario, and timing. A release must remain feasible. Use identical input scenario, initial layout and keyed task-duration draws across the three arms. No other parameter is changed.

The settings are HOST-1, CAP-W2, 10 logical nodes, Azure arrivals, nominal ρ=0.5, 300 tasks/s peak cap, 60-second warm-up and 900-second measured window. Confirm each generated scenario's source row and offset against the reservation manifest before simulation. Every arm must complete the same measured request IDs, with no unfinished measured workflows and all simulator invariants satisfied. Invalid cells are reported without replacement.

### Outcomes and frozen decision rule

Primary metric is provisioned weighted capacity-seconds per completed measured workflow. A release-policy trace passes only when it saves at least **5%** relative to matched F7 and its P99 is **≤1.05× F7 P99**. Each workload passes only if at least **two of three independent traces** meet both conditions. Apply the same gate to budget 12 and budget 24; report both against F7 and the direct 24-versus-12 difference. The higher budget is supported as an improvement over budget 12 only if it yields additional mean capacity savings of at least **1 percentage point** across the three traces, does not have a worse per-trace P99 guard failure than budget 12, and still passes the workload joint gate on at least two traces. If the 24 policy saves more capacity but fails the P99 gate, report that trade-off rather than calling it a win.

Report per trace and workload: absolute and per-completion capacity-seconds, savings versus F7 and versus budget 12, mean/P50/P99 in seconds and percent change, completion IDs/counts, same-host/cross-host MB per completion, moves, cold starts, attempted/realized releases, peak concurrent holds, expiries, pressure exits and decision overhead. No tuning after outcomes; no model training. Stop a cell at two hours and report it incomplete. Stop for event/request/capacity parity or invariant failures.

### Frozen files and run order

Before launch, save SHA-256 hashes of the reservation, policy implementation, scenario/network profiles and runner. Run one fresh matched seed across all three arms as an implementation check; if it passes trace identity, capacity invariants and all arms complete, run the remaining registered cells without changing the rule. The pilot counts toward the three registered seeds.

## Results

All 18 matched F7, budget-12 and budget-24 arm runs completed on the three reserved seed pairs. The six cells had matching arrival/completion counts and request-ID hashes across arms, no unfinished measured workflows, and passed capacity/layout invariants.

| Workload | Seed | Budget-12 saving vs F7 | Budget-24 saving vs F7 | Extra saving from 24 (percentage points) | Budget-24 P99 change vs F7 | Budget-24 joint gate |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| ML | 5003 | 7.08% | 9.24% | 2.16 | +1.29% | pass |
| ML | 5005 | 4.99% | 6.64% | 1.65 | +0.02% | pass |
| ML | 5006 | 6.03% | 9.03% | 3.00 | +0.03% | pass |
| MapReduce | 5003 | 6.56% | 11.11% | 4.55 | +6.87% | fail P99 guard |
| MapReduce | 5005 | 4.85% | 8.35% | 3.50 | +2.09% | pass |
| MapReduce | 5006 | 6.09% | 11.22% | 5.13 | +1.22% | pass |

The higher budget increased capacity savings on every trace. It adds an average 2.27 percentage points on ML, with all three P99 changes inside the guard. On MapReduce it adds 4.39 points on average, but the 5003 P99 increase is 6.87%, outside the 5% guard; the other two MapReduce traces pass. Therefore the higher budget satisfies the full registered higher-budget rule on **ML**, but not on **MapReduce** because it introduces a guard failure that did not occur at budget 12. This is a real capacity/latency trade-off, not evidence that the larger budget is safe for MapReduce.

Budget 24 also increases cold starts and, on some MapReduce traces, request moves. The complete per-arm mean/P50/P99, capacity-seconds per completion, traffic, move/cold-start counts, release totals and hashes are in `results/host-network/f7-cumulative-release-v2/readings.csv` and the six cell JSON files.

### Decision

**Advance budget 24 only for an ML-specific fresh development replication; do not adopt it for MapReduce.** For MapReduce, retain budget 12 as the current tested rule and stop before training. Do not select or tune a budget between 12 and 24 from these consumed v2 outcomes. Such a value would need a new preregistration and fresh traces.

## What stays open

Whether a higher release budget gives material additional capacity savings while retaining the P99 guard is the question under test. Results apply only to these development traces and workloads.
