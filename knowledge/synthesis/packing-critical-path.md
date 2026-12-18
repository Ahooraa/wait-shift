---
title: "Can later capacity and critical-path estimates rank saved placements?"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Can later capacity and critical-path estimates rank saved placements?

**No workload met the recurrence rule under the two-relocation limit.**
The combined scorer selected one of four available material wins outside
the discovery rows. The larger bank showed a narrower ExCamera signal.
Packing alone selected both of its repeated wins there and avoided the
Video regression that the critical-path rule introduced.

## Evidence base

This exploratory follow-up to [[saved-readiness-layout-ranking]] uses
the 29 consumed training decisions from [[coverage-aware-placement]].
They span 15 source rows. Both rows that suggested the hypotheses (ML
161 and ExCamera 118) were removed across workloads for the transfer
check. That leaves 25 decisions on 13 rows, including two with no
alternative under the primary limit. All these outcomes were previously
available. The split reduces direct reuse of the examples, but it cannot
give prospective validation.

The protocol in `output/data-analysis/packing-critical-path/protocol.md`
was fixed before scoring the remaining banks. Candidate hashes, weighted
capacity, per-function totals and reconstruction of the native target
passed at all 29 decisions. Future arrivals were removed before calls
to the allocator. Scores were saved before joining full-run P99.
All 352 branches matched on initial layout, arrival, keyed service
draw and cohort hashes within their state. The archived native event
hash matched and all requests completed. Each intervention changes one
decision. Subsequent F7 actions may change realized counts.

### Rules

- **Packing** applies F7's allocator once to the candidate with the current
  demand history. It maximizes the lowest projected service capacity in
  workflows per second across functions, then total replicas. Capacity
  equals the previewed count divided by nominal service time and the
  number of visits to the function per workflow.
- **Area** uses the route-aware fluid approximation in [[route-exchange-scorer]]
  with busy and startup accounting from the balanced scorer. It minimizes
  integrated queue length plus a terminal backlog penalty.
- **Path** estimates completion time for a representative DAG from each
  observed origin every four seconds for a minute. It considers eligible
  destinations separately per candidate, transfer time, projected waits,
  sibling reservations and the last input at joins. It minimizes average
  predicted completion time. The forecast holds the terminal queue fixed
  beyond the minute. Actual per-request progress and in-flight destinations
  are unavailable across the full bank. This approximation cannot reproduce
  the full routing, priority and mover sequence.
- **Combined** uses the packing order first, then path. Exact ties at
  ten decimals favor F7 before layout hash. The comparator always
  includes F7. A material change is at least 2% in either direction.
  Recurrence needs selected wins on two remaining source rows, no material
  harm and a lower geometric mean P99 within that workload.

### Primary comparison

The two-relocation bank contains 189 branches including F7, of which
159 remain after exclusions. Percentages are geometric means of paired
arrival-to-completion P99 ratios relative to F7. Negative values favor
the selector. Opportunity counts are states with a qualifying alternative.
The last column counts combined selections, with one decision per trace.

| Workload | States with choices / total | Opportunities | Packing | Area | Path | Combined | Best observed | Wins / harms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MapReduce | 6/7 | 2 | 0.000% | 0.000% | −0.080% | −0.080% | −1.887% | 0 / 0 |
| Video | 7/7 | 0 | 0.000% | +0.093% | −0.090% | −0.090% | −0.460% | 0 / 0 |
| ML | 4/4 | 0 | −0.486% | −0.141% | −0.113% | −0.116% | −0.603% | 0 / 0 |
| ExCamera | 6/7 | 2 | −0.229% | −0.373% | −0.252% | −0.313% | −1.121% | 1 / 0 |

Across the 134 remaining non-native alternatives, packing preferred 17
(3 wins, 0 harms, 4 winning candidates missed). Path preferred 72
(4 wins, 4 harms, 3 missed). Combined preferred 77 (4 wins, 4 harms,
3 missed). These are dependent candidates. All three winning MapReduce
alternatives scored worse or tied on path and yielded identical projected
counts to F7. Path preferred all four winning ExCamera candidates but
picked a material winner in only one of the two states. On seed 12114
the combined choice raised P99 by 0.16% while another offered a 2.74%
reduction. This distinguishes a ranking mistake among attractive
options from a failure to recognize any promising candidate.

### Larger-bank sensitivity

The full bank retains 303 branches after exclusions. Larger moves are
allowed only in this sensitivity analysis. The initial function totals
stay fixed. No selected regression reached 5%.

| Workload | States | Opportunities | Packing | Area | Path | Combined | Best observed | Combined wins / harms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| MapReduce | 7 | 3 | 0.000% | 0.000% | +0.028% | +0.028% | −2.275% | 0 / 0 |
| Video | 7 | 0 | 0.000% | −0.043% | +0.437% | +0.437% | −0.460% | 0 / 1 |
| ML | 4 | 1 | −0.598% | −0.141% | −0.120% | −0.598% | −0.707% | 1 / 0 |
| ExCamera | 7 | 3 | −0.587% | −0.413% | −0.159% | −0.671% | −1.402% | 2 / 0 |

| Selected full-bank cases | Source row | Relocations from F7 | F7 P99 (s) | Combined P99 (s) | Change |
|---|---:|---:|---:|---:|---:|
| ExCamera 12116 | 105 | 2 | 88.023 | 85.010 | −3.42% |
| ExCamera 12102 | 63 | 3 | 334.697 | 327.865 | −2.04% |
| ML 12102 | 63 | 6 | 0.965 | 0.943 | −2.28% |
| Video 12114 | 151 | 4 | 47.585 | 49.711 | +4.47% |

Packing alone selected three material gains and zero material harms
across the 25 states. It selected a 2.86% win on ExCamera 12116.
The path tie-break increased this to 3.42%. The other ExCamera win
required three relocations. The Video harm arose when packing tied
across the bank and the path estimate decreased from 85.00 to 61.41 s
despite a worse measured P99. ML and ExCamera 12102 share a source row.

### Discovery examples and checks

Including the four excluded decisions, the combined scorer selected
three of six opportunities with no material harms under two relocations
and six of ten with one harm in the larger bank. The excluded decisions
were ML 12131 (−7.19% in both banks), ExCamera 12108 (−3.67% and −2.10%),
MapReduce 12108 (0% and −2.95%) and Video 12108 (+1.08% and +1.00%).
These examples contribute to neither recurrence decision.

An additional post-hoc check compared the preview with the first saved
snapshot four seconds after the next scheduled decision in
[[placement-exchange-mechanisms]]. Counts matched on all six branches
for ML, ExCamera and Video and none of the seven MapReduce branches.
In all three sampled MapReduce states the subsequent counts also matched
across branches within a state. The branches therefore had no relative
count advantage at that tick.

All MapReduce candidates had zero projected queue area. In the actual
12123 harmful exchange, sampled shuffle queues reached 16 during the
minute. On 12127 the primary path scores spanned just 5.22 microseconds,
while the best measured P99 fell from 2.651 to 2.396 s (9.61%). A
representative workflow under averaged demand misses transient waiting.
This limits the evidence for using these inputs in a learned ranker.

### Reproduction

Run `python -m testbed.diag.packing_critical_path rank` followed by
`python -m testbed.diag.packing_critical_path evaluate`. The output
directory contains the protocol, frozen candidate scores in `ranks.json`
and per-state selections, absolute P99, rankings against F7 and summaries
in `results.json`. The ranks SHA-256 is
`6aa837f536633123d2fea149bd5c7bbc23d20234ba71164b3049eca8fa22600f`.
No new simulation, fitted scorer, or training was used.

## What stays open

The primary result does not justify Graph–Set training. Packing alone
is the simpler comparator for any future independent check of larger
exchanges in ExCamera. A separate study would need to fix the allowed
relocations and measure realized capacity at the next callback. The
current evidence cannot support changing the two-relocation limit after
examining the result or attributing every gain to the previewed counts.
