---
title: "Exchange scorer with observed in-flight work"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Exchange scorer with observed in-flight work

## Evidence base

A development follow-up to [[placement-availability-check]] on its four previously inspected parity-checked native states. The fixed implementation and scope are frozen in `output/data-analysis/observed-exchange/`. `dfps/observed_exchange_scorer.py` incorporates current assigned in-flight tasks, observed busy and cold replicas, pending additions and remaining deterministic cold-start time into the existing route-proxy fluid forecast. The already-sent work may overlap the rate forecast. Its destination may change. Candidate transition effects and late binding remain approximations. The scorer sees F7's count vector and an independent 12-layout candidate bank, but not F7's proposed layout as a fallback.

| Workload / seed | F7 P99 | Selected P99 | Change | Same layout as F7 | Start WAPE, node/function | Actual / predicted queue |
|---|---:|---:|---:|---|---:|---:|
| MapReduce 12123 | 1.356 s | 1.356 s | 0.00% | yes | 35.66% | 1 / 0 |
| Video 12114 | 47.585 s | 47.607 s | +0.05% | no | 22.91% | 50 / 471 |
| ML 12131 | 46.643 s | 46.643 s | 0.00% | yes | 0.55% | 5,222 / 5,105 |
| ExCamera 12108 | 96.806 s | 94.777 s | −2.10% | no | 29.41% | 11 / 115 |

Forecast comparisons use the native F7 branch and full-start counters. Start WAPE sums absolute errors by node/function, divided by actual starts. The ML aggregate queue difference masks a 363-task node/function absolute error. The previously frozen scorer selected the same four layouts and the ExCamera candidate was already selected by the earlier simple score. There were 0, 0, 2 and 1 already-sent distinct tasks in the respective states, limiting the new signal. Completed request counts, per-completion cross-host MB, moves and all node/function matrices are recorded in `output/data-analysis/observed-exchange/results.json`. The selected branches match F7 arrivals, initial layout, keyed draws and completion cohort. Each intervenes at one decision before continuing under F7. It is not a full-policy test. There is one consumed, previously inspected state per workload. No fresh simulation or transformer training was performed.

## What stays open

These four states show unchanged selections and persistent prediction errors. They cannot establish that the additional observations have no value across workloads. Current in-flight tasks and future-arrival forecasts may overlap, and cold-start availability is approximated over one four-second step. The scorer is implemented for captured snapshots and has not been installed in an always-on live controller. It should not be claimed as an improvement. The next comparison needs time-aware in-flight accounting and separate measurement of forecast demand and queue transitions on disjoint data before transformer training.
