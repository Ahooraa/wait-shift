---
title: "Feature-matched harm penalty test"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Feature-matched harm penalty test

## Protocol

This is an exploratory saved-data test using [[feature-matched-ranking-results]] and [[feature-matched-regression-audit]]. Keep the 16/4/4 source-row split, feature-matched architecture, candidate banks, optimizer, three seeds and 40 epochs from [[feature-matched-ranking-study]]. Fit Ridge and scaling on the same training rows using the existing frozen values. The one change is an asymmetric pairwise loss. Multiply the original pair weight by five when the worse candidate's P99 exceeds F7 by 5% and the better candidate is at or below that threshold. Retain the original weight denominator and all other loss settings. This fixed multiplier is an experimental choice. Select seed and epoch by the original four-row validation normalized regret rule.

The primary diagnostic is on the 16 training rows. Require selected P99 on each of rows 164, 144 and 146 to be no more than 5% above F7, and geometric P99 reduction on the other 13 rows to match or exceed their original 2.7341% reduction. Report all rows and all harms. The three rows and threshold are post-hoc hypotheses from the prior result. If both conditions pass, score the four previously used test rows once and compare with the original 1.1572% reduction and zero ≥2% harms. Treat this as descriptive, since the four outcomes were already seen. If the training check fails, do not inspect the old test again or try another penalty.

The user accepts limited provenance for a possible 12-row development follow-up. If both checks pass, prepare a metadata-only reservation with explicit residual risk and exclude known consumed and reserved rows and held-out seeds 7–10. Freeze source identities, overlaps and the new protocol before any new outcomes. A limited-provenance result is exploratory. The original fresh-row registration's stronger provenance requirement is superseded only for this authorized exploratory extension. If the check fails, hold the follow-up. Report the reason and do not open new outcomes.

## Evidence base

[[feature-matched-regression-audit]] provides the prior errors. The experiment outputs and hashes are stored under `output/data-analysis/feature-matched-harm-penalty/`.

## What stays open

This test changes loss weighting alone. Training-row recovery does not establish generalization. Fresh-source provenance remains limited.

## Results

The fixed 5× harm-weighted loss selected seed 43, epoch 1. Training P99 reduction versus F7 was −2.49% across 16 rows, with 3 material wins and 3 harms. The three motivating rows improved to −3.13%, 0% and 0% change versus F7 for rows 164, 144 and 146 respectively. Row 93 became a new 53.31% regression. On the other 13 rows the geometric reduction fell from +2.73% to −3.32%. The training gate failed. The four old test rows were not rescored. The penalty moved some harmful choices and lost useful gains, so it is not selected for the fresh follow-up.
