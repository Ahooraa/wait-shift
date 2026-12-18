# Count-matched independent placement headroom

Registered before the new placement branches were replayed on 16 December 2026.
This is a development study on already consumed Azure F1 training source rows.
The F7 reference outcomes for these rows exist in the archive. No result from
this study is a fresh, confirmatory evaluation or a full independent policy run.
No transformer is trained in this stage.

## Question and unit

At F7's first scheduled re-layout at 12 seconds, with its realized replica
count for every function fixed, can a feasible layout generated without F7's
placement proposal reduce full-run arrival-to-completion workflow P99 by at
least 2% relative to both F7 and a fixed simple allocator? One independent
source row within each workload is the unit. The one changed placement is
followed by F7's usual router, mover, lifecycle and later re-layouts.

## Frozen sample and controls

Use the first two reserved training rows in each demand stratum after the
three pilot rows, ordered by the prior split manifest's seed. These are low
12104 and 12111, medium 12108 and 12112, high 12110 and 12114. Apply the same
six rows to MapReduce 660.map-reduce, Video 650.vid, ML 690.ml and ExCamera
680.excamera. This yields 24 first-decision states. All six source row IDs
must be distinct. No validation, evaluation or seed 7–10 outcomes are opened.
The old three-row pilot remains descriptive and does not enter the gate.

Reconstruct each prefix from its archived F7 bank and verify its event hash,
current layout and decision observation. Use only the bank's per-function F7
count vector as the externally supplied sizing decision. Its proposed node
assignments, candidate layouts and outcomes are excluded from independent
candidate generation and scoring. Reconcile those counts from the live layout
with the exact packing routine. Abort a state if the resulting count vector
differs from F7, if coverage/capacity fails, or if the requested layout is
not actually applied. These are measurement failures, not neutral outcomes.

The controls are native F7's first placement and an independent anchor that
retains the maximum possible running replicas under the fixed counts. The
simple allocator chooses the lowest value of queue pressure plus cross-host
DAG edge volume divided by 120 over the entire independent neighborhood.
This rule and bank enumeration are the same as in the pilot. Ties use bank
order. All controls are replayed from the same state and service draws.

## Fixed alternative bank and replay budget

Enumerate the anchor, feasible single-replica relocations and pair exchanges.
From that bank select the anchor and four deterministic views of the bank.
The views minimize the simple score, cross-host edge volume, queue pressure,
and the sum of those two features after each is normalized by its maximum
absolute value in the state. The simple allocator retains its original
unrestricted minimum, including the anchor when it scores best. The three
additional views then take their highest-ranked layouts that have not been
selected by the anchor or an earlier view.
Ties use bank order. This duplicate-avoidance rule was fixed after an
outcome-blind preflight showed that unconstrained minima collapsed to just
one or two layouts in almost every state. Replay each chosen layout once,
plus F7. Do not replace any choice using outcomes. Maximum six replays per
state, 144 replays total. If packing fails,
stop that state and report the failure without substitution.

The simple allocator is the simple-score view. The extra-choice headroom is
the best replayed layout among the anchor, locality, pressure and normalized
views. A layout qualifies only if it is at least 2% faster than both the
native F7 branch and the simple allocator, using absolute P99 seconds from
the identical complete workflow cohort. Exact ties remain ties. Report the
best of all independent choices too, but do not use it to pass the
extra-choice gate.

## Checks and reporting

Replay the F7 branch for every state and require its event hash, P99 and
completion count to match the archived F7 branch. Across every branch require
matching arrival, completed-request and keyed service-draw hashes and zero
unfinished requests. Verify identical first-decision count vectors and the
exact applied layout. Record subsequent moves and cross-physical-host MB per
completed workflow as diagnostics. A missing branch or parity failure blocks
the corresponding state's interpretation and is reported explicitly.

Report per state the F7, anchor, simple and additional choice P99 in seconds,
the best extra-choice margin against both controls, every ≥2% harm, and CPU
and wall time. Report opportunity frequency by workload, demand level and
independent row. The best replayed candidate is a hindsight measurement.
It does not establish that an online selector can find that candidate.

## Decision rule

Advance to designing outcome training only if the extra-choice gate qualifies
on at least two of six distinct source rows in the same workload, spanning at
least two demand strata. Record results for all four workloads. A single
workload passing establishes a workload-specific opportunity, not generality.
If the best extra choices fail the gate, stop this candidate family and
report whether the simple allocator already captures its gains. If matching
or feasibility fails, fix that named measurement failure before interpreting
the gate. Passing this development gate permits a separately registered
training comparison with a simple scorer and new evaluation rows. It is not
an authorization to claim a transformer contribution from this study.
