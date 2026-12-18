---
title: "Outcome-supervised placement with window-separated development traces"
type: synthesis
created: 2026-12-12
updated: 2026-12-13
status: review
author: llm
---

# Outcome-supervised placement with window-separated development traces

## Registration before outcomes

This exploratory study supersedes the closed row-disjoint proposal [[outcome-supervised-layout-selector]] with the user's explicitly requested window-level separation. It does not claim independent Azure source series or use formal held-out seeds 7–10. The research question is whether a graph-and-set transformer, trained from scratch on matched simulated P99 outcomes, can select feasible scheduled placement layouts as well as or better than a linear scorer and F7. It is not trained to imitate F7. F7 supplies count targets and the surrounding sizing, routing, mover, lifecycle and scheduled re-layout. Each selector owns its choice among the same deterministic candidate bank; F7's own proposal is a candidate.

Use the metadata-only 24/8/8 v2 window manifest at `output/data-analysis/outcome-supervised-layout-v2/split-manifest.json`, SHA-256 `77e39739287b23aea91ccb9e2f5c776ea05d0aee61af45b8554a045fa6ffaa87`. The v2 split was retired under the more restrictive row-level rule, before outcomes were opened; this new study uses it under the explicitly relaxed window-level rule. Its 40 windows have distinct rows internally and have not been used for this study; the original metadata scan excluded known prior source-window starts within 60 minutes and used seeds 7–10 only as exclusions. A separate check verifies no overlap with their reconstructed 16/18-minute holdout windows. Historical provenance is incomplete: some prior outcomes lack window metadata, so disjointness from every past outcome cannot be proven. The four workloads share source windows and therefore do not create independent traces. Report this limitation next to all results.

Primary workload MapReduce; Video, ML and ExCamera reported separately. Use HOST-1, CAP-W2, 10 logical nodes, 900 s measured arrivals, 60 s warm-up (180 s ExCamera), and demand labels low/medium/high as in the manifest and existing `host1_outcome_labels.make_scenario`. Its multiplier is applied to the capped rho=0.5 rate series; do not describe the resulting effective load as exactly 0.25/0.5/0.75. Training uses 24 windows (8 per demand), validation 8 windows (3/3/2), evaluation 8 medium-demand windows. For each training/validation trajectory sample scheduled callbacks at 12, 192, 432, 672 s; report missing callbacks. Capture only information observable before the decision. For each callback compare F7's proposed layout and up to three deterministic count-preserving locality, queue-pressure, and combined layouts from `host1_outcome_labels.candidate_coefficients` and `host1_joint_retention.solve_layout`. Enforce weighted capacity, coverage, target counts and exactly the same addition/removal count as F7, with duplicates removed. Record any time-limited solve, discard incomplete solver outcomes, and record failed states without substitution.

Replay one candidate per branch from the identical prefix, with matched arrivals and keyed durations and later F7 mover and re-layout active. Labels are candidate full-run arrival-to-completion P99 minus native F7 full-run P99, normalized by native P99 for learning. Require native F7 event-hash, completion count, measured metrics and applied layout parity on an already consumed engineering trace, and validate candidate feasibility. For each replay require prefix and state identity, matching arrivals and completion cohort; stop on integrity failure. Report matched P99 seconds, opportunities and candidate duplicates; no opportunity gate prevents training, because the user requested training and full comparisons. Keep feature inputs separate from future results and verify that no future service draws, arrivals, realized traffic or outcomes enter features.

Engineering amendment before new-window outcomes: reconstruct and replay the F7 proposal at each sampled callback, and require each control to match an independently run native reference's event hash, cohort hash and metrics. The preflight also reruns the first proposal. This adds up to five extra native F7 full-run equivalents per workload/window relative to the earlier estimate, in return for a separate integrity check at every state. Capture request IDs for cohort comparison and require post-controller applied function counts to match the F7 control in every candidate branch; if not, stop the affected state rather than treating the comparison as count-matched.

Train Graph–Set from random initialization with the existing graph/set feature adapter; fit a regularized linear model on the same banks and labels. Fixed recipe: 80 epochs, AdamW learning rate 0.0003, weight decay 0.001, gradient clip 1, three initialization seeds 17/29/43, Huber regression on normalized P99 delta plus 0.25 pairwise softplus ranking loss for pairs separated by ≥0.5% of baseline P99. Ridge alpha 10. Standardize with training-only statistics. Balance contributions per source window. Validate selection regret and select checkpoint and epoch using validation only, tie-breaking by earlier epoch then smaller initialization seed. Freeze both models, feature pipeline, candidate builder, ties and code hashes before final evaluation. At inference choose the lowest predicted P99 change; ties select F7 then fixed candidate order.

Compare F7, simple scorer and Graph–Set at every scheduled callback from each policy's own current state on each evaluation window, matching external arrivals, initial layout and keyed task-duration draws. Report P99 seconds and per-trace changes, paired geometric-mean ratios, completion counts, candidate and no-op frequency, realized counts, reconfigurations, moved requests, cross-host MB per completion and elapsed decision time. Graph–Set contribution requires ≥2% geometric-mean P99 gain over Ridge and improvement on at least 6/8 traces per workload. Near F7 means geometric-mean ratio ≤1.05, with each regression above 5% reported. Differences between 1% and 2% or failure of recurrence remain descriptive. Do not claim generality beyond these four workloads and scenarios.

No final-development outcome may be opened until models and policy are frozen. Stop cells after 45 minutes, retain errors and incomplete cases, and do not silently substitute traces. The old row-disjoint study remains closed; this is a distinct, less strict exploratory study.

## Evidence base

[[frozen-placement-score-ablation]] and [[learned-placement-engine]] record the earlier imitation-trained model, score ablation and limitations. [[outcome-supervised-layout-selector]] documents why the stronger source-row-disjoint design could not be verified.

## What stays open

Window separation cannot establish independence from historical outcomes whose source windows were not recorded. Generalization to unseen source rows, workloads, and physical deployments remains untested.

## Search failure and the permitted single-cell repair (12 Dec 2026)

The failed MapReduce seed 12185 Graph–Set cell exposed a solver error, not a bad feasibility rule. SciPy/HiGHS 1.13 returned status `optimal` while violating its variable lower bounds and the MILP sign constraints when presolve was enabled; the resulting allocation changed three replicas relative to the live layout although the model constrained it to one. The independent layout checker correctly rejected it. On the exact saved state, disabling presolve returned a feasible layout; the solver now also checks its returned vector against variable bounds and all linear constraints before rounding. Only the single failed cell was rerun, using the same frozen checkpoint and seed, with this solver-integrity fix. Its saved P99 is 1.335194 s; arrival and completion-cohort hashes match its F7 and Ridge arms. The other 95 cells and both models were not changed. The repaired solver source hash is recorded in that cell's `integrity_repair` metadata. This is a narrow post-freeze validity repair; the evaluation is exploratory and the changed solver means its result should not be represented as a bit-for-bit frozen-code evaluation.

## Final development comparison

Training and validation collection completed (96 trajectories, 384 decision banks; 32 trajectories, 128 banks). All 96 final cells now have paired arrival and completion-cohort hashes. Entries are arithmetic means of the eight per-trace P99 values; ratios are geometric means of paired per-trace ratios. Exact per-trace values are in `results/host-network/outcome-window-study/evaluation-per-seed.csv`.

| Workload | F7 mean P99 (s) | Ridge mean P99 (s) | Graph–Set mean P99 (s) | Graph–Set / F7 geometric ratio | Graph–Set / Ridge geometric ratio | Wins vs Ridge / 8 | Registered Graph–Set contribution gate |
|---|---:|---:|---:|---:|---:|---:|---|
| Video | 29.8740 | 30.2231 | 30.2093 | 1.0081 | 0.9981 | 6 | Fail: gain below 2% |
| MapReduce | 1.2575 | 1.3178 | 1.2417 | 0.9886 | 0.9647 | 3 | Fail: fewer than 6/8 wins |
| ExCamera | 85.7210 | 85.4471 | 85.5693 | 0.9969 | 1.0005 | 3 | Fail |
| ML | 0.7765 | 0.7731 | 0.7760 | 0.9993 | 1.0034 | 4 | Fail |

**MapReduce aggregate result:** Graph–Set P99 (1.2417 s) is lower than both Ridge (1.3178 s; 3.53% lower by paired geometric mean) and F7 (1.2575 s). It is below F7 on five of eight traces by strict sign; with the descriptive ±1% near-tie band, this is three substantive wins, two near-tie wins, two near-tie losses and one substantive loss. Graph–Set beats Ridge on only 3/8 traces, so it fails the registered consistency gate. This is a variance-limited aggregate advantage, not a reliable transformer gain.

On MapReduce, Graph–Set improves the geometric mean over Ridge by 3.53%, so it clears the magnitude part of the test; it wins on only 3/8 traces, so it fails the registered recurrence requirement and does not establish a reliable transformer contribution. It is 1.14% better than F7 by geometric mean on MapReduce and is within the registered 5% workload-level tolerance for F7 across all four workloads. Per-trace regressions still occur: the largest Graph–Set/F7 ratios are 1.105 for Video, 1.057 for MapReduce, 1.026 for ExCamera, and 1.041 for ML. This is near-F7 performance at workload aggregate level, not a general improvement over F7 or Ridge.

## Candidate opportunity in training windows

An opportunity is a non-F7 candidate with full-run P99 at least 2% below the F7 candidate in the same decision bank. Count a training window once if any of its four sampled states has such a candidate; count decision states separately. This describes available labels and was not a stop rule for the completed training.

| Workload | Windows with ≥2% better candidate / 24 | Decision states with ≥2% better candidate / 96 | Windows with a later-re-layout opportunity |
|---|---:|---:|---:|
| MapReduce | 13 | 15 | 3 |
| Video | 6 | 6 | 1 |
| ExCamera | 9 | 10 | 1 |
| ML | 4 | 4 | 0 |

MapReduce meets the stated descriptive opportunity threshold of at least 8/24 windows and has three windows with qualifying later-re-layout opportunities. Thus, the bank contains a learning opportunity; the main remaining question is whether a broader search can expose useful alternatives consistently and whether observable features can rank them. Later states with only the F7 proposal are evidence that the frozen generator returned no distinct candidate there, not evidence that the feasible space is empty.

## Bounded search probe: frozen design

Use only already-consumed MapReduce training states where the frozen candidate bank contains only F7. Select five distinct source windows by a frozen rule: two low-demand, two medium-demand, one high-demand; within each demand stratum, choose the lowest seed not already selected and use that window's earliest later-re-layout F7-only callback. The selected states are low `(12104, d12)` and `(12111, d4)`, medium `(12101, d4)` and `(12108, d4)`, high `(12102, d4)`. Run two search arms from each state with 12 unique full-simulator candidate replays per arm (120 candidate replays maximum; F7 P99 is already stored). Arm A starts at F7's proposal. Arm B starts two independent MILP-generated random feasible layouts, six evaluations per chain including its start. Each subsequent proposal selects 2–5 nodes and reassigns multiple replicas within that block by a random linear MILP objective, preserving the block's per-function totals; a random full-layout MILP creates Arm B's starts. A proposal must be distinct from every prior layout in that arm/state. The optimizer uses a 3 s limit, presolve off, and independent bounds/capacity/count checks. Annealing accepts any P99 improvement and accepts a worse candidate with probability `exp(-ΔP99/T)`; `T0=0.05×F7 P99`, temperature multiplies by 0.8 after each candidate, and after three candidates without a new best it reheats to at least `0.5×T0`. Stop an arm if 100 proposal attempts cannot produce a new feasible layout. The replay objective is full-run P99 from workflow arrivals. All candidates preserve F7's replica counts, weighted node capacity and coverage; there is no additional move-count cap because F7's `cap` is `None`. Record changes from the current layout and F7 proposal as costs/diagnostics. Use common arrivals, keyed service draws and saved decision prefixes. Search outputs are exploratory training-state outcomes; no model is fit from this probe and no formal evaluation window is opened.

Interpretation: a repeated ≥2% P99 gain in Arm A is actionable single-re-layout headroom; gains only in Arm B indicate sensitivity to initialization and do not by themselves establish that F7 is a local optimum. No gain means only that this budgeted search found no improvement on these five states, not that F7 is globally or near-globally optimal. A follow-on scorer study would require separate registration and fresh development windows.

The probe manifest is `results/host-network/outcome-window-study/search-probe/freeze.json` (SHA-256 `c6c2982395b1a9de6220c396606f76e3e4038075fbcc47c090a7f992a9a49fa1`). Solver preflight checked 20 distinct block/global-start proposals across all five states; it ran zero simulator branches. The final probe used 120/120 candidate replays and 1.292 CPU-hours. Every layout passed count, weighted-capacity and coverage checks; every branch matched its saved arrival stream, completed the full cohort, and applied the proposed layout at the sampled callback. Exact best outcomes are in `results/host-network/outcome-window-study/search-probe/best-by-state.csv`; all candidate-level records are in the adjacent JSON files.

| Demand | Seed / callback | F7 P99 (s) | F7-start search best P99 (s) | Change | Replicas reassigned from F7 | Exchanges from current | Diverse-start search best P99 (s) | Change | Replicas reassigned from F7 | Exchanges from current |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Low | 12104 / 672 s | 1.1740 | 1.1668 | −0.61% | 50.3% | 79 | 1.1669 | −0.61% | 51.6% | 81 |
| Low | 12111 / 192 s | 1.1780 | 1.1656 | −1.06% | 55.0% | 71 | 1.1657 | −1.05% | 56.6% | 73 |
| Medium | 12101 / 192 s | 1.4067 | 1.2943 | −7.99% | 33.9% | 43 | 1.2058 | −14.28% | 59.1% | 75 |
| Medium | 12108 / 192 s | 1.2565 | 1.1964 | −4.79% | 43.4% | 65 | 1.1850 | −5.69% | 51.3% | 77 |
| High | 12102 / 192 s | 1.3968 | 1.3374 | −4.25% | 37.0% | 51 | 1.1931 | −14.59% | 53.6% | 74 |

Both arms found at least 2% lower P99 in the same three of five selected states (two medium, one high). The F7-start arm therefore found actionable improvements within one scheduled re-layout at those states; the frozen small candidate bank had shown only F7 there. Diverse starts found larger gains in all three, especially at medium/high demand. This is evidence that the earlier generator was too narrow in these sampled states and that better layouts exist in the tested feasible space. It does not estimate how often the gains occur across traces: the five states were selected because the old bank had no alternative, and each “best” is selected from 12 outcomes.

The layouts preserve replica counts but reassign 34–59% of replicas relative to F7; each changes 43–81 replica assignments from the current layout. F7's code has no per-re-layout change cap, so these changes are feasible under its configured policy, and the simulator applied them while modeling cold starts, moves and later F7 re-layouts. This does not measure real controller wall time or establish that such high churn is desirable in deployment. The result supports collecting broader search-generated P99 labels; it does not yet show that Ridge or Graph–Set can identify the winning layouts online. Do not call F7 globally optimal or globally suboptimal from this bounded sample.

## Saved-data gates before any broader collection

No new simulator outcomes were run for these gates. The three checks use the saved search probe, training banks and the already-completed eight-trace MapReduce evaluation.

### G1 — Churn and one-decision reachability

The restricted outcome-supervised candidate rule preserves the F7 proposal's total additions and removals across node-function assignments relative to the current layout. The probe preserved total per-function counts, capacity and coverage, but its search generator did not enforce that equal-change constraint. Its winning layouts therefore need to be distinguished from layouts admissible under the restricted comparison.

| State | Demand | F7 equal-change allowance (add/remove) | F7-start winner: replica assignments changed | Diverse-start winner: replica assignments changed | Applied at one callback? |
|---|---|---:|---:|---:|---|
| 12104 / d12 | Low | 0 / 0 | 79 | 81 | Yes |
| 12111 / d4 | Low | 0 / 0 | 71 | 73 | Yes |
| 12101 / d4 | Medium | 0 / 0 | 43 | 75 | Yes |
| 12108 / d4 | Medium | 1 / 1 | 65 | 77 | Yes |
| 12102 / d4 | High | 0 / 0 | 51 | 74 | Yes |

The winning layouts are **not admissible under the study's equal-change rule**: they make 43–81 replica reassignments where F7's matching allowance is zero or one. They do **not** require multi-step planning in the simulator: each was applied as one complete layout at one callback (`n_applied` equals the listed reassignments), and F7's configured churn cap is `None`. G1 is therefore **mixed, not failed**: one-decision reachability is demonstrated on the uncapped path, while deployability under the restricted equal-change rule is not. The simulator does price cold-start delay for newly created or converted replicas and request-transfer delay when queued work is relocated. It does **not** charge controller time or elapsed reconfiguration time for applying the layout itself. The observed P99 gains are net of the modeled cold starts and request moves, but omit operational reconfiguration overhead; they are not evidence that 43–81 changes are free in a real system.

### G2 — Demand-gate coverage and evaluation

Among the 96 saved MapReduce training decision states, qualifying frozen-bank alternatives (at least 2% lower P99 than F7) were distributed as follows:

| Demand | Training windows with an opportunity | Decision states with an opportunity |
|---|---:|---:|
| Low | 0/8 | 0/32 |
| Medium | 5/8 | 5/32 |
| High | 8/8 | 10/32 |

All 15 observed opportunity states were medium or high. The five-state search probe agrees descriptively: both low states had less than 2% gain, while both medium states and the high state had at least 2% gain in each search arm. So a medium/high demand gate would have activated on every observed opportunity and skipped both low-demand probe states. This only predicts **when to search**; it does not rank layouts.

All eight final MapReduce evaluation traces are medium demand. Thus the existing evaluation cannot test whether the medium/high demand gate performs consistently on **high-demand** traces. This earlier retrospective demand-gating diagnostic is separate from the final evaluation policy. On these medium traces, using Graph–Set when demand is medium/high and F7 otherwise leaves all decisions unchanged: Graph–Set is below F7 on 5/8 traces by strict sign and below Ridge on 3/8. No search branches were run on the final evaluation states. **G2 is unscorable for its high-demand recurrence question, not failed**; the saved medium results remain descriptive and do not show that demand gating improves consistency. The final evaluation itself did not use a demand gate.

### G3 — Structural-feature separability

For each probe state, features were recomputed from its saved pre-decision observation, DAG, host map and layouts. Host-assignment distance is the fraction of replicas whose physical-host assignment differs from F7. Expected edge MB uses the saved DAG edge volumes and each function's replica fractions across physical hosts; it is an input-derived structural estimate, not realized traffic. Under the nominal execution-time DAG, all 11 MapReduce edges lie on at least one critical path, so the critical-path co-location and all-edge co-location features coincide.

| State / arm | P99 change vs. F7 | Replica assignments changed | Δ host-assignment distance | Δ critical-path same-host MB | Δ expected cross-host MB |
|---|---:|---:|---:|---:|---:|
| 12101 / F7-start | −7.99% | 43 | +0.252 | −0.003319 | +0.003319 |
| 12101 / diverse-start | −14.28% | 75 | +0.331 | +0.000047 | −0.000047 |
| 12108 / F7-start | −4.79% | 65 | +0.428 | −0.002590 | +0.002590 |
| 12108 / diverse-start | −5.69% | 77 | +0.250 | −0.002139 | +0.002139 |
| 12102 / F7-start | −4.25% | 51 | +0.109 | −0.000977 | +0.000977 |
| 12102 / diverse-start | −14.59% | 74 | +0.377 | +0.007335 | −0.007335 |

Lower P99 is not consistently associated with more co-location or less cross-host edge volume: several winning layouts reduce expected locality, while others improve it. An exact linear-separation check on the ten best-of-12 alternatives (six meeting the ≥2% label, four not), using candidate-minus-F7 feature differences, found no separator using host-assignment distance and expected cross-host edge-volume change; the critical-path co-location change is linearly redundant here. Queue depth was zero in all five captured states. The state features are shared by F7 and each alternative at a given state, so they cannot rank those paired layouts; demand level can gate search but cannot choose a layout. This is a five-state, outcome-selected diagnostic and **G3 is underpowered, not failed**: it does not establish that richer structural features cannot separate better layouts.

### Gate decision and scope

The MapReduce controller beats F7 on aggregate. The corrected status is: G1 mixed; G2 unscorable on the existing all-medium evaluation; G3 underpowered on five outcome-selected states. These findings do **not** close the direction. The 14.59% result is the best candidate found in a 12-replay search on one selected state; it is a lower bound on headroom found by that probe, not proof that F7 is a local or global optimum, and not a ceiling estimate. The next consumed-data steps can proceed independently of the unresolved provenance for new Azure windows; no broader collection study or model training has started.

## Near-boundary resolution and Step 2 readiness (2026-12-12)

**Step 1 — reconfiguration-cost check.** `Sim.apply_placement` applies replica changes immediately at the callback. `swap_instance` and `add_instance` start converted or new replicas cold, so the registered cold-start delay affects when they can serve work. If placement removes a function from a node holding queued tasks, the simulator reroutes those requests; `Sim.relocate` adds `move_cost × input-state transfer time` before they re-enter a queue. These costs can affect end-to-end P99. The simulator has no modeled elapsed control-plane or orchestration cost proportional to the number of replica changes. The probe's P99 gains are therefore net of modeled cold starts and request moves, but omit layout-application overhead. G1 remains mixed; this resolves only the simulator-cost question.

**Step 2 — not run.** The existing eight final MapReduce traces are all medium demand. The archived source-row audit identifies 105 rows as optimistic-clean but 0 as conservatively certifiable because 14,464 outcome files have unresolved source-row identity. Four new rows can be selected that do not overlap known v2 rows or held-out seed rows, but they cannot be certified as disjoint from all prior work under the strict requirement. No new trace was reserved and no evaluation outcome was opened.

There is also a denominator error in the proposed Step 2 gate: it requests four fresh high-demand traces but retains a threshold of six wins out of eight. That threshold cannot be evaluated on four high-demand traces. Before any such outcomes are opened, the comparison must either use an explicitly defined eight-trace high-demand set or translate the same 75% recurrence rate to a pre-committed three-of-four rule and state the resulting low precision. “Beats Ridge” must also retain the study's paired comparison definition rather than remain an undefined gate.

All four remote machines responded to the read-only fleet status check. Python package checks matched, but the hub was at revision `373ac0c` while the three laptops were at `ca922a4`; the current worktree also contains local modifications. No jobs were dispatched. Any later distributed run needs an exact, checksummed code-and-input bundle before execution; the private host addresses remain only in the ignored local fleet file.

The existing keyed sampler draws each task duration from the scenario seed and request/task identity, so matched arms can share service draws independent of start order. The current evaluation result schema records arrival and cohort hashes but not a service-draw hash; add that audit field before any future comparison. No training, broader candidate collection, or held-out-seed access occurred in this step.

## Consumed-data near-boundary and ceiling study (registered 2026-12-13)

This registration uses only the already-consumed outcome-window **training** banks. It opens no new Azure windows, does not use evaluation or formal held-out seeds 7–10, and does not train a model. Step 2 (fresh-window provenance and its mismatched four-trace/six-of-eight gate) remains separate and blocked; it does not gate these descriptive consumed-data replays.

The frozen manifest is `results/host-network/outcome-window-study/near-boundary/registration.json`, SHA-256 `706808ee5ea48f00a3390a60b4c3f3544db4f025b56483e570cb7099565312b8`. It freezes all sampled banks, the F1 development trace-array hash, runner and dependency code hashes, candidate budgets, and analysis rules before replay outcomes. Selection uses metadata-only hash ordering. Step 3 has 25 MapReduce states (12 medium, 13 high) from 16 distinct source rows: each of the 16 medium/high traces contributes decision 1, plus one hash-selected later decision for nine distinct traces. Step 4a uses five MapReduce states (two medium, three high); Step 4b uses all four scheduled decisions in one medium and one high MapReduce trace; Step 4c uses three ExCamera states (one medium, two high). Exact seed/decision selections are in the manifest.

| Component | Frozen design | Candidate replays |
|---|---|---:|
| Step 3 separability | 25 states; F7-start and one random-start arm; 12 candidates per arm/state; grouped five-fold logistic CV by Azure source row | 600 |
| Step 4a bounded single-decision search | Five MapReduce states; five random starts × 20 evaluations/state | 500 |
| Step 4b sequential multi-re-layout diagnostic | Two traces × four scheduled decisions × 12 alternatives including keep; carry forward prior selected choices and leave later F7 re-layout active | 96 |
| Step 4c ExCamera replication | Three states; F7-start and one random-start arm; 12 candidates per arm/state | 72 |
| **Total candidate replays** |  | **1,268** |

Before these candidate replays, 30 deduplicated native F7 parity replays must reproduce event hashes, metrics, arrival and completed-request cohort identities; Step 4b also captures eight matched prefixes. Any parity mismatch stops the study before candidate search. The historical estimate is 13.22 CPU-hours for candidate and parity replays, excluding the eight prefix captures; the estimate is based on the saved MapReduce and ExCamera replay timings. CPU-hours and wall-clock time will be reported separately.

For Step 3, label a state positive when the best observed candidate improves full-run P99 by at least 2%. Report grouped out-of-source-row AUC and standardized coefficients for structural, state-only, and combined features. Structural AUC ≥0.75 is a structural signal; state-only AUC ≥0.75 with structural AUC below 0.75 supports a simple demand/state rule; all AUCs below 0.65 or unscorable folds are reported as near-boundary. This is post-search state-level association, not candidate-level independent ranking evidence and not proof that a transformer works. A found qualifying win remains positive evidence if the generator exhausts early; absence of a win is negative evidence only when both arms complete all 12 evaluations.

For Step 4a, report the best P99 found, percentage change from F7, number of evaluations, first evaluation where the best was found, and generator shortfall for each state. A >20% gain establishes at least that much headroom found under this bounded search. A result near 15% means no larger headroom was found within this budget; neither result establishes a global ceiling. Step 4b reports cumulative full-run P99 change for each consumed trace as an outcome-guided sequence diagnostic, not an online policy evaluation. Step 4c is only a three-state ExCamera replication hint; these medium/high samples cannot establish the presence or absence of low-demand headroom.

The 14.59% result remains a best-found lower bound, not a ceiling. These steps test whether broader bounded search finds more and whether its observed winners are associated with structural or state features. The provenance blocker for fresh windows is unchanged; no laptop synchronization, fresh run, training, or held-out-seed access is part of this study.


## Step 4b implementation amendment (2026-12-13, before Step 4b outcomes)

The first execution reached Step 4b after Steps 3, 4a, and 4c. Step 4b stopped before any sequence or candidate outcome file was saved: its callback had four required arguments, but the current O3S API uses the rate-aware call only when the callback declares `takes_rates=True`. The callback now sets that marker and receives the existing `(sim, target, workflow_rates, function_rates)` arguments. This is an API compatibility correction only; it does not change the frozen states, actions, candidate generator, budgets, seeds, tie-breaking or outcome metrics. Steps 3, 4a, and 4c remain the already-completed results under the prior registration digest. The amended registration digest is `34b754e3cad8017f96ef6f467751c6917d16c41d1900cad1a78183f62d0e597e`; the prior digest is retained in its amendment record. Step 4b must pass its saved-state and native-F7 parity checks before candidate results are accepted.


## Step 4b decision-index correction (2026-12-13, before candidate outcomes)

The rate-aware callback fix allowed the native keep branch to complete, then exposed a second harness error: F7 invokes callbacks at many times, while the registered sampled decisions are callback numbers 1, 4, 8, and 12. The runner had counted every callback as a sampled state and incorrectly required exactly four total callbacks. One native keep replay completed but failed this instrumentation check; it was not saved or accepted, and no conversion candidate was run. The runner now captures only the four registered callback numbers, keys each stage and continuation choice by its actual callback number, and leaves intermediate F7 callbacks unchanged. The original stage-ordinal seed formula for candidate generation is retained. The amendment changes only Step 4b execution plumbing; the selected traces, decision times, candidate bank, replay budget, objective and tie rule are unchanged. The amended registration digest is `c79e42910df23e3aefcc9f78d39951fc85ca20aa1b5863fb08d31a6bc33eb80b`.


## Step 4b prefix-capture amendment (2026-12-13, before decision-4 outcomes)

Reconstructing the later sampled state must replay earlier chosen layouts, so the prefix-capture callback needed the same rate-aware API marker. It was added before any decision-4 candidate replay. Both decision-1 searches had already completed with 12 branches each. Those saved branches were retained only after verifying IDs 0–11, the four sampled callback IDs (1, 4, 8, 12), the paired arrival/cohort/service-draw hashes, and the saved decision-1 state hash. Their candidate outcome files were not edited or rerun; only the outer partial checkpoint job hash was re-keyed, preserving its old hash for audit. The newest amended registration digest is `6e7a0eab99fb0da5941e5cfcaf7a15ccd5d0f3e968d86e686ff18899218e04f7`.

## Step 4b continuation-layout type correction (2026-12-13, before later-decision outcomes)

The resumed prefix replay reached later-state capture but stopped before any decision-4 candidate was run: continuation layouts loaded from JSON are lists, while O3S's layout-application path performs NumPy array operations. The capture callback now converts the saved layout to an integer NumPy array before returning it. This preserves the exact layout and all frozen choices; it only restores the representation expected by the existing simulator API. The two decision-1 searches remain saved and unchanged. The amended registration digest is `3579d68aab5d9d5f72f465c8d35eeca6ef38e30da9eb34693184691032083d05`; runner SHA-256 is `6b11d79eef5e134d70e66eb959c5b179291da1c13a1a531a6a779c341e488d79`.

## Registration digest correction (2026-12-13, before Step 4b retry)

The first stored digest for the continuation-layout amendment was calculated with the previous `registration_sha256` field still included, while the verifier hashes the registration with that field omitted. Verification caught the mismatch before another run. The digest was recomputed using the verifier's canonical rule, yielding `3579d68aab5d9d5f72f465c8d35eeca6ef38e30da9eb34693184691032083d05`. No outcomes were produced under the incorrect digest. Only the two partial checkpoint job hashes were re-keyed; their prior hashes were retained and all 24 decision-1 branch files remain unchanged.

## Step 4b expected-state callback ID correction (2026-12-13, before decision-12 outcomes)

After the continuation-layout type fix, the two sequence traces completed the 12-branch searches at callback IDs 1, 4 and 8 (72 branch outcomes total). Decision-12 prefix reconstruction then stopped in its keep-branch parity assertion: the runner passed the stage ordinal (4) where the assertion requires the actual callback ID (12), causing it to compare the captured decision-12 state against decision 4. No decision-12 candidate outcome was accepted. The assertion now receives the actual callback ID; the stage ordinal remains unchanged for the registered random-seed formula. The 72 prior outcomes are preserved.

The registered correction has SHA-256 `f477cfb9cce04e4a522ae2c04630ea3bbc0447ea7c772e0550b4746d08448ee6`; runner SHA-256 is `fb3b32263b918323e023051af377e40d58ba9ede87ed379ac54af8eea01683de`. The registration verifies before the decision-12 retry.

## Step 4 analysis helper correction (2026-12-13, after candidate outcomes)

The first frozen analysis attempt stopped before writing analysis results because the feature extractor called `_critical_same_mb`, while the already-defined implementation is named `_critical_same_host_mb`. The call now uses the existing helper. This is an analysis-only name correction: the feature definition and all candidate outcomes are unchanged, and no simulator ran during the failed analysis attempt. The analysis amendment and updated runner hash are recorded in the manifest before rerunning analysis.

Analysis-amended registration SHA-256: `e93cde6d171d968fd3b1d5c35c59978fc58a30426ad60823798d56c2a9ec0313`; runner SHA-256: `512a78b076966859ef61877306c4c425d6b1902299752be332680f4f7735df0a`.

## Step 3 grouped-AUC label-field correction (2026-12-13)

The first successful analysis write then revealed a second analysis-only mismatch: Step 3 rows store the frozen binary target as `label_ge2pct`, but the grouped-AUC helper looked up `label`, so it incorrectly reported zero eligible rows and 25 censored rows. The helper now reads `label_ge2pct`. The preceding AUC output is invalid and is replaced by a new analysis after this correction. No simulations, candidate outcomes, feature definitions or label thresholds change.

Corrected registration SHA-256: `c71389d392b994e1a1378545e4a45422efb4573999954b6523b0625c50bac409`; runner SHA-256: `1fff25d1765a56c3c1ab2e8bbbed39813176c45c98d2a9c4cea6e955a3ab87af`.

## Consumed-data results: Steps 3–4 (2026-12-13)

All registered candidate searches and 30/30 native parity controls completed using already-consumed training banks. No new Azure windows, evaluation traces or held-out seeds were opened; no model was trained. The frozen analysis is `results/host-network/outcome-window-study/near-boundary/near-boundary-summary.json` under registration `c71389d392b994e1a1378545e4a45422efb4573999954b6523b0625c50bac409`.

### Step 3 — candidate opportunity and feature separability

The 25 MapReduce states came from 16 independent traces/source rows. In 23/25 states, at least one of the 24 tested candidates (12 per arm) improved full-run P99 by at least 2%; two states did not. This is opportunity within the frozen search family, not evidence that a deployable scorer can select the winners.

| Decision-time feature set | Grouped out-of-source-row AUC | N states | Positive / negative labels | Registered interpretation |
|---|---:|---:|---:|---|
| Structural (host assignment, critical-path locality, cross-host edge volume) | 0.043 | 25 | 23 / 2 | Below the 0.75 structural-signal gate |
| State only (demand, queue depth, upstream pending work) | 0.739 | 25 | 23 / 2 | Near-boundary; below the 0.75 simple-rule gate |
| Combined | 0.543 | 25 | 23 / 2 | No qualifying structural separation |

The result is near-boundary, not a transformer pass: the structural features do not meet their threshold, and the state-only result is just below its threshold. Only two negative states make all three AUC estimates fragile despite grouping folds by 16 source rows. The labels are the best observed candidate after search, so this is a small post-search association check, not an independent candidate-ranking evaluation.

### Step 4a — bounded single-decision search

Each of five states received 100 evaluations from five random starts (500 candidate replays total). Best-found changes are relative to that state's F7 P99.

| Seed | Demand | Decision | F7 P99 (s) | Best found P99 (s) | Change | Evaluations | First found |
|---:|---|---:|---:|---:|---:|---:|---:|
| 12114 | High | 8 | 1.2756 | 1.2378 | −2.96% | 100 | 10 |
| 12116 | Medium | 12 | 1.2095 | 1.1980 | −0.95% | 100 | 1 |
| 12119 | High | 1 | 1.3263 | 1.1712 | −11.70% | 100 | 55 |
| 12130 | Medium | 4 | 1.2254 | 1.1906 | −2.84% | 100 | 73 |
| 12136 | High | 4 | 1.3372 | 1.2123 | −9.34% | 100 | 7 |

Four of five selected states had a found improvement above 2%; the largest was 11.70%. None exceeded 14.59% or the registered 20% marker. This search found modest best-so-far headroom in these states, but does not estimate a global maximum or establish that 14.59% is a ceiling.

### Step 4b — sequential multi-re-layout diagnostic

At each of four actual callback IDs (1, 4, 8, 12), the best of 12 full-run branches, including keep, was carried forward. Later F7 re-layouts remained active.

| Seed | Demand | F7 P99 (s) | Sequential P99 (s) | Change vs. F7 | Selected actions at callbacks 1 / 4 / 8 / 12 |
|---:|---|---:|---:|---:|---|
| 12123 | High | 1.3559 | 1.1790 | −13.05% | Convert / Convert / Convert / Keep |
| 12130 | Medium | 1.2254 | 1.1811 | −3.61% | Convert / Convert / Convert / Convert |

Neither trace exceeded the registered 20% multi-step marker. Compared with the first selected action alone, later decisions changed P99 by a further 0.20% on seed 12123 and 1.41% on seed 12130. The results show small additional sequence value in these two consumed traces; they are outcome-guided diagnostics, not an online policy evaluation or a population estimate.

### Step 4c — ExCamera replication hint

Three selected states received 12 evaluations from each of the F7 and random starts (72 candidate replays). Entries are best P99 changes relative to the same F7 result.

| Seed | Demand | F7 P99 (s) | F7-start best | Random-start best | ≥2% found? |
|---:|---|---:|---:|---:|---|
| 12101 | Medium | 83.598 | −0.48% | −0.44% | No |
| 12102 | High | 334.697 | −2.41% | −0.06% | Yes, F7-start only |
| 12131 | High | 254.255 | −11.76% | −10.22% | Yes, both starts |

The selected high-demand states had qualifying candidates and the single medium-demand state did not. There are no low-demand ExCamera states here, so this is only a limited replication hint; it cannot establish a demand-gating rule or generalize across workloads.

### Step 4d — registered interpretation and resource use

| Component | Result under its frozen rule |
|---|---|
| 4a ceiling probe | No result exceeded 20%; best found was 11.70%. The tested search did not locate a 14–16% plateau, so the global ceiling remains unknown. |
| 4b sequence | Both full-run changes were below 20%. The final selected sequences improved P99 in two traces, with only 0.20% and 1.41% additional change beyond the first selected action. This is limited evidence of modest multi-step value, not a broad planning-gap estimate. |
| 4c replication | ≥2% alternatives appeared in both selected high-demand states and not the one medium state. Low-demand replication is absent; the demand pattern remains unconfirmed. |

Recorded CPU time summed from accepted replay and parity artifacts was 27.54 CPU-hours, versus the 13.22 CPU-hour historical estimate (which excluded prefix captures). This recorded sum excludes failed harness attempts and repeated prefix reconstructions that stopped before recording CPU time, so total machine CPU was higher and is not fully reconstructable. Step totals in the recorded artifacts: parity 0.56 h, Step 3 15.56 h, Step 4a 10.11 h, Step 4b 1.26 h, Step 4c 0.05 h.

### Step 2 remains separate

Fresh-window provenance remains blocked: 0 rows are conservatively certifiable, 105 are optimistic-clean, and 14,464 outcome files have unresolved source-row identity. No new windows were opened. The four-trace/six-of-eight gate mismatch remains corrected in the registration: no new-trace gate is frozen until a feasible evaluation count is known. Laptop synchronization, new-trace evaluation and model training remain unstarted. Overall framing: Steps 3–4 are complete on consumed data; the result is near-boundary, and Step 2 provenance remains pending. No direction is declared closed.

## Retrospective within-state ranking check (2026-12-13)

The Step 3 binary test is recorded with its scope caveat: *“Step 3's binary separability test failed for structural features (AUC 0.043). The test was under-powered for the transformer's actual question: 23 of 25 states had a ≥2% improvement, leaving only 2 negatives. A binary classifier on 23:2 imbalance cannot detect within-state structural ranking ability. State-only features separated at AUC 0.739, supporting a demand-gated rule.”* The latter is evidence for gating when to search, not proof that the gate itself delivers repeatable P99 gains.

Step 4a's 100-evaluation search found at most an 11.70% P99 reduction in the sampled states; it did not reproduce the earlier 14.59% result. This is a bound on what this search budget found, not a global upper bound. The defensible summary is that the bounded probe found up to about 12% single-decision headroom in its selected states. Step 4b found a 13.05% sequence improvement on one high-demand MapReduce trace. That is a multi-step planning opportunity in one consumed trace, not a ranking result or a deployable online policy.

### Ranking method and results

This retrospective analysis uses the saved Step 3 candidate outcomes only. For each eligible state it scores the F7 target plus the 24 unique layouts from the two saved search arms; duplicates are collapsed by exact layout hash. The two arms' arrival, completion-cohort and service-draw hashes match, and each candidate's recorded hashes agree with its arm manifest. Eligibility requires at least two unique non-F7 candidates and a best candidate at least 2% below the matched F7 P99. The 23 qualifying states span 16 Azure source rows; the two excluded states had best alternatives of −1.66% and −0.97%.

The structural scorer is Ridge (α=10) fit on the three decision-time structural deltas: host-assignment distance, critical-path same-host MB, and expected cross-host edge MB. The comparator is the registered full linear Ridge (α=10, ten layout/state features). Primary scores use leave-one-source-row-out fitting: all saved training banks from the evaluated row are excluded, with training-only standardization and equal total weight per bank. The existing frozen Ridge checkpoint is also shown as a descriptive reference; it was trained on the broader pool and is not used for the primary decision. nDCG@3 uses only positive fractional P99 savings relative to F7 as relevance. Spearman is the per-state rank correlation, macro-averaged; top-1 is correct when the selected candidate is within 1e-10 s of that state's observed minimum.

| Scorer | nDCG@3 (mean) | Spearman (mean) | Top-1 best candidate | Interpretation |
|---|---:|---:|---:|---|
| Structural-only Ridge, leave-one-row-out | 0.079 | −0.072 | 0/23 (0%) | Weak ranking |
| Full-feature Ridge, leave-one-row-out | 0.324 | −0.007 | 1/23 (4.3%) | Better graded ranking than structural-only, but rarely selects the best layout |
| Frozen full Ridge checkpoint (descriptive) | 0.321 | 0.021 | 2/23 (8.7%) | In-sample by source row; not the decision comparator |

Structural nDCG@3 exceeded the cross-fitted full Ridge in 5 states, tied in 4, and was lower in 14. It never selected the best candidate; cross-fitted Ridge did so once. The result is **structural ranking worse than Ridge** under the specified comparison. The decision is to close the Graph–Set structural-ranking direction for this saved candidate family: these structural features do not add a ranking benefit here. This does not show that the full Ridge reliably captures the available headroom either—its top-1 rate was only 1/23—and it does not establish a universal impossibility result for every transformer design.

The saved-data artifact is `results/host-network/outcome-window-study/near-boundary/within-state-ranking.json`; the reproducible analysis is `output/data-analysis/near_boundary_within_state_ranking.py` (SHA-256 `9359b62ce2d8e63f5ff74fe482de701d2235028ade7340fb9132edcdc182277c`). No simulator, new replay, training run, fresh window or held-out trace was used. Step 2 provenance remains blocked; no new windows were opened and no fresh-trace gate was frozen.

## Saved wins and harms: decision-time signals

This retrospective check compares the source-row held-out full Ridge picks that changed P99 by at least 2% in either direction. Reconstruct the picked layout by its saved hash and match it to the F7 control. Use only the captured queues, busy replica counts, nominal execution times, DAG, host map, live layout and the two proposed layouts as features. Define queue pressure as queued tasks and the change in nominal local work per proposed replica, using `1 + replicas` in the denominator. Include queued work alone and queued plus busy work. Check stage placement by changes to node and host coverage and the largest host share for split, map, shuffle and reduce. Measure transition size as the larger of additions or removals relative to the live layout, and compare the candidate's transition size with F7's. Report distributions and directional pairwise AUC, with a first re-layout comparison and a sensitivity check that omits one source row at a time. AUC uses half credit for ties and measures descriptive separation. This check fits no guard and picks no cutoff from the outcomes.

The 15 decisions cover 13 source rows (six with wins, eight with harms, one shared). The saved F7 control and the picked branch agree on arrival, service draw and completion cohort hashes for all 15. All four stages have identical replica counts in the compared target layouts. All eight harms occurred at the first re-layout, along with five wins. The two later wins are therefore excluded in the timing sensitivity check.

| Observable signal | Seven wins | Eight harms | First re-layout comparison |
|---|---:|---:|---|
| Empty queues at the decision | 4/7 | 7/8 | Only one of the eight harms had any queued tasks at the snapshot |
| Busy replicas (median) | 53 | 35 | More busy replicas are associated with wins in this sample (82% pair ordering, 80% at the first callback) |
| Extra queued plus busy pressure vs. F7 (median nominal seconds) | +5.25 | +3.79 | Higher measured pressure does not identify harms (harm AUC 0.275 at the first callback) |
| Candidate transition size from live layout (median replicas) | 101 | 98.5 | Harm AUC 0.438 and overlapping ranges (82–124 vs. 68–134) |
| Extra transition size vs. F7 (median replicas) | 64 | 54.5 | Medians converge to 54 and 54.5 |
| Increase in largest host's share of shuffle replicas (median percentage points) | +75 | +50 | Win AUC 0.900, compared with 0.893 pooled |
| All shuffle replicas on a single physical host | 7/7 | 2/8 | 5/5 wins and 2/8 harms |

Shuffle concentration has the clearest association. Its pooled win AUC ranges from 0.875 to 0.980 when omitting one source row at a time. At the first callback, the ranking also points in the same direction in medium and high demand (win AUC 0.750 and 1.000, based on only 2 wins / 4 harms and 3 wins / 4 harms). These are sensitivity checks on selected cases. A layout with all shuffle replicas on one host can still be harmful: seed 12133 went from 1.223 s to 2.310 s (+88.95%) with four shuffle replicas moved from four hosts to one. Seed 12119 made the same degree of concentration and improved from 1.326 s to 1.175 s (−11.41%). Both snapshots had zero queued tasks. The numbers of busy replicas differed (6 vs. 51 clusterwide, 0 vs. 2 for shuffle), an observable contrast with overlapping ranges across all cases.

As a follow-up feature check, host overlap is computed as the dot product of the upstream and downstream replica shares. Greater map-to-shuffle overlap has pooled win AUC 0.500 and switches direction between medium and high demand at the first callback. Larger shuffle-to-reduce overlap has pooled harm AUC 0.679. These layout probabilities do not include where in-flight work is located or where F7 will route it. The saved observation has queue lengths and nominal service estimates. It lacks task-level input readiness and the future demand each replica will face. The associations therefore leave the mechanism unresolved.

The comparison supports one hypothesis for a guard: the effect of concentrating shuffle capacity could depend on where work is already running and where it will reach shuffle. Queue length and total moves alone give little basis for a veto. The cases all had a winning layout available, and eight decisions with changes below 2% in either direction were outside this diagnostic. The measured separation does not estimate guard performance across ordinary callbacks. Keep fitting on hold. The next saved-data comparison would test whether a fixed concentration signal could retain wins while screening for large harms across other saved source rows. The [case artifact](../../results/host-network/outcome-window-study/near-boundary/guard-signals.json) records per-case features and summaries generated by `output/data-analysis/near_boundary_guard_signals.py`.

## Frozen shuffle-concentration guard test (2026-12-13)

### Registration, before held-out outcomes

The hypothesis provenance is recorded explicitly: *“The shuffle-concentration + upstream-busy-state guard was generated from a retrospective analysis of 15 decisions (7 wins, 8 harms) across 13 source rows. The signal was: all 7 wins placed every shuffle replica on one physical host (2/8 harms did); the revealing pair 12119 vs 12133 had identical concentration but P99 fell 11.4% vs. rose 88.9%, with 51 vs. 6 busy replicas across the cluster. This is a hypothesis generated from 15 cases. It is tested on states that did not generate it.”*

The frozen concentration definition is binary: all MapReduce shuffle replicas must be on one physical host. The busy input is the **cluster-wide** number of busy replicas at the decision callback, because the motivating pair's recorded contrast is cluster-wide (51 versus 6); the available evidence does not justify substituting an upstream-only count. Freeze `B = 29`, the rounded-up midpoint `ceil((51+6)/2)`. The rule selects a saved non-F7 concentrated layout only when this condition and the busy threshold both hold; otherwise it keeps F7's proposal. If several saved alternatives qualify, select the count-matched alternative with the fewest replica relocations from F7's target layout, then the lower candidate ID. This tie-break is outcome-blind. The rule is scoped to MapReduce; other workload banks are inventoried but do not have a shuffle-stage interpretation for this rule.

Busy state is available at decision time: the observer stores per-node container tuples in `observation.containers` during the placement callback, and `dfps/solution.py` defines `BUSY = 2`. The frozen analysis reads that snapshot only. The bank contains 128 saved decision states per workload (96 training and 32 validation). It stores up to four distinct candidate layouts including F7; identical layouts are deduplicated, so the exact count varies by workload and is frozen in the manifest. The 15 generating MapReduce states span 13 source rows. The test excludes all 13 rows across all workloads, then includes every decision state (1, 4, 8, 12) from the remaining rows, including ordinary and near-tie states. This yields 19 whole source-row groups and 76 held-out states per workload; no row is split across groups. The fixed rule is evaluated in 19 row-held-out folds without refitting. If the final MapReduce held-out count is below 30, the result is designated underpowered; the number of rule applications and independent rows are reported separately.

Candidate outcomes are categorized against the matched F7 P99: win at least 2% lower, neutral within 2%, and harm at least 2% higher. A win-opportunity state contains at least one saved concentrated candidate with a ≥2% P99 gain; a harm-opportunity state contains at least one with a ≥2% loss. Report precision, win recall, harm rate among applications, and harm exposure among harm-opportunity states. A source-row bootstrap uses 20,000 resamples (seed 20261213). The chance reference is zero for `win recall − harm exposure`; its 95% interval must have a lower bound above zero. **PASS** additionally requires win recall ≥70% and harm exposure ≤25%; a positive point difference that misses a condition is **NEAR-BOUNDARY**; a zero-or-negative difference or no material win opportunity is **FAIL**. Precision is descriptive and has no post-hoc threshold.

The full machine-readable registration is [here](../../results/host-network/outcome-window-study/near-boundary/shuffle-guard-registration.json). Its analysis runner has separate freeze and evaluate modes; freeze mode reads bank observations and layouts only, and the outcome-analysis phase refuses to run unless the registration and bank manifest remain unchanged. No model fitting or new simulator work is part of this test.

### Frozen inventory and input-only preflight

Before opening outcome fields, the bank-only freeze confirmed 13 generating source rows (rows 62, 63, 67, 93, 98, 121, 144, 146, 151, 160, 164, 182, 183) and 19 non-generating source rows (13, 16, 34, 41, 47, 65, 76, 105, 107, 117, 118, 131, 153, 154, 156, 161, 185, 193, 198). Training and validation rows do not overlap. The 15 generating MapReduce cases are excluded; their other decision snapshots are also excluded by grouping the entire source row. The held-out sample therefore contains 76 decision states per workload, including all four registered decision points on all 19 rows.

| Workload | Saved states | Candidate-count distribution (1 / 2 / 3 / 4) | Candidate records | Held-out states |
|---|---:|---|---:|---:|
| Video | 128 | 93 / 1 / 10 / 24 | 221 | 76 |
| MapReduce | 128 | 54 / 15 / 27 / 32 | 293 | 76 |
| ML | 128 | 94 / 1 / 12 / 21 | 216 | 76 |
| ExCamera | 128 | 93 / 1 / 6 / 28 | 225 | 76 |

The 19-fold input-only preflight found seven MapReduce states where the frozen rule would select a saved concentrated candidate; this is a decision-time trigger count, not an outcome. The other workloads are reported in the inventory but are not scored by a MapReduce-specific shuffle guard. The original motivating pair's captured busy counts were rechecked as 51 and 6. The frozen bank-only manifest is `results/host-network/outcome-window-study/near-boundary/shuffle-guard-freeze.json` (SHA-256 recorded there); it records `outcomes_opened: false` at freeze time.

Two saved-outcome analysis attempts stopped before writing results: first, the per-state record and aggregate helper used different names for the selected-category field; second, the environment lacked NumPy for bootstrap initialization. Neither attempt wrote a result table or summary or launched a replay. Both analysis-only corrections are recorded in `shuffle-guard-analysis-amendment.json`; they preserve the registration, frozen bank manifest, rule, source-row split, outcomes, and metrics unchanged.

### Held-out result and decision

The saved matched outcomes cover all 76 non-generating MapReduce states in 19 source-row groups. All candidate branches in each bank have complete request cohorts and matching applied replica counts. The guard triggered in 7 states, all at the first sampled decision. Its chosen branches produced two wins, one neutral result, and four harms:

| Source row | Seed | Demand | Busy replicas | Chosen candidate | Δ P99 vs. F7 | Outcome |
|---:|---:|---|---:|---:|---:|---|
| 185 | 12115 | Low | 34 | 2 | +3.87% | Harm |
| 105 | 12116 | Medium | 43 | −3.96% | Win |
| 76 | 12141 | Medium | 60 | +45.93% | Harm |
| 153 | 12145 | High | 42 | −15.74% | Win |
| 47 | 12150 | Medium | 36 | −1.76% | Neutral |
| 193 | 12153 | High | 69 | +13.90% | Harm |
| 131 | 12160 | Medium | 41 | +15.76% | Harm |

Across all held-out states, five had at least one saved concentrated candidate with a ≥2% P99 gain, and seven had at least one concentrated candidate with a ≥2% harm. The frozen rule captured two of five win-opportunity states (40% recall) and selected a harmful candidate in four of seven harm-opportunity states (57.1% harm exposure). Among its seven applications, precision was 28.6% (2/7) and harm rate was 57.1% (4/7). The source-row bootstrap 95% interval for win-recall minus harm-exposure was −45.0 to +13.6 percentage points, including chance (zero).

**Decision: FAIL.** The point risk difference is negative, and the rule misses both the ≥70% win-recall gate and the ≤25% harm-exposure gate; its interval does not separate it from chance. This rejects the frozen concentration-plus-busy guard for this saved candidate family. It does not show that every possible locality or structural signal is useless, but it does not justify training a learned guard from these cases. No new simulator replay or model training was run. The complete 76-state table, including no-action states and each state's win/harm opportunities, is [the per-state CSV](../../results/host-network/outcome-window-study/near-boundary/shuffle-guard-per-state.csv); aggregate metrics and all 19 grouped folds are [in the result JSON](../../results/host-network/outcome-window-study/near-boundary/shuffle-guard-results.json).

**Mechanism conclusion and closure.** The shuffle-concentration + busy-count guard failed its held-out gate: 7/76 states triggered, producing 2 wins, 1 neutral and 4 harms; precision was 28.6%, harm exposure 57.1%, and the source-row-bootstrap interval for recall minus harm exposure was −45.0 to +13.6 percentage points, including chance. Busy count did not separate the wins (42–43) from harms (34–69). The motivating 12119/12133 contrast was confounded: its busy-count difference is one observational contrast, not evidence of a causal mechanism. **Close this guard direction for the tested candidate family because the proposed mechanism did not hold, not merely because the sample was small.** A set-transformer guard comparison was not run: 15 labeled cases, including only seven triggered states, cannot support an informative set-level training comparison. No learned guard should be claimed.

## Saved-data characterization of MapReduce evaluation wins and losses

This is a post-hoc description of the eight already-completed MapReduce evaluation traces; it uses saved evaluation summaries and controller decision logs only. It opens no new traces, starts no replay, and fits no model. There are eight traces from eight distinct source rows, one trace per row; all eight are medium-demand. A row-grouped estimate of generalization is not possible with one observation per row, and the score-spread threshold below was selected after seeing these same eight outcomes.

The outcome label is directional: Graph–Set P99 below F7 is a win, and above F7 is a loss. The two tiny positive differences remain sign-losses in the requested 5/3 split; they should not be read as material regressions. F7 P99 is included as a retrospective reference, but it is a full-run outcome and is **not** a legal first-decision input.

| Seed (source row) | F7 P99 (s) | Graph–Set P99 (s) | Δ vs F7 | Demand | Candidate counts at callbacks 1–16 | First target counts (split/map/shuffle/reduce) | First choice ID | First score spread | Changed layout callbacks / 16 | Request moves Graph–Set / F7 |
|---|---:|---:|---:|---|---|---|---:|---:|---:|---:|
| 12163 (173) | 1.207034 | 1.207266 | +0.000231 s (+0.019%) | Medium | 4,3,2,1,1,1,3,1,3,3,1,1,1,1,2,3 | 63/84/5/25 | 0 | 2.2873×10⁻⁵ | 8 | 50 / 50 |
| 12172 (36) | 1.200522 | 1.199206 | −0.001315 s (−0.110%) | Medium | 4,2,1,3,3,2,3,3,2,1,1,1,2,3,3,3 | 61/79/5/24 | 0 | 1.0468×10⁻⁵ | 12 | 37 / 39 |
| 12173 (171) | 1.222353 | 1.218201 | −0.004152 s (−0.340%) | Medium | 4,3,1,2,1,2,3,3,3,2,3,1,1,2,1,3 | 44/59/4/17 | 0 | 1.2554×10⁻⁵ | 12 | 99 / 99 |
| 12177 (197) | 1.213332 | 1.169586 | −0.043746 s (−3.605%) | Medium | 4,3,2,1,2,3,2,1,1,2,3,1,3,3,3,1 | 56/73/4/22 | 2 | 4.4107×10⁻⁶ | 11 | 14 / 45 |
| 12178 (61) | 1.214152 | 1.283363 | +0.069210 s (+5.700%) | Medium | 4,2,1,1,3,3,1,3,2,4,1,1,1,1,3,1 | 57/75/5/21 | 3 | 5.9407×10⁻⁵ | 8 | 111 / 84 |
| 12185 (75) | 1.447333 | 1.335194 | −0.112139 s (−7.748%) | Medium | 4,3,1,2,2,2,1,1,3,3,3,3,3,3,3,3 | 48/63/4/18 | 2 | 3.5465×10⁻⁶ | 13 | 124 / 139 |
| 12194 (38) | 1.201052 | 1.204405 | +0.003353 s (+0.279%) | Medium | 4,3,3,4,3,1,3,3,1,1,3,1,1,3,3,2 | 62/81/5/24 | 0 | 2.2065×10⁻⁵ | 11 | 59 / 54 |
| 12196 (40) | 1.354194 | 1.316007 | −0.038187 s (−2.820%) | Medium | 4,3,1,1,3,2,3,3,2,2,2,4,3,3,1,4 | 45/59/3/17 | 0 | 2.0921×10⁻⁵ | 13 | 100 / 102 |

Every first-decision bank had four candidates (F7's proposal plus up to three distinct count-matched layouts); later bank sizes vary as shown. Exact per-node replica relocation counts were **not saved**, so layout-change callbacks are only a coarse proxy, not replica churn. Request-move totals are a separate simulator metric. First-decision score margin, decision time, chosen candidate, score spread and target counts are also in the [reproducible per-trace CSV](../../results/host-network/outcome-window-study/near-boundary/graph-set-eval-variance-per-trace.csv); machine-readable summary and feature checks are in the adjacent [JSON](../../results/host-network/outcome-window-study/near-boundary/graph-set-eval-variance.json).

### Retrospective separator and interpretation

The only single-threshold feature that perfectly separates the 5 directional wins from the 3 losses in this sample is the **first-decision Graph–Set score spread** (maximum minus minimum candidate score). The largest spread among wins is 2.0921×10⁻⁵ (seed 12196); the smallest among losses is 2.2065×10⁻⁵ (seed 12194). Their midpoint, 2.1493×10⁻⁵, yields 5/5 wins and 0/3 losses on these same eight traces. Demand, first-decision candidate count, target replica counts, decision time, score margin and individual first-decision score fields did not provide a perfect single-threshold split. Since one feature already separates the sample, no two-feature rule was searched; doing so would add post-hoc rule selection without independent data.

This score-spread result is a **retrospective gate candidate, not a validated operating rule**: both the feature and cutoff were examined against the same eight outcomes, and the sample is small. Score spread is an uncalibrated model-output dispersion, not demonstrated confidence that its chosen layout is better. It does not establish that the selector should defer when score spread is high or that a gate would improve P99. The saved first-decision records do make score spread available at decision time, after candidate scoring and before layout application; the F7 full-run P99 does not.

The final-development comparison's accurate framing is: **the outcome-supervised Graph–Set selector chose among F7's count-matched proposal and up to three deterministic MILP-generated alternatives at each scheduled re-layout; F7 retained its sizing/count targets, router, mover and lifecycle behavior.** It was not demand-gated: the saved evaluation code scored the bank and selected the minimum predicted P99 at every scheduled callback. On MapReduce, Graph–Set's arithmetic mean P99 was 1.2417 s versus F7's 1.2575 s, and its paired geometric-mean P99 was 1.14% lower than F7. It was lower than F7 on 5/8 traces by strict sign, but only 3/8 traces were wins over Ridge; its 3.53% paired geometric-mean advantage over Ridge therefore remains variance-limited and fails the registered 6/8 recurrence gate. The 5/8 split includes two near-zero sign changes. The same-sample score-spread separator is an unvalidated diagnostic, not yet a defensible decision gate.

**Decision:** record a variance-limited aggregate Graph–Set result and the unvalidated score-spread hypothesis; do not claim a demand-gated transformer contribution. The shuffle-concentration guard is closed for its tested candidate family, and no set-transformer guard model, additional transformer training, new trace, or architecture variant is justified by this saved-data characterization. The saved-data analysis runner is `output/data-analysis/graph_set_eval_variance.py`; outputs are the linked JSON and CSV above.

## Cross-workload saved-data check of the score-spread hypothesis (2026-12-13)

The MapReduce midpoint cutoff was kept fixed at `2.1493062376976013e-05`; it was not refit by workload. The MapReduce direction is **lower spread predicts a better (lower) Graph–Set P99 change**. For this descriptive table, a near-tie is an absolute Graph–Set versus F7 change below 1 percentage point. That boundary matches the two sub-1% MapReduce wins previously described as near-ties; it is not a registered materiality gate.

All Graph–Set and F7 arrival and completion-cohort hashes matched for every saved trace. Each workload has n=8 traces from the same eight source rows, so these are paired cross-workload checks on shared source windows, not 24 independent traces. Each CI is a descriptive 20,000-resample bootstrap over source rows within that workload. A positive Spearman correlation means larger score spread is associated with a worse Graph–Set P99 change, matching the MapReduce direction.

| Workload | n | Material wins / near-ties / material losses (±1%) | Low-spread group: win / tie / loss | High-spread group: win / tie / loss | Spearman ρ (spread, ΔP99%) and 95% row-bootstrap CI | Same point direction as MapReduce? | CI supports same direction? |
|---|---:|---|---|---|---|---|---|
| MapReduce (reference) | 8 | 3 / 4 / 1 | 3 / 2 / 0 (n=5) | 0 / 2 / 1 (n=3) | 0.881 [0.241, 1.000] | Yes | Yes, descriptive only; cutoff was derived here |
| Video | 8 | 2 / 4 / 2 | 1 / 1 / 1 (n=3) | 1 / 3 / 1 (n=5) | −0.119 [−0.926, 0.848] | No | No |
| ExCamera | 8 | 3 / 4 / 1 | 2 / 4 / 1 (n=7) | 1 / 0 / 0 (n=1) | −0.405 [−1.000, 0.418] | No | No |
| ML | 8 | 0 / 8 / 0 | 0 / 2 / 0 (n=2) | 0 / 6 / 0 (n=6) | 0.483 [−0.081, 0.871] | Point direction only; all outcomes are near-ties | No |

At the fixed MapReduce cutoff, Video and ExCamera point in the opposite direction; ML has the same correlation sign, but all eight outcomes fall inside the ±1% near-tie band. None of the three other workloads has a bootstrap interval excluding zero in the MapReduce direction. ExCamera's high-spread group contains one trace, so that group contrast is especially limited. **Only one of three workloads has the same point direction, and none establishes it with a CI.** The registered interpretation therefore closes the cross-workload gating hypothesis: the MapReduce score-spread split remains a MapReduce-specific, same-sample post-hoc pattern, not a general operating signal.

This does not invalidate the measured MapReduce aggregate comparison. It means the score-spread pattern should not be presented as a deployable guard or as evidence that the transformer knows when to trust itself. No fresh traces, simulations, training, or architecture variants were used. The reproducible analysis is `output/data-analysis/graph_set_score_spread_crossworkload.py`; the per-trace table and detailed summary are [CSV](../../results/host-network/outcome-window-study/near-boundary/score-spread-cross-workload-per-trace.csv) and [JSON](../../results/host-network/outcome-window-study/near-boundary/score-spread-cross-workload.json).

## Dissertation framing after the saved-data check

Across the project's twelve settings and three transformer architectures, no learned model has shown a consistent advantage over the applicable simple-rule comparator. The outcome-supervised Graph–Set selector is the one measured in-system transformer result with a MapReduce aggregate advantage: it was lower than F7 on 5/8 traces by strict sign (three substantive wins and two near-tie wins) and had a 3.53% paired-geometric-mean advantage over Ridge, but beat Ridge on only 3/8 traces and failed the recurrence gate. The selector used F7's count targets and a small MILP-generated candidate bank at every scheduled re-layout; **the final comparison was not demand-gated**. The first-decision score-spread split did not replicate across workloads and remains a post-hoc MapReduce pattern. Present the systems result with its variance limitation, and close the score-spread gating hypothesis.

## Bounded MapReduce input-gap comparison (saved banks only, 2026-12-13)

This bounded comparison tests the concrete input-gap hypothesis that the old Graph–Set adapter collapsed queues to one total per node and did not expose HOST-1 transfer costs, while the linear comparator already used function-level queue/work features. It uses no simulator outcomes beyond the archived candidate banks and launches no new simulations.

### Frozen inventory and metrics

The source-row split was frozen before fitting. The training side contains 24 rows and 96 MapReduce decision banks (four callbacks per row); the validation side contains eight disjoint rows and 32 banks. The eight final-development controller traces remain descriptive only because their candidate layouts and per-candidate outcome banks are not archived. The split manifest is `output/data-analysis/outcome-supervised-layout-v2/split-manifest.json`; the input freeze, including every bank checksum, is `results/host-network/outcome-window-study/near-boundary/input-gap-comparison-freeze.json` (SHA-256 `bb67e4d912f952cf11f5b1381c5fde8c5a5b485813d0798688599b72a6a02119`).

The primary metric is the selected candidate's full-run P99 change relative to the F7 candidate within the same bank, reported per bank and macro-averaged by source row. A material win/loss is at least 1 percentage point lower/higher than F7; smaller changes are near-ties. Secondary metrics are selection regret in seconds relative to the best archived candidate, top-1 best-candidate rate and nDCG@3. Graph–Set checkpoints use the fixed 80-epoch, AdamW, three-seed recipe (17/29/43) and validation-regret selection already used by the outcome-window study. This makes the eight-row validation set a held-out bank set for the fit, but not an untouched post-selection test: Graph–Set epoch/seed selection uses it.

### Inputs compared

The old-input Graph–Set uses the existing adapter: aggregate queue length per node and the original three candidate-layout channels. The revised Graph–Set retains the same hierarchical graph and candidate-set architecture, then adds per-function/per-node queue length, proposed per-function replica count and an input-time HOST-1 transfer-seconds channel. Revised Ridge uses the same candidate banks and adds the corresponding queue-work, no-replica queue-work, HOST-1 transfer-seconds and expected cross-host-MB-rate features. The transfer feature is computed from the observable workflow DAG edges, candidate replica fractions, host map and the frozen `host1-lan-120.json` rates (2,000 MB/s same host and 120 MB/s cross host); it is an expectation, not realized future traffic.

### Validation-bank result

| Selector | Mean selected P99 (s) | Geometric ratio to F7 | Mean regret (s) | Material wins / near-ties / losses vs F7 | Top-1 | nDCG@3 |
|---|---:|---:|---:|---:|---:|---:|
| Old-input Graph–Set | 1.2894 | 0.9914 | 0.00337 | 5 / 26 / 1 | 68.8% | 0.941 |
| Revised Graph–Set | 1.2980 | 0.9979 | 0.01198 | 5 / 25 / 2 | 62.5% | 0.954 |
| Revised Ridge | 1.3096 | 1.0043 | 0.02356 | 0 / 31 / 1 | 46.9% | 0.844 |

The old-input Graph–Set selected lower P99 than revised Ridge on seven of 32 banks and higher P99 on two; its geometric ratio to revised Ridge was 0.9871. Revised Graph–Set selected lower P99 than revised Ridge on eight banks and higher on four; its geometric ratio to revised Ridge was 0.9936. By the frozen primary metric, revised Graph–Set did not improve on the old-input Graph–Set: its mean selected P99 was 0.67% higher and its mean regret was larger. It did improve the ranking diagnostic slightly (nDCG@3 0.954 versus 0.941), but top-1 selection fell from 68.8% to 62.5%.

### Interpretation

**Decision: the input-gap hypothesis is not supported as an explanation for the earlier Graph–Set result.** Revised Graph–Set did beat revised Ridge in this saved-bank aggregate (geometric ratio 0.9936; eight banks lower and four higher), but it did not beat the old-input Graph–Set: its selected-P99 mean and regret were both worse. The revised features therefore did not recover a missing advantage; they changed the ranking slightly without improving the strongest existing adapter. The nDCG increase alone is insufficient to claim a transformer contribution, especially because the same validation rows selected the Graph–Set checkpoint. The result is a bank-selection diagnosis, not a new closed-loop controller result: no arrivals, service draws, request moves, re-layouts or simulator metrics were generated here. The comparison script is `output/data-analysis/compare_graph_set_input_gap.py` (SHA-256 `9279e7a7582dd833d34255feed3e412b0511a051533955612402dd174965a8ee`), and outputs are in `results/host-network/outcome-window-study/near-boundary/input-gap-comparison-{results,per-bank.csv,per-row.csv}`.
