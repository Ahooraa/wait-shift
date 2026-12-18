"""Rank matched, previously replayed layouts without starting a simulator.

The simple forecast uses the existing progress propagator. Its past-only delay
buffer is reconstructed from observed readiness events and the verified
arrival stream. Selection and outcome reporting are separate commands.
"""
import argparse
from bisect import bisect_left
from collections import defaultdict, deque
import gzip
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from dfps.model import Workflow
from testbed.diag.host1_outcome_labels import make_scenario
from testbed.diag.placement_near_boundary import _source_window
from testbed.diag.readiness_forecast import simple_readiness_forecast

ROOT = Path(__file__).resolve().parents[2]
CAPTURE = ROOT / "output/data-analysis/placement-progress-parity"
BUNDLES = ROOT / "output/data-analysis/coverage-placement/stage4-candidates.json"
CELLS = ROOT / "output/data-analysis/coverage-placement/stage4/cells"
FREEZE = CELLS.parent / "freeze.json"
OUT = ROOT / "output/data-analysis/saved-readiness-layout-ranking-final"
APPS = ("660.map-reduce", "650.vid", "690.ml", "680.excamera")
MAX_RELOCATIONS = 2
HORIZON = 60.0
MIN_STORAGE_MB = 10 * 1024  # SeBS generator lower bound per node.


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def layout_hash(x):
    return hashlib.sha256(np.asarray(x, dtype=np.int64).tobytes()).hexdigest()


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if read(path) != obj:
            raise ValueError(f"Refusing to overwrite differing output {path}")
        return
    with path.open("x") as stream:
        json.dump(obj, stream, indent=2, allow_nan=False)
        stream.write("\n")


def past_observations(case, bank, events, now):
    """Reconstruct observable arrival history and the last 256 delays per task."""
    sc, _, _ = make_scenario(case["app"], case["seed"], case["demand"],
                             trace_window=_source_window(bank))
    encoded = json.dumps(sc.arrivals, separators=(",", ":")).encode()
    if hashlib.sha256(encoded).hexdigest() != bank["arrival_hash"]:
        raise ValueError("Reconstructed arrival stream differs from the saved bank")
    stop = bisect_left([a[0] for a in sc.arrivals], now)
    past = sc.arrivals[:stop]
    delays = defaultdict(lambda: deque(maxlen=256))
    for event in events:
        ready = float(event["ready_time"])
        if ready >= now:
            continue
        request = int(event["request_id"])
        if not 0 <= request < len(past):
            raise ValueError("Readiness event has no past arrival")
        arrival, workflow, _ = past[request]
        if workflow != int(event["workflow_id"]) or ready < arrival:
            raise ValueError("Invalid historical readiness event")
        delays[(workflow, int(event["task_id"]))].append(ready - arrival)
    return past, delays


def forecast_adapter(obs, snapshot, past, delays):
    """Reconstruct only the decision-time inputs used by the simple forecast."""
    workflows = []
    for i, w in enumerate(obs["workflows"]):
        edges = [(int(u), int(v)) for u, v, _ in w["edges"]]
        sizes = {(int(u), int(v)): float(s) for u, v, s in w["edges"]}
        workflows.append(Workflow.from_edges(i, len(w["functions"]), edges,
                         w["functions"], sizes, w["input_mb"]))
    if len(workflows) != 1:
        raise ValueError("This reconstruction requires a single workflow type")
    current = np.asarray(obs["current_layout"], dtype=int)
    queues = np.asarray(snapshot["queues"], dtype=int)
    replicas = np.asarray(snapshot["replicas_idle_busy_cold"], dtype=int)
    if not np.array_equal(queues, obs["queues"]) or replicas.shape != (*current.shape, 3):
        raise ValueError("Snapshot and bank disagree")
    now = float(snapshot["time_s"])
    if now != float(obs["time"]):
        raise ValueError("Snapshot time mismatch")
    # Reconstruct storage reservations for unfinished tasks from their plans.
    # The generator guarantees at least 10 GiB per node. Fail if that lower
    # bound cannot establish that the forecast's storage checks are inactive.
    storage = np.zeros(len(current))
    for req in snapshot["progress"]["requests"]:
        if req["plan"] is None:
            continue
        wf = workflows[int(req["workflow_id"])]
        done = {int(t) for t in req["completed"]}
        locations = {int(t): int(v["node"]) for field in ("queued", "running")
                     for t, v in req[field].items()}
        for task, node in enumerate(req["plan"]):
            if task not in done:
                storage[locations.get(task, int(node))] += wf.input_total(task)
    if storage.max() + max(w.input_size + sum(w.ss.values()) for w in workflows) >= MIN_STORAGE_MB:
        raise ValueError("Cannot verify nonbinding storage from saved snapshot")
    net = obs["network"]
    hops = np.asarray(net["hops"], dtype=float)
    def stt(size, src, dst):
        return float(hops[src, dst] * (float(net["propagation_s"]) +
                                        size / float(net["bandwidth_mb_s"])))
    history = np.asarray(obs["arrival_history_4s"], dtype=int)
    origins = np.bincount([int(a[2]) for a in past if a[0] >= now - min(30., now)],
                          minlength=len(current))
    if not np.array_equal(origins, history.sum(axis=0)):
        raise ValueError("Past arrivals disagree with recorded origin history")
    fn = np.asarray(obs["functions"], dtype=float)
    sim = SimpleNamespace(now=now, N=len(current), F=current.shape[1], cnt=current.T,
                          queue=[[range(int(q)) for q in row] for row in queues],
                          _late_idle=replicas[:, :, 0].tolist(),
                          exec_time=fn[:, 0], storage_used=storage,
                          esc=np.full(len(current), MIN_STORAGE_MB),
                          net=SimpleNamespace(stt=stt, hosts=np.asarray(obs["node_to_machine"])),
                          sc=SimpleNamespace(workflows=workflows),
                          adjuster=SimpleNamespace(past_arrivals=lambda _: [
                              a for a in past if a[0] >= now - min(30., now)]))
    observer = SimpleNamespace(snapshot=lambda _: snapshot["progress"], ready_delays=delays)
    rates = np.asarray([w["rate"] for w in obs["workflows"]], dtype=float)
    if not np.isclose(rates[0], history.sum() / min(30., now), rtol=0, atol=1e-8):
        raise ValueError("Recorded F7 rate disagrees with past arrival counts")
    return simple_readiness_forecast(sim, observer, rates, HORIZON)["node_bins"].sum(0)


def costs(layouts, demand, mean, cold, current):
    """Same queue-work proxy and startup cost for both forecast sources."""
    x = np.asarray(layouts, dtype=float)
    return ((demand[None] * mean[None, None, :] / (x + 1.)).sum((1, 2))
            + (np.maximum(x - current[None], 0) * cold[None, None, :]).sum((1, 2)))


def pick(values, keys, native):
    return min(range(len(keys)), key=lambda i: (round(float(values[i]), 10),
                                                keys[i] != native, keys[i]))


def rank():
    bundles = read(BUNDLES)
    ranked = []
    for app in APPS:
        check = read(CAPTURE / f"{app}.json")
        if not all(check["checks"].values()):
            raise ValueError("Failed native capture parity")
        capture = CAPTURE / f"{app}.json.gz"
        if sha(capture) != check["capture_sha256"]:
            raise ValueError("Capture hash changed")
        case = check["case"]
        bundle = next(b for b in bundles if b["case"]["path"] == case["path"])
        bank_path = ROOT / case["path"]
        if sha(bank_path) != bundle["source_sha256"]:
            raise ValueError("Bank hash changed")
        bank = read(bank_path)["bank"]
        if bank["provenance"]["split"] != "training":
            raise ValueError("Only consumed training states are allowed")
        obs = bank["observation"]
        current, target = np.asarray(bank["current"]), np.asarray(bank["target"])
        if not np.array_equal(current, target):
            raise ValueError("This saved comparison expects unchanged F7 layouts")
        with gzip.open(capture, "rt") as stream:
            data = json.load(stream)
        snapshot = data["decisions"][0]
        past, delays = past_observations(case, bank, data["readiness_events"], snapshot["time_s"])
        simple = forecast_adapter(obs, snapshot, past, delays)
        from testbed.diag.forecast_headroom_signals import hindsight_ready_forecast
        hindsight = hindsight_ready_forecast(data["readiness_events"], snapshot["time_s"],
                                             HORIZON, *current.shape)
        q = np.asarray(obs["queues"], dtype=float)
        fn = np.asarray(obs["functions"], dtype=float)
        capacity = np.asarray(obs["capacity"], dtype=float)
        layouts, keys = [], []
        native = layout_hash(target)
        for x in [target, *map(np.asarray, bundle["layouts"])]:
            key = layout_hash(x)
            if key in keys:
                continue
            if (not np.array_equal(x.sum(0), target.sum(0)) or (x < 0).any()
                    or (x @ fn[:, 2] > capacity + 1e-8).any()):
                raise ValueError("Infeasible candidate")
            relocations = int(np.maximum(x - target, 0).sum())
            if relocations <= MAX_RELOCATIONS:
                layouts.append(x)
                keys.append(key)
        a = costs(layouts, simple + q, fn[:, 0], fn[:, 1], current)
        b = costs(layouts, hindsight + q, fn[:, 0], fn[:, 1], current)
        ia, ib = pick(a, keys, native), pick(b, keys, native)
        ranked.append(dict(case=case, capture_sha256=sha(capture), bank_sha256=sha(bank_path),
                           native=native, simple=keys[ia], hindsight=keys[ib],
                           historical_delay_groups=len(delays),
                           simple_forecast_total=float(simple.sum()),
                           hindsight_forecast_total=float(hindsight.sum()),
                           candidates=[dict(layout_sha256=k, relocations=int(np.maximum(x-target, 0).sum()),
                                            simple_cost=float(sa), hindsight_cost=float(sb))
                                       for k, x, sa, sb in zip(keys, layouts, a, b)]))
    write(OUT / "rankings.json", dict(scope="Exploratory four consumed states",
          max_relocations=MAX_RELOCATIONS, horizon_s=HORIZON,
          bundles_sha256=sha(BUNDLES), stage4_freeze_sha256=sha(FREEZE),
          script_sha256=sha(Path(__file__)), rows=ranked))


def evaluate():
    ranking = read(OUT / "rankings.json")
    if (ranking["bundles_sha256"] != sha(BUNDLES) or ranking["stage4_freeze_sha256"] != sha(FREEZE)
            or ranking["script_sha256"] != sha(Path(__file__))):
        raise ValueError("Ranking inputs changed")
    results = []
    for r in ranking["rows"]:
        c = r["case"]
        freeze = sha(FREEZE)
        capture_check = read(CAPTURE / f"{c['app']}.json")
        if (r["capture_sha256"] != sha(CAPTURE / f"{c['app']}.json.gz")
                or r["bank_sha256"] != sha(ROOT / c["path"])
                or not all(capture_check["checks"].values())):
            raise ValueError("Saved capture or bank changed")
        metrics = {}
        reference = None
        candidates = {}
        for candidate in r["candidates"]:
            layout = candidate["layout_sha256"]
            path = CELLS / f"{c['app']}.s{c['seed']}.d{c['decision']}.{layout}.json"
            cell = read(path)
            if cell["freeze"] != freeze or cell["layout_sha256"] != layout or cell["case"] != c:
                raise ValueError("Mismatched saved cell")
            hashes = cell["hashes"]
            matching = (cell["initial_layout_sha256"], hashes["arrival_hash"], hashes["cohort_hash"],
                        hashes["service_draw_hash"], hashes["cohort_size"], hashes["service_draws"])
            if reference is None:
                reference = matching
            m = cell["metrics"]
            if (matching != reference or m["n_unfinished"] != 0
                    or m["n_arrived"] != m["n_completed"] or m["n_completed"] != hashes["cohort_size"]):
                raise ValueError("Saved branches do not match")
            if layout == r["native"]:
                native = capture_check["native"]
                if (m["event_hash"] != native["event_hash"] or m["p99_makespan"] != native["p99"]
                        or hashes != native["hashes"]):
                    raise ValueError("Native cell does not match the captured reference")
            candidates[layout] = dict(p99_s=m["p99_makespan"], moves=m["n_moved"],
                                      layout_sha256=layout)
        for key in ("native", "simple", "hindsight"):
            metrics[key] = candidates[r[key]].copy()
        base = metrics["native"]["p99_s"]
        for item in metrics.values():
            item["delta_pct_vs_f7"] = 100 * (item["p99_s"] / base - 1)
        best = min(candidates, key=lambda k: (candidates[k]["p99_s"], k != r["native"], k))
        for key in ("simple", "hindsight"):
            ordered = sorted(r["candidates"], key=lambda x: (
                round(x[key + "_cost"], 10), x["layout_sha256"] != r["native"], x["layout_sha256"]))
            metrics[key]["best_observed_p99_rank"] = min(
                i + 1 for i, x in enumerate(ordered)
                if abs(candidates[x["layout_sha256"]]["p99_s"] - candidates[best]["p99_s"]) < 1e-8)
        oracle = candidates[best].copy()
        oracle["delta_pct_vs_f7"] = 100 * (oracle["p99_s"] / base - 1)
        results.append(dict(case=c, candidate_count=len(r["candidates"]), metrics=metrics,
                            best_observed=oracle, matching_verified=True))
    write(OUT / "results.json", dict(rankings_sha256=sha(OUT / "rankings.json"),
          scope="One matched decision per consumed workload; F7 resumes afterwards", rows=results))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("rank", "evaluate"))
    args = parser.parse_args()
    (rank if args.phase == "rank" else evaluate)()
