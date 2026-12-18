---
title: "First re-layout frozen selector comparison"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# First re-layout frozen selector comparison

## Protocol before comparison

Use only saved first-decision candidate banks for MapReduce and ExCamera from the HOST-1 outcome-window study. Compare the original frozen Graph–Set and Ridge checkpoints in `results/host-network/outcome-window-study/models/` using the original adapters, score direction and first-minimum tie rule. Both choose from the identical bank including F7. Verify checkpoint, adapter and bank SHA-256 against the existing freeze manifest and reuse the parity and feasibility checks from [[first-relayout-opportunity-audit]]. Stop on integrity failure. No fitting, simulation, new traces or formal holdout access.

Report the 8 validation windows per workload as the main descriptive comparison and the 24 training windows separately as in-sample diagnostics. The original validation banks were used to select the Graph–Set checkpoint, so they are not independent confirmation. The first-decision slice is a subset of the four-decision study. Historical source provenance is limited.

For each choice report full-run P99 in seconds, paired change from F7, regret in seconds and percent relative to the bank best, and selection of F7. A material win or harm is a P99 reduction or increase of at least 2% relative to F7. Report wins, near-ties and harms, available opportunities, missed material opportunities, exact-best selections (allowing ties), and geometric P99 ratios to F7 and between selectors. Report lower/equal/higher selected P99 for Graph–Set versus Ridge and a descriptive paired source-row bootstrap interval for the geometric ratio. Counts are per workload and split. Source rows shared across workloads are paired.

The result can inform a decision about further training. A checkpoint advantage on the reused validation subset is exploratory and does not authorize a new training campaign by itself.

## Evidence base

[[first-relayout-opportunity-audit]] documents bank feasibility and opportunity. [[outcome-supervised-window-study]] documents the original model and its training and validation use.

## What stays open

Full closed-loop deployment and fresh-trace generalization are outside this saved-bank comparison.

## Results

The original frozen checkpoints were evaluated without fitting. All 64 banks and native reference files passed the recorded hash and saved feasibility checks. The eight validation windows per workload share source rows across workloads. Both checkpoints used the same candidates and decision-time observation.

| Workload, validation | Selector | P99 geometric reduction vs F7 | Wins / near-ties / harms | Missed ≥2% opportunities | Mean regret (s) | F7 choices |
|---|---|---:|---|---:|---:|---:|
| MapReduce | Graph–Set | 0.67% | 0 / 8 / 0 | 4/4 | 0.05468 | 4/8 |
| MapReduce | Ridge | 3.94% | 3 / 5 / 0 | 1/4 | 0.00466 | 0/8 |
| ExCamera | Graph–Set | 0.85% | 1 / 7 / 0 | 2/3 | 0.44612 | 2/8 |
| ExCamera | Ridge | −0.10% | 0 / 7 / 1 | 3/3 | 1.83065 | 3/8 |

Graph–Set/Ridge geometric P99 ratios are 1.0341 for MapReduce (descriptive paired 95% bootstrap interval 0.9995–1.0823) and 0.9905 for ExCamera (0.9769–0.9992). Graph–Set is lower/equal/higher on 3/2/3 MapReduce windows and 5/2/1 ExCamera windows. The ExCamera Ridge harm is 2.21%, and the largest Graph–Set regression is 0.016%. The largest MapReduce regression for Ridge is 0.63%.

Training-side diagnostics differ from validation. On 24 MapReduce training windows Graph–Set/Ridge geometric reductions are −1.32%/−8.36%, with 3/8 harmful choices respectively. On 24 ExCamera training windows the reductions are 1.11%/0.30%, with 0/2 harmful choices. These are in-sample results and carry no independent validation weight.

## Decision

Hold additional training. Ridge captures more of the MapReduce opportunity on this slice. Graph–Set has a small descriptive advantage on ExCamera but misses two of three material opportunities. The comparison uses reused checkpoint-selection data, and it tests one decision with F7 continuation. It does not show a reliable closed-loop gain or establish transformer generalization. A separately registered fresh comparison would be needed before expanding training.

Per-window choices and P99 values are in `output/data-analysis/first-relayout-selectors/windows.csv`. Summary metrics and intervals are in the adjacent `summary.json`.
