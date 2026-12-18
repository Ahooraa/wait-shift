from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from dfps.sim import IDLE
from testbed.diag import f7_paired_location_replay as paired


def _snapshot(n_nodes=2, n_functions=2, donor_counts=(2, 1)):
    queues = []
    containers = []
    upstream = np.zeros((n_nodes, n_functions), dtype=int)
    for node in range(n_nodes):
        per_fn = []
        queue_fn = []
        for fn in range(n_functions):
            per_fn.append([])
            queue_fn.append({"queued": 0, "busy": 0, "cold": 0, "idle": 0})
        donor = 0
        recipient = 1 if n_functions == 2 else 2
        if donor_counts[node] > 0:
            queue_fn[donor]["idle"] = 1
            per_fn[donor].append({"state": IDLE, "request": None, "final_function": donor})
        queue_fn[recipient]["queued"] = 2 - node
        queues.append(queue_fn)
        containers.append(per_fn)
    return {"donor_pressure_node_function": queues,
            "incoming_work": [],
            "unfinished_upstream_node_function": upstream.tolist(),
            "containers_node_function": containers,
            "node_to_host": list(range(n_nodes))}


def _sim(n_functions=2, capacity=(3.0, 3.0)):
    weights = np.ones(n_functions, dtype=float)
    return SimpleNamespace(N=2, F=n_functions, now=72.0,
                           sc=SimpleNamespace(fw=weights, ecc=np.asarray(capacity, dtype=float)))


def test_excamera_pair_has_two_feasible_singles_and_joint_layout():
    sim = _sim()
    layout = np.asarray([[2, 1], [1, 1]], dtype=int)
    paired._APP = "680.excamera"
    snap = _snapshot(donor_counts=(2, 1))
    with patch.object(paired.base, "state_snapshot", return_value=snap):
        selected, _audit = paired._pair_actions(sim, layout.copy(), layout, "scheduled_relayout")
    assert selected is not None
    singles, both, meta = selected
    assert [x["location"]["node"] for x in singles] == [0, 1]
    assert all(paired.layout_ok(x["layout_node_function"], sim) for x in singles)
    assert paired.layout_ok(both["layout_node_function"], sim)
    assert len(meta["locations"]) == 2
    assert int(np.asarray(both["layout_node_function"])[:, 0].sum()) == 1


def test_joint_conversion_rejected_if_it_removes_last_donor_replicas():
    sim = _sim(capacity=(3.0, 3.0))
    layout = np.asarray([[1, 1], [1, 1]], dtype=int)
    paired._APP = "680.excamera"
    snap = _snapshot(donor_counts=(1, 1))
    with patch.object(paired.base, "state_snapshot", return_value=snap):
        selected, audit = paired._pair_actions(sim, layout.copy(), layout, "scheduled_relayout")
    assert selected is None
    assert audit["eligible_pair"] is False


def test_mapreduce_selects_shuffle_as_the_common_recipient():
    sim = _sim(n_functions=3, capacity=(4.0, 3.0))
    layout = np.asarray([[2, 0, 1], [1, 1, 1]], dtype=int)
    paired._APP = "660.map-reduce"
    snap = _snapshot(n_functions=3, donor_counts=(2, 1))
    snap["donor_pressure_node_function"][0][2]["queued"] = 2
    snap["donor_pressure_node_function"][1][2]["queued"] = 1
    with patch.object(paired.base, "state_snapshot", return_value=snap):
        selected, _audit = paired._pair_actions(sim, layout.copy(), layout, "between_mover_tick")
    assert selected is not None
    singles, both, _meta = selected
    assert all(x["function"] == 2 for x in singles)
    assert both["function"] == 2
    assert paired.layout_ok(both["layout_node_function"], sim)
