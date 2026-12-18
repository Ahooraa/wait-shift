---
title: "Wiki Index"
type: synthesis
created: 2026-04-15
updated: 2026-12-17
status: review
author: llm
---

# Wiki index

As of: 2026-12-14

## Entities

_No entries yet._

## Concepts

_No entries yet._

## Sources

_No entries yet._

## Synthesis

_No entries yet._
- [[baseline-matrix]] — baselines to run, ablate or cite per mechanism, plus literature search record (24 Oct)
- [[independent-baselines-capw1]] — audit of the Graph-Aware, FaaSPR and HEFT ports against the papers, and the CAP-W1 independent-system protocol (5 Nov, draft)
- [[clusterless-baseline]] — pre-registration of an independent ClusterLess-style (deadline-aware, single-cluster) baseline CLU; why MPC and CLASP were not used (16 Nov, draft)
- [[learned-placement-engine]] — HSP placement studies and the Graph–Set Transformer router that replaces only F7 routing while retaining F7 sizing, layouts, re-layouts and request moves; training/evaluation plan and diagnostics (17–28 Nov, draft)
- [[completion-time-router]] — preregistration for a deterministic projected-completion router and a training-only Graph–Set correction, retaining F7's non-router components (29 Nov, draft)
- [[drl-graph-set-router]] — bounded MapReduce development study of a zero-initialized Graph–Set actor-critic trained with PPO to improve the completion-time router (7 Dec, draft)
- [[modrl-paper-adaptation-plan]] — MODRL-inspired online Graph–Set D3QN router; full MapReduce zero-head path parity passed and the bounded MLP comparison is registered (14 Dec).
- [[modrl-graph-set-mlp-mapreduce-pilot]] — frozen metadata-reserved MapReduce development comparison of Graph–Set D3QN, information-matched MLP, completion-time routing and F7 (14 Dec).
- [[modrl-paper-adaptation-review]] — independent review of the router plan and implementation, verified historical claims, completion-time parity reference, and unresolved validation/provenance decisions (14 Dec).
- [[modrl-zero-head-parity-results]] — four-workload fast-path parity plus full-neural ExCamera and MapReduce zero-head parity, direct same-state checks and scorer overhead (14 Dec).
- [[f7-queue-order-headroom]] — preregistered MapReduce test of F7 queue-order opportunities and paired workflow impact of a sibling-progress dispatch choice (30 Nov, draft)
- [[capacity-headroom-diagnostic]] — training-only comparison of F7's re-layout forecast with a trailing-history forecast, measuring queue growth and feasible capacity shortfalls (30 Nov, draft)
- [[f7-one-replica-release-capacity]] — registered saved-data screen for releasing one warm F7 replica at a scheduled re-layout, measured in CAP-W2 capacity-seconds (9 Dec, draft)
- [[f7-cumulative-release-policy]] — registered development test of up to twelve retained F7 replica releases with a fixed 180-second term and a P99 guard (9 Dec, draft)
- [[f7-cumulative-release-replication]] — metadata-reserved fresh ML/MapReduce replication of the frozen cumulative-release policy (9 Dec, draft)
- [[f7-cumulative-release-higher-budget]] — registered fresh comparison of 12 versus 24 cumulative replica holds under the same retention and P99 guard (9 Dec, draft)
- [[f7-cumulative-release-budget-attribution]] — saved-data audit of marginal release value, the MapReduce P99 miss, cold-start causes and count-floor evidence (9 Dec, draft)
- [[f7-churn-burst-adaptation-study]] — saved-data audit of burst coverage and per-release churn-label feasibility; stops at measurement repair (10 Dec)
- [[mixed-poisson-host-preference]] — closed mixed-Poisson coordination study; 0/24 scenarios had conflicting DAG-only preferred placements (10 Dec)
- [[sebs-scale-host-preference]] — SeBS-scale structural conflict check: 264/264 cells compatible across 24 capacity draws; registered gate failed and the tested coordination direction closed (11 Dec)
- [[f7-multi-workflow-burst-p99]] — Stage A/A.1 completed; Video-only admission-trigger study registered, while ML utilization and tail timing remain unidentifiable from saved records; Stage B on hold (11 Dec)
- [[f7-per-node-floor-selection]] — preregistered fixed-budget comparison of global and DAG/locality-aware per-node count-floor release ranking; six matched v2 windows and consumed-seed parity gate passed before outcome freeze (9 Dec)
- [[f7-per-node-floor-selection-results]] — matched 72-cell results, 493 validated same-state branches, workload gates and no transformer-selection gap (9 Dec)
- [[f7-per-node-floor-oracle-audit]] — exploratory fixed-bank outcome oracle; <1 pp headroom in sampled states and audit of the proposed count-floor comparison (10 Dec)
- [[f7-cooldown-reset-results]] — matched development comparison of clearing shuffle cooldowns after re-layout removes local capacity (3 Dec)
- [[f7-cooldown-reset-fresh-results]] — six fresh development traces comparing the frozen reset, existing conversion rule, and F7 (3 Dec)
- [[f7-cooldown-reset-gain-diagnosis]] — outcome-selected single-reset replays, P99 gains, donor harms and candidate signals (3 Dec)
- [[f7-reset-cross-workflow-results]] — matched cross-workflow reset study and same-state scorer replays (3 Dec)
- [[f7-replica-action-opportunity]] — registered cross-workflow study of one-replica actions at scheduled and intermediate decisions (3 Dec)
- [[f7-replica-action-results]] — completed 12-trace screen, P99 outcomes, action-coverage audit, and stop decision (3 Dec)
- [[f7-replica-action-timing-audit]] — sampled times, local exchange opportunities and changes in which workflows enter the tail (4 Dec)
- [[f7-replica-exchange-study]] — preregistered matched keep/remove/convert study at pressure-driven F7 decisions (4 Dec)
- [[f7-replica-exchange-study-v2]] — fresh matched keep/remove/convert study with anticipatory control states (4 Dec)
- [[f7-replica-exchange-study-v2-corrected]] — corrective fresh-trace rerun after fixing task-to-node capture (4 Dec)
- [[f7-replica-exchange-study-v2-corrected-results]] — matched full-run P99 and cross-host results (4 Dec)
- [[f7-paired-location-replay]] — preregistered same-state single-versus-paired donor conversions on fresh ExCamera and MapReduce traces (4 Dec)
- [[f7-paired-location-replay-results]] — matched full-run P99, traffic diagnostics, pair incidence and stop decision for ExCamera and MapReduce (4 Dec)
- [[f7-gated-twelve-trace-analysis]] — per-trace queue tails, moves and conversion counts, with timing and sequence evidence from the separate replication (4 Dec)
- [[f7-gated-trajectory-capture]] — training-only matched trajectory capture of local demand, donor pressure, conversions and re-layouts (4 Dec)
- [[f7-gated-trajectory-results]] — matched fresh MapReduce tail, node, donor and conversion-timing findings (4 Dec)
- [[f7-conversion-simple-scorer]] — frozen, matched keep-versus-convert development test of recipient pressure, donor pressure and re-layout timing (4 Dec)
- [[f7-conversion-simple-scorer-results]] — matched action ranking, donor costs, and timing-rule limitation on four fresh MapReduce traces (4 Dec)
- [[f7-conversion-three-case-diagnosis]] — outcome-selected tracing of three material conversion replays and their subsequent workflows (4 Dec)
- [[f7-timing-aware-conversion]] — preregistered past-only, minimum-lifetime conversion scorer with matched full-workflow replays and a conditional short-sequence stage (4 Dec)
- [[f7-timing-aware-conversion-results]] — matched action results and seed 2390 workflow diagnosis
- [[f7-task-move-vs-convert]] — preregistered F7 mover-callback comparison of native action, task relocation, and local donor conversion (6 Dec)
- [[f7-task-move-vs-convert-results]] — matched Stage-4 task-move and local-conversion outcomes on four fresh MapReduce traces; registered move gate stopped before Stage 5 (7 Dec)
- [[f7-placement-locality-bounded-analysis]] — saved-data placement audit with ExCamera and ML diagnostics plus 46 archived Video/MapReduce same-state branches and paired P99 results (7 Dec)
- [[drl-graph-set-router-results]] — frozen MapReduce development check of a zero-parity Graph–Set PPO router; passed parity but stopped at the preregistered P99-gain gate (7 Dec)
- [[hsp-count-matched-ml-placement]] — reused-seed ML comparison isolating placement by fixing every re-layout's per-function counts to F7's realized schedule (7 Dec)
- [[count-matched-action-interface]] — feasibility and coverage audit of count-preserving placement actions on saved ML layouts (7 Dec)
- [[count-matched-action-replay]] — preregistered fresh ML matched replays of a fixed bank of feasible placement actions (7 Dec)
- [[f7-shuffle-convergence-early-warning]] — fresh, observer-only validation of predicted shuffle arrivals and donor pressure before any conversion decision or transformer training
- [[f7-shuffle-convergence-early-warning-results]] — four fresh traces passed parity but failed the donor-precision gate; no conversion rule or model advanced
- [[f7-shuffle-destination-audit]] — exact callback-time route lineage on consumed traces; 121/271 donor task routes changed through F7 late binding, with a saved-snapshot consistency caveat
- [[f7-shuffle-route-aware-preregistration]] — preregistered fresh validation of a past-only preview of F7's selected destination before any conversion study
- [[f7-shuffle-route-aware-results]] — matched route lineage on four fresh traces; late-binding preview hit 70.9%, but the timing warning predicted only early arrivals and did not justify an action study
- [[f7-donor-swap]] — preregistered MapReduce counterfactual for event-triggered, count-preserving idle-donor conversions under F7 (30 Nov, draft)
- [[transformer-opportunity-review]] — evidence review and ranked options for a measurable Graph–Set contribution after the F7 diagnostics (1 Dec)
- [[excamera-host1-relayout]] — preregistered ExCamera HOST-1 test of a small feasible layout bank and feature-only scorer, with F7's router and mover held fixed (1 Dec)
- [[faaspr-paper-setting]] — FROZEN-3 against FaaSPR under FaaSPR's own evaluation setting (8 servers, 402 GB, one workflow): protocol (6 Nov, draft)
- [[problem-scope]] — fixed problem scope: runtime placement/re-placement under externally-sized, heterogeneous containers, with resource and network contention (27 Oct)
- [[heterogeneous-container-sizes]] — audit of the uniform-slot assumption, profile-derived container weights, and where the code was changed or guarded (2 Nov)
- [[testbed-preregistration]] — DRAFT pre-registration of the four-laptop testbed experiment (G6): systems, per-application loads, seeds, run protocol, analysis, stopping rule; decisions open for the freeze (12 Nov)

- [[router-mover-interaction]] — training-trace diagnostic for frozen Graph–Set routing with and without periodic request moves.
- [[excamera-p99-only-relayout]] — preregistered P99-only ExCamera HOST-1 re-layout study with fresh metadata-reserved training and validation traces (1 Dec)
- [[f7-workflow-aware-donor-selection]] — preregistered MapReduce test of whether active-workflow demand can make F7's idle-donor conversions improve P99 before Graph–Set training (1 Dec)
- [[f7-node-join-capacity]] — fresh MapReduce development study of a node-local join-pressure donor predictor against F7 (1 Dec)
- [[f7-node-join-guard]] — preregistered fresh MapReduce test of a donor-capacity guard on join-pressure conversions (1 Dec)
- [[f7-node-join-bottleneck-gate]] — fresh MapReduce test of gating join conversions on cluster-wide projected workload pressure (2 Dec)
- [[f7-node-join-bottleneck-gate-results]] — matched 12-trace results for the registered cluster-bottleneck gate study (2 Dec)
- [[f7-conversion-replication-replays]] — preregistered replication and same-state conversion replays measuring whole-workflow and per-function costs (2 Dec)
- [[f7-accepted-conversion-replays]] — descriptive convert-versus-keep replays of all conversions actually accepted on consumed training traces (2 Dec)

- [[host1-locality-fresh-comparison]] — preregistered HOST-1 locality-scoring comparison; execution stopped at the candidate-generator integrity gate (7 Dec)
- [[host1-locality-fresh-comparison-v2]] — corrected candidate-generator comparison on fresh seeds; 36 cells complete, registered family stopped (8 Dec)
- [[host1-routing-aware-locality-next-study]] — preregistered Video-first HOST-1 candidate-bank comparison with a +5% P99 guard and fresh seeds 456–461 (8 Dec)
- [[host1-routing-aware-locality-corrected]] — corrected routing-aware candidate registration and audit
- [[host1-routing-aware-locality-corrected-results]] — matched results for corrected routing-aware candidate study
- [[host1-video-later-relayout-capture-v2]] — corrected, parity-checked HOST-1 Video capture of actual delivered handoffs at later F7 re-layout callbacks (9 Dec)
- [[host1-video-later-relayout-capture-v2-results]] — corrected actual-delivery capture; 12/12 parity passed, later-callback recurrence failed at medium demand, closing this variant (9 Dec)

- [[frozen-placement-score-ablation]] — four-workflow frozen placement comparison and learned-score ablation.
- [[outcome-supervised-layout-selector]] — preregistered final development test of an outcome-trained Graph–Set selector over count-matched F7 placement candidates.
- [[outcome-supervised-window-study]] — outcome-supervised Graph–Set placement comparison, closed shuffle guard, and cross-workload check closing the post-hoc score-spread gate.
- [[seven-controller-comparison]] — matched outcome-trained Graph–Set comparison with native baselines.
- [[graph-set-joint-wins]] — joint wins against F7 and Ridge, first re-layout opportunities and checkpoint selection.
- [[graph-set-relative-regret]] — grouped comparison of equal-workload relative regret, seconds-based selection and Ridge.
- [[graph-set-choice-audit]] — frequency of F7-only decisions, selected alternatives and identical full runs.
- [[independent-placement-check]] — forcing disagreement in saved banks and verifying independent node assignment across four workloads.
- [[independent-placement-headroom]] — count-matched four-workload replay of independent layouts against F7 and a simple allocator; the recurring extra-choice gate stopped training (16 Dec).
- [[block-sa-surrogate-test]] — Stage 0 inventory and repeatability checks for the proposed block-SA surrogate study.
- [[f7-four-workflow-forecast-headroom]] — readiness forecast study, initially scoped to MapReduce and ExCamera; mixed-workflow extension is conditional.

- [[coverage-aware-placement]] — independent generator and completed Stage 4 replays
- [[coverage-placement-diagnosis]] — exploratory audit of missed gains, feasible swaps and score errors
- [[placement-exchange-mechanisms]] — parity-checked task and queue traces for six placement states
- [[exchange-scorer-comparison]] — simple downstream-aware scorer on matched saved states
- [[exchange-score-components]] — post-hoc scoring components and sensitivity checks
- [[route-exchange-scorer]] — route-aware fluid scorer and saved-history calibration
- [[placement-availability-check]] — parity-checked in-flight and replica-state capture with node-level forecast errors
- [[observed-exchange-scorer]] — consumed-state integration of incoming and replica observations
- [[balanced-exchange-accounting]] — in-flight accounting correction and parity-checked queue-flow diagnosis
- [[placement-scorer-two-tests]] — saved-data scorer failure, procedural deviation and closure recommendation
- [[placement-progress-instrumentation]] — DAG progress, queue and capacity capture with four-workload parity
- [[saved-readiness-layout-ranking]] — matched ranking results, later ML replica packing and ExCamera critical task timing
- [[packing-critical-path]] — four-workload check of capacity previews, candidate routing and critical paths on 29 saved decisions
- [[transient-congestion]] — saved-progress queue forecasts and placement comparison across four workloads
- [[first-relayout-opportunity-audit]] — saved first-decision opportunity screen across four workloads
- [[first-relayout-selector-audit]] — frozen Ridge and Graph–Set choices on first-decision banks
- [[first-relayout-score-diagnosis]] — frozen MapReduce candidate scores and limits of the diagnosis
- [[feature-matched-ranking-study]] — bounded source-row-separated Graph–Set and Ridge ranking comparison
- [[feature-matched-ranking-results]] — exploratory results of the feature-matched ranking test
- [[feature-matched-regression-audit]] — training regression decomposition and Ridge reconciliation
- [[feature-matched-fresh-ranking-registration]] — frozen conditional fresh-row comparison protocol
- [[feature-matched-harm-penalty]] — fixed harm-weighted ranking experiment and training-gate result
- [[feature-matched-fresh-ranking-results]] — exploratory 12-row comparison with a passed frequency gate and adverse aggregate P99
- [[placement-abstention-test]] — exploratory score-margin calibration gate and abstention decision
- [[placement-xgboost]] — bounded boosted-tree comparison against the original Ridge on saved placement banks
- [[placement-harm-feasibility]] — source-row-separated logistic harm classification on saved MapReduce banks
- [[placement-risk-features]] — static downstream and capacity exposure features for harm prediction
- [[placement-risk-validation]] — separate-row validation of frozen placement risk classifiers
- [[placement-risk-diagnosis]] — why the placement veto failed and how donor warnings trade off safety against useful layouts
- [[placement-exchange-ranking]] — matched-size donor and recipient ranking on saved states
- [[matched-exchanges]] — six paired exchange states yielded no material wins or catastrophic losses
- [[matched-exchange-audit]] — corrected donor accounting, broader equal-size exchanges and saved ranking evidence
- [[matched-structural-replay]] — matched broad exchanges and fixed structural score results
- [[congestion-branch-trace]] — full-run congestion and workflow paths in matched placement branches
- [[shuffle-capacity-predictor]] — source-row evaluation of incoming shuffle pressure
- [[route-shuffle-capacity]] — time-dependent shuffle projection and selection results
- [[shuffle-routing-diagnostic]] — paired admission routing test under unequal shuffle replica counts
- [[capacity-aware-routing-validation]] — independent synthetic validation and bounded placement headroom
- [[capacity-aware-placement-budget-study]] — preregistered fixed-budget placement headroom comparison
- [[capacity-aware-placement-budget-results]] — matched P99 and scorer results for fixed-budget exchanges
