---
title: "Placement abstention test"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Placement abstention test

## Frozen analysis protocol

Use the 12 consumed rows in [[feature-matched-fresh-ranking-results]] and the original frozen feature-matched Graph–Set checkpoint. No fitting, simulation or new traces. The anchor is F7's proposed layout at the first scheduled re-layout. It can differ from the currently running layout.

The model was trained with pairwise logistic ranking and produces unbounded scores. It has no calibrated P99 percentage head. For a reproducible exploratory threshold diagnostic, define the score-margin proxy as 100 × (F7 score − selected score). This is in arbitrary score units multiplied by 100, expressed on the requested percentage-like scale. It is not a predicted percentage of P99. Report the true P99 reduction separately. No calibration or rescaling is fitted. The thresholds 1, 3, 5 and 10 apply to this proxy only. Actual gain is 100 × (1 − selected P99 / F7 P99). Lower model score is better. Use the same first-minimum selection as the original test.

First report Spearman and Pearson correlations between the proxy and actual gain over the 12 rows, and bins 0–2, >2–5, >5–10 and >10. Include zero in the first bin. Report sign agreement, treating zero separately. This is a ranking association check, not a probability or percentage calibration test. If Spearman is undefined or below 0.2, stop before threshold analysis. At 0.2–0.5 report weak association; at ≥0.5 report stronger association. The thresholds and interpretation are fixed before computing these results.

If the gate permits, act only when the proxy is strictly above each threshold. Otherwise select the F7 proposal. Report wins and harms at ≥2% actual P99 change. Rates use acted rows as denominator; no acted rows means rates are undefined. Aggregate P99 reduction uses the geometric mean of all 12 selected-to-F7 ratios. Also report worst regression among acted rows and all rows. Compare always-act and always-F7. The operational exploratory gate requires harm rate ≤5%, win rate ≥50% among acted rows and ≥1% aggregate P99 reduction. The partial criterion requires harm rate below 25% and nonnegative aggregate reduction. Report all four thresholds, per-row choices and the nondominated frontier. A passing threshold needs fresh confirmation.

## Evidence base

[[feature-matched-fresh-ranking-results]] documents the reused sample and its provenance limitations. The saved analysis is in `output/data-analysis/placement-abstention/`.

## What stays open

A weak correlation does not prove that no possible threshold or decision rule can help. A score-margin threshold is sensitive to arbitrary ranking-score scale. Any percentage interpretation or deployment rule requires separate calibration and independent confirmation.

## Stage 0 results

The fixed score-margin proxy had Spearman ρ = −0.2727 and Pearson r = −0.0495 against actual P99 gain on the 12 reused rows. The precommitted 0.2 Spearman gate failed. The threshold sweep was not run.

| Score-margin proxy bin | Rows | Mean actual P99 reduction |
|---|---:|---:|
| 0–2 | 1 | 0.00% |
| >2–5 | 1 | 4.53% |
| >5–10 | 5 | −7.66% |
| >10 | 5 | 1.16% |

Sign agreement was 9/12 including one exact zero/zero tie. Eight of eleven positive predictions had positive actual gains. The three wrong-sign cases were rows 86, 158 and 35. The per-row values are in `output/data-analysis/placement-abstention/rows.csv`. The two baselines remain always-act with 8 directional wins, 3 material harms and −1.65% geometric P99 reduction, and always-F7 with zero changes. Always-act had four ≥2% wins.

## Decision and interpretation

Calibration gate stop. Stage 1 and its threshold frontier were not run. The ranker did not provide the required monotonic association on these 12 rows, and its score margins have no calibrated P99 percentage interpretation. The fixed 100× score-margin proxy is an analysis convention, not a percent forecast. This exploratory result closes the registered threshold direction on the available evidence. It does not prove that every possible decision rule is ineffective. Any confirmation would require new independent data and a separately specified score calibration.

No training, simulations or new traces were used.
