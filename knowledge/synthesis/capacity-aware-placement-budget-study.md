---
title: "Fixed-budget placement headroom study"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

## Purpose

The first capacity-aware study found feasible placement alternatives in only 3/24 states. A saved-state audit showed that 19 states had a zero exchange cap because F7 proposed no layout change. This study tests placement headroom with a fixed one-exchange budget that does not depend on F7's proposed change size. It uses no outcomes from the new traces to generate or rank candidates.

## Frozen design

Use six new independently seeded synthetic demand realizations, seeds 41101–41106, on MapReduce, ML, Video and ExCamera. Each workload has three low offered-load traces and three high offered-load traces. Keep the prior HOST-1 environment, 10 nodes, memory-weighted capacity, 960-second duration, 60-second warm-up, Poisson arrivals, burst-rate pattern, F7 sizing, corrected capacity-aware router, mover, late binding and scheduled re-layout. Keep each workload's arrival and service streams independent by seed. These are synthetic development traces, not Azure traces.

At the fourth scheduled re-layout, use F7's proposed layout as the base. Generate feasible alternatives through exactly one replica exchange between two nodes. An exchange removes one replica of function f from node a and one replica of function g from node b, then places f on b and g on a. The total replica count of every function remains fixed. Require node capacity and existing function coverage. This one-exchange budget is fixed even when F7 proposes no changes. Let F7's mover apply the resulting placement normally.

Enumerate the feasible one-exchange neighborhood. Replay up to three deterministic candidates selected without outcomes. Candidate one minimizes HOST-1 edge-transfer cost. Candidate two minimizes node-to-node communication volume. Candidate three minimizes maximum normalized node-capacity utilization. Break ties by the flattened placement matrix in lexicographic order and omit duplicate layouts. Compare every candidate against the corrected F7 target, which is an explicit keep action.

Run four arms per scenario, for 96 total replays. The arms are corrected F7 placement, plus up to three candidate layouts in fixed order by the objective that first selected each layout. Deduplicate identical layouts and omit missing slots without replacement. Historical replay times project about 4.6 CPU-hours for this run. Use identical arrivals, initial placement, keyed service draws and request cohort within each scenario. Require matching corrected-router decision prefix and target before the exchange, matching candidate hashes across branches, complete request cohorts and simulator invariants. Record full-run arrival-to-completion P99, paired completion count, cross-host MB per completed workflow, moves, candidate-neighborhood size, selected layout, and all decision-time candidate features. Store no per-request payload beyond hashes and aggregate metrics.

The simple scorer is frozen as a rank-sum across three observable features for the keep action and the candidate layouts. The features are HOST-1 edge-transfer cost, node-to-node communication volume and maximum normalized node-capacity utilization. Lower rank-sum is preferred, with keep winning ties. Its selected layout is evaluated on the same replays as the hindsight best candidate.

## Decision rules

A workload has recurring placement headroom only if the best tested candidate improves P99 by at least 2% in at least two of three low-load traces and two of three high-load traces, and the geometric mean across all six traces improves by at least 2%. Report the maximum individual regression separately. The best candidate is a finite-bank hindsight diagnostic and does not establish an online policy.

The simple scorer captures the measured opportunity if it selects a candidate with at least 2% P99 improvement in at least 75% of the workload's material-opportunity states and has no selected decision that regresses P99 by more than 5%. A Graph–Set study may be registered only for a workload that meets the recurring-headroom gate and where the frozen simple scorer fails to capture that opportunity. No Graph–Set training occurs in this study.

Report each workload separately. Do not combine workload results into a generalization claim. Missing feasible candidates count as no available tested alternative and are reported without replacement. Any failure of matched inputs, placement feasibility, complete cohorts or simulation invariants invalidates that scenario and requires diagnosis before outcome interpretation.

## Evidence boundary

This study tests one-exchange layouts in a finite candidate family on synthetic burst traces. It cannot establish that no larger or multi-exchange placement improvement exists. It does not test multi-workflow sharing or claim Azure generality. All thresholds and the candidate generator are frozen before new outcomes are opened.

## What stays open

Whether the one-exchange neighborhood contains repeatable P99 improvements, and whether the fixed simple scorer can select them, remains untested until the registered runs complete.
