---
title: "HOST-1 Video later scheduled re-layout capture v2 results"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# HOST-1 Video later scheduled re-layout capture v2 results

## Decision

**CLOSE the tested later-callback variant.** The registered recurrence gate required at least one later-callback opportunity in 3 of 6 independent traces at each demand level. It occurred in 1/6 medium-demand traces and 3/6 high-demand traces. Coverage and instrumentation were complete, so the medium-demand gate failed rather than remaining unresolved.

This is an opportunity-frequency result, not a performance comparison. No alternative layout was applied, so these runs do not establish any P99 or traffic improvement from an exchange.

## Integrity and coverage

All 12 registered cells completed with 16 native F7 callbacks each. All checks passed in every cell: arrivals, event hash, P99, completion count, completed request-ID hash and count, cross-host MB, and scheduled/delivered state-event accounting. Across cells, 7,195–13,400 state events were delivered and recorded per instrumented run; each cell had zero unmatched state events and zero pending state events after the run.

The observer recorded handoffs only when the matching state-arrival event was processed. Its 36–335 unmatched raw _stt calls per cell were calls not paired with a state-arrival event (for example, move-cost calculations); they were not treated as delivered handoffs. Every scheduled state event was accounted for.

The six fresh traces were reserved from metadata only and are disjoint from the invalid first batch (seeds 468–473), prior archived/reserved same-row windows by at least 60 minutes, and each other. Held-out seeds 7–10 remain closed. The implementation freeze is results/host-network/host1-video-later-capture-v2/implementation-freeze.json.

## Per-trace results

“Qualifying callbacks” counts callbacks with at least one directed producer-function → consumer-function, source-host → destination-host path carrying at least 1.0 MB and 10% of all cross-host handoff MB in the preceding 60 seconds. “Feasible callbacks” counts callbacks where at least one such path had a distinct exchange satisfying the frozen capacity, exact-count, coverage, and F7 move-budget constraints. The later-opportunity column excludes the first callback. “Generator selected” counts later callbacks where the fixed routed-exchange slot actually selected a qualifying path with a feasible alternative.

### Medium demand

| Seed | Qualifying callbacks / 16 | Feasible callbacks | Later feasible callbacks | Generator selected | F7 P99 (s) | F7 cross-host MB / completion |
|---:|---:|---:|---:|---:|---:|---:|
| 474 | 10 | 1 | 1 | 0 | 49.870 | 12.506 |
| 475 | 10 | 1 | 0 | 0 | 35.228 | 6.706 |
| 476 | 5 | 1 | 0 | 0 | 31.004 | 4.108 |
| 477 | 3 | 0 | 0 | 0 | 29.987 | 2.337 |
| 478 | 4 | 0 | 0 | 0 | 27.548 | 2.970 |
| 479 | 13 | 0 | 0 | 0 | 27.965 | 3.294 |

There were 45 callbacks with a qualifying path, but only three callbacks with any feasible distinct exchange; two of those were the first callback. Later opportunities appeared in seed 474 only (1/6). The frozen generator selected no later qualifying feasible exchange.

### High demand

| Seed | Qualifying callbacks / 16 | Feasible callbacks | Later feasible callbacks | Generator selected | F7 P99 (s) | F7 cross-host MB / completion |
|---:|---:|---:|---:|---:|---:|---:|
| 474 | 9 | 1 | 1 | 1 | 269.526 | 9.580 |
| 475 | 14 | 1 | 0 | 0 | 122.401 | 11.152 |
| 476 | 15 | 2 | 1 | 0 | 87.332 | 7.829 |
| 477 | 11 | 0 | 0 | 0 | 62.785 | 4.411 |
| 478 | 11 | 1 | 0 | 0 | 43.797 | 8.609 |
| 479 | 15 | 1 | 1 | 1 | 34.017 | 9.023 |

There were 75 callbacks with a qualifying path and six callbacks with any feasible distinct exchange; three of those were the first callback. Later opportunities appeared in seeds 474, 476 and 479 (3/6), meeting the high-demand half of the recurrence gate. The frozen generator selected a qualifying feasible exchange in seeds 474 and 479, but missed the feasible seed-476 path.

## Interpretation

Cross-host paths often met the traffic threshold, especially at high demand. The limiting step was finding a feasible count-preserving exchange: such an exchange existed at only three later callbacks across six medium traces and three later callbacks across six high traces. The fixed generator selected the target at two of those three high-demand callbacks and none of the medium-demand callbacks.

The evidence does not justify a replay or transformer study for this later-callback variant under the registered recurrence rule. It also does not show that the full layout-placement direction lacks value; it closes only this specific later scheduled-callback opportunity family for Video under HOST-1 and these demand levels.

## Artifacts

- Full callback and handoff records, parity checks and baseline outcomes: results/host-network/host1-video-later-capture-v2/650.vid.s{seed}.{demand}.json
- Machine-readable aggregate: results/host-network/host1-video-later-capture-v2/analysis.json
- Frozen runner and analyzer: testbed/diag/host1_video_later_capture_v2.py and output/data-analysis/host1_video_later_capture_analysis_v2.py
- Corrected preregistration: [[host1-video-later-relayout-capture-v2]]
- Invalid first observer batch, retained but excluded: results/host-network/host1-video-later-capture/measurement-invalid.json
