---
title: "HOST-1 Video later scheduled re-layout capture v2"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# HOST-1 Video later scheduled re-layout capture v2

## Registration

This is a fresh, observer-only correction of the later scheduled re-layout capture. It asks whether later F7 callbacks repeatedly coincide with a visible cross-host producer-to-consumer handoff path and a feasible count-preserving producer-consumer replica exchange targeting that path. No alternative layout is applied in this stage.

Use HOST-1, CAP-W2 rounded, native F7, 10 logical nodes, Azure arrivals and 900-second measured windows. Compare Video at medium and high demand on development seeds 474–479. The 12 cells are six traces at each demand level. Seeds 468–473 were opened by the earlier capture but are excluded because its observer associated a scheduled transfer with an arbitrary intervening event. Those records remain archived as invalid measurements and are not used in this study. Held-out seeds 7–10 remain excluded.

The fresh reservation was made from trace and result identifiers only. The scan covered 19,061 result files and 63 reservation manifests, extracting seed and trace-window identifiers only. It did not use outcome values. No matching seed or reservation entry was found for seeds 474–479. Same-row windows are at least 60 minutes apart from scanned archived or reserved windows and from each other.

| Seed | Azure trace row | Offset (min) | Window |
|---:|---:|---:|---:|
| 474 | 189 | 11262 | 15 min |
| 475 | 83 | 2458 | 15 min |
| 476 | 183 | 6804 | 15 min |
| 477 | 29 | 4486 | 15 min |
| 478 | 108 | 6373 | 15 min |
| 479 | 77 | 9189 | 15 min |

At every native scheduled F7 callback, observe the preceding 60 seconds of **delivered state handoffs**. A directed producer-function → consumer-function, source-host → destination-host path qualifies for inspection when its accumulated cross-host handoff volume is at least 1.0 MB and at least 10% of all cross-host handoff MB in that history window. Root-input transfers count in the denominator but not as producer-function paths.

The observer associates transfer metadata with the scheduled state event, then records it only when the matching state-arrival event is processed. Handoff time is the simulator's actual state-delivery time. An unmatched scheduled state or delivered state is a measurement failure. The following interval is the span from each callback through the earlier of the next callback or 60 seconds; matching paths there are a persistence diagnostic only. The first callback is reported separately; the recurrence gate counts later callbacks only.

Use the corrected HOST-1 candidate generator and its fixed routed cross-host pair-exchange slot. A targeted exchange must preserve exact F7 target function counts, weighted node capacity, at least one replica per stage, and F7's separate add/remove budgets. Report both (a) whether any feasible exchange targets a qualifying path and (b) whether the frozen generator's routed-exchange slot selected such a path. Count distinct layouts once.

## Frozen thresholds and decision

The recurrence gate for registering a separate matched replay is at least one later callback with a qualifying path and a feasible targeted exchange in at least 3 of 6 seeds at **each** demand level. For a CLOSE decision, require complete instrumentation in at least three independent traces at each demand level. If coverage is lower, report insufficient coverage. These thresholds are fixed before the corrected outcome runs.

No conversion, replay, training or formal evaluation is part of this registration. If the recurrence gate passes, write and freeze a separate replay protocol before applying alternatives. If it fails with required coverage, close this tested later-callback variant. If parity or event-matching checks fail, fix that named measurement issue and do not interpret opportunity counts.

## Integrity and parity

For every cell, compare native F7 with instrumented F7 from the same seed, demand, initial layout and service draws. Require identical arrivals, event hash, completed request IDs, full-run P99, cross-host MB and completion count. Record the runner, analyzer, registration and simulator dependency hashes before opening corrected outcome runs.

## Version history

The first capture batch, seeds 468–473, passed simulation parity but failed the later handoff-observer audit: it could consume a pending transfer at an unrelated event scheduling point. Its callback opportunity counts are invalid and excluded. The corrected observer records handoffs at actual state-arrival processing, uses fresh trace windows, and adds a scheduled/delivered event accounting check.

## Evidence base

[[host1-video-later-relayout-capture]] and [[host1-routing-aware-locality-corrected-results]].
