---
title: "Equal-workload relative regret for Graph–Set placement"
type: synthesis
created: 2026-12-15
updated: 2026-12-16
status: review
author: llm
---

# Equal-workload checkpoint selection

## Preregistration

This bounded, exploratory reanalysis tests whether choosing a checkpoint using relative P99 regret reduces held-out regret compared with both Ridge and the original seconds-based checkpoint criterion. [[graph-set-joint-wins]] motivated the change after earlier results were known. The first scheduled re-layout is the primary stratum. Later sampled re-layouts are a separate secondary stratum. No simulator executions, new windows, final-development outcomes, formal holdouts, generator changes or architecture changes are in scope.

### Data and separation

Use only the original 24 training and eight validation Azure source rows of [[outcome-supervised-window-study]]. All 32 were previously consumed. Require distinct rows, exact identity against the original manifest, all four workloads on each row, and callbacks 1, 4, 8 and 12 at 12, 192, 432 and 672 seconds. Verify F7 replay against the archived reference, candidate eligibility, equal applied counts, exact completed cohorts, input checks and hashes. Freeze inputs, training implementation, fold assignments and this document before fitting. Stop on a mismatch. Preserve the earlier model and records.

Four outer folds use only the 24 original training rows. Within each demand level sort by seed and assign zero-based rank modulo four. Hold out six rows per fold (two per demand), fit on the other 18, and select checkpoints on the same eight original validation rows in every fold. Each row, workload, callback and alternative stays on one side of each split. No outer-row prediction until all checkpoint choices are locked. Collect one out-of-fold prediction per training bank. The shared validation set is never scored as an outer test. The 24 source rows are the grouping unit, with 96 first and 288 later decisions. These folds estimate a training procedure on consumed development data. They are neither fresh tests nor 384 independent traces.

### Frozen procedures

Keep the original outcome-window training recipe, observable feature adapters, candidate order and shared banks. Label each layout by (P99 minus F7 P99) divided by F7 P99. The current model already learns normalized labels. Only checkpoint selection changes. Train width-64 Graph–Set from scratch for 80 epochs with each seed 17, 29 and 43 per fold. Use shuffled individual banks, one update per bank, AdamW (0.0003, weight decay 0.001), gradient clipping at 1, smooth L1 plus 0.25 pairwise softplus for differences of at least 0.005. Score all epochs on validation. From the same 240 checkpoints per fold select two winners, one by the original mean regret in seconds and one by relative regret. Resolve checkpoint ties by earlier epoch then smaller seed. Fix candidate ties by archive order with F7 first.

For a decision with F7 P99 B, replay minimum M and selected P99 P, relative regret is 100 × (P − M) / B in percentage points of F7. Zero is ideal. Within each workload average over decisions per row and then rows. Average the four workload means with weights 1/4. Use all four sampled times for validation selection. The complete grid gives equal weight per bank. Each fold fits the original Ridge once on the same 18 training rows, using its ten features, training-only weighted standardization, equal total weight per bank and penalty 10. Its fixed hyperparameters require no checkpoint selection. All policies include single-option banks, which force a tie. Give separate summaries where a choice existed. No parameter tuning, alternative recipes or reruns for a better result. Budget is 12 training paths and four Ridge fits. Interrupted work may resume deterministically from the same seed.

### Analysis and stopping rule

For first and later callbacks separately report the equal-workload mean relative regret, arithmetic mean selected full-run P99 in seconds per workload, paired geometric-mean P99 reductions against Ridge and F7, and strict win/tie/loss counts on row-level mean relative regret. Average the three later decisions within row. In a multiple-option-only summary omit rows without a choice for that workload and name the denominators. Give 95% descriptive paired bootstrap intervals for equal-workload regret differences (new minus comparator), resampling whole source rows within demand with replacement, 10,000 draws, NumPy seed 15122026. This conditional uncertainty excludes refitting and does not resolve historical provenance.

Advance to consideration of a separate controller test only if the first-callback relative checkpoint has lower macro regret than both seconds and Ridge, both paired intervals have upper endpoints below zero, and macro regret is below F7. Otherwise hold. Report separately whether any workload reaches the earlier practical benchmark of at least 2% geometric-mean P99 reduction against Ridge and strictly lower row regret on at least 18/24 rows. Later results cannot override the primary decision. No new runs follow automatically.

## Evidence base

The saved one-decision alternatives continue under F7. The performance of a sequence of learned decisions cannot be reconstructed by summing their effects. [[seven-controller-comparison]] covers the prior full-policy experiment. The archive has incomplete historical provenance. The two Graph–Set versions share features. Ridge has its original engineered features, so the comparison evaluates two selectors and cannot isolate the architecture alone.

## What stays open

A full-policy replication would need a separate design. This registration covers the saved-data comparison only.


## Results on 16 December 2026

**Decision — hold.** The new checkpoint criterion had higher first-decision regret than the original criterion, Ridge and F7. It missed the primary rule. No workload met both the 2% and 18/24 Ridge requirements in either stratum. The small later advantage leaves the decision unchanged.

All 12 training paths completed 80 epochs, with four training-only Ridge fits. The 512 banks contained 711 training and 244 validation labels. Every held-out row was scored once per workload and callback. Training consumed approximately 6.96 CPU-hours across six workers and about 70 minutes of elapsed time. The original controller and checkpoint were unchanged.

### Equal-workload regret

Regret is the excess full-run P99 over the best tested candidate, divided by F7's P99 at the same state and multiplied by 100. Lower is better. The paired differences below are in percentage points, with the preregistered source-row bootstrap intervals. A positive difference favors the comparator.

| Callback | Relative Graph–Set | Seconds Graph–Set | Ridge | F7 |
|---|---:|---:|---:|---:|
| First | 5.600 | 2.922 | 4.964 | 2.231 |
| Later | 0.058 | 0.094 | 0.107 | 0.111 |

| Callback | Relative minus seconds | Relative minus Ridge | Relative minus F7 |
|---|---:|---:|---:|
| First | +2.678 [0.569, 5.336] | +0.636 [−3.365, 4.650] | +3.369 [0.752, 6.581] |
| Later | −0.036 [−0.103, 0.015] | −0.048 [−0.113, 0.002] | −0.052 [−0.123, 0.008] |

The interval against Ridge includes zero at both times. The data do not establish which selector reliably beats the other. The first-decision disadvantage against the original criterion and F7 persisted in the paired interval estimates. The bootstrap conditions on these fitted models and this previously inspected archive.

### Matched outcomes

All P99 columns give the arithmetic mean of full-run arrival-to-completion P99 in seconds after changing one sampled decision. The reduction columns use the geometric mean of paired P99 ratios for relative Graph–Set. Positive reductions favor relative Graph–Set. W/T/L counts compare row-level mean relative regret against Ridge across the same 24 source rows. Each first row has one callback and each later row has three. These are separate F7 continuations. The per-row P99 values of an always-on learned controller would require other runs.

#### First re-layout at 12 s

88 of 96 banks offered multiple layouts.

| Workload | Relative Graph–Set | Seconds Graph–Set | Ridge | F7 | Reduction vs Ridge | Reduction vs F7 | W/T/L vs Ridge |
|---|---:|---:|---:|---:|---:|---:|---:|
| MapReduce | 1.6465 | 1.4427 | 1.5691 | 1.3901 | -1.898% | -10.460% | 9/7/8 |
| Video | 55.1877 | 55.2613 | 55.0005 | 55.2785 | -0.050% | +0.139% | 11/7/6 |
| ML | 3.8275 | 3.8582 | 3.7038 | 3.8581 | -0.634% | +0.127% | 9/7/8 |
| ExCamera | 115.5650 | 114.5525 | 115.2928 | 115.6349 | +0.028% | +0.325% | 8/8/8 |

#### Later re-layouts at 192, 432 and 672 s

44 of 288 banks offered multiple layouts.

| Workload | Relative Graph–Set | Seconds Graph–Set | Ridge | F7 | Reduction vs Ridge | Reduction vs F7 | W/T/L vs Ridge |
|---|---:|---:|---:|---:|---:|---:|---:|
| MapReduce | 1.3871 | 1.3901 | 1.3909 | 1.3901 | +0.164% | +0.119% | 8/15/1 |
| Video | 55.1030 | 55.0934 | 55.0934 | 55.2785 | -0.035% | +0.045% | 1/22/1 |
| ML | 3.8581 | 3.8581 | 3.8580 | 3.8581 | -0.001% | +0.000% | 0/22/2 |
| ExCamera | 115.5850 | 115.6421 | 115.6474 | 115.6349 | +0.070% | +0.052% | 3/21/0 |

#### Only decisions with multiple candidates

Each reported row averages over that source row's eligible decisions. The table excludes forced single-option ties and retains ties where both models chose equally good outcomes. The percentages below are regret in points of F7 P99. Very few rows have later choices outside MapReduce.

| Time | Workload | Banks | Rows | Relative Graph–Set | Seconds Graph–Set | Ridge | F7 | W/T/L vs Ridge |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| First | MapReduce | 23 | 23 | 19.339 | 8.699 | 17.311 | 4.736 | 9/6/8 |
| First | Video | 23 | 23 | 0.914 | 1.026 | 0.871 | 1.055 | 11/6/6 |
| First | ML | 23 | 23 | 1.510 | 1.596 | 0.895 | 1.581 | 9/6/8 |
| First | ExCamera | 19 | 19 | 1.949 | 1.059 | 1.987 | 2.346 | 8/3/8 |
| Later | MapReduce | 31 | 17 | 0.564 | 0.805 | 0.978 | 0.863 | 8/8/1 |
| Later | Video | 4 | 4 | 0.715 | 0.070 | 0.070 | 1.470 | 1/2/1 |
| Later | ML | 3 | 3 | 0.061 | 0.061 | 0.037 | 0.061 | 0/1/2 |
| Later | ExCamera | 6 | 6 | 0.110 | 0.926 | 0.942 | 0.727 | 3/3/0 |

### Interpretation and checks

The two criteria chose different checkpoints in all four folds. Seed/epoch for relative selection was 43/42, 17/20, 43/35 and 17/44 in folds 0–3. The corresponding seconds selections were 43/72, 29/45, 43/39 and 17/30. Each reproduced its validation metrics before use. The selection criteria used the same fitted parameters at each candidate epoch.

A post-hoc check of MapReduce first decisions shows the cost of the changes. Relative selection found four improvements of at least 2% over F7 and six losses above 5%. Seconds selection had two of each. On seed 12123, relative Graph–Set chose 3.0184 s against 1.3559 s for F7 and 1.2314 s for Ridge. On seed 12136 it selected 1.1856 s against F7's 1.3372 s. The large errors outweighed useful selections. These examples do not identify their underlying mechanism.

The later MapReduce result had eight row wins, 15 ties and one loss versus Ridge. The paired geometric-mean reduction was 0.164% over all 72 decisions and 0.381% over 31 decisions offering alternatives. Later opportunities are sparse and the first-decision rule failed. Retain the prior controller as the reference for the dissertation. A change to the deployed checkpoint is unsupported.

### Reproducibility

The original dated registration is preserved at `output/data-analysis/graph-set-relative-regret-v1/registration.md` with SHA-256 `239ace0b13f459bf240da4888f28f57b3b11cc14f91bb14188155ee2192e38de`. The same directory contains the pre-fit input manifest `freeze.json`, pre-score selections `lock.json`, decision outcomes and indices in `held-out-decisions.json`, and `summary.json`. Detailed histories, fold checkpoints and the original files remain under `results/host-network/graph-set-relative-regret-v1/`. The training and analysis scripts are `output/data-analysis/graph_set_relative_regret.py` and `output/data-analysis/graph_set_relative_report.py`. The former uses the original bank adapters and stages freeze, fit and score. Do not overwrite an existing frozen run. Quality review checked all 384 held-out predictions, independent recomputation of the aggregate regret values, validation reproduction, split integrity and the paired bootstrap implementation.
