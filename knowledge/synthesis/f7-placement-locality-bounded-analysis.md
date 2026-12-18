---
title: "Saved-data audit of F7 placement locality"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: review
author: llm
---

# Saved-data audit of F7 placement locality

## Headline

The saved data do **not** show a repeatable, learnable placement gain across workloads. The strongest controlled P99 evidence is the ExCamera 12-trace study: a ≥1% better candidate existed on 5/12 validation traces (below its registered 8/12 gate), while the frozen scorer improved pooled P99 by only 0.26% (95% paired trace-bootstrap interval includes zero). Its cross-host traffic was effectively unchanged and was diagnostic, not an objective. Fresh matched ML swaps were all below the registered 1% materiality threshold; a reused-seed count-matched ML Graph–Set comparison worsened P99 and traffic in all four cases. An archived HOST-1 joint-candidate pilot adds matched same-state alternatives for Video and MapReduce: 46 complete branches across 18 states and three seeds per workload. These branches show cross-host-traffic opportunities under the pilot's registered mean/P99 tolerance, but P99-only gains are descriptive and uneven. The pilot is exploratory and does not provide a common, fresh four-workload validation; the earlier statement that these branches were absent was incorrect.

## Data inventory and comparison boundary

| Saved study | Coverage and design | What it supports |
|---|---|---|
| `hsp-transformer-sensitivity/comparison_raw.csv` | HOST-1 F7 and Graph–Set, four workloads, seeds 447–448, nine sensitivity conditions per workload | 72 matched full-run pairs. Paired P99, traffic per completed workflow and completion counts. Not a within-state candidate bank. |
| `host-network/placement-headroom/` | F7 and forecast-search full runs, seeds 271–272, four workloads | Two full-run arms per trace and aggregate search diagnostics. Search follows its own decisions. No matched full-run outcome for each candidate layout. |
| `host-network/joint-placement-headroom/` | F7, latency and locality policies, Video and MapReduce, seeds 271–274 | Full-run policy outcomes under common arrivals and count schedules. Candidate-specific counterfactual outcomes are absent. |
| `host-network/video-protected-placement/` and `video-producer-placement/` | Video, seeds 271–274, full-run placement/routing arms | Matched policy outcomes and selected-alternative counts. Not outcomes for every candidate from each state. |
| `host-network/excamera-host1-relayout-v1/` | ExCamera, one re-layout candidate bank per seed; training 900–905 and consumed validation 906–909 | Candidate-level full-run outcomes at the registered re-layout. Validation labels are consumed and remain descriptive. |
| `host-network/excamera-p99-only-v1/` | ExCamera, 8 training and 12 validation traces; one registered re-layout and up to three deterministic alternatives | Frozen feature scorer, candidate-level full-run P99 outcomes, hashes and saved decision-time feature records. Scoped validation gate failed; see below. |
| `host-network/count-matched-action-replay/` | ML, four fresh development traces 3000–3003; keep and two feasible swaps at the first eligible re-layout | Matched full-run P99 outcomes and exact prefix/native-F7 parity. No tested swap met the 1% improvement gate. |
| `host-network/transformer-sensitivity/` (summarized in `hsp-count-matched-ml-placement.md`) | ML, reused seeds 447–448, capped and uncapped ρ=0.5 | Offline count-matched diagnostic using F7's realized count schedule; not an online sizing/placement policy. All four candidate outcomes regressed. |
| `host-network/joint-candidate-pilot/` | Video and MapReduce, seeds 421–423 × low/medium/high; 18 captured states | 46 same-state, full-run alternatives with stored F7 controls, decision/arrival hashes and replay prefix guard. Original pilot objective: lower cross-host MB while keeping mean and P99 within 2%; P99-only materiality was not registered. |

The broad sensitivity pairs matched completed request counts. Each workload has 18 paired conditions, formed by nine settings and two seeds. The averages below are unweighted means of the paired percentage changes across these 18 condition/seed pairs. They are descriptive and the two seeds are the independent trace count, not 18 independent traces. No P99 materiality threshold was registered for this broad table, so its P99 deltas are descriptive and materiality is **unassessed**.

## Matched full-run F7 versus Graph–Set outcomes

Negative values mean lower under Graph–Set. Traffic is cross-physical-host MB per completed workflow, computed from the saved cross-host MB and completion count.

| Workload | Paired conditions | Mean ΔP99 | Median ΔP99 | Mean Δcross-host MB/completion | Conditions with ≥10% less traffic and P99 ≤ F7 | Independent seeds |
|---|---:|---:|---:|---:|---:|---:|
| Video | 18 | −2.31% | −0.61% | +351.20% | 0/18 at 0%, 2%, and 5% tolerance | 2 |
| MapReduce | 18 | +6.97% | −2.19% | +143.58% | 0/18 at 0%, 2%, and 5% tolerance | 2 |
| ExCamera | 18 | −0.97% | −0.14% | +95.81% | 0/18 at 0%, 2%, and 5% tolerance | 2 |
| ML | 18 | −0.47% | +0.13% | +22.62% | 4/18 at 0%; 5/18 at 2% and 5% tolerance | 2 |

Graph–Set lowers P99 in 10/18 Video pairs, 13/18 MapReduce pairs, 9/18 ExCamera pairs, and 8/18 ML pairs. It lowers cross-host MB/completion in 0/18 Video, 0/18 MapReduce, 0/18 ExCamera, and 5/18 ML pairs. In the four ML pairs meeting the useful-placement definition, P99 did not increase and cross-host MB/completion fell by at least 10%. These cases are condition-level observations from only two traces. They do not establish recurrence on independent workloads or demonstrate that a scorer selected those cases because of useful decision-time information.

The paired outcomes can be reproduced from `output/data-analysis/hsp-transformer-sensitivity/comparison_raw.csv`. The matching key is factor, condition, application and seed. Pair rows are retained in the source CSV. No new outcomes were run for this audit.

## Why the ML signal appeared only on seed 447

I inspected the saved per-run records for ML seeds 447 and 448 across the capped and uncapped 0.5-load cells and the 2, 5 and 10 second cold-start cells. Every Graph–Set run had a different applied layout from F7 at all 16 scheduled placement entries. More importantly, the Graph–Set allocator did not preserve the realized F7 replica counts. Its feasible count was short by one replica at 14/16 decisions on seed 447 and 16/16 on seed 448. Thus these are not placement-only matched-count comparisons, despite matching the scenario inputs and arrivals.

| Seed | Condition | ΔP99 | Δcross-host MB/completion | F7 → Graph–Set relocated MB | F7 → Graph–Set moved tasks | Graph–Set one-replica shortfalls |
|---:|---|---:|---:|---:|---:|---:|
| 447 | capped 0.5 | −0.67% | −32.3% | 26.65 → 26.65 | 13 → 13 | 14/16 decisions |
| 447 | uncapped 0.5 | −0.10% | −11.7% | 176.33 → 336.23 | 107 → 175 | 13/16 decisions |
| 447 | cold start 2 s | −0.51% | −31.1% | 26.65 → 26.65 | 13 → 13 | 14/16 decisions |
| 447 | cold start 5 s | −0.22% | −29.0% | 26.65 → 32.80 | 13 → 16 | 14/16 decisions |
| 447 | cold start 10 s | +0.27% | −25.4% | 26.65 → 38.95 | 13 → 19 | 14/16 decisions |
| 448 | capped 0.5 | +0.14% | +13.3% | 4.10 → 22.55 | 2 → 11 | 16/16 decisions |
| 448 | uncapped 0.5 | +3.56% | +35.8% | 82.01 → 356.72 | 59 → 240 | 16/16 decisions |
| 448 | cold start 2 s | +0.14% | +13.4% | 4.10 → 22.55 | 2 → 11 | 16/16 decisions |
| 448 | cold start 5 s | +0.13% | +13.4% | 4.10 → 22.55 | 2 → 14 | 16/16 decisions |
| 448 | cold start 10 s | +0.13% | +13.5% | 4.10 → 22.55 | 2 → 17 | 16/16 decisions |

The seed-447 traffic reductions are concentrated in three closely related capped-load settings plus the uncapped 0.5 setting. The capped and cold-start variants share the same trace and nearly identical layouts and transfer totals, so they are repeated conditions on one trace, not independent evidence. Seed 448 reverses the pattern: all five listed conditions increase cross-host MB/completion, and its uncapped case also adds many more task moves and relocations. On capped seed 448, relocation rises by 18.45 MB while cross-host traffic rises from 0.0900 to 0.1020 MB per completion, so relocation alone does not account for the difference.

The saved records establish that layouts and realized replica counts changed together. They do not establish which individual node/function exchange caused seed 447's reduced ordinary handoffs, or whether the count shortfall, resulting routing, or later workload trajectory caused the contrast with seed 448. Therefore the four ML cases cannot be used as evidence that a same-count placement scorer has already demonstrated a repeatable traffic gain. The primary missing evidence remains matched candidate outcomes under a common realized count schedule.

## Candidate-bank frontier

Only the ExCamera HOST-1 re-layout study saved candidate-by-candidate full-run outcomes from a common registered decision. In the four consumed validation traces, the bank contained F7 plus two alternatives per trace. No alternative achieved the fixed useful-placement definition of at least 10% lower cross-host MB/completion while staying within 0%, 2%, or 5% P99 tolerance.

| Seed | Candidate | ΔP99 vs F7 | Δcross-host MB/workflow vs F7 | Meets 10% traffic reduction and P99 tolerance? |
|---:|---|---:|---:|---|
| 906 | Host locality | −1.78% | +0.90% | No |
| 906 | Queue pressure | −1.15% | +6.08% | No |
| 907 | Host locality | +1.07% | −9.46% | No |
| 907 | Queue pressure | +1.44% | +0.93% | No |
| 908 | Host locality | +3.78% | +7.46% | No |
| 908 | Queue pressure | +1.98% | +4.54% | No |
| 909 | Host locality | +1.25% | +1.90% | No |
| 909 | Queue pressure | −0.22% | +0.05% | No |

This is a finite bank at one re-layout per trace, with four validation traces. The frozen feature scorer selected F7 on all four because none of the alternatives met its original joint thresholds. Under the current 10% useful-placement threshold there are zero available winners, so useful-winner precision and recall are undefined, not zero. The seed-907 traffic reduction was 9.46%, below the fixed threshold. The saved candidate rows and report are under `results/host-network/excamera-host1-relayout-v1/`.

### Later P99-only ExCamera study

The later study changed the question explicitly: **arrival-to-completion workflow P99 was the sole objective**; cross-host MB was a diagnostic only. It used 8 training traces to freeze a feature-only ridge scorer and 12 untouched validation traces. Each validation state saved F7 plus three distinct candidate layouts (zero no-op alternatives among the 36 alternatives); the generator considered 104 feasible neighborhood candidates per state before shortlisting. All 12 branches per arm completed, all F7 parity checks passed, and the same 3,732 workflows per arm were compared.

| Validation result | Value |
|---|---:|
| Traces with a bank candidate ≥1% below F7 P99 | 5/12 (registered gate: ≥8/12) |
| Frozen scorer selections ≥1% below F7 P99 | 4/12; one qualifying bank opportunity missed |
| F7 pooled P99 | 105.490 s |
| Frozen scorer pooled P99 | 105.219 s (0.26%, or 0.271 s, lower) |
| Paired trace-bootstrap 95% interval for P99 reduction | −1.49% to +0.84% (includes zero) |
| Post-hoc best candidate in each bank, pooled P99 | 104.918 s (hindsight bound only) |
| Mean cross-host MB/workflow, F7 → scorer | 6.840 → 6.832 (diagnostic; effectively unchanged) |

The seed-level record is in [[excamera-p99-only-relayout]]. The scorer chose an alternative rather than F7 on all 12 traces; 4 selections achieved the registered ≥1% per-trace P99 reduction. The bank itself met that threshold on only 5 traces, so its opportunity gate failed even before considering the scorer's pooled result. **Decision for this registered ExCamera candidate neighborhood: stop.** This does not close placement research for other candidate families or workloads.

The saved candidate records contain 48-element feature vectors, candidate layouts, a feature-name list, decision time/hash, observable state, and separate outcome objects. The frozen source uses observed queues, past-only rate estimates, DAG/host transfer estimates and replica edits. `host1_outcome_labels.observed_state` replaces busy/cold remaining times with nominal durations and rejects arrival-history entries at or after the decision time. The P99-only code does not read realized cross-host MB or future service draws for candidate generation/scoring; those appear only as post-run diagnostics/outcomes. Thus this bank's recorded feature path is auditable and no post-decision field was found in the scorer inputs. The broader sensitivity summaries and some earlier candidate banks lack complete per-decision feature lineage; their input histories remain **unverified**, not presumed clean.

## Archived Video and MapReduce candidate branches

The previously omitted `results/host-network/joint-candidate-pilot/` contains 18 captured states (nine per workload) and 46 completed alternatives (24 Video, 22 MapReduce) over seeds 421–423 and low/medium/high demand. The replay implementation checks the captured event digest, layout and observation before applying each candidate. The archived audit passed; all 18 stored F7 controls match the original full-run records, all 46 branches have identical arrival hashes and complete the matched cohort (no unfinished requests), and recalculated P99 deltas match the saved paired labels. None of the 46 alternatives is identical to its F7 target layout; five candidate layouts duplicate another alternative within their bank.

| Workload | Alternatives | Mean paired P99, F7 → candidate (s) | Mean branch ΔP99 | Median branch ΔP99 | Lower / tied / higher | Pilot's registered traffic trade-off |
|---|---:|---:|---:|---:|---:|---|
| Video | 24 | 45.980 → 45.934 | −0.090% | 0.000% | 9 / 3 / 12 | 15/24 lower cross-host MB and within ±2% on mean and P99; at least one in 9/9 states |
| MapReduce | 22 | 1.224 → 1.247 | +1.815% | +0.185% | 2 / 2 / 18 | 8/22 lower cross-host MB and within ±2% on mean and P99; at least one in 6/9 states |

The P99 means are branch-weighted paired summaries; each F7 state can appear more than once because it has multiple alternatives. The mean/median branch deltas and lower/tied/higher counts are descriptive: the pilot registered traffic reduction with mean and P99 constrained to within 2%, not P99 as the sole objective. The 46 rows are alternatives nested in 18 states and only three independent seeds per workload; do not treat them as 46 independent traces. The complete paired data are in [`host1-video-mapreduce-paired-p99.csv`](../../output/data-analysis/host1-video-mapreduce-paired-p99.csv), and the original pilot report is `results/host-network/joint-candidate-pilot/report.md`.

## Cross-workload candidate evidence and coverage

| Workload | Matched candidate evidence saved | P99 headroom against registered rule | No-op / scorer evidence | Scoped conclusion |
|---|---|---|---|---|
| ExCamera | 12-trace P99-only bank, plus an older 4-trace joint P99/traffic bank | ≥1% candidate on 5/12, below 8/12 gate; older bank had no ≥10% traffic reduction within 0%, 2% or 5% P99 tolerance | P99-only: 0/36 alternatives duplicate F7; scorer achieved ≥1% on 4/12 and missed one available opportunity | Stop the registered P99-only neighborhood; no case for Graph–Set over the frozen feature scorer from this result. |
| ML | Four fresh one-decision keep/swap replays, plus four reused-seed offline count-matched runs | Fresh swaps: best change per trace was +0.029%, −0.026%, −0.039%, and 0.000%; none met ≥1%. Count-matched candidate P99 rose 5.7%–25.2% on all four reused cells. | Fresh bank had two distinct swaps per trace (0/8 no-op alternatives); no learned scorer was evaluated. Count schedule in the older comparison was taken from F7's realized future schedule. | Stop the tested one-swap neighborhood; count-matched diagnostic is adverse and not evidence for an online scorer. |
| Video | Archived pilot: 24 alternatives from nine states, three seeds | P99-only materiality unregistered; raw paired deltas above. Pilot trade-off: 15/24 reduce cross-host MB within ±2% mean/P99; one or more in 9/9 states | 0/24 are F7-layout no-ops; feature-only selected a qualifying trade-off in 7/9 states, Graph–Set in 4/9 (exploratory) | Saved candidate headroom exists; scorer ranking evidence is small and exploratory. |
| MapReduce | Archived pilot: 22 alternatives from nine states, three seeds | P99-only materiality unregistered; raw paired deltas above. Pilot trade-off: 8/22 reduce cross-host MB within ±2% mean/P99; one or more in 6/9 states | 0/22 are F7-layout no-ops; feature-only retained F7 in all nine states; Graph–Set selected a qualifying trade-off in 2/9 (exploratory) | Saved candidate headroom exists, but it is less frequent and P99 often worsens; scorer evidence is weak. |

The ML count-matched comparison is an attribution diagnostic, not a deployable online placement policy: it imposed F7's saved realized per-function count schedule, which uses future run outcomes by design to hold sizing fixed. It therefore must not be used to claim that a real-time candidate generator can know those counts. The fresh ML action replay, by contrast, changed one feasible layout at a captured decision and let F7 continue, but it tested only two swaps at one point per trace.

The earlier Video and joint/headroom studies remain policy-level evidence only. The joint-candidate pilot is the archived exception for Video and MapReduce and supplies the candidate-level outcomes summarized above. The broader ML/MapReduce placement-headroom search still reports forecast-selected full-run results rather than same-state outcomes for every candidate.

## No-op, scorer, training examples, leakage, and lifetime

| Measure | Finding from saved records |
|---|---|
| No-op fraction | ExCamera P99-only validation: 0/36 alternatives duplicate F7; ML fresh replay: 0/8; Video/MapReduce joint-candidate pilot: 0/46 relative to F7 target (five alternatives duplicate another candidate, not F7). |
| Frozen simple-scorer precision | ExCamera P99-only: 4/12 selected alternatives produced ≥1% P99 reduction (33.3% decision-level precision); it selected a ≥1% winner on 4/5 traces where one existed (80% opportunity recall). The registered pooled P99 and headroom gates still failed. No comparable scorer was tested across all four workloads. |
| State × candidate × matched outcome triples | ExCamera P99-only has 24 training and 36 validation alternatives. ML has eight fresh swaps across four states. The Video/MapReduce pilot has 24/22 alternatives across nine states each (three independent seeds per workload); it is exploratory, and state/candidate rows are not independent traces. These counts alone do not justify Graph–Set training. |
| Leakage | P99-only ExCamera features and source path are auditable and past-only: the saved state sanitizes future busy/cold completion remainders, checks history timestamps, and candidate features are separated from outcomes. ML's count-matched diagnostic intentionally uses F7's realized future count schedule and is only an offline attribution control. The broad sensitivity summaries do not expose per-decision feature lineage; mark that provenance unverified. |
| Placement lifetime | The ExCamera protocol applies one candidate at one re-layout and lets F7 continue, but the available summary does not identify the exact later component that changes each placement or its full lifetime. Aggregate sensitivity results do not contain the required layout history. |

The pilot provides candidate and scorer counts for Video and MapReduce, but its decision-time feature lineage and exact placement lifetimes are not fully established by the saved summary. Those fields remain unverified; they should not be inferred from aggregate outcomes.

## Decision

**INSUFFICIENT SAVED DATA for one comparable four-workload conclusion; STOP the registered ExCamera P99-only and ML swap/count-matched candidate families under their own rules.** ExCamera's registered candidate-bank gate failed (5/12 versus 8/12); the fresh ML swaps did not reach 1%, and reused-seed count-matched candidates regressed. For Video and MapReduce, the archived pilot does contain same-state branches, correcting the earlier inventory: Video has repeated traffic-saving candidates within its registered ±2% mean/P99 guard; MapReduce has fewer such states and many alternatives worsen P99. Their P99-only effects are descriptive, and three seeds per workload do not constitute a fresh confirmatory evaluation. Thus the conditional need to register a study merely to recover archived Video/MapReduce pairs does not apply. A separate preregistration is needed only for a new comparable/fresh evaluation or a P99-only claim—not to extract these saved branches. No fresh runs or training were started.

Fresh outcomes opened for this audit: **0**. Training or tuning performed for this audit: **none**.

## Evidence base

[[transformer-opportunity-review]] summarizes earlier locality evidence and its limits. [[excamera-host1-relayout]] and [[excamera-p99-only-relayout]] record the ExCamera candidate-bank studies; [[hsp-count-matched-ml-placement]] and [[count-matched-action-replay]] record the ML diagnostics. The Video/MapReduce paired P99 extraction is [`host1-video-mapreduce-paired-p99.csv`](../../output/data-analysis/host1-video-mapreduce-paired-p99.csv), sourced from `results/host-network/joint-candidate-pilot/`.

## What stays open

Whether a candidate family for Video or MapReduce exposes repeatable, decision-time-selectable P99 improvements across fresh traces. For the tested ExCamera P99-only neighborhood, the registered answer is negative; for the tested ML neighborhoods, no material P99 gain was found. Cross-host traffic remains a separate possible target, but the saved evidence does not establish a repeatable traffic reduction at comparable P99.
