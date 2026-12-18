"""Frozen, same-state keep versus local conversion scorer study."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import signal
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'testbed'))
from testbed.diag import conversion_recorder as recmod, conversion_replay_checks as checks
from testbed.diag import f7_conversion_replication as study, f7_donor_swap as donor
from testbed.diag import f7_node_join_bottleneck_v1 as gate

OUT = ROOT / 'results/host-network/f7-conversion-simple-scorer-v1'
RESERVATION = OUT / 'trace-reservation.json'
PROTOCOL = ROOT / 'knowledge/synthesis/f7-conversion-simple-scorer.md'
FREEZE = OUT / 'freeze.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources():
    return sorted(set(gate.SOURCE_FILES) | {
        'testbed/diag/f7_conversion_simple_scorer.py', 'testbed/diag/conversion_recorder.py',
        'testbed/diag/conversion_capture_policy.py', 'testbed/diag/conversion_replay_checks.py',
        'testbed/diag/f7_conversion_replication.py', 'testbed/diag/reserve_f7_paired_location.py',
        'testbed/diag/reserve_f7_node_join_bottleneck_v1.py', str(PROTOCOL.relative_to(ROOT))})


def freeze():
    if FREEZE.exists() or list(OUT.glob('s*.json.gz')):
        raise RuntimeError('existing freeze or outcomes')
    manifest = json.loads(RESERVATION.read_text())
    if not manifest['metadata_only'] or len(manifest['training']) != 4:
        raise RuntimeError('invalid reservation')
    FREEZE.write_text(json.dumps({'protocol':sha(PROTOCOL), 'reservation':sha(RESERVATION),
        'sources':{p:sha(ROOT/p) for p in sources()}, 'created_before_runs':True}, indent=2)+'\n')


def verify():
    f=json.loads(FREEZE.read_text())
    if not f['created_before_runs'] or f['protocol'] != sha(PROTOCOL) or f['reservation'] != sha(RESERVATION):
        raise RuntimeError('protocol or reservation changed')
    if any(sha(ROOT/p) != h for p,h in f['sources'].items()):
        raise RuntimeError('frozen source changed')


class ScorerRecorder(recmod.Recorder):
    latest = None
    def __init__(self, target=None, forced_action=None):
        super().__init__(target, forced_action)
        self.samples = {}
        self.eligible = {f'{i}:{s}':0 for i in range(2) for s in ('accepted','rejected')}
        ScorerRecorder.latest = self

    def __call__(self, sim, node, function, run, policy_state, scored):
        result = super().__call__(sim, node, function, run, policy_state, scored)
        if not scored:
            return result
        pressure=gate._pressure(sim, function, node)
        maximum=max(gate._pressure(sim,f,k) for f in range(sim.F) for k in range(sim.N))
        native_accept = bool(pressure+gate.EPS >= maximum and scored[0]['gain_work_s'] > gate.EPS)
        kind = 'accepted' if native_accept else 'rejected'
        bucket=min(1,max(0,int((sim.now-60)//450)))
        stratum=f'{bucket}:{kind}'
        self.eligible[stratum]+=1
        if stratum not in self.samples:
            visible=recmod.visible_state(sim,node,function,run,policy_state)
            prefix=sim._hash.hexdigest(); state_hash=checks.signature(visible)
            state_id=hashlib.sha256(f'{self.ordinal}|{prefix}|{state_hash}'.encode()).hexdigest()
            best=scored[0]; seconds=max(0.0,float(sim.adjuster.next_dec-sim.now))
            predicted=float(best['gain_work_s'])*min(1.0,seconds/60.0)
            self.samples[stratum]={'ordinal':self.ordinal, 'state_id':state_id,
                'event_prefix_hash':prefix,'observable_state_hash':state_hash,'observable_state':visible,
                'stratum':stratum,'native_action':'convert' if native_accept else 'keep',
                'donor':int(best['donor_function']),'time_s':float(sim.now),'node':int(node),
                'request_id':int(run.req.id),'task':int(run.task),'target_function':int(function),
                'seconds_to_relayout':seconds,'predicted_gain_s':predicted,
                'score_action':'convert' if predicted>0 else 'keep',
                'features':{k:v for k,v in best.items() if k != 'instance'}}
        return result


def checked_scenario(seed):
    row=next((x for x in json.loads(RESERVATION.read_text())['training'] if int(x['seed'])==seed),None)
    if row is None:
        raise ValueError('seed is not reserved')
    original=donor.scenario
    def wrapped(requested):
        sc,sampler,initial=original(requested)
        if requested!=seed or (int(sc.meta['trace_row']),int(sc.meta['trace_offset_min'])) != (row['trace_row'],row['trace_offset_min']):
            raise RuntimeError('reserved trace mismatch')
        return sc,sampler,initial
    return original,wrapped


def run_instrumented(seed, target=None, action=None):
    original,wrapped=checked_scenario(seed)
    old_recorder=study.conversion_recorder.Recorder; old_out=study.OUT
    old_visible=recmod.visible_state
    def corrected_visible(sim,node,function,run,policy_state):
        value=old_visible(sim,node,function,run,policy_state)
        for row in value['active_workflows']:
            req=sim._active_workflow_tasks[row['request_id']]['req']
            if req.plan is not None:
                row['plan']=[int(req.plan[i]) for i in range(req.wf.n)]
        return value
    try:
        donor.scenario=wrapped; study.OUT=OUT; study.conversion_recorder.Recorder=ScorerRecorder
        recmod.visible_state=corrected_visible
        value=study.run_instrumented(seed,target,action,pilot=True)
        recorder=ScorerRecorder.latest
        value['study_samples']=recorder.samples; value['eligible_counts']=recorder.eligible
        return value
    finally:
        donor.scenario=original; study.OUT=old_out; study.conversion_recorder.Recorder=old_recorder
        recmod.visible_state=old_visible


def reqmap(value):
    result={int(r[0]):(float(r[1]),float(r[2])) for r in value['request_log']}
    if len(result)!=len(value['request_log']): raise RuntimeError('duplicate request')
    return result


def validate_full(a,b):
    for k in ('scenario','service_draw_hash','service_draw_count'):
        if a['result'][k]!=b['result'][k]: raise RuntimeError(f'mismatch {k}')
    for k in ('event_hash','n_arrived','n_completed','n_unfinished','avg_makespan','p50_makespan','p99_makespan'):
        if a['result']['metrics'][k]!=b['result']['metrics'][k]: raise RuntimeError(f'parity mismatch {k}')
    if reqmap(a)!=reqmap(b): raise RuntimeError('request outcomes differ')


def write_gz(path, value):
    if path.exists(): raise FileExistsError(path)
    tmp=path.with_suffix('.gz.tmp')
    with gzip.open(tmp,'wt') as f: json.dump(value,f,default=study.json_default,allow_nan=False,separators=(',',':'))
    tmp.replace(path)


def process(seed):
    verify()
    folder=OUT / f's{seed}'; folder.mkdir(exist_ok=True)
    status=folder/'status.json'; status.write_text(json.dumps({'state':'running','seed':seed})+'\n')
    def timeout(_s,_f): raise TimeoutError('45-minute run limit')
    signal.signal(signal.SIGALRM,timeout)
    def limited(*args):
        signal.alarm(2700)
        try:return run_instrumented(*args)
        finally:signal.alarm(0)
    try:
        basepath=folder/'capture.json.gz'
        if basepath.exists():
            with gzip.open(basepath,'rt') as f: base=json.load(f)
        else:
            base=limited(seed); write_gz(basepath,base)
        paritypath=folder/'native-parity.json'
        if not paritypath.exists():
            native=limited(seed);validate_full(base,native)
            paritypath.write_text(json.dumps({'native_parity':True,'event_hash':base['result']['metrics']['event_hash']})+'\n')
        for stratum,decision in sorted(base['study_samples'].items()):
            target=folder/f"{stratum.replace(':','-')}.summary.json"
            if target.exists(): continue
            force='keep' if decision['native_action']=='convert' else decision['donor']
            branch=limited(seed,decision,force)
            checks.check_replay(study.comparable(base,decision),study.comparable(branch,branch['replayed_decision'],forced=True))
            native_r,other_r=reqmap(base),reqmap(branch)
            if native_r.keys()!=other_r.keys() or any(native_r[i][0]!=other_r[i][0] for i in native_r):
                raise RuntimeError('paired request IDs or arrival timestamps differ')
            keep,convert=(other_r,native_r) if decision['native_action']=='convert' else (native_r,other_r)
            keep_sim,convert_sim=(branch,base) if decision['native_action']=='convert' else (base,branch)
            kp=float(np.percentile([v[1] for v in keep.values()],99)); cp=float(np.percentile([v[1] for v in convert.values()],99))
            delta=np.array([convert[i][1]-keep[i][1] for i in keep])
            donor_f=decision['donor']; sc,_,_=donor.scenario(seed); ft=sc.workflows[0].ft
            def waits(obj):
                return [max(0.,float(x[6])-float(x[5])) for x in obj['task_trace'] if int(ft[int(x[2])])==donor_f]
            wk,wc=waits(keep_sim),waits(convert_sim)
            row={'seed':seed,'stratum':stratum,'ordinal':decision['ordinal'],'time_s':decision['time_s'],
                 'node':decision['node'],'donor':donor_f,'native_action':decision['native_action'],
                 'score_action':decision['score_action'],'predicted_gain_s':decision['predicted_gain_s'],
                 'seconds_to_relayout':decision['seconds_to_relayout'],'features':decision['features'],
                 'n_completed':len(keep),'keep_p99_s':kp,'convert_p99_s':cp,'p99_gain_s':kp-cp,
                 'workflow_wins':int(np.sum(delta < -1e-12)),'workflow_losses':int(np.sum(delta > 1e-12)),
                 'workflow_ties':int(np.sum(np.abs(delta)<=1e-12)), 'largest_loss_s':float(max(0.,delta.max())),
                 'donor_queue_p99_keep_s':float(np.percentile(wk,99)),'donor_queue_p99_convert_s':float(np.percentile(wc,99)),
                 'keep_cross_mb_per_completion':keep_sim['result']['resources']['cross_host_mb']/len(keep),
                 'convert_cross_mb_per_completion':convert_sim['result']['resources']['cross_host_mb']/len(keep),
                 'keep_conversions':len(keep_sim['result']['donor_policy']['successful_swaps']),
                 'convert_conversions':len(convert_sim['result']['donor_policy']['successful_swaps']),
                 'same_state_checked':True,'native_replay_parity':True,'forced_action_count':1}
            target.write_text(json.dumps(row,indent=2,default=study.json_default,allow_nan=False)+'\n')
            print(f'completed seed {seed} {stratum}',flush=True)
        status.write_text(json.dumps({'state':'complete','seed':seed,'selected':len(base['study_samples']),'eligible':base['eligible_counts']})+'\n')
    except BaseException as e:
        status.write_text(json.dumps({'state':'failed','seed':seed,'error':f'{type(e).__name__}: {e}'})+'\n')
        raise


def main():
    p=argparse.ArgumentParser(); sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('freeze');sub.add_parser('verify'); q=sub.add_parser('run');q.add_argument('--seed',type=int,required=True)
    a=p.parse_args()
    if a.cmd=='freeze': freeze()
    elif a.cmd=='verify': verify();print('freeze valid')
    else: process(a.seed)

if __name__=='__main__':main()
