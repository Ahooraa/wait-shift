---
title: "Capacity-aware routing validation"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

## Evidence base

[[shuffle-routing-diagnostic]] found gains on three selected MapReduce states. The correction was applied after one decision and its generality remains untested. This registration extends the rule to each multi-parent task across four workflows. Workflows without joins retain native routing.

## Controller version status

The reference arm is `F7-Frozen7`, constructed by `controller_check.systems('frozen7')`. The capacity-aware join-routing wrapper tested here is named `F7-CAJ-Router-Diagnostic-v1`. The wrapper is installed inside the diagnostic runner and is not registered as a default controller arm. It is an experiment version, not an integrated F7 release.

## Frozen design

Use six independent synthetic development demand realizations, seeds 41001–41006, on each of MapReduce, ML, Video and ExCamera. Generate fresh Poisson arrivals from fixed 60 s rate blocks, with alternating nominal mean load 0.5 and 0.9 and a repeated 0.5, 1.5, 1.0, 0.75, 1.25 multiplier pattern normalized to mean one. These are synthetic bursts, not held-out Azure traces. Seed each stream separately from the service sampler. Use HOST-1, memory-weighted capacity, 10 nodes, 960 s duration, 60 s warmup, and native F7 sizing, mover, late binding and re-layout. Pair arrivals, initial layout, keyed task durations and complete request IDs within each scenario. Report actual load.

Compare native F7 with F7 plus capacity-aware planning for all multi-parent tasks. At admission, score each feasible destination by planned input transfer time plus nominal function time times (outstanding assigned joins + non-idle replicas + 1) divided by replica count. Track outstanding tasks until start and update their destination on moves. Preserve the native destination on ties. Use the same rule throughout. ML has no multi-parent tasks, so exact parity is expected.

Measure full-run arrival-to-completion P99, paired per-request losses, moves and cross-physical-host MB per completion. Report every seed and workload separately. A workload passes the exploratory consistency gate when at least 4/6 traces improve P99 by at least 2%, geometric mean improves by at least 2%, and no trace regresses by more than 5%. Report all failures and ties. No pooled claim of generality if any workload fails.

Measure placement headroom separately at the fourth scheduled F7 decision, nominally 192 s. With corrected routing active, compare the native F7 target to two deterministic feasible count-preserving two-node exchanges, chosen without outcomes. Match per-function counts, capacity and function coverage and cap total absolute change from current at F7's change. Record missing alternatives without substitution. Verify identical prefix, target, initial layout, arrivals and keyed draws for each corrected branch. Resume normal F7 after that decision. Report best tested alternative and improvement relative to corrected F7, including the no-change option. This is a finite-bank hindsight estimate, not a global upper bound. Advance placement work only if at least 4/6 traces in a workload have a >=2% gain and no candidate-selection claim is made from the hindsight result. No training in this study.

Freeze code and registration before outcomes. Stop on parity, coverage, capacity, or incomplete-cohort failure. No tuning on these outcomes. Report synthetic-source and single-workflow limitations. A passing headroom gate supports a separately registered Graph–Set versus Ridge study.

## Results

All 96 registered runs completed: four arms for six seeds on each of four workloads. Arrival-stream, initial-layout, keyed-duration, and request-cohort hashes matched across arms. Each branch completed every arrived request. Corrected placement alternatives also matched the corrected router's decision prefix and target. Native F7 and corrected routing are expected to diverge before the placement callback, so their prefixes were not required to match. This reporting clarification is recorded in `results/host-network/capacity-aware-validation-v1/reporting-amendment.json`; it changed no simulation, metric, or gate.

### Corrected routing versus native F7

Negative P99 change means the corrected router improved P99. “Qualified” counts traces with at least a 2% improvement. The registered consistency gate requires at least 4/6 qualified traces, at least 2% geometric-mean improvement, and no regression above 5%.

| Workload | Qualified traces | Geometric-mean P99 change | Worst regression | Gate |
|---|---:|---:|---:|---|
| MapReduce | 3/6 | −12.57% | 0% | Fail |
| ML | 0/6 | 0.00% | 0% | Fail, expected parity |
| Video | 1/6 | −0.81% | +0.09% | Fail |
| ExCamera | 0/6 | −0.84% | +0.10% | Fail |

The MapReduce gains were concentrated in all three low-load seeds, where P99 fell by 21.24–24.99%. At the three high-load seeds, reductions were only 1.05–1.53%, below the registered per-trace threshold. This is a promising workload- and load-specific signal, but it does not meet the consistency gate. Video and ExCamera show small average decreases without recurring material wins. ML has no multi-parent tasks, so the generic join-aware correction made no routing changes, as expected.

Per-seed P99 change (%) makes the load dependence visible:

| Seed | Offered load | MapReduce | ML | Video | ExCamera |
|---:|---:|---:|---:|---:|---:|
| 41001 | 0.48 | −21.53 | 0.00 | +0.09 | −1.87 |
| 41002 | 0.87 | −1.05 | 0.00 | −1.34 | −1.51 |
| 41003 | 0.48 | −24.99 | 0.00 | 0.00 | −0.09 |
| 41004 | 0.87 | −1.53 | 0.00 | −2.79 | −0.72 |
| 41005 | 0.48 | −21.24 | 0.00 | 0.00 | +0.10 |
| 41006 | 0.87 | −1.15 | 0.00 | −0.81 | −0.91 |

The paired request results are mixed even where P99 improves. In MapReduce, some individual requests became slower, with the largest paired losses ranging from about 0.35 to 2.16 seconds. This does not invalidate the P99 result, but it shows the correction redistributes latency and deserves monitoring in a later policy study.

### Placement headroom before training

At the registered 192-second re-layout, only one of six states each in MapReduce, ML, and Video produced two feasible alternatives. ExCamera produced none. Thus 21/24 states had no alternative in the frozen bank. The best tested alternative improved P99 by 0% in MapReduce and ML, 0.64% in Video, and 0% in ExCamera. No workload had a state with the registered 2% material gain, so the placement-headroom gate fails for all four workloads.

A saved-state audit identified why the bank was sparse. In 19/24 states, F7's target equaled the running layout. The generator set its exchange limit to the L1 distance from the running layout to F7's target, making the limit zero in those states. In the five remaining states the limit was positive. The generator found exchanges in three and none in two ExCamera states because no one-for-one exchange passed the node-capacity check. The count-preserving exchange itself preserves each function's cluster-wide replica count and coverage.

This is a negative result for the tested finite candidate bank, not proof that no better feasible placement exists. The change-budget and feasibility rules left little candidate coverage, which makes the estimate of remaining placement headroom weak. The existing results do not justify Graph–Set training: there is no recurring material signal in the alternatives it could learn to select. A broader candidate search would need its own registration and coverage check before any model comparison.

Mean per-seed cross-host MB per completed workflow changed by +5.30% for MapReduce, 0% for ML, −0.28% for Video, and +2.30% for ExCamera. The MapReduce and ExCamera means hide seed-level variation. The router therefore does not show a traffic benefit alongside the P99 result. Results are from six independently seeded synthetic burst traces per workload under HOST-1. They are development evidence, not validation on independent Azure or production traces, and the single-workload runs do not test multi-workflow sharing.

## What stays open

Independent Azure or production validation is needed for claims about real demand. The finite exchange bank covered few states, leaving placement headroom unresolved outside the tested candidates. A common rule can be inert on a workflow with no joins.
