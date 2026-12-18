"""Fixed one-exchange placement headroom study on fresh synthetic traces."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
from pathlib import Path
import time

import numpy as np
from testbed import controller_check
from testbed.diag.capacity_aware_validation import (
    APPS, DECISION, DURATION, PROFILE, Router, WARMUP, digest, scenario,
)

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'results/host-network/capacity-aware-placement-budget-v1'
PROTOCOL = ROOT / 'knowledge/synthesis/capacity-aware-placement-budget-study.md'
SEEDS = tuple(range(41101, 41107))
ARMS = ('keep', 'candidate1', 'candidate2', 'candidate3')
MAX_CANDIDATES = 3


def features(sim, layout):
    """Decision-time, layout-derived transfer and capacity features."""
    y = np.asarray(layout, dtype=int)
    counts = y.sum(axis=0)
    if np.any(counts <= 0):
        raise ValueError('each function must retain at least one replica')
    share = y / counts
    h = np.asarray(sim.net.h, dtype=float)
    node_cross = np.ones_like(h) - np.eye(len(h))
    edge_host = 0.0
    edge_node = 0.0
    for wf in sim.sc.workflows:
        for (src, dst), volume in wf.ss.items():
            f, g = int(wf.ft[src]), int(wf.ft[dst])
            edge_host += float(volume) * float(share[:, f] @ h @ share[:, g])
            edge_node += float(volume) * float(share[:, f] @ node_cross @ share[:, g])
    util = (y @ np.asarray(sim.sc.fw, dtype=float)) / np.asarray(sim.sc.ecc, dtype=float)
    return dict(host_transfer=edge_host, node_transfer=edge_node,
                max_capacity_util=float(np.max(util)))


def enumerate_exchanges(sim, target):
    """All feasible, count-preserving single exchanges from F7's target."""
    x = np.asarray(target, dtype=int)
    weights = np.asarray(sim.sc.fw, dtype=float)
    capacity = np.asarray(sim.sc.ecc, dtype=float)
    base_counts = x.sum(axis=0)
    pool = {}
    for a in range(sim.N):
        for b in range(a + 1, sim.N):
            for f in np.flatnonzero(x[a]):
                for g in np.flatnonzero(x[b]):
                    if f == g:
                        continue
                    y = x.copy()
                    y[a, f] -= 1
                    y[b, g] -= 1
                    y[a, g] += 1
                    y[b, f] += 1
                    if np.any(y < 0):
                        continue
                    if not np.array_equal(y.sum(axis=0), base_counts):
                        continue
                    if np.any(y @ weights > capacity + 1e-8):
                        continue
                    if np.any((base_counts > 0) & (y.sum(axis=0) == 0)):
                        continue
                    if int(np.abs(y - x).sum()) != 4:
                        continue
                    pool[y.tobytes()] = y
    return list(pool.values())


def choose_candidates(sim, target):
    pool = enumerate_exchanges(sim, target)
    scored = [(features(sim, y), y) for y in pool]
    objectives = ('host_transfer', 'node_transfer', 'max_capacity_util')
    chosen = []
    families = []
    for objective in objectives:
        ordered = sorted(scored, key=lambda item: (item[0][objective], item[1].tobytes()))
        for _, y in ordered:
            if all(not np.array_equal(y, old) for old in chosen):
                chosen.append(y)
                families.append(objective)
                break
    # If two objective minima coincide, fill remaining slots with the most
    # structurally distinct feasible layout, then the stable matrix tie-break.
    while len(chosen) < min(MAX_CANDIDATES, len(pool)):
        remaining = [y for y in pool if all(not np.array_equal(y, old) for old in chosen)]
        if not remaining:
            break
        def distance(y):
            return min(int(np.abs(y - old).sum()) for old in chosen)
        chosen.append(sorted(remaining, key=lambda y: (-distance(y), y.tobytes()))[0])
        families.append('diverse_fill')
    return chosen, families, len(pool)


def rank_sum_choice(sim, target, candidates):
    layouts = [np.asarray(target, dtype=int), *[np.asarray(y, dtype=int) for y in candidates]]
    keys = ('host_transfer', 'node_transfer', 'max_capacity_util')
    vals = [features(sim, y) for y in layouts]
    ranks = []
    for key in keys:
        order = sorted(range(len(layouts)), key=lambda i: (vals[i][key], i))
        rank = [0] * len(layouts)
        for position, i in enumerate(order):
            rank[i] = position
        ranks.append(rank)
    totals = [sum(rank[i] for rank in ranks) for i in range(len(layouts))]
    # The keep action has index zero and wins ties.
    return min(range(len(layouts)), key=lambda i: (totals[i], i)), totals, vals


def run(app, seed, arm, stamp, expected=None):
    sc, sampler, initial, load = scenario(app, seed)
    draws = []

    class Keyed:
        def for_run(self, f, request, task):
            value = float(sampler.for_run(f, request, task))
            draws.append((int(f), int(request), int(task), value))
            return value

    build, _, _ = controller_check.systems('frozen7')
    sim, adj = build(sc, initial, seed, warmup=WARMUP, duration=DURATION,
                     exec_sampler=Keyed(), record_requests=True)
    sim.track_res = True
    router = Router(sim, enabled=True)
    count = 0
    record = {}
    applied = [False]

    def capture(current_sim, current, target, wf_rate, fn_rate, actions):
        nonlocal count
        count += 1
        if count != DECISION:
            return
        candidates, families, neighborhood = choose_candidates(current_sim, target)
        scorer_index, score_ranks, all_features = rank_sum_choice(current_sim, target, candidates)
        record.update(time=float(current_sim.now), prefix=current_sim._hash.hexdigest(),
                      current=digest(np.asarray(current, dtype=int).tolist()),
                      target=digest(np.asarray(target, dtype=int).tolist()),
                      candidate_hashes=[digest(y.tolist()) for y in candidates],
                      candidate_families=families,
                      candidate_count=len(candidates), neighborhood_size=neighborhood,
                      candidate_features=[features(current_sim, y) for y in candidates],
                      keep_features=features(current_sim, target),
                      scorer_index=scorer_index, scorer_rank_sums=score_ranks,
                      all_action_features=all_features)
        if expected is not None:
            for key in ('prefix', 'current', 'target', 'candidate_hashes', 'candidate_count'):
                assert record[key] == expected[key], (app, seed, arm, key)

    def placement(current_sim, target):
        if count != DECISION or arm == 'keep':
            return target
        idx = ARMS.index(arm) - 1
        if idx < len(record.get('candidate_hashes', [])):
            candidate = choose_candidates(current_sim, target)[0][idx]
            applied[0] = True
            return candidate
        return target

    adj.placement_recorder = capture
    adj.placement_policy = placement
    wall0, cpu0 = time.perf_counter(), time.process_time()
    result = sim.run()
    sim.check_invariants()
    assert count >= DECISION and not router.pending and not any(router.assigned.values())
    assert result['n_arrived'] == result['n_completed'] > 0 and result['n_unfinished'] == 0
    req = sorted((int(r), float(t)) for r, t, _, _ in sim.request_log)
    assert len(req) == result['n_completed']
    draws.sort(key=lambda z: (z[1], z[2], z[0]))
    pairing = dict(arrivals=digest(sc.arrivals), initial=digest(initial.tolist()),
                   draws=digest(draws), cohort=digest(req))
    metrics = {k: result[k] for k in ('n_arrived', 'n_completed', 'n_unfinished',
                                      'p99_makespan', 'avg_makespan', 'n_moved',
                                      'cold_starts', 'event_hash')}
    metrics['cross_host_mb_per_completion'] = float(getattr(sim, '_tr_cross_host_mb', 0)) / len(req)
    return dict(stamp=stamp, app=app, seed=seed, arm=arm, load=load, applied=applied[0],
                metrics=metrics, decision=record, pairing=pairing,
                router_changes=router.changes, join_tasks=router.plans,
                wall_s=time.perf_counter()-wall0, cpu_s=time.process_time()-cpu0)


def frozen_files():
    names = (
        'dfps/sim.py', 'dfps/o3s.py', 'dfps/dispatchers.py', 'dfps/root_routing.py',
        'dfps/network.py', 'dfps/solution.py', 'dfps/traces.py',
        'testbed/sebs_scenario.py', 'testbed/sebs_profiles.json',
        'testbed/frozen_live.py', 'testbed/controller_check.py',
        'testbed/network_profiles/host1-lan-120.json',
        'testbed/diag/capacity_aware_validation.py',
        'testbed/diag/capacity_aware_placement_budget.py',
        'tests/test_capacity_aware_placement_budget.py',
    )
    return [PROTOCOL, *[ROOT / name for name in names]]


def freeze():
    if OUT.exists():
        raise FileExistsError(OUT)
    OUT.mkdir(parents=True)
    hashes = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in frozen_files()}
    save(OUT / 'freeze.json', dict(files=hashes, apps=list(APPS), seeds=list(SEEDS),
                                   arms=list(ARMS), max_candidates=MAX_CANDIDATES))


def verify():
    freeze_path = OUT / 'freeze.json'
    manifest = json.loads(freeze_path.read_text())
    current = {str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
               for path in frozen_files()}
    freeze_hash = hashlib.sha256(freeze_path.read_bytes()).hexdigest()
    repair_path = OUT / 'runner-repair.json'
    if repair_path.exists():
        repair = json.loads(repair_path.read_text())
        assert repair['parent_freeze_sha256'] == freeze_hash
        expected = dict(manifest['files'])
        expected[repair['changed_file']] = repair['repaired_sha256']
        assert current == expected
    else:
        assert current == manifest['files']
    return freeze_hash


def save(path, data):
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)


def job(app, seed, arm, stamp):
    path = OUT / f'{app}.s{seed}.{arm}.json'
    if path.exists():
        data = json.loads(path.read_text())
        assert data['stamp'] == stamp
        return path.name
    expected = None
    if arm != 'keep':
        base_path = OUT / f'{app}.s{seed}.keep.json'
        expected = json.loads(base_path.read_text())['decision']
    result = run(app, seed, arm, stamp, expected)
    save(path, result)
    return path.name


def report():
    stamp = verify()
    rows = []
    for app in APPS:
        for seed in SEEDS:
            data = {arm: json.loads((OUT / f'{app}.s{seed}.{arm}.json').read_text())
                    for arm in ARMS}
            keep = data['keep']
            base = keep['metrics']['p99_makespan']
            assert all(item['stamp'] == stamp for item in data.values())
            assert all(item['pairing'] == keep['pairing'] for item in data.values())
            assert all(item['metrics']['n_completed'] == keep['metrics']['n_completed']
                       for item in data.values())
            for arm in ARMS[1:]:
                assert data[arm]['decision']['prefix'] == keep['decision']['prefix']
                assert data[arm]['decision']['candidate_hashes'] == keep['decision']['candidate_hashes']
            values = [base] + [data[arm]['metrics']['p99_makespan']
                               if data[arm]['applied'] else base for arm in ARMS[1:]]
            best_index = min(range(len(values)), key=lambda i: (values[i], i))
            scorer_index = int(keep['decision']['scorer_index'])
            rows.append(dict(app=app, seed=seed, load=keep['load'], keep_p99=base,
                candidate_p99=values[1:], candidate_count=keep['decision']['candidate_count'],
                neighborhood_size=keep['decision']['neighborhood_size'],
                best_index=best_index, best_p99=values[best_index],
                best_gain_pct=100*(1-values[best_index]/base),
                scorer_index=scorer_index, scorer_p99=values[scorer_index],
                scorer_gain_pct=100*(1-values[scorer_index]/base),
                scorer_regression_pct=100*(values[scorer_index]/base-1),
                completed=keep['metrics']['n_completed'], moves=keep['metrics']['n_moved'],
                cross_host_mb_per_completion=keep['metrics']['cross_host_mb_per_completion'],
                pairing=keep['pairing']))
    summary = {}
    for app in APPS:
        group = [r for r in rows if r['app'] == app]
        ratios = [r['best_p99']/r['keep_p99'] for r in group]
        gm = (math.exp(sum(math.log(x) for x in ratios)/len(ratios))-1)*100
        material = [r for r in group if r['best_gain_pct'] >= 2.0]
        low = sum(r['best_gain_pct'] >= 2.0 for r in group if r['load'] < .65)
        high = sum(r['best_gain_pct'] >= 2.0 for r in group if r['load'] >= .65)
        capture = (sum(r['scorer_gain_pct'] >= 2.0 for r in material)/len(material)
                   if material else None)
        max_score_harm = max(r['scorer_regression_pct'] for r in group)
        summary[app] = dict(n=6, low_load_material_wins=low, high_load_material_wins=high,
            material_opportunity_states=len(material), best_of_bank_geometric_change_pct=gm,
            recurring_headroom_pass=(low >= 2 and high >= 2 and gm <= -2.0),
            simple_scorer_capture_rate=capture, simple_scorer_worst_regression_pct=max_score_harm,
            simple_scorer_pass=(capture is not None and capture >= .75 and max_score_harm <= 5.0),
            graphset_registration_eligible=(low >= 2 and high >= 2 and gm <= -2.0 and
                                             (capture is None or capture < .75 or max_score_harm > 5.0)))
    result = dict(stamp=stamp, summary=summary, per_trace=rows)
    save(OUT / 'report.json', result)
    print(json.dumps(summary, indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=('freeze', 'run', 'report'))
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    if args.stage == 'freeze':
        freeze()
        return
    stamp = verify()
    if args.stage == 'report':
        report()
        return
    for arms in (('keep',), ('candidate1', 'candidate2', 'candidate3')):
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            futures = [pool.submit(job, app, seed, arm, stamp)
                       for app in APPS for seed in SEEDS for arm in arms]
            for future in as_completed(futures):
                print(future.result(), flush=True)


if __name__ == '__main__':
    main()
