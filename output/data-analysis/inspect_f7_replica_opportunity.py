"""Descriptive audit of consumed F7 replica-action captures. No simulator runs."""
import gzip
import json
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
CELLS = ROOT / "results/host-network/f7-replica-actions-v1/cells"
IDLE = 0


def load(path):
    with gzip.open(path, "rt") as stream:
        return json.load(stream)


def possible_exchanges(sample):
    """Screen for local queue relief using an idle donor and target layout counts."""
    state = sample["state"]
    counts = np.asarray(sample["f7_proposal_node_function"])
    weights = np.asarray(state["function_weights"])
    capacity = state["node_capacity"]
    incoming = {(f, k): n for f, k, n in state["incoming_work"]}
    options = []
    for k, row in enumerate(state["donor_pressure_node_function"]):
        for recipient, pressure in enumerate(row):
            if pressure["queued"] == 0 or pressure["idle"]:
                continue
            for donor, available in enumerate(row):
                if donor == recipient or not counts[k, donor] or counts[:, donor].sum() <= 1:
                    continue
                if available["queued"] or incoming.get((donor, k), 0):
                    continue
                instances = state["containers_node_function"][k][donor]
                if not any(i["state"] == IDLE and i["final_function"] == donor
                           and i["request"] is None for i in instances):
                    continue
                if counts[k] @ weights - weights[donor] + weights[recipient] <= capacity[k] + 1e-9:
                    options.append((k, recipient, donor))
    return options


def inspect(path):
    ref = load(path)
    base = np.asarray(sorted(ref["request_log"]))
    arrivals, durations = base[:, 1], base[:, 2]
    p99 = np.percentile(durations, 99)
    assert np.isclose(p99, ref["metrics"]["p99_makespan"])
    tail = durations >= p99
    covered = np.zeros(len(base), dtype=bool)
    states = []
    for index, sample in enumerate(ref["samples"]):
        state = sample["state"]
        when = state["time_s"]
        covered |= (arrivals >= when) & (arrivals < when + 60)
        queues = state["donor_pressure_node_function"]
        branches = []
        prefix = path.name.split(".capture.")[0]
        for branch_path in sorted(CELLS.glob(f"{prefix}.state{index}.remove*.json.gz")):
            branch = load(branch_path)
            runs = np.asarray(sorted(branch["request_log"]))
            assert np.array_equal(base[:, :2], runs[:, :2])
            assert len(np.unique(base[:, 0])) == len(base)
            alt = runs[:, 2]
            alt_tail = alt >= np.percentile(alt, 99)
            added = alt_tail & ~tail
            branches.append(dict(action=branch["action_id"], p99_s=np.percentile(alt, 99),
                                 original_tail_mean_delta_s=np.mean((alt - durations)[tail]),
                                 tail_entrants=int(added.sum()),
                                 entrants_mean_delta_s=np.mean((alt - durations)[added]) if added.any() else None))
        assert len(branches) == 2
        states.append(dict(time_s=when, exchanges=possible_exchanges(sample),
                           queues_per_function=[sum(row[f]["queued"] for row in queues)
                                                for f in range(len(queues[0]))], branches=branches))
    return dict(seed=ref["seed"], workflow=ref["app"], baseline_p99_s=p99, states=states,
                tail_count=int(tail.sum()), tail_covered=int((tail & covered).sum()),
                tail_arrival_range_s=[arrivals[tail].min(), arrivals[tail].max()])


if __name__ == "__main__":
    print(json.dumps([inspect(path) for path in sorted(CELLS.glob("*.capture.json.gz"))], indent=2))
