---
title: "Fixed-budget placement headroom results"
type: synthesis
created: 2026-12-18
updated: 2026-12-18
status: review
author: llm
---

## Finding

The fixed one-exchange budget resolved the previous candidate-availability failure. Each of 24 new states produced three feasible, count-preserving candidate layouts. Yet none of the tested candidates reduced full-run P99 by the registered 2% materiality threshold. The placement headroom gate failed for MapReduce, ML, Video and ExCamera. The study does not authorize Graph–Set training.

## Controller version names

The routing wrapper is `F7-CAJ-Router-Diagnostic-v1`. The fixed-exchange experiment is `F7-FX1-Placement-Diagnostic-v1`. Both are testbed-only variants built around `F7-Frozen7`. Neither is integrated into the default F7 controller or registered as a normal controller arm. Keep these labels on any plots or tables derived from the experiments.

## Saved-state diagnosis from the first study

The earlier candidate cap was `sum(abs(F7 target - current layout))`. In 19/24 states this was zero because F7 proposed no placement change, so the generator rejected every exchange. Of the five states with a nonzero cap, three had candidates and two ExCamera states had none that fit node capacity. Function replica counts were preserved across the cluster.

## Registered comparison

The new study used seeds 41101–41106, with three low-load and three high-load traces per workload. It replayed the corrected F7 target and three deterministic one-for-one exchange layouts at the fourth scheduled re-layout. Each exchange preserved each function's replica count and cluster coverage, and passed node-capacity constraints. The alternatives minimized host transfer cost, node-to-node communication volume, or maximum normalized node capacity utilization. A frozen rank-sum scorer selected among keep and the candidates.

All 96 complete branches passed checks for arrival stream, initial layout, keyed task draws, request cohort, corrected-router prefix, target layout and candidate hashes. Every branch completed all requests. The feasible one-exchange neighborhood ranged from 246–356 layouts for MapReduce, 45–63 for ML, 36–45 for Video, and 56–116 for ExCamera. The study replayed three representative layouts from each neighborhood, so these results do not bound every one-exchange outcome.

## P99 results

Negative values mean lower P99 than the corrected F7 target. The “best of bank” is hindsight over the keep action and three replayed candidates. It is not an online policy.

| Workload | Best-of-bank geometric P99 change | Largest single-trace gain | Simple rank-sum geometric P99 change | Largest simple-scorer regression | Material opportunities |
|---|---:|---:|---:|---:|---:|
| MapReduce | −0.13% | 0.39% | −0.02% | +0.43% | 0/6 |
| ML | −0.35% | 1.21% | −0.18% | +0.06% | 0/6 |
| Video | −0.39% | 1.58% | +0.42% | +1.74% | 0/6 |
| ExCamera | −0.41% | 1.23% | −0.01% | +0.57% | 0/6 |

No workload met the registered recurrence rule of at least two material gains in each load stratum and at least 2% geometric-mean improvement. Since no material opportunity occurred, the simple scorer's opportunity-capture rate is undefined. Its selected decisions had no regression above 1.74% in this set. This leaves no measured gain for Graph–Set to recover over the fixed scorer.

The simple scorer's mean per-seed cross-host MB change was −1.49% for MapReduce, −2.91% for ML, +2.38% for Video and +0.45% for ExCamera. These traffic changes did not accompany material P99 gains. Average move-count changes versus keep were +106 for MapReduce, +15 for ML, −3 for Video and +9 for ExCamera.

## Execution note

The first candidate-run attempt stopped at the decision callback because the submitted arm names did not match the runner's accepted names. It produced no candidate P99 files. The 24 completed keep baselines were retained. A repair manifest records the one-line arm-name correction, the original frozen-code hash, the repaired hash and the fact that candidate outcomes had not been saved before the repair. Candidate generation, features, scorer and gates stayed fixed. The successful 96-branch batch then passed the full pairing checks.

## Decision

Stop this placement path before Graph–Set training. The corrected budget gives broad state coverage, but three selected one-exchange layouts per state did not reveal recurring material P99 headroom. The untested one-exchange layouts and multi-exchange layouts remain outside this result. A future study would need a separate registration and stronger candidate coverage before it could support a learned selector.

Results and branch-level records are in `results/host-network/capacity-aware-placement-budget-v1/report.json` and the adjacent per-branch JSON files. The freeze and runner-repair manifests preserve the design and implementation history.

## Evidence base

[[capacity-aware-routing-validation]] records why the earlier exchange cap left 19/24 states with no alternatives and reports the corrected-router validation. [[capacity-aware-placement-budget-study]] contains the preregistered fixed-budget design and gates.

## What stays open

The study does not test whether a larger candidate set contains stronger P99 improvements. It also does not evaluate multiple exchanges or multi-workflow sharing. Independent Azure or production evidence is still needed for claims about real demand.
