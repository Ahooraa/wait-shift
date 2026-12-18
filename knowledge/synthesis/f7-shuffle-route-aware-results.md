---
title: "Route-aware F7 shuffle-demand forecast results"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: review
author: llm
---

# Route-aware F7 shuffle-demand forecast results

## Study and integrity checks

This is the outcome of the observer-only study preregistered in [[f7-shuffle-route-aware-preregistration]]. Four metadata-reserved MapReduce traces (seeds 2405–2408) were run with HOST-1, CAP-W2 and F7. The conversion hook was forced to keep; no conversions or model training occurred.

All four observer runs matched native F7 on arrivals, initial layout, keyed service draws, event hash, request-level outcomes and metrics. Every request completed. The parity-only consumed seed 2400 also matched its stored event and service-draw hashes. A preview implementation bug discovered by that gate—treating the task-to-node plan mapping as an array—was fixed before any reserved trace was opened. The corrected preview was checked against F7's native late-bind method, including sibling order and storage updates.

The capture confirmed the active configuration: `late_bind=True`, `join_bind=False`. Single-parent tasks may be redirected when their parent finishes. Multi-parent tasks keep their arrival-time plan. The optional join-binding code is not part of F7 in this study.

## Destination agreement

| Seed | Eligible hook opportunities | Sampled states | Single-parent late-bind decisions | Preview matches | Top-1 | Native late-bind changed arrival plan | Multi-parent plans reaching first start |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2405 | 38,323 | 12 | 92 | 62 | 67.4% | 37 | 2/2 |
| 2406 | 21,977 | 12 | 87 | 67 | 77.0% | 20 | 9/9 |
| 2407 | 25,554 | 12 | 58 | 35 | 60.3% | 33 | 12/12 |
| 2408 | 24,802 | 12 | 59 | 46 | 78.0% | 11 | 6/6 |
| **Pooled** | **110,656** | **48** | **296** | **210** | **70.9%** | **101** | **29/29** |

The frozen late-bind preview chose the same destination as F7's later native decision in 210 of 296 sampled single-parent decisions. F7 changed the arrival-plan destination in 101 of those decisions. The two lower per-trace accuracies (seeds 2405 and 2407) show meaningful seed spread despite the pooled result clearing the registered 70% threshold.

Across sampled tasks, no request move, no-replica reroute, or scheduled re-layout plan change occurred before first start. All 29 sampled multi-parent tasks started on their captured arrival-time plan. In these sampled cases, the destination changes came from F7's single-parent late binding.

## Early-warning result

| Role | Forecast observations | Distinct tasks | Predicted before next re-layout | Actually ready at predicted node before re-layout | Precision | Recall | Median absolute ETA error |
|---|---:|---:|---:|---:|---:|---:|---:|
| Recipient (shuffle) | 29 | 25 | 29 | 29 | 100% | 100% | 0.020 s |
| Donor functions | 296 | 272 | 296 | 210 | 70.9% | 100% | 0.025 s |

The warning predicted “before the next nominal re-layout” for **every** observation. It produced no negative predictions. For recipient tasks, every observed outcome was also positive, so this is not a discriminating target. For donor tasks, 86 of 296 predictions were false positives. The precision and recall numbers therefore do not show that the signal can identify when to act versus when to keep capacity.

The numerical thresholds in the preregistration were met: 296 route decisions across all four traces, pooled route top-1 of 70.9%, and the listed precision, recall and ETA thresholds. However, the early-warning rule was one-class: it never predicted a late arrival. Under the preregistered non-discrimination condition, it does not qualify as an action-selection signal. The decision is **stop this timing warning as a conversion rule**; do not train transformers on it or tune it using these consumed traces.

This was a routing-lineage and forecast diagnostic, not an intervention study. It measured no P99 improvement from converting or retaining capacity. Any action-value test needs a separately preregistered signal that can identify both useful and non-useful choices on new development traces.

## Reproducibility

- Frozen capture runner: `testbed/diag/f7_shuffle_route_aware.py`.
- Focused correctness checks: `tests/test_f7_shuffle_route_aware.py` (3 passed).
- Summary script: `output/data-analysis/summarize_f7_shuffle_route_aware.py`.
- Per-seed summary CSV: `output/data-analysis/f7-shuffle-route-aware-summary.csv`.
- Raw captures and freeze are in the git-ignored `results/host-network/f7-shuffle-route-aware-v1/` directory.

## What stays open

Whether a different, genuinely two-class signal can identify when local upcoming demand will be actionable before F7's next re-layout. Any claimed workflow-P99 benefit still requires matched action replays; this study did not test it.
