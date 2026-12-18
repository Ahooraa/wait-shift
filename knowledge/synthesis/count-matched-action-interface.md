---
title: "Feasible count-matched placement actions"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: draft
author: llm
---

# Feasible count-matched placement actions

## Registration

Audit an action interface on the existing F7 ML placements from seeds 447–448, capped and uncapped load 0.5. At each saved re-layout, enumerate a no-change action, feasible single-replica moves, and feasible exchanges of one replica of different functions between nodes. Start from the saved F7 layout, preserve every function's count, and respect weighted node capacity. Order actions deterministically and deduplicate resulting layouts. The no-change action is a neutral action on the supplied layout; if that layout is F7's proposal this is a controlled comparison, not an independent RL controller.

Report the number of feasible distinct actions per state, action availability per trace, and count and capacity violations. Check that the input layout is feasible and invalid actions are rejected. This saved-state audit measures feasibility and action coverage only; it does not measure latency, learnability, RL performance or causal improvement. Saved F7 layouts/counts are hindsight references, not online observations for a standalone policy. Do not open fresh outcomes or train a model.

## Results

All 64 saved re-layout states admitted alternatives. Each of the 16 states in seed 447 had 64 distinct actions including keep; each of the 16 states in seed 448 had 55, in both capped and uncapped conditions. These repeated decisions and conditions are not independent traces. Every enumerated action preserved counts and passed the weighted capacity check. A small independent example checked an exchange in a full cluster, rejection of an over-capacity move and invalid actions, and that inputs are unchanged.

Decision: **advance to a preregistered matched outcome study**, not model training. The audit establishes action coverage; it does not demonstrate a P99 improvement or that a useful choice is learnable. Saved rows: `output/data-analysis/count-matched-actions.csv`.

## Evidence base

The saved count-matched ML comparisons are documented in [[hsp-count-matched-ml-placement]].

## What stays open

Whether these actions expose useful improvements on matched future development traces, and whether a policy can select them using only decision-time information.
