---
title: "Fresh-trace validation of F7 shuffle early warnings"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: review
author: llm
---

# Fresh-trace validation of F7 shuffle early warnings

## Result

The registered validation completed on four metadata-reserved MapReduce development traces (seeds 2400–2403). The observer-only controller matched native F7 exactly on arrivals, initial layout, service draws, event hash, request outcomes and reported metrics on all four traces. All requests completed. The observer forced **keep** at every conversion hook: no conversion was applied and no transformer was trained.

| Seed | Requests | Decision-hook opportunities | Sampled states | F7 P99 (s) | Recipient forecasts: n / precision / median ETA error | Donor forecasts: n / precision / median ETA error |
|---:|---:|---:|---:|---:|---:|---:|
| 2400 | 28,699 | 21,826 | 12 | 1.73 | 5 / 100% / 12.3 ms | 107 / 44.9% / 33.1 ms |
| 2401 | 30,130 | 25,847 | 12 | 3.73 | 5 / 100% / 2.9 ms | 41 / 63.4% / 17.2 ms |
| 2402 | 31,279 | 23,113 | 12 | 2.01 | 4 / 100% / 58.6 ms | 68 / 45.6% / 27.1 ms |
| 2403 | 30,873 | 33,762 | 12 | 21.62 | 12 / 100% / 29.1 ms | 55 / 81.8% / 25.3 ms |
| **Pooled** | **120,981** | **104,548** | **48** | — | **26 / 100% / 24.1 ms** | **271 / 55.4% / 25.3 ms** |

Recipient precision appears perfect, but all 26 forecastable recipient cases were predicted to arrive before the next nominal re-layout. There were no negative predictions in that sample, so the 100% recall is non-discriminating and does not show that the signal can separate convergence from non-convergence.

For donor pressure, the forecast marked all 271 sampled tasks as arriving before the next re-layout. Only 150 did so at the candidate node; 121 were false positives. Every one of those 121 tasks later started at another node, and no request-mover relocation before start was recorded. This points to a gap between the task's current planned destination and where F7 eventually runs it. The saved outcomes do not identify whether late binding or scheduled re-layout changed each destination, so the cause cannot be assigned more narrowly from this study.

The small ETA errors are conditional on tasks that actually became ready at the candidate node. They do not account for the 121 donor false positives and therefore do not rescue the donor signal's weak precision.

## Registered decision

**Stop this signal before conversion selection or transformer training.** The opportunity-coverage condition passed in 4/4 traces. Recipient precision/recall and both ETA-error thresholds passed numerically, with the recipient discrimination caveat above. Donor precision was 55.4%, below the preregistered 70% threshold. The registered conjunctive gate therefore failed.

The engineering-only seed-2390 parity pilot is excluded from all counts. Its donor precision was 53.5%; it was not used to tune the rule or thresholds. Formal evaluation traces remain closed.

## Next step

The current plan-based donor forecast is not reliable enough to authorize conversions. A follow-up audit captured the actual callback-time route and found that late binding redirects many donor tasks away from their forecast candidate, while scheduled re-layout and the mover did not explain the sampled redirects. See [[f7-shuffle-destination-audit]]. A revised, route-aware signal is preregistered separately in [[f7-shuffle-route-aware-preregistration]]; the four outcomes from this study remain descriptive and are excluded from its accuracy analysis.

## Evidence base

- Protocol and fixed thresholds: [[f7-shuffle-convergence-early-warning]].
- Frozen inputs and raw local outputs: `results/host-network/f7-shuffle-convergence-v1/implementation-freeze.json`, `report.json`, and `cells/seed-2400.json.gz` through `seed-2403.json.gz` (results are git-ignored).

## What stays open

Whether destination persistence can be predicted using only information available at the conversion decision, and whether a better calibrated recipient-and-donor signal would identify conversions that improve whole-workflow P99.
