import numpy as np

from dfps import o3s
from testbed.diag.host1_outcome_labels import init_sim
from testbed.diag.host1_independent_layout import layout, greedy_layout


def test_standalone_does_not_compute_f7_placement(monkeypatch):
    sim, adj = init_sim('650.vid', 441, 'medium')
    sim.now = 1.0
    def forbidden(*args, **kwargs):
        raise AssertionError('F7 placement should not be called')
    monkeypatch.setattr(o3s, 'bottleneck_first_placement', forbidden)
    adj.standalone_allocator = lambda s: s.cnt.T.copy()
    names, candidates, _, _ = adj.candidates(sim)
    assert names == ['keep', 'standalone']
    assert np.array_equal(candidates[1], sim.cnt.T)


def test_cached_layout_matches_and_is_not_mutable_alias():
    sim, _ = init_sim('660.map-reduce', 441, 'medium')
    sim.now = 1.0
    counts = sim.cnt.sum(axis=1)
    first, _ = layout(sim, counts)
    expected = first.copy()
    first[:] = 0
    second, _ = layout(sim, counts)
    assert np.array_equal(second, expected)
    assert sim._independent_layout_cache_stats == {'hits': 1, 'misses': 1}


def test_greedy_is_deterministic_and_feasible():
    sim, _ = init_sim('650.vid', 441, 'medium')
    sim.now = 1.0
    counts = np.array([176, 11, 20])
    first, _ = greedy_layout(sim, counts)
    second, _ = greedy_layout(sim, counts)
    assert np.array_equal(first, second)
    assert np.array_equal(first.sum(axis=0), counts)
    assert (first @ sim.sc.fw <= sim.sc.ecc + 1e-9).all()


def test_graph_set_allocator_uses_standalone_path(monkeypatch):
    import torch
    from dfps.hsp import CompleteLayoutScores
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    torch.set_num_threads(1)
    torch.manual_seed(1)
    sim, adj = init_sim('650.vid', 441, 'medium')
    sim.now = 12.
    monkeypatch.setattr(o3s, 'bottleneck_first_placement', lambda *a, **k: (_ for _ in ()).throw(AssertionError('F7 placement called')))
    policy = CompleteLayoutAllocator(CompleteLayoutScores())
    adj.standalone_allocator = policy
    names, candidates, _, _ = adj.candidates(sim)
    assert names == ['keep', 'standalone']
    assert (candidates[1] @ sim.sc.fw <= sim.sc.ecc + 1e-9).all()
    assert (candidates[1].sum(axis=0) > 0).all()


def test_sparse_graph_attention_is_finite_repeatable_and_shape_preserving():
    import torch
    from dfps.hsp import CompleteLayoutScores

    torch.set_num_threads(1)
    torch.manual_seed(7)
    n_nodes, n_funcs = 10, 3
    hops = torch.arange(n_nodes)[:, None].sub(torch.arange(n_nodes)[None, :]).abs().float()
    sample = (torch.randn(n_funcs, 5), torch.randn(n_nodes, 3),
              torch.tensor([0, 0, 0, 1, 1, 1, 2, 2, 3, 3]), hops,
              torch.randn(n_funcs, n_funcs), torch.randn(n_nodes, 4, 8),
              torch.zeros(n_nodes, 4, dtype=torch.bool))
    current = torch.zeros(n_nodes, n_funcs)
    model = CompleteLayoutScores().eval()
    neighbors = torch.topk(sample[3], k=4, dim=-1, largest=False, sorted=True).indices
    with torch.no_grad():
        first = model(sample, current, sparse_graph_k=4)
        second = model(sample, current, sparse_graph_k=4)
        cached = model(sample, current, sparse_graph_k=4,
                       sparse_graph_neighbors=neighbors)
    assert first.shape == current.shape
    assert torch.isfinite(first).all()
    assert torch.equal(first, second)
    assert torch.equal(first, cached)


def test_sparse_exchange_shortlists_node_pairs_and_preserves_feasibility():
    from types import SimpleNamespace
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    class Net:
        h = np.abs(np.arange(10)[:, None] - np.arange(10)[None, :]).astype(float)
        @staticmethod
        def stt_matrix(size):
            return Net.h * float(size)

    layout = np.zeros((10, 2), dtype=int)
    layout[::2, 0] = 2
    layout[1::2, 1] = 2
    capacities = np.ones(10)
    weights = np.array([0.5, 0.5])
    workflows = [SimpleNamespace(ft=[0, 1], ss={(0, 1): 1.0})]
    score = np.zeros_like(layout, dtype=float)
    queue = np.arange(20, dtype=float).reshape(10, 2) / 7
    fast, detail = CompleteLayoutAllocator._exchange(
        layout, capacities, weights, queue, Net(), workflows, [1.0], score,
        layout, 'transformer', topk_nodes=2, incremental=True)
    reference, ref_detail = CompleteLayoutAllocator._exchange(
        layout, capacities, weights, queue, Net(), workflows, [1.0], score,
        layout, 'transformer', topk_nodes=2, incremental=False)
    assert detail['candidate_pairs'] < detail['dense_candidate_pairs']
    assert detail['exchange_topk_nodes'] == 2
    assert np.array_equal(fast, reference)
    assert detail['accepted'] == ref_detail['accepted']
    assert detail['incremental_score_error'] < 1e-10
    assert np.array_equal(fast.sum(axis=0), layout.sum(axis=0))
    assert (fast @ weights <= capacities + 1e-8).all()


def test_common_fill_is_feasible_and_fills_available_capacity():
    from testbed.diag.hsp_complete_compare import fill_leftover

    sim, _ = init_sim('650.vid', 441, 'medium')
    initial = sim.cnt.T.copy()
    filled = fill_leftover(sim, initial, initial.sum(axis=0))
    free = sim.sc.ecc - filled @ sim.sc.fw
    assert (filled >= initial).all()
    assert (free >= -1e-8).all()
    assert free.max() < sim.sc.fw.min() + 1e-9


def test_packing_repair_moves_one_selected_replica_to_fit_blocked_replica():
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    # Two 0.45 replicas fragment two unit-capacity nodes; a 0.60 replica
    # fits only after one selected replica is moved onto the other node.
    initial = np.array([[1, 0], [1, 0]], dtype=int)
    weights = np.array([0.45, 0.60])
    free = np.array([0.55, 0.55])
    scores = np.array([[1.0, 0.0], [0.9, 0.0]])
    repaired, explored = CompleteLayoutAllocator._repair_one(
        initial, free, 1, weights, scores, max_moves=1, state_budget=50)
    assert repaired is not None
    layout, remaining, node, moves = repaired
    assert moves == 1
    assert layout.sum(axis=0).tolist() == [2, 1]
    assert np.all(layout @ weights <= 1.0 + 1e-9)
    assert np.all(remaining >= -1e-9)
    assert node in (0, 1)
    assert explored > 0


def test_packing_repair_respects_fixed_budget():
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    initial = np.array([[1, 0], [1, 0]], dtype=int)
    weights = np.array([0.45, 0.60])
    free = np.array([0.55, 0.55])
    scores = np.zeros((2, 2))
    repaired, explored = CompleteLayoutAllocator._repair_one(
        initial, free, 1, weights, scores, max_moves=0, state_budget=50)
    assert repaired is None
    assert explored == 0


def test_count_reconciliation_is_minimal_and_returns_feasible_layout():
    import torch
    from dfps.hsp import CompleteLayoutScores
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    policy = CompleteLayoutAllocator(CompleteLayoutScores(), reconcile_counts=True)
    counts, layout, info = policy._reconcile_counts(
        np.array([1.0, 1.0]), np.array([0.6, 0.7]), np.array([2, 1]))
    assert counts.sum() == 2  # one count must be dropped, but no more
    assert np.array_equal(counts, layout.sum(axis=0))
    assert np.all(layout @ np.array([0.6, 0.7]) <= np.array([1.0, 1.0]) + 1e-9)
    assert np.array_equal(info['reduced'], np.array([2, 1]) - counts)
    assert info['packing_method'] == 'milp-fallback'
    assert info['milp_used'] is True and info['milp_called'] is True
    assert info['milp_s'] >= 0.0 and info['matrix_build_s'] >= 0.0
    # Cached count targets reuse the same deterministic packing.
    again, again_layout, again_info = policy._reconcile_counts(
        np.array([1.0, 1.0]), np.array([0.6, 0.7]), np.array([2, 1]))
    assert np.array_equal(again, counts)
    assert np.array_equal(again_layout, layout)
    assert again_info['count_cache_hit'] is True
    assert again_info['milp_called'] is False


def test_count_reconciliation_leaves_feasible_request_unchanged():
    from dfps.hsp import CompleteLayoutScores
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    policy = CompleteLayoutAllocator(CompleteLayoutScores(), reconcile_counts=True)
    requested = np.array([2, 1])
    counts, layout, info = policy._reconcile_counts(
        np.array([1.0, 1.0]), np.array([0.4, 0.6]), requested)
    assert np.array_equal(counts, requested)
    assert np.array_equal(layout.sum(axis=0), requested)
    assert info['reduced'] == [0, 0]
    assert info['packing_method'].startswith('direct-')
    assert info['milp_used'] is False and info['milp_called'] is False


def test_direct_pack_reconciles_requested_counts_without_calling_milp(monkeypatch):
    from dfps.hsp import CompleteLayoutScores
    import testbed.diag.hsp_complete_layout as layout_module

    def forbidden(*args, **kwargs):
        raise AssertionError('MILP should not run for a directly packable request')

    monkeypatch.setattr(layout_module, 'milp', forbidden)
    policy = layout_module.CompleteLayoutAllocator(
        CompleteLayoutScores(), reconcile_counts=True, deterministic_reconcile=True)
    requested = np.array([2, 1])
    counts, layout, info = policy._reconcile_counts(
        np.array([1.0, 1.0]), np.array([0.4, 0.6]), requested)
    assert np.array_equal(counts, requested)
    assert np.array_equal(layout.sum(axis=0), requested)
    assert np.all(layout @ np.array([0.4, 0.6]) <= np.array([1.0, 1.0]) + 1e-9)
    assert info['packing_method'].startswith('direct-')
    assert info['milp_called'] is False
    assert info['direct_pack_s'] >= 0.0


def test_two_function_dp_recovers_ml_feasible_counts_without_milp(monkeypatch):
    from dfps.hsp import CompleteLayoutScores
    import testbed.diag.hsp_complete_layout as layout_module

    def forbidden(*args, **kwargs):
        raise AssertionError('MILP should not run for the feasible two-function request')

    monkeypatch.setattr(layout_module, 'milp', forbidden)
    policy = layout_module.CompleteLayoutAllocator(
        CompleteLayoutScores(), reconcile_counts=True, deterministic_reconcile=True)
    capacity = np.array([22, 10, 7, 24, 20, 21, 25, 13, 6, 5], dtype=float)
    weights = np.array([0.92, 1.05])
    requested = np.array([62, 91])
    counts, layout, info = policy._reconcile_counts(capacity, weights, requested)
    assert np.array_equal(counts, requested)
    assert np.array_equal(layout.sum(axis=0), requested)
    assert np.all(layout @ weights <= capacity + 1e-8)
    assert info['packing_method'] == 'direct-two-function-dp'
    assert info['milp_called'] is False
    assert info['direct_pack_s'] >= 0.0


def test_milp_free_reconciliation_trims_explicitly_without_solver(monkeypatch):
    from dfps.hsp import CompleteLayoutScores
    import testbed.diag.hsp_complete_layout as layout_module

    def forbidden(*args, **kwargs):
        raise AssertionError('MILP-free reconciliation must never call the solver')

    monkeypatch.setattr(layout_module, 'milp', forbidden)
    policy = layout_module.CompleteLayoutAllocator(
        CompleteLayoutScores(), reconcile_counts=True, milp_free_reconcile=True)
    requested = np.array([2, 1])
    counts, layout, info = policy._reconcile_counts(
        np.array([1.0, 1.0]), np.array([0.6, 0.7]), requested)
    assert np.array_equal(counts, np.array([1, 1]))
    assert np.array_equal(layout.sum(axis=0), counts)
    assert np.all(layout @ np.array([0.6, 0.7]) <= 1.0 + 1e-8)
    assert info['reduced'] == [1, 0]
    assert info['milp_called'] is False
    assert info['matrix_build_s'] == info['milp_s'] == 0.0


def test_four_function_order_search_and_one_move_repair_pack_exact_counts():
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    # Largest-first best-fit fails on this heterogeneous 8-node layout.
    # Permuting function order and allowing one deterministic relocation finds
    # a valid full-count arrangement without invoking a solver.
    capacity = np.array([2.5, 2.25, 2.5, 1.25, 1.0, 3.0, 3.0, 2.5])
    weights = np.array([0.75, 0.5, 1.0, 0.6])
    requested = np.array([8, 8, 6, 3])
    packed = CompleteLayoutAllocator._pack_requested_direct(
        capacity, weights, requested)
    assert packed is not None
    layout, method = packed
    assert method.startswith('best-fit-order-search')
    assert np.array_equal(layout.sum(axis=0), requested)
    assert np.all(layout @ weights <= capacity + 1e-8)


def test_four_function_node_patterns_return_a_feasible_full_layout():
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    capacity = np.array([2.5, 2.25, 2.5, 1.25, 1.0, 3.0, 3.0, 2.5])
    weights = np.array([0.75, 0.5, 1.0, 0.6])
    requested = np.array([8, 8, 6, 3])
    layout = CompleteLayoutAllocator._pack_four_function_patterns(
        capacity, weights, requested)
    assert layout is not None
    assert np.array_equal(layout.sum(axis=0), requested)
    assert np.all(layout @ weights <= capacity + 1e-8)


def test_deterministic_count_reconciliation_repeats_across_fresh_policies():
    import torch
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    capacity = np.array([1.0, 1.0, 1.0])
    weights = np.array([0.6, 0.7])
    requested = np.array([2, 2])
    outcomes = []
    for _ in range(3):
        policy = CompleteLayoutAllocator(torch.nn.Identity(), reconcile_counts=True,
                                         deterministic_reconcile=True)
        counts, layout, info = policy._reconcile_counts(capacity, weights, requested)
        assert info['solver_status'] == 0
        assert info['deterministic'] is True
        assert np.array_equal(counts, layout.sum(axis=0))
        assert np.all(layout @ weights <= capacity + 1e-9)
        outcomes.append((counts.copy(), layout.copy()))
    for counts, layout in outcomes[1:]:
        assert np.array_equal(counts, outcomes[0][0])
        assert np.array_equal(layout, outcomes[0][1])


def test_cached_reconciliation_structure_preserves_exact_solution():
    from types import SimpleNamespace
    from dfps.hsp import CompleteLayoutScores
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    capacities = np.array([1.0, 1.0, 1.0])
    weights = np.array([0.6, 0.7])
    requested = np.array([2, 2])
    baseline = CompleteLayoutAllocator(CompleteLayoutScores(), reconcile_counts=True,
                                       deterministic_reconcile=True)
    cached = CompleteLayoutAllocator(CompleteLayoutScores(), reconcile_counts=True,
                                     deterministic_reconcile=True)
    setup_s = cached.prepare_reconciliation(SimpleNamespace(
        sc=SimpleNamespace(ecc=capacities, fw=weights)))
    assert setup_s >= 0
    expected = baseline._reconcile_counts(capacities, weights, requested)
    actual = cached._reconcile_counts(capacities, weights, requested)
    assert np.array_equal(actual[0], expected[0])
    assert np.array_equal(actual[1], expected[1])
    assert actual[2]['matrix_build_s'] == 0.0
    assert actual[2]['milp_s'] >= 0.0
    assert actual[2]['count_cache_hit'] is False
    again = cached._reconcile_counts(capacities, weights, requested)
    assert again[2]['count_cache_hit'] is True
    assert np.array_equal(again[0], expected[0])
    assert np.array_equal(again[1], expected[1])


def test_queue_relief_prioritizes_backlog_and_diminishes_with_replicas():
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    relief = CompleteLayoutAllocator._queue_relief(np.array([12.0, 4.0, 0.0]),
                                                    np.array([1.0, 1.0, 1.0]))
    assert relief[0] == 1.0 and relief[2] == 0.0
    more_replicas = CompleteLayoutAllocator._queue_relief(np.array([12.0, 4.0, 0.0]),
                                                          np.array([3.0, 1.0, 1.0]))
    assert more_replicas[0] < 1.0


def test_global_repair_budget_is_shared_across_attempts():
    import torch
    from testbed.diag.hsp_complete_layout import CompleteLayoutAllocator

    policy = CompleteLayoutAllocator(torch.nn.Identity(), repair_state_budget=500,
                                     global_repair_budget=True)
    assert policy._repair_budget_remaining(0) == 500
    assert policy._repair_budget_remaining(320) == 180
    assert policy._repair_budget_remaining(500) == 0
    assert policy._repair_budget_remaining(900) == 0
