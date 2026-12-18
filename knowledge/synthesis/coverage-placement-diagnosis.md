---
title: "Why the independent coverage rule missed lower P99 layouts"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Why the independent coverage rule missed lower P99 layouts

## Evidence base

Exploratory analysis of the completed [[coverage-aware-placement]] study. Its registered stop stands. The 29 decisions use 15 consumed training source rows, some shared across workloads. The 352 matched branches include 348 shortlisted layouts and four additional native controls. No simulation or fitting was performed. Run `python -m testbed.diag.diagnose_coverage_placement` from the repository root with the project environment to reproduce `output/data-analysis/coverage-placement/stage4-diagnosis.json`. The analysis checks the frozen inputs, regenerated picks, both scores, native event hashes, matched arrivals, service draws, initial layouts and completed cohorts.

### Opportunity and selection

A win here means full-run arrival-to-completion P99 at least 2% below the matched native F7 value. A harm means at least 2% above it. The original, stricter gate required an extra candidate to beat F7 and both rules by 2% on at least three decisions across two pressure strata. These columns count states. The last column counts individual candidates.

| Workload | States | Any win among 12 | Simple picked win | Coverage picked win | Coverage picked harm | Registered extra wins | Winning / harmful layouts tested |
|---|---:|---:|---:|---:|---:|---:|---:|
| MapReduce | 8 | 4 | 2 | 0 | 2 | 2 | 5 / 8 of 96 |
| Video | 8 | 0 | 0 | 0 | 0 | 0 | 0 / 6 of 96 |
| ML | 5 | 2 | 0 | 0 | 0 | 1 | 7 / 0 of 60 |
| ExCamera | 8 | 4 | 2 | 1 | 0 | 1 | 17 / 2 of 96 |

The earlier archived bank at 24/29 callbacks contained only one layout. Its equal-change constraint fixes the layout whenever F7 makes zero changes. Nine of the ten states with wins here were such no-change states. Independent generation can therefore expose previously excluded improvements. Its minimum-change anchor still equaled the native layout on 25/29 states, including 24 where both left the current layout unchanged. The anchor takes supplied counts and existing placements. Agreement is compatible with independent generation.

For every pair of shortlisted layouts with faster P99 at most 98% of slower P99, count whether the score preferred the faster one. Average the fraction correct equally over states containing such pairs. Score ties within 1e-12 earn no credit. The results are descriptive on a shortlist selected partly by these very scores. Pairs share branches.

| Workload | Informative states | Simple correct | Coverage correct |
|---|---:|---:|---:|
| MapReduce | 5 | 58.3% | 30.7% |
| Video | 4 | 86.8% | 54.7% |
| ML | 2 | 69.5% | 37.2% |
| ExCamera | 7 | 48.2% | 37.7% |

### The search still leaves many simple moves untested

Enumerate every swap of one copy each of two different functions between two nodes of the independent anchor, preserving counts and weighted node capacity. Match layouts by hash, regardless of how they were generated. Feasible here uses Stage 4 constraints. Counts sum over states. Only the shortlisted swaps have outcomes in this comparison.

| Workload | Feasible swaps | In 64-layout banks | In 12-layout shortlists | Swap wins / harms | States with a swap win |
|---|---:|---:|---:|---:|---:|
| MapReduce | 2,420 | 143 | 28 | 3 / 1 | 2 |
| Video | 297 | 150 | 64 | 0 / 4 | 0 |
| ML | 306 | 96 | 28 | 3 / 0 | 1 |
| ExCamera | 684 | 190 | 45 | 14 / 0 | 3 |

Twenty of 29 winning candidate records and five of 16 harmful ones were single swaps. Ten of those 20 wins came from one ExCamera state, seed 12108. The sample gives no estimate of the win rate among omitted swaps. Even with 64 layouts per state, the generator's directed draws weight demand at the source of a transfer, so a busy location can lose a replica. In MapReduce, 21 generated layouts raised capacity at any queued node-function pair relative to the anchor, and 54 reduced it at one or more such pairs. These categories can overlap. Nine increases and zero cuts survived selection.

### Two specific score failures

The rule in `dfps/coverage_placement.py` minimizes pressure, node and host losses, estimated cross-host volume and churn. It distributes rate-derived work according to the current replicas and adds queue counts. Thus local demand partly reflects earlier allocation. The pressure term divides by at least one, so it leaves zero and one copy indistinguishable within that term. Separate penalties charge for the last copy. The score ignores actual busy counts, the delay until a new replica can serve, and the timing of work arriving from upstream. The traffic estimate in `dfps/block_sa_value.py` uses replica fractions at the two ends of each edge. It cannot represent how specific tasks will be routed. Score differences below are in heuristic units, lower preferred.

* MapReduce 12123 and 12127, both at 672 s. A map-for-shuffle swap sends one shuffle replica from host 2 to node 1 on host 0, removing host 2's last copy. On 12123 there were five shuffle tasks waiting at node 1. The pressure reward of 0.04578 exceeded all penalties of about 0.0274. Coverage picked the swap from node 7. P99 rose from 1.35593 to 1.55387 s and relocations rose from 184 to 289. The only two choices with that shuffle transfer both harmed P99. The other ten were within 0.02% of F7. On 12127 there were two tasks waiting. The pressure reward of 0.01826 fell below penalties of about 0.0388. Coverage ranked the swap from node 6 last of 12. It was the simple rule's pick and the best tested layout, 2.39643 s versus 2.65133 s, with 783 versus 850 moves. The 2.5022 s alternative was best only among the extra candidates. At the callback 60/65 reduce replicas were busy on 12123 versus 25/55 on 12127. This suggests checking the next stage's ability to absorb work. The cases differ in several other ways and cannot identify the cause.
* MapReduce 12108 at 432 s. The anchor scored 0.92337. Native F7, outside the 12, scores 0.92959 when evaluated separately. The chosen and best layouts both add shuffle at node 0, change split to reduce at node 3, have no weighted coverage losses, and use three additional relocations of replicas relative to the anchor. The chosen layout cuts reduce at node 5 (7/9 busy) and map at node 6 (10/12 busy). The best cuts reduce at node 8 (0/8 busy) and map at node 7 (0/11 busy). The chosen layout's score improvement came entirely from its traffic term (−0.00851 versus anchor). Actual full-run cross-host MB rose 2.71% versus F7, P99 rose from 1.25653 to 1.44094 s, and moves rose from 96 to 159. The best layout achieved 1.21947 s and 73 moves. The score ranks it sixth. These layouts also differ in destination hosts. Reducing busy capacity alone cannot be identified as the cause.

### Limits of a common rule

All five MapReduce winning layouts had fewer task relocations than F7. All eight harms had more. But only 2/7 ML and 8/17 ExCamera winners reduced moves. ML 12131 improved from 46.6432 to 43.2899 s while relocations rose from 1,028 to 1,190. Moves are measured after the decision and include reroutes. They do not establish causal direction. [[block-sa-surrogate-test]] also records that adding past mover history failed to improve top-choice regret.

The 29 decisions matched counts at the changed callback. Subsequent control and lifecycle remained active. Total provisioned container-seconds differed from F7 by over one second in 20/60 ML and 39/96 ExCamera shortlisted branches, and zero such branches on MapReduce and Video. Full-run resource differences cannot be attributed to a particular subsequent action from the aggregates alone.

A separate data-quality check found that `arrival_history_4s` folds all arrivals older than eight seconds into the first bin in `testbed/diag/host1_outcome_labels.py`. With the 30-second lookback these bins span 22, 4 and 4 seconds. All 29 totals agree with the 30-second rate. Neither tested score consumes the field. Reconstruct equal windows or normalize by their actual widths before using it for trend features.

## What stays open

Prioritize a matched mechanism check on consumed cases before fitting a model. Compare the independent anchor with the two 12108 exchanges and the opposite 12123/12127 cases. Include ML 12131 and ExCamera 12108 as checks on transferability and a Video control. Trace the same request IDs through release, readiness, service start, reroutes, relocations and next-stage wait through completion. Separate changes before the next layout from persistence and later count changes. Check whether congestion moves to the next stage or the donor site. Hold training until a decision-time rule can improve on the simple selector and avoid large regressions on disjoint rows. All findings here describe selected callbacks followed by F7 and cannot establish the performance of an always-on placement controller.
