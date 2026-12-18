---
title: "Three conversion cases: sequence and workflow diagnosis"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# Three conversion cases: sequence and workflow diagnosis

## Scope and evidence base

This descriptive, outcome-selected analysis follows the three material states in [[f7-conversion-simple-scorer-results]]: 2384 early rejected, 2385 late rejected and 2386 late rejected. These are consumed training traces, not new validation. Reconstruct the frozen forced-convert branch for each saved capture; compare it with the original native keep. Preserve the original registration and implementation freeze and do not change the scorer or policy. This is diagnostic instrumentation and re-execution of the previously observed branch, not a new experiment or a test of a revised policy.

## Checks and reporting

Require the frozen source/reservation check, same prefix and captured state, matched arrivals, initial layout, keyed task-duration draws, request IDs, full completion and exactly one feasible forced action. Reproduce the previously saved P99, per-workflow wins/losses and largest loss before using a reconstructed branch. Report discrepancies and stop on failure. Preserve reconstructed branch outputs separately.

Compare later accepted conversions by time, node, donor and recipient, distinguishing changes in the first few actions and the next scheduled re-layout. A subsequent same-node conversion is identified by its observed time and is not presumed to be a replacement unless its donor and recipient match; equal aggregate counts alone do not prove replacement. Pair the full request cohort by ID; report the number helped and harmed, largest loss, and per-function queue-to-start for the keep-defined P99 tail and convert-defined P99 tail, including how the tail membership changes. Waits can include pre-start moves; parallel task waits are not additive. Report layout snapshots and cross-host MB where available. Characterize timing and node effects as descriptive when a single action changed all later policy decisions.

The requested output is a simple hypothesis about what signals or sequence might distinguish benefit from harm, plus an explicit limitation: these three cases were selected because their outcomes were material. Any comparator built from this diagnosis requires a separately preregistered disjoint development test, and no evaluation traces are opened here.

## What stays open

Whether patterns generalize, whether a single conversion or changed later sequence explains each P99 effect, and whether a graph/set model adds value over a simple comparator.

## Descriptive reconstruction results

All three forced-convert branches were reconstructed from their saved native keep states. Each matched its recorded P99, workflow wins/losses and largest loss, as well as state, prefix, arrivals, initial layout, keyed service draws and full completed request IDs. In all three, the initial action changed one idle donor replica into shuffle capacity; subsequent controller actions were allowed to evolve normally.

| Seed | Forced conversion | P99 keep → convert | Later local layout and actions | Tail observation |
|---:|---|---:|---|---|
| 2384 | split→shuffle, node 5, 60.079 s | 1.563 → 1.715 s (+9.70%) | At 72 and 132 s, node 5 still had 2 shuffle replicas versus 1 in keep. At 192 s both had 1; later conversions at nodes 1 and 5 differed in time and donor. | 143 of 323 requests were common to both tail sets. The convert-tail requests had mean shuffle queue-to-start 0.392 → 0.836 s, while the keep-tail set improved 0.658 → 0.572 s. |
| 2385 | split→shuffle, node 2, 510.020 s | 1.544 → 1.319 s (−14.56%) | Node 2 had 2 shuffle replicas versus 1 at the 552 s snapshot; both had 1 at 612 s. Subsequent actions differed, including node 5 at 665.892 s in convert versus 723.028 s in keep. | Only 14 of 325 requests were common to both tail sets. On the keep-tail cohort mean shuffle queue-to-start fell 0.655 → 0.030 s. |
| 2386 | reduce→shuffle, node 7, 510.064 s | 1.639 → 1.615 s (−1.46%) | By the 552 s snapshot node 7 had the same counts in both branches. The following six recorded conversions matched in time, node and function through the window. | 187 of 255 tail requests overlapped; for the keep-tail cohort mean shuffle queue-to-start fell 0.260 → 0.144 s, while reduce queue-to-start rose 0.036 → 0.064 s. |

The node-5/node-2 snapshots above are observed layouts after the re-layout callback, not proof which specific physical container survived. In 2384 the first later same-node conversion in the keep branch was at 192.001 s, well after the extra forced conversion at 60.079 s; it was not an immediate replacement. In 2385 the keep branch's next same-node/same-donor conversion was at 680.053 s, versus the forced conversion at 510.020 s. In 2386 there was no later node-7 conversion in either recorded continuation. Unlike the earlier leave-one-out accepted-conversion cases, these native-gate-rejected states do not demonstrate immediate replacement.

The P99 effects can appear long after the changed action. In 2384, 293/323 convert-tail workflows arrived during 360–420 s, well after the 60 s action. For that fixed convert-tail cohort, shuffle tasks executing at node 1 waited 0.061 s on average under keep and 0.822 s under convert; at node 5 the corresponding means were 0.634 and 0.863 s. The groups of tasks executing at a node can differ between arms, so these node averages are descriptive, not matched node-specific causal effects. In 2385, 241/325 keep-tail workflows arrived in 780–840 or 900–930 s; under keep, 297 of those tail workflows' shuffle tasks executed at node 5 with mean queue-to-start 0.655 s, versus 320 with 0.027 s under convert. The forced action was on node 2, approximately 270–420 s earlier. These results show later sequences and routing differ; they do not prove which later conversion caused the tail change.

In 2386, the score rejected conversion because its nominal donor pressure after taking a reduce replica was estimated at 102.196 s versus before-pressure 52.505 s, and 96 donor tasks were recorded as unstarted at the node. That estimate includes all assigned unfinished work plus trailing-rate work, and does not establish that all 96 tasks needed the node simultaneously. The paired conversion reduced P99 by 0.024 s while donor queue P99 rose 0.123 → 0.153 s. The rule's donor-pressure proxy was therefore pessimistic for this case's whole-workflow P99 outcome, but the observation alone cannot identify its modeling error.

The stored scorer feature `seconds_to_relayout` refers to F7's scheduled `next_dec` time, not necessarily the actual later callback. For example, 2384 had a recorded 9.921 s to the nominal decision time, while the next observed layout callback was at 72 s, 11.921 s after the action. The analogous 2385 figures were 39.980 s nominal and 41.980 s to the observed 552 s callback. A new timing study must explicitly distinguish nominal deadline, actual callback timing and the observed layout that results.

## Hypothesis for a future, disjoint test

The distinction suggested here is **whether a feasible change improves the timing and location of capacity across subsequent controller decisions without creating a later competing queue**, not simply whether the instantaneous recipient/donor pressure score is positive. A short-sequence comparison could evaluate keep versus a conversion with the same continuation, and record subsequent re-layout and donor/recipient queue effects. To test timing directly, freeze a comparator with an explicit positive margin in seconds or a defined minimum remaining useful lifetime; the previous positive multiplier and sign-only choice cannot test this. Candidate decision inputs can include current local queues, unfinished and incoming work by workflow stage, donor replica count, recent demand, and nominal next decision time. Future tail membership, later conversion history and actual future callback times must remain outcomes.

These are three outcome-selected MapReduce decisions, two of which changed later conversion trajectories; they do not establish an unbiased rule, a generalizable forecast horizon, or superiority of transformers. A subsequent policy comparison requires fresh metadata-reserved traces and a separately frozen rule, with all affected workflows and donor effects measured. No new rule was fitted or evaluated in this diagnosis.

Reconstructed branch outputs and per-case summaries are in `results/host-network/f7-conversion-three-case-diagnosis-v1/`; `output/data-analysis/f7_conversion_three_case_tail_windows.py` produces the arrival-bin and shuffle-node summaries.

## Targeted integrity and scorer audit

For all three captured decisions, recomputing the saved observable-state hash and the frozen pressure-score formula reproduced their recorded values. Reconstructed keep and convert branches had identical completed request IDs, arrival times and keyed service-draw hashes; no completed task had execution starting before its first recorded enqueue. These checks supplement, but do not replace, the recorded prefix/event and invariant checks. They do not prove the absence of other bugs or establish that a state hash captures every internal simulator variable.

The score's sign-only decision makes its positive time multiplier ineffective for most binary choices, and `next_dec` is a nominal deadline rather than a guarantee of the actual adjustment callback. The 60-second projected-work feature is a heuristic combining observed unstarted work, nominal remaining busy work and recent-rate extrapolation; it is not measured future demand. These are scorer and interpretation limitations, not evidence that the saved matched P99 values are invalid. No frozen source or historical result was modified during this audit.
