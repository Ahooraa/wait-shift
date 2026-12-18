---
title: "P99-only ExCamera HOST-1 re-layout study"
type: synthesis
created: 2026-12-01
updated: 2026-12-01
status: review
author: llm
tags: [preregistration, ExCamera, HOST-1, placement, P99]
---

# P99-only ExCamera HOST-1 re-layout study

## Purpose and status

This preregisters a fresh development study of whether feasible scheduled re-layout choices can reduce ExCamera workflow P99 under HOST-1, and whether a small past-only scorer can select such choices. The **sole optimization target is arrival-to-completion workflow P99 in seconds**. Cross-physical-host state MB is retained as a diagnostic only. It is not a candidate-generation objective, model feature, training label, selection criterion, or advance gate. No outcomes have been run for this registration.

The consumed validation traces 906–909 from [[excamera-host1-relayout]] remain descriptive only. Their outcomes and labels will not be used to generate candidates, tune features or thresholds, fit the new scorer, or choose its decision rule. The new trace split below is disjoint from all archived trace-row/offset metadata scanned for this reservation.

## Frozen environment and intervention

- Application: SeBS-Flow ExCamera (`680.excamera`), one workload per run.
- Network: HOST-1; 2,000 MB/s within a physical host and 120 MB/s between hosts, with the existing HOST-1 topology/profile.
- Capacity and load: 10 logical nodes, rounded CAP-W2, nominal \(\rho=0.5\), Azure 2019 F1 development arrivals, existing 300 tasks/s peak cap.
- Each run uses an 18-minute trace segment, 180 s warm-up, then a 900 s measurement window.
- F7 sizing, lifecycle, queue-aware routing, request mover, and 60 s scheduled re-layout cadence remain fixed. Install one candidate at the first scheduled re-layout at or after the measurement boundary; F7 controls subsequent re-layouts and moves.
- For every candidate, replay the same trace, arrival/service draws, initial layout, and pre-intervention state. Require matching prefix hashes and the registered F7 no-change parity check before accepting outcomes.

## Trace reservation

The metadata scan searched 1,523 JSON files containing `trace_row` across the repository results and `~/testbed-results`, extracting 2,355 trace-row/offset references across 257 distinct segments. It used trace metadata only for selection. A segment is eligible when its first accepted 18-bin Azure F1 development window has peak-to-mean in [1.5, 2.5] and its start offset is at least 60 minutes from every archived segment on the same row and every newly reserved segment on that row. Seed IDs 10000–10019 were absent from those trace-bearing result records. A fixed permutation seed (20261201) assigned the first 8 permuted records to training and the remaining 12 to validation.

| Split | Seed | Azure row | Offset (min) | Span (min) | Peak-to-mean |
|---|---:|---:|---:|---:|---:|
| Train | 10006 | 183 | 2772 | 18 | 1.6589 |
| Train | 10014 | 153 | 9138 | 18 | 2.1626 |
| Train | 10019 | 62 | 2782 | 18 | 1.7102 |
| Train | 10009 | 110 | 189 | 18 | 1.5892 |
| Train | 10004 | 73 | 5848 | 18 | 1.5348 |
| Train | 10005 | 66 | 8445 | 18 | 1.9375 |
| Train | 10016 | 106 | 2166 | 18 | 1.5662 |
| Train | 10010 | 155 | 7985 | 18 | 1.9952 |
| Validation | 10013 | 62 | 1090 | 18 | 1.7283 |
| Validation | 10017 | 131 | 9039 | 18 | 2.2428 |
| Validation | 10001 | 67 | 5431 | 18 | 2.1733 |
| Validation | 10012 | 74 | 2322 | 18 | 2.2628 |
| Validation | 10015 | 144 | 6575 | 18 | 2.0645 |
| Validation | 10018 | 25 | 3769 | 18 | 1.5641 |
| Validation | 10002 | 150 | 6707 | 18 | 2.1043 |
| Validation | 10011 | 190 | 9597 | 18 | 2.2737 |
| Validation | 10007 | 150 | 11104 | 18 | 1.7713 |
| Validation | 10008 | 193 | 11371 | 18 | 1.6864 |
| Validation | 10003 | 55 | 8646 | 18 | 1.5538 |
| Validation | 10000 | 144 | 468 | 18 | 1.9335 |

The machine-readable reservation is stored in the ignored local file `results/host-network/excamera-p99-only-v1/trace-reservation.json`. These are development traces, not formal evaluation traces.

## Candidate bank and past-only scorer

At the registered decision, save the F7 proposal and enumerate a deterministic neighborhood of feasible, per-function count-preserving single-replica moves and reciprocal swaps. Check every layout against rounded CAP-W2 node capacities. The bank contains the F7 proposal and at most three distinct alternatives, selected by a past-only critical-path latency proxy over the next 60 s. The proxy uses observed queues, recent arrivals/service estimates, workflow dependencies, and HOST-1 **transfer time**; it is a candidate-shortlisting proxy, not a calibrated P99 prediction. It may not read future arrivals or future service draws. Cross-host MB is excluded from all candidate scores and features. If fewer alternatives are feasible, keep the smaller bank and record it; do not treat it as a runner failure.

Fit a small standardized ridge scorer (\(\alpha=1\)) on the 8 training seeds only. Its target is the candidate's **absolute P99 reduction in seconds** relative to the matched F7 replay. Use only decision-time features: critical-path latency proxy, maximum and per-function projected queue waits, critical-path HOST-1 transfer time, replica edit count, and the signed node-by-function replica-count delta from F7's proposal. Freeze the feature transformation, coefficients, and choice rule before creating or opening validation outcomes. Select the candidate with the greatest predicted P99 reduction; the F7 proposal is an ordinary zero-change candidate with predicted improvement fixed at zero. No cross-host byte quantity enters the model.

### Pre-outcome operationalization

Before generating any new outcome labels, the latency proxy is fixed as follows: estimate per-host/function work from the observed queues and sanitized busy/cold remainder, add the past-only function-rate forecast over 60 s, divide by the candidate's host replica count, then propagate service and HOST-1 transfer times over the ExCamera DAG. Rank alternatives by this projected critical-path completion time, then by the flattened candidate layout for deterministic ties. The proxy only determines which three alternatives enter the bank; the trained target remains full-run workflow P99 in seconds. A pre-outcome capture showed that aggregate features alone can give distinct placements identical inputs, so the scorer also receives the signed node-by-function replica-count change relative to F7's proposal, which distinguishes alternative layouts directly. The per-function queue features remain observable at decision time. Cross-host state-MB counters may be collected during simulation, but are not read by the generator or scorer and are used only for the post-outcome diagnostic table.

## Outcomes and analysis

Primary outcome: empirical P99 workflow makespan in absolute seconds, measured from request arrival through workflow completion. For each validation trace, report F7, the frozen scorer's selected candidate, and the best measured candidate in the fixed bank (the latter is an explicitly post-hoc headroom diagnostic, not a deployable policy). Report paired per-seed P99 differences, pooled P99 over completed workflows, and a paired cluster bootstrap over traces. Record arrivals, completions, and unfinished workflows beside every P99; a run with unfinished workflows is flagged as censored and cannot count as a successful P99 reduction.

Diagnostics only: cross-host state MB per completed workflow, same-host state MB, relocation MB, mean and P50 makespan, number of feasible candidates, and scorer/re-layout decision time. None can compensate for worse P99 or determine a pass.

The practical P99 margin is fixed at a 1% reduction versus matched F7; this carries forward the P99 margin specified before the prior validation was opened. Advance to a separately preregistered Graph–Set study only if both conditions hold on the untouched 12-trace validation split:

1. At least 8 of 12 traces contain a feasible bank candidate whose measured P99 is at least 1% below F7.
2. The frozen feature scorer reduces pooled validation P99 by at least 1% versus F7, with the paired 95% trace-bootstrap interval excluding zero, while still leaving a selection gap on at least 3 traces that have a qualifying bank candidate.

If the bank lacks repeatable P99 headroom, stop this placement direction for the registered neighborhood. If the feature scorer captures the available improvements without a selection gap, keep the simpler scorer; the evidence does not justify adding transformers. If the gate passes, reserve another untouched validation split before any Graph–Set training/evaluation cycle. Do not reuse the consumed 12-trace validation outcomes for fitting or tuning.

Stop and preserve partial results on prefix/parity mismatch or a cell exceeding 45 minutes. Keep held-out/formal evaluation traces closed. No live testbed run or controller adoption is included.

## Evidence base and limits

The earlier HOST-1 study motivates a P99-only follow-up because its consumed traces showed trade-offs between P99 and cross-host MB. Those results are not training evidence for this scorer and do not determine the new candidate bank or coefficients. This pilot tests one intervention per trace and a bounded candidate neighborhood; a positive result supports further development, while a negative result only rejects this registered neighborhood and rule.

## Pre-validation serialization amendment (2026-12-01)

After the training split and scorer were frozen, an audit found that the replay helper persisted summary metrics but omitted the raw request-level makespans needed for the registered pooled-P99 calculation. Before opening validation outcomes, the serializer was amended to save that already-computed vector. This is output-only: it does not change simulation state, candidate generation, event decisions, scorer coefficients, or frozen validation choices. Validation outcomes will be run once with this amendment, and the source-hash change is recorded in the local implementation amendment manifest. No validation outcomes had been created at amendment time.

## Frozen validation result (2026-12-01)

The eight registered training traces produced 24 eligible alternative-candidate labels; the ridge scorer was then frozen (SHA-256 recorded in the ignored local result directory). Its choices were locked for all 12 validation traces before any validation outcome was run. One validation pass evaluated 48 branches (F7 plus three candidates on each trace); every branch completed all arrivals: 3,732 workflows per arm, 14,928 branch-workflow executions total. All 12 F7 parity checks passed. The older validation outcomes 906–909 were not used for fitting or tuning, and formal evaluation traces remain closed.

Pooled arrival-to-completion P99 was 105.490 s for F7 and 105.219 s for the frozen scorer, a 0.26% reduction (0.271 s). The paired trace-bootstrap 95% interval for the reduction was −1.49% to +0.84%, so it includes zero. A ≥1% improvement existed somewhere in the tested bank on only 5/12 traces, below the preregistered 8/12 headroom gate. The frozen scorer achieved ≥1% per-trace P99 reductions on 4/12 and missed one trace with a qualifying alternative. The post-hoc best candidate in each bank pooled to 104.918 s; this is only an upper-bound diagnostic, not a selectable policy. Mean cross-host transfer was 6.840 MB/workflow for F7 and 6.832 for the scorer, effectively unchanged and diagnostic only.

| Seed | F7 P99 (s) | Frozen scorer P99 (s) | Reduction | Bank has ≥1% option | Completed/arrived | Unfinished | Cross-host MB/workflow F7→scorer |
|---:|---:|---:|---:|:---:|---:|---:|---:|
| 10013 | 82.210 | 81.766 | 0.54% | No | 227/227 | 0 | 6.824→7.071 |
| 10017 | 97.429 | 97.065 | 0.37% | No | 391/391 | 0 | 7.151→7.297 |
| 10001 | 84.575 | 82.690 | 2.23% | Yes | 353/353 | 0 | 6.271→5.964 |
| 10012 | 100.894 | 99.913 | 0.97% | No | 334/334 | 0 | 5.594→6.102 |
| 10015 | 100.830 | 99.601 | 1.22% | Yes | 311/311 | 0 | 6.492→6.371 |
| 10018 | 91.967 | 89.766 | 2.39% | Yes | 301/301 | 0 | 8.046→8.129 |
| 10002 | 107.775 | 105.950 | 1.69% | Yes | 288/288 | 0 | 7.158→7.351 |
| 10011 | 114.342 | 116.697 | −2.06% | No | 326/326 | 0 | 5.803→5.421 |
| 10007 | 93.159 | 93.159 | 0.00% | No | 282/282 | 0 | 9.633→9.411 |
| 10008 | 81.829 | 81.928 | −0.12% | No | 273/273 | 0 | 5.075→5.072 |
| 10003 | 84.107 | 84.390 | −0.34% | Yes | 368/368 | 0 | 6.902→6.872 |
| 10000 | 106.901 | 106.680 | 0.21% | No | 278/278 | 0 | 7.133→6.924 |

Decision: **stop this registered candidate neighborhood**. Its measured P99 headroom misses the preregistered opportunity threshold, and the scorer's pooled reduction is below 1% with an interval spanning zero. Do not tune on these consumed validation traces. The evidence does not justify training Graph–Set for this placement direction; any new direction needs a fresh registration and fresh traces.
