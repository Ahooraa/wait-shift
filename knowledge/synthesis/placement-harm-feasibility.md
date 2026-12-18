---
title: "Placement harm classifier feasibility"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Placement harm classifier feasibility

## Method

Exploratory saved MapReduce banks only. Fit standardized logistic regression with C=0.1 for P99 regressions of at least 5% and 20%. Useful alternatives reduce P99 by at least 2%. Features comprise the ten Ridge layout features relative to F7 and their F7 anchor values. Fit only on alternative candidates, with equal total weight per bank. Leave one source row out across all training callbacks. Evaluate the original validation and later MapReduce banks using models fitted on the original training rows. A 0.5 risk threshold vetoes the original Ridge selection to F7. Banks with no alternatives retain F7. No new simulations or transformer training.

## Results

| Split | Alternative outcomes | Harm / severe | Harm AUROC | Severe AUROC |
|---|---:|---:|---:|---:|
| Training, row-held-out | 121 | 15 / 9 | 0.615 | 0.582 |
| Original validation | 24 | 5 / 1 | 0.253 | 0.478 |
| Later development | 32 | 7 / 5 | 0.526 | 0.489 |

The later 12 windows include one singleton bank with no alternative. Eleven source rows contribute to alternative classification. Four contain 5% harms and three contain 20% harms. At 0.5 neither classifier rejected any candidate. The guarded Ridge retained its −0.35% geometric P99 reduction versus F7 and two ≥5% harms, including one ≥20% harm. The original validation Ridge gain remained 3.94%.

An exploratory threshold check on the later candidates found that a 0.1 harm cutoff rejected all 32 candidates, including all 13 useful ones. At 0.2 it rejected two candidates, including one harm and no useful candidates, and missed all five severe outcomes. A 0.1 severe cutoff rejected nine candidates, including five useful ones and no severe outcomes. These post-hoc cutoffs are descriptive and have no independent validation.

## Decision

This feature set and logistic classifier did not demonstrate reliable harm detection. Do not train a transformer risk head on the strength of these results. The sample is small, candidates within rows are dependent, and historical source provenance is limited. The original Ridge was trained on the original training rows, so its training-side selection metrics are in-sample even when the risk classifier is row-held-out. Later development and original validation results are exploratory.

## Evidence base

[[placement-xgboost]] and [[feature-matched-fresh-ranking-results]] document previous selectors. Detailed outputs and the input freeze are in `output/data-analysis/placement-harm-feasibility/`.

## What stays open

Other decision-time features and classifiers could behave differently. The current result does not establish that all risk prediction is impossible.
