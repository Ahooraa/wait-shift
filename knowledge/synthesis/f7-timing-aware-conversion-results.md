---
title: "Timing-aware conversion results and seed 2390 diagnosis"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: review
author: llm
---

## Evidence base

[[f7-timing-aware-conversion]] defines the frozen comparison.

### Stage 2 results and preregistered decision (2026-12-06)

All four reserved Stage-1 traces completed with matched cohorts and zero unfinished workflows. The frozen timing policy's full-run P99 is descriptive; the registered decision uses the paired single-action replays below.

| Seed | Completed workflows | F7 P99 (s) | Timing policy P99 (s) | Relative change | Valid keep/convert pairs |
|---:|---:|---:|---:|---:|---:|
| 2388 | 31,175 | 16.295 | 16.225 | −0.43% | 8 |
| 2389 | 25,370 | 1.490 | 1.514 | +1.62% | 5 |
| 2390 | 25,768 | 3.096 | 2.118 | −31.58% | 8 |
| 2391 | 26,821 | 1.431 | 1.422 | −0.68% | 7 |

Across 28 valid paired states, 5 conversions were material P99 wins, 3 were harms and 20 were ties (71.4%). Only 2 of the 20 ties (10%) were followed by the preregistered near-immediate same-node/same-recipient conversion. The frozen scorer ranked 3 of 8 non-tied outcomes correctly (37.5%), missed all 5 material wins and made no false conversions. Pair outcomes varied by trace; the large full-run gain on seed 2390 did not repeat at comparable scale on the other three traces.

**Decision: stop after Stage 2.** The first Stage-3 gate is met (>50% ties), but the second is not (10% of ties had a near-immediate replacement; required ≥50%). Do not open the four reserved sequence-test traces or train transformers from this study. Consolidated machine-readable results are in `output/data-analysis/f7-timing-aware-conversion/`.

## Descriptive diagnosis of seed 2390

The timing rule converted four idle donor replicas to shuffle on logical node 2, at 72.3, 192.1, 496.2 and 612.4 simulated seconds. The donors were split, split, reduce and split respectively. The local shuffle queue at those decisions contained 1, 8, 16 and 1 tasks. The two middle decisions occurred during the two arrival minutes containing 250 of the 258 slowest original-F7 requests (83 arrivals in [180,240), 167 in [480,540)). The other eight arrived in [240,300). Stage timings were reconstructed from F7 with the stored event hash, arrival and initial layout hashes, keyed service draws and metrics checked before pairing workflows.

For those same 258 requests, the mean elapsed time from the first shuffle enqueue to shuffle start fell from 2.264 to 0.678 s, including any intervening moves. Mean time from the last map completion to shuffle completion fell from 2.324 to 0.739 s. The mean split, map and reduce stage spans changed by +0.011, +0.002 and +0.022 s respectively. The original F7 P99 was 3.096 s. Under the timing policy all 258 crossed below that threshold and zero other workflows crossed above it. Request moves fell from 740 to 556, while cross-physical-host MB/completion increased from 0.013754 to 0.014989.

Two sampled single-action replays provide a test within the same trace. Both convert a reduce replica to shuffle on node 5, taking shuffle from one replica to two and reduce from four replicas to three. At 72.16 s one shuffle task was queued locally, and P99 increased from 2.118 to 2.144 s. At 510.06 s, 23 were queued, and P99 fell from 2.118 to 2.051 s. At the latter state, 1,188 workflows finished earlier, 439 later, and the largest individual loss was 0.402 s. Shuffle queue-to-start P99 fell from 1.027 to 0.963 s while reduce queue-to-start P99 rose from 0.233 to 0.242 s (stage-wide values). The continuation kept its later conversion near 612.4 s. In the 510.06 s comparison, 53 workflows crossed below the keep-branch P99 threshold and zero entered above it. All 53 arrived in [480,540). For the 72.16 s intervention, 38 left the tail and 62 entered. Counts use each keep branch’s fixed P99 in both arms. The cases differ in demand, time and history. They establish the consequences of changing one decision within each matched state. They do not identify a general queue threshold.

Seed 2388 puts the apparent load effect in context. Its peak load was 1.189 versus 0.862 on 2390, and it made 15 conversions versus four. Its original slowest workflows spent 13.642 s on average between arrival and split completion, and only 0.251 s waiting for shuffle. On seed 2389 the original slow requests did improve at shuffle, but more workflows entered the original tail than left. For arrivals in [540,600), the number above the fixed F7 P99 rose from 11 to 55.

The full policy and original F7 follow different later trajectories. All eight sampled 2390 states were keeps under the timing rule. The collected branches therefore test additional conversions and do not individually identify which of the four accepted conversions caused the 0.978 s P99 gain. This post-study analysis uses the four consumed traces and leaves the registered stop decision in effect.

In the table, queue wait is mean first-enqueue-to-start time at shuffle for the same original-F7 tail cohort in each arm. Tail exits and entries use each seed’s original-F7 P99 threshold for both arms. Every F7 reconstruction matched the stored event hash, service hash and metrics. Reproduce the comparison with `output/data-analysis/diagnose_timing_conversion.py 2388 2389 2390 2391`.

| Seed | Original tail workflows | F7 shuffle wait (s) | Timing-rule shuffle wait (s) | Leave original tail | Newly enter |
|---|---:|---:|---:|---:|---:|
| 2388 | 312 | 0.251 | 0.274 | 114 | 21 |
| 2389 | 254 | 0.591 | 0.520 | 34 | 89 |
| 2390 | 258 | 2.264 | 0.678 | 258 | 0 |
| 2391 | 269 | 0.447 | 0.438 | 50 | 33 |

## Observable signals in material replay states

The saved states contain a signal beyond a queue length. Recipient-side columns below count queued shuffle tasks at the candidate node and distinct workflows with shuffle queued anywhere. The three join counts are active workflows with an unstarted shuffle join, those with at least one map input already arrived, and those with all map inputs arrived. `Map running` counts unfinished map-parent tasks already started. Planned task locations identify which active workflows are currently expected to need the donor function on the candidate node. These are plans at decision time and do not guarantee that later moves will preserve those locations.

| Seed, time (s) | Result | Shuffle queue local / distinct workflows | Active joins / some map inputs / all map inputs | Map running | Donor function / unfinished workflows | Seconds to re-layout |
|---|---:|---:|---:|---:|---:|---:|
| 2388, 72.1 | Win −1.59% | 1 / 1 | 20 / 4 / 1 | 31 | split / 0 | 57.9 |
| 2388, 190.3 | Win −1.09% | 25 / 26 | 197 / 34 / 26 | 50 | map / 149 | 0.0 |
| 2390, 60.4 | Win −5.50% | 1 / 1 | 16 / 2 / 1 | 18 | split / 0 | 9.6 |
| 2390, 72.2 | Harm +1.21% | 1 / 1 | 19 / 5 / 1 | 31 | reduce / 21 | 57.8 |
| 2390, 356.0 | Win −1.74% | 2 / 2 | 18 / 5 / 2 | 28 | reduce / 21 | 14.0 |
| 2390, 510.1 | Win −3.17% | 23 / 23 | 56 / 29 / 23 | 45 | reduce / 58 | 39.9 |
| 2390, 679.0 | Harm +1.93% | 1 / 5 | 20 / 7 / 5 | 17 | reduce / 22 | 51.0 |
| 2390, 713.0 | Harm +1.93% | 2 / 2 | 24 / 9 / 2 | 34 | reduce / 26 | 17.0 |

The two one-task queue cases at 60.4 and 72.2 s show why the queue count alone cannot separate outcomes. Both had one queued workflow and one join with all map inputs arrived. At 60.4 s the donor was split, no active workflow had an unstarted split task, and conversion helped. At 72.2 s the donor was reduce and 21 active workflows had unstarted reduce work, and conversion harmed. This is consistent with donor pressure mattering, although donor identity and time also differ.

The two states with two queued shuffle tasks at 356.0 and 713.0 s also had similar immediate counts. The first helped and the second harmed. Their upstream pipeline differed: 5 of 18 versus 9 of 24 active joins had at least one map input arrived. Remaining time to re-layout was 14.0 versus 17.0 s. These eight states do not establish which feature explains the different outcomes. In particular, the 679.0 and 713.0 s harms share the same 1.93% result and heavily overlapping request cohort, so they are not independent replications.

At 510.1 s the strongest win had 23 queued shuffle workflows and 29 partially progressed joins, with 23 joins already holding all map inputs. It also had 58 active workflows with unfinished reduce work, yet the conversion improved P99. The useful signal must balance recipient pipeline pressure against donor work and timing. A rule that rejects every conversion with donor demand would also reject this beneficial case.

These are eight consumed, outcome-selected states, six from seed 2390, with substantial overlap among some request cohorts. They support testing the combined signal descriptively on fresh development traces. They do not justify selecting a threshold or training on this table. The raw features are in `output/data-analysis/f7-timing-aware-conversion-signals.csv`, generated by `output/data-analysis/f7_timing_conversion_signals.py`.

## Early convergence estimate from the saved samples

The capture contains 28 preregistered stratum samples across the four traces. Twenty had one or two distinct shuffle workflows queued at the candidate node. For each such state, I counted active joins whose saved F7 plan points to that node and whose `pending` count says exactly one map input remains. When that map task was already running, I estimated its remaining execution time from completed map durations observed before the snapshot, conditional on durations exceeding its current age, then added the HOST-1 transfer time from its planned map node to the candidate node. The nominal next re-layout time is the horizon. Later task-ready timestamps are used only to check the estimate.

Across those 20 low-queue states, 11 additional joins met the one-input rule in seven states. The estimator predicted all 11 would reach shuffle before the next nominal re-layout. In the saved task histories, all 11 became ready at the candidate node before that horizon and none moved before starting. Their actual readiness was 0.009–0.111 s after the snapshot. This shows that decision-time workflow progress can reveal a near-immediate shuffle burst even when only one or two workflows are already queued.

The donor-side signal is weaker as a timing estimate. Twelve of the 20 states had active workflows with an unstarted donor-function task planned at the candidate node. Across those repeated snapshots, 38 workflows had a donor task with one active or ready parent, but none of those donor tasks was ready to start yet. These counts indicate possible future donor competition, while the snapshots do not estimate exactly when each donor task will become ready.

Imminent shuffle arrivals alone do not tell us to convert. Among the seven low-queue states with predicted arrivals, one replay was a material P99 win, four were ties and two were harms. The two harms had one queued workflow with one more predicted join and two queued workflows with three more predicted joins. Their planned local donor demand was 12 and 11 workflows, respectively. A low-queue win also occurred with one predicted join and no active donor work planned locally. The `356 s` win had two queued workflows but no additional join predicted before re-layout. The signal detects convergence, while the conversion decision still needs to price donor pressure and the eventual effect on whole-workflow P99.

This is a retrospective check of the saved, stratum-selected states, not a fresh validation sample. A parser audit corrected two field interpretations before finalizing this section: active future task placement comes from `plan`, and task-trace rows identify task index in their third field. The regenerated CSV includes all 28 saved samples and the corrected estimates. The prior eight-row feature counts are superseded. No conversion threshold was selected from these states.

## Recipient benefit minus donor cost on all 28 saved replays

For each sampled state, I reused the frozen scorer's decision-time pressure terms. Recipient benefit is `recipient pressure before − recipient pressure after adding one replica`, where the after estimate includes the measured cold-start delay and the changed local replica count. Donor cost is `donor pressure after removing one replica − donor pressure before`. Net estimated value is benefit minus cost. The scorer's workload estimates include local queued/busy work, assigned unfinished workflow work, and its past-only 60-second demand estimate; they are expressed as projected stage-pressure seconds. They are **not** per-workflow observed wait savings or predicted P99 seconds. The distinct-workflow columns below give the size and context of the recipient and donor cohorts: local shuffle-queued workflows, distinct joins estimated to receive their last map input before the nominal re-layout, and donor-stage workflows planned to the candidate node.

| Replay (stratum) | P99 result (convert − keep, s) | Recipient queued workflows (local/global) | Extra joins before re-layout | Recipient replicas (before→after) | Donor workflows (planned/near-ready); replicas left | Benefit (s) | Cost (s) | Net (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2388 @ 60.2 reject-short | tie, +0.000 | 1 / 1 | 0 | 1→2 | 0/0; 4 | 4.79 | 2.66 | +2.14 |
| 2388 @ 72.1 reject-long | win, −0.258 | 1 / 1 | 1 | 1→2 | 0/0; 1 | 7.26 | 13.70 | −6.44 |
| 2388 @ 132.0 accept-long | tie, +0.000 | 1 / 1 | 0 | 1→2 | 0/0; 7 | 19.09 | 3.79 | +15.31 |
| 2388 @ 190.3 accept-short | win, −0.177 | 25 / 26 | 0 | 1→2 | 24/24; 4 | 30.92 | 13.50 | +17.41 |
| 2388 @ 510.4 reject-long | tie, +0.000 | 2 / 13 | 1 | 1→2 | 29/3; 2 | 15.77 | 26.94 | −11.17 |
| 2388 @ 511.0 accept-long | tie, +0.000 | 19 / 23 | 1 | 1→2 | 63/20; 11 | 25.64 | 4.47 | +21.17 |
| 2388 @ 520.0 reject-short | tie, +0.000 | 6 / 14 | 2 | 1→2 | 45/6; 2 | 18.12 | 31.37 | −13.25 |
| 2388 @ 520.0 accept-short | tie, +0.000 | 8 / 37 | 0 | 1→2 | 59/32; 11 | 28.69 | 4.71 | +23.98 |
| 2389 @ 60.1 reject-short | tie, +0.000 | 1 / 1 | 0 | 1→2 | 0/0; 2 | 10.72 | 9.80 | +0.92 |
| 2389 @ 72.1 reject-long | tie, +0.000 | 1 / 1 | 0 | 1→2 | 7/2; 4 | 11.24 | 9.30 | +1.95 |
| 2389 @ 510.0 reject-long | tie, −0.001 | 1 / 1 | 1 | 1→2 | 10/2; 4 | 12.08 | 8.84 | +3.24 |
| 2389 @ 520.3 reject-short | tie, −0.001 | 1 / 1 | 1 | 1→2 | 10/2; 4 | 14.26 | 9.85 | +4.41 |
| 2389 @ 582.1 accept-short | tie, −0.012 | 3 / 3 | 0 | 1→2 | 12/4; 4 | 27.05 | 12.40 | +14.65 |
| 2390 @ 60.4 reject-short | win, −0.117 | 1 / 1 | 0 | 1→2 | 0/0; 5 | 13.97 | 4.03 | +9.94 |
| 2390 @ 72.2 reject-long | harm, +0.026 | 1 / 1 | 1 | 1→2 | 12/2; 3 | 18.75 | 14.95 | +3.80 |
| 2390 @ 192.0 accept-long | tie, +0.016 | 1 / 8 | 3 | 1→2 | 4/4; 5 | 18.01 | 6.33 | +11.69 |
| 2390 @ 356.0 accept-short | win, −0.037 | 2 / 2 | 0 | 1→2 | 11/5; 10 | 18.78 | 3.86 | +14.92 |
| 2390 @ 510.1 reject-long | win, −0.067 | 23 / 23 | 2 | 1→2 | 39/24; 3 | 22.25 | 16.37 | +5.88 |
| 2390 @ 520.0 reject-short | tie, −0.002 | 2 / 19 | 0 | 1→2 | 6/6; 4 | 14.26 | 9.77 | +4.49 |
| 2390 @ 679.0 accept-long | harm, +0.041 | 1 / 5 | 0 | 1→2 | 5/2; 10 | 18.96 | 3.82 | +15.14 |
| 2390 @ 713.0 accept-short | harm, +0.041 | 2 / 2 | 3 | 1→2 | 11/3; 10 | 22.04 | 4.27 | +17.77 |
| 2391 @ 60.2 reject-short | tie, +0.000 | 1 / 1 | 0 | 1→2 | 8/2; 9 | 10.79 | 4.60 | +6.19 |
| 2391 @ 72.0 reject-long | tie, +0.000 | 1 / 1 | 0 | 1→2 | 0/0; 4 | 16.30 | 7.16 | +9.15 |
| 2391 @ 500.0 accept-long | tie, −0.009 | 6 / 19 | 0 | 1→2 | 0/0; 3 | 21.53 | 12.68 | +8.86 |
| 2391 @ 510.0 accept-long | tie, −0.000 | 1 / 1 | 0 | 1→2 | 0/0; 3 | 21.85 | 12.73 | +9.11 |
| 2391 @ 510.1 reject-long | tie, +0.000 | 1 / 2 | 0 | 1→2 | 0/0; 1 | 12.31 | 37.45 | −25.15 |
| 2391 @ 520.0 reject-short | tie, −0.002 | 1 / 2 | 0 | 1→2 | 5/5; 3 | 21.44 | 15.04 | +6.40 |
| 2391 @ 643.0 accept-short | tie, −0.007 | 5 / 5 | 0 | 1→2 | 2/2; 5 | 20.91 | 8.29 | +12.62 |

For the 5 material wins and 3 material harms, the net estimate ranked a win above a harm in only **5 of 15 cross-outcome pairs (33%)**; it is therefore worse than a useful ordering signal. Mean net estimated value was +8.34 s on wins and +12.24 s on harms. The largest P99 win was 2388 at 72.1 s: P99 fell by 0.258 s (1.59%), although the estimate said net −6.44 s (benefit 7.26, donor cost 13.70). The largest harm occurred at two sampled 2390 states (679.0 and 713.0 s, same branch-level P99 change): P99 rose by 0.041 s (1.93%), while the estimates said net +15.14 s and +17.77 s. Thus the estimated direction is reversed in both headline cases.

With seed 2390 omitted, the remaining 20 replays contain 2 material wins, 0 harms and 18 ties. A win-versus-harm ranking statistic is **undefined** because there is no harm case to compare against; these traces do not establish that the signal generalizes beyond 2390. Both wins are from 2388, and the 2389 and 2391 replays are all ties under the registered 1% materiality threshold.

The pressure proxy does account for existing recipient replicas, cold-start delay, and donor replicas/workload, but it spreads work over a 60-second forecast and does not model which distinct workflows enter or leave the full-run P99 tail after later moves and re-layouts. It cannot be interpreted as seconds saved for each queued workflow. The per-decision estimates, cohort counts, outcomes, and reproducible calculation are in [`benefit-cost.csv`](../../output/data-analysis/f7-timing-aware-conversion/benefit-cost.csv) and [`f7_timing_conversion_benefit_cost.py`](../../output/data-analysis/f7_timing_conversion_benefit_cost.py). These consumed outcomes are descriptive only; no threshold or rule was selected.

## Streamed task-start and tail comparison

I streamed the 56 saved keep/convert branch files and compared the identifiable recipient and donor task starts against estimates reconstructed from each saved decision state. All 28 pair summaries report the registered native-replay and prefix checks as passed; those checks require the same scenario, decision state, keyed service draws, complete request-ID cohort, and completion status. The tail cutoff for each pair is that pair's keep-branch P99.

The start estimator uses the saved local queue ready times and busy-replica state. For a nearly ready shuffle task, it estimates the last map's remaining time from map executions completed before the decision, then adds the captured host-transfer estimate. It is an approximation of task start, not a workflow-latency model. Across the 24 pair rows with a recipient prediction, the mean of the per-pair mean absolute start-time errors was 0.064 s; across 18 donor rows it was 0.190 s.

| Seed | P99 material wins / harms / ties | Recipient task-state observations; started earlier | Recipient mean start change (s) | Donor task-state observations; same node in both branches | Donor mean start change (s) | Tail entrants / exits* |
|---:|---:|---:|---:|---:|---:|---:|
| 2388 | 2 / 0 / 6 | 115; 48 (41.7%) | −0.110 | 40; 24 | +0.0029 | 25 / 429 |
| 2389 | 0 / 0 / 5 | 6; 2 (33.3%) | −0.010 | 21; 16 | +0.0006 | 0 / 22 |
| 2390 | 3 / 3 / 2 | 60; 22 (36.7%) | −0.109 | 65; 55 | +0.0000 | 320 / 385 |
| 2391 | 0 / 0 / 7 | 30; 1 (3.3%) | −0.002 | 21; 16 | −0.0027 | 56 / 106 |
| **All** | **5 / 3 / 20** | **211; 73 (34.6%)** | **−0.091** | **147; 111** | **+0.0005** | **401 / 942** |

Start changes are convert minus keep; negative means earlier under conversion. Counts are task-state observations, not unique tasks: a task can recur in multiple sampled states. The recipient node was the same in both branches for all 211 matched observations. The donor node was the same in 111/147; the other 36 changed route, so the donor start-time comparison mixes capacity removal with downstream routing effects. “Same node” here compares the observed nodes between branches; it is not a score for whether the estimator predicted the eventual node correctly.

The extra recipient replica made some local starts earlier, but the effect was neither universal nor sufficient to explain workflow P99. Across the four traces, only 73/211 recipient task-state observations started earlier; the pooled mean shift was 0.091 s earlier. Donor start times were nearly unchanged on average. Yet the tail membership changed substantially: 401 state-pair entrants and 942 exits relative to the keep P99 cutoff. These are repeated pair-level crossings, not unique-workflow totals. Seed 2390 accounts for 320 entrants and 385 exits and all three material harms; without it the remaining 20 pairs have 2 material wins, 0 harms and 18 ties, with both wins on seed 2388. Thus the local shuffle-start signal does not yet explain a repeatable, cross-trace P99 benefit. The observed churn is consistent with later stages, arrivals, moves, and re-layouts changing which requests occupy the tail, but this pass does not isolate which downstream event caused each crossing.

The row-level output is [`task-start-streamed-comparison.csv`](../../output/data-analysis/f7-timing-aware-conversion/task-start-streamed-comparison.csv); the streaming analysis is [`stream_task_comparison.py`](../../output/data-analysis/f7-timing-aware-conversion/stream_task_comparison.py). This is a descriptive reanalysis of consumed development replays. **Decision: stop this signal as a basis for transformer training for now**; no new policy or threshold is selected, and the formal evaluation traces remain closed.

## Stage 1: why the two saved cases differed

I traced the 23 recipient workflows in each saved pair through last-map completion, shuffle readiness/start/finish, reduce readiness/start and workflow completion. For seed 2390 I also followed every workflow that crossed the keep-branch P99 cutoff. These records show what happened after the action; they do not prove that a task move would have produced the same result.

| Saved case | Observable state and next F7 events | Recipient workflow path | Whole-run P99 and tail | Mover and cross-host diagnostics |
|---|---|---|---|---|
| 2388, 511.036 s | 19 shuffle tasks queued on node 1; one local shuffle replica; no input transfer was still in flight. Native mover's next 4 s pass was at 512 s; next nominal re-layout was 550 s. | 16/23 started and finished shuffle earlier (mean 0.129 s); 15/23 began reduction earlier and 17/23 completed earlier. The sampled workflows had makespans about 2.5–3.1 s. None of their gains changed membership at the run's 16.225 s P99 cutoff. | P99 stayed 16.225 s; no full-cohort tail entrants or exits at that cutoff. | The keep branch did not move these 23 shuffle tasks before they started. Total moves fell 1,205→1,065. Cross-host MB/completion changed 0.02438→0.02430. |
| 2390, 510.060 s | 23 shuffle tasks queued on node 5; one local shuffle replica; no input transfer was still in flight. Native mover's next 4 s pass was at 512 s; next nominal re-layout was 550 s. | 21/23 started shuffle earlier (mean 0.284 s), began reduction earlier (0.283 s), and completed earlier (0.267 s). In addition, 53 other workflows left the keep-branch P99 tail and none entered it. Their shuffle input-ready times were effectively unchanged (mean difference 0.0003 s); all 53 started/finished shuffle earlier by mean 0.722 s, began reduction earlier by 0.685 s, and completed earlier by 0.680 s. | P99 fell 2.11834→2.05123 s (−0.06711 s, −3.17%). The converted branch put 53 workflows below the keep P99 cutoff. | At the 512 s pass, the keep branch recorded moves for 9 of those 53 shuffle tasks and one further downstream task before start; the converted branch recorded no pre-start moves for those 53. Total moves fell 537→479. Cross-host MB/completion changed 0.014989→0.015008. Saved move records give move times and transfer delays, but not every intermediate source/destination pair. |

The contrast is primarily **where the affected requests sat relative to the full-run tail**, not whether the local shuffle queue was helped. In 2388, local improvements reached reducers and often the workflow finish, but the requests were nowhere near the 16.225 s tail. In 2390, conversion increased local shuffle capacity during a continuing burst; the map-ready times stayed nearly fixed while shuffle waiting fell across a broader cohort. The change also altered the native mover's choices at its next pass: the keep branch moved some queued shuffles, while the converted branch did not. The resulting P99 improvement therefore reflects a queue-capacity/mover interaction, not a clean estimate of the value of moving one task.

The two cases make an earlier move plausible as a test, but do not show it would outperform conversion: in the gain case the extra local replica, not a forced relocation, was the intervention. They also leave a measurement gap: saved move rows identify when a task moved and the transfer delay, but do not retain each intermediate source and destination. The new action replay must capture both and compare all actions from the same mover callback, with identical later F7 behavior.

The workflow-level table is [`two-case-workflow-timelines.csv`](../../output/data-analysis/f7-timing-aware-conversion/two-case-workflow-timelines.csv), generated by [`explain_two_cases.py`](../../output/data-analysis/f7-timing-aware-conversion/explain_two_cases.py). These are consumed cases and are descriptive only.

## What stays open

Whether upstream workflow progress can identify a persistent local shuffle backlog early enough to offset donor harm across fresh traces. The four traces support diagnosis of this question, not a new threshold or a learned controller.
