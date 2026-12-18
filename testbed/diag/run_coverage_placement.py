"""Resumable Stage 4 replay of the frozen coverage-placement proposal.

Only the selected callback changes. The native run must reproduce the archived
reference before any alternatives are launched. No training is performed.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

import numpy as np

from dfps.block_sa_value import state_arrays, candidate_arrays
from dfps.coverage_placement import coverage_score, validate_layout
from testbed.diag import host1_outcome_labels as old
from testbed.diag.coverage_placement_preflight import ROOT, OUT, read, write, digest
from testbed.diag.placement_near_boundary import _track_context, _finish_hashes

DEST = OUT / 'stage4'
PROPOSAL = OUT / 'stage4-proposal-manifest.json'
FREEZE = DEST / 'freeze.json'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def layout_hash(x):
    return sha256(np.asarray(x, dtype=np.int64).tobytes()).hexdigest()


def verify_proposal():
    manifest = read(PROPOSAL)
    for section in ('files', 'source_files'):
        for name, h in manifest[section].items():
            require(digest(ROOT / name) == h, 'Changed input ' + name)
    return read(OUT / 'stage4-candidates.json')


def prepare():
    bundles = verify_proposal()
    cases = []
    for b in bundles:
        case = b['case']
        bank = read(ROOT / case['path'])['bank']
        require(bank['provenance']['split'] == 'training' and
                int(bank['provenance']['trace_row']) == case['trace_row'] and
                bank['decision_number'] == case['decision'], 'Wrong source')
        state = state_arrays(bank['observation'])
        _, _, cap, fn = state[:4]
        counts = np.asarray(b['counts'], int)
        native = np.asarray(bank['target'], int)
        layouts = np.asarray(b['layouts'], int)
        anchor = np.asarray(b['anchor'], int)
        require(validate_layout(native, counts, fn[:, 2], cap) and
                validate_layout(anchor, counts, fn[:, 2], cap) and
                all(validate_layout(x, counts, fn[:, 2], cap) for x in layouts),
                'Invalid capacity or counts')
        require(len(layouts) == len(b['original_indices']) and
                len({layout_hash(x) for x in layouts}) == len(layouts), 'Duplicate picks')
        require(np.array_equal(layouts[0], anchor) and b['original_indices'][0] == 0,
                'Missing anchor')
        scores = coverage_score(state, layouts, anchor)
        require(np.allclose(scores, b['scores'], rtol=0, atol=1e-12), 'Score changed')
        _, linear = candidate_arrays(state, layouts)
        simple = linear[:, 5] + linear[:, 2] / 120.
        simple_pos = int(simple.argmin())
        coverage_pos = int(scores.argmin())
        require(b['original_indices'][coverage_pos] == b['choice'], 'Choice changed')
        # Generator included the global simple minimum unless it tied an earlier
        # pick. Verify against the full deterministic bank during preflight.
        from dfps.coverage_placement import generate
        generated, _ = generate(state, anchor, seed=0)
        require(all(np.array_equal(generated[i], x)
                    for i, x in zip(b['original_indices'], layouts, strict=True)),
                'Candidate regeneration differs')
        _, full = candidate_arrays(state, generated)
        full_simple = full[:, 5] + full[:, 2] / 120.
        require(abs(simple[simple_pos] - full_simple.min()) <= 1e-10,
                'Simple comparator absent from selected bank')
        # A native layout can coincide with a candidate. Replay it once.
        unique = {layout_hash(native): native.tolist()}
        for x in layouts:
            unique.setdefault(layout_hash(x), x.tolist())
        cases.append(dict(case=case, counts=counts.tolist(), native=layout_hash(native),
                          layouts=unique, picks=[layout_hash(x) for x in layouts],
                          anchor=layout_hash(anchor), simple=layout_hash(layouts[simple_pos]),
                          coverage=layout_hash(layouts[coverage_pos]),
                          scores={layout_hash(x):dict(simple=float(s), coverage=float(c))
                                  for x,s,c in zip(layouts, simple, scores, strict=True)}))
    require(len(cases) == 29 and sum(len(c['layouts']) for c in cases) == 352,
            'Unexpected frozen scope')
    files = [Path(__file__).resolve(), PROPOSAL, ROOT/'testbed/diag/host1_outcome_labels.py',
             ROOT/'testbed/diag/placement_near_boundary.py', ROOT/'dfps/sim.py',
             ROOT/'dfps/o3s.py', ROOT/'dfps/block_sa_value.py',
             ROOT/'testbed/diag/independent_placement.py', ROOT/'testbed/sebs_scenario.py']
    spec = dict(cases=cases, files={str(p.relative_to(ROOT)):digest(p) for p in files},
                scope='29 consumed development states; 352 distinct branches; no training',
                gate='For each full 8-state workload, >=3 states in >=2 pressure strata with an extra layout >=2% faster than F7, simple and coverage. ML descriptive only (5 states).')
    if FREEZE.exists():
        require(read(FREEZE) == spec, 'Existing run freeze differs')
    else:
        write(FREEZE, spec)
    return spec


def verify():
    verify_proposal()
    spec = read(FREEZE)
    for name, h in spec['files'].items():
        require(digest(ROOT / name) == h, 'Run code changed ' + name)
    return spec


def result_path(c, key):
    a = c['case']
    return DEST/'cells'/f"{a['app']}.s{a['seed']}.d{a['decision']}.{key}.json"


def run_cell(c, key):
    out = result_path(c, key)
    freeze_hash = digest(FREEZE)
    if out.exists():
        r = read(out)
        require(r['freeze'] == freeze_hash and r['layout_sha256'] == key, 'Stale cell')
        return
    case = c['case']
    app, seed, demand = (case[k] for k in ('app','seed','demand'))
    data = read(ROOT / case['path'])
    bank = data['bank']
    x = np.asarray(c['layouts'][key], dtype=np.int64)
    require(layout_hash(x) == key, 'Layout checksum mismatch')
    counts = np.asarray(c['counts'], int)
    _, _, make, init, sims, draws = _track_context(app, seed, demand, bank)
    applied, initial = [], []

    def tracked_make(*args, **kwargs):
        sc, sampler, start = make(*args, **kwargs)
        initial.append(layout_hash(start))
        return sc, sampler, start

    def tracked_init(a, s, level):
        sim, adj = init(a, s, level)
        decide = adj.decide
        def log_decide(state):
            changed = decide(state)
            applied.append((state.cnt.T.copy(), state.cnt.sum(axis=1).copy()))
            return changed
        adj.decide = log_decide
        return sim, adj

    def validate(layout, target, cur, weights, capacity):
        require(validate_layout(layout, counts, weights, capacity), 'Invalid applied layout')

    wall, cpu = time.perf_counter(), time.process_time()
    with patch.object(old, 'make_scenario', tracked_make), patch.object(old, 'init_sim', tracked_init):
        result = old.simulate_candidate(app, seed, demand, bank,
                    dict(id=0, layout=x.tolist()), layout_validator=validate)
    require(result['eligible_for_training'] and len(sims) == 1, 'Incomplete simulation')
    pos = case['decision'] - 1
    require(len(applied) > pos and np.array_equal(applied[pos][0], x) and
            np.array_equal(applied[pos][1], counts), 'Applied layout differs')
    hashes = _finish_hashes(sims[-1], draws)
    metrics = result['metrics']
    require(hashes['cohort_size'] == metrics['n_completed'] and
            metrics['n_unfinished'] == 0, 'Incomplete cohort')
    if key == c['native']:
        archived = data['outcomes'][0]
        for field in ('event_hash','n_arrived','n_completed','n_unfinished','avg_makespan',
                      'p50_makespan','p99_makespan','n_moved','cold_starts'):
            require(metrics[field] == archived['metrics'][field], 'Native parity failed: ' + field)
        require(hashes['cohort_hash'] == archived['completed_ids_sha256'], 'Native cohort mismatch')
    payload = dict(freeze=freeze_hash, case=case, layout_sha256=key, initial_layout_sha256=initial[0],
                   hashes=hashes, metrics=metrics, resources=result['resources'],
                   cpu_s=time.process_time()-cpu, wall_s=time.perf_counter()-wall)
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix('.tmp')
    temp.write_text(json.dumps(payload, allow_nan=False) + '\n')
    temp.replace(out)


def checked_cell(c, key):
    run_cell(c, key)
    return (c['case']['app'], c['case']['seed'], key[:8])


def run(workers, phase):
    spec = verify()
    cases = spec['cases']
    if phase == 'native':
        jobs = [(c, c['native']) for c in cases]
    else:
        for c in cases:
            require(result_path(c, c['native']).exists(), 'Native parity phase incomplete')
            require(read(result_path(c, c['native']))['freeze'] == digest(FREEZE), 'Stale native')
        jobs = [(c, k) for c in cases for k in c['layouts'] if k != c['native']]
    # Largest historical-cost workloads first to reduce the long final tail.
    order = {'690.ml':0, '660.map-reduce':1, '680.excamera':2, '650.vid':3}
    jobs.sort(key=lambda j: (order[j[0]['case']['app']], j[0]['case']['seed'], j[1]))
    pending = [(c,k) for c,k in jobs if not result_path(c,k).exists()]
    print(f'{phase}: {len(pending)} remaining of {len(jobs)} branches, {workers} workers', flush=True)
    start = time.perf_counter()
    if pending:
        pool = ProcessPoolExecutor(max_workers=workers)
        futures = {pool.submit(checked_cell,c,k):(c,k) for c,k in pending}
        try:
            for n, future in enumerate(as_completed(futures), 1):
                name = future.result()
                if n % 10 == 0 or n == len(pending):
                    print(phase, n, '/', len(pending), name, flush=True)
        except BaseException:
            for f in futures:
                f.cancel()
            pool.shutdown(wait=True, cancel_futures=True)
            raise
        else:
            pool.shutdown()
    print(phase, 'elapsed_s', round(time.perf_counter()-start, 2), flush=True)


def report():
    spec = verify()
    rows, cpu, wall = [], 0., 0.
    for c in spec['cases']:
        results = {k:read(result_path(c,k)) for k in c['layouts']}
        native = results[c['native']]
        for r in results.values():
            require(r['freeze'] == digest(FREEZE) and r['hashes'] == native['hashes'] and
                    r['initial_layout_sha256'] == native['initial_layout_sha256'] and
                    r['metrics']['n_completed'] == native['metrics']['n_completed'] and
                    r['metrics']['n_unfinished'] == 0, 'Unmatched branch')
            cpu += r['cpu_s']
            wall += r['wall_s']
        def p99(k):
            return results[k]['metrics']['p99_makespan']
        ref, simple, cov = map(p99, (c['native'], c['simple'], c['coverage']))
        extra = [k for k in c['picks'] if k not in
                 (c['native'], c['anchor'], c['simple'], c['coverage'])]
        best = min(extra, key=p99) if extra else None
        qualifies = best is not None and p99(best) <= .98*min(ref, simple, cov)
        rows.append(dict(**c['case'], f7_s=ref, simple_s=simple, coverage_s=cov,
                         best_extra_s=None if best is None else p99(best),
                         best_extra_hash=best, qualifies=bool(qualifies),
                         candidates=[dict(layout_sha256=k, p99_s=p99(k),
                             delta_vs_f7_pct=100*(p99(k)/ref-1),
                             moves=results[k]['metrics']['n_moved'],
                             cross_host_mb_per_completion=results[k]['resources']['cross_host_mb'] /
                                 results[k]['metrics']['n_completed']) for k in c['picks']],
                         native_moves=native['metrics']['n_moved']))
    summary = {}
    for app in sorted({r['app'] for r in rows}):
        rr = [r for r in rows if r['app'] == app]
        wins = [r for r in rr if r['qualifies']]
        strata = sorted({r['stratum'] for r in wins})
        summary[app] = dict(states=len(rr), qualifying=len(wins), strata=strata,
                            passes=None if len(rr) != 8 else len(wins)>=3 and len(strata)>=2)
    write(DEST/'report.json', dict(summary=summary, rows=rows, cpu_s=cpu,
          summed_branch_wall_s=wall, branches=sum(len(c['layouts']) for c in spec['cases']),
          interpretation='One-callback hindsight opportunity only; ML descriptive. No training.'))
    print(json.dumps(dict(summary=summary, cpu_hours=cpu/3600), indent=2), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stage', choices=('prepare','native','alternatives','report'))
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args()
    require(args.workers > 0, 'Positive worker count required')
    if args.stage == 'prepare':
        prepare()
        print('Frozen', FREEZE)
    elif args.stage == 'report':
        report()
    else:
        run(args.workers, args.stage)


if __name__ == '__main__':
    main()
