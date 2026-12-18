---
title: "Candidate coverage and the next HOST-1 locality study"
type: synthesis
created: 2026-12-08
updated: 2026-12-08
status: review
author: llm
---

# Candidate coverage and the next HOST-1 locality study

**Correction, 8 Dec 2026:** The v1 generator ranked routed traffic backwards. Its outcomes describe the layouts actually generated, but its recurrence result cannot close the intended routing-aware candidate family. See [[host1-routing-aware-locality-corrected]] and [[host1-routing-aware-locality-corrected-results]] for the audit and corrected fresh-seed study.

## Fresh comparison preregistration

**Status:** registered, implementation frozen, and 24-state comparison complete on 8 Dec 2026. The previous section's retrospective analysis used consumed pilot and v2 outcomes. Those results set the study question only. The thresholds and selected seeds below were frozen before new outcomes.

### Question and objective

At F7's first scheduled re-layout, does a deterministic candidate bank contain layouts that reduce cross-physical-host MB per completed workflow while keeping full-run arrival-to-completion workflow P99 within 5% of matched F7? Video is primary. MapReduce is a separately reported replication. F7 supplies the count proposal and continues its router, mover, lifecycle and later re-layouts after the candidate is applied.

### Fresh trace reservation

Reserve development seeds **456–461** for Video and MapReduce at medium and high demand. This gives 24 independent workload × seed × demand decision states. Seeds were selected by scanning result filenames and reservation/manifest seed fields under `results/` and `~/testbed-results/` only. No outcomes, candidate labels or metrics were opened. Prior seeds 421–423, 434–448 and 450–455 are excluded. Formal held-out seeds 7–10 remain closed. The exact record is `results/host-network/host1-routing-aware-locality-v1/trace-reservation.json`.

### Frozen thresholds and candidate budget

- **Primary P99 guard:** candidate full-run P99 ≤ 1.05 × matched F7 P99 in each cell. Also report the paired P99 difference in seconds and the +2% guard as a fixed secondary column.
- **Minimum worthwhile traffic saving:** at least **10% lower cross-host MB per completed workflow** than matched F7 in the same cell. Report absolute MB/completion as well as percent.
- **Required recurrence:** Video must have at least one candidate meeting both thresholds at **both medium and high demand in at least 4 of the 6 independent seeds**. Wins must occur in at least two seeds at each demand level. Multiple candidates and demand cells within a seed do not count as separate independent traces.
- **Candidate budget:** at most **five distinct non-F7 layouts per captured state**, plus the F7 control. Fixed candidate slots are the existing node-overlap and host-overlap candidates, one producer-preserving consumer move to the host with the greatest recent routed input volume, one destination on that host with the lowest current projected queue-plus-transfer finish, and one count-preserving producer–consumer exchange ranked by recent routed cross-host bytes. Rank only with the most recent 60 seconds ending at the decision time. Enforce exact F7 per-function counts, weighted node capacity, stage coverage and the existing per-decision move budget. Deduplicate layouts. If a slot is infeasible or duplicates another layout, record it empty and do not replace it.

**Pre-outcome implementation clarification (8 Dec 2026):** The first scheduled re-layout is at simulation time 12 s in this setup, so a complete 60 s of prior history does not yet exist. History-based slots use only the interval `[max(0, decision_time − 60 s), decision_time]`; the bank records the actual available duration and marks the window as truncated when applicable. It never pads the interval or reads later events. For candidate edits, “within F7's move budget” means candidate additions and removals relative to the pre-decision layout may each be no greater than the corresponding F7 proposal counts; candidate replica counts remain exactly those proposed by F7. A slot that cannot satisfy these rules remains empty. These clarifications were recorded before any candidate outcome branch was opened.

### Matched replay and analysis

For every captured state, run each distinct feasible candidate and F7 from the same captured prefix with matched arrivals and keyed task-duration draws. Apply the candidate at the first scheduled re-layout and let F7 continue normally through workflow completion. Require identical arrival and prefix hashes, initial state, completed request cohort and exact replica counts. A missing or mismatched branch is reported without substitution. Limit each branch to 45 minutes.

Report every candidate's P99 seconds and change from F7, cross-host MB/completion and change from F7, workflow completion count, same-host and same-node transfer, relocated MB, task moves, candidate feasibility and layout identity. Report cell-level frontier counts at the 0%, 2% and 5% P99 allowances. Summarize recurrence at the independent-seed level. The best realized alternative is a headroom diagnostic with hindsight and cannot be presented as an online scorer result.

### Stop and decision rule

Stop a branch on hash, count, capacity, cohort or frozen-input mismatch and retain the failed record. Stop expansion if fewer than four complete seeds remain. **Proceed to a separately registered scorer study only if** Video meets the recurrence rule above. If qualifying layouts exist in fewer than four seeds, or only at one demand level, report the measured headroom and close this candidate family. MapReduce is descriptive replication and cannot rescue a failed Video primary gate. No training or formal evaluation is part of this study.

The candidate generator implementation and replay runner must be frozen by checksum before the first outcome branch starts. Any change after an outcome is opened requires a new registration and new seeds.

## What the saved results show

Video is the strongest target for reducing cross-host MB per completed workflow under the 2% P99 guard. In v2, Video seed 450 at high demand went from 5.716 to 3.926 MB per completion (−31.3%) with P99 up 0.41%. Both scorers chose that layout. The aggregate comparison still failed the registered gate. The best v2 MapReduce saving selected by either scorer under the guard was about 0.000606 MB per completion, so relative improvements in this cell represent little absolute traffic.

| Workload | Distinct alternatives in v2 banks | Alternatives run to completion | Feature-only / Graph–Set cells with lower traffic and guard pass |
|---|---:|---:|---:|
| Video | 63 | 23 | 10/18 and 9/18 |
| MapReduce | 54 | 18 | 0/18 and 9/18 |

Counts of alternatives are within cell, excluding F7 and deduplicating alternatives selected by both scorers. Guarded savings include any strictly negative measured traffic difference and are descriptive. The archived Video pilot found at least one lower-traffic alternative within its mean and P99 tolerances in 9/9 states across three seeds. In v2, evaluating just the selected alternatives leaves unresolved whether better layouts were available in the bank. In a separate Video placement study, a proxy based on independent replica shares predicted good layouts that increased realized cross-host traffic. F7's routing can send consumers elsewhere when the colocated replicas are busy. Earlier ML traces also showed that early traffic savings can reverse even when the layout stays fixed.

## Proposed experiment

1. Use Video as primary and MapReduce as a separately reported replication. At a small set of prespecified scheduled re-layout points, use F7's proposed counts and weighted capacity. Include F7, the existing overlap candidates as a reference family, and a small set of alternatives that move consumer capacity toward the hosts where the upstream tasks actually finish. Use recent producer completions and routed handoffs, current queues and incoming work to propose destinations. Preserve producer placement first, with a second variant allowing a paired producer–consumer edit. Use deterministic moves or exchanges and a common bound on additions and removals. Check that the candidate preserves stage coverage and does not drain service capacity on a busy host. Reuse F7's router, mover and later re-layouts.
2. Freeze the bank sizes, decision times, minimum savings and recurrence rule before opening fresh development outcomes. For each captured decision, run every distinct feasible alternative and its F7 control from the same state through completion, with matched arrivals, service draws and request cohorts. Compare the best realized alternative in each bank by cross-host MB per completed workflow subject to full-run arrival-to-completion P99 at most **1.05 times matched F7's P99 in each cell**. Report the **1.02 times F7** comparison as a prespecified secondary reading, and give the P99 change in seconds as well as percent. Report opportunity frequency by independent trace and the absolute traffic effect. A larger bank earns further work only if it repeatedly improves that frontier. The best realized alternative is a diagnostic that uses hindsight.
3. If there is headroom, freeze a simple scorer that estimates ordinary cross-host handoff MB and the traffic from moved work, with a separate guard-risk estimate from queue pressure and cold capacity. Score only with information available at re-layout. Use the traffic broken down by stage and host, per-interval queue and transfer outcomes, and full-run guard results to distinguish prediction errors from savings that reverse later. Validate the selector on disjoint development traces. A queue screen or predicted guard pass cannot guarantee the realized P99 limit.
4. Train Graph–Set only if the new bank has recurring guarded savings and the simple rule regularly misses them. The hierarchical graph encoder represents stage dependencies, data volumes, and logical nodes grouped by physical host. The set encoder compares the complete feasible layouts. Predict cross-host savings in MB per workflow and P99 guard risk separately. Compare against the simple scorer on the same banks and validate the frozen selection policy under its own closed-loop trajectory before claiming a recurring scheduled re-layout benefit.

## Evidence base

- [[host1-locality-fresh-comparison-v2]] and its saved per-cell candidate IDs, results and guard outcomes.
- [[f7-placement-locality-bounded-analysis]] for the archived Video and MapReduce same-state comparisons.
- [[learned-placement-engine]] for the prior Video joint queue/locality study and the ML interval-by-interval traffic analysis.

## What stays open

The saved outcomes do not show whether the candidate banks contain an unselected reliable improvement or whether using recent routed handoffs will produce one on fresh traces. This proposal is based on consumed results. The next comparison needs its own preregistration and disjoint seeds.

## Fresh v1 comparison results

**Integrity:** 24/24 states completed across Video and MapReduce, seeds 456–461, medium/high demand. All 79 full-run branches (24 F7 controls and 55 unique feasible alternatives) completed with matched prefix, arrivals and complete request cohorts. There were no failed branches. The runner verified its frozen checksums before each cell. Candidate alternatives were persisted before their outcome branches. The first re-layout was at 12 s, so the routed-history slots used and recorded only the available 12 s; they did not pad or read future events.

The two registered consumer-move slots were infeasible in every state under F7's count, capacity, coverage and move-budget constraints. They remain empty in the saved banks. Other slots were also left empty when infeasible or duplicate. Consequently the outcome evidence covers the feasible node-overlap, host-overlap and routed-pair-exchange alternatives only.

| Workload | Demand | Mean F7 P99 (s) | Mean F7 cross-host MB/completion | States with ≥1 alternative meeting +5% P99 and ≥10% traffic-saving gates | Feasible alternatives |
|---|---|---:|---:|---:|---:|
| Video | medium | 33.073 | 6.223704 | 4/6 | 15 |
| Video | high | 71.136 | 11.716062 | 2/6 | 15 |
| MapReduce | medium | 1.292 | 0.004530 | 3/6 | 12 |
| MapReduce | high | 2.009 | 0.009364 | 3/6 | 13 |

Video had qualifying states at both demand levels, but their overlap across independent seeds was only **seed 461**. Medium qualified on seeds 456, 457, 458 and 461; high qualified on seeds 460 and 461. Thus only 1/6 seeds had a qualifying alternative at both demand levels, below the preregistered 4/6 recurrence requirement. MapReduce is descriptive replication and does not rescue the primary Video gate.

The table gives, for each cell, the lowest-traffic alternative among those passing the +5% P99 guard. Negative savings mean that even the least-traffic option inside the guard moved more cross-host data than F7. `ΔP99` is candidate minus F7 in absolute seconds and percent. This is a best-realized-bank diagnostic, not an online selection result.

| Workload | Seed | Demand | Feasible alternatives | Best within +5%: slot | Traffic saving | ΔP99 (s) | ΔP99 (%) | Meets ≥10% saving gate? |
|---|---:|---|---:|---|---:|---:|---:|:---:|
| Video | 456 | medium | 3 | host overlap | +37.3% | +0.125 | +0.46% | Yes |
| Video | 456 | high | 2 | host overlap | +0.6% | +0.000 | +0.00% | No |
| Video | 457 | medium | 2 | host overlap | +17.8% | −0.119 | −0.42% | Yes |
| Video | 457 | high | 2 | host overlap | +8.8% | −0.737 | −1.45% | No |
| Video | 458 | medium | 2 | node overlap | +11.6% | +0.287 | +0.96% | Yes |
| Video | 458 | high | 2 | host overlap | +3.6% | −0.065 | −0.11% | No |
| Video | 459 | medium | 3 | host overlap | −0.0% | +0.179 | +0.41% | No |
| Video | 459 | high | 3 | node overlap | +1.1% | −0.487 | −0.66% | No |
| Video | 460 | medium | 2 | host overlap | −0.3% | −0.789 | −2.67% | No |
| Video | 460 | high | 3 | host overlap | +27.9% | +1.041 | +2.86% | Yes |
| Video | 461 | medium | 3 | host overlap | +26.6% | −0.389 | −1.00% | Yes |
| Video | 461 | high | 3 | host overlap | +17.3% | −0.366 | −0.50% | Yes |
| MapReduce | 456 | medium | 2 | routed pair exchange | +18.7% | −0.001 | −0.07% | Yes |
| MapReduce | 456 | high | 2 | node overlap | +16.4% | −0.038 | −2.82% | Yes |
| MapReduce | 457 | medium | 2 | node overlap | +1.9% | +0.001 | +0.08% | No |
| MapReduce | 457 | high | 2 | node overlap | +0.8% | −0.003 | −0.20% | No |
| MapReduce | 458 | medium | 2 | node overlap | −4.0% | +0.000 | +0.01% | No |
| MapReduce | 458 | high | 3 | host overlap | +6.6% | +0.000 | +0.02% | No |
| MapReduce | 459 | medium | 2 | routed pair exchange | −0.9% | +0.007 | +0.47% | No |
| MapReduce | 459 | high | 2 | routed pair exchange | −0.2% | +0.020 | +0.44% | No |
| MapReduce | 460 | medium | 2 | node overlap | +16.2% | −0.008 | −0.60% | Yes |
| MapReduce | 460 | high | 2 | node overlap | +10.3% | −0.074 | −3.52% | Yes |
| MapReduce | 461 | medium | 2 | host overlap | +24.2% | −0.003 | −0.21% | Yes |
| MapReduce | 461 | high | 2 | node overlap | +21.1% | +0.011 | +0.77% | Yes |

**Registered decision: CLOSE this candidate family; do not train a scorer on this bank.** The bank contains strong Video medium-demand savings and two high-demand wins, but the wins do not recur at both loads on enough independent seeds. Also, the two history-directed consumer-move slots never produced a feasible candidate under the fixed F7 move budget. A different candidate generator would be a new study and must use new reserved seeds; seeds 456–461 are consumed.

Reproducible outputs are in `results/host-network/host1-routing-aware-locality-v1/`: per-cell banks and outcomes under `cells/`, checksum freeze under `implementation-freeze.json`, and validated summary under `analysis-summary.json`. The summary code is `output/data-analysis/host1_routing_aware_v1_analysis.py`.

## Descriptive check of the wider P99 allowance

Applying only the P99 and traffic conditions to the archived pilot branches, widening the guard from +2% to +5% leaves Video at 15 of 24 traffic-saving branches across all nine states. MapReduce goes from 8 to 10 of 22 traffic-saving branches across the same six states. In v2, the shared Video choice that exceeded +2% would pass at +5%, but its cross-host traffic rose by 0.0531 MB per completion. The MapReduce guard violation, at +21.73%, remains outside the wider limit. These retrospective counts describe the saved alternatives and selections. They do not measure how a selector with different settings would behave. The v2 decision uses its original registered +2% guard.
