"""Score the previously replayed frozen banks without new simulation."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import numpy as np
from dfps.exchange_scorer import score_layouts
from testbed.diag.coverage_placement_preflight import ROOT, OUT, read, write
from testbed.diag.run_coverage_placement import verify, result_path, layout_hash, FREEZE, require

DEST=ROOT/'output/data-analysis/exchange-scorer'

def check_freeze():
    for row in (DEST/'freeze.sha256').read_text().splitlines():
        digest,name=row.split(maxsplit=1)
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,'frozen file changed')

def main():
    check_freeze(); spec=verify(); freeze=hashlib.sha256(FREEZE.read_bytes()).hexdigest(); rows=[]
    for c in spec['cases']:
        a=c['case']; src=read(ROOT/a['path']); obs=src['bank']['observation']; picks=c['picks']
        layouts=np.asarray([c['layouts'][k] for k in picks]); scores=score_layouts(obs,layouts,c['counts'])
        selected=picks[int(np.argmin(scores))]
        native=read(result_path(c,c['native']))
        def arm(k):
            v=read(result_path(c,k)); m=v['metrics']; n=native['metrics']
            require(v['freeze']==freeze and v['hashes']==native['hashes'] and v['initial_layout_sha256']==native['initial_layout_sha256'] and m['n_unfinished']==0 and m['n_completed']==n['n_completed'] and layout_hash(c['layouts'][k])==k,'matching failure')
            return dict(layout=k,p99_s=m['p99_makespan'],pct=100*(m['p99_makespan']/n['p99_makespan']-1),completed=m['n_completed'],moves=m['n_moved'],cross_host_mb_per_completion=v['resources']['cross_host_mb']/m['n_completed'])
        require(native['metrics']['event_hash']==src['outcomes'][0]['metrics']['event_hash'],'native parity')
        arms={n:arm(k) for n,k in [('f7',c['native']),('anchor',c['anchor']),('existing_simple',c['simple']),('coverage',c['coverage']),('new_simple',selected)]}
        rows.append(dict(**a,selected_index=picks.index(selected),selected_score=float(scores.min()),arms=arms))
    groups={}
    for app in sorted({r['app'] for r in rows}):
        rr=[r for r in rows if r['app']==app]; arms={}
        for name in ('anchor','existing_simple','coverage','new_simple'):
            vals=np.array([r['arms'][name]['pct'] for r in rr]); arms[name]=dict(geomean_pct=float(100*np.expm1(np.mean(np.log1p(vals/100)))),wins=int(sum(vals<=-2)),harms=int(sum(vals>=2)),near_ties=int(sum((vals>-2)&(vals<2))),same_layout_as_f7=sum(r['arms'][name]['layout']==r['arms']['f7']['layout'] for r in rr))
        groups[app]=dict(states=len(rr),source_rows=len({r['trace_row'] for r in rr}),arms=arms)
    write(DEST/'results.json',dict(scope='exploratory, consumed states, one decision only',summary=groups,rows=rows))
    print(json.dumps(groups,indent=2))
if __name__=='__main__':main()
