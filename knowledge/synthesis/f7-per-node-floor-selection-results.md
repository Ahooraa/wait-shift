---
title: "F7 per-node count-floor selection results"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 per-node count-floor selection results

## Evidence base and scope

This reports the frozen development study in [[f7-per-node-floor-selection]], using the metadata-reserved v2 windows and its preregistered 5% capacity-saving threshold, 1.05× F7 arrival-to-completion P99 guard, six independent traces per workload, and same-state selection-gap rule. The test changes temporary replica retention/count floors under F7; it is a sizing/lifecycle result, not evidence that a learned placement mechanism improves placement.

All 72 registered full-run cells completed with matched arrivals, initial layouts, service draws, request cohorts, and no unfinished measured workflows. The observer-only capture stage passed exact native-F7 event-hash parity on 24/24 workload/seed cells and sampled three decision strata per cell (72 states). The replay dispatcher completed 493/493 branches with no failures; all 493 branch validations passed. An initial set of native-arm files had no observer samples; those empty aliases were discarded, and the proper observer-only captures were rerun and checked against the native event hashes. Only the verified captures and their matched branches enter this analysis.

The jobs ran on the hub with four workers. The other laptops were not used because they were not reachable during this dispatch. No transformer was trained, and no held-out evaluation trace was opened. The frozen implementation/input manifest has SHA-256 `d46033ed46e792659623b7132318e652929907d0799006274572c22da6436815`; analysis artifacts were generated separately from the saved outcomes.

## Full-run results

The joint gate is at least 5% lower CAP-W2 capacity-seconds per completed workflow while P99 remains at or below 1.05× matched native F7. Savings and P99 are summarized separately by workload; the median savings is across six trace-level paired outcomes.

| Workload | Joint passes, global / structural | Median capacity saving, global / structural | Median absolute P99 in seconds, F7 / global / structural | Structural P99 ratio range vs F7 | Structural advantage ≥1 pp over global, with both inside guard | Structural selection-gap traces |
|---|---:|---:|---:|---:|---:|---:|
| ML | 6/6 / 6/6 | 6.99% / 6.55% | 0.7731 / 0.7761 / 0.7740 | 0.998–1.010 | 0/6 | 0/6 |
| MapReduce | 6/6 / 4/6 | 6.47% / 6.56% | 1.2317 / 1.2327 / 1.2844 | 0.996–1.154 | 0/6 | 0/6 |
| Video | 0/6 / 1/6 | 4.49% / 3.91% | 28.4285 / 29.5738 / 33.1528 | 0.961–1.290 | 0/6 | 0/6 |
| ExCamera | 3/6 / 0/6 | 4.86% / 4.35% | 90.9147 / 91.0032 / 95.3618 | 0.988–1.079 | 0/6 | 0/6 |

The structural policy meets its registered 4-of-6 recurrence criterion on ML and MapReduce, but not on Video or ExCamera. It therefore fails the broad criterion of passing in at least three workloads. The structural ranking also never beats the global ranking by the registered one-percentage-point margin on a trace where both meet the P99 guard. The same-state bank found no qualifying selection gap in any workload: 18 sampled states per workload, with 3–7 distinct bundles per state after deduplication. The bank is bounded and does not establish a global optimum.

## Operational trade-offs

Median counts and cross-host traffic per completed workflow show the cost of the temporary releases. These are descriptive medians across the six paired traces.

| Workload | Cold starts, F7 / global / structural | Moves, F7 / global / structural | Cross-host MB per completion, F7 / global / structural |
|---|---:|---:|---:|
| ML | 0.5 / 55 / 54.5 | 15 / 18.5 / 19.5 | 0.2663 / 0.3245 / 0.2893 |
| MapReduce | 11 / 58.5 / 61.5 | 80 / 81.5 / 112 | 0.0036 / 0.0052 / 0.0076 |
| Video | 0.5 / 45.5 / 48.5 | 65.5 / 78 / 91.5 | 3.5942 / 3.9496 / 4.3156 |
| ExCamera | 2 / 65 / 56.5 | 218 / 324.5 / 327 | 6.1456 / 7.5056 / 7.4479 |

The capacity savings came with substantially more cold starts. Cross-host MB per completion and move counts also increased in most comparisons, especially for structural MapReduce, Video, and ExCamera. These are real trade-offs to report, not improvements in transfer locality. The instrumented callback CPU time includes the observer snapshot and candidate work; it is not selector-only inference latency and should not be presented as production decision overhead.

## Decision

**Do not train the transformers on this action family.** There is repeatable capacity-saving headroom versus F7 on ML and MapReduce, but the structural ranking does not beat the simpler global ranking by the registered margin and the replay bank reveals no selection gap for a model to close. The evidence supports, at most, a scoped development finding about temporary count-floor relaxation on ML and MapReduce. It does not support a broad cross-workload claim or a Graph–Set placement contribution.

The simpler global release rule is the stronger comparator in these data: it passes the joint gate on all six ML and MapReduce traces, while structural passes six ML and four MapReduce traces. Any decision to adopt the release policy would need to weigh its extra cold starts and cross-host traffic against capacity efficiency; that operational trade-off is separate from the question of whether transformers add value.

Detailed trace-level outcomes and state-level comparisons are in [`full_runs.csv`](../../output/data-analysis/f7-per-node-floor/full_runs.csv), [`selection_gaps.csv`](../../output/data-analysis/f7-per-node-floor/selection_gaps.csv), and [`summary.json`](../../output/data-analysis/f7-per-node-floor/summary.json). The summarizer is [`f7_per_node_floor_results.py`](../../output/data-analysis/f7_per_node_floor_results.py).

## What stays open

The tests cover six development source windows per workload under the registered nominal load and capacity model. They do not establish held-out performance, other loads, live-testbed cost, or whether the global release rule is appropriate for the dissertation's placement objective. The results do not authorize a transformer study or a change to F7's placement mechanism.

A saved-data, outcome-informed upper-bound audit of the sampled same-state candidate bank is in [[f7-per-node-floor-oracle-audit]].
