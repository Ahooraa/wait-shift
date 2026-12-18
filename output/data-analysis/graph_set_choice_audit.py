"""Audit original archived Graph–Set decisions without opening any other traces."""
from collections import Counter
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'results/host-network'
EVAL = BASE / 'outcome-window-study/evaluation'
FROZEN = json.loads((BASE / 'seven-controller-v1/freeze.json').read_text())['artifacts']
OUT = ROOT / 'output/data-analysis/graph-set-choice-audit.json'
APPS = {'660.map-reduce':'MapReduce', '650.vid':'Video', '690.ml':'ML', '680.excamera':'ExCamera'}
NAMES = ['F7','locality','pressure','combined']


def load(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FROZEN[str(path.relative_to(ROOT))]:
        raise ValueError(f'Archive changed at {path.name}')
    return json.loads(raw)


def summarize(rows):
    counts = Counter(d['selection'] for d in rows)
    first = Counter(d['family'] for d in rows if d['first'])
    return dict(calls=len(rows), forced=counts['only_F7'], chose_F7=counts['preferred_F7'],
                chose_alternative=counts['alternative'], first=dict(first),
                alternatives_by_family=dict(Counter(d['family'] for d in rows if d['index'])),
                changed=sum(d['changed'] for d in rows),
                changed_alternatives=sum(d['changed'] and d['index']>0 for d in rows),
                forced_unchanged=sum(not d['changed'] and d['size']==1 for d in rows),
                equal_minima=sum(d['tie'] for d in rows))


def main():
    rows, runs = [], []
    for path in sorted(EVAL.glob('*.graph.json')):
        g = load(path)
        f = load(path.with_name(path.name.replace('.graph.', '.f7.')))
        app = APPS[g['app']]
        if any(f[k]!=g[k] for k in ('app','seed','arrival_hash','cohort_hash')):
            raise ValueError('Mismatch in archived run pair')
        alt = 0
        for i,(d,a) in enumerate(zip(g['decisions'],g['applied'],strict=True)):
            n,k,s = d['candidates'],d['chosen'],d['scores']
            if (not 1<=n<=4 or len(s)!=n or s.index(min(s))!=k or d['time']!=a['time']
                    or d['target_counts']!=a['counts']):
                raise ValueError('Score or application record mismatch')
            # Removing duplicates and count-invalid targets compacts the alternative IDs.
            name = NAMES[k] if k==0 or n==4 else 'unresolved'
            source = 'alternative' if k else ('only_F7' if n==1 else 'preferred_F7')
            rows.append(dict(app=app,seed=g['seed'],time=d['time'],first=i==0,size=n,index=k,
                             family=name,selection=source,tie=s.count(min(s))>1,changed=a['changed']))
            alt += k>0
        runs.append(dict(app=app,seed=g['seed'],alternatives=alt,
                         event_match=g['event_hash']==f['event_hash'],
                         graph_p99_s=g['metrics']['p99_makespan'],f7_p99_s=f['metrics']['p99_makespan']))
    if any(len({r['seed'] for r in runs if r['app']==app})!=8 for app in APPS.values()) or len(runs)!=32:
        raise ValueError('Missing or duplicated traces')
    summary = {}
    for app in [*APPS.values(),'all']:
        traces = [r for r in runs if app in ('all',r['app'])]
        summary[app] = dict(**summarize([d for d in rows if app in ('all',d['app'])]),
                            no_alternative_runs=sum(r['alternatives']==0 for r in traces),
                            identical_event_runs=sum(r['event_match'] for r in traces))
    print(json.dumps(summary,indent=2))
    OUT.write_text(json.dumps(dict(summary=summary,runs=runs,decisions=rows),indent=2)+'\n')


if __name__=='__main__':
    main()
