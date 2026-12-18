---
title: "F7 gated-policy trajectory capture results"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: review
author: llm
---

# F7 gated-policy trajectory capture results

## Evidence base and matching

Four fresh MapReduce training traces, seeds 2380–2383, were reserved from metadata before outcomes under [[f7-gated-trajectory-capture]]. Each arm had an uninstrumented reference and an instrumented capture. Within each arm, scenario, arrival and initial-layout hashes, keyed service-draw hash and count, event hash, completion counts and mean/P50/P99 matched exactly. Across arms, scenario, arrival, initial-layout and keyed service-draw hashes matched; measured completed request IDs and arrival timestamps matched exactly. All workflows completed. The input and source freeze verified after the runs. The comparison is a development study under HOST-1 and rounded CAP-W2; no validation or held-out trace was opened.

| Seed | Complete workflows | F7 P99 (s) | Gate P99 (s) | Reduction | Moves F7 → gate | Cross-host MB/completion F7 → gate | Conversions |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 2380 | 32,344 | 1.395 | 1.298 | 6.96% | 334 → 229 | 0.00640 → 0.00656 | 16 |
| 2381 | 27,019 | 2.972 | 1.326 | 55.38% | 595 → 193 | 0.01219 → 0.01230 | 6 |
| 2382 | 28,350 | 2.155 | 1.696 | 21.27% | 591 → 423 | 0.01611 → 0.01682 | 12 |
| 2383 | 25,032 | 6.615 | 6.143 | 7.14% | 900 → 593 | 0.01272 → 0.01304 | 7 |

Per-trace P99 reductions are not pooled request-level P99s. These fresh traces are descriptive; four wins do not establish that the gate generalizes or that the transformers add value.

## Slow workflows, location and timing

For each trace, fix the F7 slowest 1% by its workflow P99 and follow those same IDs in the gated run. Queue-to-start can include time spent being moved; task waits can overlap and are not additive workflow critical-path components. Nodes below are first enqueue *attempts*, not guaranteed final queue or execution nodes when rerouting occurs.

| Seed | F7 tail workflows | Tail shuffle first enqueue attempts at busiest node | Mean shuffle queue-to-start for same tail IDs, F7 → gate (s) | Mean paired workflow change, gate − F7 (s) |
|---:|---:|---:|---:|---:|
| 2380 | 324 | node 2: 227/324 | 0.468 → 0.099 | −0.372 |
| 2381 | 271 | node 2: 241/271 | 2.193 → 0.033 | −2.125 |
| 2382 | 284 | node 5: 257/284 | 1.259 → 0.132 | −1.104 |
| 2383 | 251 | node 2: 187/251 | 4.866 → 3.865 | −0.706 |

The large seed-2381 gain coincided with concentrated shuffle demand and a large reduction in shuffle wait. This is a paired policy outcome, not proof that one specific conversion caused it. More conversions did not imply a larger gain: 2380 made 16, while 2381 made 6.

In each trace, respectively 319/324, 271/271, 284/284 and 251/251 F7-tail workflows arrived within 60 seconds after at least one gated conversion. These overlapping time windows cover much of the run and do not establish a causal or selective predictor. Retrospective 30-second burst bins (at least ten arrivals and at least 1.5 times the preceding nonempty bin) contained respectively 101, 37, 141 and 0 tail arrivals. Future burst membership and final tail membership are analysis outcomes, never decision-time features.

## Donor pressure and re-layout

On 2383, for the same F7-tail workflows, mean reduce-task queue-to-start rose from 0.024 to 0.291 seconds while mean shuffle queue-to-start fell by about 1.001 seconds. Across all reduce tasks, queue-to-start P99 rose from 1.395 to 1.869 seconds. This is evidence of a donor-stage cost coinciding with the policy, not proof that any particular conversion caused it. Cross-host MB/completion rose in all four traces, so lower cross-host traffic does not explain the gains.

Accepted conversions occurred within 10 seconds before the scheduled re-layout in 2/16, 1/6, 9/12 and 2/7 cases respectively. The 2382 policy still reduced P99 by 21.27%, so proximity alone does not determine success. The policy records later layout snapshots; no matched intervention here holds a conversion through re-layout, so these captures do not establish whether retention would help.

At accepted decisions the median local target queue counts were 2.5, 1, 3.5 and 1; median target unfinished-upstream counts were 7.5, 8.5, 8 and 13, respectively. Median donor unfinished-upstream counts were 1.5, 6, 3 and 6. These are counts of tasks assigned to the local node according to the policy's observable state; subsequent rerouting can change where they execute. Incoming, donor and recipient fields and time-to-re-layout are retained for every accepted decision. They show that signals exist, but without outcomes for alternative decisions they cannot establish ranking accuracy or value to a transformer.

## Decision and limitations

The data supports further investigation of node-local shuffle pressure and donor costs, especially during concentrated demand, while preserving whole-workflow P99 as the outcome. It does not establish an action-level predictor: these are two evolving policies, and conversion events within a trace are not independent. Tail concentration and the reported burst bins use future outcome information and must not be used as online inputs. Per-task events record initial enqueue attempts, moves and actual execution node, but cannot always attribute each part of a moved task's wait to one node. No replay establishes how a single accepted conversion, its retention, or multiple conversions independently caused the observed differences.

The next targeted study should freeze a small, simple past-only comparator using local recipient demand, donor demand and time to re-layout, and evaluate it on disjoint development states or traces with matched action outcomes. A Graph–Set scorer would need to beat that comparator. This is a new hypothesis generated from consumed development traces, not a basis for tuning on them.

Raw compressed captures, frozen inputs, heartbeat and machine-readable trajectory summary are in the ignored `results/host-network/f7-gated-trajectory-v1/`; the reproducible analysis is `output/data-analysis/summarize_f7_gated_trajectories.py`.

## What stays open

The contribution of individual versus repeated conversions, downstream donor harms, and the prospective ranking value of these observable signals remain open, as does transfer beyond MapReduce.
