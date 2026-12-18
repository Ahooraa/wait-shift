---
title: "Limited-provenance feature-matched ranking results"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Limited-provenance feature-matched ranking results

## Evidence base

[[feature-matched-harm-penalty]] reports the training-only penalty failure. The original feature-matched checkpoint and matched Ridge were frozen for [[feature-matched-fresh-ranking-registration]]. The 12 source rows were reserved with optimistic exclusions, four per demand level. The source cache, slices, checkpoints and runner were hashed. Historical rowless outcome files remain unresolved, so global source independence cannot be certified. This is exploratory development evidence.

All 12 first-decision banks passed native F7, arrival, cohort and layout checks. There were 44 candidate outcomes. The consumed F7 parity check passed. Collection took 19 min 21 s wall time and 3,830 CPU seconds with four workers. No model was trained on the new rows.

## Results

The pre-registered strict-win gate passed exactly at 8/12. Graph–Set tied Ridge once and lost three times. Its geometric P99 ratio to Ridge was 1.0165, with a descriptive source-row bootstrap 95% interval of 0.9653–1.0915. The ratio favors Ridge on aggregate. The interval spans 1.

| Selector | Geometric P99 reduction vs F7 | ≥2% wins | ≥2% harms | Largest regression | Mean regret |
|---|---:|---:|---:|---:|---:|
| Graph–Set | −1.65% | 4/12 | 3/12 | 40.50% | 0.09527 s |
| Matched Ridge | 0.00% | 0/12 | 0/12 | 0.00% | 0.04681 s |

Ridge chose F7 on all 12 rows. The three Graph–Set harms were 40.50%, 13.96% and 2.43%, all on high-demand rows. Those losses outweighed its more frequent smaller wins. The gate measures frequency and does not guarantee a favorable aggregate.

## Decision

The registered frequency gate passed. The aggregate P99 and harm results do not support deploying Graph–Set or claiming superiority over Ridge. No additional tuning was performed. The prior 3.94% Ridge reduction comes from a different frozen model and eight earlier windows and is not the reference for this follow-up.

## What stays open

The comparison concerns one saved re-layout with F7 continuation. It does not measure a full closed-loop controller. Unresolved source provenance and small sample size limit interpretation. Per-row data and hashes are in `output/data-analysis/feature-matched-fresh-ranking/`.
