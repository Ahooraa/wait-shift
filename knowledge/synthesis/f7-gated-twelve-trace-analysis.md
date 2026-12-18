---
title: "Where the gated policy affects MapReduce P99"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: review
author: llm
---

# Where the gated policy affects MapReduce P99

## Evidence base

Descriptive analysis of the 12 matched training traces 2100–2111 in [[f7-node-join-bottleneck-gate-results]], supplemented with distinct fresh replication traces 2200–2204 and 2206–2212 in [[f7-conversion-replication-replays]] and their outcome-selected sequence replays in [[f7-accepted-conversion-replays]]. The two sets must not be conflated. The original 12 matched arrivals, initial layouts and keyed service draws and completed all workflows. Function queue percentiles aggregate tasks and do not identify workflow-critical tasks; P99 values from different populations cannot be added.

## Original 12 traces

The table gives arrival-to-completion workflow P99, function-2 shuffle task queue-to-start P99, and total moves. Queue-to-start can include time spent in pre-start moves. Reductions are relative to F7; conversion counts describe the entire gated trajectory.

| Seed | Workflow P99 F7 → gate (s) | Reduction | Shuffle queue P99 F7 → gate (s) | Moves F7 → gate | Conversions |
|---:|---:|---:|---:|---:|---:|
| 2100 | 2.115 → 1.500 | 29.07% | 1.087 → 0.387 | 785 → 446 | 5 |
| 2101 | 1.681 → 1.664 | 1.02% | 0.619 → 0.591 | 767 → 752 | 4 |
| 2102 | 2.076 → 1.525 | 26.54% | 1.067 → 0.469 | 586 → 307 | 13 |
| 2103 | 2.241 → 2.089 | 6.77% | 1.118 → 0.918 | 744 → 490 | 13 |
| 2104 | 9.599 → 8.638 | 10.01% | 2.797 → 1.262 | 2155 → 1132 | 12 |
| 2105 | 1.595 → 1.595 | 0.02% | 0.472 → 0.454 | 276 → 246 | 6 |
| 2106 | 14.283 → 14.283 | 0.00% | 0.827 → 0.814 | 504 → 497 | 2 |
| 2107 | 1.744 → 1.317 | 24.50% | 0.749 → 0.297 | 656 → 497 | 2 |
| 2108 | 2.412 → 1.980 | 17.88% | 0.902 → 0.379 | 694 → 354 | 10 |
| 2109 | 1.592 → 1.549 | 2.73% | 0.575 → 0.501 | 621 → 573 | 13 |
| 2110 | 1.365 → 1.363 | 0.14% | 0.331 → 0.330 | 236 → 245 | 2 |
| 2111 | 2.076 → 1.939 | 6.58% | 1.032 → 0.806 | 1168 → 906 | 18 |

Saved aggregate function queues show substantial shuffle-tail reductions in large-win traces; they do not prove that shuffle tasks lie on those workflows' critical paths. Large gains do not require many conversions: seed 2107 had two. Many conversions do not guarantee large gains: 2109 had 13 and gained 2.73%. Seed 2106's split queue P99 was 8.711 s in both arms, versus shuffle 0.827 → 0.814 s; this is consistent with the join-focused rule leaving another major queue unchanged, but is not a request-level decomposition. Donor-stage effects are plausible: on 2104, reduce queue P99 increased 0.543 → 1.141 s while shuffle fell. These are aggregate associations, not proof the same donor workflows lost or that donor pressure caused the residual P99.

The [per-trace data](../../output/data-analysis/f7-gated-twelve-trace-analysis.csv) includes all four function queue P99s, conversion counts and first conversion times. Original per-request arrival times, per-node critical queues, and matched post-conversion donor histories are not present in the saved summary files. Therefore the original 12 cannot establish which tail arrivals overlapped bursts or conversions, which nodes carried critical waits, or whether re-layout offset a specific conversion without further parity-checked instrumentation.

## Timing and repeated actions: independent replication evidence

The later 12-trace replication yielded 5.18% mean paired P99 reduction but improved at least 1% on only 6/12 traces, below its registered 8/12 gate. Shuffle queue-tail and move reductions were associated with workflow-tail reductions; this correlation is not a causal decomposition. On replication seed 2211, all 349 F7 tail workflows finished earlier under the gate, and 315/349 shuffle tasks completed on nodes 1 or 7 under F7. Their shuffle tasks first queued at 198.57–242.87 s; a gated conversion at 197.04 s preceded the interval. These are observed times, not an online predictor or proof one conversion caused the benefit.

Grouped interventions on consumed 2211 give stronger evidence for a sequence: F7 P99 was 2.159 s; allowing early conversions from 60–300 s yielded 1.399 s; node 1 alone 1.773 s and node 7 alone 1.657 s. Those group splits were selected after inspection. On contrasting seed 2202, conversions at 305–306 s preceded a 312 s re-layout, while the slow cohort's shuffle queued from 317.70 s. Workflow P99 rose 2.610 → 2.633 s despite a smaller shuffle queue tail; the timing is suggestive but the original reference lacks the layout snapshots needed to establish causation.

In 99 matched one-conversion replays, 82 had unchanged P99, 10 improved and 7 worsened it. In 98/99, the gate subsequently accepted the same total number of conversions as the native run; two explicitly inspected replacements occurred 0.070 and 0.094 s later. All 99 target replica advantages were absent from the same-node snapshot after the next re-layout. Thus a one-action keep can be compensated quickly; a neutral marginal replay does not rule out value from repeated policy actions. Snapshot disappearance does not by itself prove a harmful re-layout or a retention benefit.

## Decision-time signals and limits

Promising candidate signals are local target queue and incoming or unfinished upstream work; donor queues, upstream work and remaining replicas; recent demand by function and node; time to re-layout; and whether a previous local conversion remains active or is in cooldown. Workflow dependency and host relationships could contextualize these signals. Burst labels based on future arrivals and membership in the final P99 tail are outcomes, not valid online features. Neither a simple scorer's ranking accuracy nor an incremental transformer benefit has been demonstrated here.

The appropriate next step is a preregistered, parity-checked trace capture on disjoint development traces that records per-request node, queue-to-start and workflow completion, plus per-interval observable pressure and re-layout/conversion events. Compare complete trajectories of the frozen gate and F7 and record donor harms. The existing original 12 records alone cannot answer all requested timing and node questions. Keep this analysis descriptive, with no tuning on consumed traces or claim of cross-workflow generality.

## What stays open

Whether a simple past-only signal predicts which interventions improve P99, whether repeated changes outperform one action on fresh traces, whether donor effects negate benefits, and whether any signal generalizes beyond MapReduce remain open.
