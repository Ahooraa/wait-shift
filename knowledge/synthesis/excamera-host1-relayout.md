---
title: "ExCamera HOST-1 scheduled re-layout scorer test"
type: synthesis
created: 2026-12-01
updated: 2026-12-01
status: review
author: llm
tags: [preregistration, ExCamera, HOST-1, placement, transformer]
---

# ExCamera HOST-1 scheduled re-layout scorer test

## Purpose and status

This is a training-only pilot of the recommendation in [[transformer-opportunity-review]]. It asks whether a small set of feasible layouts contains repeatable joint improvements, and whether a simple observable-feature scorer can select them. It does **not** train or evaluate a Graph–Set transformer. The transformer stage proceeds only if this pilot finds both repeatable joint headroom and an identifiable selection gap beyond the simple scorer.

## Frozen objective and conditions

The two co-primary outcomes are:

1. Per-request **P99 workflow makespan in seconds**, measured from request arrival through workflow completion.
2. **Cross-physical-host state MB per completed workflow**, including handoffs and state retransfers caused by the mover or rerouting. Transfers between logical nodes on one physical host are excluded from this objective and reported only as a diagnostic.

A material joint win must improve P99 by at least 1% and cross-host MB per completed workflow by at least 5% against matched F7. The pilot reports both absolute and relative changes. It does not combine them into a weighted sum. Mean and P50 makespan, same-host MB, relocation MB, controller decision time, candidate availability, and layout edit count are diagnostics.

Use ExCamera only, nominal offered load ρ=0.5, 10 logical nodes, CAP-W2 rounded memory weights, Azure 2019 F1 arrivals with the existing 300 tasks/s cap, and HOST-1. The frozen HOST-1 profile is 2,000 MB/s within one physical host and 120 MB/s per hop between physical hosts. The run has 180 s warm-up and a 900 s measurement window. HOST-1 is an emulated rate model; it does not add link contention.

Keep F7's sizing, queue-aware router, 60 s scheduled re-layout cadence, request mover, lifecycle rules, and all other settings unchanged. Select exactly one intervention point: the **first scheduled re-layout at or after the 180 s measurement boundary**. Each alternative is installed at that decision only; F7 controls every subsequent re-layout and move. This is a controlled test of the scheduled placement choice, not a claim that a complete learned controller has been validated at every interval.

## Reserved traces

Seeds were reserved using trace metadata only. The reservation scan examined 1,396 result JSON files and extracted 2,214 Azure trace-row/offset metadata references; it did not inspect performance metrics. A candidate trace was accepted only if its 18-minute segment had at least a 60-minute start-offset gap from every recorded segment on the same trace row and from every other newly accepted segment. All selected segments passed that rule.

| Split | Seed | Azure row | Offset (min) | Span (min) |
|---|---:|---:|---:|---:|
| Train | 900 | 154 | 2586 | 18 |
| Train | 901 | 193 | 6067 | 18 |
| Train | 902 | 170 | 5898 | 18 |
| Train | 903 | 161 | 8702 | 18 |
| Train | 904 | 144 | 2942 | 18 |
| Train | 905 | 153 | 3858 | 18 |
| Validation | 906 | 117 | 7881 | 18 |
| Validation | 907 | 160 | 7997 | 18 |
| Validation | 908 | 53 | 8628 | 18 |
| Validation | 909 | 110 | 2811 | 18 |

Validation outcomes remain unopened until the feature scorer and candidate-choice rule are frozen.

## Candidate bank and matching

At the registered decision, save the observable F7 state, current and proposed layouts, F7 action list, decision hash, and arrival hash. The fixed bank contains the F7 proposal plus at most three distinct alternatives selected from a deterministic feasible neighborhood:

- host-locality candidate: lowest past-rate-weighted expected cross-host edge MB;
- queue-pressure candidate: lowest projected host/function queue pressure from observed queued and running work plus past-only demand estimates;
- joint-feature candidate: lowest equal-normalized sum of those two features.

The neighborhood contains feasible single-replica moves and reciprocal function swaps. Every candidate must preserve F7's requested count for each function and pass the rounded CAP-W2 node-capacity check. No candidate can see future arrivals or sampled future task durations. Candidate generation is bounded to the existing small neighborhood; report candidate-generation time, number of feasible neighbors, and any seed with no distinct alternative. The F7 proposal remains a valid no-change choice in the bank.

For each seed and candidate, replay the full simulator from the same start, arrivals, initial layout, and keyed task-duration draws. Verify identical pre-decision state hash and candidate-independent prefix. Install only that candidate at the registered decision, then let F7's router, mover, lifecycle, and later re-layouts run normally. Require complete workflows for the primary per-completed-workflow comparison; report incomplete runs separately and do not silently drop them.

### Implementation amendment before outcome runs

The F7 candidate is required to pass an additional exact no-change gate: its instrumented full run must match an independent uninstrumented F7 replay in event hash, arrival/completion counts, mean/P50/P99, and same-host, cross-host and relocation MB. Validation outcome runs must consume the exact candidate-bank files used to freeze the validation choices. If the deterministic neighborhood contains no distinct feasible alternative, retain the F7-only bank and report zero available alternatives rather than treating it as a runner failure. These checks implement the registered parity and candidate-availability requirements; they do not change the objective, split, candidate rule, or decision threshold.

An initial implementation reused an older checker that required exactly F7's per-node add/remove counts, which was stricter than this protocol's per-function count-preserving, capacity-feasible bounded redistribution. That partial attempt was archived and excluded before any candidate comparison. The runner now validates exactly the registered constraints and retains the same edit budget.

## Feature-only scorer

Train a separate, small ridge scorer on seeds 900–905 only. Candidate features are computed at the registered decision from information available then: predicted cross-host edge MB over the next 60 s, projected maximum host/function queue wait, candidate replica-edit count, and host-level producer/consumer overlap. Predictions are two separate outcomes: relative P99 change and relative cross-host MB-per-completed-workflow change. Standardize with training data only, use ridge α=1, and freeze coefficients before touching validation outcomes.

For each validation bank, select the candidate only if its predicted P99 reduction is at least 1% **and** its predicted cross-host-MB reduction is at least 5%. Among qualifying candidates choose the greatest predicted P99 reduction; break ties by greater predicted traffic reduction, then candidate ID. If none qualifies, retain the F7 proposed layout. This is a normal candidate choice, not a fallback router.

## Analysis and decision gate

Report, by seed and split:

- whether any measured candidate is a material joint win (candidate-bank headroom);
- whether the frozen feature scorer selects a material joint win (selection result);
- the difference between the selected candidate and the best measured candidate in that bank (selection gap);
- absolute F7 and selected P99 seconds, cross-host MB per completed workflow, completed/arrived counts, and the diagnostic metrics listed above.

Advance to a Graph–Set scorer only if at least 3 of 4 validation traces contain a material joint-win candidate **and** the frozen feature scorer misses at least 2 validation traces where such a candidate exists. If fewer than 3 traces contain a joint-win candidate, stop this placement direction for the current candidate neighborhood. If the feature scorer captures nearly all available wins, keep the simple scorer and do not add transformers without a separate demonstrated benefit. These are pilot gates, not inferential claims.

Stop on an integrity mismatch or a cell exceeding 45 minutes; preserve and report partial results. Held-out seeds and formal evaluation traces remain closed. No live testbed run, wider workload study, model training, or controller adoption is included in this registration.

## Evidence base and open limits

The motivating ExCamera HOST-1 opportunity comes from an earlier three-seed search under the legacy hop-only model; that study did not isolate cross-physical-host MB. Prior HOST-1 Video experiments showed that traffic reductions can increase tail latency, which is why this protocol requires a joint-win candidate. See [[transformer-opportunity-review]] and [[learned-placement-engine]].

The pilot changes one measured re-layout per run, with later F7 decisions active. Its result estimates headroom for a placement choice under F7's closed loop; it does not establish that a learned policy choosing at every re-layout will have the same effect. The candidate neighborhood is also finite, so a failed gate means no supported opportunity in this registered bank, not a proof that no better layout exists.

## Development results (1 December 2026)

All six training traces and four validation traces completed with every request finished. The 10/10 F7 no-change controls matched independent uninstrumented F7 runs exactly, including event hashes, arrival/completion counts, mean/P50/P99, and same-host, cross-host and relocation MB. The corrected candidate validator preserved every function's requested replica count and weighted node capacity. Candidate generation took 0.05–0.20 s per captured state and found 86–170 feasible neighbors; the frozen bank retained one to three distinct alternatives per seed (13 training and 8 validation alternative branches total).

The feature-only ridge scorer was fit on 13 training candidate-versus-F7 pairs. Its coefficients and validation choices were frozen before any validation full-run outcome was opened. It chose F7 for all four validation traces because none of the alternatives met both predicted thresholds. The measured candidate bank contained **0 material joint wins in 4 validation traces** (also 0/6 training traces). Therefore the registered decision is **stop this candidate neighborhood before Graph–Set training**. This says the tested alternatives did not demonstrate the required joint headroom; it does not prove that no better ExCamera layout exists.

| Seed | Candidate | P99 (s) | Mean (s) | P50 (s) | Cross-host MB/workflow | ΔP99 vs F7 | Δcross-host vs F7 |
|---:|---|---:|---:|---:|---:|---:|---:|
| 906 | F7 | 109.591 | 78.781 | 75.874 | 5.680 | 0.00% | 0.00% |
| 906 | Host-locality | 107.637 | 78.660 | 75.755 | 5.732 | −1.78% | +0.90% |
| 906 | Queue-pressure | 108.333 | 78.579 | 75.832 | 6.026 | −1.15% | +6.08% |
| 907 | F7 | 80.414 | 73.599 | 73.659 | 5.506 | 0.00% | 0.00% |
| 907 | Host-locality | 81.272 | 73.743 | 73.750 | 4.985 | +1.07% | −9.46% |
| 907 | Queue-pressure | 81.571 | 73.661 | 73.750 | 5.557 | +1.44% | +0.93% |
| 908 | F7 | 96.522 | 76.735 | 75.548 | 7.973 | 0.00% | 0.00% |
| 908 | Host-locality | 100.167 | 77.174 | 75.598 | 8.567 | +3.78% | +7.46% |
| 908 | Queue-pressure | 98.436 | 76.861 | 75.253 | 8.335 | +1.98% | +4.54% |
| 909 | F7 | 90.772 | 75.264 | 75.010 | 5.812 | 0.00% | 0.00% |
| 909 | Host-locality | 91.911 | 75.271 | 75.001 | 5.922 | +1.25% | +1.90% |
| 909 | Queue-pressure | 90.576 | 75.164 | 74.830 | 5.814 | −0.22% | +0.05% |

The main trade-off is clear: seed 907's host-locality candidate cut cross-host traffic by 9.46% but raised P99 by 1.07%; seed 906's host-locality candidate reduced P99 by 1.78% but slightly increased cross-host traffic. The remaining candidates did not meet both thresholds. All 1,240 validation requests completed. Training runs covered 2,151 requests; no validation trace was used to fit the scorer. Per-run resource breakdowns, frozen coefficients and selections, and full hashes are in the ignored local result directory `results/host-network/excamera-host1-relayout-v1/`.

**Decision:** stop; do not train a Graph–Set model from this candidate bank. A future placement study would need a new preregistration and a generator capable of exposing different joint layouts; it must first show measured joint headroom under this same objective.
