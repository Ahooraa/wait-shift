---
title: "Feature-matched first re-layout ranking results"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Feature-matched first re-layout ranking results

## Evidence base

[[feature-matched-ranking-study]] records the frozen protocol. The outputs in `output/data-analysis/feature-matched-ranking/` include the split manifest, checkpoint hashes, training history, metrics and individual window results. The script hash and registration hash match the manifest. The test used four source rows excluded from this fit and checkpoint selection. All 24 rows were consumed in the earlier study, so the comparison remains exploratory.

| Split | Graph–Set P99 reduction vs F7 | Ridge P99 reduction vs F7 | Graph–Set wins / harms ≥2% | Ridge wins / harms ≥2% |
|---|---:|---:|---:|---:|
| Train, 16 rows | −9.49% | −0.86% | 5 / 6 | 0 / 1 |
| Validation, 4 rows | 3.84% | 0.00% | 2 / 0 | 0 / 0 |
| Test, 4 rows | 1.16% | 0.00% | 1 / 0 | 0 / 0 |

The selected checkpoint was seed 17, epoch 6. The test bank had one ≥2% opportunity. Graph–Set selected it, while Ridge chose F7 on all four test rows. Graph–Set's per-row gains were 0.41%, 1.91%, 2.29% and 0.00%. Mean test regret was 0.03445 s for Graph–Set and 0.04911 s for Ridge. The test compares isolated first-decision outcomes with F7 continuation. It does not measure a full controller.

## What stays open

The training-side Graph–Set result includes six material harms, with a maximum regression of 94.38%. Four reused-source test rows provide limited evidence. The feature-matched architecture and ranking objective changed together, so their individual effects cannot be identified. Hold further training pending a separately registered evaluation with independent source windows and explicit harm checks.
