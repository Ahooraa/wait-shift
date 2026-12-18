"""Summarize saved evidence and prepare a Stage 4 proposal without running it."""
from collections import Counter
import json
from pathlib import Path
import numpy as np
from testbed.diag.coverage_placement_preflight import ROOT, OUT, read, write, digest
from testbed.diag.congestion_placement_headroom import APPS

BASE = ROOT / 'output/data-analysis/congestion-placement-headroom'


def main():
    audit = read(OUT/'saved-audit.json')
    pre = read(OUT/'preflight.json')
    old = read(BASE/'freeze.json')['cases']
    by_app = {}
    for app in APPS:
        cpu = [read(BASE / f"{app}.s{r['seed']}.d{r['decision']}.native.json")['cpu_s']
               for r in old if r['app'] == app]
        selected = [s for s in pre['states'] if s['app'] == app]
        costs = dict(mean_cpu_s=float(np.mean(cpu)), median_cpu_s=float(np.median(cpu)),
                     max_cpu_s=float(np.max(cpu)), historical_n=len(cpu),
                     planned_replays=sum(s['picks']+1 for s in selected))
        costs['estimated_cpu_hours'] = costs['mean_cpu_s'] * costs['planned_replays'] / 3600
        by_app[app] = costs
    # Native-only costs avoid overcounting repeated files, but are approximate.
    total = sum(v['estimated_cpu_hours'] for v in by_app.values())
    previous_rows = {r['trace_row'] for r in audit['states']}
    stage_rows = {r['trace_row'] for r in pre['states']}
    previous_states = {(r['app'], int(r['state'].split('.s')[-1].split('.')[0]), int(r['state'].rsplit('.d',1)[1]))
                       for r in audit['states'] if r['state'].startswith('congestion:')}
    overlap = sum((r['app'], r['seed'], r['decision']) in previous_states for r in pre['states'])
    sizes = {app: dict(min=min(s['bank_size'] for s in pre['states'] if s['app']==app),
                       max=max(s['bank_size'] for s in pre['states'] if s['app']==app),
                       families=dict(sum((Counter(s['families']) for s in pre['states'] if s['app']==app), Counter())))
             for app in APPS}
    cv = audit['summary']
    auc_pass = []
    for app, s in cv.items():
        c = s['cv']
        if 'models' not in c:
            continue
        a, b = c['models']['without_coverage'], c['models']['with_coverage']
        harm_reduction = ((a['accepted_severe_harms'] - b['accepted_severe_harms']) /
                          a['accepted_severe_harms'] if a['accepted_severe_harms'] else None)
        passed = (c['delta_auc'] >= .05 or
                  (harm_reduction is not None and harm_reduction >= .20 and b['win_retention'] >= .75))
        auc_pass.append(dict(app=app, auc_delta=c['delta_auc'], severe_harm_reduction=harm_reduction,
                             coverage_win_retention=b['win_retention'], passes=passed))
    bundles = read(OUT/'stage4-candidates.json')
    unique_replays = Counter()
    for b in bundles:
        native = read(ROOT / b['case']['path'])['bank']['target']
        unique = {np.asarray(x, dtype=np.int64).tobytes() for x in b['layouts'] + [native]}
        unique_replays[b['case']['app']] += len(unique)
    unique_cost = sum(by_app[a]['mean_cpu_s'] * n / 3600 for a,n in unique_replays.items())
    report = dict(costs=by_app, estimated_cpu_hours=total,
                  unique_replays_by_workload=dict(unique_replays),
                  unique_replays=sum(unique_replays.values()), deduplicated_cpu_hours=unique_cost,
                  ideal_four_worker_hours=total/4, ideal_eight_worker_hours=total/8,
                  selected_states=pre['selected_states'], candidate_count=pre['selected_candidate_count'],
                  max_replays=pre['maximum_replays_including_native'], distinct_rows=len(stage_rows),
                  overlap_with_audited_rows=len(previous_rows & stage_rows),
                  overlap_with_audited_exact_callbacks=overlap,
                  bank_sizes=sizes, coverage_gate=auc_pass,
                  caveats=['Historical native CPU times are estimates, not measured new replay times.',
                           'Parallel wall time excludes contention, packing and scheduling overhead.',
                           'Rows recur across workloads and may have prior outcomes. This is development evidence.',
                           'No Stage 4 simulations or training were started.'])
    write(OUT/'stage3-report.json', report)
    files = [ROOT / x for x in ('dfps/coverage_placement.py', 'testbed/diag/audit_coverage_placement.py',
             'testbed/diag/coverage_placement_preflight.py', 'testbed/diag/coverage_placement_report.py',
             'testbed/diag/coverage_placement_supplement.py',
             'tests/test_coverage_placement.py')]
    files += [OUT / n for n in ('saved-audit.json','supplemental-audit.json','preflight.json','stage4-candidates.json','stage3-report.json')]
    write(OUT/'stage4-proposal-manifest.json', dict(
          status='PROPOSED ONLY; no Stage 4 replay authorized or run',
          files={str(p.relative_to(ROOT)):digest(p) for p in files},
          source_files={s['path']:s['source_sha256'] for s in pre['states']},
          rule='Highest queue-pressure callback per source row; zero = ordinary, positive <= workload positive median = moderate, > median = high; seed/decision order, quotas 2/3/3, no substitution.',
          comparisons='Each frozen selected candidate and native F7, matched prefix, arrivals, initial layout, keyed draws, completed IDs and applied counts; F7 continuation active. Simple and coverage choices are included in the candidate selections; deduplicate identical layouts before replay.',
          proposed_gate='For each full 8-state workload, at least 3 states spanning at least two pressure strata with a distinct extra candidate at least 2% below native F7, the simple score and the coverage score. Report each workload and all harms. The candidate is selected by hindsight for this opportunity test only.',
          shortfall='ML has 5 of 8 states. Keep shortage explicit; do not silently substitute. A gate for ML needs a separately reviewed denominator before running.',
          scope='Development-only, one callback changed, source rows historically limited provenance. No training.'))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
