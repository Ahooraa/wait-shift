---
title: "Cross-workflow F7 replica-action results"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: review
author: llm
---

# Cross-workflow F7 replica-action results

## Registered study outcome

The registered training-only screen completed all 12 reserved traces, 48 sampled decision states, and 96 one-action replay branches. Each branch completed the full measured request cohort. The frozen source verification passed after laptop collection; no evaluation traces were opened.

The primary outcome is arrival-to-completion workflow P99 in absolute seconds. A material change was registered as at least 1% of the matched control P99. The counts below are counterfactual branches, not estimates of a deployable policy's combined benefit.

| Workflow | Traces | Sampled states | Feasible alternatives per state (range) | Material P99 wins | Ties | Material harms | Traces with a win |
|---|---:|---:|---:|---:|---:|---:|---|
| ML | 3 | 12 | 19–20 | 4 | 20 | 0 | 2319 |
| MapReduce | 3 | 12 | 30–31 | 0 | 24 | 0 | — |
| Video | 3 | 12 | 15–34 | 2 | 20 | 2 | 2326 |
| ExCamera | 3 | 12 | 28–33 | 0 | 23 | 1 | — |
| **Total** | **12** | **48** | — | **6** | **87** | **3** | — |

The four ML wins all came from one trace, seed 2319. The two Video wins and two Video harms came from the same trace, seed 2326, at different decision times. ExCamera had one material harm in seed 2329; MapReduce had no material P99 changes. No workflow had wins on two separate traces, so the registered advancement rule failed. Do not train the Graph–Set scorer from this screen or present these branches as a policy-level improvement.

## Material branch details

| Workflow / seed | Decision and action | Control P99 → branch P99 (s) | Δ P99 | Δ mean (s) | Δ cross-host MB per completed workflow |
|---|---|---:|---:|---:|---:|
| ML / 2319 | Between-mover, pre-midpoint; remove f0 from node 0 | 0.8960 → 0.8809 | −0.0151 (−1.69%) | −0.0045 | −0.0761 |
| ML / 2319 | Between-mover, pre-midpoint; remove f0 from node 1 | 0.8960 → 0.8756 | −0.0205 (−2.28%) | −0.0049 | −0.0756 |
| ML / 2319 | Scheduled re-layout, pre-midpoint; remove f0 from node 0 | 0.8960 → 0.8809 | −0.0151 (−1.69%) | −0.0045 | −0.0758 |
| ML / 2319 | Scheduled re-layout, pre-midpoint; remove f0 from node 1 | 0.8960 → 0.8756 | −0.0205 (−2.28%) | −0.0049 | −0.0752 |
| Video / 2326 | Between-mover, post-midpoint; remove f0 from node 0 | 55.2148 → 53.2196 | −1.9952 (−3.61%) | −0.7807 | −0.0435 |
| Video / 2326 | Between-mover, post-midpoint; remove f0 from node 1 | 55.2148 → 52.6087 | −2.6060 (−4.72%) | −0.8078 | −0.1670 |
| Video / 2326 | Scheduled re-layout, post-midpoint; remove f0 from node 0 | 55.2148 → 55.9940 | +0.7792 (+1.41%) | −0.2293 | −0.3402 |
| Video / 2326 | Scheduled re-layout, post-midpoint; remove f0 from node 1 | 55.2148 → 55.7953 | +0.5805 (+1.05%) | −0.2409 | −0.4853 |
| ExCamera / 2329 | Scheduled re-layout, pre-midpoint; remove f0 from node 0 | 111.2363 → 112.8041 | +1.5679 (+1.41%) | −0.0260 | +0.3774 |

The Video post-midpoint scheduled-re-layout branches lowered mean makespan and cross-host traffic while worsening P99. This confirms that the tail objective cannot be inferred from mean or traffic alone. The ExCamera harm also lowered mean slightly; its largest affected request lost 24.49 seconds. The ML gains were consistent within one seed and coincided with lower cross-host traffic, but they are not independent replications across traces.

## Action coverage and interpretation

Although the registered interface allowed add, remove, move and retain, the two-alternative cap combined with the frozen action ordering produced **96 remove alternatives and no replayed add, move or retain alternative**. The candidate audit found no capacity-feasible add or same-function move in the sampled states: the proposed layouts failed the per-node weighted-capacity check. It did find 19 feasible retain variants across Video, MapReduce and ExCamera, but these ranked after the remove candidates and were not selected for replay.

Therefore this is evidence about removing one f0 replica at a few states, not a complete test of the shared add/remove/move/retain interface. It shows isolated P99 headroom in one ML trace and one Video trace, with a Video timing reversal and an ExCamera harm. It does not show a reliable, cross-workflow learnable signal yet.

**Decision: stop transformer training on this evidence.** If the broad action idea is revisited, register a new development screen with action-class-stratified sampling, including feasible retain/donor-exchange alternatives, and reserve fresh traces before changing the candidate-selection rule. Keep the current 12 traces descriptive and consumed.

## Reproducible outputs

- Registration: [[f7-replica-action-opportunity]]
- Pairwise branch table: [paired-alternatives.csv](../../output/data-analysis/f7-replica-action-results/paired-alternatives.csv)
- Candidate feasibility audit: [candidate-audit.csv](../../output/data-analysis/f7-replica-action-results/candidate-audit.csv)
- Machine-readable summary: [summary.json](../../output/data-analysis/f7-replica-action-results/summary.json)
- Analysis script: [summarize_f7_replica_actions.py](../../output/data-analysis/summarize_f7_replica_actions.py)
- Raw captures and branch records remain in the local, ignored `results/host-network/f7-replica-actions-v1/` directory. The frozen reservation was training-only; formal evaluation stayed closed.

## Evidence base

This page reports the registered 12-trace development study in [[f7-replica-action-opportunity]]. The result files are checked against the frozen manifest; the CSV rows preserve each matched state/action comparison separately.

## What stays open

Whether a candidate generator with explicit action-class coverage can expose repeatable P99 improvements across multiple workflows remains untested. No Graph–Set model was trained, and no confirmatory claim is supported by this development screen.
