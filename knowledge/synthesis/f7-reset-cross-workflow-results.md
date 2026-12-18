---
title: "Cross-workflow reset and scorer development results"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: review
author: llm
---

# Cross-workflow reset and scorer development results

## Evidence base

The protocol is [[f7-reset-cross-workflow-scorer]]. A metadata-only reservation selected 12 new Azure development windows; the full historical metadata audit examined 17,681 files and found no confirmed collisions. All 36 three-arm runs and all six selected-state replays completed. Per-trace arrival and initial-layout hashes, keyed execution draws and completed workflow IDs matched; all workflows completed and simulator invariants were checked. Each one-reset replay matched the registered baseline decision prefix and captured state. Frozen source hashes, reservations, logs, full results and the detailed report are under `results/host-network/f7-reset-cross-workflow-v1/`. These are development results; held-out evaluation traces were not opened.

## Cross-workflow results

| Application | Seed | F7 P99 s | Existing conversion P99 s | Reset P99 s | Completed | Existing opportunities | Resets |
|---|---:|---:|---:|---:|---:|---:|---:|
| ML | 2306 | 0.997 | 0.997 | 0.997 | 89802 | 0 | 0 |
| ML | 2307 | 9.798 | 9.798 | 9.798 | 98349 | 0 | 0 |
| ML | 2308 | 11.470 | 11.470 | 11.470 | 74905 | 0 | 0 |
| MapReduce | 2309 | 1.545 | 1.366 | 1.281 | 35527 | 9 | 11 |
| MapReduce | 2310 | 8.767 | 6.950 | 6.950 | 24933 | 0 | 0 |
| MapReduce | 2311 | 2.349 | 1.284 | 1.284 | 26698 | 1 | 1 |
| Video | 2312 | 27.784 | 27.784 | 27.784 | 1467 | 0 | 0 |
| Video | 2313 | 27.490 | 27.490 | 27.490 | 1717 | 0 | 0 |
| Video | 2314 | 27.217 | 27.217 | 27.217 | 1643 | 0 | 0 |
| ExCamera | 2315 | 97.701 | 96.010 | 96.010 | 362 | 1 | 1 |
| ExCamera | 2316 | 98.018 | 98.003 | 98.003 | 410 | 2 | 2 |
| ExCamera | 2317 | 93.616 | 93.616 | 93.616 | 320 | 0 | 0 |

Counts of existing opportunities and resets arise in different evolving runs and are not matched action lists. The generalized reset improved full-run P99 only on MapReduce seed 2309 (approximately 6.2% versus the existing conversion rule); Video had no actions, and the ExCamera resets produced identical full-run P99 and means. ExCamera's existing conversion policy did differ from original F7 on two traces; that is not an effect of the reset. ML has no join in this DAG and the join conversion rule has no action. These findings do not establish that other workloads can never benefit. Warm-up for ExCamera was 60 s rather than the earlier live setup's 180 s, and all loads were uncapped simulator cases.

## Same-state scorer test

The unchanged-cooldown baseline yielded 13 qualifying states across three traces; the fixed early/late sampling rule selected six: three MapReduce and three ExCamera. Five one-reset replays reproduced the control event hash and were full-run no-ops. The sixth, MapReduce 2309 at 132 s, reduced P99 by 0.01066 s, less than the preregistered 1% material threshold, while helping 2,959 and harming 2,752 workflows; the largest individual loss was 0.819 s. Thus none of the sampled alternatives was a material P99 win or harm.

The frozen simple scorer selected reset for four of six states; all four had no material P99 gain, including three exact no-ops. It kept the other two. This indicates over-selection under this small sample, not that any of its selected decisions caused a material P99 regression. With no material wins or harms, the test cannot measure winner recall or establish meaningful ranking agreement; Spearman rank was not computed because there were too few distinct outcomes. The full-rule improvement on 2309 can involve later or repeated actions and is not explained by the two sampled single-reset states. Claims about interaction or a better sequence need their own matched trajectory test.

## What stays open

The observed gap is currently workload- and trace-dependent. Before training a graph/set model, more independently selected states with measured material wins and harms are needed, along with a simple comparator and explicit donor-stage and workflow loss checks. Investigate recurring decisions or a short sequence if a registered matched test shows they account for the 2309 full-rule gain; do not treat these consumed outcomes as validation. The feature scorer reads only current assigned unfinished tasks, trailing-rate estimates, busy work, replica counts, cold-start and feasible idle donors; its immediate-donor filter can miss donors that become available later. A no-op is not evidence that a learned score could have predicted a material gain.
