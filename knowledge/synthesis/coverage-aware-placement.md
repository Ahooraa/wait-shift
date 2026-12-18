---
title: "Coverage-aware placement development preflight"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Coverage-aware placement development preflight

## Evidence base

[[independent-placement-headroom]] records the earlier count-matched comparison.
The subsequent congestion study is recorded in
`output/data-analysis/congestion-placement-headroom/report.json`. Its extra
choices did not win repeatedly within a workload. The new saved-data audit,
candidate bundles and cost estimate are in
`output/data-analysis/coverage-placement/`.

### Stage 1 — saved outcomes

The audit reconstructed and checked layout hashes, counts and matched replay
hashes for 44 state comparisons from two count-matched studies. Layouts are
deduplicated within each state. The earlier MapReduce balanced/coordinated
bank is summarized separately in `supplemental-audit.json` because its states
and candidate generation differ.

Coverage measures the loss of the last replica of a function on a node or
physical host, weighted by currently observable queue and estimated function
demand. Both current-layout and independently packed anchor coverage are
recorded. Candidate labels are full-run P99 changes against matched native F7.
The simple and coverage scores are evaluated retrospectively on the restricted
saved candidate set, so their results do not estimate online performance.

The exploratory harm classifier uses grouped source-row folds, with features
centered on the independent anchor. On MapReduce, adding coverage reduced
out-of-fold AUROC from 0.473 to 0.366. Both variants retained 5/9 material wins
at a threshold selected using training-fold wins; coverage accepted 9/9
severe harms versus 6/9 without coverage. The proposed incremental signal
gate did not pass. Video and ExCamera have insufficient class support across
folds; ML has no material harms in this selected bank. These are small,
dependent, historically limited-provenance development samples.

### Stage 2 — candidate generation

`dfps/coverage_placement.py` creates up to 64 unique feasible layouts from a
count-matched independent anchor. It uses seeded, bounded relocation,
two-node exchange and three-node cycle proposals, with a mix of random and
queue/communication-directed draws. Every candidate preserves the supplied
per-function counts and respects per-node capacity. A fixed rule retains up
to 12 layouts, including the anchor and the best coverage and prior simple
scores when distinct. Additional slots favor operation and layout diversity.
The implementation reports shortfalls when requested counts cannot be packed.
The allocator receives no native target layout. In the preflight, counts
are supplied from the archived F7 count vector to isolate placement.

### Stage 3 — allocator and preflight

The fixed score combines normalized demand pressure, weighted lost node and
host coverage, cross-host edge volume and a small relocation cost. Its
coefficients are design choices and have not been fitted to new outcomes.
An optional standalone hook uses the existing past-only sizing rule and
reconciles capacity before selecting a placement. Unit tests check feasibility,
determinism, coverage distinctions, feature isolation and the standalone hook.

The preflight selected 8 MapReduce, 8 Video, 5 ML and 8 ExCamera states from
15 distinct source rows. Each state produced 64 feasible layouts and 12
distinct selections. The ML shortfall reflects too few positive-pressure
rows under the stated rule. Ten source rows and 16 exact callbacks overlap
the audited studies. This is development evidence, with additional provenance
uncertainty. A fresh confirmation claim would require separately verified
source rows.

The proposed Stage 4 manifest records the selection rule, candidate bundles,
checksums, matching requirements, candidate opportunity gate and ML coverage
shortfall. Up to 377 replay branches reduce to 352 distinct layouts including
native controls. Historical native timings imply approximately 4.36 CPU-hours
with deduplication, or 4.68 without it. Actual runtime can vary substantially,
especially for ML. Stage 4 was not launched. No transformer was trained.

## Stage 4 — completed development replays

All 352 distinct branches completed on 29 states. The 29 native controls
reproduced archived F7 event hashes, P99 and completion counts. Applied
layouts and counts, initial layouts, arrivals, keyed service draws and
completed request cohorts were checked. Actual CPU time was 4.02 hours.
The native and alternative phases took 397 s and 3,330 s respectively on
four workers. No model was trained.

| Workload | Qualifying states | Gate | Simple P99 change vs F7 | Coverage P99 change vs F7 | Best bank, hindsight |
|---|---:|---|---:|---:|---:|
| MapReduce | 2/8 | Fail | +0.26% | +3.32% | −2.36% |
| Video | 0/8 | Fail | +0.07% | +0.08% | −0.59% |
| ExCamera | 1/8 | Fail | −0.20% | −0.22% | −1.65% |
| ML | 1/5 | Descriptive | −0.23% | −0.21% | −2.04% |

Changes are geometric means of paired full-run P99 ratios. A qualifying
state requires an extra candidate at least 2% faster than F7, simple and
coverage. The full-workload gate requires at least three qualifying states
across two pressure strata. No full workload passed. ML had only five
eligible states and has no pass/fail decision.

MapReduce's qualifying states were seeds 12102 and 12108. The coverage
allocator also produced a +14.68% worst individual P99 regression on
MapReduce. The best-bank result uses replay outcomes to choose a layout
after the fact and cannot be deployed as reported.

## What stays open

Coverage did not improve harm discrimination in the available MapReduce
audit, and its replayed heuristic worsened MapReduce P99 overall. The
broader bank found occasional gains without meeting the recurrence gate.
Hold transformer training for this candidate family. The study changed
one callback before F7 resumed, using consumed development rows with
limited provenance. It cannot establish performance of an always-on
controller or rule out gains from untested layouts. Detailed results are
in `output/data-analysis/coverage-placement/stage4/summary.json` and
`report.json`.
