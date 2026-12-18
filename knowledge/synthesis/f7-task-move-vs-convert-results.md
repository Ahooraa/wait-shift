---
title: "F7 task move versus local conversion results"
type: synthesis
created: 2026-12-06
updated: 2026-12-07
status: review
author: llm
---

# F7 task move versus local conversion results

## Stage 4 status and decision

The V5 measurement repair passed its focused identity test and consumed-trace pilot before the four reserved outcomes were rerun. Captures on seeds 2409, 2410, 2411 and 2413 matched the earlier V4 captures on all four event hashes and all 16 sampled state IDs. The 32 accepted replay branches completed the same full request cohort, with no unfinished requests. The V4 branches that failed donor identity resolution remain preserved and excluded; no V4 outcome metrics were used here. Formal evaluation and the conditional Stage-5 traces remain closed.

**Registered decision: stop before Stage 5.** The move-policy gate required material move-versus-native P99 wins on at least two traces. All 16 cross-host move replays were P99 ties. Local conversion produced two material wins, but both came from the same seed and the same late Map-to-shuffle pattern, so they do not satisfy the move gate or establish cross-trace replication. No material P99 harms occurred in these 32 branches.

## Native F7 results

| Seed | Completed workflows | Mean makespan (s) | P50 (s) | P99 (s) | Native moved tasks |
|---:|---:|---:|---:|---:|---:|
| 2409 | 27,589 | 1.0216 | 0.9994 | 1.6257 | 368 |
| 2410 | 28,170 | 1.2890 | 1.0636 | 3.9204 | 1,040 |
| 2411 | 28,304 | 1.0238 | 1.0034 | 1.6007 | 311 |
| 2413 | 33,671 | 1.4945 | 1.0729 | 5.3155 | 1,414 |

These are four development traces, not a held-out evaluation. All four completed their full cohorts.

## How often the choices arose

| Seed | Mover passes | Queued-task decisions | Same-host move opportunities | Cross-host move opportunities | Local conversions | Sampled states |
|---:|---:|---:|---:|---:|---:|---:|
| 2409 | 126 | 465 | 31 | 465 | 343 | 4 |
| 2410 | 120 | 3,179 | 1,047 | 3,179 | 1,692 | 4 |
| 2411 | 114 | 427 | 48 | 427 | 366 | 4 |
| 2413 | 128 | 6,856 | 4,492 | 6,856 | 1,213 | 4 |

These full-trace opportunity counts are not frequencies for the four deliberately stratified samples. Although same-host moves were available somewhere in every trace, **none of the 16 sampled decision states had a same-host move branch**; the matched move comparison therefore covers cross-host moves only. The simple score proposed a move in 16/16 sampled states and selected the same effective destination as native F7 in 13/16. Its three changed destinations produced no material P99 change.

## Matched outcomes

| Seed | Cross-host move: material wins / harms / ties | Best move P99 change | Local conversion: material wins / harms / ties | Best conversion P99 change |
|---:|---:|---:|---:|---:|
| 2409 | 0 / 0 / 4 | 0.000 s | 2 / 0 / 2 | −0.3218 s (−19.8%) |
| 2410 | 0 / 0 / 4 | 0.000 s | 0 / 0 / 4 | 0.000 s |
| 2411 | 0 / 0 / 4 | 0.000 s | 0 / 0 / 4 | −0.0110 s (−0.69%, below 1% threshold) |
| 2413 | 0 / 0 / 4 | 0.000 s | 0 / 0 / 4 | 0.000 s |
| **Total** | **0 / 0 / 16** | — | **2 / 0 / 14** | — |

The two conversion wins occurred at simulated times 516 s and 548 s, both converting a Map replica to shuffle on the same node in seed 2409. They are two interventions within one trace and one burst pattern, not two independent replications. The selected shuffle task itself started and finished slightly later after conversion (+0.0048 s and +0.0870 s). Across all shuffle tasks, however, mean queue wait fell from 0.0523 s to 0.0293 s and 0.0303 s; task-wait P99 fell from 0.6271 s to 0.2755 s and 0.2820 s. Map donor-stage waiting changed little: mean queue wait was about 0.000942 s under keep and 0.000944 s after conversion; donor task-wait P99 changed from about 0.03591 s to 0.03710 s.

Each winning branch had 276 workflows exit the keep-branch P99 tail and no new tail entrants. The largest individual workflow loss was 0.703 s, despite the full-run P99 improvement. Total moved tasks fell from 368 under native F7 to 191 and 196 in the two conversion branches. This suggests that added local shuffle capacity changed the later mover's workload, but the study does not isolate that interaction as the cause. The selected task itself did not benefit, and the two wins are not independent across traces.

Cross-host traffic did not improve in the winning cases: it rose from about 0.00960 MB/completed workflow under F7 to 0.00992 and 0.00990. Same-host traffic was about 0.02476 MB/completed workflow under F7 and 0.02467 in both winning branches. Thus these cases show a possible local-capacity/queue effect on P99, not a cross-host traffic benefit.

At the first actual scheduled re-layout after both interventions (simulated t=552 s), `adj.log` reports `n_applied=0`; the conversion was not removed at that callback. The saved results do not contain per-function layout snapshots after that point, so they cannot establish exactly how long the converted replica remained. The measured “seconds to re-layout” in the sampled state is the nominal timer, not proof of removal at the next callback.

## Interpretation

The controlled task-move alternative did not improve P99 over native F7 in any sampled case. On these states, F7's own routing/mover decisions already captured the effective cross-host destination in 13/16 samples; the three alternatives changed the route without changing P99. This provides no evidence to train a task-move policy from these traces.

Local conversion produced a more interesting but narrow signal: both material P99 gains were late conversions of Map capacity to shuffle in the same seed-2409 burst. They reduced shuffle queueing for a broad cohort while barely changing donor-stage waits, but slightly increased cross-host MB/workflow and caused some large individual losses. The pattern merits a separately preregistered replication if the user chooses to pursue conversion; it does not justify proceeding with the registered repeated-move Stage 5.

## Reproducible outputs and limitations

The frozen V5 outputs are under `results/host-network/f7-task-move-v1/stage4-v5/`. Machine-readable summaries are in `output/data-analysis/f7-task-move-vs-convert-v5/` (`summary.json`, `opportunities.csv`, and `matched-replays.csv`). The source protocol and V5 amendment are in [[f7-task-move-vs-convert]].

Limitations: four development traces; four intentionally stratified samples per trace; only cross-host move branches in the sampled states; both material conversion wins clustered in one trace; no independent confirmation; and no exact saved layout trajectory after the t=552 re-layout callback. These results do not open formal evaluation seeds 7–10 or the conditional Stage-5 seeds.

## Evidence base

The frozen design and advance rule are in [[f7-task-move-vs-convert]]. The earlier seed-2388/2390 conversion diagnosis is in [[f7-timing-aware-conversion-results]].

## What stays open

Whether a separately registered, multi-trace test of local donor conversion can reproduce the seed-2409 P99 effect, and whether that effect can be obtained without increasing cross-host traffic or imposing large individual workflow losses.
