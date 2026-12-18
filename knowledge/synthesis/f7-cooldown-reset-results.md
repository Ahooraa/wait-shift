---
title: "Cooldown reset after re-layout: development results"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: review
author: llm
---

# Cooldown reset after re-layout: development results

## Evidence base

The registered protocol is in [[f7-relayout-retention-replay]]. Six reset runs completed against the six saved existing-rule controls on consumed MapReduce development seeds 2207, 2209 and 2211. The input and source freeze and machine-readable report are in `results/host-network/f7-cooldown-reset-v1/`. Scenario hashes, keyed service-draw hashes and complete request cohorts match within each comparison; all workflows completed. Four of the six old/new pairs reached the same event time and node but differed in captured state before the retention decision, while the two 2211 comparisons matched. Thus old/new comparisons measure the whole-run rule, not a single matched intervention. Results are descriptive because the traces informed the rule.

## Results

| Seed | Branch | Existing P99 s | Reset P99 s | Existing mean s | Reset mean s | Existing moves | Reset moves | Existing cross-host MB/workflow | Reset cross-host MB/workflow |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2207 | release | 2.0198 | 1.9959 | 1.1270 | 1.124 | 620 | 551 | 0.02081 | 0.02104 |
| 2207 | retain | 2.0071 | 2.0116 | 1.1277 | 1.125 | 557 | 555 | 0.02097 | 0.02101 |
| 2209 | release | 2.2891 | 1.4745 | 1.0751 | 1.028 | 509 | 310 | 0.01517 | 0.01522 |
| 2209 | retain | 1.8611 | 1.4757 | 1.0509 | 1.028 | 505 | 310 | 0.01518 | 0.01522 |
| 2211 | release | 1.4050 | 1.3459 | 1.0066 | 0.998 | 246 | 200 | 0.00731 | 0.00729 |
| 2211 | retain | 1.4058 | 1.3459 | 1.0061 | 0.998 | 245 | 200 | 0.00749 | 0.00729 |

The reported `intervention_same` value in the machine-readable report is false in four cells and true in two; the 2207 and 2209 comparisons had the same intervention time, node and donor despite differing prefix or queue state. On seed 2209 retain, the rule reset the node-6 cooldown at 852 s and the conversion rule added shuffle capacity there at 859.008 s. For the 2,774 workflows arriving 120–180 s after the original intervention, P99 fell from 2.0227 s to 1.3241 s. The rule reset the cooldown 13 times in that run, so this full-run improvement cannot be attributed solely to the node-6 reset.

For context, saved F7 without the experimental conversion policy had P99 2.0263, 2.3841 and 2.1588 s on seeds 2207, 2209 and 2211. Its trace, arrivals, initial-layout and keyed service-draw hashes and completion counts match the reset release runs. These are development comparisons, not held-out confirmation.

The 2209 retain comparison helped 3,899 workflows, harmed 1,906 and tied 24,993, with the largest individual loss 0.384 s. Full-run shuffle queue-to-start P99 fell from 0.7036 s to 0.3790 s; reduce P99 rose from 0.1730 s to 0.1770 s. The 2207 release comparison's reduce P99 rose from 0.2536 s to 0.4723 s and its split P99 from 0.4662 s to 0.5493 s, so donor effects remain material. Task queue-to-start times include any pre-start moves.

## What stays open

The rule uses a count decrease as a proxy for removal of a converted replica; exact container identity was not established. The repeated changes, prior selection on these traces, and one small P99 regression preclude a general claim. A frozen fresh-trace study is needed before adopting the rule. Further isolate the node-6 reset if an attribution to that single decision is required.
