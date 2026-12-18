---
title: "Bounded XGBoost placement selector comparison"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Bounded XGBoost placement selector comparison

## Protocol before scoring

Test whether shallow boosted trees improve first scheduled re-layout selection over the original frozen Ridge. This is exploratory saved-data analysis. The validation and later development rows have already been inspected and historical provenance is incomplete. No new simulations or formal holdout access are authorized.

Fit one XGBoost squared-error regressor from scratch on the original multi-workload training banks at all four callbacks. Use exactly the ten features in `linear_features`, the same relative P99 target, training-only scaling and equal bank weights as the original Ridge. Use depth 2, learning rate 0.04, 150 trees, minimum child weight 5, L2 penalty 10, subsample 0.85, seed 17 and one CPU thread. No hyperparameter search. Verify the frozen Ridge coefficients by reconstructing the original fit. Both models select the first minimum score from the same bank including F7.

Report first-decision results separately on the original validation banks for all workloads and on the 12 later MapReduce development rows. The latter were used in previous analyses and may overlap historical source series. Keep ≥2% wins and harms, worst regression, mean regret to the bank best, geometric P99 reduction against F7, and direct XGBoost versus Ridge paired ratios. Bootstrap source rows within each workload for descriptive uncertainty. Best-of-bank is an outcome-informed ceiling for these exact candidates. A single decision with F7 continuation does not establish full-controller performance. No threshold tuning or model selection on these outcomes.

## Evidence base

[[first-relayout-selector-audit]] and [[feature-matched-fresh-ranking-results]] document the prior comparisons. The original model and banks are under `results/host-network/outcome-window-study/` and later banks under `output/data-analysis/feature-matched-fresh-ranking/`.

## What stays open

An independent evaluation and online closed-loop deployment remain untested. Any improvement in this exploratory comparison requires separate confirmation.

## Results

The original Ridge fit was reconstructed from 384 training banks and 711 candidate outcomes. The single frozen XGBoost fit used the same features and weights. The original validation banks and the 12 later MapReduce rows are reported separately. Both are consumed development data.

| Workload and split | Ridge gain vs F7 | XGBoost gain vs F7 | Bank best gain vs F7 | Ridge wins / harms ≥2% | XGBoost wins / harms ≥2% |
|---|---:|---:|---:|---:|---:|
| MapReduce, original validation, 8 | 3.94% | 0.00% | 4.32% | 3 / 0 | 0 / 0 |
| Video, original validation, 8 | 0.26% | 0.42% | 0.58% | 1 / 0 | 1 / 0 |
| ML, original validation, 8 | −0.23% | −0.24% | 0.08% | 0 / 0 | 0 / 0 |
| ExCamera, original validation, 8 | −0.10% | 0.14% | 1.38% | 0 / 1 | 1 / 0 |
| MapReduce, later development, 12 | −0.35% | 1.42% | 3.69% | 5 / 2 | 1 / 0 |

On the later rows XGBoost improved geometric P99 by 1.76% relative to original Ridge. Its descriptive paired row-bootstrap P99 ratio interval was 0.915–1.034, including equality. It selected F7 on 9 of 12 rows and captured one of five material opportunities. The largest Ridge regression was 41.01% and the largest XGBoost regression was 0%. XGBoost's mean regret to the bank best was 0.0283 s versus 0.0783 s for Ridge. XGBoost chose lower P99 on two rows, higher on six, and equal on four. On the original MapReduce validation rows it chose F7 on all eight and missed Ridge's gains.

The result supports further investigation of harm avoidance as a hypothesis. It does not show consistent nonlinear selection gains. The comparison uses the original multi-workload Ridge, not the later refitted matched Ridge that chose F7 throughout the 12 rows. Outputs are in `output/data-analysis/placement-xgboost/`.
