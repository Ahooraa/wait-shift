---
title: "F7 burst adaptation and release churn: saved-data audit"
type: synthesis
created: 2026-12-10
updated: 2026-12-10
status: review
author: llm
---

# F7 burst adaptation and release churn: saved-data audit

## Evidence base

This is a retrospective audit of already consumed records for the proposed burst-adaptation and churn-prediction study. It is not a preregistration and it opens no new outcomes. Relevant records are described in [[capacity-headroom-diagnostic]], [[f7-cumulative-release-policy]], [[f7-cumulative-release-replication]], [[f7-cumulative-release-higher-budget]], and [[f7-per-node-floor-selection-results]].

## Headline

The saved results establish a real trade-off: cumulative release policies reduce modeled provisioned capacity by roughly 5–7% in the ML and MapReduce development comparisons, while producing many more cold starts (about 52–58 per run in the fresh budget-12 replication, versus 0–6 under F7). They do **not** establish that the extra cold starts are caused by bursts exhausting substitute capacity. Release decisions and aggregate cold-start totals are recorded, but there is no event-level lifecycle lineage or continuous substitute-capacity history to connect them. The burst-driven re-add hypothesis is therefore plausible, not demonstrated.

## Stage 0A — burst-regime characterization

The available data cover only parts of the requested characterization.

| Workload / data source | Saved temporal coverage | What can be concluded | Missing for the registered measure |
| --- | --- | --- | --- |
| ML — `capacity-headroom-v1`, seeds 1600–1603 | Four paired runs; 60-second interval summaries. F7 recorded 3–8 capacity-pressure intervals out of 14 per seed. | Runnable work sometimes had no idle replica at the interval observation; the frequency varied by seed. | Continuous episode onset/duration, timestamped replica recovery, and a matched release event. This study did not use the cumulative-release policy. |
| MapReduce — `capacity-headroom-v1`, seeds 1600–1603 | Four paired runs; 60-second interval summaries. F7 recorded 13–14 capacity-pressure intervals out of 14 per seed. | Capacity pressure was common in these measured intervals. | Continuous queue-growth rate and duration, timestamped replica recovery, and a matched release event. These observations cannot attribute release-policy cold starts. |
| Video and ExCamera — `capacity-headroom-v1` | No cells in this study. | No burst-regime statistic is available from this source. | All four requested temporal measures. |
| ML, MapReduce, Video, ExCamera — cumulative-release and per-node-release studies | Run-level cold-start totals and outcomes; callback records at scheduled re-layouts. The cumulative-release callback records contain time, selected/realized `(node,function)` pairs, active holds, exits, and target-change status. Per-node-floor captures have 16 callback records but only three full state snapshots per run. | Releases occurred repeatedly, and release arms have substantially higher aggregate cold-start counts than F7 in some workloads. Sparse snapshots can show selected decision states. | Continuous queue and replica-state histories; re-add readiness times; burst durations; per-regime capacity-seconds. |

The requested four-workload table and burst-regime figure cannot be produced without inventing time-series values. In particular, three sampled snapshots per run are not a basis for estimating episode frequency, duration, or time-to-re-layout distributions. The two-workload capacity-headroom intervals are useful context but are not release-policy trajectories.

**Stage 0A decision: INSUFFICIENT FIELDS — FIX MEASUREMENT.** We cannot classify whether bursts exhaust substitutes or whether the re-adds are planner churn from the saved records.

## Stage 0B — release-label audit

For the fresh cumulative-release replication, each release selection can be identified at callback granularity by its cell, arm, callback time/index, node, and function. It does not have a stable instance-level release identifier. The saved callback record says whether a target change was applied and which `(node,function)` pairs were realized, but does not record subsequent per-instance `create`, `cold-start`, `warm-ready`, or `remove` events. The run summary contains only the aggregate cold-start count. Nor is there a matched keep branch for each individual release decision.

Consequently, a later cold start cannot be reliably linked to a particular release. The saved data also cannot tell whether, during the relevant interval, another host had spare capacity for that function. Assigning `burst-driven`, `planner-churn`, or even a reliable per-release `churn: yes/no` label would be fabrication. **The labelable fraction for causal release outcomes is 0%; the remaining events are unverified, not negative examples.**

| Required label field | Saved? | Audit result |
| --- | --- | --- |
| Release decision time and selected node/function | Yes | Callback-level records exist. A derived decision key is possible, but it is not an instance lifecycle ID. |
| Whether that release was actually applied | Yes | `realized` pairs are recorded. |
| Same-function/same-node re-provision within the defined horizon | No | Only whole-run cold-start totals are saved. |
| Cold-start start and warm-ready timestamps, node, function, and lifecycle cause | No | No linked lifecycle event stream. |
| Queue growth and runnable status after release | No, not continuously | Some unrelated interval summaries and three sampled snapshots per run exist; neither covers every release interval. |
| Substitute capacity on other hosts over the interval | No, not continuously | No event-aligned per-host capacity history. |
| Matched keep reference for the individual release | No | Full-run F7 controls do not isolate each release decision. |

**Stage 0B decision: NOT LABELABLE — FIX MEASUREMENT.** Stage 1 is not reached. No classifier, transformer, simple churn rule, or ceiling estimate is justified from these labels.

## Minimum measurement needed for a future registered capture

If this question is resumed, first register a new capture before opening outcomes. At minimum, record:

1. A stable release ID tied to trace, callback, logical node, function, and the affected instance or target-count transition.
2. Timestamped lifecycle events for release/removal, target restoration, create start, cold-start completion/warm-ready, and destruction, each with node/function and cause.
3. Event-aligned queue and replica state by function and host: runnable queue, busy/idle/cold replicas, incoming work, and spare weighted capacity that could host the function. Preserve enough events to derive episode starts, durations, and capacity integrals without interpolation from sparse samples.
4. Decision-time history windows with explicit end timestamps, so no post-decision data can enter prediction features.
5. A matched keep-versus-release reference from the same captured state, with identical arrivals and keyed service draws, if the claim is that the release caused a later re-add or workflow cost.

Continue each branch through the ordinary mover and scheduled re-layouts. Keep event outcomes separate from decision-time features and report trace-level replication; releases within a trace are correlated observations, not independent samples.

## Protocol issues to resolve before any later stage

The supplied prompt says Stages 0 and 1 use saved data only with “no training,” while Stage 1 also requests fitting and held-out evaluation of graph/set models. Those requirements conflict. If the measurement gate later passes, revise the registration to state exactly whether saved training-seed fitting is allowed and how held-out seeds are reserved. Do not silently interpret the conflict.

The prompt also frames aggregate cold-start increases as burst-adaptation cost. The present evidence supports the increase as a policy-associated outcome, but not its cause. Keep burst-driven re-add as a hypothesis until event lineage and substitute-capacity evidence are collected.

## Overall decision

**Stop at measurement repair.** Do not run Stages 1–4, train, tune, or open fresh/held-out traces on this evidence. No fresh simulator outcomes were opened and no training or tuning was performed for this audit. Held-out seeds 7–10 remain untouched.

The strongest supported statement is narrower: F7's 60-second scheduled adaptation can coincide with substantial capacity pressure in saved MapReduce intervals, and the cumulative-release policy trades lower modeled provisioned capacity for many more cold starts. Whether a burst-aware release rule can predict and reduce those cold starts while retaining the savings remains unknown.
