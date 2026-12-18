---
title: "Fresh HOST-1 locality-scoring comparison"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: review
author: llm
---

# Fresh HOST-1 locality-scoring comparison

## Registration status

Registered before opening any outcomes for the reserved traces. This is a fresh development evaluation of the frozen candidate generator and scorers; it is not formal evaluation and does not make a P99-only claim. The objective is lower cross-physical-host MB per completed workflow, with arrival-to-completion P99 as a hard safety guard.

## Question and hypothesis

On fresh MapReduce traces, can the frozen Graph–Set scorer select complete layouts that reduce cross-host transfer relative to F7 while keeping P99 within 2% of F7? Does it improve on a frozen feature-only scorer? Video is the replication workload. The hypothesis is that both selectors will find safe traffic-saving candidates, and Graph–Set may rank them better where the feature-only scorer previously retained F7 despite available MapReduce alternatives. This is a development hypothesis, not an expected result or a claim of benefit.

## Fresh-trace reservation

Metadata-only scan of result filenames and JSON reservation/manifest seed fields found seeds **434–439** unused. These six development seeds are reserved for both workloads at low, medium and high demand: 36 workload × seed × demand states total. The reservation reads no outcome metrics or labels. Pilot seeds 421–423 and exploratory-validation seeds 424–426 are excluded. Formal held-out seeds 7–10 remain closed. Exact reservation record: `results/host-network/host1-locality-fresh-comparison-v1/trace-reservation.json`.

## Frozen inputs and rules

The candidate generator and both learned scorers are frozen at the listed artifact hashes in the reservation record. The candidate generator is the archived deterministic two-stage MILP routine: rank at most two producer–consumer pairs using the stored decision-time workflow rates and edge sizes; consider node and physical-host grouping; preserve F7's per-function replica counts, weighted capacities and total add/remove budget; accept only proven-optimal layouts; deduplicate candidates; never use future arrivals, future service durations, realized cross-host MB or outcome P99 to generate a candidate.

The scorers are the existing broad-development Graph–Set checkpoint and feature-ridge model trained on seeds 421–423, with their existing candidate feature construction. Their inference/selection runner, candidate feature adapter, simulator/replay source and F7 controller sources are frozen by the artifact hashes in the reservation record. No retraining, fine-tuning, threshold tuning or architecture search is allowed. At each state, score only the frozen generated bank, including F7 as candidate 0. For each scorer, retain candidates predicted to have relative P99 ≤ +2%, relative mean ≤ +2% (the existing selector's safety condition), and relative cross-host MB < 0; choose the eligible candidate with the lowest predicted cross-host MB. If none qualifies, choose F7. The **realized** hard P99 guard is candidate P99 no more than 2% above F7. Mean is reported and the existing predicted mean condition is retained solely to preserve the frozen selector. Realized P99 and traffic are outcomes, never decision inputs.

## Matched full-run comparison

For each state, compare three arms: F7, the feature-only-selected layout, and the Graph–Set-selected layout. Generate and freeze each candidate bank before launching any of that state's outcome branches. Apply a selected layout at the same first scheduled re-layout decision used by the archived pilot. After that intervention, F7 routing, sizing, mover, lifecycle and subsequent scheduled re-layouts continue normally on each branch. If both scorers select the same layout, run it once and record the shared choice for both arms. F7's saved control may be reused only after verifying its arrival hash, captured decision prefix, initial layout, task-duration stream and completion cohort against the new cell; otherwise run a matched F7 control.

Use HOST-1, CAP-W2 and the same workload/demand construction as the pilot. Pair all arms by seed, arrival stream and keyed task-duration stream. A cell is valid only if replay reaches the frozen decision hash, candidate constraints pass, and all arms complete the same request cohort. Integrity failures are reported without substitution; no incomplete P99 is treated as complete. Limit each condition to 45 minutes and preserve partial outputs.

## Outcomes and analysis

**Primary outcome:** cross-physical-host MB per completed workflow. Report absolute values and paired change from F7 for every seed and workload; summarize equal-weight seed-level paired effects with a paired seed bootstrap 95% interval. The unit for uncertainty is the independent seed, not the demand states or alternative candidates.

**Hard guard:** for every selected candidate branch, full-run P99 must be ≤1.02 × its matched F7 P99. Report the per-cell pass count and every violation. Report mean and P50 makespan, completions, same-host and same-node MB, relocation MB, request moves, candidate selection/fallback rate, decision overhead, and selected layout identity as diagnostics. Report MapReduce as primary; Video is a separately tabulated replication and cannot compensate for a MapReduce guard failure.

For model contribution, compare Graph–Set with feature-only using paired seed-level cross-host MB/workflow and the same P99 guard. The scorer adds value only if it reduces cross-host traffic versus feature-only without guard violations; any confidence interval and seed-level consistency are reported. Do not select among seeds, demand levels, candidate families or scoring thresholds after seeing outcomes.

## Stop and decision rule

Stop on any prefix, arrival, duration-stream, count/capacity, request-cohort or frozen-checksum mismatch; preserve and report the failed cell. No fresh retraining or candidate-generator revision is allowed in this registration.

- **Advance to a larger preregistered study:** MapReduce Graph–Set selected arms meet the realized P99 guard in all six seeds, reduce mean cross-host MB/workflow versus F7, and outperform the feature-only scorer on that primary outcome with a paired 95% seed-bootstrap interval below zero. Video must also show no P99-guard violation; its traffic effect is reported as replication evidence.
- **Report the simple scorer:** the feature-only scorer meets the MapReduce guard and reduces cross-host transfer, while Graph–Set does not improve on it.
- **Stop this candidate/scoring family:** neither scorer reduces MapReduce cross-host transfer under the guard, or either repeatedly violates the guard. If estimates remain too imprecise, report inconclusive and do not tune on these consumed seeds.

These are development gates for this frozen candidate family only; they do not establish performance across all serverless systems or workloads.

## Evidence and integrity record

The seeds were selected from metadata only before any new outcomes were generated. Execution began after registration. The batch stopped at the preregistered integrity gate on Video seed 438, low demand, when candidate generation raised `ValueError: Insufficient overlap gain`. Preserve the 30 completed cells; do not revise the generator or substitute another state within this registration. Six cells remain uncompleted (the failed cell plus five not launched). The registered pooled comparison is not computed because coverage is incomplete. Formal seeds 7–10 remain closed; no training or tuning occurred. Exact status: `results/host-network/host1-locality-fresh-comparison-v1/run-status.json`.

## Execution stop (2026-12-07)

The stop criterion fired at `650.vid.s438.low`: the generator produced a candidate that failed its registered overlap-gain postcondition. The 30 completed cells are retained, but they are insufficient for the planned 6-seed comparison. Five later states were not launched. No post-failure repair, substitution, or outcome-driven change was made. A continuation requires a separate preregistration with a corrected generator and fresh seeds.

## Evidence base

The candidate bank pilot is `results/host-network/joint-candidate-pilot/report.md`; paired archive results are summarized in [[f7-placement-locality-bounded-analysis]]. The frozen candidate generator, selector, training/evaluation script and checkpoint hashes are in the reservation JSON.
