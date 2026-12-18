---
title: "Fresh-row feature-matched ranking follow-up"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Fresh-row feature-matched ranking follow-up

## Frozen protocol

Test whether the feature-matched Graph–Set selector selects lower full-run arrival-to-completion P99 than a matched Ridge selector on MapReduce first scheduled re-layout banks. The primary comparison is Graph–Set versus Ridge on held-out source rows. It is not a comparison of full closed-loop controllers.

Use 16 training, 4 validation and 12 test source rows, stratified by low/medium/high demand as 6/5/5, 1/2/1 and 4/4/4 respectively. Each row contributes one first-decision bank. Use the same HOST-1 setup, F7 count targets, candidate generator, capacity and equal-change constraints, keyed draws, full-run F7 continuation and cohort checks as [[first-relayout-opportunity-audit]]. Include F7 and deduplicate layouts. Both selectors see exactly the same candidates and decision-time information. Reject incomplete or unmatched banks without replacement and report missing rows. If fewer than 12 valid test rows remain, the primary gate is unassessed.

The source rows and their underlying series must be independently traceable and disjoint from all previously consumed or reserved data and formal seeds 7–10, as well as across the three splits. Reserve using metadata only and freeze the row IDs, provenance, source hashes and split before opening outcomes. The historical corpus has zero conservatively certified rows according to [[outcome-supervised-layout-selector]]. No fresh row reservation is claimed here. If a verifiable source cannot supply the design, hold the study and report the provenance block. Do not silently relax the requirement or reuse the earlier 24 rows.

Use the unchanged architecture, ten explicit layout features, and training procedure in `output/data-analysis/feature-matched-ranking.py`. Fit feature scaling and Ridge alpha 10 on training rows only. Train Graph–Set from scratch with seeds 17, 29 and 43, 40 epochs, AdamW learning rate 0.0003, weight decay 0.001 and gradient clipping at 1. Use the same weighted pairwise logistic loss, 0.5 percentage point minimum pair gap and 5× cap. Choose the checkpoint by mean normalized selection regret on the four validation rows, with earlier epoch then smaller seed breaking ties. Freeze checkpoint and Ridge hashes before opening test outcomes.

## Gate and reporting

PASS requires Graph–Set to select a strictly lower P99 than Ridge on at least 8 of 12 held-out source rows. Equal outcomes count as ties and do not count as wins. Use a numerical equality tolerance of 1e-10 seconds. Otherwise FAIL. Report wins, ties and losses, each row's P99 in seconds, geometric P99 ratio Graph–Set/Ridge, paired regret, ≥2% wins and harms versus both F7 and Ridge, and largest regression. The 2/3 gate is an operational screen and does not establish statistical significance. Report uncertainty at source-row level.

The earlier 3.94% Ridge reduction versus F7 is historical context from the original multi-workload Ridge on eight reused validation windows. The fresh matched Ridge is the primary comparator and is fitted only on the fresh training split. Report its own result versus F7 alongside the direct Graph–Set/Ridge comparison. No tuning after test access. A pass supports a larger independent comparison; a fail ends this registered attempt. No training or simulation is authorized by this registration alone.

## Evidence base

[[feature-matched-ranking-results]] and [[feature-matched-regression-audit]] document the prior result and its limitations.

## What stays open

Fresh source availability and verifiable provenance remain unresolved. The registration fixes the protocol before any new outcomes, with the row manifest and execution still pending.

## Authorized limited-provenance amendment

The user accepts documented limited-provenance development evidence. The harm-weighted experiment in [[feature-matched-harm-penalty]] failed its training gate. For the 12-row follow-up, retain the original feature-matched ranking checkpoint and its matched Ridge, trained on the previously frozen 16/4 split. The new test rows alone are reserved from the optimistic metadata pool with all known consumed and reserved rows excluded. This replaces the earlier plan for new training and validation rows for this follow-up. There is no refit or selection on the new outcomes. Compare the two frozen selectors and F7, using the original 8/12 strict-win gate with ties excluded. Report residual provenance risk, all harms and the geometric ratio. Historical 3.94% Ridge is context only. The test is exploratory and cannot certify global source-row independence.
