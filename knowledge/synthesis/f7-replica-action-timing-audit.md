---
title: "What the four sampled decision times missed"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: review
author: llm
---

# What the four sampled decision times missed

## Evidence base

This retrospective audit uses the 12 consumed F7 captures and 96 paired alternative branches in [[f7-replica-action-results]]. It describes observable choices and workflow outcomes. The original advancement threshold still applies. [Reproduce the counts from the saved captures](../../output/data-analysis/inspect_f7_replica_opportunity.py).

All 12 traces sampled decisions at exactly 60, 72, 512 and 552 simulated seconds. Their four following 60-second windows cover 172 unique seconds of the 900-second arrival window. Define the baseline tail separately for each trace as measured requests with makespan at or above its F7 P99. Count each arrival in the union of those windows once. An earlier intervention can still affect later arrivals, so this is timing coverage, not an upper bound on achievable benefit.

| Workflow | F7 tail arrivals in those windows / all F7 tail arrivals | Sampled states admitting a local donor exchange / 12 | Traces admitting one / 3 |
|---|---:|---:|---:|
| ML | 685/2,542 | 2 | 2 |
| MapReduce | 0/949 | 7 | 3 |
| Video | 19/48 | 2 | 1 |
| ExCamera | 0/12 | 1 | 1 |

The exchange screen uses decision-time data only. It requires a local recipient queue without an idle recipient replica, an idle donor of another function with no outstanding swap, zero queued or recorded incoming donor tasks at that node, positive donor count in the target layout, continued cluster-wide donor coverage, and a resulting row within weighted capacity. The layout edited is F7's proposal at scheduled decisions and the current layout between decisions. Counts describe snapshot feasibility. Future demand, execution, cold starts, and impact on donor workflows remain untested. All 96 actual interventions removed function 0. No intervention performed this queue-directed exchange. The separate registered feasibility audit found 19 retain candidates in only four sampled states, including 16 at the 72-second Video decision on seed 2326.

## Where the paired workflow outcomes differ

- **Video 2326.** The function numbering in the scenario profile is analyse, decode, summarize. At 512 s there were 43 queued decode tasks and zero queued tasks of the other two functions. At 552 s there were 61 queued decode tasks. An idle analyse-to-decode exchange passed the screen on nodes 4 and 8 at 512 s and on node 8 at 552 s. The actual replays removed analyse at node 0 or 1. Removing it at node 1 at 512 s lowered full-run P99 from 55.215 to 52.609 s. The same removal relative to the scheduled proposal at 552 s raised it to 55.795 s. All 16 original tail workflows arrived between 583.4 and 611.1 s. In the later branch their average latency still fell by 0.055 s, but six other workflows entered the tail and their latency increased by 3.27 s on average. The observations identify the stage and an untested alternative. The two decision states had different queues and proposals, so the comparison does not isolate timing.
- **MapReduce.** Baseline tail arrivals occurred at 149–367 s, 297–302 s and 426–480 s on seeds 2321, 2322 and 2323 respectively (rounded). At 60 s seed 2322 had 1,106 queued tasks, including 738 reduce and 322 map tasks. The replays removed map replicas. The presence of an early large queue was insufficient to identify the workflows setting run-wide P99. Earlier paired retention evidence is stronger for mechanism: on seed 2209, keeping shuffle capacity on node 2 lowered full-run P99 from 2.2891 to 1.8611 s, with measurable donor and later queue costs. On seed 2211 retention changed P99 from 1.4050 to 1.4058 s. See [[f7-relayout-retention-replay]] and [[f7-cooldown-reset-gain-diagnosis]].
- **ML and ExCamera.** ML's four material wins still correspond to a single trace; for 2319 the first tail arrival was at 184.1 s, well after both early interventions. ExCamera had only four F7 tail workflows per trace. On seed 2329 the harmful node-0 removal at 72 s improved the original four tail workflows by 12.77 s on average, but three new workflows entered the tail, worsening by 9.97 s on average. The cohort-wide P99 rose 1.57 s. A scorer rewarded only for helping F7's original slow requests could select a harmful action.

## What stays open

A prospective test should count decisions across the full run, at the existing F7 ticks. Sample local pressure using only queued, incoming and visibly unfinished upstream work; include ordinary-pressure control states. At identical states compare F7, donor removal alone, and a same-node donor-to-recipient exchange. Reserve distinct action slots and keep both positive and negative outcomes. Keep donor pressure visible, report full-cohort P99 and cross-host MB per completion, and count opportunity frequency per workflow and seed. The tail windows above are outcomes and cannot be used to select decision times. An observable alternative existed in all four workflows; repeatable full-workflow gains across workflows and predictability on fresh traces remain open.
