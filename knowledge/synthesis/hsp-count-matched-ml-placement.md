---
title: "Count-matched ML placement comparison"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: draft
author: llm
---

# Count-matched ML placement comparison

## Registration

### Question

Do the saved HOST-1 Graph–Set ML outcomes on seeds 447 and 448 show a placement effect when F7 and Graph–Set receive the same realized per-function replica counts at each scheduled re-layout?

### Design and frozen inputs

- The initial scope named nine saved ML settings for seeds 447 and 448 (18 paired cells). The focused question is the reported seed-447/448 contrast at capped and uncapped load 0.5, so the four pairs in those two settings were run first.
- Use each cell's saved F7 result as the source of its 16 scheduled re-layout times and realized per-function replica-count vector. This is an offline, future-informed count-control schedule; it isolates node placement and is not an online sizing comparison.
- Reconstruct the same initial layout, arrival sequence, task-duration draws, HOST-1 network and F7 controller settings. First rerun F7 and require its arrival hash, initial-layout hash, event hash, completion counts and reported metrics to match the saved F7 record (floating metrics within 1e-9 relative tolerance).
- Run the frozen Graph–Set candidate with the saved F7 count vector imposed at each matching re-layout time. Only its node allocation may differ. Keep F7 routing, request mover, lifecycle, re-layout cadence and other control behavior unchanged.
- Require all 16 timestamps and per-function counts to match exactly, all layouts to fit capacity, and both arms to complete the same request IDs. Record any allocator fallback; a fallback does not invalidate count matching, but must be disclosed and prevents attributing that cell's result solely to the learned scores if the fallback chose the layout.

### Outcomes and checks

- Primary: full-run arrival-to-completion P99 in absolute seconds, paired against F7.
- Diagnostics: mean and P50 makespan, completion counts, cross-host MB per completed workflow, relocation MB, request moves, count/packing fallback, and number of re-layouts whose node layout differs from F7.
- Integrity gates: exact saved-F7 parity; matching arrivals and initial layouts; exact schedule times/count vectors; per-node capacity feasibility; identical completed request IDs; no use of held-out seeds 7–10, no new training, and no tuning on these outcomes.
- Stop a cell on any integrity failure or a 45-minute run timeout. Report failed cells without replacing them.

### Scope amendment

After the four capped/uncapped 0.5-load pairs had completed, the saved run times showed that the unrelated high-load and 40-node cells would require hours and would not isolate the specific traffic contrast. The remaining scope was therefore stopped. One 0.7-load F7 control replay passed its parity gate, but its candidate branch was interrupted before producing a result and is excluded. Because the four focal pairs were already observed before narrowing the scope, these results are exploratory and the amendment is not a confirmatory preregistration.

### Decision rule

Interpret the original seed-447 traffic reduction and seed-448 counterexample as a placement signal only if the count-matched outcomes still show a paired traffic reduction without a material P99 increase and the direction repeats across both seeds in at least one matched condition. Otherwise conclude that the previous contrast was explained or confounded by changed realized counts, and do not claim a locality-scoring gain from it.

## Results

All four focal pairs reproduced the saved F7 control exactly: arrival and initial-layout hashes, event hash, completion counts and reported metrics matched. The candidate had the same arrivals and initial layout, completed the same requests, and matched all 16 F7 re-layout timestamps and per-function counts exactly. Every candidate layout was capacity-feasible and differed from F7's layout. Each pair used the allocator's feasible-layout fallback at the first re-layout; the other 15 decisions were scored by Graph–Set. Thus the results satisfy count matching but include one non-transformer placement per run.

| Setting | Seed | F7 P99 (s) | Count-matched candidate P99 (s) | Δ P99 | F7 mean (s) | Candidate mean (s) | F7 cross-host MB/completion | Candidate cross-host MB/completion | F7→candidate moves | Fallbacks / 16 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Capped ρ=0.5 | 447 | 0.777 | 0.821 | +5.7% | 0.618 | 0.628 | 0.446 | 1.331 | 13→111 | 1 |
| Capped ρ=0.5 | 448 | 0.767 | 0.913 | +18.9% | 0.615 | 0.666 | 0.090 | 3.019 | 2→637 | 1 |
| Uncapped ρ=0.5 | 447 | 0.812 | 0.863 | +6.3% | 0.625 | 0.642 | 0.682 | 2.145 | 107→366 | 1 |
| Uncapped ρ=0.5 | 448 | 0.777 | 0.973 | +25.2% | 0.618 | 0.695 | 0.289 | 3.424 | 59→1495 | 1 |

P99, mean, cross-host traffic and moves all worsened in the count-matched candidate on these four reused cells. Relative to F7, candidate cross-host MB per completion rose by 198%, 3,253%, 215% and 1,084%, respectively. Relocated MB also rose: 26.65→227.56, 4.10→1,150.12, 176.33→711.41 and 82.01→2,761.52 MB in table order.

This does not support a locality-scoring benefit. The earlier traffic reductions do not persist when the F7 count schedule is imposed; changed counts and their interaction with placement/moves were a material confound. The large regressions also show that count reconciliation alone does not make the candidate allocation effective. Since these are the same consumed traces and the scope was narrowed after the pilot, treat this as a diagnostic, not independent validation. No training was run and no held-out traces were opened.

## Evidence base

The input records are the saved ML F7 and Graph–Set sensitivity pairs under `results/host-network/transformer-sensitivity/{load,cold}` for seeds 447–448. The prior exploratory diagnosis is in [[f7-placement-locality-bounded-analysis]].

## What stays open

This is a reused-seed diagnostic with an offline count oracle. One allocator fallback per run limits attribution to the learned scores. The four results are exploratory, not confirmatory; a positive result would still need a separate, preregistered online sizing/placement evaluation before supporting a deployable controller claim.
