---
title: "Corrected fresh HOST-1 locality-scoring comparison"
type: synthesis
created: 2026-12-07
updated: 2026-12-08
status: review
author: llm
---

# Corrected fresh HOST-1 locality-scoring comparison

## Registration status

Registered before opening outcomes for the reserved traces. This is a development comparison of the corrected, frozen candidate generator and the already-frozen feature-only and Graph–Set scorers. It is not formal evaluation. **No v2 outcome run has started.** The failed v1 remains closed and unchanged; this protocol uses new seed IDs.

## Question and hypothesis

For fresh MapReduce traces, can either frozen scorer choose a generated layout that lowers cross-physical-host MB per completed workflow relative to F7 while keeping full-run arrival-to-completion P99 within 2% of matched F7? Video is a replication workload. Graph–Set must also demonstrate a traffic improvement over the frozen feature-only scorer to show added value.

The hypothesis and criteria are carried forward unchanged from [[host1-locality-fresh-comparison]]. This registration changes only the candidate-generator postcondition handling and the reserved development seeds.

## Fresh-trace reservation

Seeds **450–455** are reserved for both workloads at low, medium and high demand (36 workload × seed × demand cells). Selection used only result filenames and seed fields in reservation/manifest metadata under `results/` and `~/testbed-results/`; no outcome metrics or candidate labels were read. The scan found no prior filename or reservation/manifest entry for any selected seed. Seeds 434–439 from v1 and neighboring used IDs 440–448 are excluded, as are pilot seeds 421–423, exploratory seeds 424–426 and formal held-out seeds 7–10. The exact record is `results/host-network/host1-locality-fresh-comparison-v2/trace-reservation.json`.

## Frozen inputs and corrected generator behavior

The feature-only and Graph–Set checkpoints, their feature/scoring code, HOST-1 profile, scenario builder, replay/capture code and relevant F7/simulator sources are frozen by SHA-256 in the reservation record. The v2 runner checks these hashes, including its own, before any cell can run. No retraining, fine-tuning, threshold changes or architecture search is allowed.

The v2 generator preserves the v1 candidate objective, pair selection, MILP limits, capacity/count constraints and overlap threshold. The only correction is safe handling of a solver layout that passes feasibility checks but misses the required overlap postcondition: reject that candidate slot and record `postcondition_rejected` with the achieved and required overlap. It contributes no layout. The explicit F7 candidate remains available. If all generated alternatives are rejected, the cell is still run with F7 as the only layout; this is reported as no generated alternative, not as scorer success. No threshold relaxation, alternative candidate family or trace substitution is permitted. Nonintegral layouts, capacity/count failures, frozen-input mismatches or replay-integrity errors remain hard failures and stop the affected batch; preserve the failure and do not replace it.

The generator is decision-time only: it uses the captured observation and its stored past-rate workflow/edge features. Future arrivals, future service durations, realized cross-host MB, outcome P99 and post-decision queues are excluded from candidate generation and scoring.

## Matched full-run comparison

Each of the 36 cells compares F7, the feature-only-selected layout and the Graph–Set-selected layout. Generate and save the candidate bank before launching any outcome branch. Apply a selected candidate at the same first scheduled re-layout decision as v1; after that point, F7 routing, sizing, mover, lifecycle and later scheduled re-layouts continue normally. If scorers select an identical layout, simulate it once and record the shared choice. Reuse an F7 control only after validating the arrival hash, captured decision prefix, initial layout, keyed task-duration stream and completion cohort; otherwise run a matched F7 control.

Use HOST-1, CAP-W2 and the existing low/medium/high construction. Pair arms by seed, arrivals and keyed service draws. A valid cell requires identical prefix and arrival hashes, feasible exact-count layouts, matching completed request cohorts and complete results. The per-cell runtime limit is 45 minutes. Keep partial artifacts for failures. A rejected candidate is recorded and never substituted with another state.

## Outcomes and analysis

**Primary outcome:** cross-physical-host MB per completed workflow. Report absolute values and paired changes from F7 for each trace and demand level; summarize equal-weight trace-level paired effects with a paired seed bootstrap 95% interval. Independent seed is the uncertainty unit; the three demand levels and candidates are not treated as independent traces.

**Hard guard:** every selected alternative must have full-run P99 no greater than 1.02× matched F7 P99. Report each cell's guard result and every violation. Also report mean/P50/P99 in seconds, completions, same-host and same-node MB, relocation MB, request moves, candidate rejection/no-alternative frequency, selection and fallback rates, decision overhead, and selected layout ID. MapReduce is primary; Video is separately reported and cannot offset a MapReduce guard failure.

Compare Graph–Set with feature-only using paired trace-level cross-host MB/workflow and the same P99 guard. Preserve no-op and no-candidate cells in the registered denominator; identify them explicitly. Do not select among seeds, demand levels, candidate families or scoring thresholds after outcomes are opened.

## Stop and decision rule

Stop at any arrivals/prefix/duration-stream mismatch, invalid layout, completed-cohort mismatch, frozen-checksum failure, or other generator/replay exception. Save the failed cell and report it without substitution. A `postcondition_rejected` candidate is the one registered recoverable condition and does not stop that cell.

- **Advance to a larger preregistered study:** Graph–Set alternatives satisfy the realized P99 guard on all six MapReduce seeds, reduce mean cross-host MB/workflow versus F7, and outperform feature-only on that outcome with a paired 95% seed-bootstrap interval below zero. Video must have no P99-guard violation; report its traffic result as replication evidence.
- **Report the simple scorer:** feature-only satisfies the MapReduce guard and reduces cross-host transfer, while Graph–Set does not improve on it.
- **Stop this candidate/scoring family:** neither scorer reduces MapReduce cross-host transfer under the guard, or the selected alternatives repeatedly violate the guard. If estimates remain imprecise, report inconclusive and do not tune on these consumed seeds.

This is a gate for the frozen candidate/scorer family only; it is not a general claim about Graph–Set placement.

## Evidence base

The v1 stop and its 30 completed cells are recorded in [[host1-locality-fresh-comparison]]. The v2 change addresses only its recorded post-solve overlap-postcondition failure. Frozen artifacts, seed-selection audit and launch status are in the reservation JSON.

## Execution and result (8 Dec 2026)

All 36 registered cells completed on the hub; the three remote laptops were unreachable at launch. There were no failed cells and every saved cell passed the recorded prefix, arrival and complete-cohort checks. The three arms deduplicated to 77 full simulator runs. Across 144 generator attempts, 117 candidate layouts were emitted and 27 attempts fell back before producing a candidate; the new `postcondition_rejected` path was not triggered. Thus v2 completed cleanly, but did not exercise the exact numerical postcondition failure that stopped v1.

| Workload | Arm | Mean cross-host MB/completion | Mean of cell P99 (s) | P99 guard passes | Selected layout differs from F7 |
|---|---:|---:|---:|---:|---:|
| MapReduce | F7 | 0.002851 | 1.322 | baseline | — |
| MapReduce | Feature-only | 0.002851 | 1.322 | 18/18 | 0/18 |
| MapReduce | Graph–Set | 0.002907 | 1.331 | 17/18 | 18/18 |
| Video | F7 | 4.269183 | 44.410 | baseline | — |
| Video | Feature-only | 4.203137 | 44.390 | 17/18 | 16/18 |
| Video | Graph–Set | 4.285182 | 44.444 | 17/18 | 14/18 |

The paired seed bootstrap used the six seeds as independent units and averaged the three demand-level differences within each seed. MapReduce Graph–Set minus F7 was **+0.000056 MB/completion** (95% interval −0.000092 to +0.000211); Graph–Set minus feature-only was also +0.000056 (−0.000092 to +0.000213). Feature-only exactly retained F7 on all 18 MapReduce cells. Neither scorer demonstrated a MapReduce traffic reduction. Video feature-only minus F7 was −0.0660 MB/completion (−0.5582 to +0.4373), while Graph–Set minus F7 was +0.0160 (−0.2802 to +0.3856); both intervals span zero.

The P99 guard failed once for MapReduce Graph–Set (`660.map-reduce.s452.medium`: 1.497 s versus F7's 1.230 s), and once for each Video scorer (`650.vid.s451.medium`: 27.508 s versus 26.955 s). These cell-level violations are retained; they are not averaged away. The table's P99 column is the arithmetic mean of per-cell P99 values, included only as a descriptive diagnostic.

**Registered decision: STOP this candidate/scoring family.** The feature scorer makes no MapReduce change; Graph–Set changes every MapReduce layout but raises mean cross-host MB/completion and misses the P99 guard once. Video effects are mixed and imprecise, with a guard violation for both selectors. The corrected generator allowed the batch to complete, but these results do not support advancing this frozen candidate bank or training another scorer on it. Raw cell-arm values, seed-level aggregates and the reproducible analysis are in `results/host-network/host1-locality-fresh-comparison-v2/cell-arm-raw.csv`, `seed-level-summary.csv` and `analysis-summary.json`; script: `output/data-analysis/host1_locality_v2_summary.py`.
