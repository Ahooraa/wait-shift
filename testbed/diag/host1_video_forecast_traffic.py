"""Decompose saved producer-aware candidate forecasts without changing choices."""
import argparse,json,sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from dfps import o3s
from dfps.sim import Sim
from testbed.diag.host1_video_producer_placement import run

def audit(seed):
    old=json.loads((ROOT/f'results/host-network/video-producer-placement/s{seed}.json').read_text()); records=[];state={'clone':None,'record':None,'during_apply':False}
    score=o3s._score_clone;track=Sim._track_transfer; apply=Sim.apply_placement; at=Sim._at; done=Sim._ev_done; parents=[]
    def audited_score(clone,X,horizon,*args,**kwargs):
        before=float(getattr(clone,'_tr_cross_host_mb',0.)); row={'time':float(clone.now),'horizon':float(horizon),'cross_apply_relocation_mb':0.,'cross_later_relocation_mb':0.,'cross_handoff_mb':0.,'cross_root_mb':0.,'cross_decode_analyse_mb':0.,'cross_analyse_join_mb':0.,'decode_handoff_count':0,'decode_cross_handoff_count':0,'decode_completions_by_node':[0]*clone.N,'cross_first10_mb':0.,'cross_later_mb':0.,'apply_relocation_count':0,'later_relocation_count':0,'added_replicas':0,'removed_replicas':0,'cold_before':int(clone.cold_starts_total)}
        state.update(clone=clone,record=row,during_apply=False)
        try:
            area=score(clone,X,horizon,*args,**kwargs); row['area']=float(area); row['cross_total']=float(getattr(clone,'_tr_cross_host_mb',0.)-before); row['cold_added']=int(clone.cold_starts_total-row['cold_before']);
            if abs(row['cross_total']-(row['cross_apply_relocation_mb']+row['cross_later_relocation_mb']+row['cross_handoff_mb']))>1e-6*max(1,row['cross_total']):raise ValueError('forecast accounting mismatch')
            if abs(row['cross_handoff_mb']-(row['cross_root_mb']+row['cross_decode_analyse_mb']+row['cross_analyse_join_mb']))>1e-6*max(1,row['cross_handoff_mb']):raise ValueError('edge attribution mismatch')
            records.append(row);return area
        finally:state.update(clone=None,record=None,during_apply=False)
    def audited_apply(sim,X):
        if sim is not state['clone']:return apply(sim,X)
        row=state['record']; row['candidate_layout']=np.asarray(X).tolist(); diff=np.asarray(X)-sim.cnt.T
        row['added_replicas']=int(np.maximum(diff,0).sum());row['removed_replicas']=int(np.maximum(-diff,0).sum());state['during_apply']=True
        try:return apply(sim,X)
        finally:state['during_apply']=False
    def audited_track(sim,kind,a):
        if sim is state['clone'] and sim.in_window(sim.now):
            xl=sim.__dict__.get('_xl',[])
            ent=xl[-1:] if kind=='state' and xl else (xl[-len(a.sizes):] if kind=='enqueue' and xl and hasattr(a,'sizes') and a.sizes and len(xl)>=len(a.sizes) else [])
            mb=sum(size for i,j,size in ent if i!=j and sim.net.hosts[i]!=sim.net.hosts[j]);row=state['record']
            if mb:
                if kind=='state':key='cross_handoff_mb'
                elif state['during_apply']:
                    key='cross_apply_relocation_mb';row['apply_relocation_count']+=1
                else:
                    key='cross_later_relocation_mb';row['later_relocation_count']+=1
                row[key]+=mb;row['cross_first10_mb' if sim.now-row['time']<10 else 'cross_later_mb']+=mb
        return track(sim,kind,a)
    def audited_done(sim,ins,token,c):
        if sim is not state['clone'] or ins.run is None or ins.token!=token:return done(sim,ins,token,c)
        if ins.run.task==0 and sim.in_window(sim.now):state['record']['decode_completions_by_node'][ins.node]+=1
        parents.append((ins.run.req.id,ins.run.task))
        try:return done(sim,ins,token,c)
        finally:parents.pop()
    def audited_at(sim,t,kind,a=None,b=None,c=None):
        if sim is state['clone'] and kind=='state' and sim.in_window(sim.now):
            xl=sim.__dict__.get('_xl',[])
            if not xl:raise ValueError('missing state source')
            i,j,mb=xl[-1]
            if a.wf.parents[b] and parents and parents[-1][0]==a.id and parents[-1][1]==0:
                state['record']['decode_handoff_count']+=1
                if i!=j and sim.net.hosts[i]!=sim.net.hosts[j]:state['record']['decode_cross_handoff_count']+=1
            if i!=j and sim.net.hosts[i]!=sim.net.hosts[j]:
                if not a.wf.parents[b]:key='cross_root_mb'
                elif parents and parents[-1][0]==a.id and parents[-1][1]==0:key='cross_decode_analyse_mb'
                elif parents and parents[-1][0]==a.id and parents[-1][1] in (1,2):key='cross_analyse_join_mb'
                else:raise ValueError('unknown handoff source')
                state['record'][key]+=mb
        return at(sim,t,kind,a,b,c)
    with patch.object(o3s,'_score_clone',audited_score),patch.object(Sim,'_track_transfer',audited_track),patch.object(Sim,'apply_placement',audited_apply),patch.object(Sim,'_ev_done',audited_done),patch.object(Sim,'_at',audited_at):new=run(seed)
    for arm in ('f7','reroute','placement_reroute'):
        for key in ('event_hash','avg_makespan','p99_makespan','n_completed'):
            if new['arms'][arm][key]!=old['arms'][arm][key]:raise ValueError('replay mismatch '+arm+' '+key)
    rows=[x for x in old['arms']['placement_reroute']['decisions'] if x['scores']]; expected=[(r['time'],s) for r in rows for s in r['scores']]
    if len(records)!=len(expected):raise ValueError(f'forecast count mismatch {len(records)} != {len(expected)}')
    for record,(when,exp) in zip(records,expected):
        if abs(record['time']-when)>1e-9 or abs(record['area']-exp['area'])>1e-7*max(1,abs(exp['area'])) or abs(record['cross_total']-exp['cross_mb'])>1e-7*max(1,abs(exp['cross_mb'])):raise ValueError('forecast score mismatch')
        record['name']=exp['name']
    return {'seed':seed,'records':records,'replayed_hash':new['arms']['placement_reroute']['event_hash']}

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('seed',type=int);a=p.parse_args();out=ROOT/'results/host-network/video-forecast-traffic';out.mkdir(parents=True,exist_ok=True)
 data=audit(a.seed);(out/f's{a.seed}.json').write_text(json.dumps(data,indent=1));print('finished',a.seed,'forecasts',len(data['records']),flush=True)
