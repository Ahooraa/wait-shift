---
title: "Where cooldown reset helps and harms"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: review
author: llm
---

# Where cooldown reset helps and harms

## Evidence base

The six-trace comparison is [[f7-cooldown-reset-fresh-results]]. The outcome-selected, single-reset replay was registered in [[f7-single-cooldown-reset-replay]] before four new runs. These are exploratory analyses of consumed traces. Their controls reproduced the saved event hash and every workflow outcome, target event-prefix and observed-state snapshots matched, and arrivals, task-duration draws and completed workflow IDs matched; both simulations checked invariants. Data and frozen inputs are under `results/host-network/f7-single-cooldown-reset-v1/`; descriptive timeline analysis is `output/data-analysis/f7-fresh-reset-inspection.json`.

## How to interpret the earlier gate

The preregistered gate required P99 improvement on at least four of six traces, and it did not pass: three improved and three tied. There were no full-run P99 regressions, and the large gains are genuine observed outcomes rather than losses. Two ties had no reset. The equal-seed mean relative gain was 5.02%. The trace-count gate alone does not describe the magnitude or the conditional opportunity; changing the gate after seeing outcomes would not make it an independent prospective success.

## Isolated reset results

| Trace and reset | Existing P99 s | One reset P99 s | Whole reset rule P99 s | Workflows helped / harmed / tied | Largest added delay s |
|---|---:|---:|---:|---:|---:|
| 2300, 732 s, node 5 | 1.6518 | 1.3591 | 1.3373 | 1,599 / 635 / 23,627 | 0.2319 |
| 2303, 792 s, node 2 | 1.4554 | 1.3453 | 1.3121 | 1,783 / 1,008 / 30,236 | 0.4817 |

In these two outcome-selected cases the single reset reduced P99 by 17.72% and 7.57%, accounting for 93.1% and 76.8% respectively of the absolute P99 difference of the whole rule on those traces. This ratio is descriptive, not an additive decomposition: nonlinear interactions can exist. The reset itself does not create capacity; it allows the existing gate to consider a new conversion. On 2300 the gate converted map to shuffle at node 5 at 732.002 s; on 2303 it converted split to shuffle at node 2 at 792.315 s. Control did not perform these conversions at these times. This supports a causal connection between each isolated reset and its full-run effect, not a proof of which later individual events caused all of the effect.

At both isolated re-layout decisions the recorded local ready-queue lengths for all four functions were zero. Shuffle counts fell from two to one while the most recent local shuffle conversion was still within its 60 s cooldown. A queue-only rule observed at re-layout would miss these two cases. At the later 2303 conversion, the policy recorded three queued join tasks and selected a split donor; its work estimate also includes unfinished assigned workflow tasks, remaining busy work and a trailing-rate term. These values are the policy's estimates, not measured future arrivals. Their ability to predict benefit has not been tested on separate states.

The cost is real: on 2303, split queue-to-start P99 rose from 0.0820 s in the control to 0.1204 s with this one reset. The largest harmed workflow gained 0.4817 s; 1,008 workflows were harmed. Shuffle queue-to-start P99 fell from 0.4219 to 0.3119 s. Cross-host MB per workflow rose from 0.007897 to 0.007948. Queue-to-start can include pre-start moves; task waits of parallel branches are not additive workflow makespan.

## Why whole-run P99 sometimes does not move

On 2300, 252 of the 259 control workflows at or above its P99 threshold arrived within 60 s of a reset followed by a conversion before the old cooldown expired. On 2303, the count was 316 of 331. These are overlapping, descriptive time-window counts, not causal attributions. On 2302, the relevant early conversion followed a reset at 912 s, and none of its 328 control P99-tail workflows arrived in that reset's following 60 s; other workflows still gained or lost time. On 2301 and 2304 no reset occurred. The tail's timing and the presence of a feasible donor affect whether a local queue improvement can influence whole-run P99.

## What stays open

The evidence supports a targeted opportunity: a re-layout has just reduced recently converted shuffle capacity, its cooldown remains active, and upstream workflows or recent traffic may make demand recur soon. A candidate signal is recent per-function demand and unfinished upstream work together with the recipient's replica count and the donor's projected capacity and work. Current ready-queue length alone is insufficient in the two isolated wins. It remains untested whether those observable features rank beneficial resets ahead of harmful ones on new states. A simple scorer and a no-reset action should be compared before training a graph/set model; use fresh development traces and follow whole workflows and donor tasks. The frozen reset uses local count reductions as a proxy and does not prove which physical replica was removed.
