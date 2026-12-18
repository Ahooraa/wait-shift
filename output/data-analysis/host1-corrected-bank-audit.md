# Exploratory audit of corrected HOST-1 banks

Positive savings mean fewer simulated cross-physical-host MB. Run totals use the recorded cross-host counter over its measurement window. Node and host identifiers are zero-based. Deltas are candidate minus F7 for P99. Replica changes are net counts, not identities or actual request moves.

| Cell | Qualifying family | Completed | F7 MB/workflow | Saved MB/workflow | Saved MB/run | Saved % | ΔP99 s | Replica count changes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 650.vid.s462.medium | host_overlap | 1808 | 7.406743 | 1.497895 | 2708.194 | 20.22 | -0.254754 | f0@n1/h0 +1, f1@n1/h0 -1, f0@n4/h1 -1, f1@n4/h1 +1 |
| 650.vid.s465.high | host_overlap | 2794 | 11.229515 | 1.471607 | 4111.670 | 13.10 | -0.164268 | f0@n0/h0 -1, f2@n0/h0 +5, f0@n5/h2 +1, f2@n5/h2 -5 |
| 660.map-reduce.s462.high | node_overlap | 22918 | 0.007570 | 0.001864 | 42.720 | 24.63 | +0.000113 | f0@n2/h0 +2, f3@n2/h0 -2, f0@n3/h1 -2, f3@n3/h1 +2, f0@n4/h1 +1, f3@n4/h1 -1, f0@n6/h2 +1, f3@n6/h2 -1, f0@n7/h2 -2, f3@n7/h2 +2 |
| 660.map-reduce.s462.high | host_overlap | 22918 | 0.007570 | 0.001891 | 43.334 | 24.98 | -0.001788 | f0@n0/h0 +2, f3@n0/h0 -2, f0@n3/h1 -2, f3@n3/h1 +2 |
| 660.map-reduce.s462.medium | node_overlap | 15275 | 0.005239 | 0.002517 | 38.454 | 48.05 | +0.000109 | f0@n2/h0 +1, f3@n2/h0 -1, f0@n3/h1 -2, f3@n3/h1 +2, f0@n6/h2 +2, f1@n6/h2 +1, f3@n6/h2 -3, f0@n7/h2 -1, f3@n7/h2 +1, f1@n9/h3 -1, f3@n9/h3 +1 |

## Outcomes across loads and seeds

Cells show traffic saving and P99 change. Best includes keep and enforces the 5% P99 guard. A dash means no distinct replay.

| Cell | Node overlap | Host overlap | Routed exchange | Best |
| --- | --- | --- | --- | --- |
| 650.vid.s462.high | +6.78% / +0.33297 s | +1.17% / -0.01439 s | — | node_overlap |
| 650.vid.s462.medium | +2.56% / +0.05009 s | +20.22% / -0.25475 s | — | host_overlap |
| 650.vid.s463.high | +5.37% / -0.87867 s | +6.73% / -2.25485 s | — | host_overlap |
| 650.vid.s463.medium | +4.72% / -0.02362 s | +1.36% / +0.00000 s | — | node_overlap |
| 650.vid.s464.high | -12.33% / +0.39520 s | +4.74% / -0.83293 s | — | host_overlap |
| 650.vid.s464.medium | -9.34% / +0.45038 s | -3.87% / +0.06837 s | — | keep |
| 650.vid.s465.high | +0.32% / -0.13944 s | +13.10% / -0.16427 s | — | host_overlap |
| 650.vid.s465.medium | -26.12% / +0.12739 s | +0.32% / +0.00000 s | — | host_overlap |
| 650.vid.s466.high | — | — | — | keep |
| 650.vid.s466.medium | — | — | — | keep |
| 650.vid.s467.high | — | — | — | keep |
| 650.vid.s467.medium | — | — | — | keep |
| 660.map-reduce.s462.high | +24.63% / +0.00011 s | +24.98% / -0.00179 s | -2.61% / +0.02253 s | host_overlap |
| 660.map-reduce.s462.medium | +48.05% / +0.00011 s | — | +1.95% / +0.02087 s | node_overlap |
| 660.map-reduce.s463.high | +4.05% / +0.02124 s | — | — | node_overlap |
| 660.map-reduce.s463.medium | -1.04% / -0.01018 s | — | — | keep |
| 660.map-reduce.s464.high | -10.26% / +0.00288 s | +0.95% / -0.00008 s | — | host_overlap |
| 660.map-reduce.s464.medium | -21.03% / -0.00212 s | — | — | keep |
| 660.map-reduce.s465.high | +5.54% / +0.00000 s | — | +2.51% / -0.00952 s | node_overlap |
| 660.map-reduce.s465.medium | -13.57% / +0.00004 s | — | -49.28% / -0.00774 s | keep |
| 660.map-reduce.s466.high | — | — | — | keep |
| 660.map-reduce.s466.medium | — | — | — | keep |
| 660.map-reduce.s467.high | — | — | — | keep |
| 660.map-reduce.s467.medium | — | — | — | keep |

## Rejection audit by slot

Reasons for direct moves and exchanges are reconstructed using all registered feasibility checks. The two direct slots enumerate the same proposals. Solver statuses do not identify the binding constraint.

| Cell | Slot | Status | Reason or proposal counts |
| --- | --- | --- | --- |
| 650.vid.s462.high | node_overlap | candidate | candidate |
| 650.vid.s462.high | host_overlap | candidate | candidate |
| 650.vid.s462.high | producer_preserving_max_input_host | empty | {'capacity': 27} |
| 650.vid.s462.high | consumer_min_projected_queue_transfer | empty | {'capacity': 27} |
| 650.vid.s462.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s462.medium | node_overlap | candidate | candidate |
| 650.vid.s462.medium | host_overlap | candidate | candidate |
| 650.vid.s462.medium | producer_preserving_max_input_host | empty | {'capacity': 27} |
| 650.vid.s462.medium | consumer_min_projected_queue_transfer | empty | {'capacity': 27} |
| 650.vid.s462.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s463.high | node_overlap | candidate | candidate |
| 650.vid.s463.high | host_overlap | candidate | candidate |
| 650.vid.s463.high | producer_preserving_max_input_host | empty | {'capacity': 24, 'capacity+budget': 3} |
| 650.vid.s463.high | consumer_min_projected_queue_transfer | empty | {'capacity': 24, 'capacity+budget': 3} |
| 650.vid.s463.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s463.medium | node_overlap | candidate | candidate |
| 650.vid.s463.medium | host_overlap | candidate | candidate |
| 650.vid.s463.medium | producer_preserving_max_input_host | empty | {'capacity': 24, 'capacity+budget': 3} |
| 650.vid.s463.medium | consumer_min_projected_queue_transfer | empty | {'capacity': 24, 'capacity+budget': 3} |
| 650.vid.s463.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s464.high | node_overlap | candidate | candidate |
| 650.vid.s464.high | host_overlap | candidate | candidate |
| 650.vid.s464.high | producer_preserving_max_input_host | empty | {'capacity': 18} |
| 650.vid.s464.high | consumer_min_projected_queue_transfer | empty | {'capacity': 18} |
| 650.vid.s464.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s464.medium | node_overlap | candidate | candidate |
| 650.vid.s464.medium | host_overlap | candidate | candidate |
| 650.vid.s464.medium | producer_preserving_max_input_host | empty | {'capacity': 27} |
| 650.vid.s464.medium | consumer_min_projected_queue_transfer | empty | {'capacity': 27} |
| 650.vid.s464.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s465.high | node_overlap | candidate | candidate |
| 650.vid.s465.high | host_overlap | candidate | candidate |
| 650.vid.s465.high | producer_preserving_max_input_host | empty | {'capacity': 27} |
| 650.vid.s465.high | consumer_min_projected_queue_transfer | empty | {'capacity': 27} |
| 650.vid.s465.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s465.medium | node_overlap | candidate | candidate |
| 650.vid.s465.medium | host_overlap | candidate | candidate |
| 650.vid.s465.medium | producer_preserving_max_input_host | empty | {'capacity': 18} |
| 650.vid.s465.medium | consumer_min_projected_queue_transfer | empty | {'capacity': 18} |
| 650.vid.s465.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s466.high | node_overlap | empty | no_workflow_edge_pair |
| 650.vid.s466.high | host_overlap | empty | no_workflow_edge_pair |
| 650.vid.s466.high | producer_preserving_max_input_host | empty | no_routed_input_history |
| 650.vid.s466.high | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 650.vid.s466.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s466.medium | node_overlap | empty | no_workflow_edge_pair |
| 650.vid.s466.medium | host_overlap | empty | no_workflow_edge_pair |
| 650.vid.s466.medium | producer_preserving_max_input_host | empty | no_routed_input_history |
| 650.vid.s466.medium | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 650.vid.s466.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s467.high | node_overlap | empty | no_workflow_edge_pair |
| 650.vid.s467.high | host_overlap | empty | no_workflow_edge_pair |
| 650.vid.s467.high | producer_preserving_max_input_host | empty | no_routed_input_history |
| 650.vid.s467.high | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 650.vid.s467.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 650.vid.s467.medium | node_overlap | empty | no_workflow_edge_pair |
| 650.vid.s467.medium | host_overlap | empty | no_workflow_edge_pair |
| 650.vid.s467.medium | producer_preserving_max_input_host | empty | no_routed_input_history |
| 650.vid.s467.medium | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 650.vid.s467.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 660.map-reduce.s462.high | node_overlap | candidate | candidate |
| 660.map-reduce.s462.high | host_overlap | candidate | candidate |
| 660.map-reduce.s462.high | producer_preserving_max_input_host | empty | {'capacity+budget': 18, 'capacity': 9} |
| 660.map-reduce.s462.high | consumer_min_projected_queue_transfer | empty | {'capacity+budget': 18, 'capacity': 9} |
| 660.map-reduce.s462.high | routed_cross_host_pair_exchange | candidate | {'feasible': 2} |
| 660.map-reduce.s462.medium | node_overlap | candidate | candidate |
| 660.map-reduce.s462.medium | host_overlap | empty | fallback (solver 1/None, binding constraint unknown) |
| 660.map-reduce.s462.medium | producer_preserving_max_input_host | empty | {'capacity+budget': 19, 'capacity': 8} |
| 660.map-reduce.s462.medium | consumer_min_projected_queue_transfer | empty | {'capacity+budget': 19, 'capacity': 8} |
| 660.map-reduce.s462.medium | routed_cross_host_pair_exchange | candidate | {'budget': 1, 'feasible': 2} |
| 660.map-reduce.s463.high | node_overlap | candidate | candidate |
| 660.map-reduce.s463.high | host_overlap | empty | fallback (solver 1/None, binding constraint unknown) |
| 660.map-reduce.s463.high | producer_preserving_max_input_host | empty | {'capacity': 9, 'capacity+budget': 12} |
| 660.map-reduce.s463.high | consumer_min_projected_queue_transfer | empty | {'capacity': 9, 'capacity+budget': 12} |
| 660.map-reduce.s463.high | routed_cross_host_pair_exchange | empty | {'budget': 6} |
| 660.map-reduce.s463.medium | node_overlap | candidate | candidate |
| 660.map-reduce.s463.medium | host_overlap | empty | fallback (solver 1/None, binding constraint unknown) |
| 660.map-reduce.s463.medium | producer_preserving_max_input_host | empty | {'capacity': 9, 'capacity+budget': 12} |
| 660.map-reduce.s463.medium | consumer_min_projected_queue_transfer | empty | {'capacity': 9, 'capacity+budget': 12} |
| 660.map-reduce.s463.medium | routed_cross_host_pair_exchange | empty | {'budget': 6} |
| 660.map-reduce.s464.high | node_overlap | candidate | candidate |
| 660.map-reduce.s464.high | host_overlap | candidate | candidate |
| 660.map-reduce.s464.high | producer_preserving_max_input_host | empty | {'capacity+budget': 12, 'capacity': 15} |
| 660.map-reduce.s464.high | consumer_min_projected_queue_transfer | empty | {'capacity+budget': 12, 'capacity': 15} |
| 660.map-reduce.s464.high | routed_cross_host_pair_exchange | empty | {'budget': 3} |
| 660.map-reduce.s464.medium | node_overlap | candidate | candidate |
| 660.map-reduce.s464.medium | host_overlap | empty | fallback (solver 1/None, binding constraint unknown) |
| 660.map-reduce.s464.medium | producer_preserving_max_input_host | empty | {'capacity+budget': 12, 'capacity': 15} |
| 660.map-reduce.s464.medium | consumer_min_projected_queue_transfer | empty | {'capacity+budget': 12, 'capacity': 15} |
| 660.map-reduce.s464.medium | routed_cross_host_pair_exchange | empty | {'budget': 3} |
| 660.map-reduce.s465.high | node_overlap | candidate | candidate |
| 660.map-reduce.s465.high | host_overlap | empty | fallback (solver 1/None, binding constraint unknown) |
| 660.map-reduce.s465.high | producer_preserving_max_input_host | empty | {'capacity+budget': 13, 'capacity': 14} |
| 660.map-reduce.s465.high | consumer_min_projected_queue_transfer | empty | {'capacity+budget': 13, 'capacity': 14} |
| 660.map-reduce.s465.high | routed_cross_host_pair_exchange | candidate | {'budget': 2, 'feasible': 1} |
| 660.map-reduce.s465.medium | node_overlap | candidate | candidate |
| 660.map-reduce.s465.medium | host_overlap | empty | fallback (solver 1/None, binding constraint unknown) |
| 660.map-reduce.s465.medium | producer_preserving_max_input_host | empty | {'capacity+budget': 13, 'capacity': 14} |
| 660.map-reduce.s465.medium | consumer_min_projected_queue_transfer | empty | {'capacity+budget': 13, 'capacity': 14} |
| 660.map-reduce.s465.medium | routed_cross_host_pair_exchange | candidate | {'budget': 2, 'feasible': 1} |
| 660.map-reduce.s466.high | node_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s466.high | host_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s466.high | producer_preserving_max_input_host | empty | no_routed_input_history |
| 660.map-reduce.s466.high | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 660.map-reduce.s466.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 660.map-reduce.s466.medium | node_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s466.medium | host_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s466.medium | producer_preserving_max_input_host | empty | no_routed_input_history |
| 660.map-reduce.s466.medium | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 660.map-reduce.s466.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 660.map-reduce.s467.high | node_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s467.high | host_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s467.high | producer_preserving_max_input_host | empty | no_routed_input_history |
| 660.map-reduce.s467.high | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 660.map-reduce.s467.high | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
| 660.map-reduce.s467.medium | node_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s467.medium | host_overlap | empty | no_workflow_edge_pair |
| 660.map-reduce.s467.medium | producer_preserving_max_input_host | empty | no_routed_input_history |
| 660.map-reduce.s467.medium | consumer_min_projected_queue_transfer | empty | no_routed_input_history |
| 660.map-reduce.s467.medium | routed_cross_host_pair_exchange | empty | no_cross_host_routed_pair_in_history |
