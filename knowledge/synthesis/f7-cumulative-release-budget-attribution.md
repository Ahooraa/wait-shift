---
title: "F7 cumulative release marginal value and budget safety attribution"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 cumulative release marginal value and budget safety attribution

## Evidence base

This Stage 1 audit follows the user-supplied prompt of 9 Dec 2026. It is restricted to the already consumed budget-12 results and the six frozen budget-24/F7/12 comparison cells. No fresh simulation outcomes, training, or reserved/held-out traces are used.

## Stage 1 analysis plan (frozen before detailed calculations)

Use the existing callback records in each budget-24 cell. The callback interval is `[callback_t, next_callback_t)`; time windows for past arrival and claim features are fixed at 60, 120 and 180 seconds ending at the callback. Report all six traces separately. The existing run-level P99 guard remains exactly 1.05× matched F7 and capacity materiality remains 5%; no new outcome threshold is introduced. A decision-time separator would have to be a transparent rule on fields actually stored at the callback, with pass/violate labels measured for the corresponding interval. Since labels are not available, do not fit or infer a substitute classifier. Future arrivals, subsequent queue state and run-end P99 are retrospective outcomes, not prediction features.

For taper, report the two observed budget points, realized releases, total capacity-saving percentage points and average percentage points per realized release; state explicitly that this is descriptive and two budgets cannot identify curvature. For cold-start attribution, count policy-originated versus F7-originated cold starts only if per-event lifecycle cause is recorded. For the count-floor comparison, require saved matched outcomes for a variant that directly lowers F7's target count; do not infer it from release-and-readd results.

## Stage 1 saved-data audit

The saved v2 cell files contain 96 scheduled callback records across six traces. Each callback record contains only time, active hold count, selected/suppressed `(node,function)` pairs, exits, and a target-change flag. Run summaries contain whole-run P99 and aggregate resources/cold starts/moves. The saved files do not contain the five frozen decision-time features (queue depth, prior claim rate, unfinished upstream work, pending-work locality, or prior arrival rate), interval P99/overshoot outcomes, realized interval arrivals/claims, or per-request P99 contribution. Thus the sole violating label is **the whole MapReduce seed-5003 run**, not an identified callback interval; it cannot be treated as 1 positive interval among 96 or used for separation.

| Workload | Seed | Budget-24 whole-run guard | P99 ratio | Budget-12 cold starts | Budget-24 cold starts | Cold-start cause recorded? |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| ML | 5003 | pass | 1.0129 | 53 | 72 | no |
| ML | 5005 | pass | 1.0002 | 55 | 74 | no |
| ML | 5006 | pass | 1.0003 | 54 | 67 | no |
| MapReduce | 5003 | violate | 1.0687 | 58 | 93 | no |
| MapReduce | 5005 | pass | 1.0209 | 56 | 95 | no |
| MapReduce | 5006 | pass | 1.0122 | 57 | 100 | no |

The aggregate cold-start increase is real, but these saved summaries cannot partition it between policy releases/re-additions and F7's own lifecycle. The search found no matched count-floor arm; capacity savings/cold starts under count-floor versus release-and-readd are therefore **not available** and are not estimated.

### Taper check (descriptive)

| Workload | Mean budget-12 savings per realized release | Additional budget-24 saving per additional release | Interpretation |
| --- | ---: | ---: | --- |
| ML | 0.095 percentage points | 0.124 percentage points | no taper visible in these two settings |
| MapReduce | 0.091 percentage points | 0.090 percentage points | approximately flat in these two settings |

These are ratios of whole-run capacity savings to realized release counts, not causal value labels for individual releases. The comparison uses only two budget settings; it cannot establish a linear response or rule out taper above 24.

Per-callback available fields and unavailable fields are listed in `output/data-analysis/f7-cumulative-release-budget-attribution/field-coverage.json`; the 96 callback records and six per-trace summaries are in the adjacent CSV files.

## Stage decision

**FIX MEASUREMENT.** The stored data are insufficient to tell whether the MapReduce budget-24 violation was predictable from observable state or caused by a later burst. There is no interval-level guard label, no decision-time queue/work/arrival features, and no cold-start cause. The current 96 callback rows do not solve this because repeated decisions within six traces are not independent evidence, and the positive label is only known at run end.

The smallest useful instrumentation for a new registered study is a callback snapshot of the five decision-time features above plus the exact release/hold IDs; per-request task queue/start/finish and workflow arrival/completion records linked to the responsible release interval; and lifecycle provenance on every cold start (release hold expiry/safety exit, ordinary F7 re-layout, or other). Preserve the whole-run P99 as the actual guard outcome and use a prespecified per-request tail entrant indicator against the matched F7 P99 cutoff only as a diagnostic label. A count-floor arm requires a separately frozen matched policy definition. No Stage 2A traces are authorized by this gate.

## What stays open

Whether a decision-time safety threshold can predict the MapReduce violation, whether a higher ML budget tapers, and whether direct count-floor savings dominate release-and-readd remain open if their required saved fields or matched outcomes are absent.
