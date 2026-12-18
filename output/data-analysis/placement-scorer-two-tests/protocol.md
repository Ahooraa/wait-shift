# Two saved-data placement scorer tests

Exploratory, on the 29 frozen Stage 4 training states and 352 archived
branches. Use the existing 12 shortlisted layouts per state for selection.
Group by Azure source row (15 rows), with all workloads and decisions from
the same row held together. No new simulations, traces or transformer training.

Stage 0 checks the 10 material-opportunity states, prior forecast metrics,
the original incoming-term penalty and decision-time feature availability.
Check the stated bias against the previously selected candidate and separately
against the running layout. The running layout need not satisfy the requested
counts. The prior 16.68% / 32.68% errors are function-by-time-bin readiness
WAPE; the 35.66% / 22.91% / 0.55% / 29.48% values are node/function start
WAPE. These metrics cannot be directly compared.

H-A requires actual active DAG progress and past observed readiness delays
at each of the 29 callbacks, together with matched 60-second readiness labels.
Only decision-time inputs may enter forecasts. Verify availability before
scoring. Do not substitute post-decision task logs or a steady-rate proxy.
If missing, mark H-A blocked and do not assign it a measured fail.
If available, retain the original score's incoming term for the first
accuracy-only test. A1 requires lower comparable readiness WAPE than 16.68%
for MapReduce and 32.68% for ExCamera where labels exist; report other
workloads descriptively. A2 requires at least one of the ten known wins and
no >=5% P99 harm across 29 states. A structural replacement is a separate
sub-arm and is not authorized by missing data.

H-B uses only current queues, replica state, current and candidate layout,
and static DAG edges. Features are nominal busy-donor seconds, downstream
queue pressure exposed to removed capacity, lost node/host coverage counts,
replica change count and fraction changed. No rates, forecasts or outcomes
are features. Fit a ridge linear scorer to within-state centered log P99
using equal total weight per state. Standardize on training folds only;
ridge alpha 1, intercept 0. Leave one source row out, keeping all its
states together, and select the lowest predicted value among the 12
shortlisted candidates with original-order ties. Also report full-data
coefficients for description. The primary gate uses held-out-row selections
and requires at least one of the ten known >=2% wins and no >=5% harms
across 29 states. Report apparent fit separately, not as validation.

Both hypotheses are reported. Missing H-A data cannot be interpreted as
evidence for the four-row pass/fail table. Report a partial decision when
that table is not applicable. Results on consumed states remain descriptive.
