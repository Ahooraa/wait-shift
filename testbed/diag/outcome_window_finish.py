"""Continue the registered outcome-supervised study after training collection."""
import hashlib,json,math,os,subprocess,sys,time
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
from testbed.diag.outcome_window_replay import MANIFEST,OUT
from testbed.diag.host1_outcome_labels import APPS
PYTHON=sys.executable

def verify_freeze():
    frozen=json.loads((OUT/'training-freeze.json').read_text())
    for name,digest in frozen['artifacts'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:raise ValueError(f'Collection artifact changed: {name}')

def call(*args):
    subprocess.run([PYTHON,*args],cwd=ROOT,check=True)

def verify_banks(split):
    windows={w['seed']:w for w in json.loads(MANIFEST.read_text())['windows'] if w['split']==split}
    paths=list((OUT/split).glob('*.d*.json'))
    if len(paths)!=len(windows)*len(APPS)*4:
        raise ValueError(f'Incomplete {split} banks: {len(paths)}')
    for path in paths:
        data=json.loads(path.read_text()); prov=data['bank']['provenance']; w=windows[prov['seed']]
        if prov['split']!=split or prov['trace_row']!=w['trace_row'] or prov['trace_offset_min']!=w['trace_offset_min']:
            raise ValueError(f'Bank provenance mismatch: {path.name}')
        outcomes=data['outcomes']
        if len({x['completed_ids_sha256'] for x in outcomes})!=1 or any(x['applied_counts']!=outcomes[0]['applied_counts'] for x in outcomes):
            raise ValueError(f'Bank cohort or count mismatch: {path.name}')

def eval_one(app,seed,arm):
    call('testbed/diag/outcome_window_evaluate.py','--app',app,'--seed',str(seed),'--arm',arm)
    return app,seed,arm

def main():
    statusfile=OUT/'training-status.json'
    while True:
        if statusfile.exists():
            status=json.loads(statusfile.read_text())
            if status['status']=='failed':raise RuntimeError('Training collection failed; pipeline stopped')
            if status['status']=='complete' and status.get('jobs')==96:break
        time.sleep(10)
    verify_freeze()
    verify_banks('training')
    print('Training collection complete; starting validation collection',flush=True)
    call('testbed/diag/outcome_window_dispatch.py','--workers','6','--split','validation')
    verify_freeze()
    verify_banks('validation')
    print('Validation collection complete; fitting models',flush=True)
    call('testbed/diag/outcome_window_train.py')
    verify_freeze()
    # Compare F7 and both frozen selectors on a consumed engineering trace.
    from testbed.diag.outcome_window_evaluate import run
    import torch
    torch.set_num_threads(1)
    window={'seed':11001,'demand':'medium','trace_row':128,'trace_offset_min':2007}
    controls={arm:run('660.map-reduce',window,arm) for arm in ('f7','ridge','graph')}
    for key in ('arrival_hash','cohort_hash'):
        if len({v[key] for v in controls.values()})!=1:raise ValueError(f'Preflight mismatch: {key}')
    if controls['f7']['event_hash']!='bdb850ece1657e543ca14bf9d857c73b':raise ValueError('Native F7 preflight mismatch')
    (OUT/'models/evaluation-preflight.json').write_text(json.dumps(controls,indent=2,allow_nan=False))
    paths=['results/host-network/outcome-window-study/models/graph-set.pt','results/host-network/outcome-window-study/models/ridge.json','results/host-network/outcome-window-study/models/training.json','testbed/diag/outcome_window_evaluate.py','testbed/diag/outcome_window_train.py','testbed/diag/outcome_window_replay.py','testbed/diag/host1_outcome_labels.py','testbed/diag/host1_joint_retention.py','testbed/diag/hsp_imitation.py','dfps/hsp.py','output/data-analysis/outcome-supervised-layout-v2/split-manifest.json']
    paths+=list(json.loads((OUT/'training-freeze.json').read_text())['artifacts'])
    paths += [str(p.relative_to(ROOT)) for split in ('training','validation') for p in (OUT/split).glob('*.json')]
    artifacts={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in sorted(set(paths))}
    (OUT/'models/freeze.json').write_text(json.dumps({'artifacts':artifacts,'preflight':'passed'},indent=2,sort_keys=True)+'\n')
    print('Model freeze and consumed-trace preflight passed; evaluating',flush=True)
    manifest=json.loads(MANIFEST.read_text());windows=[w for w in manifest['windows'] if w['split']=='final_development_evaluation']
    jobs=[(a,w['seed'],arm) for w in windows for a in APPS for arm in ('f7','ridge','graph')]
    with ProcessPoolExecutor(max_workers=6) as pool:
        fs={pool.submit(eval_one,*j):j for j in jobs}
        try:
            for f in as_completed(fs):print('evaluation complete',f.result(),flush=True)
        except Exception:
            for f in fs:f.cancel()
            raise
    summary=[]
    for app in APPS:
        ratios={'graph_f7':[],'graph_ridge':[]};wins={'graph_f7':0,'graph_ridge':0}; rows=[]
        for w in windows:
            data={arm:json.loads((OUT/'evaluation'/f'{app}.s{w["seed"]}.{arm}.json').read_text()) for arm in ('f7','ridge','graph')}
            for k in ('arrival_hash','cohort_hash'):
                if len({v[k] for v in data.values()})!=1:raise ValueError(f'Final pairing mismatch {app} {w["seed"]} {k}')
            vals={k:v['metrics']['p99_makespan'] for k,v in data.items()}
            for key,base in [('graph_f7','f7'),('graph_ridge','ridge')]:
                ratios[key].append(vals['graph']/vals[base]);wins[key]+=int(vals['graph']<vals[base])
            rows.append({'seed':w['seed'],'p99_s':vals,'metrics':{k:v['metrics'] for k,v in data.items()},'cross_host_mb_per_completion':{k:v['cross_host_mb']/v['metrics']['n_completed'] for k,v in data.items()},'decisions':{k:v['decisions'] for k,v in data.items()},'applied':{k:v['applied'] for k,v in data.items()}})
        gm={k:math.exp(sum(map(math.log,v))/len(v)) for k,v in ratios.items()}
        summary.append({'workload':app,'rows':rows,'geometric_mean_ratios':gm,'wins':wins,'graph_contribution_pass':gm['graph_ridge']<=.98 and wins['graph_ridge']>=6,'ridge_practical_result':.99<=gm['graph_ridge']<=1.01,'near_f7':gm['graph_f7']<=1.05,'graph_beats_f7':gm['graph_f7']<=.98 and wins['graph_f7']>=6,'graph_worst_f7_ratio':max(ratios['graph_f7'])})
    (OUT/'evaluation-summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    print('Evaluation complete',flush=True)
if __name__=='__main__':main()
