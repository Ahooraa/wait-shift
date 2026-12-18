"""Benchmark exact past-only forecast scoring on paired F6 states."""
import copy
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import sys
from time import perf_counter

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from dfps.o3s import _score_clone, clone_scores
from testbed.diag.hsp_closed_loop import APPS, candidates, scenario, worker, write_report
from testbed.diag.hsp_explore import forecast
from testbed.sim_sweep import one


def original(sim, x, arrivals):
    h, adj = sim._hash, sim.adjuster
    sim._hash, sim.adjuster = None, None
    try:
        c = copy.deepcopy(sim, {id(sim.sc): sim.sc})
    finally:
        sim._hash, sim.adjuster = h, adj
    c.events = [e for e in c.events if not (e[2] == "arrive" and e[0] >= sim.now)]
    return _score_clone(c, x, 60, fc=arrivals)


def verify(app):
    rng = np.random.default_rng(6009)
    timings = []
    def record(sim, current, target, rates, *_):
        if sim.now not in (12, 432):
            return
        layouts = [x for _, x in candidates(sim, target, rng, rates)]
        arrivals = forecast(sim)
        events = sim.events
        previous = tuple(events)
        old_hash = sim._hash.copy().hexdigest()
        arms = {
            'original': lambda: [original(sim, x, arrivals) for x in layouts],
            'optimized': lambda: clone_scores(sim, layouts, 60, fc=arrivals),
        }
        scores, times = {}, {}
        for key in arms if sim.now == 12 else reversed(arms):
            start = perf_counter()
            scores[key] = arms[key]()
            times[key] = perf_counter() - start
        if scores['original'] != scores['optimized']:
            raise ValueError((app, sim.now, scores))
        if sim.events is not events or tuple(events) != previous or sim._hash.hexdigest() != old_hash:
            raise ValueError("Scoring changed the source simulator")
        row = dict(app=app, time=sim.now, candidates=len(layouts), seconds=times, scores=scores['original'])
        print(app, sim.now, len(layouts), times, flush=True)
        timings.append(row)
    result = one(scenario(app,209), placement_recorder=record)
    if len(timings) != 2:
        raise ValueError("Missing forecast banks")
    prior = Path('results/hsp-hybrid')/f'{app}.s209.f6.json'
    if prior.exists() and result['event_hash'] != json.loads(prior.read_text())['event_hash']:
        raise ValueError("F6 event hash changed")
    return timings


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as pool:
        work = [pool.submit(worker, verify, app) for app in APPS]
        rows = [r for task in as_completed(work) for r in task.result()]
    path = Path('results/hsp-forecast-speed')
    path.mkdir(exist_ok=True)
    write_report(path/'report.json',rows)
