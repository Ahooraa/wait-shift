---
title: "Route-aware exchange scorer and saved-history check"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Route-aware exchange scorer and saved-history check

## Evidence base

Follow-up to [[exchange-score-components]]. `dfps/route_exchange_scorer.py` implements the fixed proxy and `output/data-analysis/route-exchange-scorer/protocol.md` freezes its choices and limitations. The scorer uses prior origin counts, current queues and busy replicas, DAG edges and nominal timings to distribute predicted function demand across feasible nodes. Transfer and queue estimates influence its routes. It redistributes stranded waiters, accounts approximately for alternate capacity, startup and busy donors, and projects fluid queues and starts in 4-second steps for 60 seconds. It ranks candidates by queue area and terminal backlog. This is an approximate routing model, not an implementation of F7's late-binding or mover decisions. It uses no future observations and no F7 proposal layout. F7 provides the count vector for this matched study.

The fixed score was applied to the same 29 previously consumed states and 12 previously replayed candidates as [[exchange-scorer-comparison]]. Native parity and arrival, completed cohort, keyed draws and initial-layout hashes were checked. Each branch changes one scheduled decision followed by F7's continuing controller. This is descriptive development evidence, not prospective validation or an always-on policy test. The complete results include P99 in absolute seconds, completion counts, request moves and cross-host MB per completion in `output/data-analysis/route-exchange-scorer/results.json`.

| Workload | States | Route-score geometric P99 change vs F7 | ≥2% wins / harms | Same layout as F7 | Earlier simple-score change |
|---|---:|---:|---:|---:|---:|
| MapReduce | 8 | +0.10% | 0 / 0 | 5 | +0.26% |
| Video | 8 | +0.22% | 0 / 0 | 1 | +0.07% |
| ML | 5 | −0.11% | 0 / 0 | 4 | −0.23% |
| ExCamera | 8 | +0.17% | 1 / 0 | 0 | −0.20% |

Percentages are geometric means of paired P99 ratios, not pooled P99. Rows are shared between workloads, with 15 distinct source rows in total. The ExCamera win on seed 12108 reduced P99 from 96.806 to 94.777 seconds, a 2.10% gain. The earlier simple score selected that same candidate. Two other ExCamera outcomes worsened P99 by 1.93% and 1.95%, close to the 2% materiality threshold. The new score selected layouts different from F7 in 19 of the 29 states. No ≥2% harms were observed.

## Check against saved histories

The 13 parity-checked trace branches in [[placement-exchange-mechanisms]] cover six selected decisions, one Video, one ML, one ExCamera and three MapReduce, not 13 independent traces. Task logs cover requests arriving in the measurement window. Counts of task starts in the following 60 seconds can omit work from requests outside that cohort. Predicted starts are adjusted approximately for tasks already busy. The end-queue snapshot is at the next callback immediately before scheduled re-layout. A summary WAPE sums function-level absolute errors and observed starts over branches. Candidate branches within one state share arrivals and are dependent.

| Workload | Branches / states | Start-count WAPE | Example actual versus predicted total queue at 60 seconds |
|---|---:|---:|---:|
| MapReduce | 7 / 3 | 23.2% | Seed 12123 F7, 1 vs 0 |
| Video | 2 / 1 | 22.6% | Seed 12114 F7, 50 vs 471 |
| ML | 2 / 1 | 4.0% | Seed 12131 F7, 5,222 vs 5,103. Alternative, 5,219 vs 6,705 |
| ExCamera | 2 / 1 | 23.8% | Seed 12108 F7, 11 vs 114 |

These checks show substantial prediction error and are insufficient to establish forecasting accuracy across workloads. The selected route-score layout has a captured task trace in three of the six states. Other branches verify the proxy on the same captured states, not on its selected choices. The model omits exact future routing, join readiness, mover activity, later arrivals and execution-time draws. It is not possible to determine the contribution of any one omission from these results. The fixed nominal-rate, 60-second fluid assumption is a likely contributor and should be tested separately.

The prior-rate history field folds the first 22 seconds into its oldest bin. This scorer uses the sum across all three bins to estimate the origin distribution and does not treat the bins as equal-sized rates. Three focused tests check feasibility, decision-time input isolation, queue/busy sensitivity, DAG edges and origin sensitivity. Both current scorer test files pass, six tests total. The analysis used no new simulations and no transformer training.

## What stays open

This version demonstrates one saved-state win but no repeatable advantage across the four workloads, and its queue estimates are inaccurate in several captured cases. It does not justify proceeding to transformer training. Improve the measurement before adjusting weights: observe decision-time incoming task destinations, remaining service and startup state without future draws, and full task starts for the interval. Compare predicted and actual counts by function and node, not only totals. Investigate how much error comes from route assignment, arrivals, replica transition and the mover through matched, separately registered checks. Maintain the independent anchor and feasibility constraints and keep the simple scorer as a comparator.
