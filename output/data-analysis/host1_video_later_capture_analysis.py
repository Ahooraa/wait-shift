"""Summarize the frozen F7 later-callback opportunity capture."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT/'results/host-network/host1-video-later-capture'
OUT=ROOT/'results/host-network/host1-video-later-capture/analysis.json'

def constraints(layout, bank):
    obs=bank['observation']; x=np.asarray(layout,dtype=int)
    cur=np.asarray(bank['current'],dtype=int); target=np.asarray(bank['target'],dtype=int)
    weights=np.asarray([f[2] for f in obs['functions']],float); cap=np.asarray(obs['capacity'],float)
    fails=[]
    if (x@weights>cap+1e-9).any():fails.append('capacity')
    if not np.array_equal(x.sum(0),target.sum(0)):fails.append('count_preservation')
    adds=int(np.maximum(x-cur,0).sum()); rems=int(np.maximum(cur-x,0).sum())
    if adds>int(np.maximum(target-cur,0).sum()):fails.append('addition_budget')
    if rems>int(np.maximum(cur-target,0).sum()):fails.append('removal_budget')
    if (x.sum(0)<1).any():fails.append('stage_coverage')
    return fails

def main():
    allrows=[]; summaries=[]; rejection=Counter()
    for path in sorted(DATA.glob('650.vid.s*.json')):
        d=json.loads(path.read_text()); seed=d['baseline']['seed']; level=d['baseline']['demand']
        callbacks=d['callbacks']; feasible_count=qual_count=0; later_qual=0; first={}; per=[]
        for i,b in enumerate(callbacks):
            flows=b['qualifying_paths']; candidate=b['candidate_slots'][-1]
            routed=candidate.get('detail',{}).get('ranked_pair')
            target_feasible=False
            for f in flows:
                pf,cf,sh,dh=f['pair'];t=np.asarray(b['target']);hosts=np.asarray(b['observation']['node_to_machine'])
                for src in np.flatnonzero((hosts==sh)&(t[:,pf]>0)):
                    for dst in np.flatnonzero((hosts==dh)&(t[:,cf]>0)):
                        if src==dst:continue
                        x=t.copy();x[src,pf]-=1;x[dst,pf]+=1;x[dst,cf]-=1;x[src,cf]+=1
                        bad=constraints(x,b)
                        if not bad:target_feasible=True
                        else:rejection.update(bad)
            cross_in=sum(float(h['mb']) for h in b['routing_history_60s'] if h['source_host']!=h['destination_host'])
            cross_out=sum(float(h['mb']) for h in b['handoffs_following'] if h['source_host']!=h['destination_host'])
            persistent=[]
            for f in flows:
                pf,cf,sh,dh=f['pair']
                amount=sum(float(h['mb']) for h in b['handoffs_following'] if [h['pf'],h['cf'],h['source_host'],h['destination_host']]==[pf,cf,sh,dh])
                if amount>0:persistent.append(amount)
            has=bool(flows); qualifies=has and target_feasible
            if has:qual_count+=1
            if qualifies:feasible_count+=1
            if qualifies and len(flows):later_qual+=1
            per.append({'time_s':b['observation']['time'],'callback_index':i+1,'phase':'first' if i==0 else 'later',
                        'cross_host_mb_past':cross_in,'qualifying_paths':flows,'feasible_exchange_targets_path':target_feasible,
                        'cross_host_mb_following':cross_out,'path_persisted_mb':sum(persistent),
                        'slot_status':{x['slot']:x['status'] for x in b['candidate_slots']},
                        'slot_details':b['candidate_slots']})
        m=d['baseline']['metrics'];res=d['baseline']['resources']
        summaries.append({'seed':seed,'demand':level,'callbacks':len(callbacks),'qualifying_path_callbacks':qual_count,
                          'feasible_targeted_exchange_callbacks':feasible_count,'F7_p99_s':m.get('p99_makespan'),
                          'F7_cross_host_MB_run':res.get('cross_host_mb'),
                          'F7_cross_host_MB_per_completion':res.get('cross_host_mb',0)/max(1,m.get('n_completed',0)),
                          'completed':m.get('n_completed'),'callbacks_detail':per})
    for level in ('medium','high'):
        cells=[x for x in summaries if x['demand']==level]
        qualifying_seeds=sum(x['feasible_targeted_exchange_callbacks']>0 for x in cells)
        print(level,'traces',len(cells),'callback opportunities',sum(x['feasible_targeted_exchange_callbacks'] for x in cells),
              'traces with opportunity',qualifying_seeds,'gate>=3',qualifying_seeds>=3)
    print('rejection reasons among enumerated targeted exchanges',dict(rejection))
    OUT.write_text(json.dumps({'study':'HOST-1 Video later scheduled re-layout opportunity capture','traces':summaries,
                               'rejection_reason_counts':dict(rejection)},indent=2)+'\n')
    print(OUT)
if __name__=='__main__':main()
