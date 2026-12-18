from collections import Counter
from types import SimpleNamespace

import numpy as np

from dfps.f7_router_compare import RouterComparisonSim, alternate_roots, select_node


class Network:
    def stt(self, size, source, dest):
        return 0.0 if source == dest else size / 10.0


def state():
    return SimpleNamespace(net=Network(), queue=[[[], []], [[], []]],
                           _late_idle=[[0, 0], [1, 0]],
                           exec_time=np.array([1.0, 1.0]), cnt=np.array([[1, 1], [0, 0]]))


def test_transfer_and_queue_rules_make_different_feasible_choices():
    sim = state()
    assert select_node(sim, 0, [0, 1], 0, 1.0, Counter(), 'transfer') == 0
    assert select_node(sim, 0, [0, 1], 0, 1.0, Counter(), 'queue') == 1


def test_late_binding_changes_only_single_parent_and_moves_reservation():
    sim = state()
    sim.router_rule = 'queue'
    sim.esc = np.array([10., 10.])
    sim.storage_used = np.array([1., 0.])
    sim.late_bind_ms, sim.router_ms = [], []
    request = SimpleNamespace(plan={1: 0, 2: 0})
    wf = SimpleNamespace(children={0: [1, 2]}, parents={1: [0], 2: [0, 3]},
                         ft={1: 0, 2: 0}, ss={(0, 1): 1.0}, input_total=lambda _: 1.0)
    RouterComparisonSim._late_bind(sim, request, wf, 0, 0)
    assert request.plan == {1: 1, 2: 0}
    assert list(sim.storage_used) == [0., 1.]


def test_late_binding_does_not_select_a_node_without_storage():
    sim = state()
    sim.router_rule = 'queue'
    sim.esc = np.array([10., 0.])
    sim.storage_used = np.array([1., 0.])
    sim.late_bind_ms, sim.router_ms = [], []
    request = SimpleNamespace(plan={1: 0})
    wf = SimpleNamespace(children={0: [1]}, parents={1: [0]}, ft={1: 0},
                         ss={(0, 1): 1.0}, input_total=lambda _: 1.0)
    RouterComparisonSim._late_bind(sim, request, wf, 0, 0)
    assert request.plan[1] == 0


def test_root_reselection_preserves_nonroot_plan_and_respects_storage(monkeypatch):
    sim = state()
    sim.router_rule, sim.router_ms = 'queue', []
    sim.esc, sim.storage_used = np.array([10., 10.]), np.array([0., 9.5])
    wf = SimpleNamespace(roots=[0], ft={0: 0, 1: 0}, input_total=lambda _: 1.0)
    request = SimpleNamespace(wf=wf, origin=0)
    monkeypatch.setattr('dfps.f7_router_compare.queue_aware_roots', lambda *_: {0: 0, 1: 0})
    assert alternate_roots(sim, request) == {0: 0, 1: 0}
    sim.storage_used[1] = 0.0
    assert alternate_roots(sim, request) == {0: 1, 1: 0}
