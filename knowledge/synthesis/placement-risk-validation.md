---
title: "Placement risk validation on separate source rows"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Placement risk validation

## Protocol

Fit the frozen logistic classifiers on the original MapReduce training banks. Compare original and augmented decision-time features from [[placement-risk-features]] with C=0.1 and a 0.5 veto threshold. The 5% harm classifier vetoes the original Ridge selection to F7. The 20% classifier is diagnostic. Evaluate saved mover-history study rows outside the previous risk-study source rows. Exclude overlapping row 24. Freeze input hashes, settings and fitted coefficients before scoring. The separate bank uses a different candidate generator and later callback. Historical source provenance remains incomplete.

## Results

Fifteen source rows contributed. Harm AUROC was 0.377 for the original features and 0.469 for augmented features. Severe harm AUROC was 0.448 and 0.534 respectively. Seventeen harmful alternatives appeared in eight rows, including nine severe alternatives in five rows. Neither classifier vetoed a candidate at 0.5.

Ridge and both guarded selectors produced −7.89% geometric P99 reduction versus F7, with one material win, three harms and two catastrophic harms. The worst regression was 123.32%. They missed three of four rows with material opportunities. Hindsight best-of-bank achieved 1.49% reduction, with four wins.

## Decision

The earlier augmented-feature improvement did not generalize to this bank. Hold Graph–Set training. The different candidate generator and callback limit attribution of the failure. No new simulations or transformer training were run.

## Evidence base

[[placement-risk-features]] documents the earlier exploratory result. Outputs are in `output/data-analysis/placement-risk-validation/`.

## What stays open

The results do not isolate whether candidate distribution shift or weak features caused the failure. The original source-row exclusion covers the risk study and does not certify independence from every historical experiment.
