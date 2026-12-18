"""Summarize paired validation results with trace-level gates."""
import json
import math
from pathlib import Path


def report(out, apps, seeds, stamp):
    rows = []
    for app in apps:
        for seed in seeds:
            def read(arm):
                d = json.loads((out/f'{app}.s{seed}.{arm}.json').read_text())
                assert d['stamp'] == stamp
                return d
            a,b,c,d = [read(arm) for arm in ('native','corrected','alt1','alt2')]
            assert a['pairing'] == b['pairing'] == c['pairing'] == d['pairing']
            # Routing differs from t=0. Only the corrected placement branches
            # share the corrected pre-intervention trajectory.
            for v in (c,d):
                assert v['decision']['prefix'] == b['decision']['prefix']
                assert v['decision']['target'] == b['decision']['target']
            assert a['metrics']['n_completed'] == b['metrics']['n_completed']
            native = a['metrics']['p99_makespan']
            corrected = b['metrics']['p99_makespan']
            choices = [b] + [v for v in (c,d) if v.get('applied')]
            best = min(v['metrics']['p99_makespan'] for v in choices)
            rows.append(dict(app=app,seed=seed,load=b['load'],native_p99=native,
                corrected_p99=corrected,change_pct=100*(corrected/native-1),
                headroom_pct=100*(1-best/corrected),alternatives=len(choices)-1,
                changed=b['changed'],joins=b['joins'],completed=b['metrics']['n_completed'],
                native_moves=a['metrics']['n_moved'],corrected_moves=b['metrics']['n_moved'],
                native_cross_host_mb=a['metrics']['cross_host_mb_per_completion'],
                corrected_cross_host_mb=b['metrics']['cross_host_mb_per_completion'],
                faster=b['paired_faster'],slower=b['paired_slower'],worst_loss_s=b['worst_loss_s']))
    summary = {}
    for app in apps:
        group = [r for r in rows if r['app']==app]
        gm = math.expm1(sum(math.log1p(r['change_pct']/100) for r in group)/len(group))*100
        wins = sum(r['change_pct']<=-2 for r in group)
        heads = sum(r['headroom_pct']>=2 for r in group)
        summary[app]=dict(n=len(group),wins=wins,geometric_change_pct=gm,
            worst_regression_pct=max(r['change_pct'] for r in group),
            routing_pass=wins>=4 and gm<=-2 and max(r['change_pct'] for r in group)<=5,
            headroom_traces=heads,headroom_pass=heads>=4)
    result=dict(stamp=stamp,summary=summary,per_trace=rows)
    (out/'report.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps(summary,indent=2))
