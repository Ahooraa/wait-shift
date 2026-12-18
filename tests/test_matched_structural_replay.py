import numpy as np

from testbed.diag import matched_structural_replay as study


def test_structural_scores_use_layout_and_past_state():
    obs = {
        "functions": [[1], [1]], "queues": [[2, 0], [0, 0]],
        "node_to_machine": [0, 1],
        "workflows": [{"functions": [0, 1], "edges": [[0, 1, 4]]}],
    }
    colocated = study.structural(obs, np.array([[1, 1], [0, 0]]))
    separate = study.structural(obs, np.array([[1, 0], [0, 1]]))
    assert colocated["host_mismatch"] == 0
    assert separate["host_mismatch"] == 4
    assert colocated["host_uncovered"] == 0
    assert separate["host_uncovered"] == 4
    assert colocated["downstream_pressure"] == separate["downstream_pressure"] == 0
    assert colocated["queue_pressure"] > 0


def test_captured_controls_and_cohorts_match():
    reg = study.verify()
    for state in reg["states"]:
        seed = state["window"]["seed"]
        ref = study.source.read(study.source.SOURCE / f"banks/s{seed}.json")["records"][0]
        records = study.source.read(study.OUT / f"s{seed}.json")["records"]
        assert len(records) == 4
        assert records[0]["p99_s"] == ref["p99_s"]
        assert records[0]["metrics"]["event_hash"] == ref["event_hash"]
        assert all(r["hashes"] == ref["hashes"] for r in records)
        assert all(r["metrics"]["n_unfinished"] == 0 for r in records)
