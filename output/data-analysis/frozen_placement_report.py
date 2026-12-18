"""Generate the preregistered four-workflow report from frozen cell records."""
from pathlib import Path
import hashlib
import json
from statistics import geometric_mean as gm, mean

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT/'results/host-network/frozen-placement-scores-v1'
OUT = Path(__file__).parent/'frozen-placement-scores.md'


def report():
    reservation=json.loads((DATA/'reservation.json').read_text())
    windows=reservation['windows']
    seeds=[x['seed'] for x in windows]
    arms=reservation['arms']
    apps=reservation['apps']
    freeze=json.loads((DATA/'freeze.json').read_text())
    checksum=hashlib.sha256((DATA/'freeze.json').read_bytes()).hexdigest()
    tables=[]
    gates=[]
    raw=[]
    diag=[]
    invalid=[]
    for app in apps:
        data={}
        for seed in seeds:
            cohort=set()
            for arm in arms:
                path=DATA/f'{app}-s{seed}-{arm}.json'
                if not path.exists():
                    invalid.append(f'{app}/{seed}/{arm} missing')
                    continue
                d=json.loads(path.read_text())
                assert (d['app'],d['seed'],d['arm'])==(app,seed,arm)
                assert d['freeze_sha256']==checksum and d['inputs']==freeze['cases'][f'{app}-{seed}']
                if not d['complete']:
                    invalid.append(f"{app}/{seed}/{arm} incomplete {d['metrics']['n_completed']}/{d['metrics']['n_arrived']}")
                    continue
                cohort.add(d['cohort'])
                data[seed,arm]=d
                m=d['metrics']
                diag.append(f"|{app}|{seed}|{arm}|{m['avg_makespan']:.4f}|{m['p50_makespan']:.4f}|{m['p99_makespan']:.4f}|{int(m['n_completed'])}/{int(m['n_arrived'])}|{int(m['n_unfinished'])}|{int(m['n_moved'])}|{int(m['cold_starts'])}|{d['cross_host_mb']/m['n_completed']:.5f}|")
            assert len(cohort)<=1, (app,seed,'request set differs')
        def p99(seed,arm):
            return data[seed,arm]['metrics']['p99_makespan']
        scores=[]
        for arm in arms:
            xs=[p99(seed,arm) for seed in seeds if (seed,arm) in data]
            scores.append(f'{mean(xs):.4f}' if len(xs)==len(seeds) else 'incomplete')
        tables.append('|'+app+'|'+'|'.join(scores)+'|')
        for seed in seeds:
            if all((seed,a) in data for a in ('on','off','f7')):
                raw.append(f"|{app}|{seed}|{p99(seed,'on'):.4f}|{p99(seed,'off'):.4f}|{p99(seed,'f7'):.4f}|{100*(p99(seed,'on')/p99(seed,'f7')-1):+.2f}%|{100*(p99(seed,'on')/p99(seed,'off')-1):+.2f}%|")
        ratios={}
        for arm in ('off','f7'):
            ratios[arm]=[p99(s,'on')/p99(s,arm) for s in seeds if (s,arm) in data and (s,'on') in data]
        f=ratios['f7']; o=ratios['off']
        complete=len(f)==len(seeds) and len(o)==len(seeds)
        if complete:
            gates.append(f"|{app}|{100*(gm(f)-1):+.2f}%|{sum(x>1.05 for x in f)}/4|{'pass' if gm(f)<=1.05 else 'fail'}|{100*(gm(o)-1):+.2f}%|{sum(x<1 for x in o)}/4|{'pass' if gm(o)<=.99 and sum(x<1 for x in o)>=3 else 'fail'}|")
        else:
            gates.append(f'|{app}|—|—|incomplete|—|—|incomplete|')
    lines=['# Frozen Graph–Set placement comparison','',
        'Four fresh Azure development windows per workload, matched HOST-1 medium-demand simulator. Tables use seconds from arrival. Each trace contributes equally. The four workloads share source windows.','',
        '## P99 by system','','Arithmetic mean of four trace P99s.','',
        '|Workload|Learned on|Learned off|F7|Heu|CLU|RL|','|---|---:|---:|---:|---:|---:|---:|',*tables,'',
        '## Registered gates','','Changes are geometric means of paired ratios. The on/F7 tolerance is +5%. The score benefit gate requires on/off ≤0.99 and lower P99 on at least three traces.','',
        '|Workload|On vs F7|Traces over +5%|Tolerance|On vs off|Traces improved|Score benefit|','|---|---:|---:|---|---:|---:|---|',*gates,'',
        '## Each paired trace','','|Workload|Seed|On|Off|F7|On vs F7|On vs off|','|---|---:|---:|---:|---:|---:|---:|',*raw,'',
        '## Full cell metrics','','|Workload|Seed|Arm|Mean s|P50 s|P99 s|Completed/arrived|Unfinished|Moves|Cold starts|Cross-host MB/completion|','|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|',*diag,'',
        '## Allocation diagnostics','','Time includes the same forward pass in both arms. Counts compare realized per-function totals after corresponding re-layout decisions. The reduction total sums per-decision deficits.','',
        '|Workload|Seed|Arm|Decisions|Fallbacks|Replicas reduced|Mean allocation ms|Counts differ from F7|On/off counts differ|','|---|---:|---|---:|---:|---:|---:|---:|---:|']
    for app in apps:
        for seed in seeds:
            d={}
            for arm in ('f7','on','off'):
                p=DATA/f'{app}-s{seed}-{arm}.json'
                if p.exists(): d[arm]=json.loads(p.read_text())
            def compare_counts(a,b):
                if a not in d or b not in d:return ' unavailable '
                lhs,rhs=d[a]['applied'],d[b]['applied']
                if [x['time'] for x in lhs]!=[x['time'] for x in rhs]:return 'different decision times'
                return f"{sum(x['counts']!=y['counts'] for x,y in zip(lhs,rhs))}/{len(lhs)}"
            for arm in ('on','off'):
                if arm not in d:continue
                ds=d[arm]['decisions']
                lines.append(f"|{app}|{seed}|{arm}|{len(ds)}|{sum(x['fallback'] for x in ds)}|{sum(x['reduced'] for x in ds)}|{mean(x['ms'] for x in ds):.2f}|{compare_counts(arm,'f7')}|{compare_counts('on','off')}|")
    lines+=['','## Coverage','',*(invalid or ['Every registered cell passed the completion and input gates.'])]
    OUT.write_text('\n'.join(lines)+'\n')
    print('\n'.join(tables+gates+invalid))

if __name__=='__main__': report()
