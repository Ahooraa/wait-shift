---
title: "Independent review of the MODRL router adaptation plan"
type: synthesis
created: 2026-12-14
updated: 2026-12-14
status: review
author: llm
methodology: quantitative
---

# Independent review of the MODRL router adaptation plan

## Executive assessment

[[modrl-paper-adaptation-plan]] describes a feasible direction for a paper-inspired online router and distinguishes the historical MapReduce performance result from the proposed all-workload evaluation. Zero-correction parity uses deterministic completion-time routing; F7 is a performance comparison. The Azure cache exists but zero source rows were certified globally clean under the prior conservative audit. The user accepted documented limited-provenance development evidence, but the router split remains unreserved. The core router, reward and transition code is implemented. Focused checks passed, and the exact zero-head shortcut passed full-run parity on all four workloads. The unshortened neural path separately passed ExCamera parity; MapReduce and ML full-forward attempts were stopped before paired results because feature construction became too slow. Those timing results are recorded as an implementation limitation, not a parity conclusion. The training budget, uncertainty targets, comparison gates and data manifest still require a separate registration. No model training or formal evaluation was performed.

## Evidence base

The verified paper is Zhi Wang, Wenhan Zhan, Hancong Duan and Hualong Huang, *Multiobjective optimization deep reinforcement learning for dependent task scheduling based on spatio-temporal fusion graph neural network*, Engineering Applications of Artificial Intelligence 148 (2025), article 110337, DOI 10.1016/j.engappai.2025.110337. Its supplied full text is `/home/ahoora/Downloads/2025-Multiobjective optimization deep reinforcement learning for dependent task scheduling-ec61652c.md`; the publisher record is https://www.sciencedirect.com/science/article/pii/S0952197625003379. Sections 4.1–4.4 support the GAT, task-priority LSTM, Set Transformer, Dueling Double DQN and prioritized-replay descriptions. Section 5.4 supports the stated dataset-specific ablation trade-off. The paper's task-order LSTM is not a demonstrated runtime-history model.

Repository records reviewed include [[drl-graph-set-router-results]], [[drl-graph-set-router]], [[completion-time-router]], [[f7-four-workflow-forecast-headroom]], [[f7-multi-workflow-burst-p99]], [[outcome-supervised-window-study]], [[outcome-supervised-layout-selector]], [[f7-placement-locality-bounded-analysis]], [[frozen-placement-score-ablation]], and [[problem-scope]]. Code inspected includes `dfps/graph_set_router.py`, `dfps/drl_router.py`, `dfps/projected_router.py`, and `testbed/diag/drl_graph_set_router_study.py`.

## Changes and review findings

The plan was already revised before this review to reflect most of the requested corrections. This review preserves those edits rather than claiming them as new modifications. Two additional changes made here identify the unreserved provenance decision at the top and identify unresolved state observability before implementation.

| Location | Previous concern | Current text and assessment | Reason |
|---|---|---|---|
| Purpose and Step 2 | A zero-head policy could be mistaken for native F7 | Exact parity uses completion-time routing. F7 is the performance comparator. | Verified mismatch in the pasted checklist, corrected by the user's explicit instruction. |
| Purpose and Step 6 | Cache existence confused with certified clean source rows | Cache exists. The audit cannot certify historical independence. The provenance standard is a study decision and the split remains unreserved. | Prior pitfall and explicit user correction. |
| Step 3–4 | Live DAG and incoming-work features assumed accessible | Added a feasibility check at both callbacks with a deterministic observable substitute or a hold if unavailable. | Missing implementation evidence. |
| Steps 1–4 | Action and information boundary | Root and single-parent late-binding choices use the same eligibility mask. Singleton and empty cases are specified. The model outputs a node score; joins and other planning stay in the existing adapter. | Reviewed for internal consistency. |
| Steps 4–5 | Terminal P99 gives weak per-action feedback | A time-integrated tail-excess reward, elapsed-time discount and drain are defined. Alignment with P99 is a measured validation diagnostic. | Missing specification. |
| Step 6 | No estimate proves data or episode adequacy | Earlier numeric budgets are examples only. Training time, trace count, power and hyperparameters remain open. | Unverified adequacy. |
| Step 6 | Best checkpoints could alias live tensors | Require detached clones, atomic write and a save/load checksum. | Prior checkpoint bug. |
| Step 7 | Proximity gate could be mistaken for improvement | Numerical proximity and mover guards are proposed for review, with explicit separate improvement criteria required before execution. | Prior gate and framing. |
| Step 7 | Ablations and independent baselines could be confounded | Matched learners share data, masks, budgets and observable features. Heu/CLU/RL use their native lifecycle and empty starts, so their systems comparison cannot isolate routing. | Fairness. |
| Step 8 | Demand gate and bank ceiling could be misreported | Original outcome-supervised evaluation used no demand gate. The 1.09% is an average over 32 saved banks. | Prior pitfall. |

## Quantitative claim verification

Counts below treat each row of this table as one claim group. Proposed thresholds, design parameters, and paper hyperparameters are identified as proposals or source settings, rather than observed performance.

| # | Claim in or directly supporting the plan | Source and status |
|---|---|---|
| 1 | MapReduce DRL/F7 P99 ratio 1.0115 and DRL/completion 0.9962 across three development traces | **Verified.** [[drl-graph-set-router-results]], lines 42–59. |
| 2 | Pilot passed 5% F7 proximity and mover guards, failed 3% improvement | **Verified.** [[drl-graph-set-router-results]], lines 14 and 52–59. |
| 3 | Pilot used nine training rollouts, three seeds, at most 4,096 sampled decisions | **Verified.** [[drl-graph-set-router]], frozen policy section; `testbed/diag/drl_graph_set_router_study.py:37,225–250`. |
| 4 | Historical zero-head parity had 281,946 ML and 313,857 MapReduce decisions | **Verified.** [[drl-graph-set-router-results]], lines 26–34. Completion-time, not F7, is the reference. |
| 5 | 13/15 task alternatives finished earlier, 11/15 workflows improved and none met material threshold | **Verified.** [[completion-time-router]], line 338. |
| 6 | Mover-off absolute effects grew in 8/8 non-null states, while the registered directional gate was 2/5 MR and 4/5 ExCamera | **Verified.** [[f7-four-workflow-forecast-headroom]], lines 128–134. The absolute-value result is post hoc and the preregistered outcome is mixed. |
| 7 | 121/271 redirects arose in a separate MapReduce audit | **Verified.** [[f7-four-workflow-forecast-headroom]], lines 78 and 84. These data do not establish the proposed router's causal mechanism. |
| 8 | The 1.09% is the average best-candidate improvement across 32 MR validation banks | **Verified.** [[f7-four-workflow-forecast-headroom]], lines 78 and 156. It is not a global bound. |
| 9 | Conservative audit certified 0/200 rows, and 14,110 of 14,464 outcome-marked rowless files remained unresolved after 354 were linked | **Verified.** [[outcome-supervised-layout-selector]], lines 16–18 and 28. Unresolved markers are not confirmed Azure outcomes. |
| 10 | Forecast reservation uses seeds 160199, 160367, 160390, 160489 and rows 104, 45, 87, 137 | **Verified.** [[f7-four-workflow-forecast-headroom]], reservation table at line 267. |
| 11 | Corrected readiness WAPE 32.68% vs 35.16% for ExCamera, 16.68% vs 16.78% for MR | **Verified contextual claim**, not quoted as a result in the reviewed plan. [[f7-four-workflow-forecast-headroom]], lines 178 and 186. |
| 12 | Paper hyperparameters 1e-4 learning rate, 256 batch, 0.005 target update, 0.99 per-step discount | **Verified as the paper's settings.** Supplied paper Table 2, line 136. These are not verified settings for this online study. |
| 13 | Proposed 5% geometric proximity, 10% per-trace ceiling and 10% aggregate move guard | **Verified as proposals only.** [[modrl-paper-adaptation-plan]], Step 7. These do not assert observed results or replace prior gates. |
| 14 | Prior 12/4/8 split and 24/48/96/192 episodes are adequate | **Unverified.** No power analysis or implementation timing supports adequacy. The plan explicitly treats them as discarded planning examples. |

**Count convention.** 13 claim groups are verified and one is unverified. No historical numerical result required correction during this review. A proposed threshold is verified only as a proposal; this does not establish that it is statistically adequate. Paper methodological descriptions are verified separately in Evidence base. No external SHA-256 is cited in the reviewed plan.

## Prior pitfalls and limits

| Check | Assessment |
|---|---|
| Checkpoint cloning | Detached tensor clones, atomic write, and save/load state-hash verification are implemented. Runtime verification is pending because PyTorch is unavailable in the active environment. |
| Provenance | Pass as disclosure; unresolved as a study decision. The conservative audit cannot certify clean rows. |
| Holdout 7–10 | Pass as a planning exclusion. Associated row identification must be checked when a manifest is eventually built. |
| Request mover vs scheduled re-layout | Pass. Step 7 logs distinct mechanisms. |
| Compounding | Pass. Mover-off post-hoc 8/8 and independent 121/271 destination audit are identified, with the mixed preregistered gate and separate trace sets. |
| Small-n power | Pass as a disclosed gap. No power claim is available. |
| Demand gate | Pass. Earlier outcome-supervised evaluation is described as having no demand gate. |
| 1.09% | Pass. Bank average, not global bound. |

The simple PPO implementation constructs nominal function-level graph features in `dfps/graph_set_router.py:126` and caches embeddings in `dfps/drl_router.py:110`. The graph attention block at `dfps/graph_set_router.py:17` uses direction/presence of edges rather than edge volume directly. `dfps/drl_router.py:130` consumes per-node queue/transfer-derived candidate scores and applies a bounded learned residual. This supports a candidate input-gap explanation, not a causal diagnosis.

The study's learned arms and ablations are specified with matched raw observations, action masks, seeds, reward and training budgets. Native F7 and completion-time do not use identical feature processing or learning. Matched initial scenarios do not force identical later live states, so paired interpretation must use common external arrivals and keyed task draws. Heu, CLU and RL have distinct empty-start/on-demand lifecycle conditions in [[frozen-placement-score-ablation]], line 18. The study must name exact builders, checkpoints and warm-up choices before claiming end-to-end comparisons.

The defined tail-excess integral weights every measured workflow equally, is zero when none is above its threshold, and uses training-only F7 thresholds. The discounted transition return is a surrogate and its return is not the undiscounted tail-excess sum. The latter must be checked separately. Neither training reward nor a forecast accuracy change establishes P99 improvement.

## Implementation follow-up

The implementation adds `dfps/modrl_d3qn.py`, `dfps/modrl_router.py`, opt-in task-state tracking in `dfps/sim.py`, and callback context plumbing in `dfps/projected_router.py`. The Graph–Set and fixed-padding MLP heads share a zero-initialized learned residual over the completion-time prior. The live observation includes decision-time task progress, per-function/node queues and incoming work, lifecycle counts, capacity, HOST-1 locality, and candidate-dependent input/output transfer summaries. The reward records both normalized discounted transition reward and unweighted tail-excess seconds. A small unit-test file was added.

A second independent code review found two concrete robustness issues, which were fixed: incomplete multi-root plans could leak transitions for route choices that were never committed, and one scorer instance could retain reward cohorts across runs with restarted request IDs. Failed root plans now invalidate that training episode; training requires an explicit episode transition cap; completed cohort payloads are released; and `reset_episode()` clears per-run reward state. The independent reviewer also verified that zero learned advantage uses completion-time routing, not native F7. The reward clock now includes pre-decision tail time in aggregate diagnostics, root storage no longer double-credits provisional root reservations, and the observation adds request age.

At the time of this review, the local Python environment lacked NumPy, PyTorch and pytest, so execution moved to isolated temporary workspaces on the researcher-provided helper laptops; the project repository on those machines was not changed. Two focused zero-head tests passed. The exact zero-head path matched completion-time routing across four full runs; the unshortened path had passed only ExCamera, with MapReduce and ML still incomplete. Completion-time routing remains the parity target and native F7 the performance reference; the router has no F7 fallback.

## Status update (2026-12-14)

The unshortened Graph–Set zero-head path subsequently passed on MapReduce seed 1307: 313,857 of 313,857 route choices matched completion-time routing, all 34,409 requests completed, and the arrivals, initial layout, task-keyed draws, metrics and event hash matched. Direct same-state and live-feature checks also passed. The full scorer took 2,511.59 s, with 7.51 ms mean and 18.50 ms P95 scorer time. A limited-provenance, source-row-disjoint MapReduce training/development split is now metadata-reserved, and the bounded comparison rules are registered in [[modrl-graph-set-mlp-mapreduce-pilot]]. No pilot reference outcomes or training episodes have started; formal evaluation remains closed.

## User decisions before a registration

1. **Trace source and provenance.** Accept explicitly limited-provenance Azure development evidence, with identified prior rows excluded, or supply an alternative source whose lineage can be verified. The former can support a qualified development comparison; the latter can support stronger split claims if independently audited.
2. **Training and evaluation budget.** Choose a bounded development budget after measuring all-workload rollout costs, or target a powered claim and first determine the needed number of independent source rows from available variance. Network initializations and episodes are not independent traces.
3. **Primary success rule.** Approve or revise the proposed per-workload 5% geometric proximity and per-trace 10% limit. Choose whether to impose 5% per trace and/or the prior 1.25 per-trace move ceiling. Define a separate improvement margin and recurrence requirement if making an improvement claim.
4. **Comparison scope.** Decide whether Heu, CLU and the repository RL baseline enter the first end-to-end evaluation. Their distinct lifecycle and initial layouts remain part of the systems comparison and must be disclosed.
5. **Architecture and reward settings.** Freeze history ablation inclusion, history cadence, threshold quantile, discount scale, analytic prior scale, replay capacity, prioritized replay weights, target-update frequency, exploration schedule, optimizer and model sizes before training. These are design choices, not verified historical facts.
6. **Decision-time overhead.** Decide whether the suggested <1 ms mean and <2 ms P95 are binding deployment criteria or reported measurements after hardware benchmarking. Simulator makespan must disclose whether controller time is modeled.

## What stays open

The source records do not establish rollout cost on this implementation, episode-count adequacy, a power calculation, exact reward alignment with test P99, runtime availability of all proposed features, or the causal effect of graph and set components on this router. Baseline builders, frozen checkpoint identities and scenario-specific settings must be recorded before the corresponding comparison. Four named workloads cannot establish generalization to arbitrary DAGs, mixed workloads, or actual hardware. The existing ExCamera forecast study is separate and its four reserved training rows are excluded from this proposed router split.
