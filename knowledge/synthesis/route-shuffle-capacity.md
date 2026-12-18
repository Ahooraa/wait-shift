---
title: "Time-dependent shuffle capacity comparison"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Time-dependent shuffle capacity comparison

## Evidence base

Extend [[shuffle-capacity-predictor]] using reconstructed pre-decision workflow progress. All 27 distinct archived states passed the saved event-prefix, layout and observation checks. Exclude the six recent study rows. The comparison uses 16 other consumed source rows and 30 family-specific banks, with three states shared across families. Historical provenance remains limited.

The time-dependent score projects active DAGs through nominal service slots over 60 seconds. It estimates transfer, earliest-finish routing, current execution time remaining and startup delays for added replicas. It scores integrated shuffle queue time. The projection holds the candidate layout fixed and excludes future arrivals. Routing is an approximation of F7, including simplified queue order and storage handling. The projection uses node-level placement and transfer costs. This is a forecast of routes, without access to future realized routes.

For compute, compare F7 and up to three evenly spaced saved candidate positions per bank, identically for both scores. This yields 120 candidate-bank entries. The fixed subset differs from the earlier full-bank comparison. Scores were developed after earlier outcomes were inspected, and the 16 rows are distinct from the six motivating rows. They are consumed development data and cannot serve as fresh confirmation.

| Metric | Static pressure | Time-dependent projection |
|---|---:|---:|
| Material wins selected | 1 | 1 |
| Missed wins | 18 | 18 |
| Catastrophes selected | 1 | 0 |
| Banks retaining F7 | 26 | 29 |
| Row-weighted geometric P99 change | +1.54% | −0.38% |

Wins require at least 2% improvement and catastrophes at least 20% regression. Nineteen banks contain a material win. The temporal rule's only change selected an 11.5% improvement on row 183. The two methods use the same candidates. The temporal score's small aggregate gain rests on this one choice.

## What stays open

The test gives little evidence of repeatable selection gains. It avoids the static rule's catastrophe by retaining F7 almost everywhere. Future realized routing and the effect of later re-layouts remain unverified. Keep Graph–Set training on hold. The next useful evidence would be a separate source-row test of route prediction accuracy and complete-bank selection, with a frozen rule.

Run `python -m testbed.diag.route_shuffle_capacity capture` followed by `python -m testbed.diag.route_shuffle_capacity evaluate`. Outputs are in `output/data-analysis/route-shuffle-capacity/`.
