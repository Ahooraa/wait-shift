"""Export raw per-run cross-method sensitivity results; preserves seed and network provenance."""
import csv, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
HOME=Path.home()
OUT=ROOT/'output/data-analysis/hsp-transformer-sensitivity'
roots=[HOME/'testbed-results/sim-load-capw2',HOME/'testbed-results/sim-nodes',HOME/'testbed-results/sim-cold',HOME/'testbed-results/sim-clu',HOME/'testbed-results/sim-clu-s2',ROOT/'results/host-network/transformer-sensitivity']
apps={'690.ml','660.map-reduce','650.vid','680.excamera'}
rows=[]
def condition(d,p):
    rho=float(d.get('rho_nominal', d.get('rho',-1)))
    cap=d.get('peak_tasks_cap')
    n=int(d.get('n_nodes',d.get('ne',10)) or 10)
    cs=d.get('cold_start_s')
    if p.parent.name in ('cold2','cs2'): cs=2.
    if p.parent.name in ('cold5','cs5'): cs=5.
    if p.parent.name in ('cold10','cs10'): cs=10.
    folder=str(p.parent)
    if 'rho0.5-uncapped' in folder or p.parent.name in ('uncap05','x0.5'): cap=0.
    if rho==0.5 and cap is None and 'rho0.5-uncapped' not in folder: cap=None
    if n in (20,40) and abs(rho-.5)<1e-9 and (cap in (0, None)):
        return 'nodes',f'n{n}'
    if cs is not None and abs(rho-.5)<1e-9:
        return 'cold',f'cs{int(float(cs))}'
    if abs(rho-.5)<1e-9 and cap==300:
        return 'load','cap05'
    if abs(rho-.5)<1e-9 and cap in (0,None):
        return 'load','uncap05'
    if abs(rho-.7)<1e-9: return 'load','rho07'
    if abs(rho-.9)<1e-9: return 'load','rho09'
    return None,None
seen=set()
for root in roots:
    if not root.exists(): continue
    for p in root.rglob('*.json'):
        if p in seen: continue
        try: d=json.loads(p.read_text())
        except Exception: continue
        if d.get('app') not in apps or d.get('arm') not in {'frozen5','frozen6','frozen7','heu','bstar','rl','clu','clu_s','clu_k10','clu_k30','f7','graph_set'}: continue
        factor,cond=condition(d,p)
        if factor is None: continue
        m=d.get('metrics',d)
        if not all(k in m for k in ('avg_makespan','p50_makespan','p99_makespan')): continue
        sens=d.get('sensitivity',{})
        arm=d.get('arm')
        if arm=='f7': arm='F7'
        elif arm=='graph_set': arm='Graph/set'
        elif arm.startswith('frozen'): arm=arm.upper()
        elif arm.startswith('clu'): arm=arm.upper()
        else: arm=arm.upper()
        net=sens.get('network_model') or d.get('network_model') or 'legacy (HOST-1 not recorded)'
        rows.append({'factor':factor,'condition':cond,'app':d['app'],'method':arm,'seed':d.get('seed'),
          'mean_s':m['avg_makespan'],'p50_s':m['p50_makespan'],'p99_s':m['p99_makespan'],
          'arrived':m.get('n_arrived'),'completed':m.get('n_completed'),'unfinished':m.get('n_unfinished'),
          'cold_starts':m.get('cold_starts'),'rho_nominal':d.get('rho_nominal'),'rho_effective':d.get('rho_effective'),
          'nodes':d.get('n_nodes',d.get('ne')),'cold_start_s':d.get('cold_start_s') or sens.get('cold_start_s'),
          'peak_tasks_cap':d.get('peak_tasks_cap'),'capacity_model':d.get('capacity_model',d.get('scenario',{}).get('capacity_model')),
          'network_model':net,'source_file':str(p)})
        seen.add(p)
fields=list(rows[0]) if rows else []
with (OUT/'cross-method-raw.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
print(f'wrote {len(rows)} per-run records to {OUT}/cross-method-raw.csv')
from collections import Counter
print('records by factor/method:',dict(Counter((r['factor'],r['method']) for r in rows)))
print('network tags:',dict(Counter(r['network_model'] for r in rows)))
