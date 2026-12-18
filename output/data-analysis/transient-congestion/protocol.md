# Saved-data transient congestion test

Exploratory study on the four parity-checked progress captures. Match each
capture to its exact Stage 4 bank by app, seed and decision. The other banks
lack the corresponding progress capture and are excluded. All outcomes were
previously inspected. No new simulations or training.

Predict readiness in six 10-second bins over 60 seconds for tasks of requests
active at the callback and still waiting for dependencies. Use nominal service
times, elapsed running times, current queues, transfer rates and the DAG.
Track projected service slots and last-parent arrivals under each layout.
Omit future arrivals, future moves, subsequent re-layouts and unknown storage
constraints. Pending-zero tasks already in transit use the planned node and
estimated input arrival, and are excluded from readiness labels. A uniform
baseline spreads each predicted function total evenly over the six bins.

Compare native readiness WAPE with the uniform baseline and compare projected
active-work queue area with saved 10-second full-system queue snapshots.
The latter include new arrivals and controller actions and are diagnostic only.
Rank candidates by projected active queue area, packing preview alone, and
packing first with queue area as tie break. Include F7 and use identical
count-preserving candidates. Primary limit two relocations, full bank sensitivity.
Packing uses the frozen preview rule from packing-critical-path. Ties at ten
decimals prefer F7, then layout hash. Freeze predictions before attaching
matched full-run P99. Report per workload in seconds and percent. One
state per workload cannot establish recurrence or training benefit.

Implementation choice. Use a deterministic nominal service-slot projection of
the active DAGs, with earliest projected finish for newly released tasks and
last-parent input readiness. Schedule existing queued tasks first by queue
entry time. Running tasks keep their execution location and nominal residual
duration. Candidate slots removed while busy are approximated as unavailable
for new work. New slots pay cold start. Use only observed progress and nominal
network times. Score by mean remaining workflow completion time for the
active cohort and separately by total predicted waiting seconds. Compare
packing alone, projected delay alone, and packing with projected delay as a
tie break. Score native readiness by function and 10-second bin for initially
dependency-blocked tasks, against a uniform-time baseline with the same
predicted totals. Report WAPE and absolute bin errors. Compare queue predictions
with snapshots only as a diagnostic because the snapshots include future
arrivals and controller changes. The model omits new requests and future
moves, re-layouts and storage constraints. No causal attribution or general
performance claim from four decisions. Material selection wins/harms use 2%
P99; ties prefer native, then hash. Report larger-bank sensitivity separately.
