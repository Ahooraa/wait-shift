from copy import deepcopy
from types import SimpleNamespace

import numpy as np

from dfps.sim import Sim
from testbed.diag.f7_shuffle_route_aware import preview_late_bind, _route_choice_preview


class Workflow:
    children = {0: [2, 3]}
    parents = {0: [], 1: [], 2: [0], 3: [0]}
    ft = [0, 0, 1, 1]
    ss = {(0, 2): 0.4, (0, 3): 1.2}

    @staticmethod
    def input_total(task):
        return 0.5


class Request:
    def __init__(self):
        self.id = 19
        self.wf = Workflow()
        self.plan = {0: 0, 1: 0, 2: 0, 3: 0}


def fake_sim():
    sim = SimpleNamespace()
    sim.cnt = np.array([[1, 1, 1], [1, 1, 1]], dtype=np.int64)
    sim.esc = np.array([4.0, 4.0, 4.0])
    sim.storage_used = np.array([1.0, 0.0, 0.0])
    sim.queue = [[[], []] for _ in range(3)]
    sim.queue[1][1] = [object()]
    sim._late_idle = np.array([[0, 0], [0, 0], [0, 1]], dtype=np.int64)
    sim.exec_time = np.array([1.0, 2.0])
    sim.net = SimpleNamespace(stt=lambda size, src, dst: float(size) * abs(int(src) - int(dst)) * 0.1)
    sim.late_bind_ms = []
    return sim


def test_preview_matches_native_late_bind_with_sibling_offsets_and_is_pure():
    sim = fake_sim()
    req = Request()
    original_plan = dict(req.plan)
    original_storage = sim.storage_used.copy()
    preview = preview_late_bind(sim, req, 0, 0, 3)
    assert req.plan == original_plan
    assert np.array_equal(sim.storage_used, original_storage)

    req_native = Request()
    sim_native = fake_sim()
    Sim._late_bind(sim_native, req_native, req_native.wf, 0, 0)
    assert preview["destination"] == int(req_native.plan[3])
    assert preview["scores"]


def test_join_preview_uses_f7_arrival_plan_when_join_binding_is_disabled():
    req = Request()
    req.wf.parents = {0: [], 1: [], 2: [0, 1], 3: [0]}
    req.plan[2] = 1
    sim = fake_sim()
    sim.join_bind = False
    sim._active_workflow_tasks = {19: {"req": req, "assigned": {}}}
    running = {(19, 0): {"node": 0, "elapsed_s": 0.2}}
    choice = _route_choice_preview(sim, req, 2, running)
    assert choice["route_kind"] == "multi_parent_arrival_plan"
    assert choice["predicted_destination"] == 1


def test_join_preview_rejects_an_unregistered_active_join_binding_rule():
    req = Request()
    req.wf.parents = {0: [], 1: [], 2: [0, 1], 3: [0]}
    sim = fake_sim()
    sim.join_bind = True
    sim._active_workflow_tasks = {19: {"req": req, "assigned": {}}}
    running = {(19, 0): {"node": 0, "elapsed_s": 0.2}}
    try:
        _route_choice_preview(sim, req, 2, running)
    except RuntimeError as exc:
        assert "join_bind" in str(exc)
    else:
        raise AssertionError("unexpected join-binding configuration was accepted")
