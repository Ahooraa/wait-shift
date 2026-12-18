import argparse, csv, gzip, json, math, statistics, subprocess, sys
from pathlib import Path
DEFAULT_ROOT=Path(__file__).resolve().parents[3]/'results/host-network/f7-timing-aware-conversion-v1/stage1'
DEFAULT_OUT=Path(__file__).resolve().parent/'task-start-streamed-comparison.csv'
JQ_FILTER='fromstream(2|truncate_stream(inputs | select(.[0][0]=="task_trace" or .[0][0]=="task_moves" or .[0][0]=="request_log"))) | select((type=="array" and length==9) or (type=="array" and length==4 and (.[3]|type)=="boolean") or (type=="array" and length==5 and (.[0]|type)=="number" and (.[1]|type)=="number" and (.[3]|type)=="number"))'

def durations_before(capture, now):
    wf=capture['study_samples']
    # All requests use the same MapReduce task graph. Function IDs are split=3, map=0, shuffle=2, reduce=1.
    funcs=[int(x) for x in next(iter(wf.values()))['observable_state']['active_workflows'][0]['functions']]
    hist={f:[] for f in set(funcs)}; trace_index={}
    for r in capture['task_trace']:
        end=float(r[7]); start=float(r[6]); task=int(r[2])
        trace_index[(int(r[0]),task)]=r
        if end<=now and task<len(funcs) and end>=start:
            hist[funcs[task]].append(end-start)
    means={f:(sum(v)/len(v) if v else 0.1) for f,v in hist.items()}
    return funcs,hist,means,trace_index

def residual(hist, mean, age):
    surv=[d-age for d in hist if d>age]
    return sum(surv)/len(surv) if surv else mean

def schedule_jobs(state, f, node, jobs, add_delay=0.0, remove_idle=0):
    now=float(state['time_s']); nf=len(state['counts']); n=int(state['counts'][f][node])
    busy=[float(x) for x in state['busy_elapsed_s'][node][f]]
    mu=state['_means'].get(f,0.1)
    # F7 models each busy replica with the function mean residual. Snapshot exposes counts and busy ages.
    avail=[now+mu for _ in busy]
    idle=max(0,n-len(busy)-remove_idle)
    avail += [now]*idle
    if add_delay>0: avail.append(now+add_delay)
    if not avail: return {}
    result={}
    for key,ready in sorted(jobs.items(),key=lambda x:(x[1],x[0])):
        i=min(range(len(avail)),key=lambda j:avail[j])
        start=max(float(ready),avail[i]); result[key]=start; avail[i]=start+mu
    return result

def estimate(state, capture, pair):
    now=float(pair['decision_time_s']); node=int(pair['node']); rec=int(pair['recipient_function']); donor=int(pair['tested_conversion_donor']); nf=len(state['counts'])
    funcs,hist,means,trace_index=durations_before(capture,now); state['_means']=means
    jobs_rec={}; jobs_donor={}; near_ids=set(); donor_ids=set()
    # Current queues are fixed to their captured node. Local shuffle queue members are identifiable tasks.
    for k in range(len(state['counts'][0])):
        for entry in state['queues'][k*nf+rec]:
            rid,task,ready=int(entry[0]),int(entry[1]),float(entry[2])
            jobs_rec[(rid,task,k)]=ready
    for w in state['active_workflows']:
        if w['plan'] is None: continue
        rid=int(w['request_id']); not_started=set(map(int,w['not_started'])); pending=list(map(int,w['pending']))
        for t,fun in enumerate(w['functions']):
            f=int(fun)
            if t not in not_started: continue
            if f==rec and len(w['parents'][t])>=2 and int(w['plan'][t])==node and pending[t]==1:
                mp=[int(x) for x in w['parents'][t] if int(w['functions'][int(x)])==0]
                missing=[x for x in mp if (x in not_started and pending[x]>0) or x not in not_started]
                if len(missing)==1:
                    parent=missing[0]
                    # Estimate last map completion from past-only service durations when it is running.
                    if parent not in not_started:
                        trace=trace_index.get((rid,parent))
                        if trace is None: continue
                        age=max(0.0,now-float(trace[6])); rem=residual(hist.get(0,[]),means.get(0,.1),age)
                        source=int(w['plan'][parent]); same=state['hosts'][source]==state['hosts'][node]
                        size=next((float(z) for a,b,z in w['edge_sizes_mb'] if int(a)==parent and int(b)==t),0.0)
                        ready=now+rem+size/(2000.0 if same else 120.0)
                    else:
                        # Last map is ready but queued upstream. Use the saved F7 plan and a conservative mean service time.
                        ready=now+means.get(0,.1)
                    jobs_rec[(rid,t,node)]=ready; near_ids.add((rid,t,node))
            if f==donor and int(w['plan'][t])==node:
                parents=list(map(int,w['parents'][t])); p=pending[t]
                if p==0:
                    ready=now
                elif p==1:
                    missing=[x for x in parents if x not in not_started]
                    if len(missing)!=1: continue
                    parent=missing[0]
                    tr=trace_index.get((rid,parent))
                    if tr is not None:
                        pf=funcs[parent]; age=max(0,now-float(tr[6])); ready=now+residual(hist.get(pf,[]),means.get(pf,.1),age)
                    elif parent in not_started and pending[parent]==0:
                        ready=now+means.get(funcs[parent],.1)
                    else: continue
                else: continue
                jobs_donor[(rid,t,node)]=ready; donor_ids.add((rid,t,node))
    pred={}
    for f,jobs,label in ((rec,jobs_rec,'r'),(donor,jobs_donor,'d')):
        if not jobs: continue
        for k in sorted({key[2] for key in jobs}):
            local={key:ready for key,ready in jobs.items() if key[2]==k}
            pred[(label,'keep')].update(schedule_jobs(state,f,k,local)) if (label,'keep') in pred else pred.__setitem__((label,'keep'),schedule_jobs(state,f,k,local))
            if k==node and label=='r':
                alt=schedule_jobs(state,f,k,local,add_delay=float(state['cold_start_s'][f]))
                pred.setdefault((label,'convert'),{}).update(alt)
            elif k==node and label=='d':
                alt=schedule_jobs(state,f,k,local,remove_idle=1)
                pred.setdefault((label,'convert'),{}).update(alt)
            else: pred.setdefault((label,'convert'),{}).update(pred[(label,'keep')])
    return pred,jobs_rec,jobs_donor,near_ids,donor_ids

def stream_branch(path, keys, threshold=None):
    gz=subprocess.Popen(['gzip','-cd',str(path)],stdout=subprocess.PIPE)
    jq=subprocess.Popen(['jq','--stream','-c',JQ_FILTER],stdin=gz.stdout,stdout=subprocess.PIPE,text=True)
    gz.stdout.close(); starts={}; moves={}; tail=set(); enters=exits=0; reqkeep={}
    for line in jq.stdout:
        row=json.loads(line)
        if len(row)==9:
            key=(int(row[0]),int(row[2]));
            if key in keys: starts[key]=(int(row[4]),float(row[5]),float(row[6]),float(row[7]))
        elif len(row)==5 and isinstance(row[0],(int,float)):
            key=(int(row[0]),int(row[1]));
            if key in keys: moves.setdefault(key,[]).append((float(row[2]),float(row[3])))
        elif len(row)==4 and isinstance(row[3],bool):
            rid=int(row[0]); ms=float(row[2])
            if threshold is not None and ms>threshold: tail.add(rid)
            reqkeep[rid]=ms
    jq.wait(); gz.wait()
    return starts,moves,tail,reqkeep

def main():
    parser=argparse.ArgumentParser(description='Stream saved keep/convert replay records and compare task starts.')
    parser.add_argument('--root',type=Path,default=DEFAULT_ROOT,help='Stage-1 replay directory')
    parser.add_argument('--out',type=Path,default=DEFAULT_OUT,help='Output CSV path')
    args=parser.parse_args(); root=args.root; out=args.out
    paths=sorted(root.glob('s*/pairs/*.summary.json'),key=lambda p:(int(p.parent.parent.name[1:]),p.name)); rows=[]; active_seed=None; capture=None
    if not paths: raise SystemExit(f'no pair summaries found under {root}')
    for idx,p in enumerate(paths,1):
        pair=json.loads(p.read_text()); seed=int(pair['seed']); tag=pair['stratum']
        if not pair.get('native_replay_and_prefix_checks_passed'):
            raise RuntimeError(f'native replay/prefix gate failed: seed={seed}, stratum={tag}')
        if seed!=active_seed:
            print('loading capture',seed,flush=True)
            if capture is not None: del capture
            cap=root/f's{seed}'/'timing-policy-capture.json.gz'
            with gzip.open(cap,'rt') as f: capture=json.load(f)
            active_seed=seed
            print('capture loaded',seed,flush=True)
        state=capture['study_samples'][tag]['observable_state']; pred,jr,jd,near,dkeys=estimate(state,capture,pair)
        print('estimated',idx,seed,tag,'jobs',len(jr),len(jd),flush=True)
        keys={(a,b) for a,b,_ in set(jr)|set(jd)}
        # branch pair files
        stem=p.name.replace('.summary.json','')
        keep_path=p.with_name(stem+'.keep.json.gz'); conv_path=p.with_name(stem+'.convert.json.gz')
        print('stream keep',idx,flush=True)
        kstart,kmoves,ktail,kreq=stream_branch(keep_path,keys,float(pair['keep_p99_s']))
        print('stream convert',idx,flush=True)
        cstart,cmoves,ctail,creq=stream_branch(conv_path,keys,float(pair['keep_p99_s']))
        if kreq.keys()!=creq.keys():
            raise RuntimeError(f'completed request cohort mismatch: seed={seed}, stratum={tag}')
        matched=sorted(set(kstart)&set(cstart)); recmatched=[k for k in matched if k in {(a,b) for a,b,_ in jr}]; donmatched=[k for k in matched if k in {(a,b) for a,b,_ in jd}]
        def stats(ks,label):
            diffs=[]; actual_earlier=0; node_match=0; abs_err=[]
            for key in ks:
                a=kstart[key]; b=cstart[key]; diffs.append(b[2]-a[2]); actual_earlier+=b[2]<a[2]-1e-9; node_match+=a[0]==b[0]
                for arm,actual,starts in [('keep',a,pred.get((label,'keep'),{})),('convert',b,pred.get((label,'convert'),{}))]:
                    # pred keys include node for local queued tasks; key lookup is unique by rid/task at planned node
                    candidates=[v for (rid,t,n),v in starts.items() if (rid,t)==key]
                    if candidates: abs_err.append(abs(actual[2]-candidates[0]))
            return len(ks),actual_earlier,node_match,(sum(diffs)/len(diffs) if diffs else None),(sum(abs_err)/len(abs_err) if abs_err else None)
        delta_enters=sum(rid not in ktail and rid in ctail for rid in kreq)
        delta_exits=sum(rid in ktail and rid not in ctail for rid in kreq)
        rec=stats(recmatched,'r'); don=stats(donmatched,'d')
        keep_p99=float(pair['keep_p99_s']); p99_delta=float(pair['p99_delta_convert_minus_keep_s']); p99_pct=100*p99_delta/keep_p99 if keep_p99 else 0.0
        p99_class='material win' if p99_pct < -1 else 'material harm' if p99_pct > 1 else 'tie'
        rows.append({'seed':seed,'stratum':tag,'n_completed':pair['n_completed'],'native_replay_and_prefix_checks_passed':pair['native_replay_and_prefix_checks_passed'],'recipient_task_state_observations':rec[0],'recipient_convert_started_earlier_n':rec[1],'recipient_same_node_both_n':rec[2],'recipient_mean_actual_start_delta_s':rec[3],'recipient_mean_per_pair_start_prediction_MAE_s':rec[4],'donor_task_state_observations':don[0],'donor_convert_started_earlier_n':don[1],'donor_same_node_both_n':don[2],'donor_mean_actual_start_delta_s':don[3],'donor_mean_per_pair_start_prediction_MAE_s':don[4],'keep_p99_s':keep_p99,'convert_p99_s':float(pair['convert_p99_s']),'p99_delta_s':p99_delta,'p99_delta_pct':p99_pct,'p99_classification_1pct':p99_class,'tail_entrants_vs_keep_cutoff':delta_enters,'tail_exits_vs_keep_cutoff':delta_exits})
        print(idx,'/',len(paths),seed,tag,'rec',rec,'don',don,'tail',delta_enters,delta_exits,flush=True)
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print('WROTE',out,'rows',len(rows))
if __name__=='__main__': main()
