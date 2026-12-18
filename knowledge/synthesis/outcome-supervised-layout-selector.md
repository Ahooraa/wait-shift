---
title: "Outcome-supervised Graph–Set layout selector"
type: synthesis
created: 2026-12-12
updated: 2026-12-12
status: review
author: llm
---

# Outcome-supervised Graph–Set layout selector

## Final bounded provenance decision (12 December)

The researcher designated the bounded rowless-file query and one repeat of the frozen full-file audit as the final provenance step. No fifth audit cycle is planned. A split can advance only if the requested provenance and repeatability conditions are established; otherwise this outcome-supervised study closes under the requested row-disjoint rule. This is a closure of this study on the available evidence, not proof that all source rows are contaminated or that other transformer approaches cannot work.

**Final result and closure.** The repeat full-file scan was byte-identical to the original manifest: both SHA-256 values are `1c3bd22a3d3dcb9de178d307c9fdf082523bd29c2b7bba2dbd4bdb87d12bff0c`. The bounded query linked 354 of the 14,464 rowless outcome-marked files to matching Azure F1 development cells across 35 rows: 72 outcome-labels, 84 joint-win-classifier, 90 expanded classifier, and 108 candidate-expansion files. The collector code uses Azure development arrivals. The other 14,110 files were not resolved by this query; no counts of non-Azure outcomes or false markers were established. The query and its 354 file-to-cell links are in `output/data-analysis/outcome-supervised-layout-v3/bounded-provenance-query.json` (SHA-256 `cc4091ce9fa492c52e82494c00e93d3877470d03a7126b461d83bb38fc06c186`).

The 4,231 other-format files include 2,017 logs, 1,423 pickles, 153 `.ok` markers, 70 model checkpoints, 65 heartbeat files, 51 bytecode files, 46 text files, 41 Markdown files, 39 `.hb` files, 30 `.npz` files, 12 `.npy` arrays and 3 `.tar` archives, plus smaller groups. Pickles, arrays, logs and archives could contain outcomes or provenance and were not inspected; they remain a residual risk. The source pool cannot be certified row-disjoint under the requested rule after four audit cycles: 200 rows assessed, zero conservatively certified, 105 optimistically clear, and 14,464 outcome-marked files originally lacked row identity, of which 354 were linked in the final query. The outcome-supervised placement study **closes without execution** on this corpus under that rule. The 14,110 unresolved files are not all established Azure outcomes; no claim is made that every row is consumed. No split, parity run, opportunity replay, training or evaluation was started.

## Frozen full-file audit protocol (before execution, 12 December)

The audit scans every JSON, JSONL, JSON.GZ and JSONL.GZ file under the local `results/` and `~/testbed-results/` trees to end of file; it records file paths, sizes, content digests and read failures. Other file formats are inventoried as unscanned, not silently treated as evidence of cleanliness. The row universe is the 200 indices in the Azure F1 development pool. References of uncertain source provenance are marked unknown rather than asserted to be this pool.

A row is clean when no outcome file references it; metadata-only and explicitly retired reservations alone do not consume it. Formal held-out seeds 7–10 remain excluded, including both 16- and 18-minute source-row reconstructions. Active reservations are separately excluded for allocation even if not consumed. Outcome-bearing files are identified by their recorded metrics/outcome keys; the conservative rule treats every row referenced anywhere in the same outcome-bearing file as potentially consumed. The optimistic rule removes only exclusions independently identifiable as outcome or holdout references and leaves ambiguous source provenance visible. A rowless outcome whose source row cannot be recovered is a corpus-wide unresolved association: the conservative count must reflect that uncertainty, rather than assuming it consumed no row. Counts are conditional on the scanned corpus and explicitly exclude unreadable or unscanned artifacts from any global certainty claim.

The row manifest lists each row, references, classification and reasons, plus unresolved files and held-out reconstructions. File ordering, normalized relative paths, and JSON key ordering are fixed. No runtime timestamps enter the manifest; identical input bytes produce identical output bytes. Save script and manifest SHA-256 digests and report both. Compare the same audit's classification of the 40 retired v2 rows against the earlier 35-row metadata overlap; the earlier figure included metadata and retired reservations, so differing definitions must be separated before attributing the discrepancy to sampling or truncation. No split, parity run, opportunity replay, training or evaluation is authorized by this audit.

**Full-file result (12 December).** The first full-file scan was interrupted before emitting outcomes; the recorded speed amendment changed the marker check conservatively. The revised script SHA-256 is `5d6788050ba218d72a3ba009e13ad937214b9ae53c3222e4a0fdaf875521a684`. The complete manifest is `output/data-analysis/outcome-supervised-layout-v3/full-row-audit.json`, SHA-256 `1c3bd22a3d3dcb9de178d307c9fdf082523bd29c2b7bba2dbd4bdb87d12bff0c`. It fully read 19,868 JSON/JSONL (including gzip) files, totaling 30.7 GB decompressed, with zero read errors, and inventoried 4,231 other-format files without scanning their contents. An outcome marker occurs in 14,464 files without an explicit row; this broad marker includes generic event hashes and has not been validated as a count of actual Azure outcomes. Their source rows are unresolved. The optimistic rule yields 105/200 rows with no explicit outcome-file reference or formal-holdout association; the conservative rule certifies **0/200** because any unresolved outcome association or unscanned artifact might use any row. This is a lack of proof, not a finding that all rows are consumed. It also treats same-file row/outcome co-occurrence as a possible association, not proof the row produced the outcome. Azure provenance of many references remains unverified.

On v2's 40 rows, 7 satisfy the optimistic rule and none is certified by the conservative rule; 33 occur in an outcome-marked file and two overlap formal holdout reconstructions (categories can overlap). This is close to the prior 5/40 figure and does not establish that the 105/200 estimate is trustworthy. The earlier 35/40 count included all metadata and retired reservations; the full audit also conservatively treats any row in an outcome-marked file as associated. Both definitional differences and unverified provenance prevent a firm sampling explanation. The audit manifest has deterministic ordering and no timestamps, but a second full pass against an unchanged corpus has **not** been run, so repeat-hash equality remains unverified. No v3 split or parity check may proceed based on these counts. Resolve rowless records and source identity, or explicitly register a weaker independence criterion in a separate proposal; neither is evidence of a globally exhausted source pool.

## Split audit and execution hold (12 December)

**The v2 reservation below is invalid under the subsequently requested source-row exclusion. Do not run it.** Its 40 windows use 40 different source rows within the split, but distinct windows on the same row were allowed against historical data. A metadata audit found 35 v2 rows also recorded in prior metadata or held-out seed reconstructions. Eleven overlap the retired v1 reservation; row 131 overlaps the earlier comparison seed 11003; rows 76 and 193 are associated with held-out seed 7 under the 16- and 18-minute reconstruction. The earlier statement that v2 excluded prior *windows* must not be read as a claim that it excluded all prior *rows*. V2 is retired before any outcome run. A replacement must exclude historical rows and held-out rows as well as having no row shared among training, validation and evaluation. Historical metadata are incomplete, so any disjointness claim must also state the audit coverage.

The opportunity gate is evaluated on MapReduce only. Video, ML, and ExCamera opportunity counts are reported alongside the gate but are not training stop conditions. Evaluation reports each workload independently and does not claim generality across workloads. Because only the MapReduce gate was authorized in the present instruction, the other workload opportunity counts remain unmeasured until separately authorized.

**Correction to retired-row treatment.** A row appearing only in a withdrawn metadata-only reservation is reusable; a separate outcome, active reservation, or formal holdout on that row still excludes it. Seeds 7–10 are formal held-out seeds and their reconstructed rows are permanently excluded from development. Among the 11 rows shared by the retired v1 and v2 reservations, a preliminary metadata scan found rows 61 and 98 reusable and found independent outcome records for 63, 105, 117, 144, 151, 160, 183, 185 and 193; row 193 is also associated with held-out seed 7. These classifications are provisional pending a complete provenance audit. The preliminary script `testbed/diag/audit_layout_source_rows_v3.py` has SHA-256 `2bf215d619a412f1067303414340c1647a25ccf4ac87be62794e6fef812a7a34`; its report is `output/data-analysis/outcome-supervised-layout-v3/preliminary-row-audit.json`. It scanned 19,604 JSON/JSON.GZ files and identified 100 potentially clean rows in the top-200 universe, but only inspected the first 128 KiB per file, cannot identify rowless outcomes, and has not established that every row reference uses Azure F1 development data. Therefore 100 is **not a verified globally clean count**, no v3 split is frozen, and the gate cannot run. Complete and freeze the full provenance audit before reservation and parity checks.

## Purpose and claim boundary

This is the final planned development test of the Graph–Set placement selector. It tests whether a hierarchical workflow/network graph encoder and a set encoder can rank a small, fixed bank of feasible layouts using **paired full-run workflow P99 outcomes**, rather than learning to copy F7's layout. P99 arrival-to-completion time is the sole optimization target. Cross-physical-host MB per completed workflow, mean/P50 makespan, moves, and re-layout decision time are diagnostics.

The selector chooses among complete layouts at F7's existing scheduled re-layout callbacks. F7 continues to provide the current per-function count target, sizing, routing and late binding, request mover, lifecycle, queue discipline, and re-layout timing. F7's native layout is one explicit candidate. The Graph–Set model is trained from random initialization on simulator outcomes; it receives no F7 imitation labels and does not initialize from the imitation checkpoint. Thus F7 supplies a feasible reference choice and fixed surrounding controller, while the labels measure what each candidate actually did to P99.

The most likely useful outcome is that the simple linear scorer captures the available signal. The Graph–Set model has to beat that scorer to establish an incremental transformer contribution. A result limited to MapReduce remains a workload-specific result; it is not presented as a general four-workload gain.

This is a placement-only comparison by construction. At each decision, every candidate uses the exact per-function target counts proposed by F7 in that same state, and candidates must preserve capacity, stage coverage, and F7's permitted change budget. The applied counts are checked after all shared controller constraints. No leftover-fill step may add replicas beyond the F7 target. If the learned-policy trajectory later causes F7's unchanged sizing code to propose a different count target, record that as a downstream state-feedback effect; do not attribute it to the selector's action. Any candidate whose applied counts differ from the current-state F7 target invalidates the preflight and must be fixed before outcome collection.

## Saved-data diagnosis: the MapReduce 30.27% score-on/off result

The latest four-workload comparison reports a **30.27% geometric-mean MapReduce P99 reduction** with scores on versus the same allocator with its Graph–Set scores zeroed. The gain is strongly concentrated in two traces:

| Seed | Scores on P99 (s) | Scores off P99 (s) | On/off change | Count schedule | Layouts differed |
|---:|---:|---:|---:|---|---:|
| 11001 | 1.1614 | 1.1613 | +0.01% | Equal at all 16 decisions | 16/16 |
| 11002 | 1.1810 | 1.2079 | −2.22% | Equal at all 16 decisions | 16/16 |
| 11003 | 1.2303 | 2.0702 | −40.57% | Equal at all 16 decisions | 16/16 |
| 11005 | 1.1620 | 2.8563 | −59.32% | Equal at all 16 decisions | 16/16 |

Seeds 11003 and 11005 together show a 50.83% geometric-mean reduction; seeds 11001 and 11002 together show only 1.11%. The observed MapReduce score effect is therefore a real node-placement effect at equal replica counts, but it is not yet a repeatable result across these four traces. The separate on/off comparison does not reveal whether the model's training examples were adequate or whether its scores generalized for the reason intended.

The requested check of whether the result is strongest where the imitation checkpoint was weakest **cannot be answered from the saved records**. Its training record moves from aggregate training loss 2.2684 to 2.2173 and validation loss 2.2210 to 2.2124 across 36 training examples and 12 validation examples (seeds 421–424); it has no per-trace imitation error for seeds 11001–11005. The frozen run records save callback time, elapsed decision time, fallback/reduction flags, target counts, and applied-layout hashes, but not the model's per-candidate score vector or teacher-layout discrepancy. Score-off is an intervention on the learned scores, not a measure of imitation weakness. No retrospective correlation will be claimed. The outcome-supervised study below addresses the distinction directly by labeling candidates with paired P99 outcomes.

Source records: [[frozen-placement-score-ablation]] and [[learned-placement-engine]]. The detailed per-trace data are in `output/data-analysis/frozen-placement-scores.md` and `results/host-network/frozen-placement-scores-v1/`.

## Feasibility estimate

The estimate uses saved **wall-clock** measurements, not simulated seconds. The closest archived full-run counterfactual branches are in `results/host-network/outcome-labels/labels/` (268 measured branches across 72 conditions):

| Workload | Branches measured | Mean wall time | Median | 90th percentile | Maximum |
|---|---:|---:|---:|---:|---:|
| MapReduce | 71 | 41.05 s | 35.80 s | 77.19 s | 101.35 s |
| Video | 64 | 5.02 s | 3.22 s | 9.66 s | 22.17 s |
| ML | 64 | 42.82 s | 30.82 s | 84.81 s | 151.10 s |
| ExCamera | 69 | 2.00 s | 1.84 s | 2.30 s | 18.29 s |

These records do **not** support the proposed 2.8-minute MapReduce and 15–19-minute Video/ExCamera figures. The most recent four-workload comparison independently measured F7 cells at 41.85 s (MapReduce), 2.76 s (Video), 49.63 s (ML), and 1.97 s (ExCamera). This plan therefore uses the archived measured wall times, while retaining a per-cell 45-minute stop rule for unusually slow or stuck jobs.

Maximum study volume under the fixed design:

- 24 training windows and 8 validation windows × 4 workflows = **128 native F7 reference trajectories**. Each trajectory captures four registered callback states.
- 32 windows × 4 workflows × 4 states = **512 candidate banks**. Each bank contains the F7 candidate and up to three distinct alternatives.
- Training: up to **1,536 candidate outcomes** (384 F7 reference outcomes reused from the native trajectories, plus 1,152 alternative replays). Validation: up to **512 candidate outcomes** (128 F7 references reused, plus 384 alternative replays). Thus at most **1,536 additional label replays** are required. The F7 reference outcome is taken from the matched native trajectory; it is not rerun once per state.
- Final development evaluation: 8 windows × 4 workloads × 3 policies (F7, simple, Graph–Set) = **96 full runs**.
- Total maximum simulator executions: **1,760** (128 references + 1,536 alternative branches + 96 evaluation runs). Deduplication or an infeasible alternative lowers this count; missing choices are not replaced.

Using the archived per-workload branch means, the 1,536 alternative replays take about **9.69 serial simulator-hours**. The 128 reference trajectories add about **0.86 hours**, and the 96 evaluation runs about **0.76 hours**, for approximately **11.31 serial simulator-hours**. A conservative stress calculation that assigns every alternative branch its workload's historical 90th-percentile time gives about **20.17 simulator-hours** including references and evaluation; it is a planning stress case, not a predicted mean.

Candidate generation also has a cost. The reused `solve_layout` MILP allows up to 5 seconds per solve. At most 1,536 solves create training/validation alternatives and 3,072 solves create three alternatives at each of 1,024 final-evaluation policy decisions. The absolute solver cap is therefore **6.4 additional CPU-hours** if every call reaches its 5-second limit. In the archived matched implementation, 24 Video/ML solves took 9–13 ms on average, with a 15–24 ms 90th percentile and 16–28 ms maximum; MapReduce and ExCamera solve times were not saved, so those timings are not extrapolated as guarantees. Candidate-generation time and full per-callback decision time must be measured and reported.

The resulting conservative compute envelope is about **17.7 serial CPU-hours** using mean simulator time plus the full solver cap, or about **26.6 CPU-hours** using the branch-time stress case plus that cap. On the available 12-thread hub, six single-threaded workers imply idealized times of 3.0 and 4.4 wall-hours, respectively. Allowing for tail runtimes and solver contention, plan on roughly **4–6 hours** for the mean case and **6–9 hours** for the stress case. No speedup from the other laptops is assumed because remote worker access is unavailable in this execution environment. Model fitting time is not included; it must be reported separately and may not alter the fixed training recipe.

The first MapReduce-only opportunity gate is cheaper: 24 native references and at most 288 alternative branches across four states per trace. Historical means imply about **3.3 simulator-hours** for those alternatives, plus about 17 minutes for references and at most 0.4 solver-hours at the five-second cap. If the gate fails, the remaining workloads and validation labels are not run or opened.

The archived outcome-label collection occupies 32 MB for 72 conditions and 268 branches. With compact decision features and summaries, the projected output is **under 0.5 GB**. The root filesystem currently has 4.4 GB available. Simulator event histories and raw request-level vectors will not be duplicated in the new output.

The first metadata-only reservation was retired before any outcome run: 40 proposed windows shared Azure rows and comprised only 28 unique rows. Its seed IDs and source windows were included in the exclusion scan. The replacement reservation v2 has 40 windows on 40 distinct Azure source rows. Its split manifest is `output/data-analysis/outcome-supervised-layout-v2/split-manifest.json` (SHA-256 `77e39739287b23aea91ccb9e2f5c776ea05d0aee61af45b8554a045fa6ffaa87`). No simulator outcomes have been opened for v2.

## Frozen registration

### Data and experimental unit

Use the 40 metadata-reserved 18-minute Azure F1 development windows in the v2 manifest. They have distinct source rows, satisfy the frozen peak-to-mean selection interval (1.5–2.5 over both the first 16 and full 18 minutes), and were selected using metadata only. The independent unit is the source window; the four workloads run on the same window and are paired, not counted as four independent traces. Prior consumed/reserved windows and formal held-out seeds 7–10 remain excluded. The 40-window v1 attempt is retired; all its seed IDs and source windows were scanned out of v2.

| Split | Demand mix | Reserved seeds |
|---|---|---|
| Training, 24 windows | 8 low / 8 medium / 8 high | 12100, 12101, 12102, 12104, 12108, 12110, 12111, 12112, 12114, 12115, 12116, 12119, 12121, 12122, 12123, 12124, 12126, 12127, 12129, 12130, 12131, 12132, 12133, 12136 |
| Validation, 8 windows | 3 low / 3 medium / 2 high | 12140, 12141, 12145, 12147, 12150, 12153, 12159, 12160 |
| Final development evaluation, 8 windows | 8 medium | 12163, 12172, 12173, 12177, 12178, 12185, 12194, 12196 |

Low/medium/high are nominal loads ρ=0.25/0.50/0.75 with the previous HOST-1, CAP-W2, 10-logical-node setup and 300 tasks/s peak cap. Use the same arrival construction, keyed service draws, F7 initialization and 900-second measured interval as the prior comparison; warm-up is 60 seconds except ExCamera's 180 seconds. Evaluation remains at the prior medium-demand setting. Keep every workload, candidate branch, and decision state from one source window in its assigned split.

### Decision states and candidate bank

On each native F7 reference trajectory, capture the first scheduled re-layout and the fixed later callbacks at **12, 192, 432, and 672 seconds**. The late state still has at least one full 60-second interval remaining. Record any missing state; do not substitute a different callback or seed.

At each state, obtain F7's target layout from the same current observable state. Generate a fixed bank in this order: F7 native proposal, dependency-locality alternative, current-queue-pressure alternative, and normalized locality-plus-pressure alternative. Deduplicate identical layouts and retain all source labels for a duplicate. The generator and formulas are frozen before labels are opened, along with solver/library version, solver settings, and candidate ordering. Every candidate must preserve the F7 target counts, weighted node capacities, function coverage, and the F7 change budget. The F7 proposal remains available if an alternative is infeasible. Do not use future arrivals, future service durations, realized transfers, future controller events, or outcome labels to create or score a candidate.

### Matched outcome labels and opportunity gate

Capture a full native F7 trajectory once per source-window/workload pair. For every sampled state, replay each distinct non-F7 candidate from its identical decision prefix with the same arrivals and keyed task-duration draws. Change only that callback's placement; then allow F7's router, mover, lifecycle, and later scheduled re-layouts to continue. Label each branch with `ΔP99_s = candidate full-run P99 − native F7 full-run P99`; train on this value normalized by the native F7 P99. Use the native F7 trajectory as the F7-candidate outcome. Require matching prefix/state hashes, arrival and service-draw hashes, and completed request cohorts. On one already-consumed engineering trace, separately verify that selecting F7 at every callback reproduces the native event hash, applied layouts, completion IDs, and makespan. Stop a cell at 45 minutes or on an integrity error; report incomplete states without replacement.

Before any fitting or validation-label inspection, apply the opportunity gate to MapReduce training windows only: at least **8 of 24 independent windows** must contain a feasible alternative that lowers full-run P99 by at least 2% at one sampled state; at least **3 distinct windows** among those must have a qualifying candidate at a later sampled re-layout (192, 432, or 672 seconds). Count the best candidate only as an opportunity upper bound, not a policy result. If the gate fails, stop before training and validation outcomes; report that this fixed candidate family did not contain sufficient recurring MapReduce headroom.

### Training and learning-curve analysis

Train a new Graph–Set ranker from random initialization, with no imitation checkpoint or teacher-action loss. The hierarchical encoder represents workflow dependencies, edge volumes, logical nodes, and physical-host grouping. The set encoder represents resident containers and compares the candidate layouts. The model emits one scalar normalized P99-change prediction per complete candidate. The F7 candidate's measured target is zero. At inference, choose the lowest predicted P99-change candidate; exact ties go to F7, then to the frozen candidate order.

Fit the same outcome labels with a regularized linear scorer (Ridge α=10) as the primary guard. It receives the same decision-time state and candidate features, with normalization learned on training data only. Its frozen feature vector consists of candidate per-function/per-node counts and count-preserving moves; weighted capacity headroom; queued and busy work by function/node; recent observed arrival history; and predicted DAG edge volume crossing physical hosts under that candidate. Compare Graph–Set against Ridge, not merely against F7. Both use the same candidate bank, labels, and tie rule.

Freeze the learning recipe: use the existing width-64 hierarchical graph/set encoder, two set-attention blocks, eight inducing tokens, four attention heads, and a scalar candidate head; train from scratch with AdamW (learning rate 3×10⁻⁴, weight decay 10⁻³), gradient clipping at 1.0, 80 epochs, and initialization seeds 17, 29, and 43. Use Huber regression on ΔP99/F7-P99 plus pairwise softplus ranking loss for within-bank pairs separated by at least 0.5% of the F7 P99; fix the ranking-loss multiplier at 0.25 and normalize weights so each source window contributes equally. Select checkpoint/epoch on validation selection regret only; ties choose the earlier epoch, then the lower initialization seed. No architecture, threshold, or optimizer search is allowed.

Plot validation selection regret in absolute P99 seconds and as a percentage of F7 for nested training sets of 6, 12, and 24 windows (balanced as 2, 4, and 8 windows per demand level). Compare Graph–Set, Ridge, and always-F7. Report all three initializations. If regret is still falling at 24 windows, conclude: **“training adequacy remains unresolved at this budget.”** If it plateaus, conclude: **“this architecture, candidate set, and budget are insufficient.”**

### One-time final development evaluation and decision rules

After the opportunity gate passes, training and validation are complete, and all models, preprocessing, candidate generation, checkpoints, and rules are frozen, open the eight final medium-demand windows once. Compare F7, Ridge, and Graph–Set as closed-loop policies that decide at every scheduled re-layout from their own current state. F7's sizing and all other controller components stay unchanged. Record the per-callback F7 target counts and applied counts so downstream sizing feedback is visible.

Report per workload and per window: P99 in absolute seconds, paired change to F7 and Ridge, completed/unfinished counts, moves, cross-host MB/completion, candidate availability, selector choices, and candidate-generation/scoring wall time. Report the geometric mean of paired P99 ratios and the largest individual regression. Do not combine workload results into one claim.

Freeze these interpretations:

- **Simple scorer reported as the practical result:** if Graph–Set is within 1% geometric-mean P99 of Ridge on primary MapReduce. In that case the transformers have not shown a useful incremental contribution, even if both beat F7.
- **Incremental Graph–Set contribution:** Graph–Set must lower geometric-mean P99 by at least 2% versus Ridge and improve at least 6 of 8 windows for the workload. Apply the same 2% and 6-of-8 rule separately to F7 for a claim of improvement over F7.
- **Near F7:** Graph–Set/F7 geometric-mean P99 ratio ≤1.05 for a workload. Report every individual window above 1.05. Passing this guard is not a claim of beating F7.
- Changes between 1% and 2%, failure of the 6-of-8 recurrence requirement, or workload disagreement are reported descriptively and do not establish an incremental Graph–Set gain.

This is the final planned Graph–Set placement-selector attempt. If it misses its registered criteria, no further training or tuning of this selector is proposed. The dissertation can present the 36-state imitation checkpoint as Approach 1 and this outcome-supervised study as the definitive test of whether learning from simulator outcomes adds value.

| Stage outcome | Registered interpretation |
|---|---|
| Opportunity gate fails | The frozen candidate family offered insufficient recurring headroom; stop before fitting. |
| Graph–Set loses to Ridge or is within 1% | The learned scores add nothing material beyond the simpler scorer; report Ridge. |
| Graph–Set is near F7 but fails the improvement rule | Competitive within the registered tolerance, not an improvement. |
| Graph–Set exceeds the F7 tolerance | F7 remains the stronger controller on that workload. |
| Learning regret still falls at 24 windows | Training adequacy remains unresolved at this budget; do not claim the architecture has been disproved. |
| Learning regret plateaus | This architecture, candidate set, and budget are insufficient. |

## Status and evidence boundary

The split is reserved from metadata only and frozen by the manifest hash above. No v2 simulator outcome has been opened; no model has been trained on v2; no final evaluation has been run. The older v1 metadata attempt was retired before outcomes because it contained only 28 distinct source rows for 40 windows. The v2 split replaces it, excludes those v1 IDs/windows, and uses 40 distinct rows. This registration is ready for researcher review; do not launch outcome runs before that review.

## Evidence base

[[frozen-placement-score-ablation]] records the existing score-on/off comparison and its component-attribution limits. [[learned-placement-engine]] documents the prior imitation and outcome-label studies. The exact metadata split is `output/data-analysis/outcome-supervised-layout-v2/split-manifest.json`.

## What stays open

This development study cannot establish generalization beyond the four tested workflows, HOST-1 network model, ten-node cluster, and three training/validation loads plus medium-demand final evaluation. It does not evaluate a standalone controller without F7's sizing, router, mover, or lifecycle.
