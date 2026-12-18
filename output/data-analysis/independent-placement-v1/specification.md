---
title: "Separating placement from F7's proposal"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Separating placement from F7's proposal

## Evidence base

[[graph-set-choice-audit]] documents frequent single-option decisions and the dependence of both proposal construction and model inputs on F7. [[seven-controller-comparison]] measures whole policies. [[graph-set-relative-regret]] supplies previously inspected grouped predictions for a separate, one-decision diagnosis. [[frozen-placement-score-ablation]] shows a standalone path trained on demonstrations. The outcome-trained value model from [[block-sa-surrogate-test]] accepts layouts without an F7 reference. It missed its MapReduce ranking threshold. None of these results establishes the performance of a new policy.

## Specification before the saved-data check

This is an exploratory diagnostic on consumed training rows, followed by an engineering check. No fitting, simulation, new windows, validation selection, evaluation runs or deployment. The hypothesis is that excluding candidate zero from the old bank can force a loss even with perfect selection among remaining layouts. Reject forced disagreement as an independence strategy if even one eligible state has a strictly worse best alternative. The comparison cannot test placements outside those banks.

Use all 384 training decisions on the original 24 grouped rows, four workloads and callbacks 1, 4, 8, 12. Verify hashes against the existing freeze and lock. Check the original picks and P99 vector for each bank against the archived fold results. Use the out-of-fold seconds-selected Graph–Set checkpoints, which follow the original recipe but differ from the final deployed weights. Exclude single-option calls from forced-choice comparisons and count them separately. Verify candidate zero is F7 and all alternatives are distinct. Mask index zero after scoring. Choose the lowest remaining predicted value, breaking ties by archive order. Also compute the best remaining observed P99. Report lower/equal/higher than F7 using 1e-9 seconds as tie tolerance, and ≥2% better or worse. Separate the first callback from later ones. Report separately the originally F7-selected subset. No pooling into independent workflow or full-policy effects. Stop on mismatch. The alternative layouts and the old scores still depend on F7.

## Standalone engineering check

Use only the first low, medium and high training seeds in order (12100, 12101, 12102), callbacks 1 and 4 for each of the four workloads. Derive requests from the common past-only sizing formula at utilization 0.8. No F7 target layout, realized counts, prescribed edit totals, distance to F7 or fallback. Reconcile packing under weighted capacity, retaining at least one replica per function, maximizing the total number of requested replicas packed and then minimizing changes. Report any shortfall. Retain the resulting layout as a choice and enumerate individually feasible one-replica relocations and two-replica swaps. This neighborhood is an engineering choice. Use the existing frozen three-model MapReduce value ensemble only to check wiring. It was fitted to log P99 using other banks with F7-derived count constraints. Its predictions on other workloads have no performance interpretation. Verify identical proposals and picks with the archived target fields absent and poisoned, capacity, coverage, count equality within each bank, and score influence with controlled synthetic inputs. Stop on invalid output. Check the existing standalone hook with native placement disabled in a test. Keep all original controllers and weights unchanged.

## What stays open

A claim of independent online node assignment does not imply independence of sizing, historical training states or the other controller components. A performance test would need its own matched protocol and comparison with a simple selector on exactly the same new banks. No such test is authorized by this diagnostic.
