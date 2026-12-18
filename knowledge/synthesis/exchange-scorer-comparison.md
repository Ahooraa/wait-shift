---
title: "Exchange scorer comparison on saved placement states"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Exchange scorer comparison on saved placement states

## Evidence base

An exploratory follow-up to [[placement-exchange-mechanisms]] on the 29 previously consumed states and the 12 previously replayed independent candidates per state from [[coverage-aware-placement]]. The fixed scorer and protocol checksums were recorded before this scoring pass in `output/data-analysis/exchange-scorer/freeze.sha256`. The protocol explicitly records that outcomes and motivating states had already been inspected. This is not a prospective validation. Full per-state P99, completed counts, request moves and cross-host MB per completion appear in `output/data-analysis/exchange-scorer/results.json`. The evaluation verifies matched arrival, cohort, keyed service-draw and initial-layout hashes and native event hashes.

The scorer in `dfps/exchange_scorer.py` uses current per-node/function queues and busy replicas, past-rate incoming work apportioned by current replicas over 60 seconds, nominal service and startup times, same-host alternative capacity, and DAG downstream-stage rates. It estimates work-seconds and transition costs. This is an engineering proxy, not a calibrated prediction of actual workflow time or routing. It uses no native target layout, but the count vector is supplied from F7 for the matched comparison. It chooses the minimum score among 12 already-replayed feasible layouts, with anchor-first ties. Every replay changes one callback followed by F7's original continuing control.

| Workload | States / source rows | New scorer geometric P99 change vs F7 | Wins / harms ≥2% | Selected native F7 layout |
|---|---:|---:|---:|---:|
| MapReduce | 8 / 8 | +0.194% | 0 / 0 | 3 / 8 |
| Video | 8 / 8 | 0.000% | 0 / 0 | 8 / 8 |
| ML | 5 / 5 | −0.177% | 0 / 0 | 2 / 5 |
| ExCamera | 8 / 8 | +0.216% | 0 / 0 | 7 / 8 |

Percentages are geometric means of paired full-run P99 ratios, not pooled P99. Rows are shared across workloads, with 15 distinct source rows overall. The new scorer picked its independent anchor on 21/29 states, which happened to equal native F7 in most cases. Its behavior therefore contains no F7 routing fallback, though its selected layout often coincides with F7. It chose no material wins even though replayed candidates included F7-relative ≥2% wins in 4/8 MapReduce, 0/8 Video, 2/5 ML and 4/8 ExCamera states. The older simple scorer selected two ≥2% MapReduce wins and two ExCamera wins, with one ≥2% MapReduce harm. The new scorer had no ≥2% harms in the saved states.

Two design limitations can explain the conservatism. Estimated incoming work is distributed in proportion to the current replica allocation, so it favors preserving the placement it starts with. Same-host capacity receives a fixed 0.5 credit regardless of actual routing, and the 60-second work term, downstream weight and transition costs are heuristic and uncalibrated. The data do not establish which term causes the missed selections. The one-callback replay is not an always-on controller test. The tests in `tests/test_exchange_scorer.py` check feasibility, ties and sensitivity to queue, busy donor, same-host capacity and downstream work. Three tests pass.

## What stays open

This fixed rule does not demonstrate a material P99 gain on the saved candidates. The results are descriptive and the small, previously inspected sample cannot establish general performance or justify a transformer claim. Diagnose each score component against winning and harmful alternatives with candidate-level ablations, and separately test whether upcoming demand and alternate capacity can be estimated without apportioning demand solely by current placement. Register a fresh comparison before claiming improvement. No transformer was trained or fresh trace opened.
