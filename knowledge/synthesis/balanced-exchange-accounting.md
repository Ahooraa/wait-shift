---
title: "Queue forecast accounting and matched placement comparison"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Queue forecast accounting and matched placement comparison

## Evidence base

This exploratory follow-up to [[observed-exchange-scorer]] uses four previously inspected training states, one per workload. The revised scorer in `dfps/balanced_exchange_scorer.py` subtracts known in-flight tasks from the aggregate function forecast, beginning with the earliest forecast bins, and adds each task at its currently assigned node. The debit is capped at the forecast quantity. It models busy replicas as occupied servers instead of queued tasks and applies nominal startup delays over the full horizon.

The aggregate forecast has no task identities. The debit is an accounting approximation and can subtract future work that is genuinely separate from already-sent work. The snapshot does not contain all unfinished upstream tasks, and assigned destinations can change. Replica release times, routing, and future arrivals remain approximate.

Four native F7 runs were instrumented for first queue entries, repeat entries, starts, completions, and completed service time. All reproduced the saved event, arrival, service-draw and cohort hashes, P99, moves, starts and end queues. The diagnostic uses future observations only to evaluate predictions. The saved alternatives use the same arrival and draw hashes and change one callback before F7 continues.

| Workload / seed | Actual / predicted queue at 60 s | Start WAPE, node/function | F7 P99 | Selected P99 | P99 change |
|---|---:|---:|---:|---:|---:|
| MapReduce 12123 | 1 / 0 | 35.66% | 1.356 s | 1.356 s | 0.00% |
| Video 12114 | 50 / 471 | 22.91% | 47.585 s | 47.607 s | +0.05% |
| ML 12131 | 5,222 / 5,103 | 0.55% | 46.643 s | 46.643 s | 0.00% |
| ExCamera 12108 | 11 / 114 | 29.41% | 96.806 s | 96.806 s | 0.00% |

The prior scorer selected the same layouts on three workloads and a 2.10% better ExCamera layout on this particular state. The revised scorer selects F7 on ExCamera and MapReduce and ML, and a slightly worse Video layout. Removing the in-flight debit while retaining the other accounting changes selected the same layouts. There is no demonstrated gain from the correction.

The in-flight counts were 0, 0, 2 and 1 respectively. Actual new queue entries over 60 seconds were 19,775, 949, 24,180 and 595; predictions were 13,820, 1,296, 23,934 and 640. The forecast assumes steady DAG throughput. For example, the MapReduce window had 1,973 workflow arrivals against 1,382 expected from the past-rate estimate, while Video had 204 against 324. The difference between current in-flight counts and these errors makes overlap an insufficient explanation. Repeat queue entries and removals also occurred, and future routing and busy-service residuals are approximated.

The complete comparisons, per-function flows, and per-node errors are in `output/data-analysis/balanced-exchange/`. This is a one-decision replay comparison with F7 supplying the count vector. It does not evaluate a continuously deployed policy or establish generality. No transformer was trained.

## What stays open

Separating future workflow arrivals from already-active DAG progress would require decision-time active-workflow state and a forecast of when each unfinished stage becomes ready. Evaluate that signal on disjoint states before tuning the scorer or training a model.
