"""Descriptive analysis of completed frozen Stage 4 cells. Does not simulate."""
from collections import defaultdict
import json
import numpy as np
from testbed.diag.run_coverage_placement import verify, result_path, DEST, FREEZE, require
from testbed.diag.coverage_placement_preflight import read, write, digest


def geom(values):
    return float(100 * np.expm1(np.mean(np.log1p(np.asarray(values) / 100))))


def main():
    spec = verify()
    rows = []
    for c in spec['cases']:
        cells = {k: read(result_path(c, k)) for k in c['layouts']}
        ref = cells[c['native']]
        for r in cells.values():
            require(r['freeze'] == digest(FREEZE) and r['hashes'] == ref['hashes']
                    and r['initial_layout_sha256'] == ref['initial_layout_sha256']
                    and r['metrics']['n_completed'] == ref['metrics']['n_completed']
                    and r['metrics']['n_unfinished'] == 0, 'Unmatched cell')
        def metric(k):
            return cells[k]['metrics']['p99_makespan']
        arms = {name: c[name] for name in ('native','anchor','simple','coverage')}
        excluded = set(arms.values())
        extra = [k for k in c['picks'] if k not in excluded]
        best = min(extra, key=metric) if extra else None
        oracle = min(c['picks'], key=metric)
        if best is not None:
            arms['best_extra_hindsight'] = best
        arms['best_bank_hindsight'] = oracle
        stats = {}
        for name, k in arms.items():
            r = cells[k]
            stats[name] = dict(p99_s=metric(k), delta_vs_f7_pct=100*(metric(k)/metric(c['native'])-1),
                                moves=r['metrics']['n_moved'],
                                cross_host_mb_per_completion=r['resources']['cross_host_mb'] / r['metrics']['n_completed'],
                                layout_sha256=k)
        q = best is not None and metric(best) <= .98 * min(metric(k) for k in
                                                          (c['native'], c['simple'], c['coverage']))
        rows.append(dict(**c['case'], qualifies=bool(q), arms=stats,
                         best_extra_delta_vs_controls_pct=None if best is None else
                         {n:100*(metric(best)/metric(c[n])-1) for n in ('native','simple','coverage')}))
    summary = {}
    for app in sorted({r['app'] for r in rows}):
        rr = [r for r in rows if r['app'] == app]
        methods = {}
        for name in ('simple','coverage','best_extra_hindsight','best_bank_hindsight'):
            d = [r['arms'][name]['delta_vs_f7_pct'] for r in rr if name in r['arms']]
            if d:
                methods[name] = dict(states=len(d), geometric_delta_vs_f7_pct=geom(d),
                                     wins=sum(v <= -2 for v in d), harms=sum(v >= 2 for v in d),
                                     worst_harm_pct=max(d))
        wins = [r for r in rr if r['qualifies']]
        strata = sorted({r['stratum'] for r in wins})
        summary[app] = dict(states=len(rr), qualifying=len(wins), strata=strata,
                            passes=None if len(rr) != 8 else len(wins)>=3 and len(strata)>=2,
                            methods=methods)
    write(DEST/'summary.json', dict(summary=summary, rows=rows,
          scope='Exploratory one-callback results. Hindsight choices are not deployable policies.'))
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
