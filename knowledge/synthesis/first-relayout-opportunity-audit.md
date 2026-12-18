---
title: "First re-layout placement opportunity audit"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# First re-layout placement opportunity audit

## Protocol frozen before this audit

This is a retrospective, saved-outcome analysis. The source banks and some aggregate results were already consumed. The protocol is fixed before computing the new breakdown and cannot make these results a fresh confirmatory test.

Examine only decision 1 of the existing HOST-1 outcome-window study training and validation banks for MapReduce, Video, ML and ExCamera. Do not open the evaluation split or formal holdouts. These are scheduled re-layout decisions, not the initial physical layout. Use the existing count-preserving F7, locality, pressure and balanced candidate banks, with their original capacity, coverage and equal-change constraints. No new simulation or training is part of this audit.

For each window and workload compare each distinct eligible saved alternative with the native F7 outcome using full-run arrival-to-completion workflow P99 in seconds. Verify native event, arrival and completion-cohort hashes and P99 against the reference, matching completed counts and complete cohorts for all alternatives. Require a positive finite F7 P99. Missing or invalid states are reported without replacement and do not count as wins. Count distinct windows and source rows, demand strata, candidates and ties. Choose the lowest-P99 candidate including F7, with F7 preferred on ties and candidate ID breaking remaining ties. A material opportunity is at least 2% lower P99 than F7. Report paired seconds and percentages, geometric mean P99 ratios and the best-of-bank hindsight result, separately for training and validation. Source windows shared across workloads are paired, not independent workload replications.

The descriptive gate for a workload requires at least three distinct training source rows with a material opportunity across at least two demand strata and at least three of the eight planned validation windows on distinct rows with a material opportunity. Report missing coverage and exact denominators; if fewer than eight validation windows are valid, mark the gate unassessed. A pass authorizes only a separate decision about testing online selection. A fail closes this candidate family's first-decision direction for that workload under this rule. This is a fixed operational screen, not a significance test or evidence of deployable gains. Training and validation have prior study use and historical provenance is incomplete.

## Evidence base

[[outcome-supervised-window-study]] documents candidate construction and historical provenance. The source banks are under `results/host-network/outcome-window-study/{training,validation}`. Audit outputs are under `output/data-analysis/first-relayout-opportunity/`.

## What stays open

A wider generator, later decisions, online selection, operational reconfiguration overhead and fresh-trace generalization are outside this audit.

## Results

All 128 workload-window states passed the saved reference, cohort, count, capacity and equal-change checks. The 24 training and 8 validation source rows are disjoint within this study, and shared across workloads. Historical provenance outside the study remains incomplete. The bank includes F7 and up to three distinct alternative layouts. The numbers below are hindsight best-of-bank gains in full-run P99, including F7 as an option.

| Workload | Training ≥2% wins | Validation ≥2% wins | Validation geometric P99 reduction | Validation ≥2% harmful alternatives | Gate |
|---|---:|---:|---:|---:|---|
| MapReduce | 11/24 | 4/8 | 4.32% | 6 | PASS |
| Video | 5/24 | 1/8 | 0.58% | 1 | FAIL |
| ML | 4/24 | 0/8 | 0.08% | 0 | FAIL |
| ExCamera | 9/24 | 3/8 | 1.38% | 2 | PASS |

MapReduce and ExCamera pass the operational opportunity screen. Video and ML do not. This does not demonstrate a repeatable online improvement. Each best choice uses its realized outcome and F7 is always available, so best-of-bank cannot be worse by construction. The alternative harm column counts candidates, not independent windows. The validation split was consumed in prior work and is not a new confirmatory sample.

## Decision

Advance only to a separately specified decision-time selection check for MapReduce and ExCamera if further work is authorized. Compare a frozen simple scorer and Graph–Set against F7 on matched banks and report losses as well as wins. Do not start training from this audit. No simulator runs, training or formal holdout access occurred.
