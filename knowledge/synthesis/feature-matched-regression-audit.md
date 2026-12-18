---
title: "Feature-matched ranking regression and Ridge audit"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Feature-matched ranking regression and Ridge audit

## Evidence base

[[feature-matched-ranking-results]] reports the original 16/4/4 experiment. The saved row-level results are in `output/data-analysis/feature-matched-ranking/windows.csv`. The reproducible decomposition is `output/data-analysis/feature-matched-regression-audit.py` and its output is in the adjacent `feature-matched-regression-audit/summary.json` directory.

## Training regression

The geometric P99 reduction relative to F7 is −9.49% across 16 training rows. Six rows have ≥2% harm. The largest regressions are 94.38% (row 164), 82.61% (144), 72.43% (146), 14.76% (98), 13.90% (62) and 2.12% (13). Two further rows regress by less than 2%. The worst row accounts for about 46% of the net sum of log P99 ratios. Removing it gives −5.38% across 15 rows. Removing the three worst gives +2.73% across 13 rows. These exclusions are post-hoc sensitivity checks. All 16 rows remain in the primary result. Several large errors remain after removing the worst case, so a single outlier does not explain the regression.

## Ridge reconciliation

The original 3.94% reduction in [[first-relayout-selector-audit]] used the frozen Ridge trained on all four workloads and four callback positions, evaluated on eight prior validation rows. It made three ≥2% gains and no ≥2% harms. It is a saved one-decision comparison with F7 continuation.

The feature-matched experiment refitted Ridge with alpha 10 on 16 MapReduce first-decision training rows only. It used the same explicit feature definitions and relative P99 metric, with newly fitted scaling and different validation/test rows. On its four validation and four test rows Ridge selected F7's candidate every time. Its 0.00% therefore denotes the selected outcomes, not zero scores or a zero-weight model. On the four test rows Graph–Set was lower than this refitted Ridge on three and tied on one, with 1.16% geometric reduction. This is not a comparison against the original frozen Ridge and does not establish a gain over its 3.94% result. The original model's training included these rows, so rescoring them with it would be in-sample.

## Decision

The training errors are concentrated in several rows. A harm-sensitive objective is a possible future hypothesis. The user requested the same training for the fresh follow-up, so it remains unchanged. [[feature-matched-fresh-ranking-registration]] freezes the direct Ridge comparison and the 8/12 held-out-row gate. Source provenance must be verified before reserving or opening new outcomes.

## What stays open

The fresh source pool is not yet verified. No new training or simulator runs were performed for this audit.
