"""Exploratory decomposition of the frozen Stage 4 bank. No simulations or fits."""
from itertools import combinations

import numpy as np

from dfps.block_sa_value import state_arrays, candidate_arrays
from dfps.coverage_placement import generate, select_diverse, coverage_score, coverage_features
from dfps.solution import BUSY
from testbed.diag.coverage_placement_preflight import ROOT, OUT, read, write, digest
from testbed.diag.run_coverage_placement import FREEZE, layout_hash, require, result_path, verify


def feasible_swaps(anchor, weights, capacity):
    """All distinct exchanges of a single copy each of two functions."""
    used = anchor @ weights
    for i, j in combinations(range(len(anchor)), 2):
        for f in np.flatnonzero(anchor[i]):
            for g in np.flatnonzero(anchor[j]):
                change = weights[g] - weights[f]
                if f == g or used[i]+change > capacity[i]+1e-8 or used[j]-change > capacity[j]+1e-8:
                    continue
                y = anchor.copy()
                y[i,f] -= 1
                y[i,g] += 1
                y[j,g] -= 1
                y[j,f] += 1
                yield layout_hash(y)


def diagnose(c, freeze):
    case = c['case']
    source = read(ROOT / case['path'])
    obs = source['bank']['observation']
    state = state_arrays(obs)
    cur, q = state[:2]
    busy = np.zeros_like(cur, dtype=int)
    for i, tokens in enumerate(obs['containers']):
        for f, status, _, _ in tokens:
            busy[i, f] += status == BUSY
    x = {k: np.array(v) for k, v in c['layouts'].items()}
    keys = c['picks']
    native = c['native']
    anchor = x[c['anchor']]
    bank, ops = generate(state, anchor, seed=0)
    indices = select_diverse(state, bank, ops, anchor)
    require([layout_hash(bank[i]) for i in indices] == keys, 'Shortlist mismatch')
    scores = coverage_score(state, bank, anchor)
    _, linear = candidate_arrays(state, bank)
    simple = linear[:, 5] + linear[:, 2] / 120.
    cells = {k: read(result_path(c, k)) for k in x}
    ref = cells[native]
    def resource_delta(k, field):
        return cells[k]['resources'][field] - ref['resources'][field]
    for k, r in cells.items():
        require(layout_hash(x[k]) == k == r['layout_sha256'] and r['case'] == case
                and r['freeze'] == freeze and r['hashes'] == ref['hashes']
                and r['initial_layout_sha256'] == ref['initial_layout_sha256']
                and r['metrics']['n_completed'] == ref['metrics']['n_completed']
                and r['metrics']['n_unfinished'] == 0, 'Unmatched replay')
    require(ref['metrics']['event_hash'] == source['outcomes'][0]['metrics']['event_hash'],
            'Native control mismatch')
    for name, val in [('simple', simple), ('coverage', scores)]:
        require(np.allclose(val[indices], [c['scores'][k][name] for k in keys], atol=1e-10, rtol=0)
                and keys[int(val[indices].argmin())] == c[name], 'Scoring mismatch')
    t = {k: r['metrics']['p99_makespan'] for k, r in cells.items()}
    moves = {k: r['metrics']['n_moved'] for k, r in cells.items()}
    best = min(keys, key=t.get)
    wins = [k for k in keys if t[k] <= .98 * t[native]]
    harms = [k for k in keys if t[k] >= 1.02 * t[native]]
    swaps = set(feasible_swaps(anchor, state[3][:,2], state[2]))
    sampled = swaps.intersection(keys)
    # Compare layouts only inside the same state. Pair counts are dependent.
    pairs = [sorted(pair, key=t.get) for pair in combinations(keys, 2)
             if min(map(t.get, pair)) <= .98 * max(map(t.get, pair))]
    agreement = {}
    for name in ('simple', 'coverage'):
        gaps = [c['scores'][j][name] - c['scores'][i][name] for i, j in pairs]
        agreement[name] = dict(correct=sum(v > 1e-12 for v in gaps),
                               tied=sum(abs(v) <= 1e-12 for v in gaps),
                               winning_top3=bool(set(wins) & set(sorted(
                                   keys, key=lambda k: c['scores'][k][name])[:3])))
    adds = ((bank > anchor) & (q > 0)).any((1, 2))
    cuts = ((bank < anchor) & (q > 0)).any((1, 2))
    arms = {name: c[name] for name in ('native','anchor','simple','coverage')}
    arms['best'] = best
    def details(k):
        features = coverage_features(state, x[k], anchor)
        terms = dict(pressure=float(features['pressure'][0]),
                     node=float(2 * features['node_loss'][0]),
                     host=float(2 * features['host_loss'][0]),
                     traffic=float(features['cross'][0] / max(float(state[4].sum()), 1e-9)),
                     churn=float(.05 * features['churn'][0] / max(float(cur.sum()), 1.)))
        score = float(coverage_score(state, x[k], anchor)[0])
        require(abs(sum(terms.values()) - score) < 1e-10, 'Score decomposition changed')
        changes = [dict(node=int(i), function=int(f), before=int(cur[i,f]), after=int(x[k][i,f]),
                        busy=int(busy[i,f]), queued=int(q[i,f]))
                   for i, f in zip(*np.where(x[k] != cur))]
        return dict(p99_s=t[k], delta_pct=100*(t[k]/t[native]-1), moves=moves[k],
                    changes=changes, score=score, terms=terms,
                    actual_traffic_change_pct=100 * resource_delta(k,'cross_host_mb') /
                        ref['resources']['cross_host_mb'] if ref['resources']['cross_host_mb'] else None,
                    container_s_delta=resource_delta(k, 'provisioned_container_s'),
                    coverage_rank=1+sum(c['scores'][j]['coverage'] < c['scores'][k]['coverage']
                                        for j in keys) if k in keys else None)
    # The past-arrival recorder folds the older part of the 30s lookback
    # into bin 0. Check the total against the single workflow's sizing rate.
    history = np.sum(obs['arrival_history_4s'],axis=1)
    require(len(obs['workflows']) == 1 and
            abs(history.sum()-30*obs['workflows'][0]['rate']) < 1e-6, 'Unexpected history')
    return dict(**case, callback_s=obs['time'], generated=len(bank), selected=len(keys),
                feasible_swaps=len(swaps), generated_swaps=len(swaps.intersection(map(layout_hash,bank))),
                selected_swaps=len(sampled), swap_wins=len(sampled.intersection(wins)),
                swap_harms=len(sampled.intersection(harms)), best_is_swap=best in swaps,
                container_s_drift=sum(abs(resource_delta(k, 'provisioned_container_s')) > 1
                                      for k in keys),
                previous_bank_size=len(source['bank']['candidates']),
                native_equal_anchor=c['anchor']==native, anchor_unchanged=np.array_equal(anchor,cur),
                queue_total=int(q.sum()), busy_by_function=busy.sum(0).tolist(),
                current_by_function=cur.sum(0).astype(int).tolist(),
                past_counts_22s_4s_4s=history.tolist(),
                generated_add=int(adds.sum()), selected_add=int(adds[indices].sum()),
                generated_cut=int(cuts.sum()), selected_cut=int(cuts[indices].sum()),
                wins=len(wins), harms=len(harms), wins_fewer_moves=sum(moves[k]<moves[native] for k in wins),
                harms_more_moves=sum(moves[k]>moves[native] for k in harms),
                pair_count=len(pairs), agreement=agreement,
                arms={n:details(k) for n,k in arms.items()})


def summarize(rows):
    informative = [r for r in rows if r['pair_count']]
    def total(field):
        return sum(r[field] for r in rows)
    def score(name):
        return dict(
            wins=sum(r['arms'][name]['delta_pct'] <= -2 for r in rows),
            harms=sum(r['arms'][name]['delta_pct'] >= 2 for r in rows),
            win_in_top3=sum(r['agreement'][name]['winning_top3'] for r in rows),
            state_mean_pair_accuracy=float(np.mean([
                r['agreement'][name]['correct']/r['pair_count'] for r in informative
            ])) if informative else None,
            tied_pairs=sum(r['agreement'][name]['tied'] for r in rows))
    return dict(states=len(rows), informative_states=len(informative),
                states_with_swap_win=sum(r['swap_wins']>0 for r in rows),
                states_with_swap_harm=sum(r['swap_harms']>0 for r in rows),
                has_win=sum(r['wins']>0 for r in rows), has_harm=sum(r['harms']>0 for r in rows),
                has_queue=sum(r['queue_total']>0 for r in rows),
                any_generated_add=sum(r['generated_add']>0 for r in rows),
                any_selected_add=sum(r['selected_add']>0 for r in rows),
                totals={k:total(k) for k in ('generated','selected','container_s_drift','native_equal_anchor',
                        'anchor_unchanged','wins','harms','wins_fewer_moves','harms_more_moves',
                        'feasible_swaps','generated_swaps','selected_swaps','swap_wins','swap_harms',
                        'generated_add','selected_add','generated_cut','selected_cut')},
                simple=score('simple'),coverage=score('coverage'))


if __name__ == '__main__':
    spec = verify()
    freeze = digest(FREEZE)
    rows = [diagnose(c, freeze) for c in spec['cases']]
    summary = {app:summarize([r for r in rows if r['app']==app])
               for app in sorted({r['app'] for r in rows})}
    write(OUT/'stage4-diagnosis.json', dict(freeze_sha256=freeze, summary=summary, states=rows))
