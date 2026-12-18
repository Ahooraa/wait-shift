---
title: "Paired-location replica-conversion replay results"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: review
author: llm
---

# Paired-location replica-conversion replay results

## Evidence base

This reports the frozen, training-only protocol in [[f7-paired-location-replay]]. Four fresh metadata-reserved traces per workload were used for ExCamera and MapReduce. Each eligible trace compared F7's captured layout with conversion A, conversion B, and both conversions together. The simulator used HOST-1, CAP-W2 rounded, 10 logical nodes, nominal load 0.5 uncapped, and F7's router, mover, sizing and scheduled re-layouts.

The post-run source-freeze verification passed. Seven traces had an eligible pair and completed all four branches (28 full branches total); every branch completed the full request cohort. Native replay matched the captured F7 outcome. The eighth trace, ExCamera seed 2373, had no eligible pair after the registered full-trace scan and was retained as a no-pair observation. No seed was substituted and no evaluation trace was opened.

## Full-run P99

Values are absolute arrival-to-completion P99 in seconds. A and B identify the two locations selected by the frozen decision-time rule; donor and recipient are shown as function names.

| Workload, seed | A conversion | B conversion | Keep | A only | B only | A+B |
|---|---|---|---:|---:|---:|---:|
| ExCamera, 2372 | encode→rebase @ node 6 | encode→rebase @ node 3 | 82.590 | 82.516 | 82.590 | 82.516 |
| ExCamera, 2373 | no eligible pair | — | — | — | — | — |
| ExCamera, 2374 | encode→rebase @ node 3 | encode→rebase @ node 1 | 91.948 | 96.634 | 92.359 | 93.488 |
| ExCamera, 2375 | encode→rebase @ node 2 | encode→rebase @ node 3 | 85.973 | 85.973 | 85.021 | 85.021 |
| MapReduce, 2376 | split→shuffle @ node 7 | split→shuffle @ node 1 | 1.472 | 1.450 | 1.446 | 1.446 |
| MapReduce, 2377 | map→shuffle @ node 2 | map→shuffle @ node 8 | 3.690 | 3.690 | 3.690 | 3.690 |
| MapReduce, 2378 | split→shuffle @ node 5 | split→shuffle @ node 8 | 1.804 | 1.804 | 1.785 | 1.804 |
| MapReduce, 2379 | map→shuffle @ node 1 | split→shuffle @ node 8 | 14.177 | 14.136 | 14.177 | 14.177 |

## Registered thresholds

- **ExCamera:** a paired conversion improved P99 by at least 1% on 1 of 3 pairable traces; the median paired change was −0.09%. Seed 2374 regressed by 1.68% under A+B. The 2-of-4 and median −1% repeatability rule was not met.
- **MapReduce:** A+B improved P99 by at least 1% on 1 of 4 traces; the median paired change was 0%. The repeatability rule was not met.
- **A+B interaction:** A+B did not beat the better single conversion by at least 1% on any trace in either workload. The joint layout added no repeatable value beyond the better single action.

Thus the earlier large MapReduce example did not repeat. The fresh seed 2376 selected the same logical-node pair (7 and 1), but A+B reduced P99 by 1.79%, with no improvement over conversion B alone. Another seed's single-conversion win disappeared when both conversions were applied. This points to trace- and timing-specific effects rather than a stable paired-location signal.

## Cross-host traffic and other outcomes

Cross-host MB per completed workflow stayed a diagnostic, not an objective. Keep→A+B was 4.901→4.997, 6.480→7.303, and 4.945→4.966 MB for the three pairable ExCamera traces. For MapReduce it was 0.00785→0.00781, 0.01067→0.01072, 0.01271→0.01274, and 0.01567→0.01566 MB. The small traffic changes do not reveal a consistent joint P99-and-locality gain. Per-branch mean/P50 makespan, move count, same-host MB, total state MB and completion counts are in the [derived per-branch table](../../output/data-analysis/f7-paired-location-replay.csv).

The P99-only threshold also avoids treating a faster individual task as a workflow win: all values come from the full request cohort after F7 resumed normal operation, including later moves and re-layouts. The branches shared the captured pre-action state and task-duration draws; each complete branch passed the runner's state/cohort validation.

## Decision

Stop this paired-location direction before transformer training. Eligible opportunities occurred in 3/4 ExCamera traces and 4/4 MapReduce traces, but paired conversions did not produce repeatable P99 improvements and never beat the best single conversion materially. The result does not support training a Graph–Set scorer for this action. Any next study should first identify a distinct, observable condition that separates the single-trace wins from neutral or harmful conversions, then preregister a new development screen before collecting more outcomes.

## What stays open

This small development study does not establish that all replica conversion is ineffective. It tests one frozen selection rule, one intervention time per trace, and the specified application/load configuration. It does show that the historical large gain is not a robust estimate for this paired-location rule.
