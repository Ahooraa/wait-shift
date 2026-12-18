---
title: "Equal-workload relative regret for Graph–Set placement"
type: synthesis
created: 2026-12-15
updated: 2026-12-15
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
