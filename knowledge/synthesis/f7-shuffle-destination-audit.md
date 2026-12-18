---
title: "F7 destination lineage for shuffle forecasts"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: review
author: llm
---

# F7 destination lineage for shuffle forecasts

## Question and scope

This descriptive audit asks whether the early-warning study's forecasted MapReduce tasks actually stayed assigned to the candidate node, and whether F7's late binding, scheduled re-layout, request mover, or no-replica rerouting changed that destination before execution. It replays only the previously consumed development traces 2400–2403. It does not choose conversions, train a model, or open evaluation traces.

## Callback-time capture and parity

For every forecast row, the follow-up audit captured the candidate node, current plan node, assigned node, and pending-input count from the live simulator objects inside the same callback that generated the forecast. It then logged late-binding choices, scheduled-layout changes in replica availability or task plans, reroutes, request moves, and the task's first execution node.

All four replays matched the stored event hash and service-draw hash and completed their request cohorts. Their arrival and initial-layout hashes also matched the stored source scenarios. The callback-time route field matched the forecast candidate for every unique forecast row.

| Seed | Recipient tasks: unique / redirected | Donor tasks: unique / redirected by late binding |
|---:|---:|---:|
| 2400 | 5 / 0 | 107 / 59 |
| 2401 | 5 / 0 | 41 / 15 |
| 2402 | 4 / 0 | 68 / 37 |
| 2403 | 12 / 0 | 55 / 10 |
| **Total** | **26 / 0** | **271 / 121** |

All 26 recipient tasks started at the forecast candidate. Of the 271 distinct donor-task/candidate pairs, 121 (44.6%) were redirected by F7 late binding before start and then started elsewhere; 150 (55.4%) started at the candidate. For these sampled pairs, no scheduled re-layout removed the candidate's last replica before start, no scheduled re-layout changed the task's plan node, and no mover or no-replica reroute changed the destination. The discrepancy was therefore in the meaning of the predicted route, not in a later placement or mover action: donor forecasts were counting tasks at their pre-bind plan node even though F7's later late-binding decision could select another node.

## Snapshot consistency caveat

The original saved `active_workflows` snapshots do not reliably reproduce the live route used by the forecast callback. Across the 297 unique task/candidate rows, the saved plan-node snapshot agreed with the callback-time plan on only 32 rows (26 recipient and 271 donor rows). This discrepancy does not change the route classification above, which was captured directly at the callback and checked against the task's actual start node, but it makes the old serialized workflow snapshot unsuitable as the sole source for a new forecast analysis.

The follow-up implementation therefore treats exact callback-time route fields and sample IDs as mandatory. A new fresh-trace run must stop before accepting outcomes if the candidate node, current plan/assignment, and forecast row cannot be joined consistently within the same sample.

## Interpretation

The earlier result of 121 donor false positives has a concrete mechanism: F7 late binding sends those tasks elsewhere. Re-layout and the mover did not explain these cases. A useful revised signal must estimate demand at the destination F7 will actually select, not merely count tasks whose stored plan points to the candidate node. The exact route preview for a future late-binding decision remains a prediction and must be validated against the later native decision.

This is descriptive evidence from four consumed MapReduce traces. It does not establish that a route-aware signal improves P99 or that conversions are beneficial.

## Evidence base

- The original observer-only signal study and registered result are in [[f7-shuffle-convergence-early-warning]] and [[f7-shuffle-convergence-early-warning-results]].
- The revised, not-yet-run protocol is [[f7-shuffle-route-aware-preregistration]].
- Raw replay and callback-level lineage are stored locally under `results/host-network/f7-shuffle-convergence-v1/destination-audit-exact/` (git-ignored).

## What stays open

Can a past-only preview predict F7's later late-binding destination well enough to forecast recipient and donor demand at that actual destination before the next nominal re-layout? This study does not test conversion value or P99 benefit.
