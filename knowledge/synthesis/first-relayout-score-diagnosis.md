---
title: "MapReduce first re-layout score diagnosis"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# MapReduce first re-layout score diagnosis

## Evidence base

[[first-relayout-selector-audit]] identifies the four material validation opportunities. This retrospective analysis uses the same frozen checkpoints and banks, with no fitting or new simulations. The full candidate-level scores and Ridge feature contributions are in `output/data-analysis/first-relayout-score-diagnosis/candidates.csv`. The source model is the original outcome-supervised checkpoint.

| Seed | Best candidate | Best gain | Graph rank of best | Ridge rank of best | Graph score difference, best minus F7 | Ridge score difference, best minus F7 |
|---|---|---:|---:|---:|---:|---:|
| 12145 | locality | 16.13% | 2 | 1 | +0.00000733 | −0.01300 |
| 12150 | balanced | 3.47% | 2 | 2 | −0.00000597 | −0.00753 |
| 12153 | pressure | 7.54% | 3 | 1 | +0.00000829 | −0.01602 |
| 12160 | pressure | 2.72% | 2 | 1 | +0.00000091 | −0.01103 |

Lower scores are preferred. Graph–Set chose F7 for three states and a smaller 1.76% gain for 12150. Ridge chose the best in three states and a smaller gain in 12150. Ridge's changed-cell feature contributes most of its best-versus-F7 score difference in these cases. This is a decomposition of a fitted linear score, not proof that changing more cells causes better latency.

## Inputs and representation

The old Graph–Set adapter sums queues over functions per node, while Ridge includes function-specific queued work and explicit expected cross-host edge volume. Three of the four opportunity states have zero queued tasks at the callback, so queue granularity alone cannot explain their errors. Candidate layout channels encode counts and differences from the running and F7 layouts. The graph encoder receives workflow edges and host groups. No single feature omission or particular attention layer has been established as the cause. The checkpoint's pooled embeddings differ across candidates, but embedding distances do not establish information loss.

## Training objective and distribution

The model was trained across four workloads and four callback positions using Smooth L1 on normalized P99 changes and a 0.25-weighted pairwise softplus term for differences of at least 0.5 percentage points. Checkpoint selection uses pooled validation regret in seconds. The loss is not exclusively a first-decision ranking objective. There were 11 material MapReduce training opportunities at the first callback, and 0, 2 and 2 at callbacks 4, 8 and 12. On the first MapReduce training banks Graph–Set captured 3/11 and Ridge 7/11. Later banks often have nearly identical outcomes. The pairwise loss's softplus values are approximately 0.6931 on these slices, consistent with very small predicted score differences. Small margins alone do not prove the reason for misranking.

## What stays open

The observed input asymmetry, shared training objective and learned representation are possible contributors. No controlled ablation isolates them. The existing revised-input comparison in [[outcome-supervised-window-study]] did not improve on the original Graph–Set in its pooled MapReduce validation comparison. A separately registered comparison on source-row-disjoint data would be required to test a specific fix. Do not tune on these four examples or start training from this diagnosis.
