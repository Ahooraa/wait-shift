---
title: "Bounded Graph–Set DRL router development study"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: draft
author: llm
methodology: quantitative
tags: [router, reinforcement-learning, graph-transformer, set-transformer]
---

# Bounded Graph–Set DRL router development study

## Question and scope

Can a Graph–Set actor-critic initialized to reproduce projected completion-time routing learn a router that improves full-run MapReduce P99 on separate development traces, without substantially increasing F7 request moves?

This is a bounded development study, not formal evaluation. The new policy replaces only destination selection at the existing root and single-parent late-binding decisions. F7 keeps replica sizing, placement and scheduled re-layout, lifecycle, queue discipline, and request mover. The learned policy must select a feasible destination at every applicable decision; it has no F7 routing fallback.

### Parity gate result (2026-12-07)

The metadata-only reservation selected MapReduce training seeds 4000–4002 and separate development-check seeds 4003–4005 after scanning 1,634 archived result rows and 43 reservation manifests. The reserved windows are from Azure rows 116, 144, 36, 52, 107 and 153, respectively; seeds 7–10 remain excluded. No development outcomes were opened.

The zero-output Graph–Set scorer passed a full-run parity comparison against deterministic completion-time routing on the previously used seed 1307 for both ML and MapReduce. It matched every route decision, arrival and initial-layout hash, completion count, move count, reported metric and event hash. ML: 281,946 decisions and 92,768/92,768 completions. MapReduce: 313,857 decisions and 34,409/34,409 completions. Mean scorer inference was 0.745 ms (P95 1.090 ms) for ML and 0.733 ms (P95 1.070 ms) for MapReduce. These seed-1307 runs are an implementation gate, not fresh performance results. Training is authorized by the registration only after this gate passes; the separate development-check seeds remain unopened.

## Registration and splits

Use the existing Azure 2019, CAP-W2 rounded, HOST-1, 10-logical-node MapReduce setup at nominal rho 0.5 uncapped. Reserve six previously unused trace seeds from metadata only: three training seeds and three separate development-check seeds. The development-check outcomes remain closed until the policy, checkpoint, and inference rule are frozen. Seeds 7–10 and all previously reserved/used windows are excluded. Do not select or replace seeds based on outcomes.

Before training, run a parity gate on the already-used MapReduce and ML seed 1307. Compare the deterministic completion-time router with the Graph–Set actor whose correction and value heads are zero initialized. Require every root and late-binding destination, event hash, arrival/layout hashes, makespan metrics, move count, and completion count to match exactly. This is an implementation gate, not a fresh performance observation. If it fails, stop before training.

## Frozen policy and training method

The actor uses the workflow dependency graph in a graph-attention encoder and the feasible destination set in set attention. For each candidate, the actor predicts one bounded correction in seconds to the existing projected finish score. Both the correction and critic heads initialize to zero. Greedy inference minimizes projected finish plus correction, then uses the existing transfer-time and node-index tie break. Thus the zero-head greedy policy is exactly the completion-time policy.

The critic estimates episode return. Training uses stochastic masked actions at a fixed 0.25-second softmax temperature and a fixed 0.25-second correction bound. Collect three full simulator rollouts per training seed (nine episodes total), with distinct, recorded policy RNG seeds and identical arrivals, initial layout, and keyed service draws within each seed. The episode reward is relative P99 improvement over that seed's deterministic completion-time baseline: `(P99_completion_time - P99_policy) / P99_completion_time`. Use group-normalized Monte Carlo PPO advantages within the three rollouts of each training seed; PPO clip 0.2, Adam learning rate 1e-4, entropy coefficient 0.01, eight update epochs per seed, and no validation-based model selection or early stopping. Uniformly reservoir-sample at most 4,096 decision states per episode for updates, preserving each sampled action's behavior log probability. Freeze the final checkpoint after the third training seed.

The stochastic policy is only for training exploration. The frozen development-check policy is greedy and deterministic. Record decision counts, inference time, infeasible actions, moves, relocations, completion share, and absolute mean/P50/P99 makespan.

## Run plan and integrity

1. Run the two-app seed-1307 parity gate before any training.
2. On each of the three training seeds, run one deterministic completion-time baseline and three stochastic DRL rollouts. Train only from those rollouts and their same-seed baseline P99.
3. Hash and freeze the checkpoint, training reservation, features, architecture, thresholds, simulator/controller code, and runner before opening development-check outcomes.
4. On each of the three separate MapReduce development-check seeds, compare F7, deterministic completion-time, and frozen DRL under matched arrivals, initial layouts, service draws, CAP-W2, HOST-1, and F7 non-router mechanisms. This is nine full runs. Per-run wall limit is 30 minutes. Incomplete runs remain missing; do not substitute seeds.

All runs must complete every arrived workflow and pass simulator invariants. F7 and completion-time controls must have identical arrivals and initial layouts to DRL within a seed. The completion-time and zero-head parity checks must match their decision/event hashes. Any integrity failure blocks interpretation and is reported as a measurement failure.

## Decision gate

Advance to a larger training campaign only if all three conditions hold on the untouched development-check split:

1. The geometric mean of the three paired `P99_DRL / P99_completion-time` ratios is at most 0.97, and DRL has lower P99 on at least two of three seeds.
2. The geometric mean of `P99_DRL / P99_F7` is at most 1.05.
3. Total DRL moves across the three seeds are at most 1.10 times completion-time moves, and no single seed exceeds 1.25 times its completion-time move count. If the completion-time count is zero, DRL must also have zero moves on that seed.

Otherwise stop the larger campaign and report the failed gate. Also report per-seed absolute mean, P50, P99, completed workflows, move counts, relocated MB, and decision overhead; do not infer generalization beyond MapReduce or these development traces.

## Evidence base

The existing completion-time router study found the Graph–Set outcome ranker substantially worse than F7 on its consumed four-seed ML/MapReduce comparison, while deterministic completion-time routing stayed close to F7. A previous zero-output Graph–Set run on MapReduce seed 1307 matched all 313,857 choices and the event hash exactly. The new parity gate reproduces this property for a zero-initialized actor, and the fresh bounded study asks whether a policy-gradient objective can improve over that initialization without destabilizing the mover.

## What stays open

This pilot does not establish a general DRL advantage, does not tune architecture or reward, and does not open held-out seeds 7–10. If the development gate passes, a new preregistration is required before a larger workload/load campaign.
