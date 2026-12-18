"""Train and verify the offline placement imitation pilot."""
import argparse
import gzip
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np
import torch
from torch.nn import functional as F

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.hsp import PlacementModel
from testbed.diag.hsp_record import teacher_steps


def tensor(values):
    return torch.as_tensor(np.asarray(values), dtype=torch.float32)


def features(row):
    weights = np.array([f[2] for f in row["functions"]])
    layout, capacity = np.array(row["current_layout"]), np.array(row["capacity"])
    functions = np.c_[row["functions"], row["target_counts"]]
    capacity_left = capacity - layout @ weights
    nodes = np.c_[capacity, capacity_left, np.sum(row["queues"], axis=1)]
    relations = np.zeros((len(functions), len(functions)))
    for w in row["workflows"]:
        for start, end, size in w["edges"]:
            relations[w["functions"][start], w["functions"][end]] += size * w["rate"]
    cells = row["containers"]
    width = max(map(len, cells))
    tokens, padding = np.zeros((len(cells), width, 8)), np.ones((len(cells), width), dtype=bool)
    for k, cell in enumerate(cells):
        for j, (f, state, remaining, swap_to) in enumerate(cell):
            tokens[k, j] = [*functions[f, :3], *np.eye(3)[state], remaining, swap_to is not None]
            padding[k, j] = False
    return (tensor(np.log1p(functions)), tensor(np.log1p(np.maximum(nodes, 0))),
            torch.tensor(row["node_to_machine"]), tensor(row["network"]["hops"]),
            tensor(np.log1p(relations)), tensor(np.log1p(tokens)), torch.from_numpy(padding))



def candidate_features(row, candidates):
    """Encode observable history and complete feasible candidate layouts."""
    allowed = {"time", "node_to_machine", "network", "workflows", "functions", "capacity",
               "current_layout", "queues", "containers", "target_counts", "target_layout",
               "arrival_history_4s"}
    if set(row) != allowed:
        raise ValueError("Candidate input contains missing or unrecognized fields")
    if (set(row["network"]) != {"hops", "bandwidth_mb_s", "propagation_s"}
            or any(set(w) != {"functions", "edges", "input_mb", "rate"} for w in row["workflows"])):
        raise ValueError("Candidate input contains unrecognized network or workflow fields")
    history = np.asarray(row["arrival_history_4s"], dtype=float)
    current = np.asarray(row["current_layout"], dtype=float)
    target = np.asarray(row["target_layout"], dtype=float)
    capacity = np.asarray(row["capacity"], dtype=float)
    weights = np.asarray([f[2] for f in row["functions"]], dtype=float)
    layouts = np.asarray(candidates, dtype=float)
    if layouts.ndim == 2:
        layouts = layouts[None, :, :]
    if history.shape != (3, len(capacity)) or not np.isfinite(history).all() or (history < 0).any():
        raise ValueError("Expected three nonnegative arrival-history bins per node")
    if (layouts.ndim != 3 or layouts.shape[1:] != current.shape or len(layouts) == 0
            or not np.isfinite(layouts).all() or (layouts < 0).any()
            or not np.allclose(layouts, np.rint(layouts), rtol=0, atol=1e-9)):
        raise ValueError("Invalid candidate layouts")
    if not np.array_equal(np.rint(layouts.sum(axis=1)), np.broadcast_to(target.sum(axis=0), (len(layouts), target.shape[1]))):
        raise ValueError("Candidate function counts differ from F7 target")
    if (layouts @ weights > capacity[None, :] + 1e-9).any():
        raise ValueError("Candidate exceeds weighted node capacity")

    def signed_log(values):
        return np.sign(values) * np.log1p(np.abs(values))

    local = np.stack((np.log1p(layouts), signed_log(layouts - current[None, :, :]),
                      signed_log(layouts - target[None, :, :])), axis=-1)
    return features(row), tensor(np.log1p(history.T)), tensor(local)


def step_features(layout, f, weights, capacity, targets):
    free = capacity - layout @ weights
    return (np.log1p(max(0, targets[f] - layout[:, f].sum())),
            np.c_[np.log1p(np.maximum(0, free)), np.log1p(layout[:, f]), np.log1p(layout.sum(axis=1))])


def load(file):
    with gzip.open(file, "rt") as stream:
        rows = [json.loads(line) for line in stream]
    return [(row, features(row), labels(row)) for row in rows]


def labels(row):
    capacity, weights, targets = resources(row)
    functions, deltas, nodes, remaining, local, masks = [], [], [], [], [], []
    for delta, f, node, layout, mask in teacher_steps(row["current_layout"], row["actions"], weights, capacity):
        count, state = step_features(layout, f, weights, capacity, targets)
        functions.append(f)
        deltas.append(delta)
        nodes.append(node)
        remaining.append(count)
        local.append(state)
        masks.append(mask)
    if not nodes:
        return None
    return (torch.tensor(functions), tensor(deltas), tensor(remaining), tensor(local),
            torch.tensor(np.array(masks)), torch.tensor(nodes))


def resources(row):
    return (np.array(row["capacity"]), np.array([f[2] for f in row["functions"]]),
            np.array(row["target_counts"]))


def greedy(model, row, encoded):
    capacity, weights, targets = resources(row)
    layout = np.array(row["current_layout"])
    for delta, f, _ in row["actions"]:
        mask = capacity - layout @ weights >= weights[f] - 1e-9 if delta == 1 else layout[:, f] > 0
        if not mask.any():
            return np.array(row["target_layout"]), True
        count, state = step_features(layout, f, weights, capacity, targets)
        logits = model.logits(encoded, torch.tensor([f]), tensor([delta]), tensor([count]),
                              tensor(state[None]), torch.from_numpy(mask[None]))
        layout[int(logits.argmax()), f] += delta
    if not np.array_equal(layout.sum(axis=0), targets):
        return np.array(row["target_layout"]), True
    return layout, False


@torch.no_grad()
def evaluate(model, samples):
    model.eval()
    correct = total = exact = fallback = 0
    timings = []
    for row, state, packed in samples:
        start = perf_counter()
        encoded = model.encode(state)
        layout, used_fallback = greedy(model, row, encoded)
        timings.append(1000 * (perf_counter() - start))
        capacity, weights, targets = resources(row)
        if not (np.array_equal(layout.sum(axis=0), targets) and (layout >= 0).all()
                and (layout @ weights <= capacity + 1e-9).all()):
            raise RuntimeError("Infeasible decoded layout")
        fallback += used_fallback
        exact += not used_fallback and np.array_equal(layout, row["target_layout"])
        if packed is not None:
            *args, target = packed
            correct += int((model.logits(encoded, *args).argmax(dim=-1) == target).sum())
            total += len(target)
    return dict(actions=total, correct=correct, snapshots=len(samples), exact_without_fallback=exact,
                fallback=fallback, median_decode_ms=float(np.median(timings)))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dataset", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    torch.set_num_threads(1)
    torch.manual_seed(17)
    train, val = [load(args.dataset / f"650.vid.s{s}.n10.rho0.5.jsonl.gz") for s in (101, 201)]
    model = PlacementModel()
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
    initial_validation = evaluate(model, val)
    losses = []
    for _ in range(12):
        model.train()
        epoch = []
        for i in torch.randperm(len(train)).tolist():
            _, state, packed = train[i]
            if packed is None:
                continue
            *inputs, target = packed
            optimizer.zero_grad(set_to_none=True)
            loss = F.cross_entropy(model.logits(model.encode(state), *inputs), target)
            if not torch.isfinite(loss):
                raise RuntimeError("Non-finite imitation loss")
            loss.backward()
            optimizer.step()
            epoch.append(float(loss.detach()))
        losses.append(float(np.mean(epoch)))
    report = dict(loss=losses, initial_validation=initial_validation, train=evaluate(model, train),
                  validation=evaluate(model, val))
    args.out.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), args.out / "model.pt")
    (args.out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
