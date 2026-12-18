---
title: "Wiki Log"
type: synthesis
created: 2026-04-15
updated: 2026-12-17
status: review
author: llm
---

# Wiki-Log

## [2026-12-15] preflight | Block SA surrogate
- Inventoried 96 MapReduce training states across 24 source rows. Running and proposed layouts are stored separately. Required mover, redirect, queue-history and placement-persistence features are absent from saved snapshots.
- Six matched repeatability replays on three states gave identical P99 and event hashes. This checks deterministic replay with fixed service draws only. Stage 0 remains on hold, with no expanded bank or training. See [[block-sa-surrogate-test]].

## [2026-11-29] train | Closed-loop Graph–Set F7 router
- Registered a training-only objective using the eight preselected states and 24 full-run candidate outcomes from seeds 1303–1304; evaluation traces remain unopened.
- Added `testbed/diag/train_graph_set_f7_router_v2.py`; the pilot minimizes predicted equal-weight relative log mean/P99 latency, with pairwise ranking loss and no F7-router fallback.
- The checkpoint and in-sample fit report are local, ignored research outputs; no evaluation was run.
- Added a versioned `latency` ranking mode to the router so the new checkpoint's runtime rule matches its training target; the original v1 `joint_win` mode remains the default.
- Registered a fresh matched comparison and reserved evaluation seeds 1305–1306 by metadata-only scan (1,200 archived result metadata rows and 11 manifests); no evaluation outcomes were read for selection.
- Evaluation design: ML and MapReduce, nominal ρ=0.5 uncapped, ten nodes, CAP-W2 rounded, HOST-1; original F7 versus the frozen v2 router, with all other F7 mechanisms held fixed.
- Completed all 8 matched cells with matching arrival/layout hashes, full completion and zero no-destination decisions. The closed-loop router still regressed: pooled per-seed mean/P99 were 5.08/11.44 s vs F7 1.17/4.37 s on ML, and 8.15/14.14 s vs F7 1.38/3.43 s on MapReduce. Moved requests rose sharply; seeds 1305–1306 are consumed and will not be tuned against.

## [2026-04-15] meta | Projekt initialisiert
- Ordnerstruktur angelegt
- Schema-Dokument (CLAUDE.md) erstellt
- Index und Log initialisiert
- 2026-10-13 · task · plan=faas-edge-adaptation · Task 0 done: project scaffolded in place at D:\DFPS implementation (template merged without overwriting; methodology=quantitative); gap evaluation moved to input/description/dfps-gap-evaluation.md; ledger created; library at ./library
- 2026-10-13 · note · plan=faas-edge-adaptation · Existing DFPS re-implementation found in the project (dfps/, tests/, PLAN.md, STATUS.md; phases 0-7 done: simulator, NSGA-II, matching, SA, Heu, RL). Relevant to Tasks 6, 7, 9; reuse decision pending user approval
- 2026-10-13 · deviation · plan=faas-edge-adaptation · Tasks 6/7/9: user approved extending the existing dfps/ package in place instead of adopting faas-sim or building a new simulator (Task 6 decision = reuse dfps/sim.py; Tasks 7/9 scope reduced to audit vs E1-E6 corrections, non-stationary workloads, oracles, extra metrics). Tasks 8/10 validation criteria unchanged.

## [2026-10-13] acquire | plan faas-edge-adaptation, Task 1
- Added 13 corpus PDFs (copied) and downloaded 8 open-access PDFs (incl. jayanthi2026quantum, Springer gold OA); 6 manual: input/bibliography/acquisition-todo.md
- Library keys differ from plan keys; mapping in input/bibliography/acquisition-log-2026-10-13.json
- Corrections: wei2020optimal arXiv id is 2010.11443 (plan had 2010.11251); joosen2024serverless published EuroSys 2025 (key joosen-2025-cold-starts); guo2026popularity issue year 2026
- Unverified (no DOI) entries: exton-2024-raptor, shahrad-2020-serverless-wild, wei-2020-robustness-consistency, purohit-2018-online-algorithms-predictions
- PDF size scan (optimize-pdf.py) skipped: ghostscript not installed; sizes unchecked

## [2026-10-13] acquire | reconcile, Task 1 closed
- User supplied the 6 manual PDFs; registered via add-to-library (sun-2026-hybrid, lei-2026-adaptive, farhadi-2021-service, rausch-2021-optimized, xu-2023-stateful, yang-2025-multi-objective). Library: 27 PDFs, all 27 plan sources on disk; acquisition-todo.md empty
- Version caveats: Sun = journal pre-proof; Xu = accepted author version
- 2026-10-13 · ingest · [[nguyen-2025-taming]] · focus: «G0 novelty gate for D1/D2/D3: MPC horizon, trigger policy, forecast-error robustness, workflows/DAGs, edge placement, admission, coupled placement-dispatch; traces, baselines, metrics» · verdict D1 partial, D2 clear, D3 clear

- 2026-10-13 · ingest · [[jayanthi-2026-quantum]] · focus: «G0 novelty gate for D1/D2/D3 (when to reconfigure, forecasts with guarantees, overload admission, placement-dispatch coupling)» · verdict: D1 clear, D2 clear, D3 clear (minor single-function overlap); new pages [[bi-level-scheduling]], [[faas-sim]], [[azure-functions-trace-2021]], [[globus-compute-dataset]]

- 2026-10-13 · ingest · [[lei-2026-adaptive]] · focus: «Novelty gate G0 (plan faas-edge-adaptation): when-to-reconfigure, forecasts with guarantees, overload admission, placement-dispatch coupling»

- 2026-10-13 · ingest · [[sun-2026-hybrid]] · based_on: original (journal pre-proof, not Version of Record) · focus: «G0 novelty gate: when-to-reconfigure, forecast robustness, admission control, placement-dispatch coupling; trace, baselines, metrics, DFPS comparison» · verdict D1 clear, D2 partial, D3 partial · entities: [[dqlws]], [[lyapunov-drift-plus-penalty]], [[delay-sensitive-tolerant-workflow-classes]]
- 2026-10-13 · ingest · [[exton-2024-raptor]] · focus: «duration, arrival and cold-start distributions, workflow shapes, evaluation method for simulator parameterisation (plan Task 3)» · new pages [[raptor]], [[speculative-execution]], [[heavy-tailed-function-durations]]
- 2026-10-13 · ingest · [[liao-2025-adaptive]] · focus: «G0 novelty gate: when-to-reconfigure, forecast robustness, admission control, placement-dispatch coupling; traces, baselines, metrics, DFPS comparison» · verdict D1 clear, D2 clear, D3 partial · new pages [[egat-scheduler]], [[event-driven-two-stage-scheduling]]

- 2026-10-13 · ingest · [[ma-2025-online-deployment]] · focus: «prediction and pre-deployment as baseline design: triggers, guarantees (Thm 1, Thm 2), assumptions, workloads/baselines/metrics, overload handling, relation to DFPS (plan Task 3)» · new pages [[ebro]], [[opts]], [[function-calling-probability-prewarming]], [[randomized-rounding]]
- 2026-10-13 · ingest · [[liu-2025-sdser]] · focus: «prediction and pre-deployment as baseline design: Bayesian hop prediction, pre-deploy trigger, Mosa scheduling, workloads/baselines/metrics, forecast-error handling, controller requirements (plan Task 3/17)» · new pages [[sdser]], [[deathstar-benchmark]], [[bayesian-hop-prediction]], [[dynamic-dag-workflow]], [[predictive-pre-deployment]]
- 2026-10-13 · ingest · [[guo-2026-popularity-aware-caching]] · focus: «online guarantees and assumptions, popularity shifts, update trigger, workloads/baselines/metrics, relation to DFPS, D1, D3 (plan Task 3)» · new pages [[olcfs]], [[layer-wise-container-caching]], [[combinatorial-multi-armed-bandit]]
- 2026-10-13 · ingest · [[wei-2020-robustness-consistency]] · focus: «H1b forecasts with worst-case guarantee for keep-alive: ski-rental/online theorems, consistency-robustness trade-off, randomized vs deterministic hypotheses, reuse of a trust parameter (plan Task 3)» · arXiv v1 file of the NeurIPS 2020 paper
- 2026-10-13 · ingest · [[zolfaghari-2025-dynamic-function-placement]] · focus: «reproduction parameters (Table 2), errata E1-E6, evaluation protocol, evidence for D1-D3 (plan Task 3)» · new pages [[dfps]], [[dfps-printed-errata]], [[periodic-replacement-and-rescheduling]]
- 2026-10-13 · repair · [[purohit-2018-online-algorithms-predictions]] · theorems verified against PDF (numbers unchanged); new concept pages [[consistency-robustness-tradeoff]], [[non-clairvoyant-scheduling]], [[container-keep-alive]]; back-links added to [[ski-rental]], [[learning-augmented-online-algorithms]]
- 2026-10-13 · ingest · [[farahani-2026-clusterless]] · focus: «novelty gate G0: does ClusterLess pre-empt D1 (when to reconfigure), D2 (overload admission, critical-path dispatch), D3 (coupled placement-dispatch)?» · new pages [[clusterless]], [[execution-mode-selection]], [[deadline-feasible-offloading]]
- 2026-10-13 · ingest · [[jia-2025-faaspr]] · focus: «novelty gate G0: re-placement timing, forecasts with guarantees, admission control, placement-dispatch coupling (D1-D3 verdict)» · new pages [[faaspr]], [[faasflow]], [[horizontal-vertical-grouping]], [[migration-minimizing-placement]], [[multi-stage-lp-routing]]

## [2026-10-13] gate | G0 novelty, plan faas-edge-adaptation
- Full-text reads: Sun, Lei, Jayanthi, Nguyen, Liao, FaaSPR, ClusterLess (+ Guo for guarantees). No direction pre-empted: D1 clear, D2 partially overlapping (admission/goodput open), D3 partially overlapping (differentiator: placement scored by dispatch response on upcoming requests; position vs FaaSPR). Ledger updated; G0 PASS
- Deviation: Task 2 additionally ingested Liao, FaaSPR, ClusterLess (flagged A-grade by the literature scan); plan listed 4 sources
- Deviation: Huawei F2 source: plan said "Public 2023 per-second"; the release has per-minute only for Public 2023 (26 days, 5093 functions); per-second exists only for Private 2023. F2 = Public 2023 per-minute; Private per-second (file not yet downloaded: Drive quota) for sub-minute checks only

## [2026-10-13] data | Task 4 datasets
- Azure 2019 + 2021, Huawei Public/Private 2023 per-minute, Huawei 2025 Region 1 cold starts, SeBS-Flow workflows (branch feature/workflows) acquired and extracted; sha256 in input/data/checksums.sha256; provenance in input/data/README.md
- Not obtained: Huawei Private 2023 per-second (Drive quota exceeded; user may fetch manually)

## [2026-10-13] task | Task 6 harness decision
- Decision: extend dfps/ in place (output/data-analysis/sim/DECISION.md). faas-sim steps not run. Open finding: current simulator misses the plan's runtime budget (about 15-30 min wall per simulated 30 min at 80 nodes); to be profiled in Task 7/8

## [2026-10-13] gate | G1 trace practicality (Task 5), results in output/data-analysis/results/g1_trace_screen.json
- D1: PASS by the literal rule (F2 deviation share 49.0% vs Poisson null 40.8%); change points/h F1 0.184, F2 0.008 (< 1): demand at minute scale is mostly smooth in both traces. D2: PASS via F2 (13.3% overloaded windows), F1 0.02% (KILL). Azure 2021 duration SCV 27.8 overall, per-function median 1.93
- Operationalisations fixed before running: z-scored series for PELT (own prefix-sum PELT, matches ruptures on a test series); aggregate top-200 load for D2; pass = threshold in >= 1 real family. ruptures too slow for 800 series

## [2026-10-13] task | Task 7 simulator extensions (in place in dfps/)
- Added: extended metrics (percentiles, SLO-goodput, rejection, warm-idle, decision timing), admission/exec-sampler/controller hooks, event-log hash, dfps/traces.py (thinning, rho calibration, regime shifts, empirical sampler). 51 fast tests pass
- Optimised matching.py (faster gather, de-duplicated spanning trees): 1.4x, outputs verified identical on 45 schedules. Profile: scheduling (kbest_tree) is about 95% of wall time at about 15 ms per arrival, so one simulated hour at rho = 0.85 costs about 36 min wall; the plan's 10 min budget is not met
- Deviation (runtime rule of Task 8): headroom runs use shortened windows (15-30 simulated minutes) and process-level parallelism; to be fixed with the Task 8 measurement
- Deferred: link contention, Huawei cold-start sampler, scale-to-zero

## [2026-10-13] task | Task 8 simulator validation: PASS (output/data-analysis/results/g2_validation.json)
- M/M/c: all 9 cells within 5% of Erlang-C (max 3.2%, c=16 rho=0.5, where the mean wait is only 0.001); Little's law, conservation, determinism pass
- Runtime budget NOT met for one simulated hour (20 min wall at 80 nodes, 19 ms/arrival): per plan, headroom runs use 30-min windows (about 10 min wall)
- Finding: at nominal rho = 0.85 on aggregate capacity, random placement leaves the 80-node system saturated (123 of 5230 requests unfinished, mean makespan 276 s) because of per-function load imbalance (A-16); load calibration must account for it (Task 9/10)
- Corrections: wrong hand-typed Erlang-C reference (1.714 -> 9/7) fixed; waits are autocorrelated so batch-means SE is used (iid SE understated noise about 7x)

## [2026-10-13] task | Task 9 controllers and variants
- Added: SA best-so-far (E3), critical-path matching objective (E5 variant), Sol.snapshot/restore, dfps/controllers.py (RateChangeTrigger, QueueThresholdAdmission, affinity_greedy_placement), dfps/variants.py (B_STAR, AS_PRINTED), 8 new tests; 65 fast tests pass
- B* departs from PLAN.md L-1 ("return last solution") by adding best-so-far; erratum numbering of the gap evaluation (E1-E6) differs from PLAN.md/DEVIATIONS.md (E-1, E-2, E-5, E-6)

## [2026-10-14] deviation | G2 reproduction, waiting-list retries in overloaded cells (plan Task 10)
- Cause: once node storage is exhausted (deep overload, Uniform x2.0 and heavier Pareto cells), arrivals fail placement and wait; the original rule retried the whole waiting list after every task completion (A-24), costing ~36 ms per request: a x2.0 job did not finish in 13 h. A 1 s retry throttle alone did not bound the cost (each round re-tried the whole growing list; 7 x2.0 jobs ran >3.8 h)
- Fix (Sim options, default = original behaviour, event hashes unchanged): retry_min_interval = 1 s and retry_max_attempts = 10 per round (round-robin) in the overloaded cells only (Uniform x2.0; Pareto x0.5, x1.0, x2.0). Cells Uniform x0.25-1.0 and Pareto x0.25 never used the waiting list (n_retry_rounds = 0) and keep the original behaviour; verified identical event hashes for a x1.0 job with the throttle on
- Pareto x0.5 (3 of 10 jobs had used the waiting list) and Uniform x2.0 were re-run under the new rule; earlier results moved to results/g2_reproduction_superseded/
- Caveat: overloaded cells measure backlog more than scheduling quality; their makespans include extra planner queue delay. Reported with this caveat

## [2026-10-14] bug | G2 batch stall: livelock in the retry throttle (found with py-spy), fixed
- Root cause (verified): the throttled retry event re-tested `now - last_retry >= 1.0`; for ~0.04% of times (t + 1.0) - t rounds to 0.9999999999998, the test failed and the event re-scheduled itself at the same timestamp forever (simulated clock frozen, CPU at 100%). py-spy stack samples of a hung job all sat in _ev_retry -> _maybe_retry -> _at; reproduced deterministically at t = 7.1997616808981535
- Fix: the retry event retries unconditionally (it is scheduled at the earliest allowed time); plus a guard that raises if > 5e6 events occur at one timestamp. Regression tests added (69 pass). Runs that did not livelock are unchanged: re-running a finished capped job (pareto_x1.0_s10, SR, 96 retry rounds) gives the identical event hash
- Correction of earlier diagnoses: the 13 h stall of the FIRST batch (no throttle) was the genuine retry storm (measured); the stalls of the second (throttle) and third (throttle + cap) batches were this livelock, not the cost of retries or of annealing as I had suspected. The throttle + cap stay (they bound the retry cost); job errors are now written to <tag>.err instead of stopping the batch

## [2026-10-14] bug | G2 batch: crash "cannot reroute" under storage exhaustion, fixed (A-25b)
- After the livelock fix, 3 Uniform x2.0 jobs (seeds 4, 6, 10) raised: a request's planned node lost its instance to a DFPS re-plan and no node holding the function had free storage for its states (A-25 reroute had no fallback)
- Fix (A-25b, a modelling choice the paper does not cover): the request stays on its node with its storage and retries the reroute every 1 s of simulated time; counted as n_parked. Regression test added. Runs that never reached this branch (all finished results) are unchanged; batch restarted so all 22 remaining jobs use the fixed code

## [2026-10-15] fix | trace loader: top-function selection used the whole trace (test leak), fixed before any tuning
- dfps/traces.load_counts chose the top-200 functions by volume over the full trace, so the test span influenced selection. Now chosen by DEV-span volume only (same functions for the test span); F1 selection is two-pass and memory-safe. Old caches deleted; nothing had used them yet
- Note: G1 (Task 5, decided 2026-10-13) used the first 15 days of Huawei Public 2023 as dev (57.7%); the loader uses exactly 60% of minutes (15.6 days). Small difference, G1 not re-run
- Added: dfps/sebsflow.py (6 SeBS-Flow apps unrolled with the paper's Table-4 parameters; DFPS Fig. 1 read from the rendered figure), traces.build_trace_scenario (plan workflow mix: 6 SeBS-Flow + Fig. 1 + 8 Alibaba; F1/F2/F3 arrivals calibrated to rho), bottleneck_utilisation
- Finding (smoke test): at aggregate rho = 0.7 the initial NSGA-II placement leaves a few functions at 1.6-2.7x their instance capacity (F2 median function load 0.017); recorded per run in the T* tuning
- 2026-10-15 · synthesis · [[bottleneck-register]] · created: recorded (11) and possible (8) bottlenecks with evidence files

## [2026-10-15] gate | G2 harness validity: PASS (Task 8 validation + Task 10 reproduction)
- 80 jobs (Uniform/Pareto x scales 0.25-2 x 10 workloads), output/data-analysis/results/g2_reproduction.json. B*: claims (i), (ii), (iii) all reproduce (3/3); DFPS as printed: 2/3 ((ii) fails at Pareto x0.5-2.0 because SG with the printed Eq. 3 placement is no better than SR: E1 makes the placement objective degenerate)
- Not reproduced: the paper's Uniform result (DFPS about equal to SG); here B* is about 3x better than SG at every Uniform scale
- As printed minus B* mean makespan: +0.7 s (U x0.25), +15.6 s (U x1.0), +47.7 s (U x2.0), +70.1 s (P x2.0); P99 up to 25% higher
- Caveat: Pareto x2.0 static methods left up to 5,921 requests unfinished (SR 2,956, SG_abs 918); their means are over completed requests and biased low; DFPS variants finished all
- Remaining Task 10 step: T* tuning (running next)

## [2026-10-15] task | Task 11 (D1 headroom) implementation, operationalisations (before any result)
- Controllers in dfps/oracles.py, runner output/data-analysis/d1_headroom.py, 5 new tests (tests/test_oracles.py)
- P_true: B* driven by the true mean per-function rates of the next T*; per-node split by the measured share of the last window
- P_fc: truth x mean-one lognormal error (sigma 0.25/0.5/1.0) per (window, function). Deviation: not a seasonal-naive forecaster (F3 has no season; 15-min windows hold no season)
- O1 as in the plan (DP over 10-s slots; keep vs switch to the placement computed from the slot's true rates via affinity-greedy; Erlang-C slot cost + cold-start switching cost; evaluated in full simulation). Simplifications: queues pooled per function, transfers ignored in the DP
- Smoke test (tiny F3 scenario) showed O1 can LOSE to B* (P99 141 vs 120): O1 changes placement only and never re-plans requests, so it is not a guaranteed upper bound. Kept O1 as pre-registered; added two diagnostics outside the decision rule: S_MEAN (static greedy from window-mean true rates) and O1_BSTAR (O1 switches + B* annealing every T*). If O1 < B* at scale, D1 must not be read as KILL without these
- Windows: 15 simulated min + 60 s warm-up (same as T* tuning) so the 540 base runs fit the 12 h timebox (+50% overrun rule); P_fc runs only if H1b condition (a) can pass (h_forecast CI-low >= 0.10 in some family)
- Decision unit: family-level CI pools the 3 load levels (30 paired instances); per-cell CIs reported
- 2026-10-15 · bug · O1 DP queue cost overflowed (Erlang-C factorial with pooled instance counts in the hundreds); replaced in oracles.py by the stable Erlang-B recursion (equal to queueing.fst within 1e-9 where both work; test added); prep restarted. B* itself is unaffected (per-node counts <= 25)

## [2026-10-15] task | Task 10 closed: T* = 4 s (F1), 8 s (F2), 2 s (F3); output/data-analysis/results/g2_tstar.json
- U-shaped P99 vs period in all families (1 s: ~55k cold starts per 15 min; 64 s: imbalance accumulates); F2 4 s vs 8 s within 2% -> 8 s by the pre-set tie rule
- All runs at aggregate rho 0.7 had bottleneck utilisation 1.6-2.9 under the initial placement (see bottleneck register R1)

## [2026-10-15] interim | Task 11 (exploratory peek, 9 of 90 instances: F1, rho 0.5) — no decision taken
- P99 (s): B* 147-439; O1 (pre-registered) 399-3046, worse than B* in 9/9; S_MEAN (static affinity-greedy from true mean rates) 689-1505, worse in 9/9; P_TRUE worse than B* in 8/9; O1_BSTAR (O1 switches + B* annealing) better than B* in 8/9 (e.g. 349->221, 439->326)
- Reading: the pre-registered O1 is not an upper bound in this simulator: its switch targets (affinity-greedy placements, balanced in the pooled queueing model) perform badly once node-level matching and storage matter. If this holds, the pre-registered rule will yield KILL for D1 as an artifact of the oracle. Feeding true rates into DFPS's annealing (P_TRUE) distorts its estimates rather than helping. Exploratory signal: clairvoyant placement changes on top of B* help
- Action: grid continues unchanged; D1 decision deferred to G3 with the user (no rule changed)

## [2026-10-15] task | Task 12 (D2 headroom) implementation, operationalisations (before any result)
- Runner output/data-analysis/d2_headroom.py; scenarios traces.build_overload_scenario; Sim.record_requests; controllers.RejectSet
- F1/F2 windows by G1's rule on the top-200 aggregate (median minute provisioned at rho 0.7, window centred on a minute above capacity; F1 dev span has only 3 such minutes, so F1 windows peak at about 1.0-1.04, F2 at about 1.06-1.16); 15 trace functions from the window give the workflow mix. F3: rho 0.7 base + one 2-10 min burst at 1.2 or 1.5 (pooled as family F3, 20 instances)
- O2 = iterative hindsight shedding (reject in-window requests that missed SLO or did not finish in the previous pass; <= 4 passes; best pass counts) + critical-path dispatch (E5 variant). Approximate oracle: durations are re-drawn when the service order changes
- HEUR = queue-threshold admission theta = 1.0 x total slots (fixed, not tuned)
- Smoke test (tiny F3 x1.5 scenario): later shedding passes LOWERED goodput (2.88 -> 2.52); best was pass 0 (admit-all + critical-path). Same weak-oracle risk as O1; to be checked at scale
- Runs queued after the D1 grid (CPU)
- 2026-10-15 · decision-needed · Task 13 (D3): pre-registered O3 (K=32 simulation-scored candidates per period) measured at about 2-19 h per run vs about 10 min for a normal run; infeasible in the 14 h timebox. Options and recommendation in output/data-analysis/sim/D3_O3_feasibility.md; not implemented pending the user's decision
- 2026-10-15 · ops · D1 grid died at ~06:52 (BrokenProcessPool: workers were children of the ended Claude session); 120/540 runs saved. Resumed 12:10 as a detached process (survives session end), D1->D2 pipeline also detached. Task 11 timebox (started 04:27): 12 h = 16:27, +50% = 22:27; about 5 h were lost to the crash

## [2026-10-15] decision (user) | Task 11 overrun accepted; Task 13 design
- D1 grid: finish the full pre-registered grid (10 instances x 3 loads x 3 families, all controllers) although it overruns the 12 h + 50% limit by about 3-4 h; deviation logged here
- D3 (Task 13): option 2 of output/data-analysis/sim/D3_O3_feasibility.md. O3 scores K = 32 local-search candidates per period with the corrected queueing surrogate (true upcoming rates) on the full grid; the simulation-scored ranking is measured on a subset (1 instance per family x load, 8 candidates at sampled periods) and Kendall tau between the two rankings is reported (plan threshold 0.7). B* and the affinity-greedy heuristic are shared with the D1 grid (same scenarios, seeds, initial placement)

## [2026-10-15] deviation (user-approved) | headroom read as a lower bound from the best clairvoyant controller (D1-D3), decided BEFORE any headroom result was analysed
- Reason: early checks showed the pre-registered oracles are weak (O1 lost to B* in 9/9 instances seen; O2's later shedding passes lowered goodput in a smoke test). A clairvoyant controller that loses to B* gives no upper bound, so a KILL from it would be an artifact
- Rule change in the ANALYSIS only (no runs changed, D1 not restarted): headroom per instance = (B* - best clairvoyant) / B*, best over the controllers that use future information (D1: O1, O1_BSTAR, P_TRUE; D2: best O2 pass, already so; D3: O3). This is a LOWER bound on the true headroom
- Asymmetric reading: CI lower bound >= 0.25 in >= 2 families = GO (valid from a lower bound); if no family reaches 0.10 the outcome is reported as "no headroom found with these oracles", NOT as a pre-registered KILL. The pre-registered per-oracle numbers (h_total from O1 alone etc.) are still reported alongside
- Caveat: taking the best of several controllers per instance favours the envelope slightly (selection over 3 noisy runs); reported as such
- 2026-10-15 · ops · laptop hibernated; D1 stopped at 287/540 (last run 19:25), no errors. Resumed 20:58 (detached, PID 12084) with the D1->D2 pipeline re-armed

## [2026-10-16] deviation | D2 oracle O2 replaced by O2H (user chose option 3)
- Interim D2 (38/40): pre-registered O2 ~= B* (h about -1%, CI spans 0) -> KILL by rule, but the queue-threshold heuristic gives +183-317% SLO-goodput, so O2 is not an upper bound.
- Diagnosis (240 s debug, F1 s8): hindsight shedding only adds rejections; pass 1 kept 562/3873 requests, utilisation fell 0.56 -> 0.25, goodput 3.12 -> 2.84. Best pass was always pass 0 (admit all).
- O2H: hindsight-tuned threshold theta in {0.5,1,2} with critical-path dispatch, then <=3 repair passes (reject admitted misses, re-admit rejected arrivals at load < 0.8 x slots), best pass kept. Code: d2_headroom.py run_o2h; RecordingAdmission in dfps/controllers.py.
- B*, HEUR and old O2 results reused; O2H written to <tag>.o2h.json. Analysis reports pre-registered decision_D2 plus decision_D2_envelope_o2h (envelope = max(HEUR, O2, O2H)) and headroom beyond the heuristic.
- Queued detached (pipeline PID 1492) after the D2 pipeline PID 14680.

## [2026-10-16] decision | post-G3 oracle ablations parked
- D2 capacity bound computed (output/data-analysis/results/d2_capacity_bound.json): loose; O2H at 15-31% of pooled bound -> loss is placement timing on bottleneck functions during bursts.
- User: keep ablations A (bottleneck-first targets), B (O1+B* + admission on D2 scenarios), C (stage-1 burst predictor) in mind; run them in the design step after G3, after D2 and D3. Stored in input/ideas/post-g3-oracle-ablations.md; register entry P9.

## [2026-10-16] result | D1 and D2 decisions recorded
- D1 (540/540): envelope MAYBE (F1 23.1%, F2 42.2%, F3 4.2%); pre-registered O1 rule KILL.
- D2 (40/40 + O2H 40/40): envelope MAYBE (downgraded, heuristic captures 71-80%); pre-registered O2 rule KILL. O2H best pass always a static theta (0.5/1.0); no repair pass won. F2 beyond-HEUR mean inflated by F2_s9 (HEUR 0.61/s).
- Ledger G3 rows filled. Next: D3 (surrogate O3 + Kendall tau), then G3 stop for the user.

## [2026-10-17] reproduction | DFPS Figs. 5-7 (user request; not part of the pre-registered plan)
- Script output/data-analysis/fig567_reproduction.py: Fig. 5 scale 0.25-2.0 (8 pts), Fig. 6 nodes 20-160, Fig. 7 apps 5-40; Uniform + Pareto; SR, SG(|.|), DFPS=B*, Heu, RL; metrics makespan / utilisation / cold starts.
- First pass seeds 1-5 (paper: 10); G2 cells reused. Overload throttle as G2 when offered util >= 0.8 or G2-overloaded cell (flag stored).
- Smoke test passed for all 5 methods. Queued detached after D3 (PID 21052).

## [2026-10-17] deviation | D3 simulation-scored oracle O3S (user-approved design)
- Reason: surrogate O3 (pre-registered option 2) is 3.7-7.2x worse than B* on P99 and its scorer ranks no better than chance (tau about 0, about 570 checks); it replaced SA and used weak random-swap candidates.
- O3S (dfps/o3s.py, design output/data-analysis/sim/D3_O3S_design.md): B* SA unchanged every T*; every 30 s, 8 candidates (keep, affinity target, backlog-aware bottleneck-first target, two half-way moves, 3 local variants) scored by cloning the live simulator and running 30 s ahead on the true arrivals with the real scheduler (request-seconds); switch if > 2% better than keep.
- User choices: 27 runs (seeds 1-3 x family x load; reduced grid caps D3 at MAYBE), epoch/horizon 30/30 s, run right after D3 and before the Figs. 5-7 reproduction.
- Key comparison: O3S vs O1+B* on the same instances. Scorer noise floor: tau between two clone seeds (5 checks per run).
- Refactor: controllers.affinity_greedy_placement accepts counts; proportional_counts extracted (tests pass).

## [2026-10-17] bug | O3S half-way candidate could remove a function's last instance
- 4 of the first 21 O3S runs (F2_r0.5_s1, F2_r0.7_s3, F2_r0.85_s1, F2_r0.85_s3) failed on apply_placement's invariant (every function >= 1 instance). half_way now skips a replacement that would remove a function's last instance (fuzz test: 0 violations in 2,000 cases). The 4 runs were restarted with the fix at 09:02; completed runs are unaffected (the failing candidate was never applied).

## [2026-10-17] experiment | O3S long look-ahead (user request)
- Interim O3S (25/27): +2-6% vs B*, 8-58% worse than O1+B*; switches in only 6-12% of decisions (14/25 runs: none); scorer tau about 0.52. Reading: a 30 s look-ahead sees the switch cost (cold starts) but not its later gain.
- Variant O3S_h120: horizon 120 s, epoch 60 s, K = 5 (keep, affinity, bottleneck, two half-way moves; no local variants), seed 1 of every family x load (9 runs), 6 workers, started 10:03. Output <tag>.O3S_h120.json, analysis d3s_headroom.py analyze --long.
- Queue: main O3S analysis after its last runs; then O3S_h120 analysis; then Figs. 5-7.

## [2026-10-17] result + queue | O3S_h120 (9 runs, seed 1)
- O3S with a 120 s look-ahead beats B* and O1+B* in all 9 instances: vs B* F1 +42% (CI 24-52), F2 +62% (51-74), F3 +15% (9-20); vs O1+B* +36% / +36% / +11%. Switches in 93-98% of decisions; scorer tau 0.71-0.80. n = 3 per family -> decision capped at MAYBE.
- User: finish the Figs. 5-7 reproduction first, then extend O3S_h120 to seeds 2-3 (18 more runs, 27 total). Queued after the figure pipeline (d3s_headroom.py run --long --seeds 1-3; seed-1 runs are skipped as done).

## [2026-10-17] calibration | reproduction setting vs paper Fig. 5 (user: "valid and trustworthy, as close as possible to the paper")
- Stopped the uncalibrated Figs. 5-7 run (18/980 jobs; kept in results/fig567_uncalibrated_partial) and the queued O3S_h120 seeds 2-3 (re-queue after the figures).
- Gap: G2 setting at x1.0 gives mean makespan SR/SG/DFPS 337/296/81 s (Uniform) and 1193/1130/244 s (Pareto) vs about 15/15/15 and 270/230/90 s in Fig. 5; rankings match. At x0.25 Uniform our servers are 18% busy yet SR takes 63 s (paper 12 s at 28%): our unloaded critical path is about 19 s of execution (depth about 3 x 5.7 s), the paper's low-load makespan is about 11 s.
- Fig. 5 digitized by eye into output/data-analysis/results/paper_fig5_digitized.json. Calibration uses Fig. 5 only; Figs. 6-7 are the held-out check. Only open settings vary; Table 2 and the B* algorithm are fixed.
- Screen (calibrate_fig5.py, 8 settings x 12 scenarios x SR/SG/B*): base, load 0.5, load 0.25, pool 15, pool 60, distinct function per task, deterministic execution times, single-task Alibaba jobs included (new extraction data/alibaba_dags_lt60s_min1.json: 2,528,027 jobs, 42% single-task, mean 2.9 tasks; the old set required >= 2 tasks).
- Code: build_scenario(function_mapping="pool"|"distinct"); default unchanged.

## [2026-10-17] calibration | screen result and combination round
- Screen: 94/96 jobs (two pool-15 jobs stopped after about 6.5 h each; pool 15 ranks poorly anyway). Ranking by mean |log| makespan error vs Fig. 5: load x0.25 (x1.86), load x0.5 (x2.50), pool 15 (x3.76), single-task jobs (x3.95), fixed exec (x4.20), base (x4.42), distinct (x4.43), pool 60 (x5.19).
- Load x0.25 matches the Pareto ranking and the high-load end; Uniform low-load floor stays about 24 s (paper 12 s) even at 4% utilisation, so the floor is the workflow length (critical path about 19 s + transfers), not load. No setting reproduces Uniform SR ~ SG ~ DFPS yet.
- Combination round started (stage combo, 6 settings x 12 scenarios): load 0.25/0.125/0.35 with single-task jobs; load 0.25 + single-task + fixed exec; load 0.25 + fixed exec; load 0.25 + single-task + distinct functions.

## [2026-10-17] calibration | combination round, makespan breakdown, depth x mapping test
- Combination round (72 jobs): best load x0.25 + fixed exec (x1.80), barely better than load x0.25 alone (x1.86); Uniform low-load floor still 20-30 s vs paper 12 s.
- Makespan breakdown (makespan_breakdown.py, instrumented without changing the simulator; segments sum to the makespan exactly): at low load about 85% of makespan is execution along a critical path about 3 tasks deep (about 21 s); transfers about 1 s, planning wait 0, rerouting and queueing small. At Table-2 load SR spends 33 of 54 s queueing at 16% utilisation (per-function imbalance). The single-task test was confounded (its 15 draws happened to be deeper, 3.6 tasks).
- Utilisation check: paper Uniform x0.25 SR is 28% busy at 12 s; ours 16% (Table-2 load) and 4% (load x0.25). A lower load factor fits makespan only by idling the servers, so the paper's load is not lower than ours; the gap is workflow depth and balance across functions.
- Depth x mapping test started 22:32 at the paper's own load (no load factor): max critical-path depth 2 (with / without single-task jobs) and 3, each with shared pool vs one function per task.

## [2026-10-18] calibration result + Figs. 5-7 run (calibrated scenario)
- Depth x mapping test (72 jobs, Table-2 load, no load factor): best d2_any_distinct (Alibaba jobs < 60 s with longest chain <= 2 tasks, single-task jobs included; every task its own function): makespan off by x1.86 (same as load x0.25 but without changing the load), Pareto ranking holds, Uniform x0.25 SR/SG/DFPS 11/10/11 s vs paper 12/12/11. Mapping 'one function per task' beat the shared pool in every pair. Remaining gaps: Pareto low-load SR (22 vs 226 s), DFPS Pareto better than paper (26 vs 85 s at x1), utilisation about 1/3 of the paper's (definition unclear), Uniform x1 SR 26 vs DFPS 14.
- User approved adopting it for the reproduction. B* and baselines unchanged; only the scenario differs. fig567_reproduction.py now builds the calibrated scenario (results/fig567_cal, no G2 reuse); seeds 1-5, SR/SG/B*/Heu/RL, Figs. 6-7 are the held-out check. Smoke test passed for all 5 methods.
- Queued after it: O3S_h120 seeds 2-3 (d3s_headroom.py run --long --seeds 1-3).

## [2026-10-18] baseline diagnostic | why our Heu and RL beat the paper's by 4-20x
- Rankings (Fig. 5, calibrated): the order of SR, SG and B* matches the paper at every point (B* < SG < SR, as DFPS < SG < SR); every ranking difference comes from Heu and RL, which in ours are as fast as or faster than B*, in the paper 1.5-20x slower than DFPS.
- Keep-warm test (baseline_keepwarm.py; ondemand.py keep_warm option, default unchanged): releasing every container after its task (AB-H5's proposed default) or a 10/60 s idle timeout (AB-R4) raises Heu/RL makespan only from about 11-14 s to about 17 s at low load and from 35-53 s to 48-88 s at x2. Paper: 46-405 s. Keep-warm is a minor factor, not the cause.
- Volume check: the paper's Heu/RL show 35-58 thousand cold starts already at the lowest rate; our runs contain only 4.5-4.9 thousand tasks at x0.25 (36-39 thousand at x2), so even "every task cold" cannot reach the paper's counts. The paper's runs must contain about 10x more task executions (longer runs, bigger workflows or several instances per request), and its Heu/RL must have a large per-request delay that our adaptations do not have (paper Heu 199 s at 20% utilisation).
- Candidate causes not in the DFPS paper's text: MOSEC offloads to a cloud server (our RL is edge-only, AB-R1); Heu optimises cost, not delay (our AB-H3 makes node costs equal, so Heu becomes locality-greedy, which is good for delay); run length (A-21 300 s) unknown in the paper.

## [2026-10-18] result | O3S_h120 on 27 instances (seeds 1-3 x family x load)
- Headroom vs B* (P99, bootstrap CI): F1 +48.1% (36.2-59.6), F2 +40.7% (29.7-52.7), F3 +15.0% (9.5-20.5). vs O1+B*: +22.3% (8.1-34.9), +15.0% (2.8-26.8), +6.2% (0.0-12.0). Scorer tau 0.76-0.82 (>= 0.7). Switches in 76-85% of decisions.
- By the rule: lower bound >= 25% in F1 and F2 (GO pattern), recorded as MAYBE because of the reduced grid (27 of 90). Clairvoyant on arrivals 120 s ahead: an upper bound.

## [2026-10-18] baselines | B* vs Heu vs RL (mean and P99) and RL retraining
- 48 points of Figs. 5-7 (calibrated): best by mean RL 34, B* 9, Heu 5; by P99 RL 32, B* 10, Heu 6. B* wins when capacity is tight (Uniform x2, 20 servers, 35-40 apps; up to 4x better P99); RL/Heu win with spare capacity, B* 2-3x slower P99 under Pareto.
- Variant test (baseline_variants.py): Heu with Xu et al.'s 1-5 invocations per function reproduces the paper's high-load Heu (390 vs 405 s Uniform x2; 377 vs 295 Pareto x2) but not low load (36 vs 199 s); an untrained (random) RL reaches only 154 s vs the paper's 285 s (Pareto x2).
- RL retraining on the calibrated scenario started (experiments/train_rl.py --calibrated, 24 episodes x 90 s, 80 nodes, 10-35 apps; NER compares whole states so the node count is fixed at 80), then evaluated as RL_CAL on all 220 Fig. 5-7 cells.

## [2026-10-18] cheater | RL + look-ahead (RLLA), built and probed
- dfps/rlla.py + output/data-analysis/d1_rlla.py: RL places tasks unchanged; every 30 s a look-ahead (clone, replay true arrivals 120 s) chooses among: none, future-aware eviction (Belady-style: evict the function with least upcoming demand per container), eviction + pre-warming (margin 0.5 over a 60 s lead), optional recycle limits. ondemand.py gained prewarm(), evict_score, recycle_budget (all off by default; tests pass; earlier results unaffected).
- Probe on F2 rho 0.7 seed 1 (RL P99 483 s vs O3S_120 174 s): RL saturates all 1,235 slots, backlog grows, and it recycles about 80 containers per second. Pre-warming is impossible (no free slots); future-aware eviction changes the score by < 1%; limiting recycling makes it 16-19% worse. Interim reading: in saturated cases the room above RL comes from planned capacity + look-ahead (O3S), not from tuning RL's container lifecycle. Recycle limits dropped from the default candidate set.
- Queued: RLLA on the 27 O3S instances after d1_vs_baselines finishes.

## [2026-10-18] decision | Heu dropped from the remaining D1-vs-baselines runs (user)
- Heu runs at rho 0.7 took 2.5-5.3 h each (per-request planning under load); remaining runs projected at 1-2 days. Done Heu runs (F1 rho 0.5 all 10, F1 rho 0.7 most) are kept; RL and RL_CAL run on all 90 instances. Best existing method = best of B*, RL, RL_CAL (and Heu where run). RL was the best existing method in 9 of 10 F1 rho 0.5 instances; Heu in none.
- Restarted 21:50 (RL / RL_CAL only), followed by the RLLA cheater (27 instances).

## [2026-10-19] result | RL + look-ahead cheater (RLLA), 27 instances; envelope vs best existing method
- RLLA vs RL (P99): F1 +1.2% (0.0-3.0), F2 0.0%, F3 0.0%; the look-ahead kept plain RL in 753 of 756 decisions (future-aware eviction 3 times, pre-warming never). Pre-warming / eviction levers add nothing measurable above RL.
- Envelope (best cheater incl. O3S_120, O1+B*, O1, P_TRUE, RLLA) vs best existing (B*, RL, RL_CAL, Heu where run), 9 instances per family: F1 +34.9% (19.5-49.6), F2 +25.5% (11.9-39.8), F3 +10.2% (4.1-16.9). This supersedes the d1_vs_baselines "incl. O3S" figures (+30.4 / +16.6 / +8.7), which let the headroom go negative where all cheaters were worse than RL; with RLLA (which falls back to RL) the envelope is floored at RL, as it should be.
- Deck slide "Is the gap still open against the best existing method" updated with these numbers.

## [2026-10-19] run | O3S_h120 extended to all 90 instances (user)
- d3s_headroom.py run --long --seeds 1-10 (63 new runs; seeds 1-3 kept), then analyze; d1_rlla.py analyze is rerun afterwards so the envelope vs best existing method uses all instances where O3S exists (RLLA itself only on seeds 1-3, where it equalled RL).

## [2026-10-19] deck | D3 slides restructured (user)
- Removed the slide on the first (formula) D3 oracle; its outcome (3.6-6.5x worse than B*, tau about 0) is kept as one sentence on the D3 mechanism slide and in the summary row. New slide "The five options built every 60 seconds" (how each option is built, worked example, which option wins in the real runs: busiest-first 53%, data-affinity 46%, half-way about 1%). Mechanism slide now states how D3 addresses "DFPS never tests a layout with its scheduler": layouts are judged by replaying the real scheduler on the real next 120 s; the scheduler itself is unchanged.

## [2026-10-20] literature-review | positioning of the look-ahead / hybrid direction
- Extended input/bibliography/literaturguide.md (update section, 12 new rows with verification status), added 2 verified BibTeX entries (fuerst-2021-faascache, gupta-2025-hybrid-reactive-proactive), audit log input/bibliography/audit-log-2026-10-20.json. Library-first pass (29 docs): no local gaps.
- Findings: pre-warming, MPC, hybrid reactive/proactive, break-even keep-alive and workflow-aware pre-warming (ORION, Xanadu) all exist; O3S is a rollout policy; stage-1-burst idea (ablation C) is close to Xanadu / ORION. Not found: simulation-judged layout re-planning with the real scheduler for edge serverless workflows; explicit switching cost for serverless DAG re-placement; regime dependence vs RL. Tool limits: OpenAlex rate-limited, web index weak for 2025-26; no full texts read.

## [2026-10-20] literature-review | four papers supplied by the user, read
- Registered in the library as lei-2026-multi-agent, daw-2020-xanadu, deng-2022-dependent-function-embedding, ray-2020-proactive-placement (renamed from the 2026/2020/2022 user file names after title and author check). BibTeX added (DOIs from the PDFs; Deng without DOI).
- Findings (literaturguide.md section 6): Lei 2026 switches the control architecture on a reactive p95/p50 trigger, single functions, no capacity re-planning: not pre-emptive. Xanadu = just-in-time pre-warming along the most likely workflow path with an aggressiveness (look-ahead depth) parameter: closest prior art for the stage-based prediction idea (ablation C); cloud, no edge layout. Deng 2022 = offline DAG placement, online left to future work. Ray 2020 = proactive prefetching/migration for a mobile user, linear workflows.
- Reading depth: Lei in full; Xanadu, Deng, Ray key sections, not every proof; no wiki source pages yet.

## [2026-10-20] ingest | six sources, focus: prior art for look-ahead, simulation-judged, regime-aware container re-planning (D1-D3)
- Source pages created (depth standard, 10-12 Kernthesen each): [[gupta-2025-hybrid-reactive-proactive]], [[mahgoub-2022-orion]], [[lei-2026-multi-agent]], [[daw-2020-xanadu]], [[deng-2022-dependent-function-embedding]], [[ray-2020-proactive-placement]]
- BibTeX appended: mahgoub-2022-orion (the other five entries were added earlier today); keywords present on all six.
- Reading depth: ORION, Gupta, Lei, Xanadu, Deng and Ray read through the evaluation and conclusion; Deng's proofs (Lemma 1-2, Theorem 3) and Ray's Fig. 5-8 curves were not checked line by line.
- Result: none of the six pre-empts the combination (workflow-level edge layouts + simulator-clone look-ahead + regime trigger). Closest: Xanadu/ORION (stage-based just-in-time pre-warming, no edge, no queueing), Lei 2026 (regime switch on a reactive tail signal, control architecture only), Gupta 2025 (max of forecast and reactive replica count, no workflows).
- ORION page refs use printed USENIX pages (PDF page + 301); lint `PAGE-OUT-OF-RANGE` fixed accordingly.
- lint-wiki.py: 0 issues. Pending: master merge of the six new bibkeys (merge-bibs.py --report-only, plugin script, not run).

## [2026-10-20] result | D3 O3S_120 on all 90 instances (final)
- Run finished 07:03. Gain vs B* (mean, 95% CI, 30 cases each): F1/Azure +33.9% (25.7-42.2, median 32.5), F2/Huawei +46.3% (37.6-54.7, median 48.9), F3/synthetic +12.2% (9.3-15.2, median 13.1). Pre-registered GO rule (lower bound >= 25% in 2 of 3 families) is met against B*; the "MAYBE (capped, 27 of 90)" label in d3s_headroom_O3S_h120.json is a hard-coded cap from the reduced-grid era and is stale.
- vs O1+B*: +15.1% (8.6-22.1), +3.1% (-8.7 to 14.2), +8.5% (5.5-11.6). The first 27 cases had given 48/41/15% vs B*: extra seeds lowered Azure.
- vs best existing method (best of B*, RL, RL_CAL, Heu where run; baselines exist for all 90): Azure +19.9% (8.6-30.5), Huawei +10.3% (-5.7 to 24.7), synthetic +8.0% (3.9-11.9). Loses at 50% load (-3 to -31%, better in 8 of 30), wins at 70/85% (+13 to +43%, better in 54 of 60).
- Envelope (best of O3S, O1, O1+B*, P_TRUE, floored at best existing; RLLA excluded, only 9 cases/family and ~0 gain): Azure +26.0% (18.3-34.1), Huawei +27.4% (19.1-35.9), synthetic +10.3% (7.4-13.3).
- Script: output/data-analysis/d3s_vs_existing.py -> results/d3s_vs_existing.log and .json. Deck updated and republished (Artifact version 36). G3 decision is the user's.

## [2026-10-20] analysis | blind O3S: forecaster attempts and spike predictability
- First blind attempt (copy last 2 min) stopped at the user's request (not a forecaster). Trained per-family gradient-boosting rate forecaster (dfps/forecast.py): held-out error vs copy-last-2-min: Azure 0.165 vs 0.179, synthetic 0.127 vs 0.152, Huawei 0.500 vs 0.177 (median loss under-predicts spiky series: 58% of volume); squared and Poisson losses worse. Not used.
- Bug: forecast.test_offsets assumed 30-min windows (scenarios use 15 min), so training excluded the wrong minutes and test windows may have leaked. Fixed in code; models not retrained.
- spike_predictability.py (trace level, windows reproduced exactly): rises >= 1.5x the 5-min level carry only 3.0% (Azure) and 0.3% (Huawei) of next-2-min volume; copy-last-2-min error at trace level is 0.155 / 0.049, against 0.179 / 0.177 on the simulated arrivals, so most forecast error is Poisson sampling noise of the thinned arrivals, not trace spikes. Same-minute-yesterday anticipates 29-34% of rise volume vs 12-22% for copying but is worse overall.
- Implication: oracle O3S replays the exact sampled arrivals, so part of its headroom may be knowledge of random arrival clumps that no forecaster can have. Proposed next: rate-oracle O3S (clone replays a fresh Poisson sample of the true rates) to split rate foresight from noise foresight; then scenario-robust scoring and event-triggered re-planning. Awaiting user decision.

## [2026-10-20] run | rate-oracle O3S started (user decision)
- dfps/o3s.py: `future="rate"`: at each decision the clone replays a fresh Poisson draw of the TRUE rate series over the 120 s horizon (one draw per decision, shared by all 5 candidates; capped at the end of the series); candidate layouts still use the true rates. Unit check: draw counts match the real arrivals (3344 vs 3322, 3889 vs 3729, 1739 vs 1763), per-workflow composition r >= 0.997, no shared arrivals.
- Run: d3s_headroom.py run --long --future rate --seeds 1-3 (27 cases, 10 workers), started 15:29, expected about 6 h (oracle wall times). Output *.O3S_h120_rateoracle.json; comparison d3s_rateoracle_compare.py queued to run when it ends (results/d3s_rateoracle_compare.log).
- 15:37 restart (user decision): F3 synthetic dropped from the rate-oracle run as not predictable; run now F1 + F2 only (18 cases), new `--families` flag in d3s_headroom.py. Old run (7 min, no case finished) stopped. Expected finish still about 21:40 (the slowest case, F2 85% seed 2, took 6.0 h as oracle); CPU time 31 h instead of 47 h.

## [2026-10-21] run | mechanism pipeline queued (user decision: no-foresight 18 cases -> two ablations -> speed study)
- Rate-oracle run of 20 Oct 15:37 died silently (no output, no reboot); relaunched 23:34 detached (results/pipeline_rateoracle.ps1, PID 27896).
- Disclosure: the "stopped" persistence-blind run of 20 Oct kept 3 workers alive; they finished F1_r0.7_s1, F1_r0.85_s3, F2_r0.85_s3. No-foresight O3S vs B* (= best existing in all three): +53%, +29%, +22% against oracle +52%, +30%, +16%.
- New O3S modes (dfps/o3s.py cand_mode): nosim (busiest-first every epoch, no clone check), local_sim (clone-judge only small DFPS-style swaps), keep_bottleneck (2 clones per decision); d3s_headroom.py --cand/--horizon/--K. Smoke tests pass (130 s runs).
- results/pipeline_mechanism.ps1 (PID 17896) waits for the rate oracle, then runs on F1+F2 seeds 1-3, all no-foresight: blind full; nosim; local_sim; keep_bottleneck H120; full H60; keep_bottleneck H30. Comparison after each stage: results/d3s_variants_compare.log (gain vs B*, vs best existing by load, share of oracle gain kept, decision compute time).

## [2026-10-21] bug | O3S mode flags never reached the worker processes — blind and rate-oracle results invalid
- d3s_headroom.py set --blind / --future / --cand as module globals in configure(); on Windows the ProcessPool workers re-import the module, so they ran with the defaults = the EXACT oracle. Found because "rate oracle" and "no foresight" runs had identical clone scores at every decision.
- Invalid and moved to results/invalid_mode_bug/: 3 *_blind.json (20 Oct) and 4 *_rateoracle.json (21 Oct). The earlier claim "no-foresight O3S matches the oracle (+53/+29/+22%)" is WITHDRAWN; those were oracle reruns. Unaffected: all exact-oracle results (default mode) and the long-variant parameters (epoch/horizon/K always travelled in the job tuple).
- Fix: blind/future/cand now travel in the job tuple and are written to each result file (`mode`). Being checked with a 4-mode ProcessPool test; pipeline (rate oracle -> no foresight -> ablations -> speed study) relaunches after it passes.

## [2026-10-21] bug check (user request) | findings
- Mode bug fix verified with a 4-job ProcessPool test (exact / persist / rate / nosim recorded per file, distinct scores). Same bug class absent from all other run scripts (all pass settings in the job tuple).
- Censoring check: all 90 oracle runs and 198 baseline runs finish every request, same arrivals per case -> P99 comparisons not flattered by unfinished requests.
- Interpreter: all valid results were produced by C:\Users\ahoor\anaconda3\python.exe (numpy 1.26.4). Runs started with `py -3` (Python 3.12.1, numpy 2.2.4) draw different random streams: B* F1_r0.7_s1 gave P99 573 s instead of 450 s; with Anaconda it reproduces bit-for-bit (same event hash). Affected only invalid/test runs (blind, rate oracle, smoke/pool tests) and analysis bootstraps; d3s_vs_existing re-run under Anaconda gives identical numbers. d3s_headroom._job now asserts numpy 1.x and records python/numpy in each result.
- Note for interpretation: one case's P99 moved 27% with a different random stream (same arrivals) -> single runs per case are noisy; conclusions must rest on many cases, as they do.
- Decision timing: wall_s now excludes the tau diagnostic re-scoring (wall_total_s keeps both); earlier p90s were inflated, medians barely.
- Speed-study confound fixed: busiest-first backlog clearing time fixed at 120 s (clear_s) for all look-ahead lengths.
- Stale "MAYBE (capped, 27 of 90)" label now caps only below 90 instances.
- Detached (WMI) launch lacked the conda PATH, workers crashed loading numpy (BrokenProcessPool); pipeline_mechanism.ps1 now sets PATH. Relaunched 02:42.

## [2026-10-21] run | churn trade-off sweep for the busiest-first rule (user concern: migration / cold-start cost of re-layout every minute)
- Data first: busiest-first re-layouts at 14 of 14 decisions; in-window cold starts +52% (50% load) / +57% (70-85%) vs B*, about 440-470 extra container changes per re-layout; vs RL 17k vs 73k at 70-85%. Smoke test: each re-layout wants to change 500-1000 of 1235 slots (40-80%), partly because B*'s annealing (100 trials per round, about 75 container changes per applied round, rounds every 2/4/8 s for F3/F1/F2) keeps moving the layout away between re-layouts.
- Corrections made today: (1) n_moved counts re-routed queued requests, not containers (earlier statement wrong); (2) deck said B* "swaps one container every 4 s": it runs 100 trial swaps per round (assumption A11, paper leaves it open), about 75 container changes per applied round; slide rows on the D1-detail and D3-mechanism slides fixed (artifact v52).
- Pipeline of 21 Oct (rate oracle / no foresight / ablations / speed study): stopped after ablation 2b (17 of 18 cases; last case finishing in its own process); speed variants 3a and 3b cancelled as no longer informative. Ablation 2b result: clone-judging small swaps only keeps -2% (Azure) and 0% (Huawei) of B*'s gain, switching in 6% / 0% of decisions: the gain is the large layout move, not the check.
- New: dfps/o3s.py churn controls (min_frac, cap via limit_changes, min_backlog, no_inner = B* swaps off) in 'nosim' mode; d3s_headroom.py flags; output/data-analysis/churn_sweep.py runs 11 variants x 18 cases in one pool (11 workers) started 22:37: noinner, frac0.4/0.6, cap50/100/200, E120/180/300, bl1.0/2.0. Compare with output/data-analysis/churn_compare.py. Smoke test (400 s runs) passed for base/frac/cap/E/bl; the first thresholds (frac0.1, bl0.2) never bind because wanted changes are 40-80% of slots and backlog is 1.1-2.2x slots at 70% load, so thresholds were raised.

## [2026-10-22] literature-review | novelty and baselines for the busiest-first rule (user request)
- Web search plus abstract pages and two full-PDF design reads (Fifer, Kraken); written to input/bibliography/literaturguide.md section 8; BibTeX added for gunasekaran-2020-fifer, bhasi-2021-kraken, chen-2026-scale, farahani-2026-clusterless (metadata from PDFs/arXiv pages; no PDFs in the library yet, so no wiki source pages and no ingest).
- Finding: backlog-driven per-stage container sizing is prior art (Fifer 2020: Nc = queue length / batch size with a cold-start check; Kraken 2021: per-function sizing for DAGs; HPA/KPA target utilisation). The rule's sizing cannot be the contribution. No paper found combining workflow DAGs, a fixed slot budget across edge nodes, whole-layout re-plan over DFPS, and a churn cap; coverage partial (Springer papers and citing-paper lists not accessible).
- No later paper found that uses DFPS as a baseline or reports dynamic re-layout above it. Baselines still missing for a state-of-the-art claim: HPA/KPA-style, Fifer-style, Kraken-style.

## [2026-10-22] ingest | Fifer 2020, Kraken 2021 (user decision, after the literature search)
- Focus: prior art for backlog-driven per-function container sizing at the edge (busiest-first rule, fixed capacity, churn).
- Source pages created (depth standard, 12 Kernthesen each, based_on: preprint; Fifer = arXiv v1, Kraken = NSF public-access manuscript, page numbers follow those files): [[gunasekaran-2020-fifer]], [[bhasi-2021-kraken]]. PDFs copied to library/pdf/. Concept page created: [[backlog-driven-container-sizing]]. BibTeX entries added earlier today (keywords present).
- Result: Fifer's reactive rule Nc = PQlen / batch size with the cold-start check Df > Cd, and Kraken's ceil(delayed / batch size) with the same check, are the published counterparts of our sizing rule; the cost check is what our rule lacks.

## [2026-10-22] experiment | baselines, independent variant, full churn sweep
- Baselines (HPA-, Fifer-, Kraken-style sizing rules inside the busiest-first set-up; F1/F2, seeds 1-3, 18 cases each): +44.7% / +44.4% / +44.7% P99 gain over B*, against +49.5% for busiest-first. Paired: busiest-first better by +10.7% / +10.1% / +10.6% (95% intervals 3-21, 4-16, 5-18), wins 14, 14, 15 of 18. Each rule keeps about 90% of busiest-first's gain. Concept: [[backlog-driven-container-sizing]]; sources [[gunasekaran-2020-fifer]], [[bhasi-2021-kraken]].
- Independent variant (no B*, own small-move layer, up to 75 moves per B* period): -3.5% vs B* (all loads), +0.4% at 70-85%; with cap 200: -34%. The gain needs B*'s swaps.
- Churn sweep complete (18 cases per variant): cap 200 +42.9% gain, cold starts -25%; cap 100 +37.1%, -33%; B* alone 11,337 cold starts in window vs 17,628 for every-minute busiest-first.
- Scripts: output/data-analysis/baselines_paired.py, independent_sweep.py, churn_compare.py; code: dfps/o3s.py baseline_layout, fine_step. Ablation 2b last case (F2 85% seed 2) stopped on request, 17 of 18 cases.

## [2026-10-22] experiment | step 1 diagnostic: which part of B* carries busiest-first's gain
- 12 cases (F1/F2, 70-85% load, seeds 1-3), busiest-first every 60 s, no foresight. P99 gain over B*: reference (busiest-first + B*) +55.0% (46 to 63); re-run with swap log identical (+55.0%, same P99 in all 12 cases); B* container swaps only, its request moves dropped +9.9% (-4 to 24); request moves only, no B* +71.7% (64 to 79), better than the reference in 12 of 12 cases; re-layout only -11.2%; count-balancing independent variant +0.4%.
- Cold starts in the window (mean per case): request moves only 4,401; reference 16,939; B* alone 10,771.
- Swap log of the reference: B* changes ~75 containers and moves ~210-240 waiting requests per round, evenly over the minute (not concentrated after re-layouts); about half of its container-change ends reverse the last re-layout; 68% of its added containers go to functions with a backlog.
- Reading: the gain comes from moving waiting requests to where they finish earliest, not from B*'s container swaps. Open: request moves without any re-layout (B* or initial placement + moves), 50% load, tuning of the 300-moves cap, baselines and churn with this layer.
- Code: dfps/o3s.py rebalance_step, _log_round, swaps_only; output/data-analysis/bstar_role_diag.py.

## [2026-10-22] experiment | control 1 and 50% load: request moves vs re-layout
- 18 cases (F1/F2, 50/70/85% load, seeds 1-3), no foresight. P99 gain over B* / over best existing: busiest-first re-layout + request moves, no B* +67.1% / +53.1% (18/18 wins); old reference (re-layout + B*) +49.5% / +27.7% (13/18); B* + request moves, no re-layout +50.6% / +27.9% (14/18); fixed initial placement + request moves -268% / -459% (0/18). Paired: re-layout + moves beats B* + moves by +72% (36 to 118), 17 of 18; beats fixed placement + moves 18 of 18. At 50% load the new version beats the best existing method (+20.4%, 6/6), unlike the old reference (-18%).
- Fixed-placement control checked: all requests complete, none parked, cold_starts 0, so the layout never changed; large loss is capacity not following the traffic.
- Code: dfps/o3s.py rebalance_step, random_placement, util_cap / clear_s switches; scripts control_rebal.py, new_layer_sweep.py, new_layer_compare.py.

## [2026-10-23] experiment | placement investigation: the affinity rule is a weak k-median heuristic
- Diagnostic (output/data-analysis/placement_diag.py, live re-layouts of the no-B* controller): the published affinity rule leaves 98% of its placement decisions tied between several nodes (mean 30 of 80 available; 17% of decisions have a completely flat cost vector), converts 226-1013 containers where the target counts need only 72-588 (60-75% avoidable), and never sees origin->root transfers, which carry 24-32% of the expected transfer cost.
- Diagnosis: placement minimises hops to the NEAREST instance of a function, i.e. a weighted k-median / coverage objective, not a per-container assignment cost. Two negative results confirm this: a min-cost transportation formulation is 176% worse on transfer cost, and adding origin cost per container (affinity_placement_v2, origin_weight=1) is 107% worse, because every container then chases the same central nodes.
- New rule (dfps/controllers.py kmedian_placement + _two_opt): each function's containers are facilities; demand points are the nodes holding its workflow partners (weighted by state volume per second) plus the request origins (weighted by input volume, from the observed window only). Containers are placed by marginal coverage gain; the layout is computed INCREMENTALLY (shrinking functions give up duplicates and then their least useful instances, growing functions take the freed slots), then improved by 2-opt swaps accepted only while the transfer seconds saved exceed the cold-start seconds they cost, amortised over the epoch -- no tuning knob.
- Offline on real re-layout inputs (F1_r0.7_s1): published rule 556 conversions / 152.2 s/s transfer; incremental k-median 227 (the theoretical minimum, -59%) / 101.0 (-34%); + improvement pass -58% / -38%; from scratch +56% / -68%. Origin-awareness is nearly neutral (101.0 vs 100.8), so the gain comes from the coverage objective and from being incremental.
- Simulator smoke test (240 s, F1 70% s1): incremental 126.6 s P99 / 779 cold starts; from scratch 130.9 / 1570. Full comparison on the 18 development cases running (output/data-analysis/placement_sweep.py).

## [2026-10-23] experiment | k-median placement in the simulator: negative result with a diagnosis
- 18 development cases, no-B* controller, only the placement rule changed. Incremental k-median (+ improvement pass): P99 208.6 s vs 166.2 s for the published affinity rule, i.e. 22.5% WORSE (better in only 4 of 18); median 77.7 vs 60.7 s; gain over best existing +45.2% vs +53.1%. Load-dependent: -4.8% at 50% load (3/6 wins), -24.3% at 70%, -38.3% at 85%. The improvement pass changes nothing in the simulator (208.6 vs 208.8), so it is dropped.
- But churn collapses: cold starts 1,403 vs 4,417 (-68%), forced reroutes 1,324 vs 11,770 (-89%). New failure mode at 85% load: 15 requests parked per run and 61 retry rounds (reference: 0 of both), i.e. no node holding the function had storage for the request's input states.
- First hypothesis (coverage concentrates each function on few nodes) DISPROVED by measurement: k-median spreads MORE than the published rule (28.9 vs 16.1 distinct nodes per function on F1; 25.2 vs 21.4 on F2), though its worst-case per-node count is higher (15 vs 10). A spread cap therefore addresses nothing and is left off by default.
- Remaining hypothesis, consistent with the project's central finding: the published rule's churn incidentally REDISTRIBUTES queued state (11,770 forced reroutes per run against 1,324), and that redistribution, not the layout's locality, is what keeps P99 low. Decisive test queued: the same k-median layout with unlimited request moves, against the reference at an unlimited cap (nl_rmall, +57.0% over best existing).
- Offline transfer-distance proxy (-38%) therefore does NOT predict P99: in this system the binding constraint is queued state and dispatch flexibility, not transfer distance.

## [2026-10-23] experiment | queued: move-cost sensitivity and overload admission
- Decisive placement test finished: k-median + unlimited request moves P99 140.3 s vs affinity + unlimited 141.0 s (paired +0.2%, -1 to +1, 8/18 wins) with cold starts 1,396 vs 4,386 (-68%) and forced reroutes 707 vs 10,768 (-93%); parked requests 5.1 -> 0.5. Confirms the hypothesis: the published placement's advantage was the request redistribution its churn forced, not its locality. k-median from scratch is 11.5% worse (0/18) with 57 parked per run, so being incremental is essential; the origin term (212.5 vs 208.6) and the improvement pass (208.6 vs 208.8) are both neutral and dropped.
- Frozen controller: busiest-first sizing + incremental k-median placement + finish-time request moves (no cap), no B*. +57.1% over best existing on the 18 development cases, a third of every other variant's cold starts. Needs its own held-out run.
- Weakness found by measurement: in that configuration the request moves are 62,903 per 900 s run (70/s, 3.0 per completed request) and add 41% to the total state volume, while the simulator charges a relocation only its own transfer time (no link contention) -- and P99 falls monotonically as the cap is lifted (233.5 s at 100, 166.2 at 300, 141.7 at 1000, 141.0 unlimited). The gain therefore rests on an unpriced action.
- Queued: Sim(move_cost=m) charges every relocation m times its nominal transfer time for EVERY controller alike; ours (unlimited and cap 300) and B* at m = 2 and 5, 18 development cases (output/data-analysis/move_cost_sweep.py). Smoke test at m = 5 on F1 70% s1: B* 1053 s P99 against 450 s at m = 1, and it relocates more than we do (115,243 vs 84,773), so the test is two-sided.
- Queued: overload admission (output/data-analysis/overload_admission.py) -- the three mechanisms have no way to turn work away, so there is no story at or above capacity. Reuses D2's overload scenarios, baselines (B*, HEUR = B* + queue threshold theta 1.0) and hindsight oracle (O2H) on F1/F2 seeds 1-10; metric SLO-goodput, since P99 is computed only over admitted requests.

## [2026-10-23] experiment | queued: capacity- and queue-aware placement; pattern grid cut to 85% load
- Move-cost study finished (18 dev cases): our gain over B* measured under the same relocation cost is +70.9% (cost 1), +70.1% (2), +66.5% (5), 18/18 wins each; B* is hit harder (579 -> 729 s) than ours in relative terms it is 140 -> 222 s, but B* relocates MORE (78,987 vs 72,061 moves at cost 5). At 50% load against RL the gain flips from +21.6% (cost 1) to +12.9% (2) to -19.6% (5, 0/6): RL pays nothing for relocation. At cost 5 capping moves at 300 is 19% worse than unlimited (7/18 wins), still +60.4% over B*.
- Pattern-controlled scenarios (pattern_scenarios.py): 9 single-pattern workflow sets (chain3/12, diamond4/8, wide16, out-tree, in-tree, layered, real SeBS-Flow apps) at matched offered load; cut to 85% load, 36 jobs. Smoke test wide16 F1 85%: B* P99 223.2 s / 1,738 cold starts vs ours 122.2 s / 386.
- Overload admission smoke test (F1 s1, 180 s window): ours admit-all goodput 16.48 (0 rejected), ours + queue threshold 32.30 (35% rejected, P99 91.4 s); B* 5.94, B* + threshold 16.03 at full length. Full runs queued behind the move-cost study.
- Correction: the standard scenario mix already contains the 6 SeBS-Flow apps + DFPS Fig. 1 + 8 Alibaba DAGs, so SeBS-Flow is not a third workload family.
- Placement prior art (web search, abstracts only): k-median / facility location for replica and service placement (CDN replica survey arXiv 1611.01729), mobile facility location with movement cost (Swamy), incremental service migration at the edge (cDSMA, arXiv 1007.5341), reconfiguration-limited microservice placement (Modena SoftCom 2025, STEP Chalmers 2026). None found combining a fixed container-slot budget, incremental coverage-gain placement and queued-request redistribution. The novelty claim must not rest on k-median itself.
- Queued: queue_aware_placement (dfps/controllers.py): the incremental k-median with a cost that prices capacity -- soft routing p_dn proportional to c_n exp(-hops/tau), state-transfer seconds plus M/M/1 waiting seconds per container -- because the distance objective did not predict P99. Variants qa (tau 1), qa_tau2, qa_noqueue (ablation), 18 dev cases each, unlimited request moves; reference nl_km_rmall (P99 140.3 s, 1,396 cold starts). Offline: valid layouts, same conversions as k-median, fewer containers piled on one node (max 8 vs 16 on F1 85%).

## [2026-10-23] analysis | what holds the controller back at 50% load
- Overload admission final (20 cases, SLO-goodput): B* 2.32; B* + threshold 7.67; ours admit-all 10.30; ours + threshold 23.29 (20/20 wins over both ours alone and B* + threshold); oracle O2H 8.70 (not an upper bound for our controller, which is a different system). Admission cuts our request moves by half (112,680 -> 58,374 per case) and parked requests from 9,193 to 0; cold starts unchanged (1,324 vs 1,300). On Huawei admission matters most (4.08 -> 24.68).
- Co-location headroom (placement_locality.py, 8 runs): transfer is 7.4% (50% load) and 10.9% (85%) of the planned critical path for our controller, 9.7% / 12.7% for B*; 46% / 32% of edges already local (B*: 31% / 25%). Workflow-aware co-location dropped.
- Queue-aware placement vs incremental k-median (both unlimited moves, 18 dev cases): P99 134.6 vs 140.3 s (+3.6%, +2 to +5, 15/18 wins), parked 0.0 vs 0.5; gain grows with load (+1.8% / +3.4% / +5.5%). tau 2: +3.8%. The ablation without the waiting term (qa_noqueue) is running; until it is in, the gain cannot be attributed to the queue model rather than the soft routing.
- 50% load: the P99 of a request is mostly irreducible. Task durations are exponential, so with no queueing and no cold starts the P99 floor of the workflow mix is 88 s on average over the 20 cases (Monte Carlo critical path + 0.72 s per edge). Ours is 33 s above it, RL 57 s; ours removes 41% of RL's excess. Cases where RL is ahead: 4 of 20, all Huawei (seeds 5, 6, 7, 10); in 3 the gap is 4-14 s. Huawei seed 5 is the real failure (floor 56 s, ours 152 s, RL 130 s) and has the burstiest arrival series (CV 0.27, peak 1.7x). Old oracle (exact future, simulation-scored, cap 300) also lost to RL at 50% (-17.9%, 1/6), so the earlier 50% weakness was the request-move cap, not foresight.
- Running: hard50.py -- re-layout every 15/30/60 s on the six hardest 50% cases, and a per-request timeline of Huawei seed 5.

## [2026-10-23] experiment | queue-aware ablation, elastic capacity built, cadence at 50% load
- Queue-aware ablation (18 dev cases, final controller): k-median 140.3 s P99; queue-aware WITHOUT waiting term 136.1 (+2.7%, +2 to +4, 15/18); with waiting term tau 1 134.6 (+3.6%, 15/18); tau 2 135.0 (+3.8%, 17/18). The waiting term alone adds +0.9% (0 to +2, 12/18): +0.1% at 50% load, +0.3% at 70%, +2.3% at 85% (6/6). Most of the gain is the soft routing (a placement cost that does not assume every request finds its nearest container), not queue pricing. Soft routing lives in the placement cost only; the dispatcher (graph pattern matching) and the finish-time request moves are unchanged. Final placement: soft-routing cost with the waiting term, tau 1, described as a design choice, not a contribution.
- Elastic capacity (output/data-analysis/elastic_*.py; Sim(elastic=True), add_instance / remove_instance / _destroy, provisioned_slot_s accounting; the sizing rule's own count replaces the leftover-slot spreading; HPA/Fifer/Kraken rules can run at their own container counts). Tests: invariants after 400 random operations, fixed-budget accounting (209,950 = 209,950), controller run at 50% load (701 of 1,235 slots at the end, mean 794 = 64%, P99 122.7 s, 432 cold starts) passed; the identity test (non-elastic B* must reproduce a stored event hash) was still running. Sweep (6 variants x 18 cases) is gated on all tests passing.
- Cadence at 50% load (hard50.py, six hardest cases, selected): re-layout every 30 s vs 60 s: P99 +9.2% (+1 to +19), 5/6 better, cold starts 1,526 vs 1,409; every 15 s: +9.4% (-2 to +21), cold starts 1,647. Flips Huawei seeds 5 and 7 to wins over RL; seeds 6 and 10 remain losses. Timeline of Huawei seed 5: median 12-15 s, slow requests only in minutes 2, 4, 9, 13, 14; only minute 4 is a total-rate peak; one workflow carries 80-94% of requests in every minute; queue at the 60 s decisions is small after the first, so the tail comes from spikes between re-layouts. The gain is probably overstated because the cases were selected; queued: cadence_sweep.py runs 30 s vs 60 s on all 20 cases at 50% load (22 new runs), reporting the six selected and the fourteen others separately.

## [2026-10-23] decision | FROZEN-1 and its held-out test (user decision)
- The user froze the controller as: busiest-first sizing (utilisation 0.8, backlog cleared in 120 s) + incremental soft-routing placement (tau 1, origin weight 1, NO waiting term) + finish-time request moves with no cap, B* annealing off, fixed slot budget, no foresight. Record with a hash of the code files: results/frozen_config.json (frozen at 23:22).
- Evidence for the choice, development seeds 1-3, 18 cases (gain over the best existing method): soft routing without the waiting term +58.2% (+75.8% at 70-85% load); with the waiting term +58.4% (+76.1%); plain k-median +57.1% (+74.9%). The differences between the top variants are about one point and within the selection noise of choosing among variants on the same cases; the no-waiting-term version is the simpler of the two.
- Test queued (frozen_sweep.py): FROZEN-1 at 60 s and at 30 s re-layout cadence on held-out seeds 4-10 (42 cases each, never used for any development), then the 30 s variant on development seeds. These are the only two configurations run on the held-out seeds. The earlier cadence_sweep.py (30 s vs 60 s with the k-median, all 50%-load cases) was stopped as superseded; partial files nl_hardE30/hardE60 for the six hard cases remain from hard50.py.
- The pattern study (running) and its smoke test use the k-median placement, a point or so away from the frozen placement; the elastic sweep (gated) was switched to the frozen placement, checked offline: 724 of 1,235 slots requested at 50% load, valid layout, 511 slots empty.

## [2026-10-24] queue | elastic sweep paused, frozen sweep given 11 workers
- Pattern study (22 of 36 at 02:06): chain3 +85.4%, diamond4 +81.5%, diamond8 +78.2%, outtree7 +75.9%, wide16 +77.0% (2 cases), chain12 +68.1% over B* at 85% load, every case a win; cold starts fall 7-12-fold; the deepest chain has the smallest gain and the most moves per request (6.6). Uses the k-median placement, not the frozen soft-routing one.
- Elastic capacity (el80 18/18, el65 14/18 at the time): at target 0.8 the controller needs 67% of the slots at 50% load (P99 +28% against the full-slot version), 92% at 70%, 100% at 85%; at target 0.65 it needs 80% at 50% load (P99 +10.7%) and 100% above; overall 88% / 94% of the slots for +10.8% / +3.0% P99; still +66% / +71% over B* at full provisioning. The analysis script originally assumed 1,235 slots everywhere; the slot total differs per scenario (about 1,246 on average) and is now read per case.
- Decision (user): the elastic sweep is paused (its finished runs are kept and it resumes by re-running results/pipeline_elastic.ps1 or elastic_sweep.py run 11, which skips existing files; the 0.5 target and the HPA/Fifer/Kraken variants have not started). The frozen held-out sweep now has 11 workers: the original 8 plus a second pool of 3 working through the same list in reverse order, so no in-progress run was lost.

## [2026-10-24] review response work: tables, two-timescale smoke tests, queued sweeps
- paper_tables.py (no new runs) -> output/data-analysis/results/paper_tables.md: T1 the 2x2 with raw P99 seconds (B* 579 s mean; A fixed layout 3,948; B fixed + moves 1,957; C re-layout only 639; D both 166), conditional effects x2.1 / x3.7 / x6.6 / x11.6, A to D x24.8, interaction -0.56 (-0.81 to -0.31) -- grid run with the earlier configuration (affinity, cap 300); T2 absolute P99 on held-out seeds per family and load with requests per P99 (FROZEN-1 Huawei 50%: 119 s vs RL 133 s; Azure 85%: 182 vs B* 632, RL 1,018); T3 admission 2x2: B* 2.32 -> 7.67, ours (k-median version) 10.30 -> 23.29. Correction for the second review: admission does NOT hurt B* (10.30 is ours without admission).
- Emergency (fast) capacity loop: first bug (adjuster never stored warmup) fixed. Smoke tests on burst-injected scenarios: Huawei 70% s1 baseline 92.8 s vs plain fast loop 94.3 s, cold starts +10%, 12 actions starting at 72 s (before the first burst, i.e. false alarms); Huawei 50% s1 baseline 73.7 s vs fast+hold 75.9 / fast+hold+severity+gate 75.5, cold starts +8-9%. At 50-70% load the fixed budget leaves 580-820 spare containers, so spare capacity plus request moves already absorb the bursts (baseline in-burst P99 barely above outside). Benchmark narrowed accordingly: one option (regime gate), 85% load added (tight capacity), configs fz60 / fz30 / fast_gate on 12 burst scenarios (36 runs).
- Queued (review_sweeps.py, development seeds, after the frozen held-out sweep): layout-age test (re-layouts decided on time, applied 60/120/300 s late; 70-85% load; 36 runs) and the 2x2 re-run with FROZEN-1 settings (fixed layout + unlimited moves; soft-routing re-layout without moves; 36 runs). New switch: churn 'relayout_delay' in dfps/o3s.py.

## [2026-10-24] results | 30 s cadence held-out, burst benchmark, layout age, FROZEN-1 2x2, pattern study complete
- Held-out (seeds 4-10, 42 cases each; the two pre-declared configurations): FROZEN-1 at 30 s vs 60 s: P99 +4.9% (+2 to +8), better in 26/42, cold starts 1,258 vs 1,174 (+7%). Gain over the best existing method: 30 s +52.0% (41/42 wins) vs 60 s +49.0% (39/42); at 70-85% load +67.6% vs +65.3% (28/28 both); at 50% load +20.6% (13/14) vs +16.4% (11/14). Azure +3.8%, Huawei +5.9%. Development seeds showed less (+2.0%, Huawei -1.7%).
- Burst benchmark (12 burst-injected scenarios incl. 85% load; vs FROZEN-1 at 60 s): 30 s cadence +1.9% (-0 to +4), 7/12, cold +9%; emergency loop with regime gate +3.6% (+1 to +6), 9/12, cold +18%, 39 actions and 447 conversions per run; its gain is the same inside and outside the bursts (+2.9% vs +3.6%), i.e. it acts as a general extra corrector, not a burst catcher.
- Layout age (re-layouts decided on time, applied late; 70-85% load, 12 dev cases): 60 s late +44% P99 (+32 to +55), 120 s +113%, 300 s +370% with 29,907 parked requests. The fast request moves do NOT compensate a stale layout: the controller needs timely re-layouts (a real robustness requirement).
- 2x2 with FROZEN-1 settings (18 dev cases, geometric-mean P99): A fixed/no moves 3,725 s; B fixed + unlimited moves 1,727; C soft-routing re-layout, no moves 1,022; D FROZEN-1 129.5. Moves x2.2 on a fixed layout, x7.9 with re-layout; re-layout x3.6 without moves, x13.3 with; interaction -1.30 (-1.52 to -1.07), stronger than the earlier grid (-0.56): the incremental placement leans on the moves even more than the old rebuild rule did.
- Pattern study complete (36 jobs, 85% load, k-median version): every pattern positive over B*, 36/36 wins: chain3 +85%, diamond4 +82%, layered12 +79%, diamond8 +78%, wide16 +78%, outtree7 +76%, intree7 +73%, chain12 +68%, real SeBS-Flow apps +66%. Moves per request grow with workflow size (1.7 for chain3 to 10.4 for wide16).

## [2026-10-24] decision | FROZEN-2 adopted (user): moves right after a re-layout, 4 s move period on both families
- Timing test (development seeds; 39 of 54 runs when read): moves on the tick that applies a re-layout +1.7% P99 (+1 to +3), 12/16 better, cold starts unchanged; a re-layout applied 5 s late (effectively 8 s, the next controller tick) -3.7% (-5 to -2), worse in 11/12, worst -10% at 85% load; a 60 s rate window +1.3% P99 but +35% cold starts (not adopted).
- FROZEN-2 = FROZEN-1 + (1) request moves also run on a re-layout tick (churn moves_after_relayout) and (2) request-move period 4 s on Huawei (was 8 s, B*'s tuned T*; B* keeps its own period in every comparison). Defined in output/data-analysis/frozen2.py; recorded in results/frozen_config.json (successors) with code hashes. Cadence stays 60 s.
- Held-out status: seeds 4-10 were used for FROZEN-1 at 60 s and 30 s and their results are known; FROZEN-2 was chosen from development seeds only, so a rerun on seeds 4-10 is not strictly clean; fresh seeds (11 and above) would be.
- Running: FROZEN-2 on the 18 development cases (frozen2.py), compared with FROZEN-1.

## [2026-10-24] decision | FROZEN-2 keeps the 4 s request-move period; 2 s reported as a sensitivity result
- Timing test final (18 dev cases): moves right after a re-layout +1.6% P99 (+1 to +3), 14/18; re-layout applied 5 s late (about 8 s in practice) -2.7% (-4 to -2), -3.7% at 70-85% load; 60 s rate window +1.1% but cold starts 1,936 vs 1,396.
- FROZEN-2 vs FROZEN-1 (dev, 60 s cadence): P99 +4.5% (+3 to +6), 14/18; Azure +0.9% (immediate moves only), Huawei +8.2% (+7 to +9), 9/9 (period 8 s -> 4 s). Gain over best existing +60.0% vs +58.2% (+77.0% vs +75.8% at 70-85% load).
- Move period 2 s vs 4 s (FROZEN-2, 18 dev cases): P99 +2.2% (+1 to +3), 15/18, moves per request 4.11 vs 3.19 (+29%), cold starts unchanged, gain over best existing +60.9% vs +60.0%. Diminishing returns (8 s -> 4 s gave +8.2% on Huawei) and 29% more state transfers, which the relocation-cost study showed matter; decision (user): keep 4 s. A 2 s adoption would need the relocation cost priced at 2x and 5x.
- Queued, running next: admission second round (admission_sweep.py, 120 runs on the D2 overload set: FROZEN-2 with/without admission, move-cap curve with/without admission, thresholds 0.5/1.0/2.0, B* with/without admission, SLO factor swept offline at 2/3/5/10 from per-request logs). Smoke test passed: goodput recomputed from the log at 3x matches the simulator (33.62 vs 33.62).

## [2026-10-24] draft | deck update
- output/presentation/dfps-headroom-briefing.html: 13 new slides (B* not needed, FROZEN-2 controller, 2x2 re-layout x moves, held-out validation, ablations, placement, timing, robustness, 50% load, dropped ideas, overload/admission, elastic, prior art); summary, proposal, next steps and title status rewritten; older slides marked superseded. Published as version 55.

## [2026-10-24] query | baseline matrix and literature search
- Synthesis created: [[baseline-matrix]] (run / ablation / cite-only per mechanism, with status and caveats).
- Web search (8 queries, abstract level): no work found that migrates already-queued requests between live containers or nodes for serverless workflows; closest prior art is DFPS's own relocation step. New candidates noted, none read: Hermod (SoCC 2022), Sparrow, Dirigent, Lou et al. arXiv 2310.16475, HyperDrive, Li et al. 10.1145/3616374, Scale (arXiv 2605.15704), BeeFlow. A systematic documented search is still open.
- Started: final_ablation.py (108 runs: hpa/fifer/kraken sizing, jsq, steal, textbook stack on the FINAL controller; results/fx.txt). dispatcher_sweep.py queued behind admission round 2 (an earlier attempt to queue it had silently not started).
- Code: baseline_layout(..., place=) so sizing-rule baselines can use the incremental placement; default behaviour unchanged.

## [2026-10-24] query | four supplied papers added to the baseline matrix
- Read FaaSPR (already ingested), HyperDrive (SEC 2024), BeeFlow (JSA 2023), SCALE (arXiv 2606.06820). Added to [[baseline-matrix]]: FaaSPR placement and LP routing as candidates to run; FaaSFlow-style grouping as a placement ablation; BeeFlow, HyperDrive and SCALE cite-only; first-fit and round-robin proposed as extra dispatchers.
- None of the four moves already-queued requests. SCALE (agentic LLM DAGs, no containers) is a different paper from the "Scale" (arXiv 2605.15704) found by web search earlier.

## [2026-10-24] code | FaaSPR ported (placement and LP routing), as separate variants
- dfps/controllers.py: faaspr_placement (grouping, hg_limit 4, reuse-priority placing; counts from our sizing; random workflow order). dfps/dispatchers.py: FaaSPRRouter (sampled routing paths, one LP over all workflows, alpha 0.9, multi-stage latency threshold, recomputed at every layout change). dfps/o3s.py: placement "faaspr" option, also for the sizing-rule baselines. Adaptations are listed in the docstrings.
- output/data-analysis/faaspr_sweep.py: fp_place (placement only), fp_route (routing only), fp_both, fp_pub (HPA sizing + both, no request moves). Only a smoke test (140 s, one case) was started; NO full runs are queued. Order agreed with the user's review: finish the final-controller ablation re-run (fx), add the missing "new counts, old placement" ablation, dispatcher sweep, then fp_route and fp_place separately, fp_both and fp_pub last.
- Existing runs are unaffected: defaults unchanged, running workers loaded the old modules.

## [2026-10-24] experiment | admission round 2 finished (final controller, 120 runs, 20 overload windows)
- theta 1.0: goodput 11.08 -> 26.08 (x2.4), rejected 27%, P99 of admitted 738 -> 127 s, parked 25,683 -> 0. Threshold sweep (10 windows): none 14.92, 0.5 20.66 (51% rejected), 1.0 29.10 (25%), 2.0 24.37 (12%). Move cap with admission (20): 100 20.69, 300 25.99, none 26.08; without admission (10): 4.89 / 12.39 / 14.92. SLO factor 2/3/5/10: x3.6 / x2.4 / x1.5 / x1.1 (B* x3.6 / x3.2 / x2.4 / x1.3; ours+adm over B*+adm x4.3 / x3.3 / x2.3 / x1.9).
- Talk deck: slides 26-29 (admission effect, tuning, question for the professor, elastic capacity). Decision on whether admission belongs in the contribution is left to the professor.

## [2026-10-24] query | ClusterFlow read; workflow-awareness study started
- ClusterFlow (Computer Networks 287, 2026, 112562) read from the supplied PDF and added to [[baseline-matrix]] as cite-and-contrast (workflow fracturing, DDAP greedy grouping, atomic subgraph migration; closest to our mechanism 2; not runnable in our simulator, which has no live container migration).
- output/data-analysis/workflow_stress.py: ours vs stack (HPA + JSQ, our placement) vs kstack (HPA + JSQ + random placement) vs B*, at data scale k = 1/4/10 on the standard mix (F1/F2, 70/85%, seeds 1-2) and on chain12/layered12/wide16 (k = 1/10). dfps/o3s.py: baseline_layout accepts rng for data-oblivious placement. Smoke test running.

## [2026-10-24] experiment | ablations re-run on the final controller (final_ablation.py, 108 runs, 18 dev cases each)
- FROZEN-2 better than: textbook stack (HPA + JSQ) +14.2% (12 to 17), 18/18 (50/70/85%: +15.7/+14.1/+12.7%); JSQ moves +11.3% (9 to 13), 18/18; work stealing +35.2% (27 to 44), 18/18; HPA sizing +2.3% (1 to 4), 12/18; Kraken sizing +6.2% (2 to 11), 13/18; Fifer sizing +32.1% (18 to 47), 16/18, 5,648 cold starts vs about 1,280.
- Gain over best existing: ours +60.0%; stack +52.9% (88% of ours); JSQ +54.2%; HPA +59.0%. Talk deck slides 16 and 21 updated (version 4); the "earlier controller" caveat removed for these rows.

## [2026-10-24] experiment | FaaSPR mechanisms in our controller, 18 dev cases (faaspr_sweep.py)
- Bug fixed in faaspr_placement: functions used by no workflow (one in each seed-3 scenario) were never placed, leaving slots empty; they now go where a live instance can be reused, else to the server with the most free slots. The 6 crashed runs were re-run.
- fp_place: ours better by +1.6% (-0 to +3), 14/18; cold starts 6,927 per run vs ours (see below); parked 14.8. fp_route (300 paths, repair on storage): ours better by +2.2% (+1 to +3), 16/18; cold starts 1,410. No-moves pair (ours_nm, fp_route_nm) running.

## [2026-10-24] experiment | no-moves pair finished (ours_nm vs fp_route_nm, 18 dev cases) and the stress-pilot design fix
- P99 geometric mean: ours with moves 124 s, ours no moves 981 s (x7.9), FaaSPR routing no moves 976 s. Median per-case ratio fp_route_nm / ours_nm 1.031 (3% slower), geometric-mean ratio 0.996; fp_route_nm lower in 6/18. The earlier table row ("-7.0% (-29 to +11), 12/18") used the asymmetric per-case formula (x - ref) / x, driven by three F2 seed-3 cases where routing is 0.42-0.66 of ours_nm; use log ratios or medians for noisy comparisons. Mean latency 162.6 vs 210.5 s (23% lower with routing); storage-wait retries 86 vs 307; cold starts 1,300 vs 1,271 (ours with moves: 1,402, +10% for x7.9 on P99).
- Interaction in the 2x2 is -1.30 on the log scale of P99: the combined reduction is e^1.30 = 3.7 times the product of the separate effects. Deck slide 20 caption states the sign.
- workflow_stress.py: first design (storage unchanged) cannot finish at k = 10 (Little's law: requests in flight need 2-7 times the cluster storage); storage now scales with k.
- Moves per request in short smoke runs (30-37) vs full runs (2.4-3.5): short windows are dominated by the start-up transient (moves in the first minutes divided by few completed requests); not comparable across run lengths.

## [2026-10-25] experiment | workflow-structure diagnostic built; stress pilot started
- dfps/sim.py: optional per-task trace (Sim(trace=True)); dfps/diagnostics.py: realised critical path decomposition (execution / wait of unmoved and moved tasks / transfer, exact sums), fracturing (edges whose parent ran away from its plan or whose child was relocated; local edges planned vs final), wait on and off the critical path, join gap.
- Smoke test, state sizes x1 -> x10 with storage scaled (F1 85%, seed 1, short window): ours 150.7 -> 286.4 s P99, stack (HPA + JSQ) 162.7 -> 503.7 s; ours' P99 advantage over the stack 8% -> 43%.
- First breakdown (ours, F1 70% seed 1, 130 s window): sojourn 53.5 s = exec 21.9 + wait 10.8 (unmoved) + 17.2 (moved) + transfer 3.6; local edges 38.6% planned -> 17.7% final; 66% of edges fractured; 41% of the wait is on tasks off the critical path. Tail (19 requests): 139.4 s.
- workflow_stress.py run 10 started (144 runs, trace recorded in every run); results/wfstress.txt on completion.

## [2026-10-25] query | decision rules for workflow-aware improvements, written before the pilot results; novelty of slack-aware ordering
- [[workflow-aware-decision-rules]] fixes thresholds for R1 (re-binding), R2 (slack-aware ordering), R3 (critical-path-weighted placement) and the success criterion for anything built, with 0 of 144 pilot runs finished.
- Web search: slack-aware / critical-path ordering is published (Archipelago, GrandSLAm, Fifer, Llama, Sledge EDF vs SRSF, METIS); added to [[baseline-matrix]]. R2 is not a new idea.
- Median re-check of the FaaSPR rows (18 dev cases, log ratio variant / ours): fp_route median 1.022 (95% bootstrap 1.008 to 1.036), slower in 16/18; fp_place median 1.021 (1.006 to 1.040), slower in 14/18. Both are about 2% slower than ours, small but detectable; the earlier "+1.6% (-0 to +3), no detectable difference" wording for fp_place came from the mean of (x - ref)/x and is replaced.

## [2026-10-25] meta | working principle: diagnose, map related work, then look for novelty
- User instruction recorded in memory. New page [[novelty-register]]: seven diagnosed problems (fracturing, slack-blind queues, transfer-blind moves, placement churn, tail that routing cannot repair, low-load floor, overload) with evidence, nearest work, remaining gap, status.

## [2026-10-25] query | documented literature search on the open questions of the novelty register
- [[literature-search-2026-10-25]]: 14 new queries (26 in all over two sessions), web search only, snippet level; answers to the four open questions; reading list (CLASP, TensorCast, Zhao and Sakellariou, Bittencourt and Madeira, Chen et al. 2015, Janus, Pheromone, Metronome, ContinuumBench, Databelt). Findings: no serverless paper re-binds dependents after a move (grid-workflow lineage and ClusterFlow, Pheromone, Janus are the precedents); no 2025-2026 paper found measuring tail scaling with state size against off-the-shelf rules; adjacent queued-request migration work is larger than listed before (CLASP, TensorCast). ClusterFlow citation corroborated by one independent reference list; publisher page not retrievable; DesFaaS found by no source except ClusterFlow itself.

## [2026-10-25] query | synonym sweep and cross-check against an independent search report
- Eight more queries (epoch-based, receding horizon, queue draining, pending invocations, backlog, re-binding unstarted, Tremulant, Styx/iRoute): nothing new academically except CLASP again. Independent report agrees on the headline but misses the adjacent precedents (CLASP, TensorCast, Llumnix, grid lineage) and names two papers (Tremulant, iRoute) that could not be found. Addendum in [[literature-search-2026-10-25]].

## [2026-10-25] query | external method suggestions checked against the code and the literature
- FAMG already in Sol.aet; LAQP vacuous by construction (inputs stored at the node before enqueue); AnchorDL and AeroFlow not found; ClusterFlow does price severed edges. Recorded in [[novelty-register]].

## [2026-10-25] experiment | stress pilot 87/144: first results; rules R1-R3 evaluated; trace overhead check
- Trace on or off gives identical results (F1 85%, seed 1, 140 s: P99 150.6956 vs 150.7, mean 67.18 vs 67.2, 639 cold starts, 2,405 completed): instrumentation does not change the simulation.
- Ours' P99 advantage over the stack (HPA + JSQ, our placement) at k = 1 -> 10: mix 85% +16.5% -> +48.1%; chain12 +11.5% -> +41.2%; mix 70% (k = 10) +52.2%; wide16 (k = 10) +64.9%; layered12 (k = 10, one scenario) +29.5%. Against B*: +57.8% to +81.6% at k = 10.
- Rule evaluation in [[workflow-aware-decision-rules]]: R1 (re-binding) does not fire (1 of 5 groups); R2 (slack ordering) fires; R3 confounded by churn.

## [2026-10-25] query | lambda x T proposal checked; interaction by load computed from the existing 2x2
- Old 2x2 (18 cases): interaction -0.21 / -0.66 / -0.80 at 50 / 70 / 85% load; -0.87 Azure, -0.24 Huawei. Hypothesis of substitution through staleness contradicted by the layout-age data. Recorded in [[novelty-register]].

## [2026-10-25] code | staleness and data-aware-planning diagnostics built, thresholds pre-registered
- dfps/controllers.py: demand_points/queue_aware_placement take affinity=True/False (drop the workflow-partner term, keep origin + capacity + queueing). dfps/o3s.py: O3SimAdjuster._staleness (count-mismatch vs ideal sizing, no solve) and _placement_mismatch (no-solve locality lower bound: share of live containers outside their function's own attraction-ranked top nodes); logged every move tick as (t, count_mismatch, placement_mismatch, backlog) when churn["log_staleness"]. place_kwargs passes churn["affinity"] through for placement="qaware".
- output/data-analysis/staleness_probe.py (6 dev cases, 50/70/85% load) and affinity_probe.py (mix + chain12, k in {1,10}) written; smoke tests (short windows) confirm both run; full runs not yet queued.
- Pre-registered thresholds for both in [[workflow-aware-decision-rules]], written before any full-length result: D1 needs bursty drift (CV>1) AND mismatch predicting backlog (corr>0.3) AND a real cold-start saving over 30s cadence; D2's interesting outcome is a SMALL loss at k=10 despite the 9-14% ceiling (current term capturing little headroom), not a large loss (term already load-bearing) or a flat result (direction dead).

## [2026-10-25] experiment | D1 (staleness) and D2 (affinity) full runs finished, applied against pre-registered rules
- D1: burstiness-by-family passes (Huawei CV > Azure CV at all 3 loads); mismatch predicts BACKLOG (4/6 cases, corr>0.3) but not the TAIL proxy (2/6, near-zero/negative at 85% load in both families); cold-start-saving criterion untested. Trigger not built. Placement-mismatch calibration: corr(proxy,true)=0.22 (weak instrument), true mismatch negative in 13/15 samples.
- D2: mixed across scenarios -- mix 70% k=10 +10.0% (load-bearing), mix 85% k=10 -3.4% (noaff better), chain12 k=10 +1.4% (small loss despite the 10.6% ceiling -- the pre-registered "interesting" outcome). Cold starts flat (not churn); moves/request higher without affinity in every row (move-mediated confound confirmed, as pre-registered). Single seed, not closed; chain12 flagged for a second seed.
- Full results and the applied criteria in [[workflow-aware-decision-rules]].

## [2026-10-25] experiment | bounds table complete (all 6 scenarios); operating envelope launched
- layered12 k=10 bound finished (~4.7h wall time, replay error 0.0): the SMALLEST ceilings of any shape (re-binding 0.4%, co-location 0.9%, slack 0.7-2.7%), smaller than wide16 despite denser structure -- a dense DAG has many comparable-length paths, so fixing one does not move P99. Full 6-row table in [[workflow-aware-decision-rules]].
- output/data-analysis/operating_envelope.py: 48 runs, load {50,70,85,92%} x data scale {1,10,20} x {F1,F2} x {ours,stack}, no admission at 92% (raw overload behaviour). Fresh scenarios via traces.build_trace_scenario (arbitrary rho; needs data/alibaba_dags_lt60s.json passed explicitly) + dfps.nsga2 directly for the initial layout (experiments.run pulls in torch, OMP error #15, same issue admission_sweep.py hit). New diagnostics.py stat: pingpong = share of tasks moved >=2 times (free on any new trace run).

## [2026-10-25] meta | interaction-hunt closed; substitution sentence corrected with interval; envelope hardened
- "Sizing enables moves via a free slot" checked against the code: wrong for the fixed budget (every slot always holds a container; moves need storage, not an empty slot). Elastic-mode version has no moves-off arm among el50/65/80 (all rebal_max=10**9) -- not a free analysis, not built. No further interaction hunting.
- Placement x moves substitution restated with its real interval (paired +0.2%, -1 to +1, 8/18 wins, log 23 Oct) rather than the unqualified "equal"; talk deck slide 18 updated (version 6). "Substitutes" (cross-derivative) is NOT established -- we lack a moves-off x placement cell; the safe claim is "no detectable P99 effect with moves on," stated as such in [[novelty-register]].
- operating_envelope.py: added completed/arrived reporting and a censoring warning per cell (92% load with no admission can leave requests unfinished); jobs interleaved by load instead of heaviest-first, since a smoke test of one 92% cell reached 1.1 GB working set in 140 s -- running every high-memory cell concurrently at grid start would risk an OOM. The 92% smoke run was left running (could not be killed: Bash process-termination is blocked by this session's auto-mode); full grid not yet launched, pending it settling.

## [2026-10-25] experiment | operating envelope launched (32 runs, k=20 dropped)
- First data point (smoke, rho=0.92 k=1 ours): clean, no censoring, P99 159.95 s (vs 157.8 s at 85% load). Ping-pong 17.7% of moved tasks moved >=2 times -- inside the range worth a cooldown rule per the earlier pruning-idea review, one cell only so far.
- k=20 dropped from the grid after the stack/92%-load/k=20 smoke cell ran 26+ min / 1.1 GB with no result (user stopped it). Grid now 32 runs: load {50,70,85,92%} x k {1,10} x {F1,F2} x {ours,stack}, launched with 8 workers.

## [2026-10-25] experiment | move-gain probe (Phase 0, check 3): dispersion-scaled margin killed
- dfps/o3s.py: gain_log added to rebalance_step (one line, gated by churn["log_gain"]), no cost when off.
- 8 runs (F1/F2 x 50/70/85/92% load, k=1, ours only): mean gain 7-11s (50%) to 11-15s (92%), rising not collapsing; median stable 5.4-6.7s; near-zero-gain share flat 4-6% at every load. Candidate killed per its own pre-registered criterion. Full table and reasoning in [[novelty-register]].

## [2026-10-25] experiment | P3 scaling probe: family-dependent curve, not a universal law
- 28 runs (output/data-analysis/p3_scaling_probe.py), rho=0.85, k in {0.5,2,3,5,7,10}, seed-2 noise check at k=3,5.
- Delta-gap(k) monotone in k for both families (pass); cross-family validation fails (F1 climbs earlier/faster than F2, family gap 15-22 pts, above the 2-10 pt noise floor). tau tracks Delta-gap within family (r=0.98/0.84) but not between. Full table and verdict in [[workflow-aware-decision-rules]] and [[novelty-register]].

## [2026-10-26] experiment | lambda sweep Gate 0: axis binds, proceeding to Gate 1
- 6 runs (output/data-analysis/lambda_probe.py), k in {1,5,10} x {F1,F2}, seed 1, free re-scoring of 165k-205k logged decisions per cell. Flip rate 16-34% at lam=0, well above the 15% threshold at k=10 for both families (26.1%/30.4%). Gate 0 passes decisively; launching the 48-cell Gate 1 matrix. Full table in [[workflow-aware-decision-rules]].

## [2026-10-26] experiment | lambda sweep Gate 1: default weight wrong, no adaptive mechanism
- 48-cell matrix (output/data-analysis/lambda_gate1_probe.py). lam=0.5 beats lam=1 in 9/12 cells, effect grows sharply with k (+-3pts at k=1, -7 to -47pts at k=10 vs lam=1; lam=2 is much worse, +18 to +38pts at k=10). Gate 1 fails: both families want the same lam=0.5 at k=10, no family-dependent split. Verdict: engineering tuning fix (lam~0.5 is a better default), not a novel adaptive mechanism. Refinement sweep (lam in {0.25,0.75}, k=10) running to locate the minimum more precisely. Full tables in [[workflow-aware-decision-rules]] and [[novelty-register]].

## [2026-10-26] data | lambda sweep refinement, k=10 (8 runs)
- lam in {0.25, 0.75} added either side of 0.5 (output/data-analysis/lambda_refine_probe.py). Revised minimum: 3 of 4 cells minimize at lam~0.25, not 0.5; lam=0.75 flips to a small penalty in 2/4 cells (F1 s2 +0.2, F2 s1 +5.8) -- a sign flip the coarser Gate-1 grid could not see. lam=0.25 never crosses zero across all four cells (sum -77.4 vs -73.6 at lam=0.5), the more robust single constant.
- Does not reopen Gate 1's cross-family verdict (lam=0.25 still wins for both families) -- only moves the recommended retuned constant from ~0.5 to ~0.25. Full table in [[workflow-aware-decision-rules]]; novelty-register updated.

## [2026-10-26] decision | lambda sweep: stop refining, record pipeline-fix provenance
- Decision (user): no further lam-seed/lam-value runs for this thread. 2 seeds x 6 lam values establishes an interior plateau below lam=1 but can't resolve a ~5-point difference against a ~45-point seed-to-seed noise floor without ~10 seeds/cell for a payoff capped at ~1 point of P99; the plateau itself (lam in [0.25,0.5] all comparably better than 1) is the finding, not a pinned optimum.
- Provenance recorded: the refined table's lam=1 baseline lookup was edited mid-run (commit cfd36e3) to fall back to the Gate-1-run fresh (k=10,seed=2) cells in results/lambda_gate1/ when the fixed existing_lam1() map has no entry for them (it only covers k=1/k=5 reuse). No new simulation; same Gate-1 P99 numbers, just widened what analyze() reads. Pre-fix script reproduces only the seed=1 rows. Noted in [[workflow-aware-decision-rules]] and [[novelty-register]].

## [2026-10-26] decision (user) | lambda sweep stop-decision reversed; seed-expansion launched
- User reversed the "stop refining" call (same day, see entry above) and asked to run the more-seeds-at-k=10 experiment instead of more lam values. output/data-analysis/lambda_seeds_probe.py added: seeds 3-10 x lam in {0,0.25,0.5,0.75,1,2} x {F1,F2}, k=10 (reuses lambda_gate1_probe.one(), same RUNS dir/schema). 95 runs launched detached (PID 1157, 6 workers, log /tmp/lambda_seeds_batch.out), ~305s/run observed on smoke test.
- Goal: resolve whether lam=0.25 genuinely beats lam=0.5 (pooled ~5-point difference seen at n=2) once n~10 seeds/cell are available, against the previously-estimated sigma ~45 noise floor.

## [2026-10-26] data | baseline-matrix updated with the final_ablation.py result (was stale)
- results/fx.txt (completed 24 Oct, 18 dev cases) had landed but baseline-matrix.md still said "re-running" / "earlier result on older controller". Updated with final numbers: HPA +2.3% (12/18 wins, HPA keeps ~98% of our gain), Fifer +32.1% (16/18, 4.4x our cold starts), Kraken +6.2% (13/18), jsq +11.3% (18/18), steal +35.2% (18/18, widest margin), textbook stack (hpa+jsq) +14.2% (18/18). All still gain 32-60% over best-existing (B*/RL/RL_CAL) despite losing to FROZEN-2.

## [2026-10-26] task | FaaSPR: smoke-tested, metrics aligned to the paper's own, load x state-size grid launched
- Smoke test (F1 r0.7 s1, 140s): fp_place and fp_route healthy (fp_route: 12.6% task-level storage-repair fallback, unplanned 0.3%). fp_both NOT sane yet: 47.5% of requests unplanned (storage-feasibility interaction between FaaSPR's own placement and routing, not seen in either alone) -- held back, not run at scale.
- User asked to check FaaSPR's own reported metrics (read from knowledge/sources/jia-2025-faaspr.md, already ingested): average latency, P99, resource consumption -- not just our P99 headline. faaspr_sweep.py grid_analyze() now reports all three (avg_makespan, p99_makespan, mean_containers as the resource-consumption proxy).
- output/data-analysis/faaspr_sweep.py extended with a load x state-size grid (grid_run/grid_analyze): ours/fp_place/fp_route x F1/F2 x rho in {0.5,0.7,0.85} x k in {1,5,10} x seed=1 (54 runs), rebuilding scenarios via p3_scaling_probe.build generalised over rho, rather than reusing fixed-k D1 pickles. Launched detached (PID 1345, 3 workers), followed automatically by the original fixed-k dev grid (fp_place/fp_route, 36 runs).

## [2026-10-26] fix | FaaSPR comparison caveat: not the same P99 as the paper (user caught this)
- User correctly flagged that fp_place/fp_route P99s are not comparable to FaaSPR's own published numbers (different hardware/workload/scenario entirely: CloudLab 8x64-core + remote Redis + 6 named workflows + Azure top-2% trace vs our edge-node simulator + SeBS-Flow/Alibaba DAGs + calibrated F1/F2 traffic). Clarified in baseline-matrix.md: the comparison is "FaaSPR's algorithm ported as a swap-in inside our own controller/scenario" (same as every other row in sections 2/4), valid only within our own simulator (fp_place/fp_route vs ours, same seed) -- never against the paper's absolute figures. "Beat FaaSPR on its own metrics" (prior entry) means same metric TYPES, not same numbers.

## [2026-10-26] ingest (re-read) | jia-2025-faaspr: precise latency-metric definition (user question)
- User asked whether our P99 and FaaSPR's P99 are the same metric. Re-read pp. 2068-2069, 2072 from an unprotected copy (pikepdf strips the owner-password restriction; library PDF opens with empty user password, no re-acquisition needed). Found: FaaSPR's LP internal latency variable excludes cold starts (p. 2069), but the REPORTED evaluation metric ("99th tail latency", Fig. 8b) is the full per-workflow completion latency including cold starts/queueing/transfer -- same statistical object as our p99_makespan, comparable in kind (never in absolute magnitude, different hardware/workload). Resource consumption formally defined (p. 2072): sum of resource-occupation x execution-time product, normalized to FaaSFlow -- closer to our provisioned_slot_s than mean_containers, though neither is an exact unit match. Added as source-page addendum (jia-2025-faaspr.md, section 14).

## [2026-10-26] task | FaaSPR port: fp_both storage deadlock fixed; algorithm/formula fidelity audit
- Diagnosed fp_both's 47.5% unplanned rate (faaspr_both_diag.py): FaaSPR's grouping placement consolidated 6 of 30 functions onto a single host; one such host sat at -10 to -19 units of free storage continuously, leaving FaaSPRRouter's per-task repair step zero fallback candidates (the paper's routing LP constrains only execution-rate capacity, never our model's explicit per-node storage budget). Fixed with a minimum-replication floor in dfps/controllers.py::faaspr_placement (adaptation 5, swap-based, conserves both functions' totals): any function with >= 2 instances is kept on >= 2 hosts. n_unplanned dropped 2410 -> 0 on the same case; residual exception is the one function with exactly 1 total instance (cannot be split regardless). fp_both added to faaspr_fig11.py and faaspr_sweep.py's GRID_VARIANTS/grid_analyze as a genuine "whole ported design" comparison point; 18-cell grid launched.
- User asked for a careful fidelity audit of the ported algorithms/formulas before trusting a "whose design is better" comparison. Re-read Sec. IV (Algorithms 1/2, horizontal/vertical grouping + migration-minimizing priority) and Sec. V (Constraints 1-3, the LP objective, multi-stage threshold search) directly from the paper text and checked line-by-line against dfps/controllers.py::faaspr_placement and dfps/dispatchers.py::FaaSPRRouter. Verdict: faithful, no correctness bugs. Found and disclosed three previously-undocumented approximations (now in the functions' own docstrings as adaptations 6/7): (1) the cold-start reuse ratio uses the horizontal group's actual (possibly uneven) instance share rather than the paper's idealised even-split denominator; (2) the transmission-saving term's edge weight uses a flat network-average hop count rather than a pair-specific cost, since the paper gives no explicit edge-weight formula; (3) the routing fallback for a workflow whose LP-solved frequencies are all ~zero (uniform distribution over near-best-latency paths) has no paper counterpart -- needed only because our sampled path set is non-exhaustive, unlike the paper's.

## [2026-10-26] task | state-transfer modeling check: topology-mismatch finding, confirmed empirically
- User asked whether state-transfer/data-transfer cost is modeled suitably, worried our superiority over FaaSPR might come from under-modeling it. Checked dfps/network.py::Network.stt -- a real store-and-forward multi-hop formula (hop_count x (epd + size/bw)), identical code path for every controller (no per-controller discount), magnitudes realistic (0.2-4s/hop on 10-200+MB states at bw=50MB/s, vs 2-10s exec times), epd=0/bw=50 inherited from the original DFPS paper project-wide, not introduced for this comparison. In faaspr_fig11.py's breakdown, transfer is the single largest driver of the ours-vs-FaaSPR-ported makespan gap (15% of makespan for ours vs 35-36% for fp_route/fp_both).
- Root cause found by reading the placement code, not assumed: dfps/controllers.py::affinity_placement_v2 and ::transport_placement (our own default placement paths) both cost against EXACT pairwise hop distances to a partner function's real current location (`h[k, nodes_g]`). FaaSPR's own published Algorithm 2 priority formula (faithfully ported, see 2026-10-26 fidelity-audit entry above) has no distance term at all in its transmission-savings calculation -- only co-location probability x a flat per-edge weight, correct for FaaSPR's own flat single-switch 8-server CloudLab cluster but structurally blind to the distance variance of our 80-node multi-tier edge topology (confirmed: mean hop 4.87, range 1-8, diameter 8).
- Hypothesis tested directly, not just argued: ran all four variants (ours/fp_place/fp_route/fp_both) on a new matched-setup scenario (output/data-analysis/faaspr_match_setup.py, built this session) -- FaaSPR's own cluster shape (8 servers, flat all-to-all hop=1 topology, 50MB/s, ~322 slots from the paper's ~402GB/~1.25GB-per-instance) and trace shape (individual Azure top-2% traces rate-matched to the paper's own 203.8 req/min average, aggregate-scaled by 1/15 for the 15-concurrent-workflow residual mismatch -- our workflow corpus is kept, see faaspr_match_setup.py's docstring for the full chain of fixes). Result: on the flat topology all four variants converge (p99 75.4-77.0, transfer 0.41-0.68s -- noise-level spread), versus the 80-node edge topology's 2-4x gap (p99 157-261, transfer 9.9-39.0). Confirms the topology-mismatch explanation empirically: FaaSPR's algorithm is only at a disadvantage on topologies with real hop-distance variance, not against a simulator bias.
- Conclusion communicated to user: state-transfer modeling is realistic and applied identically to every controller; a meaningful share of "our" advantage in the FaaSPR comparison is attributable to a genuine domain mismatch (FaaSPR's design fits a flat cloud rack, not a multi-tier edge topology), which should be stated explicitly in any writeup rather than left as an unqualified "ours wins."

## [2026-10-26] task | Graph-Aware dispatcher + its paper's baselines; FaaSPR lam confound fixed; moves-off arm
- Ported Liang et al. 2026 (Future Internet 18:265) Graph Scheduling and its baselines as dispatcher swap-ins in dfps/dispatchers.py: GraphAware (Eq. 21 with eta=gamma=0, min-max normalised per decision, per-plan Psi update; 6 fidelity caveats in its docstring), RoundRobin, resource_fit, heft_like (upward rank, EFT with max(data ready, node ready)); Comm.-Cost-Aware Greedy == existing greedy_eft; MLP-Based Scheduler not ported (learned, unpublished weights). Runner output/data-analysis/graphaware_sweep.py; beta selection rule fixed before tuning (5 values on 4 dev cases, mean P99/best-per-case). Smoke test (F1 r0.85 k5, 60 s window) clean for all five.
- Methodology (user question): a dispatcher is a single decision layer, so these rows are layer swap-ins (baseline-matrix section 5), never a whole-system comparison. Moves-off arm added (FROZEN2 + rebal=False; no_inner stays True) to separate dispatcher quality from what our request moves repair.
- Fixed a confound introduced earlier today: fp_place/fp_route/fp_both keep our request moves, so lam is our parameter there too; they now use lam=0.5 like "ours" (faaspr_sweep GRID_VARIANTS, faaspr_fig11, faaspr_match_setup). Dev-grid VARIANTS stay at lam=1.0 (their reference is lam=1.0). Stale lam=1.0 results moved (not deleted) to results/faaspr_grid/stale_lam1/, results/fig11_rich/stale_lam1/, results/stale_lam1/; the grid fp_place cells also predated the minimum-replication floor fix.
- Runs chained behind existing jobs (free RAM ~0.7 of 16.5 GB): GA tune -> pick -> moves-on grid (72) -> moves-off arm (108); after the lambda sweep: FaaSPR grid reruns (54) -> Fig. 11 fp_* (6) -> matched-setup fp_* (3).
- Beta tuning, first case (F1 r0.85 k10): P99 355.1 / 358.8 / 342.7 / 331.8 / 317.0 for beta 0.25 / 0.5 / 1 / 2 / 4 (DFPS matcher, same case: 321.3) -- falling up to the top of the grid. Declared extension (user decision, made on this one case only): if the rule picks beta=4, add beta in {8, 16} on the same 4 tune cases and re-apply the rule; no further extension, a 16 win is frozen and reported as a boundary optimum. Implemented as `graphaware_sweep.py select` (tested on synthetic curves for all three outcomes); the GA chain now runs select -> run -> run_nm.

## [2026-10-27] decision (user) | research scope fixed: placement/re-placement under externally-sized containers
- User's motivating concern: inconclusive baseline search traced partly to an unclear scope (mixing sizing and placement). Decided, across a working session, to narrow the contribution to runtime placement, relocation and request-move decisions, with per-function container counts taken as an external autoscaler input (not a contribution) -- grounded in [[baseline-matrix]]'s own ablations (HPA-style sizing swap kept ~98% of the controller's gain; disabling request moves raised geometric-mean P99 8x).
- Extended twice at the user's request, each time toward more realism for an eventual Q1-journal submission with testbed validation: (1) heterogeneous container resource weights (continuous GB, matching [[jia-2025-faaspr]]'s 0.5-2GB range) replacing DFPS's uniform-slot assumption -- turns placement into vector bin-packing, and flags that DFPS's own placement formula is not well-defined under continuous weights (recommended: homogeneous-regime-only DFPS baseline for phase 1, a weighted port deferred); (2) compute resource contention (linear processor-sharing slowdown under node CPU overload) and network link contention (max-min fair sharing per hop under concurrent transfers, small fixed same-node overhead) -- both new simulator mechanisms, not yet built; every existing baseline-matrix result predates them and will need re-running once they exist.
- Recorded in full as [[problem-scope]] (10 sections + open-decisions list: D2 count-fitting rule, DFPS fairness, spatial workload realism, container-weight distribution shape, D8-D10 contention model choices). `input/description/project-description.md` still the empty template -- not yet filled in from this.

## [2026-10-28] task | move-rule penalties, Step A: dimensions and causes of the P99 problems (no new mechanism built)
- Context: slack_frac_aware (dfps/o3s.py rebalance_step, 2026-10-27; urgency_gain / pingpong_penalty / frac_penalty, default off) tuned on the full 900 s F3 window: urgency 0.02/0.05/0.15 -> P99 215.7/207.5/217.8, frac 0.5/1.0 -> 207.1/208.6 (baseline 211.37). User: flat constants are scenario-blind; find the right dimension and cause for each term first, and separate adaptive re-moves from thrashing before penalising ping-pong.
- Scripts: output/data-analysis/penalty_stepA_collect.py (one baseline run, logging only: every relocation with source, queue position, AET parts; every start), penalty_stepA_analyze.py, penalty_stepA_extra.py; reports in results/penalty_stepA/. Move counterfactual = the (pos+1)-th start at the old pool after the move (FIFO slot); a first version using the queue neighbours was biased (the run behind a moved run has almost always moved too -- the rule stops a queue at the first non-mover) and was replaced.
- Findings: (0) the whole tail is the top critical-path quartile (CP >= 26 s); their stretch is not higher, so P99 is an absolute-seconds problem. (1) fracture cost is exactly dhops x (epd + size/bw), 98% caused by our own rebalance moves; relevance (on the realised critical path) is predicted by the child's structural float (AUC 0.75), not by state size (0.42): 64% for zero-float children vs 19-29% otherwise -- AET's uniform lam=0.5 misweights both. (2) join gap is ~95% desync, not structure (tail 50.4 of 53.3 s); a task that is the last missing input of its join is on the critical path with P = 0.99-1.00 (vs 0.08-0.19), but only ~6 s/request of tail wait accrues after that point -- most desync builds upstream. (3) urgency: the SLO-budget slack used by _slack ranks tail-critical tasks worst (AUC 0.65; budget 3xCP gives the tail's own large workflows MORE slack); absolute projected sojourn (elapsed + remaining critical path) 0.91. (4) re-moves are not thrashing on average: returns are the best moves (net +7 s, 28% harmful; they undo fracture), onward re-moves ~ first moves; what hurts is low predicted gain relative to the function's service time (gain < 0.25 mu: realised ~0, 52-58% harmful), whatever the move count. Outcome-conditioned "tail critical path" move rows look negative but are selection-biased; the ex-ante large-workflow class is positive (+3.6 s net).
- Open: margin normalisation (absolute vs mu vs mu/sqrt(c)) is not separable here (mu spans only 3.6-9.3 s; AUC 0.653-0.664) -- needs Step D on other scenarios. Proposed formulas await user approval before Step B/C.

## [2026-10-28] task | move-rule penalties, Step A by workflow family (user: length bias + selection bias)
- User concern: the pooled P99 tail is 98% fork-join (mostly the 16-task, CP 53.7 s type), so pooled diagnostics optimise for long DAGs; and outcome-conditioned tail rows are selection-biased. Re-ran on the same baseline dump: output/data-analysis/penalty_stepA_family.py, report results/penalty_stepA/report_family.txt. Families derived from DAG structure, not assumed: chain (5 types, 7847 req), fan-in (4, 5171), fan-out (1, 1020), fork-join (5, 6263); worst 10% taken within each family and each type.
- Bottlenecks of each family's worst 10% (share of its extra sojourn over the other 90%): moved-task wait is the largest everywhere (35/51/43/46% chain/fan-in/fan-out/fork-join -- congestion the moves were trying to fix, not harm from moves: ex-ante moves are net positive in every family); service-time noise 14-30% (not addressable by placement); join desync 32% fan-in, 24% fork-join, 0 elsewhere; fracture extra-hop 5-13% (largest fork-join). So the join term is family-specific, the fracture term is a minor contributor everywhere.
- Selection bias, measured: conditioning on the family's P90 still flips the sign of move value (fan-in critical-path moves: -2.81 s net in the worst 10% vs +4.63 s in the other 90%; ex-ante +3.7 s). P90 does not remove the bias -- only ex-ante cuts do; P90 kept for robustness reporting, not for validating move value.
- Robust across all four families (ex-ante): moves with predicted gain < 0.25 mu are net ~0 or negative (46-60% harmful), >= 0.5 mu clearly positive; returns are the best-value re-moves in chain/fan-in/fork-join.
- Urgency: within one workflow type every slack variant is the same quantity shifted by a constant; they differ only across types. Against each request's own family's worst 10%, absolute projected sojourn wins (AUC 0.775); against its own TYPE's worst 10% (the fair target) it drops to 0.628 and projected sojourn / type median sojourn wins (0.749). The urgency dimension therefore encodes the objective (pooled P99 vs per-type tails) -- a user decision.

## [2026-10-28] task | move-rule penalties, Steps B/C stage 1 (full 900 s F3, 3 seeds, burn-in 120 s): no term beats the baseline reliably
- Implemented dfps/o3s.py::_rebalance_terms (churn move_terms: margin_theta, urgency_priority [projected sojourn / type's online median], join_gate, relevance_out [edge classes 1.0 cut edge / 0.39 / 0.21, derived in Step B]); sim.py keeps soj_log. Driver output/data-analysis/penalty_stepBC.py, reports results/penalty_stepBC/report_stage1.txt. Flag on with every term off reproduces the baseline exactly (211.37 / 70430 moves).
- Burn-in: moving the cut from 60 s (simulator warm-up) to 120 s changes pooled P99 by +0.3% (243.2 -> 244.0) and no family by more than 0.9%: no startup transient to remove; the regime shift is visible (stretch peaks 3.6 at 600-660 s, 2.4 after 720 s).
- Each seed draws a DIFFERENT workflow set (fan-in types 4 / 1 / 0 in seeds 1 / 2 / 3, chains 5 / 6 / 9): seeds are not replicates; fan-in evidence is seeds 1-2 only; baseline pooled P99 per seed 210 / 220 / 302, so a percentile pooled over seeds is dominated by seed 3 (it made fork-join look worse while 3/3 seeds were individually better) -- use per-seed changes with paired request-level bootstrap.
- Result (mean over seeds of per-seed P99 change, paired bootstrap 95% CI): margin 0.25 +2.0% [+0.7,+3.6] pooled, fork-join +3.5% [+1.5,+4.9] (significantly WORSE); 0.375 +1.7%, 0.5 +2.5% worse; 0.125 +0.2% [-1.3,+1.5] pooled but chain +4.7% [+2.2,+7.6] worse. Margins cut moves 6-21% at no P99 gain. Urgency +0.2% [-1.3,+1.7], join gating +0.5% [-0.8,+2.0]: null. Relevance -1.4% [-2.6,-0.1] pooled (fork-join -1.3% [-2.9,+0.5]; per seed -1.1/-3.3/+0.3): the only nominally positive cell, one of ~56 tested, so not established. P99 noise per run is ~2-3%.
- Consequences: (1) the 2026-10-27/28 single-run readings of slack_frac_aware (urgency 0.05 -1.8%, frac 0.5 -2.0%) are within this noise and must not be cited as wins; (2) Stage 2 as specified (margin 0.25 + terms) is not run: 0.25 is significantly worse and the margin rule's Step A premise (low-gain moves are coin flips) does not translate into a P99 gain; (3) stage 3 (margin 0.125 + urgency/join combinations, and urgency x join with no margin) still running, 7 runs; its numbers decide whether the interaction hypothesis (urgency and join gating complement each other) has any support.

## [2026-10-28] task | move-rule penalties, stage 3 (margin 0.125 combinations, urgency x join): null; DAG Topology Suite launched
- Stage 3 (full 900 s F3, 3 seeds, burn-in 120 s, paired-bootstrap CI over per-seed changes): m125+U +0.0% [-1.4,+1.1], m125+J -0.1%, m125+UJ +0.5%, UJ (no margin) +0.4% [-0.9,+2.0], m125+UJR +1.8% [+0.4,+3.2] (significantly worse; fork-join +2.7%). No synergy between urgency and join gating; urgency does not rescue the margin; relevance is not additive (alone -1.4% in stage 1, +1.8% inside the four-term set) -- consistent with its stage-1 signal being noise.
- Suite (user request): output/data-analysis/dag_suite.py (five archetypes x 15 variants, structure fixed across seeds so seeds are true replicates; F3 arrivals, rho 0.7, data x1, heavy x10) and dag_suite_run.py (baseline vs U / J / R isolated, composite also UJR and the pair runs UJ, UR, JR; join-gating firing counters in O3SimAdjuster.term_stats). Note: relevance on a chain is a downstream-weight change 0.5 -> 1.0 (all edges are cut edges), reported separately. Results in results/dag_suite/.

## [2026-10-28] task | DAG Topology Suite + physical check: relevance dropped, join gating inert on its targets; placebo noise floor running
- Suite (results/dag_suite/report.txt; 5 archetypes x 15 variants, 3 seeds, paired request bootstrap). Pre-registered rules: join gating diamond -0.2% [-1.4,+1.3] (1/3 seeds), grid -0.2% [-1.7,+1.5] (2/3) -> not a win; relevance on data-heavy +0.1% [-1.6,+2.3] -> dropped; relevance on chain (weight change 0.5 -> 1.0) -0.7% n.s.; UR vs U directly +0.5% [-0.9,+2.0] n.s. Join gating fires only where joins exist (chain 0 of 272k candidates; diamond 2.0%, grid 3.3%, composite 1.5%, heavy 1.7%); ~99% of gating candidates move.
- Not pre-registered: composite U/J/R/all six pairs and triple -1.3 to -4.0%, all 3/3, interactions all ~+3 -- the signature of a high-luck shared baseline (request bootstrap does not see run-to-run trajectory noise). Heavy J -3.9% [-5.5,-2.0] 3/3. Placebo controls launched (baseline policy, move clock 2.001 / 1.999 s; dag_suite_run.py P1/P2): seed 1 placebos already move P99 by about +-1.5%.
- Physical check (physical_check.py, deterministic re-runs with trace + decision instrumentation; instrumented baseline reproduces 211.4): relevance on heavy -- critical-path extra hop -9.8%, but all-edge extra hop +8.8%, MB x hops +1.5%, relocated MB +1.7%, join desync +3.3% (all 3/3): it shifts transfer onto non-critical edges whose float is consumed under load, so it moves more bytes and buys nothing; on F3 the same pattern (all-edge extra hop +17%, MB x hops +5.5%). No gridlock: relevance vetoes 17.9% (heavy) / 11.7% (F3) of plain-rule moves but adds as many, total acceptance and backlog unchanged; with urgency it vetoes 1%. Join gating on diamond/grid: desync +0.2% / -0.7%; it changes the accept decision in only 412 / 603 of 300k / 256k evaluations -- an ordering-only lever on tasks that would have moved anyway, consistent with Step A (most desync builds upstream, ~6 s/request reachable at the gate).

## [2026-10-28] task | placebo noise floor: run-to-run P99 noise ~1.5% per run; only two marginal cells survive, both need confirmation
- Placebo (dag_suite_run.py P1/P2: baseline policy, move clock 2.001 / 1.999 s; 30 runs): per-seed P99 change vs baseline SD 1.9% (max |5.1%|), per-run sigma 1.46% (P99) / 1.49% (P90) from the 3 null runs per seed. The paired request bootstrap used so far does not see this trajectory noise and was too narrow. The composite baseline ran high-luck: its placebos sit 1.5% below it -- explains the uniform ~2% composite "gains" and the +3 interactions.
- Re-referenced to the mean of the 3 null runs per seed, Bonferroni over 19 cells (|z| > 3.0): all single terms and pairs on all five archetypes within noise. Two cells just past the threshold: composite U+J+R -3.0% (z -3.09; seeds -4.6/-1.6/-2.8; P90 -1.8%, z -1.8) -- odd structure, since no pair shows it; heavy J -3.3% (z -3.39; seeds -2.1/+0.1/-8.0) -- rests on one seed beyond the largest placebo shift, and the physical check shows desync only -1.0%, P90 -0.5%, 357 changed decisions of 150k. Neither is claimable without a confirmatory run on fresh seeds.
- Standing verdicts: margin dropped; relevance dropped (data-heavy P99 n.s., more bytes moved); join gating fails its pre-registered targets (diamond/grid, desync unchanged, ~0.1% of decisions changed); urgency null on every archetype. Detectable effect with 3 seeds at this noise: about 3% P99.

## [2026-10-28] task | criticality-aware dispatch, gate 1 (honest ceiling): data-heavy -7.6% P99 (z -7.3), F3 x5 -1.6%
- Built: Sim(queue_priority=...) hook (dfps/sim.py; None == FIFO, tests 78/78) and dfps/dispatch_priority.py (gate: join-gating run first, else FIFO; full: gating first, then (elapsed + remaining critical path) / type's online median sojourn). Uncapped (no starvation control). Runner output/data-analysis/dispatch_ceiling.py, report results/dispatch_ceiling/report.txt; 3 seeds, referenced to the mean of base + 2 placebos per seed.
- Pre-registered gate metric (pooled P99): heavy full -7.6% (z -7.26; seeds -3.5/-5.2/-14.2; P90 -4.1%) -> >= 6%, build; F3 full -1.6% (z -2.57; seeds -4.0/0.0/-0.7) -> < 3%, would not build; gate-only -0.4% (F3) / -0.9% (heavy) -> the structural override alone is not enough. Replay ceiling A_all -8 to -25% but A_unmoved only -0.7 to -4.7%: the replay mostly credited moved tasks whose wait includes relocation, as its docstring warns.
- Post hoc (not pre-registered): per (seed, type) P99, full improves 78% (F3) / 82% (heavy) of cells, median -6.5% / -5.2%, vs placebo median -0.6% / +0.4%; cells worse than +5%: 11% / 4% vs placebo 22% / 27%. Normalised urgency spreads the gain across workflow types -- pooled P99, dominated by the longest types, understates it on F3. Mean sojourn ~unchanged (-0.1% / -1.3%): priority redistributes wait toward urgent requests.
- Mechanism: gate cuts join desync 5.1% (F3) / 4.4% (heavy), 3/3 seeds both, but desync is not what sets P99; full's gain is in moved-task wait on the critical path (-2.0% / -5.3%). Uncapped full raises per-task wait P99 by 8% (F3) / 14% (heavy) -> starvation control is warranted, although no workflow type is harmed beyond placebo spread.

## [2026-10-28] decision (user) + pre-registration | criticality-aware dispatch evaluation (written BEFORE any evaluation run)
- User decisions: load diamond/grid to baseline stretch >= 3; starvation controls approved with aging 2x the function's online median wait as primary (3x, 5x sensitivity); Bonferroni with two metrics (pooled |z| > 2.95, separate threshold for the per-type sign test); priority-aware AET only as a diagnostic on data-heavy; PRIMARY metric = per-type P99 (mechanism claim), pooled P99 = SLA table. Gate-only kept to report join gating on loaded scenarios.
- Built (all default-off, tests 78/78): dfps/dispatch_priority.py QueuePriority("full", aging=2.0): tiers overdue (elapsed + remaining critical path >= type's online P95 sojourn) > join-gating > aged (wait > aging x function's online median wait; oldest first) > rest; within tiers normalised urgency. Sim callbacks on_start / won; O3SimAdjuster churn prio_aet. Calibration (dispatch_calib.py, seed 1 baseline): grid stretch 3.01 / 3.20 / 3.67 at rho 0.80 / 0.85 / 0.90 -> rho 0.85; diamond 2.41 / 2.70 / 2.89 at 0.80 / 0.85 / 0.90 -> next step 0.93 / 0.95, rule: smallest tested rho with stretch >= 3; if none, the diamond is reported as not loadable to 3 and excluded (Bonferroni stays at 8). Smoke (heavy s1): full2 P99 312.9 (FIFO base 324.0); aged tier decided 33% of dispatches.
- Registered analysis = output/data-analysis/dispatch_eval.py docstring and report(): scenarios f3 (x5), heavy, diamond, grid; seeds 1-6; nulls base + P1/P2 (move clock 2.001 / 1.999 s); variants gate, full2. PRIMARY: per-type P99 sign test over (seed, type) cells with >= 100 requests vs 1/2, p < 0.05/8, calibrated by P1 vs (base, P2) which must not reject. SECONDARY: pooled P99 vs mean of nulls, z < -2.95 and >= 4/6 seeds. PHYSICAL: full2 -> critical-path wait of moved tasks falls (mean < 0, >= 4/6 seeds); gate -> join desync falls on diamond and grid. STARVATION reported: task wait P99/P99.9/max, types worse than +5% on average, tier counts. Established = PRIMARY rejects in favour AND PHYSICAL holds. Sensitivity (descriptive only): full3/full5 seeds 1-3 all scenarios, full2_aet heavy seeds 1-6.
- [2026-10-28, same entry, before the diamond runs] Diamond calibration step 2: stretch 3.15 at rho 0.93, 3.40 at 0.95 -> rho 0.93 by the registered rule (smallest tested rho with stretch >= 3).

## [2026-10-29] result | criticality-aware dispatch evaluation -- final verdict (registered analysis, all 150 runs complete)
- All 120 primary runs (f3/heavy/diamond/grid x seeds 1-6 x base/P1/P2/gate/full2) and 30 sensitivity runs (full3/full5 seeds 1-3 all scenarios, full2_aet heavy seeds 1-6) complete. Calibration check passed on every scenario (P1 vs mean(base,P2) per-type sign test did not reject: p 0.461/0.916/0.343/0.916 for f3/heavy/diamond/grid, all > 0.05).
- **full2 (criticality-aware dispatch, aging 2x) is ESTABLISHED on all four scenarios** by the registered rule (PRIMARY rejects in favour AND PHYSICAL holds): per-type P99 sign test p = 2.97e-05 (f3, 65/90 cells improved) / 9.18e-11 (heavy, 75/90) / 1.78e-11 (diamond, 76/90) / 1.14e-07 (grid, 70/90), all well under the Bonferroni threshold 0.05/8 = 0.00625. PHYSICAL (critical-path wait of moved tasks falls, >=4/6 seeds) holds on all four. Median per-type P99 change: f3 -3.1%, heavy -4.5%, diamond -6.1%, grid -3.7%, overall median across all 360 (seed, type) cells -4.3%.
- **gate (join-gating only) is NOT established anywhere**: p = 1.0 (f3) / 0.0725 (heavy) / 0.461 (diamond) / 0.461 (grid) -- never crosses the Bonferroni threshold; f3 and diamond/grid aren't even directionally favourable at the pooled-seed level. Confirms the diagnosis that join-gating alone was never where the headroom was.
- This confirms the session's central diagnosis: the headroom Step A located was in dispatch order (who starts next at a FIFO pool), not in the move-rule layer -- none of the four earlier move-rule terms (margin, urgency, join-gate, relevance) ever touched dispatch order, and once dispatch order itself is made criticality-aware, a real, noise-robust, physically-grounded P99 improvement appears on every tested topology.
- Sensitivity (descriptive only, not part of the established claim, workload/topology-dependent):
  - full2_aet (heavy, priority-aware AET diagnostic) vs full2: median per-type P99 change +2.7% (6/6 seeds) -- making the move-rule's own wait estimate priority-aware did not help on top of full2 here; if anything slightly worse on this scenario. Diagnostic-only, no action taken.
  - full3 (aging 3x median wait, seeds 1-3) median per-type P99 change vs nulls: f3 -4.8%, heavy -6.9%, diamond -6.1%, grid -3.2%.
  - full5 (aging 5x median wait, seeds 1-3): f3 -5.7%, heavy -6.4%, diamond -6.1%, grid -3.7%.
  - Aging 3x/5x look comparable to or slightly better than the registered 2x on these 3 seeds, but this is 3-seed, non-Bonferroni-corrected, descriptive data only, per the pre-registration -- it must not be used to retroactively re-pick the aging threshold. If a follow-up wants to test a higher aging threshold as the primary variant, that requires its own fresh pre-registration, not a swap based on this sensitivity read.
- **Evaluation phase declared complete.** No code, mechanism, or threshold changes should follow from this entry without a new pre-registration.

## [2026-10-29] decision (user) + pre-registration | aging-multiplier selection (written BEFORE any of these runs exist)
- User decision: do not add new mechanism (no per-workflow-type adaptive setting, no formula) -- the full2 mechanism's per-type harm/spread data showed no workflow type harmed and a modest 5-9pp spread across types on every scenario, which does not support per-type tuning. The only open free parameter is the one already in the mechanism: the aging multiplier (QueuePriority("full", aging=X)). User asked to find the best single global value, testing X=1.0 in addition to the already-built 2.0/3.0/5.0, and explicitly asked that the comparison not mistake noise for improvement -- i.e. the same sign-test + Bonferroni + placebo-calibration discipline as the full2 registration, not a raw-median read like the earlier 3-seed sensitivity table.
- Scope: scenarios f3/heavy/diamond/grid (same RHO as before), seeds 1-6, aging in {1.0, 2.0, 3.0, 5.0} (new config full1 = dict(prio="full", aging=1.0); full3/full5 extended from seeds 1-3 to 1-6 to match full2's seed count -- unequal seed counts would make this comparison itself unreliable). Reference = mean of the same three null runs (base/P1/P2) per seed, already run; no new null runs needed.
- Registered analysis, applied identically to all four aging values (this is a head-to-head comparison among aging values, a separate registered question from the full2-vs-gate build decision above, with its own correction):
  PRIMARY: per-type P99 sign test over (seed, type) cells with >= 100 requests, two-sided vs 1/2, Bonferroni over 16 tests (4 aging values x 4 scenarios): p < 0.05/16 = 0.003125. Calibration (P1 vs mean(base,P2)) reused from the existing registration -- already checked, did not reject on any scenario (p 0.343-0.916).
  PHYSICAL: critical-path wait of moved tasks falls (mean of per-seed changes < 0, >= 4/6 seeds) -- same criterion as full2's PHYSICAL check.
  STARVATION (reported, not a gate unless it fails): per-type cells harmed > +5% on average (>= 3 seeds); task wait P99/P99.9/max vs base.
- Selection rule (fixed in advance, to prevent picking the best-looking value after the fact): on each scenario, among the aging values whose PRIMARY rejects in favour AND PHYSICAL holds AND no workflow type is harmed > +5% on average, the winner is the one with the most negative median per-type P99 change. If no aging value clears all three gates on a scenario, that scenario keeps full2 (already established) by default. A single value is adopted as the new global default only if it wins on all four scenarios; otherwise report per-scenario winners and keep full2 (aging=2.0) as the global default, noting the scenarios where a different value would do better.
- Runs needed: full1 all 6 seeds (24 runs), full3/full5 seeds 4-6 (24 runs) = 48 new runs; full2 and the null runs are already complete and reused as-is.

## [2026-10-29] result | aging-multiplier selection -- final verdict
- All 48 runs complete (full1/full3/full5 now all at 6 seeds, matching full2). output/data-analysis/dispatch_eval.py report_aging implements the registered comparison.
- **Every aging value (1.0/2.0/3.0/5.0) clears PRIMARY (p << 0.05/16 on all 16 scenario x value cells, range 1.8e-11 to 3.2e-12) and PHYSICAL (wait_moved falls, >=4/6 seeds) on every scenario, with no workflow type harmed > +5% anywhere.** The mechanism's benefit is robust to this parameter across two orders of magnitude of aging threshold -- a useful finding in itself: the win is not a fragile artifact of the 2x choice.
- Per-scenario winners (lowest median per-type P99 change among eligible values): f3 -> full5 (-5.4%), heavy -> full3 (-6.9%), diamond -> full5 (-6.1%, tied with full2/full3 at -6.1%), grid -> full2 (-3.7%). No value wins on all four scenarios; margins between the per-scenario winner and the other eligible values are small (<=1.3pp in every case), consistent with ordinary seed-to-seed variation rather than a real per-topology optimum.
- By the rule fixed in advance (adopt a new global value only if it wins on all four scenarios, else keep full2): **no single global winner -> full2 (aging=2.0) remains the global default.** No per-scenario adaptive setting is adopted -- the disagreement is not large enough to outweigh the added complexity, matching the user's decision earlier in this entry not to add per-workflow or per-scenario tuning without a clear diagnostic signal, which this comparison did not produce.
- **Aging-multiplier selection phase complete.** The dispatch-order mechanism (QueuePriority("full", aging=2.0)) is the final, established setting from this evaluation. No further threshold changes without a new pre-registration.

## [2026-10-29] result | 2x2 grid re-run on the extended simulator (re-layout x moves+criticality dispatch), vs B*/RL/RL_CAL
- User decision: re-run the original 2026-10-22 grid2x2.py's A/B/C/D design (fixed-layout-nothing-adapts / fixed-layout+moves /
  re-layout-only / both) under the current code, since dfps/controllers.py, dispatchers.py and model.py changed since -- and
  fold the newly-established criticality-aware dispatch (QueuePriority("full", aging=2.0)) into cells B and D on top of the
  finish-time move rule, so the grid now tests {re-layout} x {moves + criticality dispatch}. Scope: same F1/F2 x rho
  0.5/0.7/0.85 x seeds 1-3 (18 cases) as the original, for direct comparability with baseline-matrix.md. Compared against the
  existing B*/RL/RL_CAL comparison baselines only (not the full ablation table).
- **Found and fixed a real compatibility bug before running anything**: dfps/model.py's Scenario.fw field (added 2026-10-27)
  defaults to an all-ones array in __post_init__, but __post_init__ never re-runs on unpickling, so every pre-existing
  Scenario pickle (e.g. results/d1_headroom/*.pkl, from 2026-10-15) loaded with fw=None and crashed downstream (need @ sc.fw
  etc, ValueError). Fixed with a __setstate__ that re-derives fw when absent/None. Verified: the repaired pickle now gives
  fw=ones as expected; tests 78/78 unaffected. Because fw=None/ones is bit-identical to the pre-fw code path (verified
  separately in controllers.py's own docstring, 0 mismatches / 30k trials), this means the cached B*/RL/RL_CAL/HEU result
  JSONs (results/d1_headroom, results/d1_baselines) remain valid reference numbers -- they did NOT need regenerating, only
  the Scenario pickle loading needed the fix to even run under current code at all.
- New runner: output/data-analysis/grid2x2_v2.py (A/B/C/D, 72 fresh runs, no errors). Supermultiplicative interaction
  confirmed on the extended simulator (log-P99 scale, effect = ln(P99_without/P99_with), all-loads/18 cases): moves+dispatch
  alone (A->B) x2.4, moves+dispatch with re-layout (C->D) x8.3; re-layout alone (A->C) x3.7, re-layout with moves+dispatch
  (B->D) x12.8. Interaction (A-B)-(C-D) = -1.25 (CI -1.45 to -1.05, i.e. x0.3) -- reliably negative at both 50% and 70-85%
  load, confirming the combination is substantially more than additive, not an artifact of one load level.
- D (ours, re-layout + moves + criticality dispatch) vs B*: +73.2% pooled P99 (CI +67 to +79, all loads); +61.2% at 50% load,
  +79.2% at 70-85% load. D vs best-existing (min of B*/RL/RL_CAL per case): +60.4% all loads (CI +48 to +71); +26.6% at 50%
  load, +77.3% at 70-85% load. The all-loads figure (+60.4%) lands almost exactly on baseline-matrix.md's pre-existing +60.0%
  (24 Oct, move-rule-only controller, before criticality dispatch) -- a consistency check that the code refresh and the added
  mechanism did not regress the headline comparison.


## [2026-11-01] experiment | placement-objective additions (pre-registered, running)
- User request: our placement sees only request origins and direct edges; test what a more workflow-aware placement buys, one addition at a time and all together.
- Rules written BEFORE any run: knowledge/synthesis/workflow-aware-decision-rules.md ("Placement-objective additions"); novelty-register row P8. Variants V1 own state size, V2 two-hop chains, V3 join cohesion, V4 fork cohesion, V5 critical-path weighting, V6 waiting term (anchor), V7 all of V1-V5. Constants fixed in advance (gamma 0.5, floor 0.25). Noise floor from placebo runs (move period +-1 ms).
- Code (default off, V0 bit-identical): dfps/controllers.py (demand_points struct, _edge_phi, _add_structure, function_state_size, queue_aware_placement struct/size_aware), dfps/o3s.py place_kwargs (churn keys pstruct, size_aware). Runner: output/data-analysis/placement_extensions.py.
- Checks passed before launching: default-off demand and layout identical to the HEAD code on two real scenarios; on the chain archetype V3, V4, V5 give exactly the V0 layout; V0 re-run reproduces the stored results exactly (event hash and P99): grid2x2_v2 D F2 50% s3, dag_suite base chain s1 and diamond s1.
- Also this session: Heu/RL warm-start check (OnDemandSim X0 option, output/data-analysis/baselines_warmstart.py, results/d1_baselines_warmstart/): giving RL the NSGA-II start changes P99 by -1.3% on average (range -8.5% to +10.4%) and cold starts by -1.6% (range -11% to +13%), 18 dev cases; Heu not rerun (about 68 CPU-hours). Slide 2 keeps the cold-start numbers and carries a note.
- Launched 258 runs (T1 162 on the 18 dev cases incl. 36 placebos, T2 96 on the DAG suite), 10 workers; about 30 CPU-hours.

## [2026-11-02] experiment | placement-objective additions stopped at 162 of 258 runs
- Stopped by the user to focus on the request-move mechanism. No variant paid on T1 (8 of 18 cases with placebos) or structurally on T2 (grid, diamond, composite, heavy complete). Results and caveats: knowledge/synthesis/workflow-aware-decision-rules.md ("result, stopped early"); partial report results/placement_ext_report_partial.txt; novelty-register P8 updated.
- Not covered: Huawei cases, most of 85% load, chain V1/V2/V6/V7. Code stays in place, default off, V0 bit-identical (dfps/controllers.py, dfps/o3s.py).

## [2026-11-02] plan | request-move mechanism: variants of a different kind (pre-registered, awaiting user go-ahead)
- User asked to stop the placement experiment and focus on the request-move mechanism. Plan, history of every earlier move-score change (all null or worse), nearest work (web search 2 Nov, snippet level) and gates: knowledge/synthesis/workflow-aware-decision-rules.md ("Request-move mechanism"). Variants M1 tail-aware estimate, M2 transit-aware destination, M3 idle-initiated pull, M4 gain-ordered pass; Gate 0 cheap diagnostics before any variant run. No code written, no run started.
- [2026-11-02] gap diagnosis step 1 (move estimate error, existing Step A log): held-out R2 0.437 -> 0.535 with two coefficients (transfer x1.26, wait x0.55); more features add nothing; lateness grows with transfer time for idle destinations. Written in workflow-aware-decision-rules.md. New candidate M5 (re-weighted estimate). No simulation run.

## [2026-11-02] result | request-move gap diagnosis step 2 (timing rung, estimate-error replication)
- 18 development cases, 73 runs, 0 errors; logging runs identical to stored D runs 18 of 18. Timing rung: period 1 s P99 +0.8% (-0.4 to +2.0), 0.5 s +4.3% worse (+1.9 to +6.7), moves per request +70% / +131% -> M3 (idle-initiated pull) dead by the pre-registered rule. Estimate error: rmse -8.9% with two coefficients, but weights transfer 1.06-1.13 / wait 0.44-0.64 per cell; pre-registered condition (both, 4 of 6 cells) met in 1 -> M5 dropped; transit lateness criterion met in 3 of 6 -> M2 dropped. Post hoc: the wait weight is about 0.5 in all 6 cells. Full text and caveats in workflow-aware-decision-rules.md; report results/move_gap_report.txt.

## [2026-11-02] query | wait-weight test of the request-move rule
- Pre-registered then run: wait_w = 0.5 on the 18 development cases; P99 +2.0% worse (CI +1.0 to +3.0), 2/18 better; closed as null. Default wait_w = 1.0 bit-identical (checked).
- Code: Sol.aet(wait_w=), churn["wait_w"]; script output/data-analysis/wait_weight.py

## [2026-11-02] query | move-rule gap diagnosis step 3 (M1, M4 logging)
- 18 logging runs identical to stored D runs; M1 Gate 0 flip rate 10.8% (z 0.5) / 15.5% (z 1.0) -> proceeds to runs per pre-registration; M4 structure alive but current order already roughly gain-descending (corr -0.41).
- Code: churn["log_move_ctx"] (o3s.py), output/data-analysis/move_ctx_probe.py

## [2026-11-02] query | M1 tail-aware comparison run
- Pre-registered then run: z = 0.5 and 1.0 on 18 development cases: P99 +0.2% (CI -0.5 to +0.9) and +0.5% (-0.1 to +1.2); closed as null. Default tail_z = 0 bit-identical (checked).
- Code: churn["tail_z"] in dfps/o3s.py; variants T05, T10 in placement_extensions.EXTRA. Move-rule gap diagnosis: nothing reducible found on timing, estimate weights, destinations or tail-awareness; M4 untested.

## [2026-11-02] meta | AET terminology corrected
- AET is the paper's "actual execution time" (p. 8), not "estimated finish time"; labels fixed in the English talk deck and synthesis pages; differences between the paper's AET and ours listed in workflow-aware-decision-rules.md.

## [2026-11-02] meta | uniform-slot capacity assumption retired; container sizes from workflow and task profiles
- User challenge: DFPS Sec. 3.1 (p. 4) says each container needs "a fixed, specific amount of CPU and memory resources" and bounds a node by ecc_k containers; it never says all functions are one size. One slot per container was our reading, and real functions differ. Decision: capacity is a weighted knapsack with per-function weights taken from profiles.
- Wiki: new [[heterogeneous-container-sizes]] (audit table, derivation, open points); [[problem-scope]] section 2, assumptions and evidence base revised.
- Data: Alibaba plan_cpu/plan_mem re-extracted for the same 1,459,783 jobs in the same order (data/alibaba_dags_lt60s_profiles.json; experiments/extract_alibaba_profiles.py checks the match). SeBS-Flow memory per benchmark from config.json.
- Code (uniform path unchanged when all weights are 1): dfps/profiles.py (new); sim.py (hetero flag, apply_placement, invariants); sa.py; nsga2.py; controllers.py queue_aware_placement + guards on equal-size-only rules; o3s.py (_fit_counts, baseline_layout, random_placement guard); ondemand.py (weighted room-making for Heu/RL); workload.py (profile loader, meta workflow_jobs); experiments/run.py. Tests: tests/test_hetero.py (8).
- Derived weights on the 18 development scenarios: 0.27 to 2.33, CV 0.47-0.54; exact job recovery by replay, 0 ambiguous.
- Not done: no weighted scenario set, initial layouts or runs yet; all earlier results (deck slides 2, 34, decomposition) are under uniform capacity. Heu and RL stay size-blind by design.
- Regression check (2 Nov): grid2x2_v2 cell D, F1 rho 0.5 seed 1, re-run under the changed code: event hash identical to the stored run, P99 99.127 s in both. The equal-size path is unchanged.

## [2026-11-02] data | capacity model versions + CAP-W1 light test (pre-registered)
- Versions named: CAP-U (one slot per container; all results to date) and CAP-W1 (profile weights, load-preserving normalisation).
- Consistency fixes for weighted runs (sim pending additions, deferred conversions, live-capacity invariant, B* misfit redraw, lazy affinity layout); equal-size runs bit-identical (event hash).
- Light test pre-registered in heterogeneous-container-sizes.md; script output/data-analysis/capw1_light.py, results results/capW1_light/.

## [2026-11-02] data | CAP-W1 light test: ours vs B* after the sizing fix
- 18 of 18 cases: ours below B* in 18; geometric-mean P99 ratio 0.24 (CAP-U) -> 0.15 (CAP-W1); pre-registered verdict SURVIVES; gap grows (d = -0.48, CI [-0.64, -0.33]); the 85% narrowing was the proportional_counts sizing bug and is gone after the fix.
- Ours' P99 almost unchanged (x0.97); B* x1.57. Recorded in [[heterogeneous-container-sizes]]. Heu/RL CAP-W1 runs still in progress.

## [2026-11-03] diagnosis | why our Figs. 5-7 differ from the paper (B*, Heu, RL order; curve shapes) -- user request
- New page [[fig5-7-reproduction-gap]]: the paper's count curves are flat (Heu/RL cold starts ~50k at every rate, DFPS cold starts fall x0.18 over an 8x rate rise), ours scale with the rate because our runs have a fixed 300 s length. That fits a fixed request count per workload in the paper (inference; run length is not stated). The paper's utilisation text ("aggressive removal of idle instances", p. 11) fits busy / alive-container time, not busy / slot capacity. The calibrated pool averages 1.54 tasks per request, the full < 60 s pool 2.91.
- Probe pre-registered and started: output/data-analysis/fig5_pattern_probe.py (cal300 / calN / wide300 / wideN x Uniform, Pareto x scale 0.25, 1, 2 x SR, SG, B*, Heu, RL; seed 1; CAP-U). Smoke test: cal300 reproduces the stored fig567_cal runs (identical event hashes for RL, Heu, SR).
- dfps/heu.py: per-workflow quantities cached (weights, node delays, slot and storage demand). Results identical (event hash on 3 stored cells), Heu 2-3.5x faster.
- Probe result (60/60, seed 1), details on [[fig5-7-reproduction-gap]]: a fixed request count reproduces DFPS's falling cold starts (x2/x0.25 0.11-0.12 vs paper 0.18/0.34; ours with 300 s runs 0.93-0.95). Larger workflows plus fixed count reproduce the steady Pareto SR/SG curves (slope 1.9-2.1 vs 1.5) but break the Uniform low-rate fit (SR 69 vs 12 s). No variant fixes the order (Kendall tau 0.25-0.38): Heu and RL stay at or below B* everywhere. Remaining suspect: the paper's RL (and possibly Heu) release containers after use, about one cold start per task; not tested.

## [2026-11-03] data | dispatcher replacement line: mover diagnosis + traced join binding (CAP-W1)
- Why does the mover move tasks: WAIT holds (99-100% of moves wait-driven, 6/6), PULL not shown (0-1%); the mover is a queue balancer, 86-94% of moves leave the planned node, destination hosts a planned child in 5-7%.
- Traced join binding: early join move cost not reduced (0/6 cases down >= 25%; up in 4, down in 2); moves/req -1 to -6%; with the 18-case result (gm 1.002, no gain) the join-binding mechanism claim is not supported.
- Details in [[workflow-aware-decision-rules]] (sections "Why does the mover move tasks: result", "Traced join binding: result"). Scripts move_why_diag.py, joinbind_traced.py; results results/move_why/, results/joinbind_traced/.

## [2026-11-03] data | Fig. 5 probe 2: release after use for Heu and RL (CAP-U)
- keep_warm=0 for Heu and RL on the cal300 / calN / wideN scenarios, 36 of 36 runs, seed 1; pre-registered in [[fig5-7-reproduction-gap]] before the runs.
- RL utilisation (busy over alive containers) is explained: about 50%, flat, against the paper's 56-41%. Heu is flat too, but its level misses (52% against 20-35%).
- The order is not explained in substance: Heu and RL move just above DFPS at x0.25 (+4-10 s), against the paper's 5-20x; tau +0.07-0.10 at most; at high rates they stay faster than DFPS on Pareto.
- Remaining suspects: MOSEC cloud offloading and Heu's cost objective (AB-H3). Script fig5_pattern_probe.py (REL variants); results results/fig5_probe/*r_*.json.

## [2026-11-03] query | What the DFPS, Xu 2023 and MOSEC papers say about Heu and RL slowness
- DFPS pp. 10-11: per-request placement, idle or replaced instances, low reuse and more cold starts; RL spreads tasks over nodes; RL removes idle instances aggressively. Table 2: 80 edge nodes, no cloud; no Heu cost weights given.
- Xu 2023 Alg. 1 l. 9: a new instance per request. MOSEC p. 4: idle containers recycled after a no-load period; it has a cloud server, but the DFPS setup does not.
- Neither remaining suspect (cloud offload, Heu cost weights) is backed by the DFPS text. The mechanism the text names was tested in probe 2 and cannot reach 46-199 s at the lowest rate (cold start 2-10 s, 1.4-2.8 tasks per request).
- Reading: the paper's Heu and RL makespan magnitude is not reproducible from the published descriptions. Section "What the papers say about Heu and RL" in [[fig5-7-reproduction-gap]].

## [2026-11-03] data | Figs. 5-7 rerun with protocol v2 (user approved, CAP-U)
- fig567_reproduction.py --protocol v2: fixed request count (300 s / scale, warm-up 10%), Heu and RL release every container after its task, util_alive reported. Results in results/fig567_v2/, summary in output/data-analysis/results/fig567_reproduction_v2.json. The v1 results (results/fig567_cal) are untouched.
- Smoke test: seed 1, Uniform x0.25: Heu, RL and DFPS reproduce the probe's identical runs (same event hash).

## [2026-11-04] data | FIFO vs criticality-order mismatch in the move estimate; live-state replay (CAP-W1)
- Mismatch diagnostic: not material (moves with gain <= 0 in service order 1-16%, 0/6 cases >= 20%); the FIFO estimate only overstates the wait (service-order count never larger). Intervention (mover counts ahead in service order, 18 cases): gm P99 ratio 1.075 [1.055, 1.096], better in 1/18, moves/req +20-50%: worse.
- Live-state replay: exec=plan beats exec=live in 6/6 (gap -18.7 to -38.6 pts); off-plan agreement 14-37% vs 2-5% for the formula estimate; not supported as a basis for a live-state binder.
- In-transit variant pre-registered and running (live_replay2.py). Details in [[workflow-aware-decision-rules]]. Scripts prio_mismatch.py, live_replay.py; results results/prio_mismatch_diag/, prio_mismatch_arm/, live_replay/.

## [2026-11-04] data | live-state replay, in-transit variant (CAP-W1)
- Counting tasks bound or relocated but not yet queued does not raise agreement of the live choice with the executing node (-0.4 to -4.0 points, 0/6 cases >= +10); in-transit mass is 44-128% of the queued count. Not the reason the live estimate fails; see [[workflow-aware-decision-rules]]. Script live_replay2.py, results results/live_replay2/.
- Graph-Aware port audited against the paper for size handling (no size feature dropped except the residual margins inside delta, eta = 0); Graph-Aware on the 18 CAP-W1 cases (beta 4, then beta 1) and the calibration test (matcher and greedy EFT arms) started.

## [2026-11-04] data | Graph-Aware on CAP-W1 (beta 4); dispatcher calibration (matcher, greedy EFT)
- Graph-Aware beta 4, 18 CAP-W1 cases: gm P99 ratio vs matcher 0.985 [0.960, 1.015], better 15/18, NOT WORSE; moves/req lower in 18/18 (-2 to -21%); plan time 2-7 ms vs 10-90 ms. Beta 1 arm running.
- Calibration: matcher and greedy EFT equally calibrated (CAL 0/3); FST at planning has ~zero rank correlation with realised wait (Spearman -0.20 to +0.03), roots included. Graph-Aware calibration arm running.
- Pre-registered the last two spatial tests (snapshot stability, randomised move veto) with the user's stopping rule; move_cost sweep skipped (no contention model). Details in [[workflow-aware-decision-rules]].

## [2026-11-04] result | Figs. 5-7 rerun with protocol v2 (CAP-U, 5 seeds)
- 1320 of 1320 runs, 0 failed. Compared descriptively on [[fig5-7-reproduction-gap]]: Fig. 5 against the digitised values, Figs. 6-7 against the paper's text claims.
- Reproduced: DFPS cold starts fall with rate (x2/x0.25 0.12 vs 0.18; 5.6k vs 5.1k at x1 Uniform); Heu and RL cold-start curves are flat (level 0.3-0.5 of the paper's); RL utilisation over alive containers is about 50%, flat.
- Not reproduced: the order (tau 0.15 -> 0.24 U, 0.49 -> 0.52 P; Heu, RL at most 1.7x DFPS vs 4-22x); Heu's low utilisation (50% vs 20-35%); Heu vs RL distinction (identical within 0.1% in cold starts under release-after-use, paper 199 vs 46 s).
- Figs. 6-7: the claims about the static methods and DFPS utilisation hold; the claims that need Heu or RL to be slow do not (Pareto DFPS best only up to 60 nodes; Heu utilisation highest from 60 nodes).

## [2026-11-04] data | spatial line closed: snapshot stability, randomised move veto; Graph-Aware beta 1
- Graph-Aware beta 1 (18 CAP-W1 cases): gm 0.983 [0.965, 1.000], better 13/18, NOT WORSE.
- Snapshot stability: best node moves after binding (A 6/6: bind choice >= 1 s worse at +2 s for 34-65%), but exec does not follow the later snapshot (B 0/6, +2 to +3 pts) -> mixed. Event hashes matched (veto code inert).
- Move veto (10% of first moves, never moved afterwards): vetoed requests slower in 6/6 (+1.9 to +3.2 s remaining sojourn); effect rises with estimated gain (high third +3.7 to +6.9 s, low third ~0); no group where vetoing helps -> inconclusive by the pre-committed rule (low third not better in only 3/6). No mechanism built; spatial line closed per the stopping rule. Details in [[workflow-aware-decision-rules]].

## [2026-11-04] data | objective-aligned routers (CAP-W1, 18 cases per arm)
- transfer_only: P99 vs matcher 0.973 [0.957, 0.988], 15/18 better, NOT WORSE (not BETTER: CI upper > 0.97); moves/req +4% vs Graph-Aware -> cost not lower. Plan time 0.5-1.4 ms.
- mover_aet: P99 0.994 [0.978, 1.011], NOT WORSE; moves/req vs Graph-Aware 0.932 [0.868, 1.002] -> not lower by the rule; fewer moves at rho 0.5 (-5 to -31%), more at rho 0.85.
- Neither arm meets the pre-registered success rule; Graph-Aware stays the lowest-cost baseline. Router line closed again. Details in [[workflow-aware-decision-rules]].

## [2026-11-04] plan | transfer_only confirmation on fresh seeds 4-6 (CAP-W1)
- Pre-registered before any run in [[workflow-aware-decision-rules]]: matcher, greedy EFT, transfer_only on 18 fresh cases; CONFIRMED if P99 NOT WORSE vs matcher AND P99 CI upper <= 1.00 vs greedy EFT.

## [2026-11-04] result | transfer_only confirmation, fresh seeds 4-6 (CAP-W1, 18 cases x 3 arms)
- NOT CONFIRMED. P99 vs matcher 0.998 [0.974, 1.029] (C1 not met: upper > 1.02); vs greedy EFT 0.985 [0.969, 1.0000126] (C2 not met, by 1.3e-5). The seed 1-3 advantage (0.973, growing with load) did not replicate.
- Cost/plan time: moves/req -4% vs matcher, no difference vs greedy EFT; plan time 0.03x matcher. Matcher stays in FROZEN-2; routers reported as a sensitivity table. Router line closed. Details in [[workflow-aware-decision-rules]].

## [2026-11-04] decision | router = transfer_only (user decision, despite NOT CONFIRMED)
- Recorded as a design decision on planning cost and simplicity; P99 level with the matcher (not claimed better). Controller = FROZEN-2 + transfer_only dispatcher. See [[workflow-aware-decision-rules]].

## [2026-11-04] meta | mover speed-up (fast_rebal, opt-in), bit-identical on two cases
- Profile: mover = 89% of wall. Vectorised transfer terms, cached service estimate, tail position. 250 s runs identical field by field; 4.9x (heavy) and 1.8x (light) faster. Default off pending full-length checks. See [[workflow-aware-decision-rules]].

## [2026-11-04] result | fast_rebal full-length equivalence: 6 of 6 identical (900 s)
- Fast mover vs stored original runs on 6 cases (all loads, both families): every non-wall-clock field identical; wall time 1.5-5.8x lower. See [[workflow-aware-decision-rules]].

## [2026-11-04] meta | fast mover is the default; results tagged mover_impl (MV-2 / MV-1)
- `fast_rebal` default on; `mover_impl` written into every result (MV-2 vectorised, MV-1 original/untagged). Convention in CLAUDE.md; default and explicit-off paths both reproduce the original reference. See [[workflow-aware-decision-rules]].

## [2026-11-04] plan | mover pass order / early stop, counterfactual Gate 0 (user go-ahead, reopens mover line)
- V1 no early stop, V2 wait order, V3 gain order vs V0 current; logging only, 18 CAP-W1 cases; pass to online run if >= 5% moves differ AND >= 5% more estimated gain in >= 4/6 cells. See [[workflow-aware-decision-rules]].

## [2026-11-04] result | mover pass order / early stop Gate 0 (CAP-W1, 18 cases, logging only)
- Probe inert (18/18 identical), V0 = real pass 954/954. All variants dead by the rule: V1 no early stop 0/6 (gain +0.0-0.1%), V2 wait order 0/6 (5-44% moves differ, gain +0-0.9%), V3 gain order 3/6 (gain +4.7-6.8% with 5-11% fewer moves at rho >= 0.7). Storage changes <= 0.47% of decisions. See [[workflow-aware-decision-rules]].

## [2026-11-04] plan | V3 follow-up online (gain-ordered mover), last mover experiment
- Pre-registered (user's wording): 12 CAP-W1 cases at rho >= 0.7, seeds 1-3; success = P99 gm CI upper <= 1.02 AND moves/req gm CI upper <= 0.95 vs the current mover (transfer_only). Fail -> mover line closed permanently; pass -> cost improvement, move to writing. See [[workflow-aware-decision-rules]].

## [2026-11-04] result | V3 follow-up online: FAIL; mover line closed permanently
- 12 CAP-W1 cases at rho >= 0.7: P99 1.008 [0.985, 1.037] (not shown non-inferior: upper > 1.02); moves/req 0.922 [0.907, 0.938] (met, 12/12 lower). Directional cost signal, does not clear the online test. Current mover stays. See [[workflow-aware-decision-rules]].

## [2026-11-04] plan | V3 confirmation on fresh seeds 4-6 (12 runs)
- CONFIRMED if moves/req CI upper <= 0.95 AND median makespan CI upper < 1.00 (fresh 12) AND P99 CI upper <= 1.02 pooled over 24 cases. See [[workflow-aware-decision-rules]].

## [2026-11-04] result | V3 confirmation, seeds 4-6: NOT CONFIRMED; mover line closed
- Moves/req 0.922 [0.903, 0.940] (12/12), median 0.985 [0.979, 0.991] (12/12): both replicate. P99 pooled 24: 1.003 [0.984, 1.026] -> not within 2%. Current mover stays; gain order = discussion point. See [[workflow-aware-decision-rules]].

## [2026-11-04] decision | FROZEN-3 = FROZEN-2 + gain-ordered pass + transfer_only (user decision, despite NOT CONFIRMED)
- Adopted for consistent cost reduction (moves -8%, median -1.5-2%, 24/24); P99 not claimed. Results tagged `mover_pass`. See [[workflow-aware-decision-rules]].

## [2026-11-04] decision | baselines for the final table: Heu cite-and-contrast; RL / RL_CAL kept
- Heu: "no queue model and no dynamic adjustment; porting would require inventing components it does not specify" -> cited, not run ([[baseline-matrix]]).
- RL, RL_CAL kept with B* and the textbook stack. CAP-W1 coverage: B* and RL 18/18; RL_CAL and textbook stack CAP-U only; FROZEN-3 rho 0.7/0.85 only.

## [2026-11-05] synthesis | user | independent baselines CAP-W1
- Page created: [[independent-baselines-capw1]] (draft): audit of the Graph-Aware, FaaSPR and HEFT ports against the full texts, and the protocol. Nothing run.
- Finding: the repository named in the Graph-Aware paper's data-availability statement returns 404 on 5 Nov 2026.

## [2026-11-05] synthesis | user | FaaSPR path-sufficiency check
- Nine runs (3 development cases x 60/300/1500 paths), results in `results/capW1_suff/`. Rule fixed in advance: use 1,500 paths for the held-out run. See [[independent-baselines-capw1]], section 5.
- Memory cause of the laptop slowdowns found and fixed: capw1_light.prep_job held 3.4 GB of parsed Alibaba JSON per worker; the new prep parses once in the parent.

## [2026-11-05] result | user | held-out run, first pass: 224 of 240 finished; 16 FaaSPR runs crashed, port fixed, rerun
- Crash in `faaspr_placement_w`'s rescue step (heaviest function fitted on no node after one eviction); both FaaSPR arms, same 8 cases. Rescue extended to several evictions on one node; runs that finished are bit-identical. See [[independent-baselines-capw1]], section 6 (run log).

## [2026-11-05] result | user | held-out run, independent baselines under CAP-W1 (240 runs, seeds 7-10)
- P99 ratio to FROZEN-3 (geometric mean): textbook stack 1.24, RL 2.96, B* 3.15, FaaSPR 3.93 (storage-relaxed 4.77), Graph-Aware on S-P 6.07, HEFT-like on S-P 14.9, Graph-Aware on S-S 30.0, HEFT-like on S-S 49.2. FROZEN-3 lower in 24/24 cases against every independent system and the stack, 21/24 against B*, 23/24 against RL. Caveats and FaaSPR health counters: [[independent-baselines-capw1]], section 6.

## [2026-11-05] audit | user | Graph-Aware and FaaSPR ports re-checked against the papers
- Both papers re-read, each element compared with the code ([[independent-baselines-capw1]], section 7). FaaSPR follows its algorithms; three possible handicaps tested on development cases (cluster fill, rate window, `aggre` scale): none found. Graph-Aware: structure as in the paper; the lowest-index tie-break has no measurable effect on it.
- **Defect found in the HEFT-like port:** 85-88% of its decisions are exact ties resolved to the lowest node index; on one case P99 5,763 s -> 1,783 s with a neutral tie-break. The held-out HEFT rows (14.9, 49.2) are not valid as reported; re-run pending the user's decision.

## [2026-11-05] decision | user | tie-break v2 for Graph-Aware and HEFT-like; four arms re-run
- `break_ties`: exact ties go to the lowest queue estimate, then random (v1: lowest node index). New arms ga_p2, heft_p2, ga_s2, heft_s2 on the 24 held-out cases (96 runs); v1 results kept and reported beside them. v1 arms verified unchanged. See [[independent-baselines-capw1]], section 7.

## [2026-11-05] result | user | held-out run, tie-break v2 for Graph-Aware and HEFT-like (96 runs, no errors)
- P99 ratio to FROZEN-3 (geometric mean): Graph-Aware S-P 5.87 (v1 6.07), HEFT-like S-P 6.87 (v1 14.9), Graph-Aware S-S 28.6 (v1 30.0), HEFT-like S-S 27.1 (v1 49.2). Paired v2/v1: Graph-Aware 0.97 and 0.95, HEFT-like 0.46 and 0.55. FROZEN-3 lower in 24/24 against all four. v2 rows replace v1 rows in any quoted table; FaaSPR rows unchanged. See [[independent-baselines-capw1]], sections 6-7.

## [2026-11-06] plan | user | FROZEN-3 against FaaSPR under FaaSPR's own setting
- Protocol written before any run: [[faaspr-paper-setting]] (8 servers, 402 GB, 203.8 req/min, elastic 60 s scaler, three Fig. 7 shapes x rho 0.4/0.55/0.7 x seeds 7-10; arms faaspr, f3_fixed, f3_elastic; 108 runs).
- Code: `queue_aware_placement(fill_leftover=...)`, off only with `elastic` (the elastic flag did nothing for FROZEN-3 under weighted containers); default unchanged, stored FROZEN-3 case reproduced exactly. Script `output/data-analysis/faaspr_paper_setting.py`.

## [2026-11-06] result | user | FROZEN-3 against FaaSPR under FaaSPR's own setting (108 runs, no errors)
- P99 ratio FaaSPR / FROZEN-3: 2.32 (budget filled), 2.19 [1.98, 2.44] at equal memory (277 GB); mean makespan 1.80 and 1.58; FROZEN-3 lower in 36/36. FaaSPR's LP slack share 0.07 (its regime reproduced). See [[faaspr-paper-setting]], section 5.

## [2026-11-06] plan | user | on-demand re-comparison of FROZEN-3 against the baselines (held-out set)
- Protocol written before the run ([[independent-baselines-capw1]], section 8): arms frozen3_od, stack_od, ga_p2_od, heft_p2_od, faaspr_od (120 runs); RL, B* and S-S kept as they are and labelled. New code: `output/data-analysis/capw1_ondemand.py`, a flag-gated elastic qaware path in `baseline_layout` (`elastic_qaware`), nothing existing changed.

## [2026-11-06] result | user | on-demand re-comparison on the held-out set (120 runs, no errors)
- All scalable systems on-demand, P99 ratio to FROZEN-3 on-demand: stack 1.26, FaaSPR 3.57, Graph-Aware 5.92, HEFT-like 6.46; RL 2.59, B* 2.76 (not on-demand-comparable). FROZEN-3 lower in 21-24/24. FROZEN-3 on-demand costs 14% P99 against filled (30% at rho 0.5, 1% at rho 0.85) and saves 2-35% of the memory; the filled stack is roughly level with on-demand FROZEN-3 (1.09). See [[independent-baselines-capw1]], section 8.

## [2026-11-06] plan | user | faster capacity loop for on-demand FROZEN-3
- Step 1: re-layout every 30 s and 15 s on the 18 development cases (results/capW1_ondemand, arms frozen3_od_e30, frozen3_od_e15). See [[independent-baselines-capw1]], section 8.

## [2026-11-06] result | user | on-demand FROZEN-3 re-layout period, step 1 (36 runs, development cases)
- P99 over filled: 1.22 at 60 s, 1.15 at 30 s, 1.13 at 15 s; cold starts 1,567, 2,127, 2,470. Most of the loss recovered at rho 0.7 and 0.85, almost none at rho 0.5 (1.36, 1.35, 1.31). See [[independent-baselines-capw1]], section 8.

## [2026-11-06] decision | user | textbook stack removed from slide 2's charts
- User: it is a mix of our own parts and not a good baseline to show. Slide 2's bars, title, card, metric note and speaker note updated; other slides that mention the stack not yet changed. The stack stays in the wiki as an ablation-style comparison.

## [2026-11-06] result | user | on-demand FROZEN-3, utilisation target at a 30 s period (36 runs, development cases)
- P99 over filled: 1.15 (target 0.8), 1.03 (0.65), 1.00 (0.5); memory share 0.83, 0.91, 0.97. At rho 0.5: 1.35 / 1.10 / 1.00 for 64 / 78 / 95% of the memory. Lower target buys tail latency with memory. See [[independent-baselines-capw1]], section 8.

## [2026-11-06] plan | user | trigger-based add and shrink for on-demand FROZEN-3
- Design and arms written before the runs ([[independent-baselines-capw1]], section 8, step 2): `fast_scale`, parameters from `fast_step`, shrink margin 1.25 fixed in advance; 54 development runs.

## [2026-11-06] result | user | trigger-based add and shrink for on-demand FROZEN-3 (54 runs, development cases)
- P99 over filled: 1.22 (60 s) -> 1.07 with trigger; 1.15 (30 s) -> 1.05; target 0.65 at 30 s 1.03 -> 1.00. Cold starts 1,567 -> 2,124, 2,127 -> 2,761, 2,254 -> 2,442 (filled 2,091). Trigger beats the faster period at equal cold starts. See [[independent-baselines-capw1]], section 8.

## [2026-11-06] diagnosis | user | where the trigger's extra cold starts come from (12 runs)
- Cold starts = container adds. 56% of the trigger's adds were removed again by the slow re-layout within 120 s and 52% re-created what it had just removed: the two loops fight. The trigger's shrink almost never fires (137 removals). See [[independent-baselines-capw1]], section 8.

## [2026-11-06] plan | user | hold for the trigger's containers (fast_hold) in on-demand mode
- Written before the runs ([[independent-baselines-capw1]], section 8, step 3): arms frozen3_od_fs_h120 and _h60, 36 development runs; success and failure criteria stated in advance. Code: on-demand branch of the hold in `bottleneck_first_placement` (held containers are extra), hold recorded by `fast_scale`; fixed-budget path unchanged.

## [2026-11-06] result | user | hold for the trigger's containers (36 runs, development cases; 19 re-run after a fix)
- Hold 120 s: P99 1.05 (trigger-only 1.07), cold starts 1,825 (2,124; filled 2,091), memory 0.88. Undone trigger adds fell from 56% to 23%; re-creations of just-removed containers stayed at 50%: the slow loop's shrink is the remaining cause. See [[independent-baselines-capw1]], section 8.

## [2026-11-06] plan | user | gentler shrink (shrink_delay = 2) for the slow re-layout
- Written before the runs ([[independent-baselines-capw1]], section 8, step 4): arms frozen3_od_fs_h120_sd2 and frozen3_od_sd2, 36 development runs, success and failure criteria stated in advance. Code: `O3SimAdjuster._floors`, gated by churn `shrink_delay`.

## [2026-11-06] result | user | gentler shrink (shrink_delay = 2), 36 runs on development cases
- Trigger + hold 120 s + gentler shrink: P99 1.05 over filled, cold starts 1,607 (hold-only 1,825; no trigger 1,567; filled 2,091), memory 0.90 (0.77 / 0.96 / 0.98 by load). Extra cold starts over no trigger fell from 3,413 to 192. The memory saving is mostly at rho 0.5. See [[independent-baselines-capw1]], section 8.

## [2026-11-07] plan | user | 30 s re-layout at target 0.7; time and compute scalability
- Written before the runs ([[independent-baselines-capw1]], section 8, step 5): arm frozen3_od_e30_u70 on 18 development cases; decision times at 80-640+ servers; feasibility rule fixed in advance (p99 of each decision at most 10% of its period; routing 10 ms).

## [2026-11-07] result | user | on-demand FROZEN-3, 30 s re-layout at target 0.7 (18 runs, development cases)
- P99 over filled 1.06 [1.01, 1.11], cold starts 2,216, memory 0.89 (0.73 / 0.95 / 0.98 by load). Same P99 and memory as trigger + hold + shrink delay (1.05, 0.90), with 38% more cold starts. See [[independent-baselines-capw1]], section 8.

## [2026-11-07] result | user | controller cost: lazy re-layout scoring and MV-3
- Measured: re-layout about N^2.9, move pass N^1.8, limits failed by 320-640 servers. MV-3 (exact, event hashes equal 6/6) and lazy scoring (P99 0.988 [0.973, 1.001] on 18 development cases): re-layout N^1.6, largest call at 640 servers 107 s to 2.2 s, move pass p99 3.3 s to 1.16 s. Passes at 320 servers; at 640 only the move pass fails. See [[independent-baselines-capw1]], section 8.

## [2026-11-07] result | user | controller cost: exact speed-ups and second approximation on lazy scoring
- Exact speed-ups hash-equal 6/6. Demand-point thinning M = 32: P99 1.007 [0.992, 1.021] on 18 development cases (M = 16 fails, 1.029). Typical re-layout at 1,280 servers 1,206 to 73 ms; growth N^1.77 to N^0.70 (fixed functions), N^2.67 to N^1.32 (scaled). The move pass is the only decision still over its limit at 640 servers. See [[independent-baselines-capw1]], section 8.

## [2026-11-07] plan | user | the two-loop 2x2 under CAP-W1 with the current controller, FIFO queues
- Written before the runs ([[independent-baselines-capw1]], section 9): 72 runs on 18 development cases; cell D against stored FROZEN-3 gives the cost of removing the queue order.

## [2026-11-07] result | user | the two-loop 2x2 under CAP-W1, FIFO queues (72 runs, development cases)
- P99 3,899 / 1,527 / 1,431 / 118 s; moves x2.55 alone, x12.10 with re-layout; both x33, 4.74 times the product; interaction -1.56 [-1.79, -1.32]. Removing the queue order: P99 1.017 [0.995, 1.040]. Thinning M = 32 at scale: mean makespan +3.9% (320 servers), +6.6% (640). See [[independent-baselines-capw1]], section 9.

## [2026-11-07] plan | user | robustness checks of the two-loop 2x2
- Written before the runs ([[independent-baselines-capw1]], section 9): queue-aware router in the no-move cells, 3,600 s runs, held-out seeds, mechanism split; 156 runs, outcomes stated in advance.

## [2026-11-07] result | user | robustness checks of the two-loop 2x2 (156 runs)
- Held-out: 6,452 / 2,225 / 1,776 / 186 s, interaction -1.19 [-1.52, -0.88]. Queue-aware no-move cell still x8.92 above D: claim stands. 3,600 s: D stable (x0.97), A and B grow with run length, so x33 understates and is not stable. Queue order on held-out costs 5% (1.053 [1.024, 1.084]), more than the development reading. The pre-registered mechanism expectation failed as written; a post hoc reading against idle containers supports it, unconfirmed. See [[independent-baselines-capw1]], section 9.

## [2026-11-08] result | user | default controller = MV-3 mover with exact re-layout scoring (84 runs)
- MV-3 + exact scoring identical to the exact controller in 42/42 runs (event hash). Lazy scoring costs P99 x1.093 [1.034, 1.166] on the 24 held-out cases (x1.004 on development): scale-only switch, not default. New tag `place_impl` (PL-1/1f/2/3). Speed-up slides rewritten, original-vs-lazy table added. See [[independent-baselines-capw1]], section 9.

## [2026-11-08] result | user | re-layout timing separated by switch; makespan effect of lazy scoring at scale
- Exact scoring re-timed on current code (results/capW1_scale_cur/). Median re-layout, 80 / 160 / 320 / 640 servers: exact 17 / 96 / 762 / 11,230 ms, lazy 10 / 21 / 65 / 318 ms, lazy + M=32 10 / 15 / 22 / 36 ms. The exact speed-ups' own share is not separable. Lazy vs exact mean makespan at scale: x1.02 at 320 servers, x0.93 at 640 (seeds 0.80, 1.00, 1.00; seed 1 exact run is an outlier). Driver of the cost, from the code and a profile of one call: containers placed x free hosts x hosts x demand points per placement. See [[independent-baselines-capw1]].

## [2026-11-08] result | user | incremental re-layout scoring PL-4: same greedy and objective, N^3.1 to N^1.8
- New switch `incr_place` (tag PL-4), arm `frozen3i`, not default. 12-15x at 320 and 7-21x at 640 servers against exact scoring (seeds 1-3); first differing choices on recorded inputs were floating-point ties (8 of 8). The acceptance rule fixed in advance was not met as written (one tied choice moved one case's P99 by 52%); placebo reading: P99 PL-4 / exact 0.992 development, 0.984 held-out. Lazy evaluation is unsound for this objective: gains rise in 69-88% of grow steps. See [[independent-baselines-capw1]].

## [2026-11-08] meta | user | default re-layout scoring is now PL-4
- `frozen2.FROZEN3` = MV-3 + PL-4; `FROZEN3_PL1` is the former default. Earlier results not re-run. Speed-up slides updated. See [[independent-baselines-capw1]].

## [2026-11-09] result | user | FROZEN-4 adopted: shortfall-first re-layout fill (PL-5)
- `frozen2.FROZEN4` = FROZEN-3 + PL-5; `FROZEN4_P8` is the 8-pass option; `FROZEN3` unchanged. 246 re-runs, no errors (`results/frozen4_rerun_report.txt`). Held-out, filled: mean about -4%, cold starts -9%, P99 -4 to -11% by clock (median case 0.967-0.996). On-demand: mean about -3%. FaaSPR's setting: no change. Fragmentation oracle: under 2% left, re-layout tuning closed. Slides and figures not updated. See [[independent-baselines-capw1]], section 10.

## [2026-11-09] result | user | MV-4 compiled request-move pass, same decisions as MV-3
- Switch `fast_mv4`, tag MV-4, not default. Event hashes equal MV-3 in 126 of 126 full-length runs and 15 of 15 scale runs. Move-pass median 7-18x lower (1,280 servers: 601-1,007 ms to 57-81 ms); p99 inside the 0.4 s limit through 1,280 servers, 505-528 ms at 2,560. Early stopping prices about a third of the hosts at every size, so the order did not fall. See [[independent-baselines-capw1]], section 11.

## [2026-11-09] meta | user | MV-4 is the default mover of FROZEN-4, with a stop at the staying cost
- `frozen2.FROZEN4` now sets `fast_mv4`; `FROZEN4_MV3` keeps the MV-3 mover. Event hashes equal MV-3 in 126 of 126 full-length runs with the stop, so earlier FROZEN-4 results stand. Two-sided threshold search and delta re-evaluation tested, exact, not adopted: the order did not fall and the time gain is absent or small. See [[independent-baselines-capw1]], section 11.

## [2026-11-12] synthesis | user | Testbed pre-registration drafted
- Created [[testbed-preregistration]] (status draft, not frozen): Q1 sim-to-real on the G6 rule, Q2 cold-start counts, Q3 testbed health; six systems, per-application loads with the 300 tasks/s cap, held-out seeds 7-10, randomised blocks, run validity and exclusion rules, pooled Wilcoxon-Holm plus per-seed ratios, stopping rule. About 192 runs, 40 h. Seven decisions open for the freeze (section 11).
- Closes DEV-T3 and DEV-T7 once frozen. Declared what had been looked at: calibration and the Phase 4 pilot on development seeds 1 and 2.

## [2026-11-12] synthesis | user | Testbed pre-registration: decisions of the user applied
- [[testbed-preregistration]] updated: systems F4, B*, RL, Graph-Aware and FaaSPR (independent); SR, SG, Heu removed; 10 nodes; one load per application (highest the hub allows); 4 seeds (7-10). 100 runs, about 27 h.
- Still proposed, not answered: which applications are in the Q1 claim; the thresholds. Not frozen.

## [2026-11-12] result | user | dry run of the testbed protocol on development seeds 1-3 (30 items, FROZEN-4 and RL, five applications)
- 30 of 30 done after the guard's refusals were waited out; the four items skipped overnight (real outage and Wi-Fi impairment 04:00-09:00) were rerun and finished. A rerun started with the system Python (no numpy) wasted an hour; its crashes were read as guard refusals because the item logs still held the overnight text. Restarted with `~/venv-dfps/bin/python`; the log line records it. Not yet fixed in code: the queue should read only the current attempt's output and check its interpreter.
- FROZEN-4 live against its simulator: P99 ratio 1.00-1.10 in all cells, cold starts equal; MV-4 recorded in every row. RL: P99 ratio 0.95-1.46, cold starts differ up to 30% in both directions (ML and MapReduce worst).
- FROZEN-4 / RL P99 (live, mean of 3 seeds): Trip Booking 0.54, Video 0.44, ML 0.80, ExCamera 1.50, MapReduce 2.08.

## [2026-11-12] diagnosis | user | where FROZEN-4's queueing comes from (simulator, development seeds 1-3)
- `testbed/diag/` (uncommitted): critical-path breakdown, stranded capacity, node view, dispatcher and mover-period probes, late-binding oracle. Execution is identical for both systems; the difference is queueing (FROZEN-4) against cold-start wait (RL); transfers under 1%.
- Cause 1: queue-blind arrival placement (`transfer_only`). Oracle late binding: MapReduce -40% P99, ML -31%, ExCamera -6%, Video -4%, Trip Booking 0%; paper cases -3.4% [0.948, 0.982]. Cause 2 (ExCamera): function 0's containers all busy in bursts while other functions' containers idle; not addressed.
- Earlier statements corrected: the oracle is causal (live state the hub holds), not an upper bound; an average of idle containers against queue length mixed samples with and without queues.

## [2026-11-12] plan | user | FROZEN-5, queue-aware binding at ready time, pre-registered
- User: "Yes, pre-register". Router line reopened for this one test. Rule, runs (SeBS seeds 4-6, 18 CAP-W1 development cases, two live checks on seed 1), readings C1-C4 and the confirmed / not-confirmed outcomes written before any run of the implemented rule: [[workflow-aware-decision-rules]], section "FROZEN-5: queue-aware binding at ready time". Nothing implemented yet; FROZEN-4 unchanged.

## [2026-11-12] code | user | FROZEN-5 late_bind switch implemented
- `Sim(late_bind=False)`, arm `frozen5`, tests in `tests/test_frozen_live.py`. Off: stored paper hash reproduced, 180 tests pass. On: same P99 as the diagnostic oracle on the five SeBS development cells and the 18 CAP-W1 development cases (0.966 [0.948, 0.982], 15 of 18); decision time p99 under 0.4 ms. Confirmation on seeds 4-6 and the live checks not run yet. See [[workflow-aware-decision-rules]], "FROZEN-5: implementation check".

## [2026-11-12] result | user | FROZEN-5 confirmation on SeBS seeds 4-6 (simulator): CONFIRMED, live checks pending
- C1: P99 ratio to FROZEN-4 0.664 [0.541, 0.806] over 12 Q1 pairs, better in 12 of 12; C2: every application at or below 1.00 (ML 0.53, MapReduce 0.44, Video 0.95, ExCamera 0.88, Trip Booking 1.00), cold starts unchanged; C4 simulator part: decision p99 0.77 ms. C3 met earlier on development cases. FROZEN-5 ahead of RL on ML, MapReduce, Video, Trip Booking; RL still ahead on ExCamera (1.03-1.38). Details in [[workflow-aware-decision-rules]]. User decides whether F5 replaces F4 in the testbed pre-registration.

## [2026-11-12] result | user | FROZEN-5 live checks, MapReduce and ML, development seed 1
- Both complete every request; live P99 ratio to the simulator twin 1.03 and 1.02; cold starts equal; late events 0. Hub CPU 22% and 19% against 18% and 16% for FROZEN-4 in the dry run: the registered "no more hub CPU" is not met as worded (3-4 points, the rule's own cost). Details in [[workflow-aware-decision-rules]]. The user decides whether F5 replaces F4.

## [2026-11-12] decision | user | FROZEN-5 adopted as the paper's controller (system F5 in the testbed)
- User: "Yes, adopt F5". F5 replaces F4 in the testbed pre-registration; FROZEN-4 is not run as a reference arm (100 runs stay); FROZEN-4 results before today stay valid. CLAUDE.md "Controller versions" updated. Open: the live hub-CPU criterion is not met as worded (recorded), and RL is still ahead on ExCamera. Testbed pre-registration remains a draft; not frozen.

## [2026-11-12] data | user | B* live port; two agent limits; testbed moved to 5 GHz
- B* built (`testbed/bstar_live.py`), live on MapReduce (P99 ratio 0.95) and ML (1.13, 864 late events, annealer 452 ms). Agent open-files limit and listen backlog raised after connection resets under many simultaneous transfers. All four laptops moved to a 5 GHz network by the user (270 Mbit/s); guard passes; calibration still 2.4 GHz, to be redone before confirmatory runs and entered as a deviation. See `testbed/DESIGN.md`.

## [2026-11-12] data | user | short recalibration on 5 GHz; three load levels restored in the draft pre-registration
- Idle baseline 0.6-0.8% impaired seconds (2.4 GHz: 7-8%); Trip Booking check at 5/20/50 requests/s: sustainable 350 tasks/s unchanged, P99 ratio 1.02-1.03, overhead per task 5.6-10.5 ms (2.4 GHz 4.5-9.8), tail of the overhead longer. Hub agent and monitor now run as systemd user units after they died with the Claude session. See `testbed/DESIGN.md`.
- User: "I would like the 3 load levels back": section 4 and 5 of [[testbed-preregistration]] changed to levels 0.3 / 0.5 / 0.7 capped at `rho_cap` (ML 3, MapReduce 2, Video 3, ExCamera 3, Trip Booking 1 level): 240 runs, about 73 hours against 100 runs and 27 hours. ExCamera is 55% of the time: options listed for the user (3 levels with 3 seeds; levels 0.5 and 0.7 only; shorter window). Q1's analysis per level and the pooling rule (section 7) still to be updated. Not frozen.

## [2026-11-12] decision | user | two load levels (0.5, 0.7) and a shorter ExCamera window
- User: "let's have 2 load levels ... 0.5 and 0.7 are ok ... shortening ExCamera would be a good idea". [[testbed-preregistration]]: levels 0.5 and 0.7, capped at `rho_cap` and run once at the cap where capped levels are within 0.1 (ML 0.56, MapReduce 0.45, Trip Booking 0.05 one level; Video and ExCamera two); ExCamera window 20 min instead of 30. 140 runs, about 39 hours (three levels were 240 runs, 73 hours). Simulator check on development seeds: halving the ExCamera window changes F5's P99 by 9-16% (RL 1-3%), so the shorter window makes F5's ExCamera P99 noisier. Section 7 (Q1 per level, pooling) still to be updated; not frozen.

## [2026-11-12] decision | user | two seeds, shorter windows; initial runs on development seeds 1 and 2
- User: agreed to the three window cuts (short apps 3 min, Video 5 min, ExCamera 15 min) and "2 seeds are enough for this experiment". [[testbed-preregistration]] draft: 70 runs, about 15 hours, seeds 7 and 8 (9 and 10 in reserve); consequences of 2 seeds written into section 5. Not frozen.
- Initial runs for the user's professor (not pre-registered, development seeds, no inferential claim): F5 and B* on the dry run's cells (ML, MapReduce, Video, ExCamera), seeds 1 and 2, the dry run's windows, 16 runs, about 5 hours, started 23:42 as a systemd unit (`testbed-queue`); the dry run's FROZEN-4 and RL results are the other two systems. The queue runner now reads only the current attempt's output and refuses to start under a Python without numpy and numba.

## [2026-11-13] decision | user | Graph-Aware and FaaSPR join the initial runs; a third development seed
- User: add FaaSPR and Graph-Aware to the baselines of the live experiment, add another seed, and do it before the B* audit. Built `testbed/independent_live.py` (arms `ga` = Graph-Aware on S-P, v2 tie-break, `faaspr` = FaaSPR with 1,500 sampled paths; both exactly the held-out CAP-W1 arms `ga_p2` and `faaspr` of `capw1_independent.py`, no mover, FIFO), wired into `controller_check.py` (`--arm ga|faaspr`, FaaSPR health counters in the result), tests in `tests/test_independent_live.py`.
- Queue plan `initial-extension` (32 items: Graph-Aware and FaaSPR seeds 1-3, F5 and B* seed 3, on ML, MapReduce, Video, ExCamera; about 10 hours) runs after the current queue and the moves breakdown, gated by the new tests; the B* audit moved behind it. Initial runs on development seeds, not pre-registered, no inferential claim. Draft pre-registration unchanged (it already lists Graph-Aware and FaaSPR; the live ports are now built, untested on the testbed until the gate runs).

## [2026-11-13] decision | user | steady Poisson stopped; Azure 2019 trace arrivals, five systems, two seeds
- User (03:00): "immediately stop the current live runs and replace the arrival ... the steady Poisson ruined the experiment and that is why F4 and F5 have a dramatic difference with others ... use extended trace driven arrivals using Azure 2019 trace only ... just use 2 seeds ... F5, B*, RL, FaaSPR and graph-aware." Queue `initial-f5-bstar` stopped after 13 of 16 items (the ExCamera s1 F5 run was killed at about 6 minutes) and the chained units (moves breakdown, extension queue, B* audit) were stopped; all steady-Poisson results stay on disk, superseded for the arrival process. The earlier entry about the `initial-extension` plan is superseded by this one.
- Built: `sebs_scenario.build(arrivals="azure")` with the segment rule written into [[testbed-preregistration]] (section 4 addendum), `--arrivals azure` in `controller_check.py`, plan `azure-initial` in `queue_runs.py` (40 runs: ML, MapReduce, Video, ExCamera x seeds 1, 2 x F5, B*, RL, FaaSPR, Graph-Aware; seed-major order; mean rho 0.5, window 15 minutes, drain maximum 600 s). Tests: scenario (17 passed), independent systems (7 passed, loopback live included). Trial live run of FaaSPR on ML: solve 0.58 s, 3 solves, health counters recorded; its backlog is large (simulator P50 124 s over a 180 s trial), so completion share is reported with every result.
- Started 03:05 as systemd unit `testbed-queue`, commit 85fa202 plus uncommitted files. The B* audit (steady-Poisson cells) is not scheduled; it has to be redone on the new arrivals.

## [2026-11-13] decision | user | testbed reruns on a weighted capacity model (CAP-W2); resources measured at the agents
- The 39 `azure-initial-20261113` runs used CAP-U by default (my error; user: "your mistake caused to loose and waste many hours"). Kept locally, labelled CAP-U, not used. Queue stopped.
- User chose measured memory weights (CPU is one value per application under the AWS rule, so dominant share would be CAP-U in effect for ML, MapReduce, Video). Built: `weights="memory"` = CAP-W2 with load-preserving scaling and weights recorded in meta; guard in `controller_check.py` against CAP-U; `queue_runs.py` passes `--weights memory`.
- User (mid-turn): also measure provisioned container-seconds, warm idle slot-seconds and MB relocated for every system through the runtime. Built: agent version 2 integrates container and capacity seconds per state (cold, idle, busy) and counts relocated MB; the hub reads them at the window edges (`result.live.resources`). Tests pass. Not yet live: agents on the other laptops need the commit, `fleet sync` and an agent restart.

## [2026-11-13] fix | user | RL free-slot feature; reroute rule RR-2 for FaaSPR and Graph-Aware; simulator sweep on CAP-W2
- Simulator sweep of the 40 testbed cells on CAP-W2 (`testbed/sim_sweep.py`, `~/testbed-results/sim-sweep-capw2/`). It exposed that the random initial layout ignored container sizes (fixed) and that RL collapsed on any weighted scenario.
- RL: count-based "free slot" feature (dfps/rl.py) fixed to ask for room in weight units (identical under CAP-U); ablation in `testbed/diag/rl_capw2.py`. Rerun in `~/testbed-results/sim-sweep-capw2-v2/` (RL now P99 3.7-74 s, was 765-4,207 s).
- RR-2: FaaSPR and Graph-Aware reroute a stale-plan task with their own per-task rule instead of DFPS's AET rule (`reroute_rule` tag).
- Makespan now starts at the scheduled arrival time in live runs (`Sim.arrival_t`).

## [2026-11-13] decision | user | FaaSPR out of the live runs; CAP-W2 weights rounded; resources in the simulator sweep
- Live plan `azure-capw2` (F5, B*, RL, Graph-Aware; 4 apps x 2 seeds = 32 runs) and `smoke-capw2` (one 300 s ML cell per system). FaaSPR remains in `testbed/sim_sweep.py` runs.
- FaaSPR Video explosion traced to CAP-W2 weights of 1.0002 (a container fewer per node); weights now rounded to 0.01. Simulator sweep v4 (`~/testbed-results/sim-sweep-capw2-v4/`, 40 runs) is the current simulator overview.
- Simulator resource tracking (`track_res`): container-seconds, warm idle, busy, cold, relocated MB and total state MB, same definitions as the agents' live measure.

## [2026-11-14] decision | user | live systems F5, B*, RL, Heu; Heu ported to capacity units
- Graph-Aware and FaaSPR out of the live plan (not independent of our re-layout engine); Heu back in. Plan `azure-capw2` = 32 runs; `smoke-heu` = one 300 s ML cell.
- Heu prune ported to weight units (`dfps/heu.py`), arm `heu` in `controller_check.py` (`baselines_live.build_heu`). Next: Heu simulator runs on CAP-W2 rounded, then the Heu smoke test, then the live plan.

## [2026-11-16] plan | user | F5 + trigger-based grow and shrink between re-layouts (pre-registered)
- Written before any run of the new arms ([[workflow-aware-decision-rules]], section "F5 + trigger-based grow and shrink between re-layouts"): arms `frozen5_ts` (trigger + hold 120 s + shrink delay 2, the 6 Nov parameters) and `frozen5_t` (trigger only), 42 simulator cells per arm on development seeds 1-3, readings T1-T5 fixed in advance; the trigger's window rates are optimised under an identical-decisions check.

## [2026-11-16] plan | user | amendment 1: event-driven re-layout instead of a second loop
- Before any grid run ([[workflow-aware-decision-rules]], amendment 1): arms `frozen5_e0` (first re-layout at 10 s) and `frozen5_ev` (re-layout when the sizing rule wants more containers than a function has, at least 15 s apart, at least every 60 s; slow shrink over 60 s), `frozen5_ts` kept as reference, `frozen5_t` dropped; readings E1-E5. Smoke observations that led to it are stated in the amendment.

## [2026-11-16] decision | user | FROZEN-6 = F5 with the first re-layout at 10 s
- Grid result ([[workflow-aware-decision-rules]]): early start P99 0.621 [0.503, 0.739] over 30 high-load cells, live cell 0.815, average makespan 0.71, fewer cold starts; event-driven re-layout the same; both miss E5 on its per-cell wording only. User adopts the early start as FROZEN-6 (arm `frozen6`); confirmation on seeds 4-6 and live checks still to do.

## [2026-11-16] correction | F6 cold starts
- F6's lower in-window cold starts are the same container changes moved into the warm-up; totals over the run equal F5's ([[workflow-aware-decision-rules]]).

## [2026-11-16] plan | user | cost test: memory sweep, elastic F6, baselines with keep-alive (pre-registered)
- Written before any run ([[workflow-aware-decision-rules]], section "Cost test"): 180 simulator runs, readings C1-C4; stored runs show every system provisioning 87-100% of the cluster (no keep-alive for the baselines).

## [2026-11-16] decision | user | cost test shelved
- The pre-registered cost test (memory sweep, elastic F6, baselines with keep-alive) was stopped after the first cells by the user; no reading applied. See [[workflow-aware-decision-rules]].

## [2026-11-16] plan | user | ClusterLess-style baseline pre-registered
- Read ClusterLess (arXiv 2605.04310), the MPC cold-start paper (2508.07640) and CLASP (2608.29103); only ClusterLess is usable as a single-cluster reduction. Pre-registration written before any code or run: [[clusterless-baseline]] (deviations D1-D7, algorithm, checks, 84 simulator runs on seeds 1-3, readings R1-R4).

## [2026-11-16] ingest | user | CLU baseline implemented and checked
- `dfps/clusterless.py` plus builder, arms (`clu`, `clu_s`, `clu_k10`, `clu_k30`), 9 tests and `testbed/diag/clu_check.py`; equation, escalation, invariant, decision-time and estimate checks passed on short development runs ([[clusterless-baseline]]). No comparison run started; Stage 1 (84 runs) waits for the user.

## [2026-11-16] run | user | CLU Stage 1 started
- User go-ahead 16 Nov. 84 simulator runs, seeds 1-3, in `~/testbed-results/sim-clu/` (live cell with kappa 1.0/1.5/3.0 and CLU-S; load 0.5 uncapped, 0.7, 0.9 for CLU at kappa 1.5); four systemd user units `sim-clu-live`, `sim-clu-unc`, `sim-clu-r07`, `sim-clu-r09` (11 workers). Registered in [[clusterless-baseline]]; no reading applied yet.

## [2026-11-16] run | user | CLU Stage 1 spread over the hub and the three laptops
- User: divide the runs across machines. The four hub units were stopped (5 cells finished, in-progress cells restarted); one dispatcher unit `sim-clu-dispatch` now feeds 79 cells, heaviest first, to 10 hub slots and 11 laptop slots (edge-2: 3, edge-3: 3, edge-4: 5); results copied back to `~/testbed-results/sim-clu/`, log `dispatch.log`. The five CLU files were copied to the laptops and every other dfps/testbed file there equals the hub's (md5). Same code, same results on any machine (simulator is deterministic).

## [2026-11-17] run | user | CLU Stage 1 finished and analysed
- 84 of 84 cells done (0 failures, no cell stopped). Readings R1-R4 computed by `output/data-analysis/clu_readings.py` and written into [[clusterless-baseline]]: CLU lower than Heu in 29 of 48 cells, than B* in 35 of 48, than RL in 25 of 48, than F6 in 6 of 48; CLU / F6 P99 = 1.10 [0.84, 1.40] on the live cell and 2.3-2.6 at loads 0.5 uncapped, 0.7, 0.9; re-planning beats arrival-only planning (0.61 [0.51, 0.73]); kappa stays 1.5 (1.0 and 3.0 reported, not selected). Development seeds only; figures not changed; Stage 2 not started.

## [2026-11-17] knowledge | user | CLU added to the sensitivity figures
- `make_sim_figures.py`: CLU as a fifth series in sim1 (load), sim5 (costs) and the sim6 overview (node-count and cold-start rows 'not run'); sim2, sim3, sim4 unchanged. Cover page of the professor PDF updated (15 pages). Not committed.

## [2026-11-17] plan | user | CLU Stage 2 registered
- 69 simulator runs of CLU (kappa 1.5, seeds 1-3) in the node-count (20, 40 nodes: 24 runs), cold-start-duration (2, 5, 10 s: 36 runs) and 1000Genome (loads 0.5, 0.7, 0.9: 9 runs) studies, same settings as the stored cells of F6, Heu, B*, RL; readings R5-R7; code frozen at commit 9f97288; 2 h stop rule per cell. Held-out seeds 7-10 and seeds 4-6 not used (own registration later). Registered in [[clusterless-baseline]] before any run; not started.

## [2026-11-17] run | user | CLU Stage 2 started
- User go-ahead 17 Nov. 69 simulator runs (node count 24, cold-start duration 36, 1000Genome 9; seeds 1-3, kappa 1.5) in `~/testbed-results/sim-clu-s2/`, dispatcher unit `sim-clu2-dispatch` over the hub and edge-2/3/4 (21 slots); code md5-identical on all machines; registered in [[clusterless-baseline]]; no reading applied yet.

## [2026-11-17] run | user | CLU Stage 2 stopped
- User stopped Stage 2 at 01:25 with 61 of 69 cells finished and 8 still running (40-node and heavy 20-node ML and MapReduce); dispatcher and processes killed on all four machines; no failures; no reading applied; see [[clusterless-baseline]].

## [2026-11-17] run | user | CLU Stage 2: remaining 8 cells restarted
- The 8 cells stopped at 01:25 (40-node ML and MapReduce, 20-node MapReduce seeds 2-3) restarted at 01:31, one process per cell, spread over the hub (4), edge-4 (2), edge-2 (1), edge-3 (1); unit `sim-clu2b-dispatch`; see [[clusterless-baseline]].

## [2026-11-17] run | user | CLU Stage 2 finished and analysed (R5-R7)
- 69 of 69 cells done 02:13 (0 failures, no cell stopped; the 8 restarted cells took 28-42 min). Readings R5-R7 by `output/data-analysis/clu_readings_s2.py`, written into [[clusterless-baseline]] ("Stage 2 results"). P99 ratio CLU / F6: node count 2.36 / 2.45 / 2.67 at 10 / 20 / 40 nodes, cold start 3.40 / 8.32 / 20.31 at 2 / 5 / 10 s, 1000Genome 1.36 [1.10, 1.67]; F6 lowest in 29 of 36 node-count cells and 32 of 36 cold-start cells; CLU lowest in 3 (node count, 1 per size) and 4 (cold start: 3 ML cells at 2 s, 1 at 5 s); 1000Genome B* 6, F6 3, CLU 0. Against B* CLU is lower at 20 and 40 nodes (0.59, 0.43), against Heu and RL intervals contain 1 except 1000Genome vs Heu (0.60). CLU's plan time does not grow with the node count (median 0.8-1.0 ms). CLU does not choose cold scaling less often when it costs more; MapReduce misses every deadline at 5 and 10 s (P99 578 and 1,634 s).

## [2026-11-17] plan | user | Learned placement engine (HSP) designed; headroom diagnosis D0 registered
- Supervisor's advice after the F6 results: bring the method closer to the thesis title (hierarchical graph transformer + set transformer). User decision: placement first, then sizing (B). Design written in [[learned-placement-engine]]: the engine replaces only F6's placement step (sizing, change limit, dispatcher, mover, late binding stay), stages mapped to the proposal (graph + container sets, hierarchical heterogeneous graph transformer, set transformer, fusion, pointer head), imitation of F6 then RL fine-tuning with `clone_score`, training seeds disjoint from 1-10. D0 (48 simulator runs, seeds 1-3, live cell and load 0.7): look-ahead search over placements (`orc_place`) and over counts (`orc_size`) against `frozen6`, with a decision rule fixed in advance. Nothing implemented or run.

## [2026-11-18] experiment | D0 decision and F6 recorder pilot
- [[learned-placement-engine]] records the D0 placement decision and the verified training-only recorder pilot.

## [2026-11-18] experiment | Offline placement imitation pilot
- [[learned-placement-engine]] records the frozen pilot budget, host-selection accuracy, feasible-layout checks, and unchanged-layout breakdown.

## [2026-11-18] experiment | Expanded latency-guided placement pilot
- [[learned-placement-engine]] records 12 trajectories, the forecast-rollout training design, and the validation result against F6.

## [2026-11-18] experiment | Structured placement search pilot
- [[learned-placement-engine]] records the paired comparison with small swaps and the decision to defer retraining.

## [2026-11-18] experiment | Forecast versus true arrivals on D0 cells
- [[learned-placement-engine]] records the matched candidate scores and four full-simulator replays for ML and MapReduce.

## [2026-11-18] experiment | Four-workflow closed-loop placement pilot
- [[learned-placement-engine]] records the forecast-label training split and the eight exact F6 matches in closed-loop evaluation.

## [2026-11-18] experiment | Adaptive past-only placement search
- [[learned-placement-engine]] records all eight fresh-to-search validation runs and the paired changes in latency and decision time.

## [2026-11-18] experiment | Adaptive-search pairwise ranker
- [[learned-placement-engine]] records the verified teacher trajectories and eight separate-seed validation pairs.

## [2026-11-18] experiment | Frozen ranker candidate audit
- [[learned-placement-engine]] records four verified replays and 57 missed forecast-cost opportunities.

## [2026-11-18] experiment | Mixed-state ranking pilot
- [[learned-placement-engine]] records the new fallback-state labels, failed validation gate and imbalance between positive and negative candidate pairs.

## [2026-11-18] experiment | Class-balanced F6-relative ranking
- [[learned-placement-engine]] records equal training weights and the recall and false-positive results.

## [2026-11-18] experiment | Within-list best/worst ranking
- [[learned-placement-engine]] records the extreme-pair training results and unchanged F6 selections.

## [2026-11-18] experiment | Exact forecast scoring speed-up
- [[learned-placement-engine]] records paired score equivalence and the end-to-end hybrid replay.

## [2026-11-18] experiment | Exact late-binding optimization
- [[learned-placement-engine]] records 20 identical candidate scores, two matching full replays and the paired forecast timing.

## [2026-11-18] experiment | Forecast arrival-planning profile
- [[learned-placement-engine]] records the caller-level planning breakdown and exact score agreement across four forecast banks.

## [2026-11-18] experiment | Fixed forecast transfer costs
- [[learned-placement-engine]] records bank-local transfer reuse, paired timing and exact agreement for two full forecast searches.

## [2026-11-18] experiment | Per-task storage feasibility
- [[learned-placement-engine]] records paired scoring time and exact score, winner and full-search replay agreement.

## [2026-11-18] experiment | Two-second forecast decision budget
- [[learned-placement-engine]] records four closed-loop runs, the failed P99 retention gate and observed deadline overshoot.

## [2026-11-18] experiment | Shorter forecast horizons
- [[learned-placement-engine]] records exact candidate-list replay and the 10 s horizon passing the two-second MapReduce proxy gate.

## [2026-11-18] experiment | Ten-second budgeted forecasting in the full simulator
- [[learned-placement-engine]] records all four paired cases, retained latency gains and measured timing overruns.

## [2026-11-18] experiment | Frozen ten-second policy on fresh seeds
- [[learned-placement-engine]] records the frozen configuration, six paired validations, the passed P99 gate and decision-time overruns.

## [2026-11-18] experiment | Frozen ten-second policy at higher simulator loads
- [[learned-placement-engine]] records 12 paired high-load runs, the missed P99 threshold at both loads, and the decline in forecast comparison coverage.

## [2026-11-18] experiment | Unbounded scoring of high-load candidate lists
- [[learned-placement-engine]] records 12 exact replays, material gains missed under budget and full-list scoring latency.

## [2026-11-18] experiment | Five-second budget on high-load MapReduce
- [[learned-placement-engine]] records three matched full-simulator runs. Greater candidate coverage improved P50 in aggregate, and the five-second arm missed the P99 gate.

## [2026-11-18] experiment | Trace diagnosis of MapReduce seed 212
- [[learned-placement-engine]] records three exact replays and identifies split and shuffle queueing in the burst cohort as the source of the longer-budget tail regression.

## [2026-11-18] experiment | Queue- and concentration-aware forecast distillation
- [[learned-placement-engine]] records six exact data replays, a failed frozen-selector gate and the separate ordering and F6 acceptance audit.

## [2026-11-18] experiment | Split and shuffle queue-delay labels
- [[learned-placement-engine]] records four completed fits on the five MapReduce trajectories and the held-out comparison against the feature-only selector.

## [2026-11-18] experiment | Frozen transformer shortlist audit
- [[learned-placement-engine]] records top-two recovery, the feature-only comparison and the F6 fallback audit.

## [2026-11-18] experiment | Mixed feature and transformer shortlist
- [[learned-placement-engine]] records the equal-size comparison on 32 MapReduce lists and the missed improvement criterion.

## [2026-11-18] experiment | Transformer for the second shortlist slot
- [[learned-placement-engine]] records the frozen second-slot training, fresh-list comparison and narrow pooled advantage.

## [2026-11-18] experiment | Equal-time verification of frozen second-slot shortlists
- [[learned-placement-engine]] records exact replays, completion coverage and a narrow reversal of the offline transformer advantage.

## [2026-11-18] experiment | Seed-219 second-slot ranking miss
- [[learned-placement-engine]] records the skipped repack, split and shuffle waits, sparse training coverage and sensitivity to the flagged decision.

## [2026-11-18] experiment | Stage-trade-off training for the second-slot transformer
- [[learned-placement-engine]] records 64 additional training lists, fresh validation recovery and the failed advancement gate.

## [2026-11-18] experiment | Joint split and shuffle placement candidate
- [[learned-placement-engine]] records 32 fresh candidate lists, separate stage waits and the missed dual-relief coverage threshold.

## [2026-11-18] experiment | Shuffle-routing audit for joint placement
- [[learned-placement-engine]] records 64 exact forecast replays, shifts in initial shuffle destinations and mismatches between proxy and observed concentration.

## [2026-11-19] experiment | Routing-aware joint placement candidate
- [[learned-placement-engine]] records 32 fresh forecasts, improved split waits, mixed shuffle waits and the missed dual-relief coverage gate.

## [2026-11-19] experiment | Separate shuffle-wait acceptance check
- [[learned-placement-engine]] records the split gain retained under two shuffle references on the existing routing-aware forecast lists.

## [2026-11-19] experiment | Central graph-and-set shortlist comparison
- [[learned-placement-engine]] records four fresh paired cells against F6 and feature-only, and the gate passing narrowly on pooled P99 and selector timing.

## [2026-11-19] experiment | Fresh-seed central shortlist repetition
- [[learned-placement-engine]] records 24 frozen-policy runs, lower pooled P99 and failed workload-consistency and decision-time checks.

## [2026-11-19] experiment | Frozen ML and MapReduce tail contrasts
- [[learned-placement-engine]] records four exact replays, matched-tail queue contributions and original decision timings.

## [2026-11-19] experiment | Common-state placement counterfactuals
- [[learned-placement-engine]] records identical choices near both bursts and smaller effects from branching only at the first divergence.

## [2026-11-19] experiment | Three-decision placement-history branches
- [[learned-placement-engine]] records reproduction of the full ML burst gap and reversal of the MapReduce gap under the early intervention.

## [2026-11-19] experiment | Common-state pre-burst MapReduce block
- [[learned-placement-engine]] records a three-decision branch with a small P99 gain and opposite changes in split and shuffle wait.

## [2026-11-19] decision | Match offline supervision to the re-layout interval
- [[learned-placement-engine]] closes the seed-level diagnosis and records one matched horizon comparison with a fixed stopping rule.

## [2026-11-19] experiment | Matched 10 s and 60 s shortlist training
- [[learned-placement-engine]] records 32 development runs. The separate 60 s model met the online timing and completion criteria and missed both P99 criteria. The shortlist study closed at its registered stop.

## [2026-11-19] plan | Direct graph-and-set placement edits
- [[learned-placement-engine]] registers a 16-run pilot comparing direct atomic exchanges against F6 and feature-only policies with and without online verification.

## [2026-11-19] experiment | Direct graph-and-set placement edits
- [[learned-placement-engine]] records a passed development gate on four seed–workload pairs, with lower paired P99 against the same-action control and 45.4 ms P99 re-layout time.

## [2026-11-19] plan | Replicate frozen direct placement on new workflows and higher load
- [[learned-placement-engine]] registers 48 development runs across six workload and load settings with fixed policies, paired arrivals and the original pilot gate.

## [2026-11-19] experiment | Frozen direct placement replication
- [[learned-placement-engine]] records all 48 runs, four-machine reproducibility checks and a missed incremental P99 criterion against the same-action feature control.

## [2026-11-19] plan | Frozen direct placement across cluster sizes
- [[learned-placement-engine]] registers 36 development runs at 10, 20 and 40 nodes with frozen policies and a fixed decision rule for the larger cells.

## [2026-11-19] experiment | Frozen direct placement across cluster sizes
- [[learned-placement-engine]] records all 36 runs and a missed P99 criterion at 20–40 nodes. The single-exchange design closed under the registered stop rule.

## [2026-11-19] plan | Sequential placement exchanges with frozen scorers
- [[learned-placement-engine]] registers a 16-run pilot with up to three sequential exchanges and matched feature-only and single-exchange controls.

## [2026-11-19] experiment | Sequential placement exchanges with frozen scorers
- [[learned-placement-engine]] records 16 completed runs and worse P99 than the one-exchange policy when the frozen scorer is applied repeatedly.

## [2026-11-19] plan | Verify complete layouts along a placement edit sequence
- [[learned-placement-engine]] registers a development comparison of zero- through three-edit layouts using the fixed short online forecast budget.

## [2026-11-19] experiment | Verify complete layouts along a placement edit sequence
- [[learned-placement-engine]] records 16 completed runs, a passed development P99 gate, and a re-layout P99 above two seconds with online verification.

## [2026-11-19] plan | Learn to score complete layouts without online forecasts
- [[learned-placement-engine]] registers matched graph-and-set and feature-only scorers trained on the verified sequence layouts and evaluated on fresh development seeds.

## [2026-11-20] experiment | Learn to score complete layouts without online forecasts
- [[learned-placement-engine]] records the 16 fresh runs and eight exact replays. The graph-and-set scorer met the timing target and missed the P99 target versus verified scoring.

## [2026-11-20] plan | Test confidence-triggered whole-layout verification
- [[learned-placement-engine]] registers a frozen margin rule, matched random-deferral baseline, and a conditional closed-loop test.

## [2026-11-20] experiment | Test confidence-triggered whole-layout verification
- [[learned-placement-engine]] records a frozen confidence rule that captured most forecast regret while deferring on 39/49 decisions and missing three of eight material errors. The conditional simulator runs were skipped under the registered stop.

## [2026-11-20] plan | Compare placement-sequence generation with a common verifier
- [[learned-placement-engine]] registers 12 paired runs and four same-state replays comparing frozen graph-and-set and feature-only sequence generators.

## [2026-11-20] experiment | Compare placement-sequence generation with a common verifier
- [[learned-placement-engine]] records 12 paired runs and 16 same-state comparisons, with the graph-and-set generator missing the primary P99 gate.

## [2026-11-20] plan | Score and solve a complete bottleneck replica placement
- [[learned-placement-engine]] registers a frozen graph-and-set pointer with a common capacity-constrained solver and feature-only comparator.

## [2026-11-20] experiment | Score and solve a complete bottleneck replica placement
- [[learned-placement-engine]] records feasible all-replica allocations and a missed latency gate on 12 fresh runs.

## [2026-11-20] plan | Check forecast headroom of complete bottleneck allocations
- [[learned-placement-engine]] registers a 16-state matched-layout diagnostic with complete forecasts for equal-size candidate families.

## [2026-11-20] experiment | Check forecast headroom of complete bottleneck allocations
- [[learned-placement-engine]] records 91 full forecasts on 16 matched states, plus a missed headroom gate for the tested all-replica packing proposals.

## [2026-11-20] plan | Isolate root routing with matched F6 placement
- [[learned-placement-engine]] registers 12 simulations with frozen placement replays and a slow-request queue audit for idle replica availability.

## [2026-11-20] experiment | Isolate root routing with matched F6 placement
- [[learned-placement-engine]] records a 41.67% paired P99 reduction and idle eligible replicas elsewhere in nearly every sampled baseline root wait in the matched tail cohort.

## [2026-11-20] plan | Add FROZEN-7 and test normal adaptive operation
- [[learned-placement-engine]] registers a separate F7 controller and 16 development runs, with a shared router for subsequent learned placement comparisons.

## [2026-11-20] experiment | Add FROZEN-7 and test normal adaptive operation
- [[learned-placement-engine]] records 16 completed adaptive runs and a passed development gate. F7 is the shared routing and placement reference for the proposal-aligned study.

## [2026-11-20] plan | Measure placement headroom under F7 root routing
- [[learned-placement-engine]] registers forecast-guided F7 placement on eight development pairs with matched replica counts and full-run makespan measurements.

## [2026-11-20] experiment | Measure placement headroom under F7 root routing
- [[learned-placement-engine]] records 16 matched runs and 768 forecasts. MapReduce retained 5.83% P99 headroom, while the pooled 1.59% improvement missed the training gate.

## [2026-11-20] plan | Reduce inter-node state while preserving F7 latency
- [[learned-placement-engine]] registers a 12-run transfer-first placement search on Video and ExCamera, with fixed latency and completion criteria for considering training.

## [2026-11-20] experiment | Reduce inter-node state while preserving F7 latency
- [[learned-placement-engine]] records an 8.01% ExCamera reduction across three seeds, increased Video transfers and a missed training threshold on both workloads.

## [2026-11-20] plan | Jointly place a producer and consumer in ExCamera
- [[learned-placement-engine]] registers traffic attribution to select one pair and six fresh runs of a feasible joint allocator under F7.

## [2026-11-20] experiment | Jointly place a producer and consumer in ExCamera
- [[learned-placement-engine]] records 1.04% lower total state MB per request and increased traffic on the selected encode-to-reencode edge. The training criterion was missed.

## [2026-11-20] plan | Attribute remote ExCamera handoffs and isolate a locality preference
- [[learned-placement-engine]] registers a fixed-layout reencode routing diagnostic and categorizes remote handoffs by eligibility and local replica state.

## [2026-11-20] experiment | Attribute remote ExCamera handoffs and isolate a locality preference
- [[learned-placement-engine]] records 96.5% of target remote handoffs with a busy local replica and a 21.98% reduction in total state with a fixed-layout local-first counterfactual.

## [2026-11-20] plan | Host-aware transfer timing and accounting
- [[learned-placement-engine]] registers a measured HOST-1 network model and distinct same-host and cross-host transfer metrics.

## [2026-11-20] implementation | Host-aware transfer timing and accounting
- [[learned-placement-engine]] records preliminary four-laptop HOST-1 calibration, host-aware metrics and seven simulator smoke runs. RL performance and physical transfer calibration remain open.
## [2026-11-20] configuration | HOST-1 wired-rate profile
- Added a reusable HOST-1 profile with 2,000 MB/s same-host and 120 MB/s per-hop cross-host rates, as chosen by the researcher; see [[learned-placement-engine]].
- The cross-host value is rounded from a two-machine wired TCP measurement; the existing model retains hop scaling and does not model link contention.

## [2026-11-21] experiment | Required-replica destination opportunity
- [[learned-placement-engine]] records the preregistered eight-cell/four-arm HOST-1 pilot and saved-state addition audit.
- All 32 full simulations completed. Fixed retained replicas and exact removals left no feasible single move or pair swap among additions in any tested first-re-layout state. All alternatives exactly reproduce F7.
- Destination-only training is unsupported by this restricted action space. Joint retention and destination selection under a matched change budget is a proposed next test.

## [2026-11-21] experiment | Joint retention and placement
- [[learned-placement-engine]] registers and reports 32 HOST-1 development simulations, with exact first-decision function and reconfiguration counts matched to F7.
- All 24 alternative proposals differ from F7, all solver calls are optimal for their linear surrogate, and all requests complete. Video traffic rises; ML locality improves two seeds and harms two.
- The three/four-seed opportunity gate is not reached. The feasible action space is usable, while the tested scores are unreliable outcome labels. No training or policy adoption.

## [2026-11-21] experiment | Routing-aware ML forecast discrimination
- [[learned-placement-engine]] registers and reports four exact baseline replays and 32 forecasts of saved joint-retention layouts.
- Past-only forecasts predict traffic savings for every candidate: six correct reductions and six harmful false acceptances. Actual-arrival hindsight forecasts have the same classification errors.
- Future-controller and horizon differences remain unresolved. These scores are unsupported as full-run improvement labels; no training or adoption.

## [2026-11-21] experiment | Matched forecast window and mover ablation
- [[learned-placement-engine]] registers and reports sixteen verified full replays and sixteen mover-disabled [12,72) branches.
- Actual-arrival forecasts exactly reproduce cross-host volume in the matched mover-disabled windows. Enabling the mover has zero cross-host effect in all sixteen cases, with small same-host effects in two branches.
- Early savings coexist with full measured-run regressions on ML seeds 413/415. Different horizons and warm-up boundaries qualify the previous forecast-failure interpretation; no training or adoption.

## [2026-11-21] experiment | Measured-time ML traffic and layout timeline
- [[learned-placement-engine]] records sixteen exact replays with 4-second measurement bins, 60-second summaries and layout/queue snapshots.
- Locality seed 413 crosses into cumulative traffic excess in 92–96 s without any later applied layout. Seed 415 crosses in 76–80 s following a small 72 s change.
- Ordinary generate-to-train handoffs account for nearly all excess; higher-demand intervals coincide with large losses. Early savings persist over 60–72 s, so warm-up exclusion alone does not explain reversal.
- No causal load claim, training or policy adoption. Controlled demand under fixed allocations is a proposed next test.

## [2026-11-21] experiment | Fixed ML allocations under controlled demand
- [[learned-placement-engine]] registers and reports sixteen simulations of four paired F7/locality allocations under low and high trace-shaped demand.
- The same layouts, replica counts and capacity weights remain fixed across levels; each within-level pair shares exact arrivals and keyed task durations. All measured requests complete.
- Locality's per-request cross-host advantage reverses on seeds 412 and 413 when demand increases; 414 continues to favor locality and 415 continues to favor F7. High-load regressions are dominated by workflow handoffs.
- Fixed initially idle layouts, disabled re-layout, different keyed durations across demand levels and the 450 tasks/s simulator peak limit direct claims about the original live setup. No training or adoption.

## [2026-11-21] experiment | Full-run placement outcome dataset
- [[learned-placement-engine]] registers and reports 72 development conditions and 268 complete simulator outcomes for ML, MapReduce, Video and ExCamera at three demand levels.
- Inputs contain only current/past observations and nominal duration estimates; outcomes and future-derived provenance are in separate files, with checksums and grouped train/validation traces. All independent integrity checks passed.
- Validation was adaptively expanded by development seeds 425–426 after observing imbalance on 424; it remains exploratory. Across 196 non-F7 alternatives, cross-host savings occur only in ML and ExCamera; Video/MapReduce candidate diversity remains a material limitation.
- Simulations used all four laptops and cross-machine deterministic comparisons passed. No model training, checkpoint change, formal evaluation, commit or push.

## [2026-11-21] experiment | Joint locality candidates and complete-layout inputs
- [[learned-placement-engine]] records 18 matched training-only Video/MapReduce conditions, 46 complete new candidate runs and separate input/outcome files.
- Cross-host volume is lower for 15/24 Video and 10/22 MapReduce candidates; 15 and 8 respectively keep both mean and P99 within 2% of F7. The condition-level 9/9 and 6/9 counts are hindsight and development-only.
- Twenty-six of 72 solver attempts did not prove optimal within the registered search limits. Offline generation time is excluded from makespans.
- Added a candidate/history adapter and an untrained graph-and-set scorer; input, permutation, gradient, optimizer, cross-machine and dataset-integrity checks passed. Original dataset and frozen encoder checkpoint checksums remain unchanged. No training, formal evaluation, policy adoption, commit or push.
## [2026-11-21] experiment | Locality scorer development folds
- Registered and ran a three-trace held-out comparison of separate graph-and-set and feature-only locality scorers; results and limitations recorded in [[learned-placement-engine]].
- Kept existing checkpoints and validation traces unchanged; reproduced the saved fold predictions and kept formal evaluation on hold.
## [2026-11-21] analysis | Locality scorer prediction review
- Inspected held-out MapReduce ridge predictions and all graph-and-set traffic-increase selections; recorded the model-specific contributions, absolute traffic changes and remaining causal uncertainty in [[learned-placement-engine]].
## [2026-11-21] experiment | Mixed locality targets and initial interval
- Replayed 64 matched first-placement intervals and compared relative, mixed and initial-interval targets on trace-separated development folds; recorded results and limitations in [[learned-placement-engine]].
## [2026-11-21] analysis | Placement traffic reversals
- Replayed three paired development cases and recorded cross-host transfers and placement timelines in [[learned-placement-engine]], with event and accounting checks.
## [2026-11-21] experiment | Video re-layout counterfactual
- Suppressed the 72 s decision on matched F7 and candidate trajectories; recorded the count-change amendment, verified control replays and results in [[learned-placement-engine]].
## [2026-11-21] analysis | Video producer–consumer trace
- Traced the matched Video 422 F7 and locality layouts by workflow edge, logical node and host; reconciled transfer categories and recorded latency limitations in [[learned-placement-engine]].
## [2026-11-21] analysis | Matched slow Video requests
- Matched all Video 422 requests and compared decode waits, parallel analyse completion and sampled execution for the slowest request union; recorded evidence and limits in [[learned-placement-engine]].
## [2026-11-21] analysis | Video decode idle alternatives
- Replayed Video 422 and recorded decode queue and idle-capacity snapshots at first enqueue for all measured requests, including the 29 slow matched requests; findings and limits are in [[learned-placement-engine]].
## [2026-11-21] experiment | Video decode placement and count sensitivity
- Tested node/host count-preserving decode placement and separate transient/sustained decode-count interventions on three development traces, documenting timing, reconfiguration confounds and results in [[learned-placement-engine]].
## [2026-11-21] analysis | Video 423 decode and analyse queues
- Replayed matched F7 and sustained +2 development trajectories, traced sampled queues and paired waits, and documented the bottleneck shift and confounds in [[learned-placement-engine]].
## [2026-11-21] experiment | Temporary Video decode capacity
- Measured spare CAP-W2 capacity and tested a corrected temporary decode/summarize exchange without reducing analyse counts; documented the invalid first trial, oracle limitation and results in [[learned-placement-engine]].
## [2026-11-21] experiment | Video joint queue-pressure and locality placement
- Registered an exploratory HOST-1 comparison on Video development seeds 421–423: F7, queue-only, locality-only and equal-weight joint queue/locality placement.
- Per-function replica counts follow F7 at every scheduled re-layout; candidates use only current queues, nominal busy work and past-only workflow rates.
- Full-run outcomes will include makespan, completion, decode/analyse waits, all three transfer categories and relocated MB.
- No training, checkpoint updates or formal evaluation.

## [2026-11-21] result | Video joint queue-pressure and locality placement
- Completed 12 matched HOST-1 simulations; all requests completed and F7 controls reproduced saved hashes and metrics.
- The joint policy had paired geometric-mean changes of +0.01% mean and −0.05% P99 across three development seeds; queue-only and locality-only were similarly inconclusive.
- Joint/locality objectives shifted task waits and transfer categories, and applied substantially more layouts/cold starts than F7; the independent-replica-share locality proxy did not predict actual routed traffic.
- Added the per-seed results and limits to [[learned-placement-engine]].

## [2026-11-24] experiment | Online placement retention and shared fill
- Registered and ran F7, greedy, original graph/set and retention/locality graph/set development comparisons on Video and MapReduce; documented results and count-matching limitation in [[learned-placement-engine]].

## [2026-11-24] experiment | HOST-1 model and independent baselines
- Compared graph/set placement, F7, Heu, CLU and RL on matched Video and MapReduce development traces; recorded completion, latency and transfer results in [[learned-placement-engine]].

## [2026-11-25] experiment | ML and ExCamera distributed baseline comparison
- Reconnected all four devices and ran matched ML and ExCamera comparisons; documented the graph/set decoder fallback on every decision in [[learned-placement-engine]].

## [2026-11-25] experiment | Bounded graph/set packing repair
- Added a two-replica packing exchange with a fixed 500-state search budget, exact layout validation, and feasible-layout fallback with per-function shortfall reporting.
- Unit tests passed. The same-seed ML replay remained on fallback at all decisions; the repair search raised mean decision time without changing latency.
- An integer feasibility check showed that all four ML/ExCamera requested-count vectors on seeds 445–446 cannot be packed under current rounded weights and node capacities. Recorded the diagnostic and its scope in [[learned-placement-engine]].

## [2026-11-25] experiment | Placement count reconciliation
- Added a cached integer placement adapter that maximizes feasible requested replicas, breaks ties by normalized per-function shortfall, and records every reduction.
- Replayed ML and ExCamera seeds 445–446 with the frozen graph/set model. All four completed; the ExCamera collapse disappeared, while ML stayed close to but slightly behind F7 and cross-host traffic remained higher.
- Logged feasible counts, solver fallback frequency, placement time and limitations in [[learned-placement-engine]].
- Replayed MapReduce and Video seeds 445–446: all target counts were already feasible, so reconciliation was a no-op and reproduced previous graph/set hashes and latency exactly. Recorded the cross-host traffic gap separately.

## [2026-11-25] registration | Graph/set placement sensitivity
- Registered matched F7 and frozen graph/set sensitivity runs for load, node count and cold-start duration, on fresh development seeds 447–448, HOST-1 and CAP-W2.
- State transfer categories are measured outcomes in every cell; the state sizes themselves are not scaled. No training or held-out seeds.

## [2026-11-25] result | Graph/set placement sensitivity
- Completed and audited 144 matched simulator runs over 72 cells; all requests completed, pair arrival/layout/checkpoint/scenario checks passed.
- Graph/set improved mean and P99 versus F7 across all four apps at ρ=0.7 and 0.9, but MapReduce P99 was 58.6%/58.9% worse at 20/40 nodes; two-seed results remain descriptive.
- Recorded cross-host traffic, cold starts, count reductions, fallback and repair outcomes, including a large n40 ExCamera cold-start spread (1,221 vs 15 by seed).
- Detailed latency and transfer tables are in output/data-analysis/hsp-transformer-sensitivity/; placement wall-time comparisons are qualified because a leftover hub-only dispatcher overlapped some distributed work.
- Added the full results summary and limits to [[learned-placement-engine]].

## [2026-11-25] registration | Stable queue-aware graph/set allocator
- Registered a controlled five-cell development comparison against saved F7 results, keeping F7 sizing, routing, mover, arrivals, HOST-1 and CAP-W2 fixed.
- Fixed variant: deterministic optimal count reconciliation, retention-first placement, normalized marginal queue-work relief, and bounded repair. Parameters and integrity/stop criteria are recorded in [[learned-placement-engine]].

## [2026-11-25] result | Stable queue-aware graph/set allocator
- All five regression cells completed with zero unfinished requests; F7 pairing hashes matched. One ExCamera cell repeated with identical event hash and metrics.
- P99 remained worse than F7 in all five cells. Mean improved only on MapReduce n=40 seed 447; ExCamera cold starts dropped sharply, but cross-host traffic and decision latency were high.
- A bounded repair fallback accumulated 2,069 states and reached 7.44 s at one ExCamera decision. Per-request queue decomposition for this variant was not captured; recorded the limitation and stopped expansion in [[learned-placement-engine]].

## [2026-11-25] registration | ExCamera queue trace with global repair budget
- Changed the stable allocator's 500-state repair budget from per-attempt to per-re-layout decision.
- Registered instrumented ExCamera replays on the two existing n=40 development seeds before any further F7 comparison. Fixed all other inputs and policy parameters; report queue, cold-overlap, transfer, reconfiguration and decision-time traces.

## [2026-11-25] result | ExCamera queue trace with global repair budget
- Both plain/traced replays completed and matched event hashes; repair states were capped at 500 per re-layout. Fallback occurred 5/18 and 2/18 times; max decision times remained 5.92/5.76 s.
- Tail queue wait stayed above F7 (3.996/3.993 s vs 2.880/2.022 s); tail cold overlap was zero. Critical-path transfer time and cross-host MB were also higher. Recorded per-seed detail and integrity scope in [[learned-placement-engine]].
- No additional F7 comparison was launched.

## [2026-11-25] result | Targeted graph/set packing repair
- Found that repair search exhausted its shared budget on unrelated node/function combinations before reaching useful exchanges.
- Restricted candidates to removals that create room for the blocked replica and counted generation against the same 500-work cap. ExCamera seeds 447–448 repaired 15/18 and 10/18 layouts; maximum decision times were 0.484/0.434 s. Logged metrics and limits in [[learned-placement-engine]].

## [2026-11-25] registration | Joint queue and HOST-1 placement objective
- Registered a count-preserving, bounded complete-layout refinement on matched ExCamera seeds 447–448. It equally weights normalized nominal queue work and expected dependency-transfer seconds under HOST-1; the full rule and integrity checks are in [[learned-placement-engine]].

## [2026-11-25] result | Joint queue and HOST-1 placement objective
- Both matched ExCamera cells completed, but all 36 decisions still used the feasible fallback, so the learned proposal was not evaluated. The objective accepted zero moves, cross-host traffic remained far above F7, and per-decision runtime reached 6.22 s. Recorded the metrics and stopped expansion pending allocator repair in [[learned-placement-engine]].

## [2026-11-25] result | Corrected joint allocator path
- Corrected missing retention for the joint arm and capped refinement evaluations. On ExCamera seeds 447–448, learned layouts reached refinement 11/18 and 13/18 times; the remaining decisions fell back. Full nodes left at most two single-replica candidates, and max total decision times remained about 5.95 s. See [[learned-placement-engine]].

## [2026-11-25] result | Single-pass count reconciliation
- Replaced three sequential MILP solves with one lexicographic solve that preserves maximum feasible replica count, then balances fulfilled fractions. Matched ExCamera reconciliation time fell 65–74%; maximum decision time fell to 1.38–1.96 s. Unit tests passed; full performance evaluation remains pending.

## [2026-11-25] registration | Sparse graph/set allocator variants
- Registered a matched ExCamera 40-node development comparison on seeds 447–448: sparse exchange-neighbor shortlist (K=4), sparse graph attention (K=4), and both together, against existing dense exchange-transformer results.
- Freeze the checkpoint and all other controller behavior; check decision time, candidate counts, makespan, traffic, feasibility and replay integrity. No training or formal evaluation.

## [2026-11-25] result | Sparse graph/set allocator variants
- All six sparse cells completed with matching F7 arrivals and initial layouts; separate F7 control replays reproduced both event hashes. Mean/P99 stayed close to dense, and K=4 reduced enumerated exchange node pairs by 84.6%.
- Timing is inconclusive: sparse cells ran in pairs, while dense references came from earlier runs. Current sparse code still recomputes neighbor selection from dense distances; cache the static graph before a controlled timing rerun. See [[learned-placement-engine]].

## [2026-11-25] result | Cached sparse allocator and incremental exchange scoring
- Cached topology neighbors and transfer matrices, then compared dense and K=4 variants sequentially on ExCamera n=40 seeds 447–448. All event hashes and exchange sequences exactly matched the prior full-objective runs; maximum score discrepancy was 5.6e-16.
- Sparse exchange lowered mean placement decision time 17.6%; combined sparsity lowered it 14.6%; sparse graph attention alone changed it 0.7%. Latencies stayed within 0.57% P99 per seed. Reconciliation remains 140–153 ms/decision; see [[learned-placement-engine]].

## [2026-11-25] registration | Sparse allocator timing breakdown
- Registered an instrumentation-only sequential replay of the four frozen variants on ExCamera n=40 seed 447. Separate reconciliation, feature/model, queue, candidate-rank, candidate-score, accepted-update and audit time; require exact saved outcomes. No parameter changes or performance claim.

## [2026-11-25] result | Sparse allocator timing breakdown
- Exact replays confirmed. On seed 447, pair sparsity reduced mean exchange-ranking time from 33.9 to 6.3 ms, while candidate scoring remained 26.6–31.5 ms and count reconciliation took 149–169 ms. Sparse attention changed total transformer-forward time by under 1 ms.
- Reconciliation produced the 1.1–1.8 s tail spikes, explaining unchanged worst-case decision time. See [[learned-placement-engine]].

## [2026-11-25] correction | Count-reconciliation cache interpretation
- The 140–169 ms reconciliation mean was dominated by three unique count vectors per 18 decisions. Fifteen cache hits took 0.03–0.24 ms; only the three MILP misses incurred material time, two over one second. The single-pass solve was already in place; topology/transfer caching does not change it.

## [2026-11-25] registration | Profile and cache MILP fixed structure
- Registered an ExCamera n=40 seed-447 replay to split three unique count misses into matrix construction, constraint/objective setup, HiGHS solve and result handling. Test caching only the fixed matrix/integrality/lower bounds before simulation; leave requested-count solves in the measured interval and require exact replay.

## [2026-11-25] result | Profile and cache MILP fixed structure
- Exact uncached and cached replays matched hashes, counts, proposed/applied layouts and all latency metrics. Existing count caching served 15/18 decisions; the three misses spent 3.04 s in HiGHS versus 10.4 ms building matrices.
- Static structure preparation took 3.21 ms before measurement and removed matrix construction from the measured misses. It is safe but saves only about 7.2 ms total work; no meaningful MILP speedup is established. Keep the three count-dependent solves in the measured interval. See [[learned-placement-engine]].

## [2026-11-26] audit | Direct packing of requested replica counts
- Applied deterministic best-fit-decreasing packing to 178 distinct requested-count vectors from 72 saved graph/set sensitivity cells. It directly packed 93 vectors; the saved MILP reduced counts for 79 and found full-count packings for six vectors the heuristic missed.
- This supports a direct-first packer with MILP fallback, while showing why heuristic failure cannot be treated as proof of infeasibility. The saved-result audit is retrospective and is not a performance comparison.

## [2026-11-26] registration | Direct-first packing and MILP fallback
- Registered the change to attempt deterministic best-fit-decreasing packing of the exact requested counts first, then call the existing single-pass MILP only on failure. Validate both paths and replay ExCamera n=40 seed 447 against the saved exact control; report direct-pack, setup, and solver times separately, with no performance claim.

## [2026-11-26] registration | Two-function direct-packing repair
- Registered a bounded dynamic program for the repeated two-function ML packing miss `[62, 91]`, after the simple best-fit attempt. Keep MILP fallback for other direct-packing failures; validate feasibility and preserve the frozen fallback path.

## [2026-11-26] result | Two-function direct-packing repair
- The DP packs ML seed 447's `[62, 91]` counts across its 10 node capacities without MILP, recovering all six repeated sensitivity misses. On 63 deduplicated saved count vectors, direct packing matches every full-count MILP result (36/36); 27 vectors still need count reconciliation/fallback.
- The registered direct-only trim alternative matched saved solver counts on 48/63 vectors and underpacked 15 by up to 16 replicas, mainly four-function ExCamera. It is rejected. See [[learned-placement-engine]].

## [2026-11-26] result | Opt-in MILP-free candidate reconciliation
- Implemented an opt-in direct pack-and-trim path with bounded, deterministic count reduction; it records reduced counts and direct-packing time and contains no solver call. It produced feasible layouts for all 63 saved vectors in 17.28 s total, but under-packed 15 vectors by up to 16 replicas compared with the saved solver results. The two-function DP handles the repeated ML miss. This is not ready for performance comparison; improve multi-function packing/count decisions first. Focused tests: seven passed.

## [2026-11-26] result | Direct-first packing and MILP fallback
- The direct packer produced exact feasible layouts for 93/178 saved unique count vectors (52.2%). The fallback remains necessary: the saved MILP reduced counts for 79 vectors and packed the full request for six vectors missed by the greedy packer.
- The ExCamera n=40 seed-447 fallback replay exactly matched the saved hashes, layouts and latency metrics. Three vectors used MILP fallback; fixed setup was 3.77 ms before the run, direct attempts totalled 31.00 ms, and HiGHS solves totalled 2.93 s. This validates correctness and transparent accounting, not a performance gain. Focused tests: five passed; wiki lint: zero issues. See [[learned-placement-engine]].
## [2026-11-26] experiment | Four-function direct-packing audit
- Registered and tested a deterministic function-order search with bounded one-replica relocation on the same 63 saved count vectors.
- All returned layouts passed capacity/count validation and no MILP call was made.
- Count retention did not improve: 48/63 vectors matched saved counts; 97 fewer replicas than saved MILP totals, all mismatches in ExCamera (13 optimal-status and 2 time-limited references).
- Audit took 134.15 s total (2.13 s/vector average; 11 ms median; 18.53 s p95); worst 40-node ExCamera vectors took 17.9–25.0 s.
- No simulator comparison was run; proceed to a fixed-budget multi-type node-pattern packer before reconsidering performance comparison.

## [2026-11-26] result | Per-node pattern packer
- Added per-node four-function pattern candidates and a focused capacity/count test (20 allocator tests pass).
- On the same saved vectors, count agreement remained 48/63 with a 97-replica deficit, still entirely ExCamera; MapReduce packed directly.
- Audit time: 124.77 s total, 1.98 s/vector average, 73 ms median, 17.48 s p95. ExCamera remains unsuitable for performance comparison; no simulator comparison was run.

## [2026-11-26] result | Broad graph-set scorer check
- Audited the saved 72-state, 268-outcome collection and trained a fixed-budget graph/set scorer against paired mean/P99 deltas, with a feature-only ridge comparator on the same split.
- On 36 exploratory validation states, graph/set pairwise correctness was 39.2% (mean) and 46.2% (P99); ridge was 34.9% and 37.5%. A joint selector chose alternatives in 22 states, but only 7 improved both latency metrics; 15 did not.
- Mean aggregate changes were small (graph/set −0.082% mean, −0.287% P99) and cross-host traffic rose by 1.96 MB per arrival. The registered gate for a closed-loop comparison was not met; no full-simulator comparison was launched. Validation is adaptive and development-only. See [[learned-placement-engine]].

## [2026-11-26] registration | Joint-win classifier on fresh traces
- Registered a new 84-state maximum collection on seeds 427–433, split by seed into training (427–430) and validation (431–433), across four workflows and three demand levels. Metadata-only checks confirmed the trace segments are distinct from the earlier outcome-label seeds.
- The registered target separates joint latency wins (both mean and P99 improve by at least 0.5%), mean/P99 trade-offs, and other outcomes. Compare a graph/set classifier with feature-only multinomial logistic regression; choose acceptance thresholds from training-only leave-one-seed-out predictions and freeze them before validation.
- Validation gate: at least 10 selected alternatives, at least 80% joint-win precision, no aggregate latency worsening, and fewer joint-win false positives than the prior broad scorer. No closed-loop comparison or production-checkpoint update in this stage. See [[learned-placement-engine]].

## [2026-11-26] result | Fresh-trace joint-win decision rule
- Collected and verified all 84 registered cells on seeds 427–433; 36 validation lists contained 99 alternatives (21 joint wins, 4 trade-offs, 74 other outcomes). All paired runs completed.
- Graph/set selected 8 alternatives, only 2 joint wins (25%); feature-only logistic selected none. The graph/set aggregate changes were −0.095% mean and −0.283% P99, but the list-level selection and precision gates failed; validation candidate false-positive rate was 14.1% versus 9.8% training OOF.
- No closed-loop comparison was launched and no production checkpoint changed. The 4 trade-offs make that class estimate uncertain. See [[learned-placement-engine]].

## [2026-11-26] result | Within-list joint-win ranking revision
- Diagnosed prior false selections: some were sub-threshold mixed changes, but MapReduce seed 431 medium worsened P99 by 4.40%, MapReduce seed 433 low worsened both latency measures, and Video seed 433 high worsened both. Several genuine Video/ExCamera joint wins received near-zero scores.
- Added a within-list pairwise ranking loss that pushes material joint wins above non-joint candidates, while retaining the three-class loss so trade-offs remain explicit. Calibration used only training-seed folds.
- On the previously inspected validation traces, selection precision rose from 25.0% to 33.3% (3/9 selected lists were joint wins); candidate joint-win recall remained 28.6%, and false-positive rate was 10.26%, above the 10% gate. Six selected alternatives remained non-joint; mean/P99 averages across lists were −0.144%/−0.306%.
- Gate still failed; validation reuse makes this exploratory. No full-simulator comparison or production checkpoint change. New untouched validation traces and more Video/ExCamera joint-win training examples are needed. Results: `results/host-network/joint-win-classifier/pairwise-scorer-results.json`; see [[learned-placement-engine]].

## [2026-11-26] registration | Video/ExCamera training expansion
- Registered a focused graph/set scorer expansion: reuse Video/ExCamera training examples from seeds 427–430; collect eight additional training seeds 500–507; reserve untouched validation seeds 520–522 across both workloads and all three demand levels.
- A metadata-only audit over 655 existing result JSON files found no overlap using a conservative 30-minute trace-window exclusion; train and validation segments are checked pairwise as well.
- Compare original cross-entropy, within-list pairwise ranking, and feature-only logistic on identical inputs. Calibrate with four fixed seed-grouped folds; evaluate once on the new 18 validation lists. Keep the existing ≥10 selections, ≥80% joint precision and no aggregate latency worsening gate. No closed-loop controller run unless it passes. See [[learned-placement-engine]].

## [2026-11-26] result | Video/ExCamera expanded training and fresh validation
- Completed 90 states: 24 reused training cells, 48 new training cells (seeds 500–507), and 18 untouched validation cells (520–522). All paired runs completed. The training set had 28 joint wins and 7 trade-offs; the new validation had 8 joint wins, 41 other alternatives, and no trade-offs.
- Graph/set cross-entropy selected 5 lists, 4 joint wins (80%); pairwise selected 2, both joint wins; feature-only selected 10, only 3 joint wins (30%). Aggregate mean/P99 improved slightly for all, but no model passed the complete gate (10 selections and ≥80% joint precision). The pairwise loss did not improve on CE under this split and deferred on all ExCamera joint wins.
- Trade-off rejection remains untested on validation because none were observed. No full controller comparison or production checkpoint update. Development-only; see [[learned-placement-engine]] and ignored results in `results/host-network/joint-win-classifier-expanded/`.

## [2026-11-26] registration | Video/ExCamera candidate-bank expansion
- Keep F7 and the existing locality/queue/balanced layouts; add up to five distinct feasible one-replica relocations or two-function exchanges, selected under five fixed normalized transfer/queue objective directions. Preserve per-function totals and cap additional reconfiguration at two additions/removals over F7.
- Use only observable decision-state inputs; record all candidate sources, generator time and change counts. Collect Video/ExCamera low/medium/high on seeds 600–611 (train) and 620–625 (untouched validation). Metadata-only trace audit: 837 prior JSON files, zero collisions using a 30-minute window.
- Train CE graph/set, pairwise graph/set and feature-only scorers with fixed grouped training folds; evaluate once on 36 validation lists. Keep the existing gate; no controller comparison unless it passes. Full preregistration in [[learned-placement-engine]].

## [2026-11-26] result | Video/ExCamera candidate-bank expansion
- Collected 72/72 training lists on seeds 600–611, with 371 complete alternatives. At medium demand there were 17 joint wins and four trade-offs; the newly generated neighborhood candidates contributed one joint win and one trade-off, while the existing MILP candidates contributed 16 joint wins and three trade-offs.
- Frozen graph/set CE, graph/set pairwise and feature-only scorers using training seeds alone, then collected and evaluated the 36 reserved validation lists on seeds 620–625 once. All 166 validation alternatives completed; nine were joint wins and nine trade-offs, all at high demand; medium validation had no joint wins.
- CE selected 7 lists with 2 joint wins; pairwise selected 7 with 0; feature-only selected 10 with 2. No model passed the ≥10 selections and ≥80% precision gate. No controller comparison or production checkpoint update. Validation seeds are consumed and not available for further tuning/evaluation. Details and raw outputs: [[learned-placement-engine]], ignored local results `results/host-network/joint-win-candidate-expansion/`.

## [2026-11-26] plan | Medium-demand split diagnosis and validation reservation
- Descriptive-only comparison of pre-decision features and Azure trace summaries for medium-demand Video/ExCamera training seeds 600–611 and consumed validation seeds 620–625. No outcome labels, model predictions, or full-run metrics will be inspected; no fitting or tuning.
- Reserve six new medium-demand validation seeds for both workloads by metadata-only scenario generation and a 30-minute trace-window separation check. Do not generate candidates or outcomes for reserved seeds until a later frozen evaluation. Full protocol: [[learned-placement-engine]].

## [2026-11-26] plan | One-time reserved-seed scorer evaluation
- Evaluate 12 medium-demand lists (Video and ExCamera on seeds 634, 647, 650, 654, 656, 663) with the unchanged candidate generator and three existing frozen scorers. Thresholds and highest-joint-probability/otherwise-F7 rule are fixed from the freeze record; no retraining, threshold changes, or candidate edits.
- Save all model decisions from input-only files before computing outcomes. Report candidate-list opportunity separately from each frozen scorer's selection. Stop and report any incomplete or mismatched pair without replacing seeds. Details: [[learned-placement-engine]].

## [2026-11-26] result | One-time reserved-seed scorer evaluation
- All 12 paired lists completed (10,369 measured requests; matching arrivals and complete requests). Five joint-win alternatives and two trade-offs occurred among 53 alternatives; only two lists had any joint-win candidate, both ExCamera (seed 634: four; seed 663: one). No Video list had a joint win.
- Frozen graph/set CE, graph/set pairwise, and feature-only ridge selected 2, 1, and 4 alternatives; all were non-joint. Each missed both available-opportunity lists (0/2 opportunity hits). No model changed; seeds are now consumed. Full table and deltas: [[learned-placement-engine]], ignored `results/host-network/joint-win-candidate-expansion/fresh-medium-eval-v1/`.

## [2026-11-26] result | Medium-demand feature and trace split audit
- Compared 36 saved input/provenance records only. Scalar trace, rate-CV, capacity and candidate-count ranges overlapped. Video validation had slightly lower peak-to-mean trace intensity; ExCamera validation was somewhat higher and had occasional larger observed queues (max 35 vs 5). Median queue count was zero in both splits. Candidate-bank size and capacities were similar; Video validation candidates were farther from F7 by median edit distance (8 vs 2). This does not show a broad scalar feature-support shift; the missing validation joint wins are plausibly sparse, seed-dependent opportunities, not causally explained by this audit.
- Metadata-only scan: 1,056 existing trace-metadata result files; scanned seed IDs 630–663, reserving 634, 647, 650, 654, 656 and 663 for medium-demand Video and ExCamera. All selected app windows passed the 30-minute separation rule. No candidate labels or outcomes were generated on these seeds. Report: ignored `results/host-network/joint-win-candidate-expansion/medium-split-diagnostic.json`; details: [[learned-placement-engine]].


## [2026-11-26] plan | Per-re-layout graph/set placement policy
- Keep the first-decision scorer result as a diagnostic. Register a new policy that scores a feasible count-preserving placement candidate at every scheduled F7 re-layout while F7 retains sizing, change limits, mover, routing and fallback.
- Training seeds: 718, 722, 723, 732, 746, 751, 754, 756. One-time evaluation seeds: 765, 776, 778, 779, 803, 810. Metadata-only scan covered 1,081 trace-metadata JSON files; selected app windows have a 30-minute separation from archived and newly reserved windows.
- Use per-re-layout candidate banks and isolated single-decision full-run intervention labels on training traces only. Freeze the graph/set checkpoint and fixed 0.5% joint mean/P99 improvement rule before 12 paired closed-loop evaluation runs. Do not generate outcome labels on evaluation traces or replace incomplete/mismatched pairs. Details: [[learned-placement-engine]].


## [2026-11-27] result | Per-re-layout graph/set placement evaluation
- Trained on eight separate seeds (272 re-layout states; 1,004 candidate outcomes), froze checkpoint and rule, then completed 12 paired one-time evaluation simulations on six fresh seeds. All paired arrivals/initial layouts matched; all requests completed.
- The policy scored every scheduled F7 re-layout but selected zero of 560 alternatives under the preregistered ≥0.5% joint mean/P99 rule. Thus all paired full-run metrics and transfer totals equal F7; this is an all-defer outcome and does not establish counterfactual opportunity absence. No evaluation labels were generated and no tuning followed.
- Policy decision overhead mean/P95 was 37.25/41.99 ms for Video and 71.42/79.46 ms for ExCamera (max 359.11 ms). Full per-seed report: ignored `results/host-network/per-relayout-placement-v1/evaluation-report.md`; protocol: [[learned-placement-engine]].

## [2026-11-27] plan | Online-routing and capacity-headroom diagnostic
- Registered 16 unique paired F7 versus queue-plus-transfer on-demand simulations on fresh Azure development traces, nominal ρ=1.0 without a peak cap, HOST-1/CAP-W2, four workflows, two seeds each; one extra F7 replay is reserved as a deterministic integrity check (17 executions total).
- The end-to-end comparison intentionally includes different container lifecycle behavior; enqueue-time headroom is reported separately to distinguish idle routing opportunities from creation/recycling constraints.
- Metadata-only scan covered 2,470 archived host-network JSON files and reserved seeds 1100–1101 with a 30-minute same-row/app exclusion. Protocol: [[learned-placement-engine]].

## [2026-11-27] amendment | Routing-headroom feasibility
- Stopped the first F7/ML/seed-1100 rho=1.0 feasibility attempt before any outcome was produced: after roughly 10 minutes it had advanced about 196 simulated seconds of the 960-second arrival window.
- Superseded that load before a completed outcome: use uncapped rho=0.5 and fresh metadata-reserved seeds 1102–1103; do not reuse the 1100–1101 windows. Same workload set, windows, arms and analysis; 30-minute per-cell limit remains. Amendment and rationale: [[learned-placement-engine]].

## [2026-11-27] result | Online-routing and capacity-headroom diagnostic
- Completed 16 paired F7 and queue-plus-transfer on-demand simulations on fresh seeds 1102–1103 for ML, MapReduce, Video and ExCamera; every request completed and all paired arrival hashes matched. The duplicate F7/ML/1102 run reproduced the event hash and metrics exactly.
- The on-demand policy's geometric-mean Q+T/F7 ratios over eight cells were 1.500 average makespan, 1.035 P50 and 2.140 P99. This is end-to-end and confounds routing with its empty-start creation/recycling lifecycle; it is not a routing-only comparison.
- Among per-run top 1% positive queue-wait tasks, F7 had an idle feasible alternate replica at first enqueue in 709/1,149 (61.7%), concentrated in MapReduce (649/720). Q+T slow tasks were mostly facing busy/starting replicas (3,499/3,977) or temporarily occupied capacity (269); its two MapReduce cells had 141,346 repeated no-feasible decision attempts and 235.8 aggregate task-seconds deferred.
- Interpretation and routing-only next design: [[learned-placement-engine]]. Ignored per-cell results, traces, seed metadata and replay: `results/host-network/routing-headroom/`.

## [2026-11-27] plan | Routing-only F7 counterfactual
- Before generating outcomes, registered a two-seed MapReduce comparison of F7 and F7-QT on fresh metadata-only-selected Azure traces at uncapped nominal ρ=0.5.
- Replay F7's exact layout/re-layout targets and retain its sizing and lifecycle; replace the node score only at F7's existing root and single-parent late-binding decision points. Observe create/recycle/wait action availability without applying those actions. Keep the same mover implementation/cadence and record any state-induced move differences.
- Protocol and stop rule: [[learned-placement-engine]].
## [2026-11-27] plan | Standalone online action placement
- Registered an independent task-ready action controller (idle replica, queue, create, recycle, wait) with a deterministic queue/transfer/cold-start heuristic; no F7 placement or request mover is used by the proposed method.
- Reserved fresh metadata-only Azure seeds 1201–1202 for matched ML and MapReduce development runs. The 13-execution study compares F7, existing Q+T on-demand, and the new action heuristic, with one exact replay; no transformer training or tuning is included.
- Protocol and limits: [[learned-placement-engine]]; exact trace windows: ignored `results/host-network/standalone-action-v1/seed-reservation.json`.

## [2026-11-27] amendment | Standalone-action drain limit
- Initial ML/F7 and ML/Q+T seed-1201 attempts completed but used the simulator's default drain allowance; neither output recorded final simulated time, so neither can certify the registered 600 s cap. Both are excluded from analysis and preserved under ignored `results/host-network/standalone-action-v1/aborted/`.
- The corrected F7 and Q+T reruns completed all 76,245 requests and ended at sim times 964 s and 961 s (<1,560 s); retain these rows. Future outputs record and check final simulated time.
- Amendment detail: [[learned-placement-engine]].

## [2026-11-27] amendment | Shared-replica action ordering
- The first ML/action/seed-1201 attempt stopped before metrics when multiple decisions pinned the same replica and input-state events arrived in a different order. Preserve the failed heartbeat; enforce FIFO action ownership and add a regression test for three tasks sharing one replica.
- Rerun only the same registered action cell; the paired F7/Q+T rows remain the corrected-cap runs above. No score or seed changes.
- Amendment detail: [[learned-placement-engine]].

## [2026-11-27] result | Standalone online action study integrity check
- All 12 unique matched ML/MapReduce cells completed under the registered drain cap. The exact duplicate of ML/action/seed-1201 failed: same arrivals, but different event hash, action counts, resource totals and makespan. The preregistered integrity gate therefore rejects the study as a validated comparison.
- Diagnosed memory-address (`id(instance)`) tie-breaks in the action policy. Replaced policy tie-breaks with stable resident-list order; the action regression suite passes (6 tests). This post-result fix does not validate the old outcomes; fresh metadata-reserved seeds and a new registration are required for comparative claims.
- The detached user service and compact heartbeat avoided any large terminal output. Current app-close diagnosis remains that prior oversized tool output likely overwhelmed the harness; system resource exhaustion was not observed.
- Raw descriptive outcomes and the integrity caveat: [[learned-placement-engine]]; ignored cell files: `results/host-network/standalone-action-v1/`.

## [2026-11-27] plan | Standalone action deterministic follow-up
- V1 failed its exact-repeat integrity gate after all 12 unique cells; exclude V1 outcomes from evaluation. Replaced instance-address tie-breaks with stable resident-list order and added a passing regression test.
- Metadata-only scan: 1,144 archived result rows and three reservation manifests; reserved fresh seeds 1203 and 1204 (Azure rows 118 and 65). Register 12 matched ML/MapReduce cells plus one exact repeat on seed 1203 before any v2 outcomes.
- Keep the full-study stop rule for any failure, timeout or repeat mismatch. Protocol and scan details: [[learned-placement-engine]]; ignored reservation: `results/host-network/standalone-action-v2/seed-reservation.json`.

## [2026-11-27] result | Standalone action deterministic follow-up
- All 12 unique cells completed fully under the registered drain cap. The exact duplicate ML/action/seed-1203 matched event hash, actions, action counts, latency, lifecycle, resources and end time; all paired arrival hashes matched. Zero failures, timeouts or integrity flags.
- The explicit-action heuristic beat the empty-start Q+T arm on both MapReduce seeds, but was not consistently close to F7; ML seed 1203 was a clear regression. These are two-seed development results, not inferential or formal-evaluation claims. Do not begin transformer training from this comparison; improve the lifecycle/action policy first.
- Detailed per-seed and pooled metrics: [[learned-placement-engine]]; ignored raw data: `results/host-network/standalone-action-v2/`.

## [2026-11-27] plan | Post-hoc latency attribution
- Register a read-only decomposition of the same v2 ML/MapReduce seeds and arms before collecting instrumented replays. Attribute the critical path to action deferral, input transfer, queueing, cold-start wait, mover transfer, cold/mover overlap and execution; verify component sums and saved event hashes.
- This uses consumed development traces and is exploratory only; it cannot support an independent performance claim. No policy tuning or transformer training during the diagnostic. Protocol: [[learned-placement-engine]].

## [2026-11-27] amendment | Latency-attribution output audit
- The optional per-function tail summary used an all-request numerator with a tail-only denominator. Exclude that field from interpretation; the preregistered aggregate time categories and replay integrity checks remain in scope. Record the correction before pooling the completed diagnostic cells.
- Details: [[learned-placement-engine]].

## [2026-11-27] result | Post-hoc latency attribution
- All 12 diagnostic replays matched arrival/event hashes, completed fully, and had additive critical-path components. The slowest-1% was queue dominated: explicit-action queue shares were 71.8% (ML) and 82.7% (MapReduce), while cold-only wait was 0.1% and 2.2%; action decision computation remained sub-millisecond on average in the matched study.
- This points to queueing after node/action selection; lifecycle churn may contribute indirectly by removing or concentrating ready capacity, but this run does not distinguish that from global capacity shortage. Outcomes are post-hoc over consumed seeds; function-level results were excluded after an audit found a denominator error.
- Next: instrument per-decision feasible alternatives and resident/idle/recyclable capacity on the same traces before changing the action rule or training. Report: [[learned-placement-engine]]; ignored replay rows: `results/host-network/standalone-action-v2/latency-attribution/`.

## [2026-11-27] plan | Decision-state feasibility audit
- Register four read-only explicit-action replays (ML/MapReduce × seeds 1203/1204) to record per-node replica states, weighted/storage headroom, queues, reserved decisions, feasible actions, predicted scores, and rejection reasons. Retain records for saved-P99-tail requests; summarize only realized critical-path tasks.
- Use exact v2 hashes/metrics as the integrity gate. This is a descriptive audit on consumed traces; no tuning or training. The result determines whether to revise action scoring or lifecycle/capacity management. Protocol: [[learned-placement-engine]].

## [2026-11-27] result | Decision-state feasibility audit
- All four post-hoc replay cells passed exact hash, completion and metric checks. Across slowest-1% critical paths, ML seed 1203 and MapReduce seed 1203 often had only busy/cold resident capacity; ML seed 1204 often had an idle replica elsewhere; MapReduce seed 1204 frequently had create/recycle alternatives.
- No critical-path decision had a deferred first feasible action. This does not establish global spare capacity: busy-resident queueing remains a feasible action. Actual queue wait for apparently available alternatives varied sharply by seed, so feasibility alone is not a counterfactual benefit.
- Existing heuristic scores already include service/queue, transfer, cold-start, execution and recycle-cost terms. Recommend a registered fresh-development comparison against a unified projected-completion score before transformer training; use lifecycle/capacity changes only if the frozen comparison shows scarcity dominates. Raw instrumented audit data are ignored under `results/host-network/standalone-action-v2/decision-state-audit/`; report: [[learned-placement-engine]].

## [2026-11-27] plan | Transfer-window queue projection
- Metadata-only scan of 1,158 archived result rows and four reservation manifests selected fresh development seeds 1205 and 1206; exact same-row windows are at least 30 minutes from archived/reserved windows. The scan did not inspect outcomes.
- Registered 8 matched ML/MapReduce cells comparing the unchanged action scorer with a past-only projected-completion scorer, plus one exact repeat. Lifecycle, action feasibility, arrivals, CRNs, capacities and tie-breaks remain fixed. Measure predicted/observed queue, transfer, cold and recycling effects; stop on the first mismatch, incomplete run or 30-minute cell limit. Details: [[learned-placement-engine]]; reservation: ignored `results/host-network/action-score-v1/seed-reservation.json`.

## [2026-11-28] result | Transfer-window queue projection v1 stopped
- ML/seed-1205 current and projected cells completed. The next cell, MapReduce/current/seed-1205, stopped without a result or exception after its last heartbeat at simulated time 960 s; the process was absent on check. Stop the registered cohort per its incomplete-cell rule; exclude partial results and do not replace cells. Cause is unconfirmed.
- Code review found unbounded per-task diagnostic retention. The scoring algorithms are unchanged; instrumentation now releases task records at start and aggregates recycling effects in bounded windows.

## [2026-11-28] plan | Transfer-window queue projection v2
- Metadata-only scan of 1,161 archived result rows and five reservation manifests selected fresh development seeds 1207 and 1208, at least 30 minutes from archived/reserved same-row windows. No outcomes were inspected.
- Re-registered the same frozen scorer comparison, now with bounded instrumentation and one separate process per cell. V1 partial outcomes are excluded from tuning and comparison. Eight matched cells plus an exact repeat; stop on any failed/incomplete cell or integrity mismatch. Details: [[learned-placement-engine]]; reservation: ignored `results/host-network/action-score-v2/seed-reservation.json`.

## [2026-11-28] result | Projected action scoring development comparison
- Eight paired cells and one repeat completed; repeat gate matched event, metric, action-count and resource checks. The projected scorer improved both MapReduce seed P99 values, while ML results were mixed; this is not an F7 routing comparison. See [[learned-placement-engine]].

## [2026-11-28] plan | Matched F7 routing comparison
- Registered fresh-seed comparison of F7 routing with transfer-only, queue-only and projected-service alternatives at F7's root and late-binding choice points; HOST-1 and feasibility are shared. Recorded the graph/set router design direction in [[learned-placement-engine]].

## [2026-11-28] implementation | Matched F7 routing comparison
- Added F7 root and single-parent late-binding alternatives, registered cell runner and metadata-only reservation. Focused tests and four short simulator smokes passed; full registered comparison is pending. The existing live-agent test could not bind a loopback socket in this execution environment. See [[learned-placement-engine]].

## [2026-11-28] result | Matched F7 routing comparison
- Completed 16 unique simulations and one exact control repeat; no failed or unfinished cells. Transfer-only routing was worse on both ML and MapReduce traces and produced many more mover actions; queue-only and projected-service variants did not consistently beat F7. Limitations and per-seed outcomes: [[learned-placement-engine]].

## [2026-11-28] plan | Graph/set transformer router learning data
- Reserved seeds 1211–1212 for F7 root and late-binding imitation examples and 1213–1214 for untouched evaluation using metadata only. Registered training-time simulator-outcome labels and the one-time held-out comparison. See [[learned-placement-engine]].

## [2026-11-28] result | F7 transformer-router training-state collection
- Four F7 traces on training seeds 1211–1212 completed. Saved 160,000 bounded root and single-parent late-binding examples; all chosen nodes passed the candidate-feasibility audit. Seeds 1213–1214 remain untouched for evaluation. No transformer training or outcome labels yet. See [[learned-placement-engine]].

## [2026-11-28] amendment | Transformer router objective
- Clarified that the goal is to improve over F7: F7 imitation is optional initialization, while the training signal ranks same-state simulator counterfactuals by end-to-end mean/P99 outcome. Evaluation seeds 1213–1214 remain unopened until model and rule are frozen. See [[learned-placement-engine]].

## [2026-11-28] implementation | Same-state router counterfactual labels
- Added a training-seed-only full-simulator replay tool and verified root and late-binding interventions against the saved F7 control. Both completed with common arrivals/duration draws; the pilot effects were near zero and are recorded as a smoke, not training evidence. Evaluation seeds remain unopened. See [[learned-placement-engine]].

## [2026-11-28] result | Informative router counterfactual labels
- Completed 16 training-only decision panels with four node choices each (48 alternative full runs); all F7 controls matched and every request completed. Ten alternatives improved both mean and P99, 20 traded metrics, and remaining alternatives improved neither, usually by tiny amounts. Evaluation seeds 1213–1214 remain untouched. See [[learned-placement-engine]].

## [2026-11-28] result | Training-only graph/set router prototype
- Trained a small two-head graph/set scorer for 160 epochs on 16 states and 64 candidate outcomes from seeds 1211–1212. Training loss fell from 0.00452 to 9.79e-7, but the conservative frozen rule selected F7 on all 16 states and missed the joint-win candidates present in six states. Treat this as an unsuccessful in-sample action-selection diagnostic; evaluation seeds 1213–1214 were not opened. See [[learned-placement-engine]].

## [2026-11-28] result | Balanced graph/set router objective and freeze
- Refit using training-only standardized mean/P99 regression, per-state balanced joint-win classification, and pairwise ranking. The fixed 0.5 rule classified all 64 training candidates correctly, detected all 6 states with joint-win alternatives, selected a winning alternative in each, and made zero false-positive state selections. This is an in-sample fit only. Froze checkpoint and rule with a SHA-256 manifest; evaluation seeds 1213–1214 remain unopened. See [[learned-placement-engine]].

## [2026-11-28] preregistration | Frozen router one-time evaluation
- Before reading reserved evaluation traces, fixed the one-time candidate-panel and outcome procedure on seeds 1213–1214, using the same state selection and four-node panel rules as training. The checkpoint and 0.5 decision threshold stay unchanged; report action-selection metrics against paired full-simulator outcomes. No retraining or threshold/panel tuning after outcomes. This evaluates selected decision states, not a closed-loop controller. See [[learned-placement-engine]].

## [2026-11-28] run | Frozen router one-time evaluation
- Opened reserved evaluation traces only after verifying the frozen checkpoint manifest. All four F7 snapshots completed with all requests; 16 decision states were selected under the registered rule. The first execution reached four of 16 panels but its process exited before persisting panel outcomes. No model updates or threshold changes. See [[learned-placement-engine]].

## [2026-11-28] recovery | Frozen router one-time evaluation
- The first resume attempt exposed an evaluator bug that scored all feasible nodes instead of the registered four-node panel. It was stopped before saving any panel; partial extra-node outcomes were discarded and not used for model/rule selection. Corrected the panel restriction and retained the same frozen checkpoint, 0.5 rule, states and four-node panels. The replacement saves each candidate and panel so progress survives process exit. See [[learned-placement-engine]].

## [2026-11-28] result | Frozen router one-time evaluation
- Completed 16 panels / 64 candidates on held-out seeds 1213–1214. Candidate accuracy was 73.4%; the rule selected one joint-win alternative among four states with such an option, while making six false-positive state selections. It chose seven alternatives total and showed effectively no aggregate latency change versus F7. Treat as a weak decision diagnostic, not independent-router or end-to-end evidence. See [[learned-placement-engine]].

## [2026-11-28] decision | Independent router target
- Clarified that the intended graph/set-transformer method must choose its own route in every state and must not fall back to F7. The frozen thresholded scorer remains a diagnostic only; its ongoing one-time evaluation will not be changed or retuned. See [[learned-placement-engine]].

## [2026-11-28] design | Standalone Graph–Set Online Router
- Defined GSR as a task-ready online policy over explicit feasible actions: idle replica, busy/cold queue, create, recycle-and-create, or wait if no immediate action is feasible. The hierarchical graph transformer encodes workflow/network locality; the set transformer ranks the current action set. The lowest predicted completion-cost action is chosen directly. No F7-derived state, decision, re-layout, mover or fallback is part of the method. Existing F7-conditioned counterfactual labels are excluded from training.
- No model training or performance runs started. Before those steps, reserve fresh disjoint traces and freeze the utility ordering, candidate generator, history window and stopping rule. See [[learned-placement-engine]].


## [2026-11-28] correction | Graph–Set router scope
- The standalone-controller design recorded earlier today is superseded. The active proposal is a dependent F7+Graph–Set Transformer router: preserve F7 sizing, initial and scheduled layouts, request mover, lifecycle, and all other non-router mechanisms; replace only F7's route choice at its existing routing decision points. The transformer chooses directly among eligible destinations, with no fallback to F7's old route choice. F7-managed layout/state may be observed by the router. No new code or experiment has started under this corrected scope. Updated [[learned-placement-engine]] and the wiki index.

## [2026-11-28] result | F7 Graph–Set router matched development comparison
- Refit the direct scorer on training seeds 1211–1212 without an F7-choice input, then completed 8 paired cells on metadata-reserved seeds 1301–1302 (ML/MapReduce; F7 vs F7+Graph–Set route selection). All requests completed, hashes matched, and the learned router had zero no-destination decisions.
- Negative result: mean/P99 were 7.6×/10.5× worse on ML and 7.9×/6.3× worse on MapReduce. The retained F7 mover moved 137k–253k requests per learned-router cell versus 75–1,512 under F7; cross-host/state traffic increased sharply. Decision inference took 0.80–0.84 ms mean (1.32–1.38 ms P95) across 282k–363k decisions per cell. Record the learned-router/mover interaction as an observed association, not a resolved causal diagnosis. Seeds 1301–1302 are consumed; any retraining needs new registered training and evaluation seeds. See [[learned-placement-engine]].

## [2026-11-28] preregistration | Closed-loop Graph–Set router training data
- Metadata-only scan reserved seeds 1303–1304 for training-only ML and MapReduce trajectories. Freeze the current checkpoint; collect root and late-binding decision reservoirs while F7 re-layout, request mover and lifecycle remain active. Select one pre-outcome high-spread state per app/seed/decision type and label up to three destinations with same-arrival full-simulator replays using the same frozen router for all non-target choices. Evaluation seeds remain unreserved/unopened; any later evaluation receives a new metadata-only reservation after the retrained checkpoint is frozen. See [[learned-placement-engine]].

## [2026-11-29] preregistration | Training-data-only router–mover diagnostic
- Descriptive analysis restricted to the eight counterfactual panels on training seeds 1303–1304. Compare each forced destination with its behavior-policy route using makespan, moved requests, F7 re-layouts, and transfer categories; do not inspect or use evaluation seeds 1305–1306 and do not tune from the diagnostic. See [[learned-placement-engine]].

## [2026-11-29] result | Training-only router–mover diagnostic
- Of 16 alternative actions, ML had 6 lower-mean and 2 lower-P99 outcomes; MapReduce had 2 lower-mean and 2 lower-P99. Moved requests usually fell, while cross-host MB usually rose. One-decision interventions left the rest of the poor frozen Graph–Set policy active, so they do not explain away the policy-wide effect.
- Deviation: the saved counterfactual result rows did not contain F7 re-layout counts, so that registered metric could not be analyzed. No evaluation-seed results were opened; no model changes made.

## [2026-11-29] preregistration | Router–mover interval trace
- Re-run only the four existing training cells (ML/MapReduce × seeds 1303–1304) with the frozen v2 latency-ranked Graph–Set router and F7's other mechanisms active. Save uninstrumented references, then instrument without adding events and require exact event/arrival/metric/move/traffic parity. Log route decisions, in-flight route reservations, mover task IDs/repeats, actual replica-matrix changes, and queue/traffic deltas at existing-event 60-second boundaries. Evaluation seeds 1305–1306 remain closed; no tuning. Full details in [[learned-placement-engine]].

## [2026-11-29] amendment | Compressed router interval logs
- The first instrumented attempt was stopped before cell completion because duplicated per-candidate JSON grew excessively. Keep its completed reference; compress JSONL and serialize each eligible candidate once. Policy behavior and registered parity gate are unchanged. See [[learned-placement-engine]].

## [2026-11-29] amendment | Correct router interval layout hook
- Code review found that scheduled F7 layouts are applied through `apply_placement`, while the first observer watched `apply_solution`; its layout-change count was therefore invalid despite exact behavioral parity. Preserve the first instrumented traces as superseded, retain all four reference replays, and rerun only the instrumented traces with `apply_placement` and `_reroute` hooks. The four training cells, frozen policy, and exact parity gate remain unchanged; evaluation data stays closed.

## [2026-11-29] result | Corrected router–mover interval trace
- All four ML/MapReduce training-seed observer replays matched their references exactly. Slow-tail queue waits nearly always arrived at a node with queued work and no idle chosen replica; in-flight tasks predicted that queue in 50.5–60.9% of slow-tail tasks. An idle eligible alternative was visible at decision time in 10.6–28.7%; the mover moved the same slow-tail task before start in 0.05–13.7%. Actual measurement-window layout changes were 0–1 for ML and 10–12 for MapReduce. This supports queue/capacity pressure with a limited routing opportunity; it does not establish mover causality. See [[learned-placement-engine]].

## [2026-11-29] preregistration | Completion-time router and Graph–Set learning
- Reserved four training seeds (1307–1310) and four separate evaluation seeds by metadata-only scan. Evaluation metadata and outcomes remain outside training inputs until the model and decision rule are frozen. Registered the matched F7 versus projected-completion router, then training-only route branches and a frozen Graph–Set correction; F7's non-router components remain fixed and no runtime F7 route fallback is allowed. See [[completion-time-router]].

## [2026-11-29] amendment | Repeat F7 integrity control
- Before any Stage 1 outcome run, added one exact F7 repeat per workload/seed cell. This adds eight integrity runs (24 total) and makes the registered event-hash repeat gate executable rather than assuming determinism.

## [2026-11-29] amendment | Read-only queue-wait observer
- The first ML seed-1307 pilot completed before enqueue-to-start wait was recorded. Preserve it as an observer-free pilot, exclude its three runs from pooled Stage 1 results, and repeat that cell with the observer. The observer adds no events and does not affect routing; the 24 registered runs remain the analyzed set, with 27 physical executions including the superseded pilot. See [[completion-time-router]].

## [2026-11-29] amendment | Match router wait predictions
- The observer-complete pilot recorded actual enqueue-to-start waits but did not notify the completion router's prediction matcher. Preserve that telemetry pilot, exclude its completion-router row, and rerun only that row after wiring both read-only observers. The analyzed set remains 24 registered runs; total physical executions become 28, with pilot rows retained but excluded. See [[completion-time-router]].

## [2026-11-29] implementation | Completion-time queue-wait observation
- Added a read-only task-start callback for both the generic observer and the active completion-time router. Targeted observer/router tests pass; the callback adds no events and leaves the F7 route path unchanged. The final seed-1307 completion-router replay will be checked against the preserved pilot's event hash and metrics before its wait-prediction statistics are used.

## [2026-11-29] result | Completion-time router Stage 1
- Completed the eight preregistered ML/MapReduce training cells across the hub and laptops. All requests completed; all eight F7 integrity repeats were exact; the edge-2 same-seed calibration matched the hub exactly. The deterministic router made no infeasible decisions and matched queue-wait estimates within about 12 ms mean bias, but mean/P99 makespan was slightly worse than F7 in both apps. It reduced cross-host MB and total state without improving latency. Only the 24 registered cell rows are analyzed; pilot and parity rows remain excluded. See [[completion-time-router]].

## [2026-11-29] preregistration | Completion-time router Stage 2 branches
- Froze the outcome-blind sample: one maximum projected-completion-spread state per app/seed/root-or-late-bind/early-or-late stratum, at most 32 states from training seeds 1307–1310.
- Froze up to four actions per state (completion-time choice, offline F7 choice, minimum-transfer choice, deterministic seeded exploration), exact prefix/candidate replay checks, and a maximum of 96 alternative full-simulator branches.
- Registered log mean/P99 outcome targets and equal-weight Graph–Set training loss before generating any alternative branch outcomes. Evaluation seeds remain closed. See [[completion-time-router]].

## [2026-11-29] amendment | Graph–Set training input and fit freeze
- Fixed the eight past-only candidate features, five per-function graph features, feature-normalization procedure, width-16 architecture, loss, optimizer, initialization seed, 400-epoch fit, and final-epoch checkpoint rule before training.
- The training fit will use only the frozen Stage 2 selection and branch labels from seeds 1307–1310; the reserved evaluation manifest and outcomes remain unopened. See [[completion-time-router]].
## [2026-11-29] task | Completion-time Graph–Set router training freeze preparation
- Trained the preregistered width-16 Graph–Set score model on 32 training states / 68 labelled actions only; evaluation reservation remains unopened
- Training-fit diagnostics: log-mean RMSE 0.00511, log-P99 RMSE 0.00476, joint-win accuracy 92.6% (resubstitution only)
- Training-seed integration smoke (ML seed 1307, shortened 75 s window): 1,998/1,998 completed; root and late-bind learned decisions, F7 adjustments and moves exercised; 0 infeasible choices; scorer mean/P95 inference 0.81/1.45 ms
- Added a hash-verifying Stage 3 runner and a per-run 1,800 s stop limit before opening the reserved evaluation metadata

## [2026-11-29] result | Frozen completion-time Graph–Set router Stage 3
- Completed 24/24 registered arm runs across ML and MapReduce on reserved seeds 1311, 1312, 1314 and 1315. All 8 cells completed all requests and matched arrivals/initial layouts across F7, completion-time and Graph–Set.
- Graph–Set had worse mean and P99 than F7 in all 8 cells: four-seed mean makespan 3.768 vs 0.862 s on ML and 4.900 vs 1.319 s on MapReduce; mean per-seed P99 9.421 vs 3.250 s and 13.931 vs 3.990 s, respectively.
- It made 2,320,287 direct learned decisions with no infeasible destinations or F7 route-score fallback. Mean inference was 0.64 ms; the degradation is decision/closed-loop behavior, not model-call latency.
- Graph–Set cells also averaged 233 actual F7 re-layout adjustments and 61,965–69,462 reported request moves, far above F7's 48/133 adjustments and 207/869 moves. This is consistent with route–re-layout/mover feedback but does not isolate a single cause.
- Training had only 32 states / 68 action labels (five strict joint wins); high resubstitution accuracy did not generalize. Record this as a negative development evaluation; do not tune on these consumed seeds. Seed-level and pooled CSVs plus validation are local and Git-ignored. See [[completion-time-router]].
- Operations: three first-attempt remote launches failed before producing arm results because of an isolated-path quoting error; corrected workers completed. A redundant hub resume was stopped after the original cell completed; only the single registered row per arm was analyzed.

## [2026-11-29] plan | Frozen router and mover interaction
- Registered the training-trace comparison and the design for a learned completion-cost correction in [[router-mover-interaction]].

## [2026-11-29] result | Frozen router and mover interaction
- All eight training-trace arms completed. Excess queues appeared before relocation surges, and the periodic mover narrowed the learned router's latency gap on both workloads. Recorded the trace order, paired makespans, traffic and repeat-move audit in [[router-mover-interaction]].

## [2026-11-29] preregistration | Bounded Graph–Set route correction
- Registered a training-only extension on completion-time router seeds 1307–1310: enforce shared scoring/parity before trace collection and fitting; replay with interval/route-state instrumentation; fit a seconds-valued correction to projected finish; collect new-router training rollouts and same-state action labels with F7 mover/re-layout active. The separate evaluation reservation and all evaluation outputs are prohibited inputs and remain unopened. Full targets, features, gates and stop rules are in [[router-mover-interaction]].

## [2026-11-29] preregistration | Repaired-router decision audit
- Registered a decision-time-only sample of Graph–Set overrides on ML and MapReduce seed 1307, with exact event/metric parity against the saved repaired-checkpoint runs. Trace selected tasks through queueing, execution, mover relocations, request completion and intervening scheduled layouts; no tuning or evaluation data. Protocol is in [[completion-time-router]].

## [2026-11-29] fit | Direct Graph–Set joint-outcome ranker
- Trained the preregistered direct scalar outcome ranker on the same 48 training states and 99 action outcomes; 20 of 58 within-state pairs passed the registered 0.001 utility-difference threshold. The final-epoch fit selected the best labeled action in 34/48 in-sample states; this is not validation. Checkpoint SHA-256: `cb46cea1d2c4926b93bb488cfe3a372f43d416fe942d0c07164f3138bf89be11`.
- Added a separate no-F7-fallback scorer and registered-cell comparison driver. The matched eight-cell training comparison is pending; evaluation traces remain unopened. Details are in [[completion-time-router]].

## [2026-11-30] result | Direct Graph–Set training-cell comparison
- All eight ML/MapReduce cells on seeds 1307–1310 completed with zero unfinished requests and matching arrival/layout hashes. The direct outcome ranker was worse than F7 on all four seeds in each workload for mean, P50 and P99. Average P99 penalties were 4.884 s on MapReduce and 4.941 s on ML. Evaluation traces remain unopened. The paired MapReduce task-level route-opportunity diagnostic is now running; see [[completion-time-router]].

## [2026-11-30] query | MapReduce matched destination replays
- Recorded eight training decision pairs in [[completion-time-router]]. All reference tasks started immediately. One alternative saved 0.030 s on the affected workflow.

## [2026-11-30] plan | Targeted router parity and replay
- Registered zero-head parity and congested, near-tie and immediate-start MapReduce training-state replays in [[completion-time-router]].

## [2026-11-30] experiment | Zero-head parity and targeted MapReduce routes
- Recorded exact zero-head parity and 24 targeted training-only alternative replays in [[completion-time-router]].

## [2026-11-30] plan | MapReduce replica-age residual study
- Preregistered outcome-blind state sampling, leave-one-seed-out duration estimates, matched replay budget, material-savings threshold and advance/stop gate in [[completion-time-router]].
- Training seeds only: 1307–1310. Evaluation traces remain closed; transformer training is gated on Stage 1 results.

## [2026-11-30] result | MapReduce replica-age residual study
- Completed 4 exact-hash controls and 48 matched alternatives on 24 sampled training states; all branches matched prefixes, completed requests and passed invariants. Evaluation traces stayed closed.
- Busy near-ties occurred in 87.16% of 1,145,657 multi-destination decisions; immediate-start states occurred in 87.47% (overlapping categories). Pairwise task-finish order concordance was 0.917, but the age rule selected a nonbaseline route only twice; workflow savings were +0.0346 s once and −0.0525 s once, with no material effects.
- The registered repeatability gate failed (0/4 seeds versus 3/4 required). Decision: stop before transformer training; see [[completion-time-router]].

## [2026-11-30] preregistration | Critical-task bottleneck measurement
- Reserved fresh training-only Azure windows for ML and MapReduce, seeds 1400–1403, using result metadata and reservation metadata only; no evaluation manifest was created or opened.
- Registered critical-path time decomposition and matched F7 root/late-binding destination replays, with native mover and scheduled re-layout active.
- Frozen tail sampling, two observable alternative rules, parity checks, 30-minute branch limit, material-savings threshold and advance/stop criteria in [[completion-time-router]].

## [2026-11-30] result | Critical-task bottleneck measurement
- Completed 8/8 training cells and 15/15 matched alternative branches on ML and MapReduce seeds 1400–1403; stock/instrumented F7 parity passed, all branches completed, and evaluation data remained closed.
- Eleven alternatives improved workflow makespan, one tied and three worsened; none met the preregistered material threshold. Task finish often improved more than workflow finish.
- Slow-tail queueing dominated the seed-1403 bursts, with no idle eligible replicas at selected states. In non-burst ML states, F7's recorded zero queue estimates underestimated observed post-input-ready waits. Selected critical tasks had no pre-start moves and critical-path move-transfer time was zero.
- Registered decision: stop routing-only scorer development pending a separately preregistered queue-projection/capacity diagnostic; do not train or open evaluation data. Details and limitations: [[completion-time-router]]. Invalid pilot attempts are retained but excluded from the outcome count.

## [2026-11-30] preregistration | F7 queue-order headroom
- Registered a MapReduce training-only study of how often F7 dispatches among distinct waiting workflows and whether completed sibling progress differs across those choices.
- Froze the sibling-progress comparator, burst labels, outcome-blind replay sampling, full affected-workflow accounting, parity gates and advance/stop rule before seed reservation or outcome inspection. Evaluation traces remain closed; no model training is authorized by this study.
- Protocol: [[f7-queue-order-headroom]].

## [2026-11-30] reservation | F7 queue-order headroom
- Reserved fresh Azure 2019 MapReduce training seeds 1500–1503 from metadata only, with four distinct trace rows/segments. Scanned archived result prefixes and reservation manifests without reading simulator outcomes.
- No evaluation reservation was created or opened. Full trace metadata: `results/host-network/f7-queue-order-headroom-v1/training-seed-reservation.json`.

## [2026-11-30] result | F7 queue-order headroom
- Completed four stock/instrumented F7 captures and eight one-dispatch sibling-progress replays on fresh MapReduce training seeds 1500–1503. Event-hash parity, replay prefixes, single-intervention checks, invariants and request completion all passed.
- Multiple workflows competed in 17.42% of dispatch opportunities; sibling progress differed in 3.13% of those choices overall (3.19% in burst bins, 2.98% otherwise).
- No replay met the registered material-net-win threshold, and no seed passed the advance gate. One seed-1503 burst branch improved run-wide mean/P99 despite no promoted-workflow gain, but the effect did not repeat. Decision: stop before learned-priority training. Evaluation traces remained closed. Full accounting is in [[f7-queue-order-headroom]].

## [2026-11-30] preregistration | F7 capacity headroom
- Registered a fresh, training-only ML/MapReduce comparison of F7's 30-second persistence sizing forecast with a 60-second trailing-history forecast, changing no other controller component.
- Froze per-re-layout demand, queue-growth, runnable-wait, capacity-shortfall, placement-feasibility and full-run latency measures, plus a repeatability gate for any transformer work. Evaluation traces remain closed.
- Protocol: [[capacity-headroom-diagnostic]].

## [2026-11-30] amendment | F7 capacity-headroom timing and observer
- Before any valid outcome pair was saved, code inspection corrected the sampled decision times to the simulator's actual 4-second adjust ticks: 72, 132, ..., 852 seconds.
- Fixed the read-only observer to delegate to F7's native late-binding code and relaxed only a 1e-9 tasks/s floating-point audit tolerance. Initial implementation attempts were excluded; no pair results were saved or interpreted.
- Updated protocol: [[capacity-headroom-diagnostic]].

## [2026-11-30] result | F7 capacity-headroom diagnostic
- Completed 8 matched training-seed pairs (16 runs) for ML and MapReduce; 442,209 requests completed, with exact arrivals, initial layouts, and service-draw parity. Evaluation traces remained closed.
- The 60-second history forecast increased work MAE by 32.9% in ML and 30.3% in MapReduce. It left all ML target layouts unchanged; MapReduce changed layouts but its latency effect was mixed and failed the repeatability gate.
- F7 had recurring runnable-queue pressure, especially in MapReduce, and interval-start snapshots often showed a possible idle-donor reallocation but no direct free capacity. This is a feasibility signal, not proof of a beneficial move.
- Preregistered decision: stop the history-forecast path and do not train transformers from these labels. A separate count-preserving placement counterfactual is the recommended next diagnostic. Detailed per-seed, per-function, and pressure tables are in [[capacity-headroom-diagnostic]].

## [2026-11-30] preregistration | F7 event-triggered donor swap
- Registered a MapReduce-only, training-trace counterfactual that converts a same-node idle replica from an unqueued donor function when a queued target task has no usable idle target replica.
- The intervention preserves per-node container count and rounded CAP-W2 feasibility; F7 router, mover, lifecycle, and scheduled re-layout stay active and unchanged.
- Froze the eligibility, donor selection, cooldown, parity checks, outcomes and stop/advance rule before metadata-only seed reservation. Evaluation data remain closed.
- Protocol: [[f7-donor-swap]].

## [2026-11-30] reservation | F7 event-triggered donor swap
- Reserved fresh MapReduce training seeds 1700–1703 using metadata only: 1,387 archived result prefixes (bounded to 8 KiB each) and 27 reservation/manifest files; selected four distinct 16-minute Azure trace windows.
- No result metrics were read, and no evaluation manifest was created or opened. Full metadata: `results/host-network/f7-donor-swap-v1/training-seed-reservation.json`.

## [2026-11-30] amendment | F7 donor-swap runner labels
- The first implementation attempt stopped at result assembly because the simulator's function profile uses integer IDs rather than `.name`; no result files or outcome analysis were produced.
- Updated labels to use the stable function IDs. Registered intervention, reserved seeds and analysis remain unchanged; incomplete attempts are excluded.

## [2026-12-01] result | F7 event-triggered donor swap
- Completed all four matched MapReduce training-seed pairs (116,806 requests per arm), with matching arrival, initial-layout and task-service-draw hashes; all requests completed and evaluation data remained closed.
- The intervention made 150 conversions, but mean makespan regressed by 1.13% and P99 by 5.51% on the equal-seed average; the registered H2 gate failed.
- Mean queue wait improved only for `split`; donor swaps most often took from `reduce`, and the worst seed coincided with 478 additional request moves and 49.3 MB more cross-host traffic. Decision: stop this rule and do not train transformers from these outcomes.
- Full per-seed latency, function queue-wait, resource and re-layout accounting: [[f7-donor-swap]].

## [2026-12-01] query | Transformer opportunities after F7 diagnostics
- Reviewed the archived router, dispatch order, forecast, donor swap and transfer experiments. Recomputed the three individual ExCamera locality trade-offs from the saved paired outcomes.
- Ranked a bounded local preference at ExCamera reencode binding first for reducing traffic at comparable latency. Ranked short-horizon MapReduce capacity allocation first if the objective requires lower makespan. Recorded what each direction must demonstrate before fitting either transformer.
- Decision memo: [[transformer-opportunity-review]].

## [2026-12-01] decision | Transformer study objectives
- Set P99 workflow makespan from request arrival and cross-node state MB per completed workflow as the two optimization objectives. Mean makespan is descriptive. Cross-node MB includes within-host inter-node traffic, cross-host traffic and relocations.
- Rechecked paired saved results under the two objectives. ExCamera's legacy placement search showed the most consistent joint benefit. MapReduce HOST-1 improved traffic with marginal P99 changes. Video HOST-1 improved traffic while P99 increased in every seed. Updated [[problem-scope]] and [[transformer-opportunity-review]].

## [2026-12-01] decision | Limit the traffic objective to physical host crossings
- The traffic objective now uses cross-host state MB per completed workflow, with cross-host relocations and reroutes included. Transfers within a physical host are diagnostic. Arrival-to-completion P99 remains the latency objective.
- Rechecked saved HOST-1 Video and MapReduce pairs under the new definition. ExCamera's earlier total inter-node result motivates a fresh cross-host measurement. Updated [[problem-scope]] and [[transformer-opportunity-review]].

## [2026-12-01] preregistration | ExCamera HOST-1 re-layout scorer
- Registered a development-only ExCamera test of a small feasible layout bank at the first scheduled re-layout at or after warm-up. F7 counts, router, mover, lifecycle, and later re-layouts remain fixed.
- Reserved six training and four validation Azure trace windows from metadata only, with a 60-minute same-row separation rule. Validation outcomes remain unopened until the feature-only scorer is frozen.
- Primary outcomes: arrival-to-completion P99 and cross-physical-host MB per completed workflow; joint-win thresholds are 1% and 5%. Protocol and split: [[excamera-host1-relayout]].

## [2026-12-01] amendment | ExCamera HOST-1 scorer integrity gates
- Added an exact full-run no-change parity replay for each F7 control, validation outcome reuse of the exact frozen candidate bank, and valid F7-only handling when no distinct feasible alternative exists.
- The amendment changes no seeds, candidate ranking, objectives, or thresholds and was recorded before outcome simulations.

## [2026-12-01] implementation correction | ExCamera HOST-1 candidate feasibility
- The first full-run attempt reached and passed the F7 candidate output, then stopped because an older helper required exact add/remove counts rather than this protocol's per-function count-preserving bounded redistribution.
- Archived the partial seed-900 attempt and excluded it from analysis; no candidate comparison was completed. Added a study-specific validator for the registered count, weighted-capacity and edit-budget rules plus a regression test. The seed remains in the training split and will be rerun under the corrected frozen code.

## [2026-12-01] result | ExCamera HOST-1 re-layout scorer pilot
- Completed six training traces (2,151/2,151 workflows) and four validation traces (1,240/1,240); 13 training and 8 validation alternative branches were paired with F7. All 10 no-change controls matched independent F7 replays exactly across event hashes, latency summaries and HOST-1 transfer counters.
- Fit and froze the feature-only scorer on 13 training pairs; its validation choice was frozen before validation outcomes. It retained F7 on all four traces. The bank had 0 material joint wins in validation (0/4) and training (0/6); several alternatives traded P99 against cross-host MB rather than improving both.
- Registered decision: stop the current candidate neighborhood and do not train Graph–Set. Full raw values and limits are in [[excamera-host1-relayout]].

## [2026-12-01] preregister | P99-only ExCamera HOST-1 re-layout
- Added [[excamera-p99-only-relayout]] with arrival-to-completion workflow P99 as the sole optimization target; cross-host MB is diagnostic only.
- Reserved 8 training and 12 validation Azure F1 development segments from trace metadata only, disjoint from archived same-row windows by at least 60 minutes; seed IDs 10000–10019 were not previously present.
- The consumed validation outcomes 906–909 remain descriptive and are excluded from new scorer fitting/tuning.
- No simulator outcomes or formal evaluation traces were opened.

## [2026-12-01] protocol | P99-only scorer implementation freeze
- Added `testbed/diag/excamera_host1_p99_only.py`; it uses the registered 8/12 split, latency-only candidate shortlist, P99-in-seconds labels, and immutable validation-choice file.
- Added request-level arrival-to-completion makespans to the candidate result record so pooled P99 and the registered paired trace bootstrap use raw completed-workflow values; event decisions are unchanged.
- A pre-outcome capture on training seed 10006 showed that aggregate candidate features could tie distinct layouts. Before any full-run outcomes, the registered feature vector was clarified to include the signed node-by-function layout delta. The consumed validation outcomes 906–909 were not accessed.
- The scorer code, collector, and simulator inputs are hashed locally before training; no evaluation or live runs are included.

## [2026-12-01] amendment | P99-only validation output capture
- After the 8-seed training split and scorer freeze, found the outcome serializer omitted raw per-workflow makespans required for pooled validation P99 and the registered paired bootstrap.
- Added persistence of the already-computed request makespan vector only. This cannot affect candidate selection or simulation decisions; validation outcomes had not yet been run.
- Recorded the before/after source hash and amendment rationale in the ignored local `results/host-network/excamera-p99-only-v1/implementation-amendment.json` before freezing validation choices.

## [2026-12-01] result | P99-only ExCamera HOST-1 validation
- Completed the registered 8-trace training split (24 eligible alternative labels), froze the ridge scorer, then froze all 12 reserved validation choices before running outcomes once.
- Evaluated 48 branches; every branch completed all arrivals (3,732 workflows per arm), with 12/12 F7 parity checks.
- Pooled P99: F7 105.490 s; frozen scorer 105.219 s (0.26% reduction, 0.271 s); paired trace-bootstrap 95% CI for reduction −1.49% to +0.84%.
- A ≥1% bank alternative occurred in 5/12 traces (preregistered requirement: at least 8/12); scorer achieved ≥1% on 4/12 and missed one opportunity. Decision: stop this registered candidate neighborhood; do not tune on its consumed validation split.
- Mean cross-host transfer was 6.840 vs 6.832 MB/workflow (diagnostic only). Older 906–909 outcomes were not used; formal evaluation remains closed. Full per-seed table is in [[excamera-p99-only-relayout]] and ignored local `results/host-network/excamera-p99-only-v1/report.md`.

## [2026-12-01] preregister | F7 workflow-aware donor selection
- Registered a fresh six-trace MapReduce test of an active-workflow-exposure gate for F7's idle donor conversion action, with arrival-to-completion P99 as the sole objective and cross-host MB diagnostic only.
- Prior donor-swap outcomes motivate this test but are excluded from new seed selection, tuning and training: the fixed swap rule had 12.24% and 1.39% P99 reductions on two development traces, and 1.19% and 34.48% regressions on two others.
- The new rule uses only already-arrived DAG task status, elapsed execution, nominal service times, and F7's trailing-30-second rate estimate. It selects among no-op and feasible donor conversions. No transformer training, held-out data or formal evaluation is authorized in this stage.
- Metadata-only reservation selected seeds 1800–1805 on six distinct Azure development windows after reading 15,502 bounded result prefixes and 30 reservation/manifest files; no metrics or outcomes informed selection.

## [2026-12-01] result | F7 workflow-aware donor selection
- Completed all 18 registered MapReduce HOST-1 simulator runs on six fresh development traces; all requests completed and matched-pair hashes passed.
- Exposure-gate mean per-trace P99 was 3.724 s versus 3.814 s for F7 (2.37% reduction), but the paired trace-bootstrap 95% CI crossed zero (−5.72% to +15.12%) and only 3/6 traces improved by at least 1%; preregistered advance rule failed.
- Exposure gating beat fixed donor conversion by 1.12% in equal-weight mean P99, while cross-host MB/workflow rose slightly. Decision: stop before transformer training; no evaluation traces opened.
- Corrected a report-only estimand mismatch: the preliminary runner averaged per-trace percentage reductions instead of recomputing the registered ratio of equal-weight mean P99 after paired trace resampling. Raw outputs and frozen policy were unchanged. Full report: ignored local `results/host-network/f7-workflow-donor-v1/registered-report.md`.
- Detailed protocol and per-seed outcomes: [[f7-workflow-aware-donor-selection]].

## [2026-12-01] post-hoc diagnosis | F7 donor-selection mixed seeds
- Replayed F7 and exposure-aware policies with task/request tracing on consumed seeds 1802, 1803 and 1804; all six event hashes and replay P99s matched stored outcomes exactly. No rule or threshold was changed.
- Seed 1803's P99 gain coincided with a 2.873 s F7 queue wait at a join-bound shuffle task disappearing under exposure; mean shuffle and downstream reduce waits fell across its top-tail request set.
- Seed 1802 regressed when its slow request's shuffle remained bound to node 3 and waited 1.679 s, while the near-time added shuffle replica was at node 1. Seed 1804's high-load tail remained dominated by map/reduce queueing.
- Interpretation: P99 benefit depends on node-specific alignment with join-bound workflow demand, which the current cluster-wide function-work score omits. This is exploratory evidence for a fresh preregistered node-specific study; consumed traces remain excluded from training/tuning.
- Trace output is stored under the ignored local `results/host-network/f7-workflow-donor-v1/tail-trace-replay/`; study page: [[f7-workflow-aware-donor-selection]].

## [2026-12-01] preregistration | F7 node-specific join-demand capacity
- Registered a fresh six-trace MapReduce study of a deterministic per-node donor-conversion predictor, compared with unmodified F7.
- The rule acts only when a join task remains queued at its bound node and scores feasible same-node conversions using observable local active work and trailing enqueue rate. P99 from request arrival is the sole optimization target; cross-host MB is diagnostic.
- Frozen pass rule: at least 1% mean paired per-trace P99 reduction with a paired trace-bootstrap interval excluding zero, at least 4/6 traces improving by 1%, at least 12 conversions across at least 4/6 traces, and valid matched complete pairs. No transformer is trained in this stage.
- Metadata-only reservation selected seeds 1900–1905 after scanning 15,532 bounded result prefixes and 31 reservation/manifest files; six distinct Azure F1 windows passed the registered 60-minute same-row gap. No outcomes were read.
- Reservation and study: [[f7-node-join-capacity]]. Outcome runs have not started.

## [2026-12-01] preregistration amendment | Node join-capacity cold-start price
- Before implementation freeze or any outcome run, amended the post-conversion pressure to include the target function's configured cold-start duration; the original draft had treated a new replica as immediately available.
- Also clarified that queued or moved tasks use their current assigned node, while not-yet-enqueued tasks use F7's current plan. No traces, thresholds, or arms changed. Amendments recorded in [[f7-node-join-capacity]].

## [2026-12-01] capture amendment | Node join-capacity first execution attempt
- The first predictor cell completed simulation but result serialization failed because internal `set` and tuple-keyed cache fields were attached to the output. The F7 seed-1901 control was saved and its summary printed; predictor metrics were not saved or used in analysis.
- Interrupted two other active cells to prevent more capture failures. Archived all first-attempt statuses, heartbeats, and the saved control output; changed only output serialization to retain the preregistered diagnostics.
- Re-freeze and rerun the same reserved cells, without seed replacement or any change to the predictor, scenarios, or registered thresholds. This correction was recorded before rerun; details in [[f7-node-join-capacity]].

## [2026-12-01] result | F7 node-specific join-demand capacity
- Completed 12/12 matched MapReduce HOST-1 simulator cells on six fresh development traces; every pair matched arrivals, initial layout and keyed task draws, and completed every workflow.
- The frozen node-local rule reduced P99 by at least 1% on 5/6 traces; mean paired per-trace reduction was 12.43%, but the paired bootstrap 95% interval (−0.61% to +26.04%) included zero. It made 108 same-node shuffle conversions across all six traces. Registered advance gate failed; no transformer training or tuning on these seeds.
- Queue diagnostics show shuffle task-queue P99 fell on all six traces, while seed 1905 shifted pressure to reduce (23/28 donor conversions from reduce; reduce queue P99 5.005→6.080 s), coinciding with a 10.24% workflow-P99 regression. This is a plausible downstream trade-off, not causal proof.
- Mean cross-host traffic rose 3.3% overall; P99 remains the sole objective. The capture-only first-attempt failure and same-seed rerun are disclosed in [[f7-node-join-capacity]]; the failed capture was excluded.

## [2026-12-01] preregister | Node-join donor-capacity guard
- Registered a 12-trace, three-arm MapReduce HOST-1 comparison of F7, the frozen node-join rule, and the same rule with a fixed 60-second donor-capacity sufficiency guard.
- Primary outcome is arrival-to-completion workflow P99; cross-host MB is diagnostic. The guard rejects a conversion if estimated donor work exceeds the 60-second capacity remaining after donation.
- Frozen pass rule requires P99 improvement over F7, trace-level consistency, fewer severe regressions than the unguarded rule, and all matched-pair integrity checks. No transformer training or formal-evaluation data are included.
- Protocol: [[f7-node-join-guard]].
## [2026-12-01] reservation | Node-join donor-capacity guard
- Metadata-only scan read 15,567 bounded result prefixes and 32 reservation/manifest files; it did not read outcomes or metrics.
- Reserved fresh MapReduce development seeds 2000–2011 on 12 Azure F1 windows, each 18 minutes, with at least 60 minutes between starts on a repeated trace row.
- Held-out seeds 7–10 were excluded. The immutable reservation is stored locally under `results/host-network/f7-node-join-guard-v1/`; no simulator runs have started.
- Study protocol: [[f7-node-join-guard]].

## [2026-12-01] deviation | Guard-study trace reservation mismatch
- All 36 first-attempt cells completed, but the output audit found 30 files used a different Azure trace row/offset than the registered reservation; none of those outcomes, and no partial pooled analysis, will be used.
- Root cause: reservation selected 18 one-minute bins, while the 960 s simulator scenario selects 16; `azure_series` can choose a different segment when bin count changes.
- Recorded a trace-integrity amendment before corrected outcomes: reserve new seeds/windows at exactly 16 bins, exclude the invalid attempt's seeds/windows, and assert the reserved row/offset before each simulation. Preserve the frozen guard, comparator, thresholds, load, and metrics. Full details: [[f7-node-join-guard]].

## [2026-12-01] reservation | Corrected node-join donor guard
- After the trace-length correction was recorded, a metadata-only scan selected seeds 2012–2023 on 16-minute Azure F1 windows, matching the 960 s run duration exactly.
- The scan read 15,642 bounded result prefixes and 33 reservation/manifest files; no outcomes were read. A pre-outcome check confirmed each selected seed maps to the reserved row/offset under the simulator's 16-bin selector.
- Corrected reservation: `results/host-network/f7-node-join-guard-v2/training-seed-reservation.json`; held-out seeds 7–10 remain excluded. The 20-file v2 freeze was recorded before outcome runs.

## [2026-12-02] result | Corrected node-join donor-capacity guard
- Completed and analyzed all 36 frozen cells on seeds 2012–2023; all 12 triplets passed reserved trace-row/offset, arrival, initial-layout, and keyed service-draw checks. Every workflow completed (360,161/360,161 total); no cell failures.
- Guard vs F7 mean paired per-trace P99 reduction was 7.57% (paired trace-bootstrap 95% CI 2.57%–13.21%); 7/12 traces improved by at least 1%, below the registered 8/12 threshold. Neither node-join arm had a >5% P99 regression, so guard protection was inconclusive; the preregistered advance rule failed.
- The guard rejected 14,413/141,238 candidates (10.2%) but selected the identical conversion sequence and event hash as unguarded node-join on all 12 traces. Its incremental P99 change was exactly zero; the selected node-join actions already passed the guard.
- Decision: stop the fixed guard and do not train Graph–Set from this study. The unguarded node-join rule's P99 improvement over F7 is promising but misses the registered consistency threshold; any follow-up needs a new preregistration and fresh traces. Full result: [[f7-node-join-guard]].

## [2026-12-02] preregister | Cluster-bottleneck gate for node-join conversion
- Registered a 12-trace, three-arm MapReduce HOST-1 study: F7, frozen node-join, and the same node-join policy gated on the target's observable projected work per replica being the largest across all other function/node cells (including other nodes of the target function).
- The rule is motivated by the consumed studies: shuffle queue P99 fell on all 12 traces, but workflow P99 improved by at least 1% on 7/12; the previous local donor-capacity bound did not change any selected conversion. These outcomes are descriptive only and will not tune the new gate.
- Frozen pass thresholds: at least 1% mean paired P99 reduction with bootstrap CI excluding zero, at least 8/12 traces improving by 1%, at least 12 conversions on 4+ traces, and valid matched triplets. Formal-evaluation data remain closed. Protocol: [[f7-node-join-bottleneck-gate]].

## [2026-12-02] reservation and implementation correction | Cluster-bottleneck gate
- Metadata-only scan read 15,717 bounded result prefixes and 34 reservation/manifest files; no outcomes or metrics were read. It reserved fresh MapReduce development seeds 2100–2111 on exact 16-minute Azure F1 windows.
- All 12 mappings were checked against the simulator's selector. Setup checks caught two compatibility issues before any outcome run: the busy-state constant's module reference and F7 `Sim` storing queues as per-node/function deques rather than a `qcnt` matrix. Both were corrected without changing the registered pressure formula; the queue term is the length of the existing deque.
- Hand-computed pressure checks passed, the prior node-join freeze verified, and the fresh study directory had zero outcome cells. Full seed/window table: [[f7-node-join-bottleneck-gate]].

## [2026-12-02] result | Cluster-bottleneck gate for node-join conversion
- Completed all 36 frozen cells on seeds 2100–2111; all 12 triplets passed reserved trace, arrival, initial-layout, and service-draw checks. All 359,887 workflows completed.
- Gated node-join reduced mean paired per-trace P99 by 10.44% vs F7 (paired trace-bootstrap 95% CI 4.71%–16.71%), improving at least 1% on 9/12 traces with 100 conversions. The registered advance rule passed.
- Ungated node-join reduced mean P99 by 11.52% (95% CI 1.63%–21.35%) and improved on 8/12. Gating's incremental effect vs ungated was −4.05% (95% CI −14.18% to 5.76%), inconclusive. The gate passed 9,810/193,469 checks (5.1%); mean check time 0.216 ms.
- Gated policy had no P99 regressions vs F7; unguarded had one >5% regression. The preregistered protection comparison remains inconclusive because the unguarded arm had fewer than two severe regressions. No transformer was trained. Results and per-seed absolute P99: [[f7-node-join-bottleneck-gate-results]].

## [2026-12-02] preregister | Conversion replication and replays
- Registered a fresh 12-trace MapReduce training replication of F7, node-join and gated node-join, with 12 separate development validation traces to reserve from metadata only.
- At sampled rule-disagreement and agreement states, replay keep and each feasible local conversion from the same state and use a common gated continuation with moves and re-layout active. Measure task effects by function and donor, matched workflow gains and losses, full-cohort P99 and cross-host MB.
- Registered a training-derived tail-seconds target, trace-level resampling, matching and completion checks, frequency reporting and a simple-scorer gate before transformer training. Formal evaluation stays closed. No outcomes have been collected under this protocol.
- Protocol: [[f7-conversion-replication-replays]].

## [2026-12-02] partial implementation | Conversion replication and replays
- Reserved 12 training and 12 validation development seeds and windows using local metadata prefixes. All 24 exact simulator mappings passed; an additional scan of 1,225 files in `~/testbed-results` found no recorded conflicts. The bounded-prefix method does not prove complete historical window coverage and needs an audit before freeze.
- Added replay matching checks and exercised both valid records and intentionally mismatched prefixes, draws, completion counts and action counts. State capture, simulator interventions, end-to-end parity and the training replication remain to be implemented and run.

## [2026-12-02] preflight | Conversion capture and historical metadata
- Scanned 17,052 available local JSON files for seed and trace-window identifiers. Eight conservative potential window matches were checked by their row and offset within the same metadata object, with zero confirmed conflicts or read failures. Files without identifiers remain outside what this audit can establish.
- Implemented the observable-state capture and forced keep/donor replay hook, compressed request/task/transfer outputs, a per-state native parity control, and checks for prefixes, keyed draws, completed request IDs, invariants and feasibility. Replays use the same gated continuation and retain scheduled re-layout and moves.
- On the previously consumed seed 2100, captured F7 and node-join references reproduced stored event hashes and serialized successfully. The captured gated policy also reproduced its stored event hash, and forced keep and donor branches matched decision prefix, state, draws and request cohort. No fresh training outcomes were opened during preflight.

## [2026-12-02] launch | Conversion replication training split
- Froze the reservation, protocol and implementation source hashes after the reviewed metadata audit and preflight checks. Started the 36 registered training cells with four local workers; the first four cells reported active simulator heartbeats.
- The initial detached launch did not survive its execution environment; started the batch in a managed execution session and verified that workers began processing. Results and status are kept under the ignored local `results/host-network/f7-conversion-replays-v1/` directory.
- Formal evaluation and validation outcomes remain closed. The tail threshold is to be frozen only after all training cells pass the registered matching and completion checks.

## [2026-12-02] pre-outcome interruption | Extend conversion trace audit
- The first metadata audit missed compressed JSON and line-oriented JSON archives. Stopped the four active cells before any training outcome was saved and archived their statuses and the initial freeze under `results/host-network/f7-conversion-replays-v1/interrupted-before-archive-audit/`.
- Extended the identifier-only scan to `.json.gz`, `.jsonl` and `.jsonl.gz`. A first pass flagged the interrupted attempt's own status files as conflicts; the follow-up excludes this study's own output directory. Review the completed audit and re-freeze before restarting the same registered cells. The policy, sample, scenarios and decision thresholds have not changed.

## [2026-12-02] relaunch | Conversion replication training split
- Completed the expanded scan of 17,312 historical files. Eight conservative potential window matches were checked by row and offset within their metadata objects; there were zero confirmed conflicts and zero read failures.
- Re-froze the original reservation, protocol and implementation after the audit, then restarted the 36 training cells using four local workers. All four initial cells reported advancing simulator heartbeats. No interrupted-attempt outcomes were saved.
- Results and status are kept locally in `results/host-network/f7-conversion-replays-v1/`; validation and formal evaluation remain closed.

## [2026-12-02] results | Conversion replication and replays
- All 36 matched training replication cells and 379 replay branches completed; all 191 donor comparisons were produced with no recorded failures. Laptop results were merged after exact seed-2200 parity pilots; validation traces were not opened.
- The gated full-run rule reduced paired P99 by 5.18% on average (trace-bootstrap 95% CI 1.23%–11.15%), but only 6/12 traces reached the preregistered 1% improvement, failing the 8/12 gate.
- Among the 94 sampled states, only one had a donor with both positive threshold-excess savings and at least 1% P99 reduction. The representative sample recorded keep for the gate in all states despite full-run conversions; do not treat its weighted selected-rule estimate as valid. Stop before transformer training; any follow-up requires a fresh registration sampling actual accepted conversions.
- Mechanism check: function-2 queue-wait P99 and total moves fell in all 12 gated runs. Across traces, workflow-P99 reduction was strongly associated with queue-P99 reduction (Pearson r=0.973; 0.936 excluding seed 2211) and move reduction (r=0.941; 0.888 excluding seed 2211). Seed 2211 showed 0.994 s→0.313 s function-2 queue P99 and 582→246 total moves; seed 2202 improved queue P99 slightly but had worse workflow P99. Treat this as a likely pathway, not a causal decomposition; replay sampling missed the actual accepted conversions.
## [2026-12-02] diagnostic | accepted F7 conversion replays
- Registered a descriptive follow-up on consumed MapReduce training traces: [[f7-accepted-conversion-replays]].
- The experiment reconstructs each accepted gated conversion, forces keep at that one decision, and follows all affected workflows through later moves and scheduled re-layouts. Reserved validation traces remain closed.

## [2026-12-03] results | accepted F7 conversion replays
- Completed all 99 same-state accepted-conversion versus keep branches across 12 consumed training traces, plus 14 fixed time/node group controls, two exact all-keep parity controls and two replacement-timing checks. All outcome traces remain descriptive; held-out and reserved validation traces stayed closed.
- Individual conversions mostly substitute for one another: 10 lowered full-run P99, 7 raised it, 82 tied; 98/99 keep branches later made the same total number of conversions. Target replica advantage was reset by the next re-layout in all 99 pairs.
- Group controls locate a joint node-and-timing effect: seed 2211's early node-1/7 group gave P99 1.399 s versus F7 2.159 s; the same node group during seed 2202's middle interval reproduced a small regression (2.633 s versus 2.610 s). Retention beyond re-layout remains untested. Full evidence: [[f7-accepted-conversion-replays]].


## [2026-12-03] cleanup | Superseded conversion replay branches
- Removed 570 raw branch files (3.80 GB) from `results/host-network/f7-conversion-replays-v1/replays`; the earlier sampling missed accepted gate decisions and was superseded by the accepted-conversion study.
- Kept the summarized findings, source captures, current paired replays, validation data, and the file/size manifest.
- Retained `results/lambda_gate0`: its documented sensitivity finding informed the later lambda tuning study.

## [2026-12-03] run | Cooldown reset after re-layout
- Registered the descriptive follow-up in [[f7-relayout-retention-replay]] before freezing the source and running six matched reset cells.
- Documented matched results and limits in [[f7-cooldown-reset-results]]; reserved evaluation traces were not opened.

## [2026-12-03] run | Fresh cooldown reset development comparison
- Reserved and metadata-audited six fresh MapReduce development traces, froze sources and ran all 18 registered cells.
- Recorded the paired workflow and donor-queue findings in [[f7-cooldown-reset-fresh-results]]; the prespecified trace-count gate did not pass.

## [2026-12-03] run | Diagnose cooldown reset gains
- Registered two outcome-selected single-reset replays in [[f7-single-cooldown-reset-replay]] and verified controls, intervention state and complete paired cohorts.
- Recorded conditional gains, individual harms, timing and candidate signals in [[f7-cooldown-reset-gain-diagnosis]]; reserved evaluation traces stayed closed.

## [2026-12-03] run | Cross-workflow reset and scorer
- Registered and froze [[f7-reset-cross-workflow-scorer]], reserved and audited 12 fresh development windows, and completed 36 full runs plus six matched decision replays.
- Recorded workload-specific results, no-ops, donor and workflow effects, and scorer limits in [[f7-reset-cross-workflow-results]]; formal evaluation traces stayed closed.

## [2026-12-03] plan | Cross-workflow F7 replica actions
- Registered [[f7-replica-action-opportunity]] before reserving traces or inspecting new outcomes. The study compares one-replica add, remove, move and retain actions at scheduled re-layouts and between re-layouts across four workflows.
- Reserved 12 development traces after a metadata-only scan of 17,728 archived records. Seeds 2318–2329 cover three traces each for ML, MapReduce, Video and ExCamera; no evaluation manifest was created or opened.
- Added the metadata-only reservation entry point in `testbed/diag/reserve_f7_replica_actions.py`. Formal evaluation remains closed.

## [2026-12-03] parity | Cross-workflow F7 replica-action runner
- Implemented deterministic state capture, feasible one-replica candidates, matched replays, per-workflow outcomes, endpoint queue-wait summaries, 45-minute cell limits and 30-second heartbeats in `testbed/diag/f7_replica_action_study.py`.
- Candidate feasibility, action ordering, deduplication and repeatability checks passed. Wiki lint reports zero issues.
- Froze the registration and 20 source/input hashes before the parity pilot. On reserved ML seed 2318, instrumented F7 matched plain F7, the no-change replay matched the capture, and one feasible remove alternative matched the event prefix, state signature, arrivals and keyed service draws. All 80,371 measured workflows completed in both branches and simulator invariants passed.
- The pilot remains separate from the registered sample. No formal evaluation traces were opened.

## [2026-12-03] parity | Request-order gate correction
- The first grid attempt stopped on its native replay because the gate compared request logs by list position. The event hash, aggregate metrics and all request outcomes keyed by request ID were identical; only tied completion callback order differed.
- Changed parity to compare the complete outcome tuple by request ID and reject duplicate IDs. Three focused checks pass, and the frozen ML seed 2318 pilot again matches plain F7, native replay and the matched alternative prefix/service draws.
- Preserved the failed attempt and prior freeze under `results/host-network/f7-replica-actions-v1/attempts/parity-ordering-fix/`; created a new freeze before restarting the registered grid. The failed attempt produced no comparison result. Formal evaluation traces remain closed.

## [2026-12-03] parity | Alternative-branch arrival matching
- The next attempt stopped before saving a comparison branch because its arrival check also compared completion-ordered log lists. Alternatives can change completion order while preserving each request's identity and arrival.
- Changed the check to compare request-ID-to-arrival mappings, reject duplicate IDs, and added coverage for reordered completions and changed arrivals. All six focused checks pass.
- Preserved this partial attempt under `results/host-network/f7-replica-actions-v1/attempts/completion-order-fix/`, re-froze the runner and reran the seed-2318 parity pilot. Plain/captured F7 and native replay match; the alternative matches the captured decision state, task draws and per-request arrivals. No formal evaluation traces were opened.

## [2026-12-03] analysis | Cross-workflow F7 replica actions
- Verified all 12 reserved traces, 48 sampled states and 144 expected branch files; all traces completed with 12/12 replay branches and the frozen-source check passes. The collector copied all six laptop traces to the hub.
- Wrote the preregistered P99 and candidate-coverage results to [[f7-replica-action-results]], with per-branch and candidate-audit CSVs generated by `output/data-analysis/summarize_f7_replica_actions.py`.
- The advancement rule did not pass: material wins appeared in only one ML trace and one Video trace; Video also had material harms, ExCamera had one harm, and MapReduce had none. All 96 evaluated alternatives were removals; add/move had no feasible candidate, while 19 feasible retain candidates were not selected under the frozen two-alternative ordering. No transformer was trained and evaluation traces stayed closed.

## [2026-12-04] query | Timing and donor-exchange coverage of F7 replica actions
- Added [[f7-replica-action-timing-audit]] using the 12 completed training traces. Checked the full-cohort P99 against the observed request times and matched alternate workflows by ID and arrival.
- Corrected the descriptive feasibility list in the registered summary to count eligible traces independently of P99 wins. All four workflows meet the feasibility minimum, and none meet the repeated-win minimum. The advancement decision is unchanged.
## [2026-12-04] preregister | F7 local donor-to-queue exchange
- Defined full-trace decision scanning using local queues, incoming tasks and unfinished upstream work.
- Registered three matched branches at sampled opportunity and ordinary queued states: keep F7, remove one idle donor, and convert that same donor to the queued function on the same node. Training traces only; evaluation stays closed.
- The first parity pilot passed on seed 2330, but its queued-plus-idle definition found no ordinary control states. Excluded that seed and its pilot outcomes from the follow-up.

## [2026-12-04] preregister | F7 exchange study with anticipatory controls
- Registered ordinary controls as decision states with no local queue but visible incoming or unfinished-upstream work at a node. Captures retain local queues, incoming tasks and unfinished upstream work throughout the trace.
- Reserved a new, disjoint training set and froze the corrected capture/replay sources before running its pilot.
- Before full outcomes, specified the material P99 threshold as at least 1% relative to keep-F7, using the previous registered screen's threshold. The seed-2344 run is a parity pilot and excluded from reported outcomes.

## [2026-12-04] run | F7 local donor-to-queue exchange v2
- Replaced the pilot-only ML seed 2344 with seed 2359 using metadata-only seed/window checks; the outcome reservation now has three traces per workflow. Preserved the pilot and intermediate freezes for audit.
- Froze 265 source and input files. The 4.45 MB run bundle verified from a clean workspace before launch; no evaluation traces were opened.
- Distributed complete traces across edge-1, edge-2 and edge-3. Edge-4 was unreachable and received no job. The first status check showed the three ML traces active with 3/15, 2/21 and 1/18 replay branches recorded; the other nine traces were pending, with no reported failures.

## [2026-12-04] correction | F7 exchange capture and rerun
- The first v2 batch reached terminal status with 9 traces complete and 3 ExCamera traces failed. Inspection found `req.plan` is a task-to-node mapping; the snapshot had serialized its task keys as node IDs. This could misplace unfinished-upstream counts in every workflow, so the first batch is preserved and excluded from registered analysis.
- Added task-order node serialization and a regression check using a 16-task mapping; the focused test file passes 7/7 checks. Reserved 12 fresh training traces by metadata-only scanning, preserving held-out seeds 7–10, then froze the corrected sources and protocol.
- A staging command initially invoked the old runner; verification blocked launch and no outcomes were generated. Corrected the path, refreshed the freeze, and launched the corrected batch across edge-2 and edge-3. Initial status: two ML traces running, ten traces queued, no failures.

## [2026-12-04] analysis | Corrected F7 local exchange screen
- Reconnected to edge-2, verified all 12 fresh traces complete (0 unfinished), and collected outputs from edge-2 and edge-3.
- Audited 89 sampled states and 267 branches; 12/12 captures have valid node-indexed upstream matrices. The registered advancement rule was not met: no workflow has material conversion wins against both keep-F7 and removal on at least two traces.
- Wrote opportunity counts, P99 and cross-host MB/completion results, trace examples and the paired-location follow-up rationale to [[f7-replica-exchange-study-v2-corrected-results]]. No transformer training or formal evaluation was started.

## [2026-12-04] preregister | F7 paired-location replay
- Registered a fresh same-state four-branch test: keep, each of two local conversions alone, and both together.
- Fixed ExCamera's `encode`→`rebase` direction and MapReduce's `shuffle` recipient before selecting fresh traces; donor and location choices use only decision-time pressure and feasibility.
- The run is training-only, uses four fresh metadata-reserved traces per workload, and leaves held-out/evaluation traces closed. Full protocol: [[f7-paired-location-replay]].

## [2026-12-04] analysis | F7 paired-location replay
- Completed 7 eligible traces and retained one ExCamera no-pair trace; all 28 full branches passed same-state/cohort checks and native replay parity.
- Neither ExCamera nor MapReduce met the registered repeatability threshold; A+B did not beat the better single conversion by 1% on any trace.
- Wrote trace-level P99 and cross-host MB/completion results to [[f7-paired-location-replay-results]] and `output/data-analysis/f7-paired-location-replay.csv`. No transformer training or evaluation runs were started.

## [2026-12-04] analysis | Gated-policy P99 evidence
- Compared all original 12 matched MapReduce traces by workflow P99, per-function queue tails, moves and conversion counts; saved the derived table in `output/data-analysis/f7-gated-twelve-trace-analysis.csv`.
- Documented instrumentation limits and kept the later 12-trace replication and exploratory grouped interventions distinct in [[f7-gated-twelve-trace-analysis]]. No new runs or evaluation traces were opened.

## [2026-12-04] preregister | Gated-policy trajectory capture
- Registered four fresh matched MapReduce development traces, full-cohort trajectory instrumentation and arm-specific uninstrumented parity controls in [[f7-gated-trajectory-capture]].
- The study is descriptive; future burst and final-tail information are outcomes, and a signal's action-ranking value requires a subsequent disjoint comparison.

## [2026-12-04] analysis | Gated-policy trajectory capture
- Completed four fresh MapReduce trace pairs; all eight instrumented arms reproduced their uninstrumented metrics and event hashes, and matched cohorts, arrivals, initial layouts and service-draw hashes across arms.
- Wrote matched P99, slow-workflow stage and node, accepted-conversion and donor-pressure observations to [[f7-gated-trajectory-results]]. No validation or held-out trace was opened and no model was trained.

## [2026-12-04] preregister | Frozen local-conversion scorer
- Registered a fixed score combining recipient/donor work, cold-start and time to the next re-layout, with fresh matched keep-versus-convert replays and explicit tie/stop criteria: [[f7-conversion-simple-scorer]].

## [2026-12-04] analysis | Frozen local-conversion scorer
- Completed four fresh traces and 16 matched action comparisons, each with a native parity control; source freeze and complete request cohorts verified.
- The registered advance rule failed: 13 ties, 2 material wins, 1 harm; the score ranked one of three non-ties correctly. Documented the sign-only timing limitation and whole-workflow trade-offs in [[f7-conversion-simple-scorer-results]]. No transformer was trained and evaluation traces stayed closed.

## [2026-12-04] diagnostic | Three material conversion cases
- Registered outcome-selected reconstruction of the three material training states with same-prefix, stored-metric and full-cohort checks in [[f7-conversion-three-case-diagnosis]]. No new policy or evaluation trace is used.
- Reconstructed all three forced branches with matching stored P99 and cohort outcomes. Later action sequences and layout snapshots diverged in the two largest effects; recorded tail-cohort and donor evidence, and distinguished the nominal re-layout deadline from actual callback timing. No comparator was tuned.

## [2026-12-04] preregister | Timing-aware F7 replica conversion
- Registered a fresh metadata-only MapReduce development split, an explicit minimum-useful-lifetime and pressure-benefit rule, matched keep/convert replays, and a conditional short-sequence stage in [[f7-timing-aware-conversion]].
- The rule replaces scenario-rate demand with a frozen, past-only planned-arrival estimate shrunk toward the configured rate; actual re-layout callback times remain outcomes. Formal evaluation remains closed.

## [2026-12-04] amendment | Timing-aware conversion signal
- Before freezing or opening outcomes, refined the recent-demand feature to count distinct tasks when they first become ready at their actual queued node; the separate unfinished-work term already includes tasks still blocked on upstream dependencies. Updated the preregistration and tests accordingly.
- Revalidated all eight reserved scenario windows against their seed-derived Azure rows and offsets. The metadata scan and window check opened no outcome metrics; the four formal evaluation seeds remain closed.

## [2026-12-04] measurement fix | Timing-aware conversion preflight
- The first launch was rejected before scenario construction because an inherited replay helper validated only its earlier study identifier. Zero simulation runs started and no outcome files were written; all four refusal records and the superseded pre-outcome freeze were preserved under the ignored results directory.
- Updated the adapter to supply the new reservation reader explicitly; focused boundary/history tests pass. No trace or state was substituted.

## [2026-12-04] measurement fix | Capture installer binding
- A second launch failed before the simulator event loop because the adapter called the capture installer through the module attribute it had just replaced, causing recursion. All four failure records were preserved as preflight attempt 2; no simulator event loop or outcome file was produced.
- Bound the original installer before monkeypatching, reran the focused tests, and refreshed the pre-outcome source freeze. Reserved windows are unchanged.

## [2026-12-04] measurement fix | Transfer-only logging cost
- Stopped the first reserved trace capture at simulated t=497.69/1560 s after identifying that container-time integration, not required by the registration, scans every instance on every event. The partial status and heartbeat are preserved as preflight attempt 3; no complete result or replay was written and no state was substituted.
- Changed only the measurement path to retain same-host/cross-host transfer totals while skipping container-time integration. This does not change policy decisions; event-hash and metrics parity remain mandatory. Focused tests pass and the implementation was re-frozen before restarting the same seed.

## [2026-12-04] measurement fix | Capture result packaging
- The reserved seed's simulator pass reached result packaging, where the inherited wrapper expected `recorder.selected`; the custom recorder exposed the same mapping only as `samples`. The run failed before its capture artifact was saved. Preserved the failed status and heartbeat as preflight attempt 4; the original seed remains assigned and no replacement trace was chosen.
- Added the compatibility alias and a regression test, then refreshed the pre-outcome source freeze. The next attempt uses the same reserved trace.

## [2026-12-04] measurement fix | Non-finite layout diagnostic
- Strict JSON rejected a non-finite value in an additional scheduled-layout `switch_log` snapshot after the simulator pass. The base result writer already sanitizes these diagnostic fields; the extra snapshot had not. Preserved the failed status and partial compressed capture as preflight attempt 5; no outcome was accepted and the same reserved trace remains in use.
- Applied the existing recursive safe-value conversion to this diagnostic and added a regression test. Focused tests pass; refreshed the source freeze before retrying.

## [2026-12-04] measurement fix | Paired replay summary
- The first keep/convert replay pair completed its matched replay checks and both branch files were saved, but summary generation stopped because the workflow-wait helper indexed a simulator `Scenario` object as a dictionary. No pair summary or study conclusion was produced.
- Updated the helper to support the actual model objects, added a regression test, and made resumption validate and reuse only complete saved branch pairs. The sampling rule, score, action thresholds and reserved traces are unchanged; the original failed status and artifacts are retained.

## [2026-12-06] result | Timing-aware conversion Stage 2
- Completed the four registered MapReduce traces and 28 matched keep/convert pairs; recorded per-trace P99, pair outcomes and the preregistered gate in [[f7-timing-aware-conversion]].
- The Stage-3 gate failed: 20/28 pairs were ties, but only 2/20 ties (10%) had a near-immediate same-node/same-recipient replacement (required ≥50%). Kept the four reserved sequence-test traces closed and stopped before transformer training.
- After the attached long-run session ended without a saved simulator exception, added 30 s status heartbeats and per-branch atomic checkpoints so a resumed pair reuses any completed branch. Focused runner tests pass; the registered policy, thresholds, trace reservations and outcome definitions are unchanged.

## [2026-12-06] diagnosis | Timing-aware conversion on seed 2390
- Reconstructed original F7 on all four consumed MapReduce seeds, matched stored hashes and metrics, and paired workflow and stage timings by request ID in [[f7-timing-aware-conversion-results]].
- Moved the previously appended outcome write-up to this results page and restored the registered protocol to its frozen SHA-256. The registered stop decision stands.

## [2026-12-06] diagnosis | Recipient and donor pressure signals
- Compared eight saved material conversion states using queued shuffle workflows, map-branch progress, active joins, donor-stage backlog and time to nominal re-layout. Added the descriptive table and reproducible summary CSV to [[f7-timing-aware-conversion-results]].
- The signals distinguish some contrasting cases with similar queue counts, but not all low-queue wins and harms. The eight states are descriptive and do not justify a learned threshold or model.
- Parser audit found that planned future locations must be read from `plan`, and task-trace task IDs are in the third field. Regenerated the feature table over all 28 saved strata and added a past-only map completion plus transfer estimate. Earlier feature counts from this post-hoc script are superseded; the registered study results and stop decision are unchanged.

## [2026-12-06] preregister | Shuffle-convergence early warning
- Registered a fresh four-trace MapReduce validation of decision-time recipient convergence and donor pressure, with the F7 conversion hook forced to `keep` throughout.
- Reserved trace windows from result and reservation identifiers only; the fixed sampling strata, past-only residual/transfer estimate, parity gate and advance thresholds are recorded in [[f7-shuffle-convergence-early-warning]]. No conversion choice or transformer training is part of this study.

## [2026-12-06] result | Shuffle-convergence early warning
- Completed observer-only validation on reserved seeds 2400–2403; all four matched native F7 exactly and completed all requests.
- Recipient forecasts were 26/26 positive; donor precision was 150/271 (55.4%), below the registered 70% gate. All 121 donor false positives started elsewhere without a logged request-mover relocation; the capture does not distinguish late-binding from re-layout destination changes.
- Applied the preregistered stop decision. No conversions or transformer training; results and interpretation are in [[f7-shuffle-convergence-early-warning-results]].

## [2026-12-06] diagnostic | F7 destination lineage for shuffle forecasts
- Replayed only consumed seeds 2400–2403 and captured each forecast task's live plan/assignment at the exact callback, plus later late-binding, re-layout, reroute, move, and start events.
- All four replays matched stored event and service-draw hashes and completed their request cohorts. For 271 unique donor task/candidate pairs, 121 were redirected by late binding before start; 150 started at the candidate. All 26 recipient pairs started at the candidate. No sampled destination change was attributed to re-layout, mover, or no-replica reroute. Documented the saved active-snapshot plan mismatch separately in [[f7-shuffle-destination-audit]].

## [2026-12-06] preregister | Route-aware F7 shuffle-demand forecast
- Registered a new observer-only MapReduce validation that previews F7's late-binding destination from decision-time state, measures demand at that predicted route, and enforces exact callback-time task/node consistency before accepting any new outcome.
- The four fresh windows will be selected from metadata only; no new outcomes have been opened. Protocol: [[f7-shuffle-route-aware-preregistration]].

## [2026-12-06] amendment | Route-aware F7 destination capture
- Audited the active F7 configuration before opening reserved outcomes: `late_bind=True`, `join_bind=False`. The amended protocol previews the native single-parent late-bind rule and treats multi-parent tasks as retaining their arrival-time plan; later re-layout, move, and no-replica reroute changes are recorded as outcomes.
- Implemented the side-effect-free route preview and same-callback consistency gate. The preview is being checked against consumed seed 2400 before the four reserved traces are opened.

## [2026-12-06] result | Route-aware F7 shuffle-demand forecast
- Passed the consumed-seed parity gate after fixing plan-mapping handling; focused preview checks passed. Ran all four frozen traces 2405–2408 with exact native-observer parity and complete request cohorts.
- The late-bind preview matched 210/296 choices (70.9%) and F7 changed the arrival-plan route in 101/296. Multi-parent plans were unchanged through first start in 29/29 sampled tasks; no sampled re-layout, request-move, or no-replica reroute changed a destination before start.
- Early warning predicted before the next nominal re-layout for every sampled recipient and donor task. Although the numeric accuracy thresholds passed, the signal had no negative predictions and could not distinguish when to act from when to keep. Stopped before an action-value experiment or transformer training; results: [[f7-shuffle-route-aware-results]].

## [2026-12-06] diagnosis | Recipient benefit and donor cost in saved conversion replays
- Calculated decision-time recipient and donor pressure changes for all 28 saved keep/convert states, joined them to distinct queued/near-ready workflow counts, and compared the net estimate with paired full-run P99 outcomes.
- The estimate ranked a material win above a harm in 5/15 cross-outcome pairs (33%). Without seed 2390 there were two wins, no harms and 18 ties, so ranking could not be assessed outside the motivating trace. Recorded the full table and limitations in [[f7-timing-aware-conversion-results]]; machine-readable rows and reproduction script are under `output/data-analysis/f7-timing-aware-conversion/`.
- This is a descriptive reanalysis of consumed outcomes; no decision threshold, policy, or fresh evaluation was selected.

## [2026-12-06] analysis | Streamed conversion task starts and tail membership
- Streamed task and request records from all 56 saved keep/convert branch files for the 28 matched states; compared captured-state start estimates with observed branch starts and node consistency, then counted crossings of each keep-branch P99 cutoff.
- Across recipient task-state observations, 73/211 started earlier under conversion (mean paired start shift −0.091 s); donor starts were nearly unchanged on average. P99 remained 5 material wins, 3 harms and 20 ties; without seed 2390, 2 wins, 0 harms and 18 ties.
- Tail-crossing counts are repeated state-pair observations, not unique workflows. Documented estimator and routing limits and saved row-level CSV plus streaming script in [[f7-timing-aware-conversion-results]]. No new runs or transformer training.

## [2026-12-06] preregister | F7 task move versus local conversion
- Registered a matched MapReduce/HOST-1 study at F7's existing 4-second mover callback, comparing native F7, one queued-task move to an existing same-host or cross-host replica, and one feasible local donor conversion. The protocol is [[f7-task-move-vs-convert]].
- The consumed seed-2388/2390 workflow timeline table remains descriptive and is the Stage-1 evidence; it does not select or tune the new action scorer. Fresh traces are reserved from identifiers only, with a consumed-trace parity pilot before any fresh outcomes.
- No fresh trace outcomes have been opened. Formal evaluation remains closed.

## [2026-12-06] measurement amendment | Native-equivalent parity control
- The first consumed-trace pilot passed native-versus-instrumented metrics and event-hash parity, but its explicit native-equivalent action could not be selected because none of the four sampled states was moved by native F7.
- Updated only the pilot-control selector to use any callback state where native F7 actually moves a task. Preserved the failed attempt and heartbeat. The fresh sample, action scorer, reservation, and outcome rules are unchanged; no fresh outcomes were opened.
- Wrote a new source freeze that references the original freeze by hash. The amended protocol is documented in [[f7-task-move-vs-convert]].

## [2026-12-06] measurement amendment | F7 solution-application hook
- Code inspection showed that frozen7 does not use `O3SimAdjuster.rebalance_step` for its native request moves. The actual task destinations are returned in `Sol.rnode` by `inner.run` and applied by `Sim.apply_solution`.
- Updated capture and intervention to operate on that returned solution immediately before application. A task move now changes one `rnode` entry and is applied by the normal simulator path; conversion exchanges one named idle donor locally and carries the same count delta through the F7 solution.
- The previous two consumed pilot attempts are retained as measurement failures. The reserved Stage-4 traces remain unopened. A fresh pre-outcome source freeze will be created only after focused tests and wiki lint pass.

## [2026-12-06] measurement amendment | Exact F7 route-map capture
- The v3 parity pilot again failed to select a native-moved task. A consumed-seed probe confirmed that the ordinary MV-4 route exists in `Sol.rnode` before `Sim.apply_solution`; the queue traversal used by the sampler failed to recover that task reliably.
- Updated capture to index the exact route map by request/task IDs at `Sim.apply_solution` entry, and apply the one-action intervention to that same solution. The probe stopped at its first move and opened no full-run outcome.
- Preserved the failed v3 pilot as a measurement issue in `results/host-network/f7-task-move-v1/parity-pilot-attempt3.json`. The reserved traces remain sealed; v4 still requires focused checks, a source freeze, and consumed-seed parity.

## [2026-12-07] measurement amendment | Donor-instance identity in matched replays
- The v4 observer captures completed on reserved seeds 2409, 2410, 2411 and 2413; the first cross-host move branch completed on each. All four conversion branches failed because `Sim.Instance.token` is not unique (each instance had token 0), so a token lookup could return a busy instance instead of the selected idle donor. The failed artifacts are preserved; their performance metrics were not inspected.
- Added v5 replay code that re-resolves the donor with the same deterministic donor rule at the matched callback, records its list index, and keeps outputs under a separate versioned path. Also corrected mover-pass reporting to derive from saved pass records. The action rule, candidate score, strata and reserved traces are unchanged. Stage-5 conditional and formal-evaluation traces remain sealed.
- Focused validation, v5 freeze, and a consumed-trace pilot are required before rerunning Stage 4. Protocol: [[f7-task-move-vs-convert]].

## [2026-12-07] result | F7 task move versus local conversion Stage 4
- Completed the v5 parity-checked matched replay on four reserved MapReduce development traces: 4/4 captures, 16 sampled states, 32/32 branches, all full cohorts completed. V4 branches with failed donor identity resolution remain preserved and excluded.
- Cross-host task moves yielded 0 material P99 wins, 0 harms and 16 ties. Local conversion yielded 2 wins, 0 harms and 14 ties; both wins were in one seed-2409 Map-to-shuffle burst. The two cases had lower shuffle waits and fewer later moves, but slightly higher cross-host MB/completion and a 0.703 s largest individual workflow loss.
- Applied the preregistered gate: no move-policy wins across traces, so stop before Stage 5 and keep its conditional traces closed. Full results and limitations: [[f7-task-move-vs-convert-results]].

## [2026-12-07] analysis | Saved HOST-1 placement locality audit
- Audited the four-workload Graph–Set sensitivity runs, F7 placement-headroom search, Video placement studies, and ExCamera candidate bank without opening fresh outcomes or training.
- Across 18 condition/seed pairs per workload from two seeds, Graph–Set mean cross-host MB/completion rose in all four workloads. Four ML pairs had at least 10% less traffic with no P99 increase. The consumed ExCamera bank had no candidate meeting the fixed 10% traffic-reduction threshold within 0%, 2%, or 5% P99 tolerance.
- Decision: insufficient saved data to determine whether a frozen scorer can select recurring useful placements. Documented missing candidate, no-op, feature-lineage and placement-lifetime fields in [[f7-placement-locality-bounded-analysis]].

## [2026-12-07] diagnosis | ML locality contrast on seeds 447 and 448
- Inspected saved F7 and Graph–Set per-re-layout records across capped/uncapped 0.5-load and cold-start conditions. Graph–Set layouts differed at all 16 entries, while its feasible replica count was short by one at 14/16 decisions on seed 447 and 16/16 on seed 448.
- Seed 447 reduced cross-host MB/completion in four qualifying sensitivity cells, with overlapping capped/cold-start variants; seed 448 increased it in every inspected condition. Move and relocation totals also differed, especially under uncapped load.
- The saved comparison changes realized counts as well as layouts, so it cannot isolate placement as the cause. Added per-condition deltas and this confound to [[f7-placement-locality-bounded-analysis]]. No new outcomes or training.
## [2026-12-07] preregistration | Count-matched ML placement
- Initially registered 18 reused-seed ML cells (seeds 447–448, nine saved sensitivity settings) before running the controlled comparison.
- F7's saved realized per-function counts and re-layout times are the fixed offline control; F7 router, mover, lifecycle and other behavior remain common.
- Exact saved-F7 parity, exact count/time matching, feasibility and request-cohort identity are stop gates. No held-out seeds or training are involved.
- Protocol: [[hsp-count-matched-ml-placement]]

## [2026-12-07] result | Count-matched ML placement
- Four focal capped/uncapped ρ=0.5 pairs completed with exact F7 parity and exact per-function count/time matches; all candidate layouts were feasible and distinct.
- P99 and cross-host MB/completion worsened in all four candidate pairs; each run had one feasible-packer fallback at its first re-layout. Remaining unrelated cells were stopped after the focal set; a ρ=0.7 F7-only control replay was interrupted before the candidate arm.
- The scope was narrowed after observing the four focal pairs, so record the result as exploratory, not confirmatory. Full evidence and limits: [[hsp-count-matched-ml-placement]].
## [2026-12-07] preregistration | Feasible placement action interface
- Registered a saved-state feasibility and action-coverage audit of no-change, single-replica moves and exchanges on the consumed ML 447–448 traces, capped and uncapped ρ=0.5. No training or new outcomes.
- Protocol: [[count-matched-action-interface]].

## [2026-12-07] result | Feasible placement action interface
- All 64 saved states offered a feasible alternative; distinct actions including keep ranged from 55 to 64 per state, with no count or capacity violations. This establishes coverage only.
- Audit and limitations: [[count-matched-action-interface]].
## [2026-12-07] preregistration | Matched placement action replay
- Registered four fresh ML development traces and a fixed keep/move/swap bank at the first measured re-layout. A ≥1% P99 gain on at least three of four traces is required to proceed; best-of-bank is hindsight.
- Require matching decision prefix and a native F7 parity gate; protocol: [[count-matched-action-replay]].

## [2026-12-07] result | Matched placement action replay
- Four traces completed and native keep-branch parity passed; each offered two swaps and no feasible single move. None achieved the 1% P99 gain threshold.
- The first pass lacked an accepted-target capture. A repeated pass confirmed each proposed target passed the controller gates unchanged and reproduced each branch event hash. The preregistered headroom gate fails; stop this one-swap neighborhood. See [[count-matched-action-replay]].

## [2026-12-07] preregistration | Bounded Graph–Set DRL router
- Registered a MapReduce-only pilot: verify zero-head parity, train a Graph–Set actor-critic with PPO on three metadata-reserved training traces, then compare once on three separate development traces.
- Advance only if DRL lowers paired P99 by the registered margin, remains within the registered F7 range, and stays within the request-move limits. Held-out seeds 7–10 remain excluded.
- Protocol: [[drl-graph-set-router]].

## [2026-12-07] result | Graph–Set DRL router parity gate
- Metadata-only reservation chose training seeds 4000–4002 and separate development-check seeds 4003–4005. No development outcomes were read.
- Zero-output Graph–Set routing matched every completion-time decision and the complete event hash on both ML and MapReduce seed 1307. The registered parity gate passed; no training or development-check run has started yet.
- Full per-run records: ignored `results/host-network/drl-graph-set-router-v1/parity/`.

## [2026-12-07] result | Frozen Graph–Set DRL router development check
- Training on MapReduce seeds 4000–4002 completed; checkpoint and freeze hashes were verified before opening development seeds 4003–4005. Held-out seeds 7–10 remained closed.
- All nine paired development runs completed with matching arrivals, initial layouts and completed request cohorts. DRL's geometric-mean P99 was 0.9962× completion-time (below the required 0.97× gain threshold), 1.0115× F7; moves were 1.0423× completion-time. The registered decision is STOP.
- Results and per-seed absolute mean/P50/P99: [[drl-graph-set-router-results]]. The development split is consumed and must not be used for tuning.

## [2026-12-07] audit | F7 placement locality saved-data update
- Integrated the 12-trace ExCamera P99-only validation: candidate headroom passed on 5/12 (registered gate 8/12), frozen scorer pooled P99 gain was 0.26% with a bootstrap interval spanning zero, and cross-host MB/workflow was effectively unchanged as a diagnostic. Stop this registered candidate neighborhood.
- Added fresh matched ML swap results (no ≥1% P99 gain on four traces), adverse reused-seed count-matched ML results, no-op/candidate-label counts, and the decision-time feature provenance audit. Kept broad sensitivity feature lineage marked unverified where records do not permit checking it.
- Overall decision remains insufficient saved candidate-level evidence for all four workloads; no new outcomes or training were run. Updated [[f7-placement-locality-bounded-analysis]].

## [2026-12-07] audit | Archived Video and MapReduce candidate branches
- Located the omitted `results/host-network/joint-candidate-pilot/`: 18 captured states and 46 complete alternatives across Video/MapReduce, seeds 421–423. Verified the replay prefix guard, original F7 controls, arrivals, completion cohorts and paired P99 calculations; no candidate was an F7-layout no-op.
- Extracted raw paired metrics to `output/data-analysis/host1-video-mapreduce-paired-p99.csv`; corrected the prior audit statement that these candidate-level branches were absent. P99 remains descriptive because the pilot registered traffic reduction with a ±2% mean/P99 guard, not P99-only optimization.
- No fresh outcomes or training were run. Updated [[f7-placement-locality-bounded-analysis]].

## [2026-12-07] preregister | Fresh HOST-1 locality-scoring comparison
- Reserved development seeds 434–439 for MapReduce primary and Video replication at low/medium/high demand using metadata-only filenames and reservation/manifest seed fields; formal seeds 7–10 remain closed.
- Froze candidate generation, feature-only and Graph–Set scorer artifacts by SHA256. Registered cross-host MB/completed workflow as the objective and full-run P99 ≤2% over matched F7 as the hard guard; no outcomes were opened and no runs/training launched.
- Full protocol and stop/advance rules: [[host1-locality-fresh-comparison]]. Reservation record: `results/host-network/host1-locality-fresh-comparison-v1/trace-reservation.json`.

## [2026-12-07] result | Fresh HOST-1 locality-scoring comparison stopped
- Ran 30 of 36 reserved development cells on the hub after the other laptops returned `No route to host`; all completed cells passed captured-prefix, arrival and matched-cohort checks. The first MapReduce cell had 7,557/7,557 completed requests in all arms.
- Stopped at Video seed 438 low demand when the frozen candidate generator raised `Insufficient overlap gain` during post-solve validation. Five later cells were not launched; no replacement, generator repair or further outcome analysis was performed.
- Preserved partial cells and wrote `results/host-network/host1-locality-fresh-comparison-v1/run-status.json`. The registered pooled comparison is incomplete; formal seeds 7–10 remained closed and no training/tuning occurred. See [[host1-locality-fresh-comparison]].

## [2026-12-07] preregister | Corrected HOST-1 locality-scoring comparison
- Registered a separate v2 study that rejects and records solver candidates failing the overlap postcondition while retaining F7 as the explicit control; no relaxed thresholds or trace substitutions.
- Metadata-only scan of result filenames and reservation/manifest seed fields under `results/` and `~/testbed-results/` reserved seeds 450–455 for MapReduce and Video at low/medium/high demand. Seeds 434–439 and 440–448 are excluded; held-out seeds 7–10 remain closed.
- Froze the scorer checkpoints, candidate generator, runner, HOST-1 model and simulator/F7 inputs by SHA-256. No v2 outcome run or training has started. Protocol: [[host1-locality-fresh-comparison-v2]].

## [2026-12-08] result | Corrected HOST-1 locality-scoring comparison
- All 36 cells completed on the hub, with 77 deduplicated full runs and no integrity failures. The postcondition-rejection path was not triggered; 27 solver attempts fell back without producing a candidate.
- MapReduce feature-only retained F7 in all cells; Graph–Set changed every layout but did not reduce cross-host MB/completion and violated the P99 guard once. Video effects were mixed, with one guard violation per scorer. Six-seed paired intervals did not establish traffic reductions.
- Applied the registered decision: stop this candidate/scoring family. Raw results and analysis are saved with the v2 reservation; no retraining or formal-seed use. See [[host1-locality-fresh-comparison-v2]].

## [2026-12-08] query | Routing-aware HOST-1 candidate coverage
- Compared saved v2 candidate-bank coverage and guarded selections, and proposed a Video-first full-bank comparison to separate candidate generation from selection. See [[host1-routing-aware-locality-next-study]].
- Set +5% P99 as the proposed fresh study's primary guard and +2% as a secondary reading. The retrospective check added no Video traffic-saving alternatives and added two MapReduce alternatives across the same six states. The completed v2 decision still uses its registered +2% guard.

## [2026-12-08] preregister | Routing-aware HOST-1 locality headroom
- Reserved fresh development seeds 456–461 for Video primary and MapReduce replication at medium and high demand using filenames and reservation/manifest metadata only. No outcomes were read; held-out seeds 7–10 remain closed.
- Froze the fresh study's 5% P99 guard, 10% minimum cross-host MB/completion reduction, five-candidate budget and four-of-six-seed recurrence rule in advance. The candidate generator and runner must be frozen by checksum before outcomes open. No runs or training have started.

## [2026-12-08] preregistration-amendment | HOST-1 routing-aware candidate bank
- Clarified before outcomes that the first re-layout is at 12 s; routed history uses only the available prefix from simulation start through decision time, with its duration recorded and no future padding.
- Fixed five candidate slots remain unchanged; infeasible or duplicate slots are recorded empty.

## [2026-12-08] results | HOST-1 routing-aware candidate bank v1
- Implemented and checksum-froze the five-slot candidate generator and matched full-run replay runner before opening outcome branches.
- Completed all 24 registered Video/MapReduce × seeds 456–461 × medium/high states: 79 complete branches, zero failures, matched prefixes/arrivals/cohorts.
- Video recurrence gate failed: qualifying candidates at both demand levels occurred on only seed 461 (1/6; registered minimum 4/6). Close this candidate family; do not train on this bank.
- Result tables and per-cell files: [[host1-routing-aware-locality-next-study]].

## [2026-12-08] correction | HOST-1 routed candidate ranking
- Saved-bank audit: target changed in 23/24 states, cross-host pair in 18/24; 420/420 tested moves toward the wrongly chosen targets exceeded capacity, including 37 also exceeding the move budget.
- The prior v1 decision does not close the intended routing-aware candidate family. Registered a corrected comparison on fresh seeds 462–467: [[host1-routing-aware-locality-corrected]].

## [2026-12-08] results | Corrected HOST-1 routed candidates
- Completed 24 matched Video/MapReduce states on seeds 462–467 with applied-layout, request-ID and keyed service-draw checks; no failed branches.
- The Video recurrence gate failed: zero seeds met the threshold at both demand levels; close this tested candidate family. See [[host1-routing-aware-locality-corrected-results]].

## [2026-12-09] preregister | HOST-1 Video later re-layout capture v2
- Marked the first seeds 468–473 capture invalid for opportunity analysis: its observer could associate a scheduled transfer with an unrelated event. Simulation parity had passed, but that does not validate handoff attribution.
- Reserved fresh Video trace seeds 474–479 using only seed and source-window metadata; 19,061 result files and 63 reservation manifests were scanned, with no matching seed/reservation entries and no outcome values used.
- Preserved the original 1.0 MB / 10% path threshold, 60-second history, HOST-1, and 3-of-6 recurrence gate. The corrected observer records state handoffs at actual arrival processing and includes completed-request-ID plus scheduled/delivered event parity checks.
- No corrected outcome cell has been opened; implementation freeze and parity pilot are pending.

## [2026-12-09] results | HOST-1 Video later re-layout capture v2
- Completed all 12 registered cells on seeds 474–479 at medium/high demand; all 16 callbacks per cell and every parity/accounting check passed.
- Delivered-state observation recorded 7,195–13,400 state events per cell with zero unmatched or pending state events.
- Later-callback feasible-exchange recurrence was 1/6 medium traces and 3/6 high traces; the registered gate required at least 3/6 at both levels. Coverage was 6/6 per level, so the tested later-callback variant is closed.
- The frozen routed-exchange generator selected a qualifying feasible path in 0/6 medium and 2/6 high traces. No layout replay, P99 treatment effect, or transformer study was run.
- Results: [[host1-video-later-relayout-capture-v2-results]]; invalid v1 observer batch is retained and excluded.

## [2026-12-09] cleanup | Superseded raw experiment traces
- Removed 10 full event-trace files (1.39 GB) from the older transformer-sensitivity trace diagnostic after confirming each had a paired compact summary; retained all summaries and a SHA-256 deletion manifest.
- Compressed 26 historical November testbed JSONL logs in place as verified `.jsonl.gz` archives; the event data remains recoverable.
- Root filesystem use fell from 96% (2.4 GB available) to 91% (5.4 GB available). Current HOST-1 results, raw inputs, and the documented lambda sensitivity data were retained.
## [2026-12-09] preregister | F7 one-replica release capacity screen
- Registered the saved HOST-1 CAP-W2 nominal-load-0.5 F7 cells (three independent source traces per workflow) before calculating the Step 2A saving ratios.
- Froze the 5% capacity reduction and +5% P99 guard, the two-of-three recurrence rule, missing-data policy, and stop after Step 2A if its one-absent-replica ceiling falls below 5%.
- See [[f7-one-replica-release-capacity]].

## [2026-12-09] preregister | F7 cumulative replica release
- Registered a new, cumulative sizing/lifecycle variant after the single-replica ceiling failed: twelve concurrent held releases, four new releases per scheduled callback, 180-second retention with observed-pressure safety exits.
- Froze the eligibility, ranking, full-run 5% capacity reduction and +5% P99 guard, two-of-three recurrence rule, parity gates and two-hour per-cell stop before opening policy outcomes. The 12 consumed HOST-1 F7 traces are exploratory development cells; held-out traces remain closed.
- See [[f7-cumulative-release-policy]].

## [2026-12-09] preregister | F7 cumulative-release fresh replication
- Reserved three disjoint matched ML/MapReduce Azure trace windows from metadata only: seeds 5000–5002; scanned 19,077 result metadata files and 62 reservation manifests. No outcome values were read; held-out seeds 7–10 remain excluded.
- Froze the prior policy (12 concurrent holds, four new releases per callback, 180-second retention), HOST-1/CAP-W2 setup, six paired workload/seed cells, 5% capacity saving plus 1.05× P99 guard, two-of-three recurrence per workload, and two-hour cell stop.
- Registration and reservation are complete. No fresh outcome cells have been launched.
- See [[f7-cumulative-release-replication]].

## [2026-12-09] preregister | F7 cumulative-release higher budget
- Existing log inspection showed all 18 previous traces reached the 12-hold cap and all eligible callbacks used four release slots. Registered a fresh test of budget 24 / eight additions per callback against budget 12 and native F7, with retention 180 s and the original P99/capacity thresholds frozen.
- Metadata-only scan reserved matched ML/MapReduce Azure trace seeds 5003, 5005 and 5006 after scanning 19,085 metadata files and 63 manifests. No outcome values were used; held-out seeds remain closed.
- No v2 outcomes opened yet. See [[f7-cumulative-release-higher-budget]].

## [2026-12-09] results | F7 cumulative-release higher budget
- Completed all 18 matched arms on reserved seeds 5003, 5005 and 5006 (F7, budget 12, budget 24). Request-ID hashes and completions matched across arms.
- Budget 24 increased savings on every trace. ML gained 1.65–3.00 percentage points over budget 12 and passed the P99 guard on all three seeds. MapReduce gained 3.50–5.13 points, but seed 5003 exceeded the guard (+6.87% P99); therefore the registered higher-budget improvement rule passes for ML only, not MapReduce.
- Fresh ML-only budget-24 replication is the next justified test; do not tune a middle budget from these consumed outcomes. See [[f7-cumulative-release-higher-budget]].

## [2026-12-09] preregister | cumulative-release budget attribution
- Froze the saved-only Stage 1 audit: callback intervals; 60/120/180-second past windows; existing 5% capacity and 1.05× P99 thresholds; no model fitting; cold-start attribution only with lifecycle-cause records; count-floor conclusions only from matched count-floor outcomes.
- Initial field-coverage inspection found the v2 records store callback time, active hold count, selected/suppressed actions and exits, plus run-level outcomes, but not decision-time queue/upstream/arrival features or per-interval P99 outcomes. Detailed classification waits for the frozen saved-data audit; no fresh outcomes opened.
- See [[f7-cumulative-release-budget-attribution]].

## [2026-12-09] results | cumulative-release saved-data attribution
- Audited 96 callback rows across the six consumed budget-24 traces. Logs contain callback time, active holds and selected/suppressed/exited actions only; queue, arrival, workflow-progress, interval-P99, lifecycle-cause and per-request-tail fields are absent.
- The only guard failure is whole-run MapReduce seed 5003 (P99 ratio 1.0687); the saved data cannot locate it in an interval or test decision-time predictability. Cold-start causes and a matched count-floor comparison are unavailable.
- Descriptive marginal savings/release ratios remain approximately flat over the two observed budget points, with the two-point caveat. Gate: FIX MEASUREMENT; Stage 2A and Stage 3 not reached; no fresh outcomes opened.
- See [[f7-cumulative-release-budget-attribution]].

## [2026-12-09] results | F7 cumulative-release fresh replication
- Ran all six registered HOST-1/CAP-W2 cells on matched Azure seeds 5000–5002 for ML and MapReduce. Arrival and completed-request ID sets matched; no measured workflow remained unfinished.
- The joint ≥5% capacity-savings and ≤1.05× P99 rule passed 3/3 traces for each workload. Capacity savings were 5.81–6.19% for ML and 5.53–5.77% for MapReduce; P99 changes were at most +0.61%.
- Release policy caused many more cold starts (52–58 vs 0–6 under F7); report as a trade-off. This supports a development replication at nominal load 0.5, not a broad claim or transformer training.
- See [[f7-cumulative-release-replication]].

## [2026-12-09] results | F7 cumulative replica release
- Frozen policy: maximum 12 concurrent releases, at most four new releases per 60-second callback, 180-second retention, and queue/past-rate safety exits. All 12 matched HOST-1 development cells completed.
- After a runner-only observer amendment, repeated all 12 cells; every original and repeated hash and reported outcome metric matched exactly. Realized releases: 49–67 per run.
- Joint capacity/P99 gate passed 3/3 ML and 3/3 MapReduce traces, but only 1/3 Video and 1/3 ExCamera traces. Advance only to a separately registered fresh development replication for ML/MapReduce; no transformer training or held-out traces.
- See [[f7-cumulative-release-policy]].

## [2026-12-09] measurement amendment | F7 cumulative realized releases
- After the first 12 policy outcomes, added an observer around placement application to count selected releases realized immediately. Repeat all 12 cells; accept the observer only if event hashes, completion counts, makespans, moves, cold starts, capacity-seconds and cross-host MB match the first batch exactly. The frozen release rule is unchanged.
- See [[f7-cumulative-release-policy]].

## [2026-12-09] measurement correction | F7 cumulative release pilot
- Native F7 and zero-release parity passed on Video seed 1 and MapReduce seed 1. A direct simulator lifecycle check confirmed immediate idle removal and the expected CAP-W2 capacity integral.
- The first policy pilot completed but its result row was not serializable because of a NumPy boolean in the joint-pass field. Only output serialization was corrected; the policy rule remains frozen. Rerun the same cell before interpretation.
- See [[f7-cumulative-release-policy]].

## [2026-12-09] results | F7 one-replica release Step 2A
- On 12 saved HOST-1 CAP-W2 F7 traces (three per workflow), one heaviest replica absent for the entire 900-second window could directly save only 0.650–0.813% of provisioned capacity-seconds.
- All four workloads fail the preregistered 5% one-interval ceiling gate. Stop that tested variant before callback instrumentation or replay. A cumulative multi-release policy remains a separate, untested hypothesis; no new traces or training were opened.
- See [[f7-one-replica-release-capacity]].

## [2026-12-09] preregister | F7 per-node count-floor selection
- Registered a frozen comparison of native F7, the existing global cumulative-release ranking, and a deterministic DAG/locality-aware per-node ranking, all under the same 12-hold/4-per-callback/180-second budget mechanics.
- The first metadata-only reservation (v1, seeds 5007–5013) was retired before outcome runs after identifying that 16-minute scenarios would select a different Azure offset than the recorded 18-minute ExCamera segment. No outcomes used v1.
- Corrected reservation v2 uses seeds 5014, 5015, 5016, 5018, 5019 and 5020, with exact 18-minute row/offset windows; shorter workloads consume each reserved window's first 16 minutes. Metadata-only scan: 19,094 result metadata files and 65 manifests. Held-out seeds 7–10 excluded; no outcomes read.
- Added same-state candidate-bundle replays to test whether the frozen structural heuristic misses feasible gains. No simulation outcomes or transformer training have started.
- See [[f7-per-node-floor-selection]].

## [2026-12-09] amendment | F7 per-node count-floor trace window
- Corrected the scenario builder to accept the exact preregistered Azure row/offset, so shorter warm-up workloads consume the reserved source-window prefix instead of silently selecting a different segment.
- v1 remains retired; v2 is the only active reservation. Implementation parity uses consumed development seeds only; no v2 policy outcomes are launched until checksums are frozen.
- See [[f7-per-node-floor-selection]].

## [2026-12-09] parity | F7 per-node count-floor selector
- Corrected the structural features to use a running parent's current host and the remaining nominal service estimate, as specified by the registration.
- Rechecked observer parity against archived HOST-1 F7 event hashes on consumed seed 1 for ML, MapReduce, Video and ExCamera. Keep replay, global-rule parity, structural repeat/invariants, non-keep replay prefix/cohort/service-draw parity, decision-input source audit and deterministic tie ordering all passed.
- No fresh v2 outcome was opened and no transformer was trained. Implementation freeze SHA-256: `d46033ed46e792659623b7132318e652929907d0799006274572c22da6436815`.
- See [[f7-per-node-floor-selection]].

## [2026-12-09] results | F7 per-node count-floor selection
- Completed all 72 registered full-run cells and 24 observer captures across ML, MapReduce, Video and ExCamera. Each capture matched the native F7 event hash; all 493 same-state replay branches passed their prefix, cohort, keyed-service-draw and feasibility checks.
- The structural rule met the capacity/P99 joint gate on 6/6 ML and 4/6 MapReduce traces, but only 1/6 Video and 0/6 ExCamera traces. It did not beat the global release ranking by the registered ≥1 pp margin on any trace, and the sampled candidate banks showed a qualifying selection gap on 0/6 traces for every workload.
- Temporary releases increased cold starts and generally increased moves and cross-host MB per completion. The study does not justify Graph–Set training; held-out traces remain closed. See [[f7-per-node-floor-selection-results]].

## [2026-12-10] exploratory analysis | F7 per-node release candidate-bank oracle
- Read the 493 previously validated branches only; computed the best P99-guard-compliant bundle separately at each of 72 sampled states. The bank oracle's additional capacity saving over global/structural bundles stayed below the registered 1.0 pp margin in every state; state outcomes were not summed because branches overlap.
- Audited the proposed count-floor comparison: the current arm already applies a temporary per-node target cap and restores F7's ordinary target on hold expiry/safety exit. No distinct persistent count-floor arm or corresponding lifecycle outcomes are saved, so that comparison cannot be inferred without new matched outcomes.
- No fresh trace or simulator outcome was opened, and no transformer was trained. See [[f7-per-node-floor-oracle-audit]].

## [2026-12-10] exploratory analysis | F7 burst/churn saved-data audit
- Audited the existing capacity-headroom intervals, cumulative-release callback records, and per-node-release captures without opening new outcomes.
- ML/MapReduce capacity-headroom data show pressure in 3–8 and 13–14 of 14 intervals per seed, respectively, but do not provide continuous four-workload burst/recovery histories or link pressure to an individual release.
- Cumulative-release records identify selected callback-level node/function actions and aggregate cold-start counts, but have no per-instance lifecycle lineage, continuous substitute-capacity state, or per-release matched keep branch. Causal burst-driven/planner-churn labels are therefore unverified (0% causally labelable); Stage 0B stops at FIX MEASUREMENT.
- No fresh outcomes, training, or tuning were performed; held-out seeds remain closed. See [[f7-churn-burst-adaptation-study]].

## [2026-12-10] preregister | mixed-Poisson host-preference conflict
- Froze 24 synthetic mixed-Poisson scenarios (seeds 9101–9124), four nodes/hosts, one replica per distinct task function, and DAG-edge-volume co-location scoring.
- Defined conflict as the absence of any capacity-feasible combination of individually optimal workflow placements. The sequential-versus-joint simulation comparison runs only if at least three scenarios conflict.
- See [[mixed-poisson-host-preference]].

## [2026-12-10] results | mixed-Poisson host-preference conflict
- Exact enumeration found a feasible combination of individually optimal placements in all 24 scenarios; 0/24 had a genuine capacity conflict.
- Applied the preregistered stop rule. Sequential/joint simulations were not run because the setting showed no coordination opportunity in the frozen batch. Cross-host MB and latency are therefore unmeasured.
- See [[mixed-poisson-host-preference]].

## [2026-12-10] decision | close mixed-Poisson coordination setting
- The user confirmed closure after the fixed batch found no preferred-placement conflicts.
- Retain the report and frozen checker as a documented negative result. Do not extend this scenario family to manufacture conflicts.
- Scope the closure to the tested scale: two workflows, four hosts, one replica per distinct task function, and DAGs of 3–8 tasks. Larger SeBS-scale configurations remain untested.
- HOST-1 uses homogeneous transfer rates across host groups, so this diagnostic addresses capacity packing rather than topological preference. No rescale was run or scheduled.
- See [[mixed-poisson-host-preference]].

## [2026-12-11] scope correction | mixed-Poisson host-preference check
- Corrected the interpretation of 0/24: the two-workflow, four-host, one-replica/function (6–16 replicas) check is underpowered for the SeBS-scale coordination question, where conflict is mechanically unlikely at the tested size. It remains closed as run and is not evidence about realistic-scale conflict.
- The separate SeBS-scale structural check is registered as the first real test of the hypothesis; this does not reopen or alter the original run.
- See [[mixed-poisson-host-preference]] and [[sebs-scale-host-preference]].

## [2026-12-11] gate | SeBS-scale host-preference optimizer
- Corrected the SeBS-scale registration to enforce logical-node capacities and freeze the full 1,368-cell design (57 app subsets × 24 independent capacity draws); 24 draws are reused across subsets for paired comparisons, not counted as 1,368 independent draws.
- Exact optimizer hand-check passed: two functions, one 4 MB edge, two replicas each, capacities [2,2,4] on three nodes mapped [0,0,1]. Expected/actual optimum was 4 MB with the same four tied node allocations. The optimizer returns tied optima as a set.
- Frozen optimizer/input hashes and SciPy/HiGHS wrapper hashes are recorded in [[sebs-scale-host-preference]]. No registered scenario cell was evaluated; wait for review before starting the batch.

## [2026-12-10] preregister | SeBS-scale host-preference conflict diagnostic
- Registered a separate static structural check over all 57 multi-application subsets of the six SeBS-Flow templates, with two replicas per function, 10 logical nodes grouped across four HOST-1 hosts, and 5–25 unit capacities.
- Reserved capacity seeds 9201–9224 after a metadata-header-only scan of 16,707 result/manifest files found no seed-ID collisions. No placement optima or conflict outcomes were inspected.
- The gate requires genuine conflicts in at least three independent capacity draws and at least two active application subsets before any separately registered performance study. No simulation or end-to-end outcome run has started.
- See [[sebs-scale-host-preference]].

## [2026-12-11] amendment | SeBS-scale host-preference scope and recurrence gate
- Resolved the 57-versus-11 mismatch before outcomes: 57 is all size-2-to-6 subsets of six SeBS templates; 11 is all size-2-to-4 subsets of the four core workloads (Video, MapReduce, ExCamera, ML). The four-app universe is the registered scope; no single-app subsets are included.
- Corrected the planned evaluation from 1,368 to 264 cells (11 subsets × 24 capacity draws), before any cell was evaluated. The 24 capacity realizations remain independent; subsets within each draw are paired.
- A conflict is evidence only if present in at least 3/24 independent draws; fewer than 3 draws closes the direction. Results will be summarized by draw, subset, communication-intensity class, and capacity-pressure class.
- No optimizer implementation changes or scenario runs were made in this amendment. See [[sebs-scale-host-preference]].

## [2026-12-11] amendment | SeBS-scale workload scope and draw independence
- Named the six-template universe used by the original 57 count and the four core workloads retained for the study. Trip Booking was dropped from the core comparison plan; 1000Genome is supplementary, so neither is in the registered four-app scope.
- Clarified that seeds 9201–9224 generate 24 independently sampled pseudorandom capacity vectors from iid discrete-uniform 5–25 node capacities, not a design grid; subsets within each vector remain paired.
- Added the interpretation sentence that passing the recurrence gate authorizes only the headroom study; the communication-intensity × packing-pressure cross-tab classifies whether conflicts are coordination-relevant. No implementation change or scenario run was made.

## [2026-12-11] preregistration amendment | SeBS-scale capacity-band analysis
- Before evaluating any scenario cell, added the requested secondary conflict-rate breakdown across the four frozen total-capacity quartiles (Q1=133.75, Q2=149.5, Q3=164.0; draw counts 6/6/7/5). The classification does not change the ≥3-of-24 gate.
- Recomputed the fixed-input medians before outcomes: communication intensity 1.2435528333 MB/edge and packing pressure 0.1072627037. The exact tie set is represented by score-equality constraints and tested jointly, without choosing one tied layout or enumerating all ties.
- At authorization, the reservation recorded 0/264 scenario cells evaluated; no optimizer batch cell had been run before this user prompt. The user authorized the full 264-cell batch after accepting the scope, optimizer check, recurrence gate, and interpretation rule.
- See [[sebs-scale-host-preference]].

## [2026-12-11] results | SeBS-scale host-preference conflict diagnostic
- Ran the frozen 264-cell batch: all 11 subsets across 24 independent capacity draws. All 264 cells were jointly compatible with every app at its individual optimum; there were 0 conflicts, 0 capacity-infeasible cells, and 0 unresolved cells.
- No independent draw was conflict-positive (0/24); every subset was 0/24. The capacity-band breakdown was Q1 0/6, Q2 0/6, Q3 0/7, Q4 0/5. The communication-intensity × packing-pressure cross-tab also had zero conflicts in all four groups.
- Applied the registered gate: FAIL (<3/24). The multi-workflow coordination direction is closed permanently under this registered setting. No headroom study, rescale, altered subset, or training was started.
- Pre-run checks: `git diff --check` passed; wiki lint reported 0 issues. The reservation recorded 0/264 before authorization. Runner/optimizer frozen checksums and detailed ignored result files are documented at [[sebs-scale-host-preference]].

## [2026-12-11] gate | F7 multi-workflow burst Stage A
- Reserved four fresh development seed IDs from a metadata-only scan of 19,720 result/manifest files and 69 reservation manifests: 10020–10021 for MapReduce+Video and 10022–10023 for ML+ExCamera. Seeds 7–10 remain excluded.
- The preflight passed all four cases before outcomes: A/B per-workflow arrival records and keyed service-draw records matched byte-for-byte across mixed and corresponding alone arms; scenario/capacity and initial-layout hashes matched within each case; the burst stream had no arrival before 13 s.
- Exactly 12 Stage A outcome runs are authorized. At log time 0/12 had started. Stage B is not authorized.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] results | F7 multi-workflow burst Stage A
- All 12 reserved Stage A runs completed with no failures or unfinished post-step workflows. Runtime keyed service-draw fingerprints matched preflight; mixed/A-alone pre-burst idle states matched by function and node for all four traces.
- The MapReduce+Video pair passed because Video P99 was +45.53% and +44.27% in its two traces; MapReduce was +4.45% and +4.26%. The ML+ExCamera pair passed for ML (+1,334.48%, +2,524.28%) and ExCamera (+89.07%, +92.54%) in both traces.
- Before B arrived, the mixed MapReduce+Video traces had 88.86% and 88.21% idle weighted capacity; the ML+ExCamera traces had 5.21% and 10.33%. The per-function/node snapshot is retained in the ignored result directory.
- Measured Stage A mixed-run wall times give 160-replay arithmetic costs of 1.143 h, 1.718 h, 3.725 h and 5.334 h for the four scenarios, respectively (11.92 h serial total). Stage B was not started and awaits explicit review/confirmation.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] preregister | F7 steady-mixed timing diagnostic
- Registered four paired diagnostic runs on the existing Stage A cases (mr-video seeds 10020–10021; ml-excamera seeds 10022–10023). No new seeds were selected; these are paired diagnostic runs, not new independent traces.
- The steady-mixed arm offers A and B at rho=0.4 from t=0. It preserves all Stage A A arrivals and every B arrival at t≥13, adding only a separately keyed B Poisson prefix on [0,13). It compares the same [13,613) workflow cohort with the existing step-mixed arm.
- Frozen preflight checks cover Stage A scenario/layout and source-input hashes, byte-identical shared post-step arrivals, keyed service-draw parity, unique prefix request keys, and four complete outcomes. The comparison is descriptive and adds no threshold or gate.
- Stage B remains unauthorized; no Stage A.1 outcome was run before this registration.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] gate | F7 steady-mixed timing diagnostic
- The frozen preflight passed for all four paired cases: Stage A code, scenario/capacity, initial-layout, source arrivals, byte-identical post-13 A/B streams, keyed service draws, and unique prefix IDs all matched. The B prefixes contain 19, 14, 3, and 6 arrivals, respectively.
- No Stage A.1 outcomes had started at the gate. The four authorized steady-mixed runs are now starting; Stage B remains unauthorized.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] results | F7 steady-mixed timing diagnostic
- All four additional paired runs completed with zero unfinished post-step workflows. Scenario/layout hashes, post-13 arrival cohorts, keyed service draws, and completed request-ID sets matched Stage A; no failed or substituted trace occurred.
- In MapReduce+Video, steady-mixed reduced Video P99 by 63.01% and 65.37% versus step-mixed, with MapReduce +3.35% and +2.80%. In ML+ExCamera, steady-mixed reduced ExCamera P99 by 14.63% and 9.65% but raised ML P99 by 21.04% and 12.43%.
- The saved count snapshots at t=12.999 show F7 had allocated far more Video or ExCamera replicas when those workflows had pre-decision arrivals, while the incumbent workflow lost replicas. This supports a first-layout demand-history effect for Video and a shared-capacity trade-off for ML/ExCamera.
- Code inspection corrected the callback timing: nominal re-layout thresholds 10/70 are processed at t=12/72 because adjuster calls occur on a 4-second tick. The saved 69.999/70.001 snapshots do not bracket the t=72 callback. Saved files lack task-level queue waits and completion-time bins, so the ML queue-wait and before/after-re-layout tail questions remain unidentifiable.
- Stage B was not started and remains unauthorized. See [[f7-multi-workflow-burst-p99]].
- Post-run checks: `git diff --check` passed; wiki lint reported 0 issues.

## [2026-12-11] preregister | Video admission-trigger timing study
- Registered a systems-only matched follow-up for MapReduce+Video on the already-consumed development traces 10020–10021. It compares saved step-F7 with one new admission-triggered F7 arm per trace; the steady-mixed results define the observed gap only. No fresh-seed or cross-workload claim is made.
- The trigger is one immediate invocation of F7's existing re-layout when the first Video request is admitted (13.022882 s and 13.789239 s); the regular scheduled callback at 72 s, F7 routing, mover and lifecycle remain active.
- Frozen pass rule: Video recovers at least 50% of each trace's observed step-to-steady P99 gap in both traces, while MapReduce P99 stays within +5% of step-F7 in each. Arrival, initial-layout, scenario, keyed service-draw and complete request-cohort parity are preflight gates.
- The two outcome runs are not launched. ML+ExCamera, Stage B, training and formal evaluation are outside this registration.
- Saved ML capacity snapshots are reported as instantaneous `busy/provisioned` values only: step 10022/10023 is 94.79/89.67% at 12.999 s and 51.35/71.95% at 69.999 s; steady is 70.78/73.46% and 94.69/94.21%. The archived files do not contain capacity-seconds or a utilization time series, nor per-request completion times. Mean/P90 utilization over the requested windows and the pre/post-72 ML tail split cannot be computed without new ML instrumentation; Stage B remains on hold.
- ML+ExCamera is recorded as a trade-off: steady improves ExCamera P99 but worsens ML P99; step does the reverse. The cause of the ML tail is unconfirmed. The missing per-task queue-wait and before/after-re-layout records are listed as an instrumentation limitation.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] amendment | Video admission-trigger timing and ML instrumentation
- Superseded the Δ=0-only trigger timing in the earlier preregistration entry. The frozen design now has Δ=12 s after the first Video arrival as the primary arm (to provide the same 12-second evidence window as the steady arm's first re-layout) and Δ=0 as a diagnostic arm. Four outcomes are registered across seeds 10020–10021; none has started.
- Kept the Video recovery and MapReduce guard thresholds unchanged. Added the interpretation that failure of Δ=12 points next to incumbent-prioritizing global sizing or a placement constraint that one re-layout cannot undo.
- Framed this as a systems re-layout-timing test with a simple admission trigger, not a transformer contribution. ML+ExCamera remains outside its scope.
- Added the ML snapshot hint (step arm 51–72% busy near t=70 with full-window ML P99 33–76 s; steady arm 94–95% busy with P99 41–86 s) while retaining the explicit limitation that these point samples cannot distinguish fragmentation, count reduction or true capacity pressure. The continuous-utilization/per-task-wait requirement is recorded as the fifth instrumentation wall.
- Stage B remains on hold; no utilization or headroom conclusion is drawn from snapshots. No runs were started.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] preregister | Video trigger arms and interpretation
- Before any trigger outcome, froze Δ=12 s as the primary admission-trigger arm and Δ=0 as the diagnostic arm, across the two previously consumed MapReduce+Video traces (four outcome cells total).
- Verified the normal re-layout path calls `O3SimAdjuster.decide(sim)` from `O3SimAdjuster.run(sim)`. The trigger will call this same decision method once at the registered event time; it bypasses the scheduler's `sim.now >= next_dec` timing gate. Frozen F7 has no separate minimum-interval guard (`event_relayout` is off). The regular `t=72` callback must remain scheduled and unchanged.
- Precommitted interpretation: Δ=12 pass / Δ=0 fail means timing confirmed; both pass means any admission trigger helps, with evidence-delay requirement unproven; both fail means timing is not the constraint and points to incumbent-prioritizing sizing or placement constraints; Δ=12 fail / Δ=0 pass is unexpected and requires checking measurement and scheduled-callback interaction.
- Each run will emit exactly one trigger-fire record with event time, post-decision per-function replica counts, pre-decision Video queue depths by function, and the unchanged scheduled-re-layout deadline.
- No trigger outcome has started; the four-cell batch is authorized only after the code/input freeze and preflight checks pass. Stage B remains on hold.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] capture-fix | Video admission-trigger timing study
- The first authorized batch executed the same four registered cells and logged one trigger fire per cell, but strict JSON output rejected non-finite (`NaN`) diagnostic score fields before any P99 result file could be saved. The attempt is invalid for outcome analysis; trigger logs are retained only for audit.
- Applied a serialization-only correction that represents non-finite diagnostics as JSON `null`. The controller decision, trigger timing, arrivals, initial layouts, service draws, thresholds and precommitted interpretation are unchanged.
- The exact four registered cells (seeds 10020–10021 × Δ=0/12 s) are being retried under a separate output directory. No replacement trace, extra cell or Stage B run is authorized.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] results | Video admission-trigger timing study
- The first four-cell capture attempt ran the registered cells but failed at final JSON serialization because F7 diagnostic scores include `NaN`; no P99 result was accepted. The preserved fire logs are audit-only. A serialization-only fix mapped non-finite diagnostic values to `null`, passed a new frozen preflight, and reran the same four seed/arm cells without substitutions.
- Valid outcomes: Δ=12 Video P99 was 29.5562/35.4596 s on seeds 10020/10021, meeting the 49.9726/52.2102 s cutoffs; MapReduce P99 was 1.22607/1.26168 s, within the 1.28093/1.28107 s guards. Δ=0 reproduced step-F7 Video P99 (72.9592/77.5628 s), failed the Video cutoffs, and passed both MapReduce guards.
- Each cell fired once at its registered time; pre-decision Video queue depths and post-decision per-function target counts are recorded in the study page and run JSON. All paired post-step workflow cohorts completed; the scheduled t=72 callback remained active in every cell.
- The precommitted rule selects “Δ=12 passes, Δ=0 fails”: evidence-timed re-layout is supported on these two consumed traces. This is a systems finding, not independent confirmation or a transformer result. Stage B remains on hold; no additional runs were started.
- Post-write checks passed: `git diff --check` was clean and wiki lint reported 0 issues.
- See [[f7-multi-workflow-burst-p99]].

## [2026-12-11] preregister | Frozen placement scores across workflows
- Registered four fresh development windows, six arms and four workflows. The primary P99 tolerance is 5% against F7 for each workload. The on/off comparison has a separate effect and recurrence gate. See [[frozen-placement-score-ablation]].

## [2026-12-12] results | Frozen placement scores across workflows
- Completed all 96 registered cells: four workflows × four reserved Azure development windows × six frozen arms. Frozen input, arrivals, keyed service-draw, initial-layout, matched cohort and completion checks passed; no unfinished requests or substituted cells.
- All four learned-on workload P99 geometric-mean ratios passed the registered +5% F7 tolerance. The separate learned-score ablation passed only for MapReduce (on/off −30.27%, lower P99 on 3/4 traces); Video, ML and ExCamera showed no score benefit under the registered rule.
- Learned-on mean P99 was lower than Heu, CLU and RL on all four workloads; F7 remained lower on Video, ML and ExCamera. Cross-host MB/completion was higher than F7 for learned-on on each workload.
- Results and scope limitations recorded in [[frozen-placement-score-ablation]]; detailed per-trace report: `output/data-analysis/frozen-placement-scores.md`. `git diff --check` passed; wiki lint reported 0 issues.

## [2026-12-12] clarification | Frozen placement component attribution
- Code and per-decision layout records confirm that the Graph–Set branch shares F7's scheduled re-layout and online control path but uses its own count reconciliation/repair/fill. Realized replica counts match F7 only on MapReduce; they differ at every decision on Video, ML and ExCamera, so those F7 comparisons are not placement-only.
- Score-on/off is the more direct ablation: same allocator with model outputs zeroed in the off arm. On/off layouts differ in all MapReduce and Video decisions, several ML decisions and some ExCamera decisions; counts match except ExCamera seed 11005. The study record now states this attribution boundary explicitly.

## [2026-12-12] preregister | Outcome-supervised Graph–Set layout selector
- Prepared the final planned development study: Graph–Set ranks a frozen bank of count-matched complete layouts from paired full-run P99 outcomes; F7's sizing, router, mover, lifecycle and scheduled callbacks remain fixed. The model trains from scratch without imitation labels or imitation-checkpoint initialization.
- Reserved 24 training, 8 validation and 8 final-development windows from metadata only. The first reservation was retired before outcomes because 40 windows contained only 28 distinct Azure rows; v2 has 40 windows on 40 distinct rows. Manifest: `output/data-analysis/outcome-supervised-layout-v2/split-manifest.json`, SHA-256 `77e39739287b23aea91ccb9e2f5c776ea05d0aee61af45b8554a045fa6ffaa87`.
- Frozen gates: MapReduce opportunity requires ≥2% P99 headroom in at least 8/24 training windows, including at least 3 distinct windows with a qualifying later re-layout. Learning curves use nested 6/12/24-window sets. Ridge is the primary guard; Graph–Set within 1% of Ridge reports Ridge as the practical result. Final development criteria and failure interpretations are in [[outcome-supervised-layout-selector]].
- Feasibility from archived wall times: maximum 1,536 alternative label replays plus 128 native references and 96 final runs; about 11.31 simulator CPU-hours at historical means, or 20.17 in the workload-specific p90 stress case. The existing candidate solver's absolute 5 s cap adds at most 6.4 CPU-hours. Estimated storage is below 0.5 GB; root has 4.4 GB available. No simulator outcome, training, or final evaluation has started.
- Saved-data note: the MapReduce −30.27% score-on/off geometric gain is concentrated in seeds 11003 and 11005 (−50.83% geometric mean together); counts matched and node layouts differed at every decision. The saved files lack per-evaluation-trace imitation error/score vectors, so checkpoint weakness on those traces cannot be assessed. See [[frozen-placement-score-ablation]].
- Registration, split, and saved-data diagnosis are available for review. Outcome runs remain on hold until reviewed.

## [2026-12-12] correction | Outcome-supervised split row overlap
- A stricter metadata audit found that the v2 split's 40 rows were mutually distinct but 35 overlap rows observed in prior metadata or held-out seed reconstructions. Eleven overlap the retired v1 reservation; row 131 overlaps the earlier comparison and rows 76 and 193 are associated with held-out seed 7. The earlier separation was by source window, not exclusion of the whole historical source row. Retired v2 before any outcome run.
- Started a metadata-only attempt to reserve a row-disjoint replacement; no replacement was produced or frozen. The opportunity gate and all training/evaluation remain unstarted. See [[outcome-supervised-layout-selector]].

## [2026-12-12] audit | Placement split source-row provenance
- Corrected the exclusion rule: withdrawn metadata-only reservations do not by themselves consume a row; outcomes, active reservations and formal held-out seeds 7–10 remain excluded. Of the 11 rows shared by the retired v1 and v2 reservations, preliminary metadata classification identifies rows 61 and 98 as potentially reusable and the other nine as having separate outcome records; row 193 is also associated with held-out seed 7.
- Preliminary audit script SHA-256 `2bf215d619a412f1067303414340c1647a25ccf4ac87be62794e6fef812a7a34`; preliminary report: `output/data-analysis/outcome-supervised-layout-v3/preliminary-row-audit.json`. It scanned 19,604 JSON/JSON.GZ files and identified 100 potentially clean top-200 rows, but only inspected prefixes and cannot resolve rowless outcomes or all source provenance. The count is not verified; no v3 split or gate was launched. See [[outcome-supervised-layout-selector]].

## [2026-12-12] preregister | Full-file placement source-row audit
- Froze the full-file audit protocol in [[outcome-supervised-layout-selector]] before execution. The script `testbed/diag/audit_layout_source_rows_full.py` is SHA-256 `3afb06245feed5f7d7198460cd299f2587bbb89b3a6166a6185073c56d5e24ea`. It records complete JSON/JSONL content digests, row references, holdout rows, unresolved rowless outcomes and other-format inventory; counts are optimistic and conservative, with unresolved associations disclosed. No split or simulator run is authorized.

## [2026-12-12] amendment | Full-file audit scan speed
- The first full-file scan was interrupted before producing a manifest. Before rerunning, the script replaced repeated whole-chunk pattern searches with byte-presence checks; it still reads and hashes every byte. This broadens outcome markers conservatively to include a quoted key appearing without an immediately following colon, so it may over-exclude. Revised script SHA-256 `5d6788050ba218d72a3ba009e13ad937214b9ae53c3222e4a0fdaf875521a684`. No audit outcome was available before this amendment and no simulator ran.

## [2026-12-12] audit | Full-file placement source-row results
- The revised full-file audit read 19,868 JSON/JSONL files (30.7 GB decompressed), with zero read errors, and inventoried 4,231 unscanned other-format files. Its broad outcome marker flagged 14,464 rowless files; their provenance remains unresolved and some need not represent Azure outcomes. The optimistic count is 105/200, while conservative verified-clean count is 0/200; zero means insufficient provenance, not that every row is consumed.
- Seven of v2's 40 rows meet the optimistic rule; 33 occur in outcome-marked files and two overlap formal holdout reconstructions. The earlier 35/40 count included metadata; the new same-file association is itself conservative. A sampling explanation is not established.
- Script SHA-256 `5d6788050ba218d72a3ba009e13ad937214b9ae53c3222e4a0fdaf875521a684`; full row manifest `output/data-analysis/outcome-supervised-layout-v3/full-row-audit.json`, SHA-256 `1c3bd22a3d3dcb9de178d307c9fdf082523bd29c2b7bba2dbd4bdb87d12bff0c`. Deterministic output ordering is implemented; repeat execution against identical inputs remains unverified. No split, parity, simulator or training run started. See [[outcome-supervised-layout-selector]].

## [2026-12-12] closure | Outcome-supervised placement provenance
- Completed the final bounded provenance query and one repeat of the frozen full-file audit. The original and repeated manifests are byte-identical with SHA-256 `1c3bd22a3d3dcb9de178d307c9fdf082523bd29c2b7bba2dbd4bdb87d12bff0c`.
- Linked 354 initially rowless outcome-marked label files to Azure F1 development cells across 35 rows; the remaining 14,110 were not classified. Other-format files include pickles, arrays and archives that could contain outcomes. The earlier conservative 0/200 and optimistic 105/200 are provenance bounds, not evidence that all or none of those rows were consumed.
- Per the final provenance decision, closed the outcome-supervised placement study under the requested row-disjoint rule without a split, parity run, opportunity replay, training or evaluation. No fifth audit cycle is planned. See [[outcome-supervised-layout-selector]].

## [2026-12-12] preregister | Window-separated outcome-supervised placement
- Registered a new exploratory study after the user requested window-level separation and outcome-supervised Graph–Set placement. Uses the metadata-only v2 window manifest under the relaxed rule, with an explicit historical-provenance limitation. F7 counts and controller components remain in place; labels are paired full-run P99 outcomes, not imitation.
- Register 24 training, 8 validation and 8 final-development windows across MapReduce, Video, ML and ExCamera. No opportunity gate blocks model fitting; Graph–Set must beat Ridge by the preregistered margin and recurrence to establish a learned contribution. See [[outcome-supervised-window-study]].

## [2026-12-12] preflight | Outcome-supervised window study
- Registered the window-separated exploratory outcome-supervised study at [[outcome-supervised-window-study]], preserving the formal held-out seeds and recording that historical source-window disjointness is not fully provable.
- Native F7 versus forced-native-proposal replay on consumed MapReduce seed 11001 reproduced event hash `bdb850ece1657e543ca14bf9d857c73b`, 14,267 completed requests and P99 1.2099949533373482 s. Four candidate branches in the engineering preflight preserved completed-request identity and applied counts.
- The first training pilot, ML seed 12100, completed all four registered callback states and reproduced each native F7 control. It contained four candidates at 12 s and only the F7 proposal at 192, 432 and 672 s; all branches retained matching applied counts and completed cohorts.
- Frozen collection artifacts were recorded in `results/host-network/outcome-window-study/training-freeze.json` (SHA-256 `e9020152985cdf617659336cb54892ca3565ec6cdfafd5c51a73c0de8162d87c`). The training-window collection was then started with six hub workers. Validation, model fitting and final evaluation have not started.

## [2026-12-12] correction | Outcome-window collection split metadata
- Paused collection after detecting that the reused collector marked the new seeds as `validation` according to an older fixed seed rule. Data were stored in the correct training folder; model fitting had not begun. Corrected only the provenance split tag in 34 completed training-bank files; before/after hashes and the exact change are recorded in `results/host-network/outcome-window-study/split-tag-correction.json`. Outcome values, candidate layouts and request records were not changed.
- Updated the replay wrapper to take the split from the reserved manifest and refroze collection inputs. The prior freeze is preserved as `training-freeze-before-split-tag-fix.json`. The native parity and full-training controls remain required.

## [2026-12-12] run | Outcome-supervised window study collection
- Following the split-tag correction, refroze the collection files with `training-freeze.json` SHA-256 `b7b92ef36e1e47168f888b5bf0ce41c62eec62f01a0d8bdf2cc62619b41c2be0` and resumed the 96 training trajectories with six hub workers. The saved first-window pilot matched native F7 for all four callback controls; applied function counts and completed request IDs matched within every saved candidate bank.
- Added a guarded continuation that checks collection hashes and all bank provenance, counts and cohorts before validation or model fitting; final-development evaluation stays closed until checkpoints and code are frozen and a consumed-trace preflight passes. Outcomes remain pending. See [[outcome-supervised-window-study]].

## [2026-12-12] integrity | Outcome-supervised evaluation stopped
- Training and validation completed and both scorers were frozen. Diagnosed the missing MapReduce seed 12185 Graph–Set cell: HiGHS 1.13 presolve returned an infeasible vector with an optimal status. Disabled presolve, added independent solution validation, and reran only that cell with the same model. All 96 cells now have matching arrivals and completion cohorts. The Graph–Set met the registered MapReduce gain magnitude versus Ridge but won on only 3/8 traces, so it failed the recurrence gate. The descriptive 2% opportunity counts are MapReduce 13/24, Video 6/24, ExCamera 9/24, ML 4/24. Full table, limitation and bounded search probe registration are in [[outcome-supervised-window-study]].

## [2026-12-12] results | Bounded MapReduce placement search probe
- On five consumed training states where the frozen bank had only F7, ran the two frozen search arms with 12 full-simulator candidate replays per arm/state (120 total; 1.292 CPU-hours). Both F7-start and diverse-start search found ≥2% lower P99 in the same three states (two medium-demand, one high-demand); neither found a material gain in the two low-demand states.
- The F7-start search found up to 7.99% lower P99; diverse starts reached 14.28% and 14.59% lower P99 in the medium/high states. The layouts preserved target counts, capacity and coverage, but reassigned 34–59% of replicas from F7 and made 43–81 changes from the current layout. This is bounded evidence that the earlier generator was narrow on these selected states, not a frequency estimate, global-optimum claim, or evidence that a learned scorer can identify the winners.
- Search manifest and candidate outcomes are in `results/host-network/outcome-window-study/search-probe/`; full table and limitations are recorded in [[outcome-supervised-window-study]]. No model was trained and no held-out evaluation traces were opened.

## [2026-12-12] analysis | Saved-data gates for broader layout search
- Recorded the complete four-workload comparison prominently: MapReduce Graph–Set P99 (1.2417 s) is below Ridge (1.3178 s; 3.53% paired geometric-mean gain) and F7 (1.2575 s), but wins against Ridge on only 3/8 traces. Its aggregate advantage is not a reliable transformer gain.
- G1 is mixed: the probe's best candidates make 43–81 replica reassignments versus F7's equal-change allowance of 0 or 1. They were applied at one simulator callback under F7's uncapped re-layout path, so they are not multi-step; they are outside the registered equal-change candidate constraint. Deployment overhead is unmeasured.
- G2: in training banks, qualifying opportunities occur in 0/8 low, 5/8 medium and 8/8 high-demand windows (0/32, 5/32, 10/32 states). A medium/high gate covers observed opportunities but does not rank. All eight MapReduce evaluation traces are medium; demand-gated Graph–Set therefore remains unchanged at 5/8 wins vs F7 and 3/8 vs Ridge, below the 6/8 recurrence gate.
- G3: expected host-locality/edge-volume features do not linearly separate the ten selected probe alternatives (six ≥2% wins, four non-wins); state-only inputs are identical between each candidate and its F7 reference, and all sampled queue depths are zero. This is a five-state exploratory check. Under the frozen decision rule no broader collection study is registered or started. Full tables and feature definitions are in [[outcome-supervised-window-study]]. No new simulator outcomes, model fitting, or holdout openings occurred.

## [2026-12-12] correction | Near-boundary MapReduce placement probe
- Corrected the prior gate interpretation: G1 is mixed (one-callback reachability but unpriced orchestration cost), G2 is unscorable for high-demand recurrence because all eight saved evaluation traces are medium, and G3 is underpowered at five outcome-selected states. The 14.59% best-searched result is not proof of F7 local optimality or a ceiling.
- Step 1 code audit found that cold-start and request-relocation transfer delays affect P99, but elapsed controller/reconfiguration cost is not modeled. Step 2 was not run: the existing provenance audit has 0 conservatively certifiable rows and 105 optimistic rows, with 14,464 outcomes lacking source-row identity; strict trace disjointness cannot be certified. The proposed six-of-eight gate also cannot be scored on four new traces.
- All four laptops were reachable in the status check and package sets matched; hub and laptop code revisions differed. No jobs were dispatched, no new traces were reserved, no outcomes were opened, and no training or held-out-seed access occurred. Full details are in [[outcome-supervised-window-study]].

## [2026-12-13] preregister | Consumed-data near-boundary and ceiling study
- Registered Steps 3–4 using consumed outcome-window training banks only; no new Azure windows or held-out seeds are opened, and model training remains out of scope. Step 2 provenance for new windows remains separately blocked.
- Froze 25 MapReduce separability states, five bounded-search states, two four-decision sequence traces, three ExCamera replication states, exact source-row/seed/decision selections, 1,268 candidate replays, 30 deduplicated native parity replays, and eight Step 4b prefix captures. Registration SHA-256 `706808ee5ea48f00a3390a60b4c3f3544db4f025b56483e570cb7099565312b8`.
- Precommitted grouped source-row validation, opportunity and censoring rules, bounded-search interpretation (best-found lower bound, not a global ceiling), and the limited interpretation of the three-state ExCamera replication. Historical candidate/parity estimate is 13.22 CPU-hours before prefix-capture work; actual CPU and wall time will be reported. No outcomes have run yet. See [[outcome-supervised-window-study]].


## [2026-12-13] correction | Consumed-data Step 4b callback
- Step 4b initially halted before saving any candidate or sequence outcome because its callback used the legacy two-argument O3S path while requiring the rate arguments. Set the callback's `takes_rates` marker to select the API's existing four-argument path; state selection, policies, budget, random seeds and outcomes are unchanged.
- Added a pre-outcome implementation amendment and updated only the runner hash in the frozen manifest. Prior Step 3/4a/4c artifacts remain attributable to registration `706808ee5ea48f00a3390a60b4c3f3544db4f025b56483e570cb7099565312b8`; amended Step 4b runs use `34b754e3cad8017f96ef6f467751c6917d16c41d1900cad1a78183f62d0e597e`.
- Step 4b has not been rerun yet. Fresh trace provenance remains blocked; no new windows, training or held-out seeds were accessed. See [[outcome-supervised-window-study]].


## [2026-12-13] correction | Step 4b callback indices
- A native keep replay completed but the harness rejected it because it counted every F7 callback as a sampled state; the registered decision IDs are 1, 4, 8, and 12. No candidate or sequence outcome file was accepted and no conversion alternative ran.
- Corrected Step 4b to capture and key only those four decision IDs, while preserving intermediate F7 callbacks and the registered random-seed formula. Added the second pre-outcome amendment; updated registration digest `c79e42910df23e3aefcc9f78d39951fc85ca20aa1b5863fb08d31a6bc33eb80b`. See [[outcome-supervised-window-study]].


## [2026-12-13] correction | Step 4b prefix capture
- Later-state capture failed because its replay policy lacked the rate-aware callback marker. This happened before any decision-4 candidate outcome. The two completed decision-1 searches were verified (12 branches each; matching state, arrival, cohort and service-draw hashes) and preserved unchanged. Re-keyed only the resumable wrapper checkpoints to registration `6e7a0eab99fb0da5941e5cfcaf7a15ccd5d0f3e968d86e686ff18899218e04f7`, retaining their prior job hashes.
- Marked the capture callback rate-aware; states, candidate choices, random seeds and metrics remain frozen. See [[outcome-supervised-window-study]].

## [2026-12-13] correction | Step 4b continuation layout type
- Resuming Step 4b stopped while reconstructing the later sampled state: a saved layout was read from JSON as a list, but O3S applies NumPy array operations to layouts. No decision-4 candidate outcome was produced. Convert the unchanged saved layout to an integer array at the callback boundary; preserve both completed decision-1 branches and all registered choices.
- Registered amendment before retrying: registration SHA-256 `31892c4b5e0c783315eeeccf9c10f964f99c0760359054b778f6402fab62fdf6`; runner SHA-256 `6b11d79eef5e134d70e66eb959c5b179291da1c13a1a531a6a779c341e488d79`. Both saved d1 branches were reverified (12 outcomes each, matching d1 state and arrival/cohort/service-draw hashes) and remain untouched. See [[outcome-supervised-window-study]].

## [2026-12-13] integrity correction | Registration digest canonicalization
- Registration verification detected that the continuation-layout amendment digest had been calculated with the previous digest field included. No simulator outcome ran under that invalid digest. Recomputed with the verifier's canonical rule (exclude `registration_sha256` while hashing), producing registration SHA-256 `3579d68aab5d9d5f72f465c8d35eeca6ef38e30da9eb34693184691032083d05`; re-keyed only the resumable wrapper checkpoints and preserved their prior hashes. The 24 decision-1 candidate files remain unchanged. See [[outcome-supervised-window-study]].

## [2026-12-13] correction | Step 4b expected-state callback ID
- The rerun completed all 12 branches at sampled callback IDs 1, 4, and 8 for both traces (72 outcomes). Decision-12 reconstruction then failed before saving any decision-12 result because the keep-branch parity assertion received the stage ordinal 4 instead of callback ID 12 and compared against the wrong state.
- Pass the actual callback ID to the assertion while retaining the ordinal seed formula. Verified and preserved the 72 completed outcomes (36 per trace); no decision-12 outcomes existed. Registered before retry: registration SHA-256 `f477cfb9cce04e4a522ae2c04630ea3bbc0447ea7c772e0550b4746d08448ee6`; runner SHA-256 `fb3b32263b918323e023051af377e40d58ba9ede87ed379ac54af8eea01683de`. See [[outcome-supervised-window-study]].

## [2026-12-13] analysis correction | Step 3 feature helper name
- The first `--analyze` attempt stopped before writing results because the critical-path feature extractor called `_critical_same_mb` instead of the existing `_critical_same_host_mb` helper. Corrected the symbol reference; no simulator outcome was run or changed. Record the analysis-only amendment before rerunning the frozen analysis. See [[outcome-supervised-window-study]].
- Registered analysis-only correction before rerun: registration SHA-256 `e93cde6d171d968fd3b1d5c35c59978fc58a30426ad60823798d56c2a9ec0313`; runner SHA-256 `512a78b076966859ef61877306c4c425d6b1902299752be332680f4f7735df0a`. Both complete Step 4b sequences were verified under prior registration `f477cfb9cce04e4a522ae2c04630ea3bbc0447ea7c772e0550b4746d08448ee6`; their four stage records and outcome hashes remain unchanged.

## [2026-12-13] analysis correction | Step 3 grouped-AUC label key
- Review of the first analysis output found that all 25 rows were marked censored because the scorer searched for `label`, whereas the frozen rows store `label_ge2pct`. Correct the lookup and rerun analysis; the first AUC output is invalid and will be replaced. No outcomes or registered target definitions change.
- Registered the analysis-only correction before rerun: registration SHA-256 `c71389d392b994e1a1378545e4a45422efb4573999954b6523b0625c50bac409`; runner SHA-256 `1fff25d1765a56c3c1ab2e8bbbed39813176c45c98d2a9c4cea6e955a3ab87af`. The frozen labels are 23 positives and 2 negatives among 25 states; grouping, folds and thresholds are unchanged.

## [2026-12-13] results | Consumed-data near-boundary and ceiling Steps 3–4
- Completed 600 Step 3, 500 Step 4a, 96 Step 4b, 72 Step 4c candidate replays and 30 native parity controls on consumed training data only. No new windows, evaluation traces, held-out seeds or model training were used.
- Step 3 found ≥2% candidates in 23/25 states. Grouped AUCs: structural 0.043, state-only 0.739, combined 0.543 (23 positives, 2 negatives; near-boundary, no transformer threshold met). Step 4a best-found changes were −0.95% to −11.70%; none reached 20%. Step 4b full-run sequence changes were −13.05% and −3.61% on two traces; Step 4c qualifying candidates appeared in two selected high-demand ExCamera states, not the one medium state.
- Recorded accepted-artifact CPU sum: 27.54 CPU-hours versus 13.22 estimated; retries and failed harness attempts were not fully recorded. Step 2 provenance remains blocked (0 conservative, 105 optimistic rows, 14,464 unresolved outcome files); no laptop sync, fresh evaluation, model training or direction closure. Full tables and caveats are in [[outcome-supervised-window-study]].

## [2026-12-13] results | Retrospective within-state ranking
- Used saved Step 3 candidate lists only: 23 eligible states (≥2 unique alternatives and ≥2% best-found P99 improvement), spanning 16 source rows; 25 candidate layouts per state including F7. Matched arrival, cohort and service-draw hashes were checked. No simulator or new replay ran.
- Leave-one-source-row-out structural Ridge (3 structural features) scored nDCG@3 0.079, mean Spearman −0.072, top-1 0/23. Full-feature Ridge scored 0.324, −0.007, 1/23; the frozen full Ridge reference scored 0.321, 0.021, 2/23 (descriptive only). Structural ranking was lower than cross-fitted Ridge in 14 states, tied in 4, and higher in 5.
- Decision: close the structural Graph–Set ranking direction for this saved candidate family; it adds no demonstrated ranking benefit. The full Ridge also rarely selected the best layout, so this does not establish that the available headroom is reliably captured. Step 2 provenance remains blocked; no new windows opened, no model training, no commits or pushes. Analysis artifact and caveats are in [[outcome-supervised-window-study]].

## [2026-12-13] analysis | Saved placement wins and harms
- Matched seven material Ridge wins and eight harms to their saved F7 controls across 13 source rows. Inspected decision-time queues, busy counts, stage coverage and replica movement. All eight harms were at the first re-layout. Seven began with empty queues, and move counts overlapped.
- Largest shuffle host share increased more in wins (median +75 vs. +50 percentage points). Win AUC was 0.893 pooled and 0.900 at the first re-layout. All wins concentrated shuffle on one host, as did two harms, including a +88.95% P99 regression. This is a hypothesis about shuffle placement, with no reliable guard shown. Recorded the cases and reproducible analysis in [[outcome-supervised-window-study]]. No new replay or guard fitting.

## [2026-12-13] registration | Saved-data shuffle-concentration guard
- Registered a binary one-host shuffle rule with a cluster-wide BUSY threshold of 29, derived as the rounded-up midpoint of the motivating pair's 51/6 busy counts. The candidate action is selected without outcomes by minimum replica relocations from F7's target, then candidate ID.
- Frozen source-row groups before outcome access: exclude all 13 rows that generated the 15 cases; evaluate the remaining 19 rows, all four decision points, and all four workload banks. This yields 76 held-out states per workload; the rule itself is scoped to MapReduce.
- Bank-only manifest recorded seven MapReduce input states that trigger the rule. No held-out outcome metrics were opened, no additional simulations or training were run. Registration, freeze manifest, and runner are under `results/host-network/outcome-window-study/near-boundary/` and `output/data-analysis/`.

## [2026-12-13] correction | Shuffle-guard analysis aggregation
- The first evaluation pass loaded saved outcomes and formed per-state comparisons, then stopped because the aggregate helper expected `selected_category` while rows used `selected_outcome`. The second stopped at bootstrap initialization because NumPy was unavailable. Neither wrote a result table or summary or launched a replay.
- Corrected the field-name mismatch and replaced the bootstrap dependency with deterministic standard-library sampling. Registration, candidate choice, threshold, source-row split, saved outcomes, and metrics are unchanged. The amendment records the code-hash chain and frozen-manifest hash.

## [2026-12-14] registration | Bounded mover-disabled placement continuation
- Corrected the prior evidence scope: 1.09% is the average best-candidate improvement across 32 MapReduce validation banks, not a global placement bound; the 121/271 redirects are from four different traces than the eight P99 evaluation outcomes; correlations 0.619 (p=0.102) and 0.723 unadjusted (p=0.043), n=8, are directionally supportive but unresolved.
- Froze 5 MapReduce and 5 ExCamera states from saved validation banks using a centered systematic sample of eligible states, sorted by source row, trace offset, seed and decision number; chose each bank's lowest-P99 non-F7 candidate, ties by candidate ID. The exact state IDs, bank checksums and candidate IDs are in `output/data-analysis/mover-disabled-diagnostic-freeze.json` (SHA-256 `8440524d23e5efb0bcd158b3bb4e9ed6d36eea9ade5e7900ffa1e493ad33a431`).
- To reproduce the saved decision states, the mover remains active through each matched prefix and is disabled in both branches from the selected callback onward. F7 re-layout, late binding, lifecycle and layout-induced forced requeues remain active. Advantage is `P99(F7) - P99(alternative)`; mover interaction is the change in this advantage relative to the saved mover-enabled outcomes. Support requires growth on at least 3/5 states in each workload; no-growth requires growth on at most 2/5 in each; all else is mixed. No outcomes were opened and no replay was launched before this registration. The four-workload readiness forecast remains primary and unaffected.
- Initial launch stopped before the first simulation because the standalone runner did not add the repository root to the import path. Fixed the launcher, regenerated the implementation checksum in the freeze manifest, and revalidated all frozen source and code hashes. No branch outcome or simulator replay was produced by the failed launch.
- The first mover-disabled branch completed but was not saved because the harness mistook scheduled no-op mover callbacks for active mover execution. Corrected the assertion to distinguish suppressed callbacks from calls to the mover implementation; one replay attempt was discarded and must be repeated. The selected states and interpretation remain unchanged; the updated freeze includes the corrected code checksum. No result from the discarded attempt enters the analysis.

## [2026-12-13] results | Saved-data shuffle-concentration guard
- Evaluated all 76 MapReduce states from 19 non-generating source rows; the 15 hypothesis-generating cases and all states from their 13 rows were excluded. The frozen rule applied in 7 states, selecting 2 wins, 1 neutral, and 4 harms.
- Win-opportunity recall was 40% (2/5); harm exposure was 57.1% (4/7); applied precision was 28.6% (2/7), with a 57.1% harm rate among applications. The 95% row-bootstrap interval for recall minus harm exposure was −45.0 to +13.6 percentage points. The registered gate failed; no model training, new trace, or simulator replay followed.
- Complete per-state table, grouped folds, registration, freeze manifest, and analysis amendment are linked from [[outcome-supervised-window-study]].

## [2026-12-13] results | MapReduce Graph–Set variance characterization
- Recorded the shuffle-concentration + busy-count guard as failed and closed for this candidate family: 7/76 triggers yielded 2 wins, 1 neutral and 4 harms; busy counts overlapped and did not distinguish wins from harms. The motivating 12119/12133 contrast is confounded, not causal. No set-transformer guard comparison was run because the 15 labeled cases and seven triggers were insufficient.
- Analyzed only the eight saved MapReduce final-development comparisons (eight distinct source rows; all medium demand). Graph–Set was lower than F7 on 5/8 by strict sign, with arithmetic mean P99 1.2417 s vs 1.2575 s; it won against Ridge on 3/8 and failed the registered recurrence gate despite a 3.53% paired geometric-mean advantage.
- First-decision Graph–Set score spread perfectly separated the same-sample 5 wins from 3 losses at a post-hoc midpoint of 2.1493×10⁻⁵. This is exploratory and unvalidated; F7 full-run P99 is an outcome, exact replica relocation churn was not saved, and the evaluation did not use a demand gate. Analysis artifacts are `output/data-analysis/graph_set_eval_variance.py` and the adjacent result JSON/CSV. No fresh trace, simulator run, model training, commit or push.

## [2026-12-13] results | Cross-workload score-spread check
- Applied MapReduce's saved midpoint spread cutoff unchanged to the paired Video, ExCamera and ML evaluation records. Arrival and completion-cohort hashes matched for all 24 records; each workload reused the same eight source rows. Using a descriptive ±1% near-tie band, Video was 2/4/2 wins/ties/losses, ExCamera 3/4/1, and ML 0/8/0.
- Source-row bootstrap Spearman intervals for spread versus Graph–Set ΔP99 all included zero on the three other workloads. Video and ExCamera point in the opposite direction from MapReduce; ML points the same way but all outcomes are near-ties. The cutoff pattern does not replicate on at least two other workloads, so close the gating hypothesis as MapReduce-specific and post-hoc.
- Corrected the evaluation framing: final Graph–Set comparison used F7 count targets and up to three MILP-generated alternatives at each scheduled re-layout, without a demand gate. The final-development result remains a variance-limited aggregate advantage; no new traces, runs, training, architecture variants, commits or pushes. Script and per-trace outputs are in `output/data-analysis/graph_set_score_spread_crossworkload.py` and `results/host-network/outcome-window-study/near-boundary/`.

## [2026-12-13] results | Saved MapReduce input-gap comparison
- Froze the saved-bank split before fitting: 24 MapReduce training source rows / 96 banks and eight validation rows / 32 banks. The eight final controller-only traces remain descriptive because their candidate banks are not archived. The freeze records the split, HOST-1 profile, every bank checksum and metrics at `results/host-network/outcome-window-study/near-boundary/input-gap-comparison-freeze.json` (SHA-256 `bb67e4d912f952cf11f5b1381c5fde8c5a5b485813d0798688599b72a6a02119`).
- Compared old-input Graph–Set, revised Graph–Set with per-function queues/counts/HOST-1 transfer seconds, and revised Ridge with the same added signals. The primary metric was saved-bank selected P99 versus F7 with ±1% near-ties; regret, top-1 and nDCG@3 were secondary. No new simulations, traces or service draws were opened.
- On 32 validation banks: old Graph–Set mean selected P99 1.2894 s (0.9914 geometric ratio to F7; 5/26/1 wins/ties/losses; regret 0.00337 s); revised Graph–Set 1.2980 s (0.9979; 5/25/2; regret 0.01198 s); revised Ridge 1.3096 s (1.0043; 0/31/1; regret 0.02356 s). Revised Graph–Set beat revised Ridge in aggregate (geometric ratio 0.9936; 8 banks lower versus 4 higher), with slightly higher nDCG@3 (0.954 vs 0.941) but lower top-1 rate (62.5% vs 68.8%); it did not improve selected P99 over the old adapter.
- Decision: the revised inputs did not explain or improve the strongest old-input Graph–Set result. The result is a bank-selection diagnosis, not a closed-loop controller result. Script SHA-256 `9279e7a7582dd833d34255feed3e412b0511a051533955612402dd174965a8ee`; outputs are under `results/host-network/outcome-window-study/near-boundary/`.

## [2026-12-14] preregister | Four-workflow forecast placement headroom
- Registered matched F7, simple route-aware and hindsight forecast placement on MapReduce, ML, Video and ExCamera, with per-workload P99, feasibility, matching checks and an explicit development gate. See [[f7-four-workflow-forecast-headroom]].
- The saved input-gap comparison has a checkpoint-copy defect; its published conclusions need correction. This protocol opens no traces, runs no simulations and holds transformer training.

## [2026-12-14] preregister | Multi-workflow forecast extension
- Added a conditional mixed-workflow extension to [[f7-four-workflow-forecast-headroom]], with both workflows visible to the simple comparator, matched arrivals and service draws, and a +5% per-workflow F7 P99 guard. Recorded the verified saved-data inventory, HOST-1 scope and unresolved trace provenance.
- Held for review. Trace count, scenario schedule, recurrence and implementation details require a pre-outcome amendment; no extension traces reserved or runs started.

## [2026-12-14] implementation | Forecast headroom instrumentation
- Added an opt-in F7 observer for current workflow progress and separately recorded readiness/first-queue-destination events. Paired 40-second consumed-trace engineering runs passed event-hash, completion, P99 and move parity across all four workloads. See [[f7-four-workflow-forecast-headroom]].
- Full matching, keyed-draw parity, trace reservation, the forecast algorithms and the allocator remain open. No registered comparison or model training started.

## [2026-12-14] analysis | Saved downstream-activity check
- Inspected eight saved MapReduce evaluation traces. Full-run Graph–Set move count versus absolute Graph–Set/F7 P99 change had Spearman 0.619 (n=8, p=0.102); individual move times and interval queue/P99 records are unavailable. The 121/271 late-binding redirects were observed in a different four-trace audit and cannot be paired with these eight traces. See [[f7-four-workflow-forecast-headroom]].
- The association is descriptive and does not establish causality. At the requested 101 s planning rate, two mover-disabled replays cost 202 s per state per workload before overhead. The readiness forecast registration remains active. No replay or training was launched.

## [2026-12-14] results | Bounded mover-disabled placement comparison
- Completed the 20 frozen branches on five saved MapReduce states and five saved ExCamera states. All branch pairs matched their saved pre-decision state, arrival stream, initial layout, complete request cohort and keyed service-draw map. The mover was disabled after the matched callback in both branches; later re-layouts and late binding remained active.
- The registered interpretation is mixed across workloads: placement advantage grew on 2/5 MapReduce states and 4/5 ExCamera states. Thus the mover interaction is supported in selected ExCamera cases, but the shared ≥3/5-per-workload gate did not pass. This does not isolate late binding or subsequent re-layout effects.
- Kept the pre-committed mixed gate distinct from post-hoc hypotheses: after excluding two MapReduce null states, growth occurred on 2/3 non-null MapReduce states; both shrinking cases began with negative ΔP99 and became more negative; absolute differences grew in 8/8 non-null states (10 total states). The high-demand ExCamera P99 was about 101× the matched MapReduce P99. These patterns are descriptive and do not override the gate or establish a duration-scaling law.
- Scoped the mechanism finding to evidence that the periodic request mover can alter placement effects in selected ExCamera-like long-running cases; the test does not resolve late binding or later re-layouts. This is not a claim that the mover itself performs re-layouts.
- Actual cost was 399.73 CPU-seconds and 398.79 wall-seconds versus the 430.5-second planning estimate. The readiness forecast remains the primary track; its implementation and full parity gate are pending. No new traces or training were used.
- Full per-state P99 comparisons and the frozen state list are recorded in [[f7-four-workflow-forecast-headroom]].

## [2026-12-14] implementation | Readiness forecast capture
- Narrowed the initial readiness study to MapReduce and ExCamera as requested; Video and ML remain out of scope for this stage, and the multi-workflow extension stays conditional.
- Added six 10-second readiness bins over a 60-second horizon, F7-continuation labels by function/bin, first-route physical-host diagnostics, a past-only route-aware predictor, and a rate-only forecast-error comparator. The runner requires four metadata-reserved windows per workload and records parity over arrivals, starting layout, keyed service draws, event history, metrics and request cohorts. It also reports source-row-grouped forecast errors and can resume only records tied to the same frozen manifest.
- The 1.09% result is recorded as the mean best-candidate improvement across 32 MapReduce banks, not a global bound. No windows were reserved, no new outcome runs or training were opened, and the full P99 hindsight comparison remains blocked because the placement allocator still has a provisional objective that must be frozen and hand-checked.

## [2026-12-14] implementation | Readiness allocator and matched P99 runner
- Froze the initial stage to MapReduce and ExCamera, with a 60-second horizon and six 10-second readiness bins. The readiness capture runner now checks native-F7 instrumentation parity and compares the route-aware predictor with a rate-only error reference; forecast errors are also grouped by source row.
- Specified the shared F7/simple/hindsight allocator as a first-order queue-work proxy in seconds plus nominal cold-start cost, with F7's counts, capacities and addition/removal budget enforced by the MILP. Added an import-safe matched outcome runner that requires the frozen native reference, exact keyed draws and complete request-cohort parity before a P99 record is eligible.
- This specification supersedes the earlier log note that the allocator formula remained provisional. The implementation and outcome runner have not been hand-checked or parity-run; no development windows have been reserved, and no new simulator outcomes or model training were opened. The P99 gate remains pending those checks.

## [2026-12-14] implementation | Readiness study freeze safeguards
- Aligned the allocator implementation with the dated preregistered formula: queue-work linearization plus nominal startup cost for added replicas; HOST-1 rates remain in the route-aware forecast and reported diagnostics, not as a second allocator weight. Clarified that the MapReduce/ExCamera amendment supersedes the earlier four-workload plan for this live stage.
- Added frozen hashes for simulator/controller source, scenario profiles, workflow definitions, the Azure development-count cache, and Python/NumPy/SciPy versions. The runner rejects stale references, repeated source rows/seeds within a workload, and incomplete whole-run readiness labels before hindsight placement.
- No windows were reserved and no simulator outcome or training run was launched. The allocator still needs its hand-checkable review and parity checks; fresh-window provenance remains unresolved and must be addressed before reservation.

## [2026-12-14] verification | Readiness allocator hand-check
- A synthetic 2-node/2-function check selected the known opposite-node demand layout (`[[0,2],[2,0]]`) over F7's target (`[[2,0],[0,2]]`), and a zero-demand tie retained F7's target. The HiGHS solve was optimal in both cases. This verifies only the small objective/fallback examples; it is not simulator parity.
- No fresh trace manifest, forecast capture, P99 comparison or model training was run. The readiness study remains blocked on metadata-only trace reservation under the unresolved provenance record, followed by full native-reference and matched-branch parity.

## [2026-12-14] verification | Readiness development reservation and observer parity
- Reserved eight development windows, four each for MapReduce and ExCamera, with manifest SHA-256 `abde4381d0fad3476233224c6d1d189e96f9d313c8c321d61dc96c1bc6cc72d6`. Known metadata exclusions were applied, but historical rowless outcomes and unscanned files prevent certification of global independence; all results carry a limited-provenance development label.
- All eight plain-versus-observer F7 pairs passed arrival, initial layout, keyed draws, event history, metrics, request cohort, readiness-event coverage and full-horizon checks. There were 15 eligible decisions per trace. This is native-observer parity, not forecast accuracy or counterfactual parity. No P99 placement comparison or model training was run. See [[f7-four-workflow-forecast-headroom]].

## [2026-12-14] results | Readiness forecast accuracy and comparator defect
- Captured all eight reserved development windows with native F7 parity and full readiness-event coverage. Pooled function/bin WAPE: MapReduce simple 90.75%, rate-only 16.78%; ExCamera simple 59.41%, rate-only 35.16%. Simple host/bin diagnostic WAPE: 91.28% and 68.02%. These are development results with limited provenance, not independent formal evaluation.
- The simple predictor projects future arrivals' roots but omits their downstream tasks. Its high error is therefore confounded by an incomplete comparator; a transformer advantage is not established. Correct and verify that omission before any further comparison, and treat these windows as consumed. No placement-policy comparison or training was run. Details: [[f7-four-workflow-forecast-headroom]].

## [2026-12-14] results | Timing-aware readiness correction on consumed traces
- Before rerunning, froze a past-only per-task empirical readiness-delay correction and its code hashes, and recorded a two-gate forecast-then-placement rule. All eight reruns matched saved arrivals, event hashes, keyed draws and completion cohorts and passed observer and label-coverage parity. No new windows, training or placement-policy comparison were run.
- Pooled WAPE on consumed traces was 16.68% corrected versus 16.78% rate-only for MapReduce, and 32.68% versus 35.16% for ExCamera. Late-bin residuals include both bias and larger centered variation; this is descriptive, not proof of an irreducible noise floor. Detailed function/bin errors and peak ties are in `output/data-analysis/readiness-forecast/consumed-error-breakdown.json`. Results and limitations: [[f7-four-workflow-forecast-headroom]].

## [2026-12-14] analysis | Readiness residual and conditional ExCamera registration
- Verified the corrected predictor uses function/node queues and nominal service times, plus observed past arrival-to-readiness delays and fixed HOST-1 rates. The saved captures do not supply decision-time occupancy, actual service residuals or cross-function completion lags; HOST-1 has no modeled host latency variance.
- The exploratory correlation of historical rate acceleration with normalized signed readiness residual met the requested 3/4 sign-and-magnitude rule in both workloads, but exact operationalization was selected during analysis and the four traces are few. It is not grouped cross-validation or proof of learnability; see `output/data-analysis/readiness-forecast/residual-rate-acceleration.json`.
- Registered a conditional ExCamera-only forecast-accuracy follow-up for review, with a pre-training 10% relative WAPE margin for both encode and reencode against the better simple baseline. This revises the earlier provisional 3-point margin before training; peak-bin accuracy is dropped. No windows reserved, model trained, or placement comparison run. See [[f7-four-workflow-forecast-headroom]].

## [2026-12-14] analysis | Readiness rate-acceleration follow-up
- Corrected the significance claim: only two of four original ExCamera per-trace p-values are below .05; p≈.0005 is unsupported because the decisions are serial and the signal/residual were selected post hoc. The exact 3/4 sign-count probability is 5/16 for a specified direction and 10/16 for either direction.
- Reconstructed arrivals from the frozen inputs and verified all eight archived arrival hashes. ExCamera median arrival-to-readiness delays were 54.955 s for rebase and 27.749 s for reencode, versus 0.007 s for encode; these delays partly fit but do not fully explain the residual sign pattern. The negative aggregate correlation recurred in 3/4 ExCamera traces under signed-count, log-stabilized and normalized residuals. Per-function results show signal in encode, rebase and reencode; the registered encode+reencode target remains unchanged.
- Added a source-row leave-one-out linear rate+acceleration comparator and an acceleration correction to the existing five-class simple predictor. On the 13 acceleration-available decisions, the latter WAPE was 46.42% encode and 28.07% reencode, versus 47.58% and 28.23% for the existing corrected predictor; the rate+acceleration OLS was 45.63% encode and 30.97% reencode. These consumed-data fits are descriptive and not independent evaluation. Details and complete per-trace tables: [[f7-four-workflow-forecast-headroom]] and `output/data-analysis/readiness-forecast/rate-acceleration-followup.json`.
- The 10% relative WAPE gate remains for both encode and reencode; fresh-data coefficients must be fit on training rows only, the baseline frozen before test, and Graph–Set given the same signals. The ExCamera-only study is conditionally eligible but remains unreserved: no new windows, simulator outcomes, transformer training or P99 policy comparisons were run.

## [2026-12-14] correction | Readiness baseline fairness and target table
- Clarified that the original corrected simple predictor was frozen, while both acceleration-augmented variants were fit leave-one-source-row-out. The two-feature OLS beating the frozen predictor on encode therefore does not isolate feature richness; the future baseline must compare all four candidates under a training-only fit/selection procedure, per function, with the selected baseline frozen before test.
- Recorded the all-four-candidate consumed-data references: encode 45.63% (OLS; illustrative 10% target 41.07%), reencode 28.07% (corrected simple+acceleration; target 25.26%), and rebase 18.97% (corrected simple+acceleration; target 17.07%). Rebase remains outside the encode+reencode primary target because it was identified after that target was set; it may be added only through an explicit revised registration before fresh outcomes.
- Corrected the pipeline interpretation: the delay data do not explain the sign flip; encode's 0.007 s median delay and negative association on 3/4 traces show pipeline delay is not a sufficient explanation. The residual mechanism remains unknown. Reservation remains on hold pending explicit target/baseline choice; no new windows, training, or outcome runs were opened.

## [2026-12-14] registration | ExCamera readiness baseline protocol and training reservation
- Froze the four baseline candidates, their fixed/fitted status, source-row leave-one-out WAPE selection, training-only refit, tie rule, and the 10% relative WAPE target before trace selection. Corrected simple and rate-only remain fixed algorithms; their distinctions and past-only online history are explicit in [[f7-four-workflow-forecast-headroom]].
- Preserved Option A: encode and reencode remain the primary targets; rebase's 4/4 residual sign pattern is recorded as a post-hoc follow-up only if the primary endpoint fails. Four ExCamera training windows were reserved from metadata only: seeds 160199, 160367, 160390, and 160489 on distinct source rows 104, 45, 87, and 137. Reservation script SHA-256 `7bc713e90480344ba85119f892d2c259d69f1be6dcb0e88a52ba510bb1b3291e`; whole-file manifest SHA-256 `780d67cca0601d355c59f8f5809d7030714e9c1261da70eb341f874a5b46dcb6`. The JSON's embedded hash `fc70186db611777ff1f2ced5532b01dbbaacd134cf5b2c916eba50aceb4d149b` hashes the payload before its self-checksum field was inserted.
- The metadata scan read 20,895 metadata files and 73 reservation/manifest files; it opened no simulator outcomes or readiness labels. Historical rowless outcome files leave the previously documented provenance limitation. Four separate test rows remain unreserved until the training-derived baselines and targets are frozen. No training outcomes, fitted coefficients, parity runs, test outcomes, or P99 placement comparisons have been opened or run.

## [2026-12-14] design | MODRL paper adaptation for an online learned router
- Read the supplied complete Wang et al. 2025 paper and compared its GAT/LSTM, Set Transformer, Dueling Double DQN and prioritized replay design with the repository's Graph–Set router and nine-rollout PPO study. Recorded the existing near-F7 MapReduce result and concrete input/training restrictions without attributing causality from code inspection alone.
- Created [[modrl-paper-adaptation-plan]] with a practical routing adaptation, dynamic request/cluster inputs, a separately identified runtime-history ablation, masked event-driven D3QN transitions, an auditable tail-latency reward surrogate, all-four-workload training and evaluation, compute-budget review, and comparisons against both simpler learned routing and end-to-end baselines.
- The plan treats competitive learned performance as a legitimate study aim and preserves attribution to the paper and F7. It is a design for review, with proposed budgets and gates requiring a separate registration before execution. No new reservation, simulator run, baseline fit, or model training was launched.

## [2026-12-14] review | MODRL router implementation plan
- Independently reviewed [[modrl-paper-adaptation-plan]] against the supplied full paper, study records and router code. Recorded the verified completion-time zero-head parity reference, Azure provenance limitation, historical results and pending decisions in [[modrl-paper-adaptation-review]].
- Clarified that the router split is unreserved pending the source/provenance decision and that availability of live graph and incoming-work features remains to be checked. Historical results, prior gates, and the separate readiness reservation were preserved. No simulator runs, training, or outcome collection were performed.

## [2026-12-14] implementation | MODRL-inspired Graph–Set D3QN router
- Implemented the online Graph–Set and information-matched padded-MLP dueling Q models, masked Double-DQN update, prioritized replay, elapsed-time discount, event-integrated tail-excess reward, and atomic checkpoint hash verification. Connected the scorer to F7's existing root and single-parent late-bind callbacks without an F7 routing fallback; simulator task-state tracking is opt-in for this scorer.
- Added candidate-specific workflow locality features, per-function/node active queue and lifecycle state, and small unit tests for zero-head completion-time ranking, node permutation, reward integration and live observation construction. Completion-time routing is the zero-head parity reference; native F7 remains a performance reference.
- Python syntax compilation passed. The active system Python lacks NumPy, PyTorch and pytest, so unit tests and full-run parity remain unverified. The Azure provenance result remains 0/200 globally clean under the conservative audit; no split was reserved, and no training or new simulator outcome was run. See [[modrl-paper-adaptation-plan]] and [[modrl-paper-adaptation-review]].

## [2026-12-14] review | MODRL router implementation hardening
- An independent code review confirmed the zero-head reference is completion-time routing and identified scorer reuse across runs plus uncommitted multi-root choices as transition-integrity risks. Training now requires resettable per-run reward state and an explicit episode transition cap; incomplete root plans discard that episode, and completed reward payloads are released.
- Local review also fixed root provisional-storage double-credit and pre-first-decision tail accounting. Added request-age inputs, training-only observation normalization, and a true prioritized-sampling probability floor, with focused unit checks. Syntax and wiki checks remain the only available verification because NumPy, PyTorch, and pytest are absent; no full simulator parity, training, reservation, or new outcome run occurred.

## [2026-12-14] decision | MODRL router study scope
- The researcher selected Graph--Set versus an information-matched MLP as the primary claim, a small MapReduce-first pilot, expansion only after a pass, documented limited-provenance development evidence, the current D3QN and reward unchanged, and overhead reporting without a hard cutoff.
- The exact numeric Graph--Set/MLP margin, recurrence rule, training budget, and source-row manifest remain to be frozen in the preregistration. No split was reserved and no training began.

## [2026-12-14] implementation | MODRL zero-head parity harness
- Added `testbed/diag/modrl_router_parity.py` for full-run parity of zero-head Graph--Set D3QN against deterministic completion-time routing across MapReduce, ML, Video, and ExCamera. The script records matched arrivals/layouts, decision-stream hashes, metrics/event hashes, and code/input hashes; syntax compilation and `git diff --check` passed.
- Parity did not run: this workspace lacks NumPy, PyTorch, and pytest, and SSH to both supplied hub addresses was refused on port 22. No files were transferred, no simulator runs or outcomes were collected, and no training started.

## [2026-12-14] result | MODRL zero-head parity gate
- Corrected the initial environment limitation by running in isolated `/tmp` workspaces on the researcher-provided edge-2, edge-3 and edge-4 machines; existing project checkouts were untouched. Focused zero-head checks passed (2 passed). The exact zero-head shortcut matched deterministic completion-time routing on all four workloads at seed 1307, including every route choice, arrivals, initial layout, keyed task draws, metrics and event hashes (608,115 routing decisions total).
- The unshortened neural path independently passed ExCamera parity for 6,480 decisions; its run was 42.77 s versus 6.62 s for the reference, with mean scorer time 6.20 ms and P95 8.48 ms. Unshortened MapReduce and ML attempts were stopped before paired results at simulated times 683.26/1,560 s and 663.68/1,560 s because observation construction became too slow as active work grew; these are incomplete diagnostics, not parity outcomes. Partial files and all completed records are preserved under `output/data-analysis/modrl-router-parity-v1/`.
- Updated [[modrl-paper-adaptation-plan]], [[modrl-paper-adaptation-review]] and [[modrl-zero-head-parity-results]]. No model was trained, no formal evaluation trace was opened, and no training/test split was reserved. The numeric Graph–Set/MLP margin, recurrence rule, training budget and row manifest still require a preregistration.

## [2026-12-14] result | Full-neural MapReduce parity and same-state audit
- Completed the unshortened Graph–Set zero-head path on MapReduce seed 1307. It matched deterministic completion-time routing at all 313,857 root/late-bind decisions, completed all 34,409 workflows, and matched arrival, initial-layout, keyed-duration, metric and event hashes. The 100-state live-feature audit had no mismatches; the 50-state direct full-forward audit had no action mismatch (maximum within-state score spread 2.98e-8).
- The full scorer required 2,511.59 s versus 130.95 s for completion-time routing; mean decision-scoring time was 7.51 ms and P95 18.50 ms. This is measured controller overhead, not a simulator-time penalty. The completed run and source snapshots are in `output/data-analysis/modrl-router-parity-v1/full-forward-mapreduce-v7/`.

## [2026-12-14] registration | Bounded MapReduce Graph–Set versus MLP D3QN pilot
- Reserved three training rows (seeds 20031, 20087, 20136; rows 79, 112, 178) and three development rows (20246, 20325, 20355; rows 184, 43, 141) using metadata only. The six rows are distinct and excluded from identifiable historical rows, but global provenance remains limited because rowless outcome files could not be resolved.
- Froze the Graph–Set versus information-matched MLP primary comparison, 2% geometric-mean P99 margin, win on at least 2/3 development rows, F7 guards (≤5% geometric-mean and ≤10% on any row), D3QN/reward, three episodes per model, 768 updates per model, 24-cell budget, no checkpoint selection and descriptive-only n=3 uncertainty in [[modrl-graph-set-mlp-mapreduce-pilot]]. No reference outcomes, training episodes, development outcomes or formal evaluation data have been opened.

## [2026-12-14] amendment | Pilot interpretation before development outcomes
- Clarified that the 2% Graph–Set/MLP threshold applies to the geometric mean across all three development rows; the separate recurrence condition is lower P99 on at least 2/3 rows, without a per-row 2% requirement. The F7 guard remains geometric-mean ratio ≤1.05 and no row >1.10.
- Recorded that the pilot uses one fixed network initialization per architecture and three training episodes per model (one per training row), so a pass is suggestive and a failure is weak evidence. A powered confirmatory study is considered only if both the representation gate and F7 guard pass. These are interpretive clarifications; the numeric gates and model settings did not change.

## [2026-12-15] diagnostic | Pilot training checkpoint and heartbeat audit
- The MLP completed all three training rows and saved its final checkpoint; all request cohorts completed. Graph–Set completed only seed 20031 and saved a 256-update recovery checkpoint, then was stopped during uncheckpointed seed 20087 at sim_t=700.56/1,560 s. No development outcomes were opened.
- The apparent 951–956 s stall was caused by monitoring stale per-seed heartbeat files, not a simulator hang: heartbeat writes occur only every 1,024 popped events after the wall interval, with no forced final write. Completed MLP episode records confirm normal termination. Graph–Set's first episode likewise completed and then advanced to the next seed.
- Saved scorer profiles show Graph–Set at 7.26 ms mean / 8.92 ms P95 versus MLP at 2.98–3.16 ms mean / 3.66–4.05 ms P95. The Graph–Set stop traceback was inside a PyTorch linear forward call. The exact active-workflow count, per-function queue depths and last event kinds were not captured; no live MLP stack remained to collect.
- Estimated Graph–Set training remaining from the saved checkpoint is approximately 1.5–1.9 hours. Training remains paused pending a decision; no model was resumed or optimized.
- The saved Graph–Set and MLP training records carry different freeze-file hashes. Direct manifest comparison found only registration wording / interpretive additions; seeds, numeric gates, reward, architecture and training settings match. Both exact manifests are archived under the pilot output directory. No development outcomes were opened, and no active job remains on either helper.

## [2026-12-15] result | Graph–Set training resumed and completed
- Resumed from the seed-20031 checkpoint without changing code, inputs, or settings. Re-ran seed 20087 from its beginning, then completed seed 20136. All three Graph–Set training episodes completed their request cohorts, retained 4,096 transitions each, and applied 256 updates per row (768 total); the final checkpoint and per-episode records are saved under `output/data-analysis/modrl-graph-set-mlp-pilot-v1/training/`.
- Total recorded Graph–Set episode wall time was 7,087.10 s (118.12 min). The final checkpoint SHA-256 is `280c2fe53dc39b244520f954326619b5e950efc805865134f05a3da1d54cdda4`; the frozen training-input hash remains `a1bc83aac89fbf0e45d3e186b09ddcc2999467bfd8312cbe6daae7f60a8037ed`. MLP remains under its separate archived hash `0ea6ba1a4e55cb50ed5740d99320a47639387d1f90634073e2b763050c3b8ca0`; the recorded differences are registration/interpretive wording, not training settings.
- The run completed despite a brief stale heartbeat near simulated time 960 s; the episode record and checkpoint confirm completion. Development outcomes remain unopened. Detailed row metrics, draw hashes, scorer timing, and artifact hashes are recorded in `output/data-analysis/modrl-graph-set-mlp-pilot-v1/training/training-resume-completion.json`.

## [2026-12-15] run | Matched Graph–Set versus MLP development pilot
- Rechecked the frozen-input checksum and all 63 hashed source files, the training-only normalizer, both final checkpoint hashes, and the three reserved development rows on edge2, edge3 and edge4. All checks passed; no development result files existed before launch.
- Started the registered four arms (native F7, completion-time, Graph–Set D3QN, information-matched MLP D3QN) for seeds 20246, 20325 and 20355. Each row's arms run sequentially on one helper; the three rows run in parallel. Formal evaluation data remain closed. Worker assignments and process IDs are recorded in `output/data-analysis/modrl-graph-set-mlp-pilot-v1/development-launch.json`.

## [2026-12-15] result | Graph–Set versus MLP MapReduce pilot
- Completed all 12 development cells. The registered summary verified matching arrivals, initial layouts, keyed service draws and completion counts across the four arms for each row.
- Graph–Set had higher P99 than MLP on all three rows. Its geometric-mean P99 ratio to MLP was 1.0375, with a descriptive source-row bootstrap interval of 1.0207–1.0538. The primary gate failed. The ratio to F7 was 1.0431 and the F7 guard passed.
- The pilot uses three development rows and one network initialization per model. The result is exploratory. Formal evaluation remains closed. Results are in `output/data-analysis/modrl-graph-set-mlp-pilot-v1/development-summary.json`.
## [2026-12-16] result | Block SA versus large-neighborhood SA
- Compared both methods on five consumed MapReduce states, with 12 candidate replays per method per state. All 120 candidate replays matched the reference arrival, service-draw and completion-cohort hashes; five F7 reference replays reproduced saved metrics.
- Large-neighborhood search achieved at least 2% lower best-of-budget P99 than block SA on 0/5 states. Block SA produced 26/60 candidates worse than F7; large-neighborhood SA produced 32/60. These are exploratory search results on selected states and include hindsight selection.
- The registered recurrence gate failed. No Graph–Set versus Ridge comparison was started. Search CPU totals were 3,528 s and 3,374 s respectively, dominated by simulator replays. Results and the preflight schema correction are recorded in `results/host-network/outcome-window-study/lns-block-comparison-v1/`.

## [2026-12-15] result | Reduced-feature block-SA surrogate
- Completed 360 matched candidate replays on 30 states, then trained three Graph–Set initializations and a Ridge comparator. The source-row-disjoint split uses previously consumed data.
- Held-out mean within-state Spearman was 0.303 against 0.5. The common-score predicted-search gate passed 4/5, which does not establish a realized gain. Stopped before gated replay validation.
- Signed log-P99 error correlated with recorded mover activity (−0.739, row-bootstrap interval −0.976 to −0.409). This post-decision association cannot establish causation. See [[block-sa-surrogate-test]] and `results/host-network/outcome-window-study/surrogate-reduced-v1/` for the diagnostic, costs and limitations.

## [2026-12-15] result | Mover-history placement ranking
- Verified full-run instrumentation parity with 392 captured mover relocations and identical arrivals, completed workflow makespans and event hash.
- Collected 96 matched candidate outcomes over 16 limited-provenance MapReduce development rows. On four held-out rows, mean within-state Spearman was 0.342 for Graph–Set, 0.432 with history, and 0.693 for Ridge with history. All selected F7 on all four states, with a worst 8.54% candidate-bank regret.
- Fitting implementation was frozen after collection began and before inspecting outcome values. See [[block-sa-surrogate-test]] for provenance, feature and sample-size limitations.

## [2026-12-15] result | Balanced placement candidate bank
- The preceding 80-candidate bank contained 4 small, 27 medium and 49 large changes from F7, with 0, 0 and 7 material P99 wins in those bands.
- Registered and replayed one feasible candidate in each band on each of 16 previously consumed MapReduce states. Branch arrival, cohort and keyed service-draw hashes matched. None of the 48 new candidates improved P99 by at least 2%.
- On four previously inspected held-out rows, mean within-state Spearman was 0.379 for Graph–Set with and without history and 0.329 for Ridge with history. Mean regret was 0.282%, 0.282% and 16.845% respectively, with one large Ridge error. See [[block-sa-surrogate-test]] for the four-candidate-bank and source-provenance limitations.

## [2026-12-15] result | Coordinated-exchange generator comparison
- Replayed three block-MILP candidates per state on 16 consumed MapReduce development states against three matched balanced-bank candidates. Arrival, cohort and keyed service-draw hashes matched.
- One non-diagnostic source row passed both the 2% F7 and 2% balanced-generator improvement conditions, below the preregistered three-row gate. Diagnostic seed 25013 also improved but was excluded from the count. One state's best coordinated candidate regressed 53.40% versus F7.
- The gate failed, so Graph–Set and Ridge were not trained. See [[block-sa-surrogate-test]] and `results/host-network/outcome-window-study/coordinated-exchange-v1/` for the fixed-budget, change-limit and provenance qualifications.
## [2026-12-15] result | Seven-controller outcome-supervised comparison
- Completed 128 native baseline cells against the 96 saved Graph–Set, Ridge and F7 cells. All 32 workload/window cases matched arrival and completion-cohort hashes.
- Recorded P99 and limitations in [[seven-controller-comparison]]. No model was retrained.

## [2026-12-15] query | Graph–Set against Ridge and F7
- Checked joint P99 wins, sensitivity to individual windows and the distribution of validation regret. Recorded the saved-data analysis in [[graph-set-joint-wins]]. No new simulations or fitting.

## [2026-12-15] registration | Relative-regret checkpoint selection
- Registered [[graph-set-relative-regret]] before fitting. Four grouped folds compare two checkpoint criteria on identical training paths against Ridge and F7 using the existing outcome archive. First and later decisions are separate.

## [2026-12-16] result | Graph–Set relative-regret comparison
- Completed all 12 training paths and four Ridge fits. Verified checkpoint selection and 384 out-of-fold decisions across 24 source rows. See [[graph-set-relative-regret]] for both strata and the preregistered decision.
- First-decision mean relative regret was 5.600 points for revised Graph–Set, 2.922 for seconds-based selection, 4.964 for Ridge and 2.231 for F7. The primary criterion failed. Later differences were small with 44/288 multiple-option banks. No controller rollout was started.

## [2026-12-16] query | Original Graph–Set placement choices
- [[graph-set-choice-audit]] verifies 528 decisions across the 32 archived Graph–Set runs. Of 144 calls with alternatives, 79 selected a non-F7 proposal. Seven complete runs reproduced native F7 event hashes. No simulation or fitting.

## [2026-12-16] query | Placement independence
- [[independent-placement-check]] reproduces 384 archived fold decisions. Removing F7 leaves 252 empty banks. Forced alternatives increase both material wins and harms at the first callback.
- Added a separate count-driven prototype. Verified placement without F7's proposal on 24 saved states and checked the eight one-replica packing shortfalls independently. No simulations, training or changes to the evaluated controller.

## [2026-12-16] result | Independent placement replay pilot
- [[independent-placement-check]] records 40 matched replays. No selector met the two-of-three recurrence gate in any workload. Count differences confound native F7 comparisons outside MapReduce. Training remains on hold.
- The pilot protocol spoke of candidate-family recurrence, whereas its report code tested the same selector's recurrence. MapReduce had two family-level wins across different selectors. The discrepancy was documented without retroactively changing the pilot's recorded decision.

## [2026-12-16] result | Count-matched independent placement headroom
- [[independent-placement-headroom]] records the preregistered six-row-per-workload follow-up. All 144 one-decision replays passed native parity, identical applied counts and layouts, and matched arrival, cohort and keyed-draw hashes.
- Extra independent choices beat both F7 and the simple rule by at least 2% on 0/6 MapReduce, 1/6 Video, 0/6 ML and 1/6 ExCamera rows. The registered two-row, two-demand recurrence gate stopped transformer training for this candidate family. The ExCamera win also reduced cross-host traffic; the Video win raised moves and traffic. Formal evaluation remained closed.

## [2026-12-16] development | Coverage-aware placement preflight
- [[coverage-aware-placement]] records the saved-data audit, bounded generator and allocator checks.
- Stage 4 remains on hold. The preflight found 29 eligible states and 352 distinct prospective replay branches.

## [2026-12-16] result | Coverage-aware placement Stage 4
- [[coverage-aware-placement]] records 352 matched branches and native parity on 29 states.
- Recurrence gate failed for MapReduce, Video and ExCamera. ML has five eligible states and is descriptive only. No transformer training was started.

## [2026-12-16] query | Independent placement failure analysis
- [[coverage-placement-diagnosis]] checks the saved Stage 4 shortlist and breaks down the score in three MapReduce cases. Ten states contained a 2% gain over native F7. Coverage captured one and the simple rule captured four.
- The registered stop stands. No new simulations or training.

## [2026-12-16] analysis | Placement exchange task traces
- [[placement-exchange-mechanisms]] records matched request and task traces for six consumed states. All 13 branches passed replay parity.
- The exploratory traces suggest shuffle queue displacement and workflow-specific trade-offs. No transformer was trained.

## [2026-12-16] analysis | Exchange scorer on matched states
- [[exchange-scorer-comparison]] records the deterministic scorer and matched saved-branch comparison across four workloads.
- No material 2% wins or harms in 29 states. No transformer training or fresh traces.

## [2026-12-16] analysis | Exchange scorer component diagnosis
- [[exchange-score-components]] decomposes saved candidate scores and fixed single-term ablations. Incoming and downstream penalties often rank winning layouts poorly.
- No new simulations or training.

## [2026-12-16] analysis | Route-aware exchange scorer
- [[route-exchange-scorer]] records a fixed route-proxy scorer, 13 saved-history checks and matched four-workload results.
- One ≥2% ExCamera win and no ≥2% harms on consumed states. Queue prediction remains inaccurate in several cases. No new simulation or training.

## [2026-12-16] analysis | Placement availability instrumentation
- [[placement-availability-check]] records four native matched full-run parity checks and node/function forecast comparisons.
- Captured already-sent task destinations, replica availability, all starts, and end queues. No training.

## [2026-12-16] analysis | Observed exchange scorer
- [[observed-exchange-scorer]] records four consumed matched-state comparisons and node/function forecast errors.
- Selections unchanged from prior scorer. No fresh simulations or training.

## [2026-12-16] analysis | Balanced exchange accounting
- [[balanced-exchange-accounting]] records an in-flight debit and revised replica accounting on four consumed states.
- Four native parity replays measured queue flows. The corrected scorer did not improve P99; no transformer was trained.

## [2026-12-16] analysis | Two placement scorer tests
- [[placement-scorer-two-tests]] records the blocked progress forecast and source-row-held-out current-state scorer.
- The scorer found one material win and two material harms. No simulations or transformer training were run.

## [2026-12-16] closure | Saved-data placement scorer path
- [[placement-scorer-two-tests]] records the H-B failure, the Stage 0 procedural deviation, and the incoming-term comparator limitation.
- The saved-data path is closed. Recommend writing up the bounded negative alongside [[seven-controller-comparison]]. H-A instrumentation remains unauthorized. No runs or training were started.

## [2026-12-16] result | Placement progress instrumentation
- [[placement-progress-instrumentation]] records four native F7 parity checks and readiness coverage. All passed on consumed training scenarios.
- Hindsight placement and transformer training remain unstarted.

## [2026-12-17] result | Hindsight placement pilot
- [[placement-progress-instrumentation]] records four matched one-callback hindsight branches. All retained the native F7 layout and P99. The tested allocator has no demonstrated gain on these states.

## [2026-12-17] correction | Hindsight placement feasibility
- [[placement-progress-instrumentation]] corrects the MapReduce callback to 12 and records the zero-change constraint at all four callbacks. The four ties cannot test the value of forecasting. The separate ML whole-policy result is exploratory. Saved records only.

## [2026-12-17] analysis | Saved readiness layout ranking
- [[saved-readiness-layout-ranking]] compares F7, simple and hindsight choices from the same count-matched independent bank on four consumed callbacks. All selected full-run outcomes came from matched saved branches. No new simulations or training were started.

## [2026-12-17] analysis | Why the ML and ExCamera winners ranked poorly
- [[saved-readiness-layout-ranking]] decomposes the scores and checks paired histories. ML exposed a later packing change, while ExCamera exposed delays on the final parallel input and serial stages. The packing preview is post-hoc. No new simulations or training.

## [2026-12-17] analysis | Capacity preview and critical paths
- [[packing-critical-path]] ranks 352 saved Stage 4 branches. Outside the discovery rows the two-relocation rule selected one of four opportunities. Only the broader ExCamera sensitivity showed repeated gains. Packing alone captured both. No new simulation or training.

## [2026-12-17] analysis | Transient congestion from unfinished tasks
- [[transient-congestion]] compares nominal DAG projections and packing on four saved decisions. Queue estimates remain inaccurate and no repeatable gain is established. No new simulations or training.

## [2026-12-17] analysis | First re-layout opportunity screen
- [[first-relayout-opportunity-audit]] records the frozen retrospective screen on 128 saved workload-window states. MapReduce and ExCamera pass; Video and ML fail. No new simulations or training.

## [2026-12-17] analysis | First re-layout selector comparison
- [[first-relayout-selector-audit]] compares frozen selectors on 64 matched saved banks. Ridge leads on MapReduce validation; Graph–Set leads on ExCamera validation but misses two material opportunities. Training remains on hold.

## [2026-12-17] analysis | First re-layout score diagnosis
- [[first-relayout-score-diagnosis]] compares candidate scores and linear feature contributions for the four MapReduce validation opportunities. It records input and loss differences without attributing causality. No training or simulations.

## [2026-12-17] analysis | Feature-matched ranking comparison
- [[feature-matched-ranking-study]] compared a ranking-trained Graph–Set with a refitted Ridge on a 16/4/4 split of previously consumed MapReduce rows. The four-row test favored Graph–Set descriptively, with one material opportunity. No new simulations ran.
- [[feature-matched-ranking-results]] records 1.16% geometric test P99 reduction for Graph–Set versus 0% for Ridge on four reused-source rows. Six training harms limit confidence.

## [2026-12-17] analysis | Ranking regression and follow-up
- [[feature-matched-regression-audit]] records multiple large training harms and reconciles the two Ridge comparisons. [[feature-matched-fresh-ranking-registration]] freezes a direct 8/12 held-out-row gate, pending verifiable fresh source rows. No new outcomes or training.

## [2026-12-17] analysis | Harm-weighted ranking
- [[feature-matched-harm-penalty]] reduced the three motivating training errors but lost the other-row gains and created a 53.31% regression. The old test was not rescored. [[feature-matched-fresh-ranking-registration]] records the limited-provenance follow-up amendment.

## [2026-12-17] analysis | Limited-provenance ranking follow-up
- [[feature-matched-fresh-ranking-results]] records 8 wins, 1 tie and 3 losses against matched Ridge. The frequency gate passed, while Graph–Set's geometric P99 was 1.65% worse. [[feature-matched-harm-penalty]] failed its training gate and the old test was not rescored.

## [2026-12-17] analysis | Placement abstention calibration
- [[placement-abstention-test]] records Spearman −0.273 and Pearson −0.049 on 12 reused rows. The calibration gate stopped the threshold sweep. No training or simulations.

## [2026-12-17] analysis | Boosted placement selector
- [[placement-xgboost]] compares one frozen shallow XGBoost fit with the original Ridge on saved banks. It avoided the two large Ridge harms on the 12 later MapReduce rows but missed most material wins. No new simulations or formal holdouts were used.

## [2026-12-17] analysis | Placement harm classification
- [[placement-harm-feasibility]] records weak held-out discrimination and the benefit lost at lower thresholds. No transformer training or simulations were run.

## [2026-12-17] analysis | Decision-time placement risk features
- [[placement-risk-features]] compares static exposure features with the previous classifier. Later development discrimination improved while training-fold performance remained weak.

## [2026-12-17] analysis | Separate-row risk validation
- [[placement-risk-validation]] records weak harm discrimination on 15 separate source rows. Graph–Set training remains on hold.

## [2026-12-17] analysis | Placement warning signals
- [[placement-risk-diagnosis]] traced all three early detections to a single extrapolated feature on one row. Recent mover exposure and busy capacity caught severe harms but rejected most gains. Graph–Set risk training stays on hold.

## [2026-12-17] analysis | Function-specific exchange ranking
- [[placement-exchange-ranking]] compared aggregate, per-function and per-node/function features on saved MapReduce exchanges. Later banks had no matched-size win/catastrophe pairs. Transformer training remains on hold.

## [2026-12-17] analysis | Matched placement exchanges
- [[matched-exchanges]] completed 24 parity-checked replays on six reused MapReduce rows. No alternative reached a 2% gain or 20% harm. The strict ranking test remains unresolved and transformer training stays on hold.

## [2026-12-17] analysis | Exchange size and donor exposure
- [[matched-exchange-audit]] recovers 112 same-size comparisons from prior searches, corrects the live donor reference and verifies a broader feasible generator. Full-bank selection remains unreliable. No new simulations or training.

## [2026-12-17] study | Broad matched structural exchanges
- [[matched-structural-replay]] records 24 matched replays and per-function and DAG-edge diagnostics. Four of six states offered material wins; fixed structural scores did not reliably select them. Training remains on hold.

## [2026-12-17] analysis | Congestion in placement branches
- [[congestion-branch-trace]] records nine parity-checked instrumented branches. Shuffle waiting dominates the harmful tail paths. Predictability remains unverified.

## [2026-12-17] analysis | Incoming shuffle capacity predictor
- [[shuffle-capacity-predictor]] evaluates the fixed score on archived source rows. It misses most available wins. Graph–Set training remains on hold.

## [2026-12-17] analysis | Time-dependent shuffle demand
- [[route-shuffle-capacity]] compares time-dependent and static scores on matched candidate subsets. Most opportunities remain unselected.

## [2026-12-17] analysis | Capacity-aware shuffle routing
- [[shuffle-routing-diagnostic]] records nine verified control replays and nine corrections on three consumed MapReduce rows. The correction reduced P99 in every branch, including 3.36% geometric mean on F7 layouts with higher cross-host traffic. Independent validation remains open. No Graph–Set training.

## [2026-12-17] study | Capacity-aware routing validation
- [[capacity-aware-routing-validation]] reports 96 matched synthetic development runs across MapReduce, ML, Video and ExCamera. The routing rule passed no per-workload consistency gate. MapReduce gains were concentrated at low load. The small feasible placement bank found no material P99 headroom and does not support Graph–Set training.

## [2026-12-17] registration | Fixed-budget placement headroom
- [[capacity-aware-placement-budget-study]] preregisters a fixed one-exchange placement budget, three deterministic candidate objectives, a simple rank-sum selector, and per-workload P99 gates. Fresh synthetic seeds 41101–41106 are reserved. No new outcomes opened.

## [2026-12-18] study | Fixed-budget placement headroom results
- [[capacity-aware-placement-budget-results]] reports 96 matched branches. The fixed budget produced three feasible alternatives in all 24 states, but no trace reached the 2% P99 opportunity threshold. The simple rank-sum scorer had no material opportunity to capture. Graph–Set training is not authorized by the registered gates.
- The first candidate-run attempt stopped on a stale arm-name mapping before writing candidate outcomes. The repair manifest records the one-line fix. Completed keep baselines were reused, and the repaired candidate branches passed matching checks.
- The experiment variants are named `F7-CAJ-Router-Diagnostic-v1` and `F7-FX1-Placement-Diagnostic-v1`. Both remain testbed-only wrappers around `F7-Frozen7`.
