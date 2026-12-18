---
title: "Fresh development comparison of re-layout cooldown reset"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: draft
author: llm
---

# Fresh development comparison of re-layout cooldown reset

## Evidence base

The earlier, trace-informed comparison is [[f7-cooldown-reset-results]]. The experimental conversion gate is a separate mechanism used with F7, not a feature attributed to original F7. The fresh test assesses whether clearing an active local shuffle conversion cooldown after a scheduled re-layout decreases local shuffle count generalizes to other MapReduce development windows. A count decrease is a proxy for removal of a converted replica; exact instance identity is not established.

## Preregistered protocol

Reserve six unused MapReduce development seeds and Azure trace windows from metadata before outcome runs; exclude held-out seeds 7–10, all previously reserved validation traces, and prior same-row windows within 60 minutes. Audit historical metadata in the repository and local testbed results. Use the existing HOST-1, CAP-W2, 10-node, uncapped nominal load 0.5 setup, with 60 s warm-up, 900 s measurement window and 600 s maximum drain. The experimental conversion gate, F7 sizing, routing, mover and re-layout remain fixed. There is no forced retention intervention.

Per trace run three arms: original F7; F7 plus the existing gated conversion and cooldown; and that same gated conversion with the frozen cooldown reset. Match trace, arrivals, initial layout and keyed execution draws. Check complete matched workflow IDs, completion and simulator invariants; report failures and unfinished work, never silently exclude. Cap each run at 45 minutes. Freeze source and input hashes before launching. Analyze once after all 18 cells finish or stop; do not select traces on results.

Primary outcome is arrival-to-completion workflow P99 in absolute seconds for each trace. Report reset minus existing-rule P99 per trace, mean paired relative difference, number improved, and comparison with original F7. Report mean and P50, per-request wins, losses, ties and largest harm, donor-function queue waits and P99, moves, cross-host MB per completed workflow, cooldown resets and conversions. State that per-function queue-to-start waits include pre-start moves. No optimization or transformer training uses these results.

For a development decision, a repeatable improvement requires mean paired P99 reduction of at least 1%, improvement on at least four of six traces, and no trace worse by more than 5% relative to the existing gated rule. A failure to meet any condition means do not adopt on this evidence. The three criteria are descriptive development gates, not formal significance claims. Donor-stage harms and individual losses remain explicit even if the P99 gate passes.

## What stays open

Formal held-out evaluation and other workloads remain untouched. Host-network transfer is a modeled experiment, and these development traces do not establish deployment performance.
