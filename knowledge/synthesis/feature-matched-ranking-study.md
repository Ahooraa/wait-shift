---
title: "Feature-matched first re-layout ranking study"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Feature-matched first re-layout ranking study

## Registration

The user authorized a bounded training comparison after [[first-relayout-score-diagnosis]]. The existing [[first-relayout-selector-audit]] found Ridge reduced geometric P99 by 3.94% relative to F7 on eight reused MapReduce validation banks, with 3/8 material wins and no ≥2% harms. This is a one-decision saved-bank result with F7 continuation. It does not show the full Ridge controller beats F7.

Use only the 24 MapReduce training source rows at the first scheduled re-layout. A deterministic demand-stratified 16/4/4 train/validation/test split will be frozen by the runner before fitting. All these rows were consumed in the earlier study, so the new test is disjoint from fitting and model selection in this experiment and remains exploratory historically. Do not use the prior validation or evaluation windows for fitting or selection. No new simulator runs, new labels or formal holdouts.

Fit Ridge with alpha 10 on the training rows only using the original ten explicit layout features and standardized training statistics. Graph–Set receives those same standardized ten features in addition to the existing graph and candidate-set inputs. Train from scratch using pairwise logistic ranking of candidate outcomes with a minimum 0.5 percentage point relative P99 difference and weights proportional to the difference, capped at 5 after division by 2 percentage points. Include F7 as a candidate. Use 3 seeds 17, 29, 43, 40 epochs, AdamW learning rate 0.0003, weight decay 0.001 and gradient clipping at 1. Select the epoch and seed by mean normalized selection regret on the four validation rows, breaking ties by earlier epoch then seed. Test once after freezing the selected checkpoint and Ridge.

Report test per-row P99 relative to F7, geometric reduction, ≥2% wins and harms, missed opportunities, mean regret in seconds and comparison to Ridge. Report training and validation results separately. The small test is descriptive; no generalization or transformer superiority claim follows from a few rows. A positive result would justify considering a separately registered fresh comparison. No further tuning on test outcomes.

## Evidence base

[[first-relayout-opportunity-audit]] and [[first-relayout-selector-audit]] describe the saved banks and the F7 reference. The split manifest, checkpoints and metrics are recorded under `output/data-analysis/feature-matched-ranking/`.

## What stays open

Historical reuse, small source-row count and one-decision outcomes limit inference. Graph–Set and Ridge differ in both architecture and objective, so the comparison cannot isolate the effect of ranking loss alone.
