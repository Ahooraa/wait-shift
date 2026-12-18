---
title: "Single cooldown-reset replay on consumed traces"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: draft
author: llm
---

# Single cooldown-reset replay on consumed traces

## Evidence base

The outcome-informed choice of cases comes from [[f7-cooldown-reset-fresh-results]]. This descriptive investigation estimates how much a single reset contributes to a previously observed gain; it cannot validate a rule or support independent generalization.

## Frozen design

On consumed MapReduce seeds 2300 and 2303, compare the existing gated conversion rule with a version that resets only at the identified scheduled decision: seed 2300, 732 s, node 5; seed 2303, 792 s, node 2. All other cooldowns remain unchanged. Preserve F7 sizing, routing, request moves and re-layout and the existing conversion gate. No forced conversion or retention is applied. Use matched arrivals, initial layouts and keyed service draws. Capture the event prefix, counts, queues and active cooldowns at the target decision and require exact control/branch equality before the single reset; require one reset, complete workflow IDs and simulator invariants. Require the no-reset replay to reproduce the archived existing-rule event hash and per-workflow outcomes. Record full workflow P99/mean/P50 and individual gains/losses, donor-stage queue waits, moves and cross-host MB. Report if the target is missing or conditions fail; do not replace cases. These outcome-selected cases and any threshold or interpretation from them are exploratory; reserved evaluation traces remain closed.

## What stays open

Individual reset effects may depend on the earlier choices and the development trace. A test of a learned signal or general-purpose policy needs separately reserved traces and its own registration.
