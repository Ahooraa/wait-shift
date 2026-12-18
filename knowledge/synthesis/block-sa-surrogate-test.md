---
title: "Block SA surrogate test"
type: synthesis
created: 2026-12-15
updated: 2026-12-15
status: review
author: llm
tags: [placement, simulated-annealing, graph-transformer, preflight]
---

# Block SA surrogate test

## Stage 0 decision (superseded by reduced-feature authorization)

The original specification was held because downstream histories were absent from the saved decision snapshots. The reduced-feature study below was subsequently authorized and run without those histories. No new windows were opened.

The proposed label is absolute log workflow P99 from a matched full-run replay. The running layout and the F7 proposal are distinct fields. The proposed surrogate would use the running layout and a candidate, while F7 would provide a comparison during replay validation. Full-run labels include the effects of the continuing router, mover, dispatcher and scheduled re-layouts.

## Evidence base

- The saved MapReduce training inventory contains 96 decision states from 24 distinct source rows, with 32 states and eight rows at each of low, medium and high demand. These rows have already been consumed. They do not establish an untouched test set.
- All 96 snapshots contain the running layout separately from the target layout. The running layout matches the bank's current layout. Snapshots contain current per-function queues, container states, the host map, DAGs, capacities and past arrival bins. The saved target and its counts must not be used as surrogate inputs under the proposed rule. Candidate feasibility and count constraints still need an explicit source in an implementation.
- The snapshots do not contain recent mover activity, per-function late-binding redirects, queue-depth trajectories, historical placement persistence or mover-caused disruptions. A nominal time to the next scheduled re-layout can be derived from the fixed schedule. Actual controller timing requires its live scheduling state. Candidate outcomes cannot supply these decision-time features.
- Repeating one saved candidate twice on each of three states produced identical P99 and event hashes. The measured spreads were 0% at seeds 12104, 12101 and 12102. The keyed service draws were held fixed, so this measures repeatability under the matched simulator, with uncertainty across independent service draws still unmeasured.
- The inventory and six replay results are in `results/host-network/outcome-window-study/surrogate-stage0-v1/preflight.json`. The preflight took 198.4 wall seconds.

## What stays open

The proposed gate requires all five Stage 0 checks. The downstream-feature availability check remains unmet. The original snapshots cannot establish the benefit of the proposed downstream inputs. Additional timestamped instrumentation or a separately approved reduced feature specification would be needed. No model or search performance conclusion follows from this preflight.

The earlier [[outcome-supervised-window-study]] and the saved block-SA search establish bounded hindsight opportunities on selected states. They do not establish that a learned surrogate can find those gains online. Search on a surrogate can amplify prediction errors, so predicted gains need matched replay validation. A deterministic repeat does not quantify variation over independent service draws.

## What stays open for design review

The supplied gate wording mixes five held-out states with a two-thirds threshold. Before any expanded study, specify the integer threshold and whether the same states must meet both comparisons. A predicted-score gate across different surrogate models also requires a common scale and cannot establish actual P99 improvement. An online search acceptance rule should use candidate-specific observable costs if it is intended to change choices within a state.

## Reduced-feature study result

**Stop before replay validation.** The Graph–Set surrogate did not meet the held-out ranking gate. Mean within-state Spearman was 0.303 against the frozen threshold of 0.5. The predicted-search gate passed on 4/5 states, using the common Graph–Set score. That score favors a search optimized against it and provides no independent evidence of a P99 gain. The replay gains and F7 regression guard remain unassessed.

The study used 30 states from 20 distinct, previously consumed source rows. Training used 20 states from 10 rows, validation 5 states from 5 rows, and testing 5 states from 5 rows. Each state had 12 matched candidate outcomes. The split is exploratory and row-disjoint within this study, with no untouched formal evaluation. The model was trained from scratch with three initialization seeds and compared with a Ridge fitted on the same labels. Candidate counts came from F7 sizing, while the initial layout was a minimum-change repair of the running layout. The surrogate did not receive F7's proposed layout or its outcome as a feature or label.

| Held-out source row | Within-state Spearman | Predicted gain over Ridge |
| --- | ---: | ---: |
| 41 | 0.396 | 1.832% |
| 98 | 0.517 | 7.716% |
| 67 | −0.105 | 1.316% |
| 93 | 0.350 | 1.513% |
| 161 | 0.357 | −0.221% |

Pooled Spearman was 0.015 and log-P99 RMSE was 0.416. The small number of held-out rows limits interpretation. The predicted-search threshold was at least 1% on 4/5 states. Replay validation required at least 5% over F7 on 4/5 states, at least 1% over Ridge on 4/5, and no F7 regression above 5%. It was not run because ranking failed.

### Inputs and repeatability

The reduced inputs include demand, workload, current running layout, per-function queues, replica counts, host map, DAG structure and capacity. Candidate inputs include assignments, edge co-location, capacity changes and per-function counts. Recent mover activity, late-binding redirect history, queue trajectories and placement persistence were unavailable at decision time in the saved snapshots. Post-decision activity was used only in the diagnostic.

Repeated matched replays had 0% P99 spread on three states. This supports deterministic repeatability conditional on the saved state and keyed draws. It does not rule out uncertainty across independent draws or establish that all prediction error comes from missing features.

### Downstream-error diagnostic

On 60 candidate records from five held-out source rows, signed log-P99 error correlated with moves per recorded interval at Spearman −0.739, with a row-bootstrap 95% interval of [−0.976, −0.409]. The redirect-rate correlation was −0.496, with interval [−0.821, 0.025]. Moves are divided by the number of recorded 60-second bins with a mover solution, not elapsed time. The saved records lack a final simulation timestamp. These post-decision associations are descriptive and cannot establish mediation or distinguish missing features from limited model capacity. Candidate records within a row are dependent.

### Cost and artifacts

The 360 collected candidate replays totaled 8.02 worker-hours of summed replay elapsed time. Collection wall time was about 1.5 hours on six workers. Worker elapsed time is not measured CPU time and exceeded the earlier 5–6 hour estimate on that basis. No gated validation replays were started. The freeze, banks, training histories, diagnostic and search outputs are in `results/host-network/outcome-window-study/surrogate-reduced-v1/`. The diagnostic uses recorded interval bins because the original runner did not save the end timestamp.

## Mover-history ranking follow-up

A MapReduce development follow-up added the preceding 60 seconds of queue samples at mover callbacks and actual applied mover relocations, including their function, source, destination and repeat status. A full-run parity check on a high-demand trace matched arrivals, event hash, completed workflow makespans, mean and P99 with instrumentation enabled. The recorder captured 392 mover relocations. Queue samples are event-triggered rather than uniform time samples.

Six matched candidates were replayed on each of 16 source rows, with 8 rows for training, 4 for validation and 4 for held-out testing. Candidate branches matched arrival, completed-request and keyed service-draw hashes. F7 counts constrained candidate layouts. The historical source audit could not certify global row freshness, so these results are limited-provenance development evidence. Features, comparator families and metrics were registered before collection. Fitting code and hyperparameters were finalized after collection started, before outcome values were inspected. Ridge was then given the same per-node, per-function history features before fitting.

| Held-out model | Mean within-state Spearman | Mean selection regret | Worst selection regret |
| --- | ---: | ---: | ---: |
| Ranking-first Graph–Set | 0.342 | 2.537% | 8.541% |
| Graph–Set with mover history | 0.432 | 2.537% | 8.541% |
| Ridge with mover history | 0.693 | 2.537% | 8.541% |

All models selected the F7 candidate on each of the four held-out states. Graph–Set with history fell below the earlier 0.5 ranking threshold and Ridge had higher mean ranking correlation. All methods missed a candidate with 8.54% lower P99 in one state. The test consists of four rows and six candidates per state, so it cannot establish a general advantage or infer full policy P99. Each row recorded 15 queue samples, with 0, 3, 7 and 40 prior mover relocations respectively.

The 96 candidate replays consumed 1.88 summed worker-hours of replay elapsed time, excluding collection overhead and model fitting. The frozen manifest and per-row results are in `results/host-network/outcome-window-study/mover-history-study-v1/`. Candidate-generation, feature and model implementation are in `testbed/diag/mover_history_study.py` and `testbed/diag/mover_history_fit.py`.

## Balanced candidate follow-up

The earlier mover-history bank contained 80 alternatives. Measuring half the L1 replica-count difference from F7's target as a fraction of all replicas gave 4 small changes (at most 10%), 27 medium changes (above 10% through 30%) and 49 large changes (above 30%). Material P99 wins of at least 2% occurred 0/4, 0/27 and 7/49 times respectively. Material harms occurred 0/4, 9/27 and 24/49 times. These descriptive bands were chosen for the follow-up after inspecting this earlier bank. Counts are candidates, not independent traces.

The follow-up registered one independently generated feasible candidate in each of the three size bands for each of the same 16 saved states, plus the saved F7 branch. Random feasible transfers and swaps started from F7 independently for each band. All 48 new replays matched the saved arrival, completed-request and keyed-service-draw hashes. The 8/4/4 source-row split was reused, including previously inspected test states. Both the historical provenance and the prior inspection limit this to exploratory development evidence.

Across all 16 states, no new candidate reduced P99 by at least 2% against F7. The small, medium and large bands had 0/16, 4/16 and 9/16 material harms respectively. Their median P99 changes relative to F7 were approximately 0.00%, +0.91% and +5.13%. A single candidate per band cannot characterize all layouts at a given size.

| Model, 4 held-out rows | Mean within-state Spearman | Mean selection regret | Worst regret |
| --- | ---: | ---: | ---: |
| Graph–Set | 0.379 | 0.282% | 0.890% |
| Graph–Set with history | 0.379 | 0.282% | 0.890% |
| Ridge with history | 0.329 | 16.845% | 66.250% |

Regret compares each selected candidate with the best of only four replayed layouts in that state. Ridge's mean and worst regret include a single large mistake. The previous bank's 8.54% opportunity was not included in this bank, so this test does not show that either Graph–Set version learned to select it. Mean Graph–Set ranking remained below 0.5. The 48 new replays used 0.99 summed worker-hours of replay elapsed time. The frozen candidate manifest and results are in `results/host-network/outcome-window-study/balanced-placement-v1/`.

## Coordinated-exchange generator comparison

A registered comparison replayed three independently proposed 2–5 node block-MILP exchanges from F7's target on each of 16 previously consumed MapReduce states. The comparator was the three saved balanced-bank alternatives at the same state, with the same F7 reference, arrivals, completed-request IDs and keyed service draws. Per-function counts, capacity and coverage were enforced. No separate one-decision move budget was enforced. The proposed changes ranged from 4 to 78 replicas relative to the running layout.

The preregistered recurrence gate required at least three source rows other than motivating seed 25013 where the coordinated generator's best of three reduced P99 by at least 2% against F7 and at least 2% against the balanced generator's best of three. **One row qualified and the gate failed.** Seed 25008 improved by 3.57% against F7 and 3.31% against the balanced generator. Diagnostic seed 25013 improved by 3.47% and 4.02% respectively and was excluded from the recurrence count. On seed 25014, even the best of the coordinated candidates was 53.40% worse than F7. Across 48 candidates, two improved F7 by at least 2% and eleven were at least 2% worse.

The paired replays used 0.80 summed worker-hours of replay elapsed time. The finding is bounded by the fixed three-candidate budget, previously consumed source rows and historically limited provenance. Best-of-three selection uses hindsight. No Graph–Set or Ridge training was run because the registered recurrence gate did not pass. The registration, per-state outcomes and candidate layouts are in `results/host-network/outcome-window-study/coordinated-exchange-v1/`.
