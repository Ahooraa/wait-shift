"""Cross-workflow join cooldown opportunities and matched one-reset replays."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import signal
from types import MethodType

import numpy as np

from dfps.nsga2 import PlacementProblem
from testbed import sebs_scenario
from testbed.diag import conversion_capture_policy as cp
from testbed.diag import f7_donor_swap as donor
from testbed.diag import f7_node_join_bottleneck_v1 as gate
from testbed.diag import f7_cooldown_fresh as reserve_module
from testbed.diag import f7_conversion_replication as study

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/host-network/f7-reset-cross-workflow-v1'
REG=ROOT/'knowledge/synthesis/f7-reset-cross-workflow-scorer.md'
APPS=('690.ml','660.map-reduce','650.vid','680.excamera')
EPS=1e-9


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def reserve():
    old_out,old_count=reserve_module.OUT,reserve_module.SEED_COUNT
    reserve_module.OUT, reserve_module.SEED_COUNT=OUT,12
    try:reserve_module.reserve()
    finally:reserve_module.OUT,reserve_module.SEED_COUNT=old_out,old_count
    p=OUT/'trace-reservation.json';x=json.loads(p.read_text());x['study']='f7-reset-cross-workflow-v1'
    for i,entry in enumerate(x['training']):entry['app']=APPS[i//3]
    p.write_text(json.dumps(x,indent=2)+'\n')


def audit_metadata():
    old=reserve_module.OUT;reserve_module.OUT=OUT
    try:reserve_module.audit_metadata()
    finally:reserve_module.OUT=old


def hashes():
    from testbed.diag import f7_cooldown_reset as previous
    names=set(previous.SOURCES)|{'testbed/diag/f7_cross_workflow_scorer.py',
          'knowledge/synthesis/f7-reset-cross-workflow-scorer.md',
          str((OUT/'trace-reservation.json').relative_to(ROOT)),
          str((OUT/'historical-metadata-audit.json').relative_to(ROOT))}
    return {p:sha(ROOT/p) for p in sorted(names)}


def freeze():
    path=OUT/'freeze.json'
    if path.exists() or list(OUT.glob('*.json.gz')):raise RuntimeError('already started')
    a=json.loads((OUT/'historical-metadata-audit.json').read_text())
    if a['failures'] or a['confirmed_conflicts']:raise RuntimeError('metadata audit failed')
    path.write_text(json.dumps({'pre_outcome':True,'hashes':hashes()},indent=2)+'\n')


def verify():
    x=json.loads((OUT/'freeze.json').read_text())
    if not x['pre_outcome'] or x['hashes']!=hashes():raise RuntimeError('frozen inputs changed')


def scenario(seed,app):
    sc,sampler=sebs_scenario.build(seed,apps=[app],rho=.5,ne=10,duration_s=960,
        arrivals='azure',weights='memory',peak_tasks_cap=0.,network_model='HOST-1',
        network_profile=str(ROOT/'testbed/network_profiles/host1-lan-120.json'))
    initial=PlacementProblem(sc.network,sc.ecc,np.asarray([f.exec_time for f in sc.functions]),fw=sc.fw).random(np.random.default_rng(seed))
    return sc,sampler,initial


def features(sim,node,f):
    tw,unstarted,join=cp._function_work(sim,node,f);n=int(sim.cnt[f,node]); choices=[]
    for d,_,_ in cp._feasible_candidates(sim,node,f):
        dw,du,_=cp._function_work(sim,node,d);dn=int(sim.cnt[d,node])
        before=max(tw/max(1,n),dw/max(1,dn));after=max(float(sim.cold_start[f])+tw/(n+1),dw/(dn-1))
        choices.append({'donor':int(d),'work_s':float(dw),'unstarted':int(du),
                        'replicas':dn,'gain_s':float(before-after)})
    choices.sort(key=lambda x:(-x['gain_s'],x['donor']))
    return {'target_work_s':float(tw),'target_unstarted':int(unstarted),'join_work_s':float(join),
            'target_count':n,'local_queue':len(sim.queue[node][f]),
            'recent_rate':float(sim.lam[f,node]),'cold_start_s':float(sim.cold_start[f]),
            'donors':choices,'score_s':float(choices[0]['gain_s']) if choices else None,
            'choose_reset':bool(choices and choices[0]['gain_s']>EPS)}


def execute(seed,app,arm,target=None):
    original_scenario=donor.scenario;original_install=donor.install_donor_policy
    original_systems=donor.controller_check.systems;original_out=donor.OUT
    original_app=donor.APP
    state={'events':[],'resets':[]}; holder={}
    def make_scenario(s):return scenario(s,app)
    def systems(name):
        builder,warmup,cls=original_systems(name)
        def build(*args,**kw):
            sim,adj=builder(*args,**kw);holder['sim']=sim;return sim,adj
        return build,warmup,cls
    def install(sim):
        def decision(s,node,f,run,policy,scored):
            pressure=gate._pressure(s,f,node)
            highest=max(gate._pressure(s,x,k) for x in range(s.F) for k in range(s.N))
            return (scored if pressure+gate.EPS>=highest else []),False
        sim._conversion_decision_hook=decision
        policy=cp.install_capture_policy(sim); original=sim.adjuster.decide
        def decide(_adj,s):
            before=s.cnt.T.copy();result=original(s);after=s.cnt.T.copy()
            for (node,f),last in sorted(list(policy['last_by_node_target'].items())):
                if not (before[node,f]>after[node,f] and -EPS<=s.now-last<cp.COOLDOWN_S-EPS):continue
                snap={'time_s':float(s.now),'node':int(node),'function':int(f),
                      'prefix':s._hash.hexdigest(),'before':before.tolist(),'after':after.tolist(),
                      'cooldowns':[[int(k),int(g),float(v)] for (k,g),v in sorted(policy['last_by_node_target'].items())],
                      'queues':[[[int(q.req.id),int(q.task),float(q.t_enq)] for q in s.queue[k][g]] for k in range(s.N) for g in range(s.F)],
                      'features':features(s,node,f)}
                state['events'].append(snap)
                chosen=(arm=='reset' or (arm=='replay' and target and abs(s.now-target['time_s'])<EPS and node==target['node'] and f==target['function']))
                if chosen:
                    if arm=='replay' and snap!=target:raise RuntimeError('matched decision state differs')
                    del policy['last_by_node_target'][(node,f)];state['resets'].append(snap)
            return result
        sim.adjuster.decide=MethodType(decide,sim.adjuster)
        return policy
    donor.scenario=make_scenario;donor.controller_check.systems=systems;donor.install_donor_policy=install;donor.OUT=OUT;donor.APP=app
    try:
        result=donor.run_arm(seed,'f7' if arm=='f7' else 'f7-donor');sim=holder['sim']
        if arm=='replay' and len(state['resets'])!=1:raise RuntimeError('replay did not reset exactly once')
        return {'seed':seed,'app':app,'arm':arm,'result':result,'events':state['events'],
                'resets':state['resets'],'request_log':sim.request_log}
    finally:
        donor.scenario=original_scenario;donor.install_donor_policy=original_install
        donor.controller_check.systems=original_systems;donor.OUT=original_out;donor.APP=original_app


def run(seed,arm,slot=None):
    verify(); entries=json.loads((OUT/'trace-reservation.json').read_text())['training']
    entry=next((x for x in entries if x['seed']==seed),None)
    if entry is None:raise ValueError('unregistered seed')
    target=None
    if arm=='replay':
        if slot not in (0,1):raise ValueError('replay requires slot')
        with gzip.open(OUT/f's{seed}.existing.json.gz','rt') as f:control=json.load(f)
        events=[x for x in control['events'] if (x['time_s']>=510.)==bool(slot)]
        if not events:raise ValueError('no eligible state in slot')
        target=min(events,key=lambda x:(x['time_s'],x['node'],x['function']))
    path=OUT/f's{seed}.{arm}{"" if slot is None else slot}.json.gz'
    if path.exists():raise FileExistsError(path)
    def timeout(*_):raise TimeoutError('45-minute limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(2700)
    try:value=execute(seed,entry['app'],arm,target)
    finally:signal.alarm(0)
    if (value['result']['scenario']['trace_row'],value['result']['scenario']['trace_offset_min'])!=(entry['trace_row'],entry['trace_offset_min']):raise RuntimeError('trace mismatch')
    tmp=path.with_suffix('.tmp')
    with gzip.open(tmp,'wt') as stream:json.dump(value,stream,separators=(',',':'),allow_nan=False)
    tmp.replace(path);print('completed',seed,entry['app'],arm,slot,'events',len(value['events']),'resets',len(value['resets']),flush=True)


def report():
    verify()
    from scipy.stats import spearmanr
    entries=json.loads((OUT/'trace-reservation.json').read_text())['training']
    rows=[];states=[];failures=[]
    def read(path):
        with gzip.open(path,'rt') as f:return json.load(f)
    def reqs(x):return {int(v[0]):(float(v[1]),float(v[2])) for v in x['request_log']}
    def checked(a,b):
        x,y=a['result'],b['result']; ax,by=reqs(a),reqs(b)
        if any(x['scenario'][k]!=y['scenario'][k] for k in ('trace_row','trace_offset_min','arrivals_hash','initial_layout_hash')) or x['service_draw_hash']!=y['service_draw_hash'] or ax.keys()!=by.keys() or any(ax[i][0]!=by[i][0] for i in ax):raise RuntimeError('matched input or cohort mismatch')
        for r in (x,y):
            m=r['metrics']
            if m['n_unfinished'] or m['n_completed']!=m['n_arrived'] or m['n_completed']!=len(ax):raise RuntimeError('incomplete workflow cohort')
        return ax,by
    def compact(x):
        r=x['result'];m=r['metrics'];n=m['n_completed']
        return {'mean_s':m['avg_makespan'],'p50_s':m['p50_makespan'],'p99_s':m['p99_makespan'],
                'completed':n,'arrived':m['n_arrived'],'moves':m['n_moved'],
                'cross_host_mb_per_workflow':r['resources']['cross_host_mb']/n,
                'queue_wait':r['function_queue_wait'],
                'conversions':len((r['donor_policy'] or {}).get('successful_swaps',[])),
                'opportunities':len(x['events']),'resets':len(x['resets'])}
    for e in entries:
        seed=e['seed'];arms={}
        for arm in ('f7','existing','reset'):
            path=OUT/f's{seed}.{arm}.json.gz'
            if not path.exists():failures.append({'seed':seed,'arm':arm,'error':'missing'});continue
            arms[arm]=read(path)
        if len(arms)!=3:continue
        try:
            checked(arms['f7'],arms['existing']);checked(arms['f7'],arms['reset'])
            rows.append({'seed':seed,'app':e['app'],**{a:compact(x) for a,x in arms.items()}})
            for slot in (0,1):
                candidates=[x for x in arms['existing']['events'] if (x['time_s']>=510.)==bool(slot)]
                if not candidates:continue
                target=min(candidates,key=lambda x:(x['time_s'],x['node'],x['function']))
                path=OUT/f's{seed}.replay{slot}.json.gz'
                if not path.exists():failures.append({'seed':seed,'slot':slot,'error':'missing replay'});continue
                replay=read(path); a,b=checked(arms['existing'],replay)
                if len(replay['resets'])!=1 or replay['resets'][0]!=target:raise RuntimeError('decision mismatch')
                m0=arms['existing']['result']['metrics'];m1=replay['result']['metrics'];gain=m0['p99_makespan']-m1['p99_makespan']
                delta=np.asarray([b[i][1]-a[i][1] for i in a]);threshold=.01*m0['p99_makespan']
                states.append({'seed':seed,'app':e['app'],'slot':slot,'time_s':target['time_s'],
                    'node':target['node'],'function':target['function'],'features':target['features'],
                    'control_p99_s':m0['p99_makespan'],'replay_p99_s':m1['p99_makespan'],
                    'p99_saved_s':gain,'material_outcome':'win' if gain>=threshold else ('harm' if gain<=-threshold else 'small'),
                    'noop':m0['event_hash']==m1['event_hash'],'helped':int((delta < -1e-9).sum()),
                    'harmed':int((delta > 1e-9).sum()),'largest_loss_s':max(0.,float(delta.max())),
                    'control':compact(arms['existing']),'replay':compact(replay)})
        except Exception as exc:failures.append({'seed':seed,'error':str(exc)})
    wins=[s for s in states if s['material_outcome']=='win'];harms=[s for s in states if s['material_outcome']=='harm']
    scored=[s for s in states if s['features']['score_s'] is not None]
    unique_outcomes=len(set(round(s['p99_saved_s'],9) for s in scored))
    rho=None
    if len(scored)>=4 and unique_outcomes>=4 and len(set(s['features']['score_s'] for s in scored))>=2:
        result=spearmanr([s['features']['score_s'] for s in scored],[s['p99_saved_s'] for s in scored]).statistic
        if np.isfinite(result):rho=float(result)
    summary={'states':len(states),'material_wins':len(wins),'material_harms':len(harms),
             'small':sum(s['material_outcome']=='small' for s in states),'noops':sum(s['noop'] for s in states),
             'win_selected':sum(s['features']['choose_reset'] for s in wins),
             'false_positive_small_or_harm':sum(s['features']['choose_reset'] for s in states if s['material_outcome']!='win'),
             'missed_wins':sum(not s['features']['choose_reset'] for s in wins),'spearman':rho}
    path=OUT/'report.json'
    if path.exists():raise FileExistsError(path)
    path.write_text(json.dumps({'rows':rows,'states':states,'summary':summary,'failures':failures},indent=2,allow_nan=False)+'\n')
    print(json.dumps({'summary':summary,'failures':failures},indent=2),flush=True)


def main():
    ap=argparse.ArgumentParser();ap.add_argument('action',choices=('reserve','audit','freeze','run','report'))
    ap.add_argument('--seed',type=int);ap.add_argument('--arm',choices=('f7','existing','reset','replay'));ap.add_argument('--slot',type=int)
    a=ap.parse_args()
    if a.action=='reserve':reserve()
    elif a.action=='audit':audit_metadata()
    elif a.action=='freeze':freeze()
    elif a.action=='report':report()
    else:run(a.seed,a.arm,a.slot)


if __name__=='__main__':main()
