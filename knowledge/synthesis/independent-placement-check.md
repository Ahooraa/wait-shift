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

## Engineering amendment during verification

The first exclusion check stopped on a prediction mismatch for MapReduce 12102 at callback 12. It had constructed the model inside inference mode. Matching the original no-gradient scoring path reproduced all archived choices. The first independent packing implementation hit its solver node limit on ExCamera before completing the engineering check. No incomplete matrix was accepted. Use an equivalent integer formulation for tight capacity that enumerates possible per-node packings and checks increasing numbers of dropped replicas. Keep the same lexicographic objectives, state list and checks. Alternate tied solutions may differ. This is a feasibility check only.

## Results on 16 December 2026

### Forcing disagreement in the old banks

The archived model choices reproduced for 384 decisions on 24 source rows. At 252 decisions the bank would be empty after removing F7. The following counts are limited to decisions with at least one other option. A win or harm is a P99 reduction or increase of at least 2% compared with F7 at the same decision. Every branch continues with F7. The second row of each pair masks F7 after scoring, so the model and alternatives still depend on its proposal.

| Decisions | Selection | Lower / tied / higher P99 | ≥2% wins | ≥2% harms |
|---|---|---:|---:|---:|
| First, 88 of 96 | Original recipe, grouped folds | 19 / 51 / 18 | 10 | 4 |
| First | Forced alternative | 49 / 1 / 38 | 22 | 11 |
| First | Best alternative in hindsight | 67 / 1 / 20 | 29 | 3 |
| Later, 44 of 288 | Original recipe, grouped folds | 5 / 33 / 6 | 1 | 0 |
| Later | Forced alternative | 15 / 12 / 17 | 4 | 1 |
| Later | Best alternative in hindsight | 20 / 14 / 10 | 6 | 1 |

Among the 50 first decisions where the cross-fitted scorer chose F7 despite alternatives, masking F7 produced 12 material wins and seven material harms. On MapReduce seed 12126, the model chose F7 at 1.2056 s. Removing that option would select the pressure candidate at 2.3435 s even though the balanced candidate achieved 1.1679 s. On MapReduce seed 12127, forcing the locality alternative improved 2.6513 s to 2.0006 s. These two examples were selected after inspection. Ranking and the risk of large errors remain important even in states with good alternatives.

| First callback | With options | ≥2% wins with F7 available | ≥2% forced wins / harms | ≥2% wins available in hindsight |
|---|---:|---:|---:|---:|
| MapReduce | 23 | 2 | 7 / 6 | 11 |
| Video | 23 | 1 | 3 / 1 | 5 |
| ML | 23 | 0 | 4 / 3 | 4 |
| ExCamera | 19 | 7 | 8 / 1 | 9 |

**Decision.** Reject forcing disagreement. The diagnostic concerns one intervention at a time in the archived banks. The count of wins alone cannot establish the expected P99 effect. This sample differs from the 32 complete development runs in [[graph-set-choice-audit]].

### Independent node assignment

The opt-in prototype in `testbed/diag/independent_placement.py` uses the standalone callback before F7's node planner. It computes a feasible starting layout under the shared sizing request, maximizing the number of requested replicas packed and then minimizing change from the running layout. It ranks this layout alongside all feasible single relocations and pair exchanges. Every option in a decision has exactly the same per-function counts. The solver rejects unverified solutions. F7's proposal is neither computed nor required. Exact independently reached matches with F7 are allowed.

| Workload | States | Feasible layouts per state, including starting layout | States one replica below request |
|---|---:|---:|---:|
| MapReduce | 6 | 227–379 | 0 |
| Video | 6 | 19–37 | 0 |
| ML | 6 | 10–28 | 6 |
| ExCamera | 6 | 28–77 | 2 |

All 24 decisions (2,295 layouts across states) passed coverage, capacity, distinctness and count checks. The saved-state callback reproduced every bank, score and selection with native placement disabled. Supplying deliberately unusable target fields had no effect. The scorer chose an edit in all 24 cases. A separate exact reachability check confirmed the original requested count vectors could not fit in the eight shortfall cases. The callback used the past-only rates stored at each state and a reconstructed controller interface. No live trajectory was executed. This exercise cannot validate P99, runtime overhead, performance across workloads, or the value of those edits. In particular, the value model is a separate MapReduce-only checkpoint with a failed ranking gate. It is not a replacement for the evaluated four-workload checkpoint.

For a subsequent comparison, give the simple scorer and transformer the same feasible counts, candidates and runtime, include a retain-only control, and keep native F7 as a whole-system reference. Any claim about placement alone requires a matched-count control, including verification of actual applied counts. Train only on outcomes of independently generated layouts if matched replay establishes worthwhile gains. The first scheduled decision has the most evidence of available alternatives in the earlier family.

### Reproducibility

The original specification is preserved at `output/data-analysis/independent-placement-v1/specification.md` (SHA-256 `b6197f7c4a54fe918d2babefdf00bb91a3f23f726ebc6454a4b296ff2e49aa6f`). Run `output/data-analysis/graph_set_exclusion_check.py` for `exclusion.json` and `output/data-analysis/verify_independent_placement.py` for `engineering.json` in the same directory. The checks use the local archived folds and outcome-trained model files. The first comparison uses the seconds-selected fold models, not the deployed checkpoint. The two samples reuse previously consumed source rows and share historical provenance limitations.

## Independent placement replay pilot

The [pilot protocol](../../output/data-analysis/independent-placement-pilot/protocol.md) evaluated the first callback on three consumed training rows per workload. All 40 replays completed in 247.5 s with four workers. The [report](../../output/data-analysis/independent-placement-pilot/report.json) records per-row P99, moves, traffic and counts. All independent arms matched applied counts and the arrival, cohort and service-draw hashes. Native parity passed on one row per workload.

| Workload | Anchor vs F7 | Graph–Set vs F7 | Analytical vs F7 |
|---|---:|---:|---:|
| MapReduce | −0.42% | −0.85% | −1.78% |
| Video | −1.44% | −1.54% | −1.52% |
| ML | −2.51% | −2.59% | −2.64% |
| ExCamera | +0.20% | −0.32% | +0.61% |

Values are geometric mean paired P99 changes. Every selector had at most one ≥2% win per workload. The registered recurrence gate did not pass. ExCamera Graph–Set and analytical selection each had one ≥2% harm. Native counts differed on all nine Video, ML and ExCamera cases, which confounds attribution against F7. Only MapReduce matched native counts in all three cases. The pilot changes one decision before F7 continuation. It does not measure a full independent policy or the best unselected layout. The existing MapReduce-only ensemble was used without fitting. No new training was started.
