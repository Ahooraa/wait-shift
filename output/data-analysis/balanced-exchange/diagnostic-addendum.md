# Native queue-flow diagnostic

The frozen comparison uses archived alternative outcomes. After observing the
comparison, four additional native F7 replays were run solely to count first
enqueues, repeat enqueues, starts and completions in each 60-second interval.
These are consumed states, not fresh validation. Native event, arrival,
keyed-service and cohort hashes, P99, moves, starts and end queues matched.
The replay validator checks the native layout against the frozen count vector
and capacity. The diagnostic scripts are hashed separately in
`diagnostics.sha256`.

The forecast uses a past-only steady-state rate. An in-flight debit is a
conservative approximation, not proof that each debited task belongs to the
forecasted arrival stream. A fully disjoint accounting would identify active
workflow stages and forecast new arrivals separately.
