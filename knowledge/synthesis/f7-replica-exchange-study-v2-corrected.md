---
title: "Corrective rerun of the F7 local replica exchange study"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# Corrective rerun of the F7 local replica exchange study

## Why this rerun is needed

The first v2 batch exposed an instrumentation defect in the captured unfinished-work signal. The simulator scheduler returns a mapping from task index to logical-node index. The snapshot code serialized the mapping keys as though they were node IDs. This caused an out-of-range index on ExCamera (which has more than ten tasks) and could misplace upstream-work counts in the other workloads. The first batch is preserved for audit but excluded from the registered outcome analysis.

## Frozen design

This rerun keeps the hypotheses, workload setup, sampling strata, three actions, outcomes, material-win threshold, and stop rule from [[f7-replica-exchange-study-v2]]. It changes only the task-to-node serialization bug and reserves a fresh set of development traces through metadata-only scanning. Seeds and trace windows from the failed batch, all other recorded studies, and held-out seeds 7–10 remain excluded. No evaluation traces are opened.

The metadata-only reservation scanned 18,146 result/manifest files and selected these traces before outcome runs:

| Workflow | Seed | Trace row | Offset (min) | Peak/mean |
|---|---:|---:|---:|---:|
| ML | 2360 | 72 | 10033 | 1.513 |
| ML | 2361 | 198 | 10968 | 1.765 |
| ML | 2362 | 116 | 5943 | 2.202 |
| MapReduce | 2363 | 38 | 10882 | 1.532 |
| MapReduce | 2364 | 182 | 10816 | 2.027 |
| MapReduce | 2365 | 197 | 8907 | 2.195 |
| Video | 2366 | 128 | 782 | 2.059 |
| Video | 2367 | 106 | 9505 | 1.654 |
| Video | 2368 | 67 | 7224 | 2.188 |
| ExCamera | 2369 | 68 | 3529 | 1.583 |
| ExCamera | 2370 | 53 | 5853 | 1.876 |
| ExCamera | 2371 | 17 | 9590 | 2.042 |

Before launch, staging verification exposed a dispatcher path error: the bundle was correct, but the staging check invoked the original v2 entry point instead of the corrected wrapper. No outcome jobs were launched from that attempt. The dispatcher now verifies and launches the corrected wrapper. The pre-fix freeze is preserved in the results folder; a replacement freeze is generated after this launch-path correction.

At each F7 decision, the corrected capture records the planned logical node for each task in task order by reading the mapping value at that task index. A regression check uses a 16-task plan whose task indices exceed the 10-node range and verifies all recorded node IDs remain within 0–9.

## Analysis rule

Use the same registered analysis as v2: compare keep-F7, remove-idle-donor, and convert-the-same-donor for matched complete workflows. Report full measured-cohort arrival-to-completion P99 in absolute seconds, completion counts, opportunity/control frequencies, and cross-host MB per completed workflow. Preserve failed attempts. Do not pool any result from the defective v2 batch with this corrective run.

## What stays open

Whether a repeated, observable recipient-versus-donor signal can improve full-workflow P99 across more than one workflow remains unanswered until this corrected batch completes.
