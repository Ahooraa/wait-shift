"""Post-hoc decomposition and fixed ablations of saved matched candidate banks."""
from collections import defaultdict
from itertools import combinations
import numpy as np
from dfps.exchange_scorer import score_layouts
from testbed.diag.coverage_placement_preflight import ROOT,read,write
from testbed.diag.run_coverage_placement import verify,result_path
from testbed.diag.evaluate_exchange_scorer import check_freeze

OUT=ROOT/'output/data-analysis/exchange-scorer'

def components(obs,layouts,counts):
    cur=np.asarray(obs['current_layout'],float);q=np.asarray(obs['queues'],float)
    fn=np.asarray(obs['functions'],float);hosts=np.asarray(obs['node_to_machine'])
    busy=np.zeros_like(cur)
    for i,tokens in enumerate(obs['containers']):
        for f,state,_,_ in tokens:busy[i,int(f)]+=state==2
    incoming=60*fn[:,3][None,:]*cur/np.maximum(cur.sum(0),1)[None,:]
    edges=np.zeros((len(fn),len(fn)))
    for wf in obs['workflows']:
        for u,v,_ in wf['edges']:edges[wf['functions'][u],wf['functions'][v]]+=wf['rate']
    dw=np.clip(edges.sum(0)/np.maximum(fn[:,3],1e-12),0,1)
    out=[]
    for x in layouts:
        host=np.array([x[hosts==h].sum(0) for h in hosts]); cap=np.maximum(x+.5*np.maximum(0,host-x),.5)
        qcost=(q*fn[:,0]/cap);icost=(incoming*fn[:,0]/cap);bcost=(busy*fn[:,0]/cap)
        out.append(dict(queue=float(qcost.sum()),incoming=float(icost.sum()),busy_work=float(bcost.sum()),downstream=float(((qcost+icost+bcost)*dw).sum()),startup=float((np.maximum(0,x-cur)*fn[:,1]).sum()),busy_donor=float((np.maximum(0,busy-x)*fn[:,0]).sum())))
    score=score_layouts(obs,layouts,counts)
    assert np.allclose([sum(d.values()) for d in out],score,rtol=1e-12,atol=1e-9)
    return out,score

def main():
    check_freeze(); rows=[]
    for c in verify()['cases']:
        case=c['case']; src=read(ROOT/case['path']); keys=c['picks'];x=np.asarray([c['layouts'][k] for k in keys]); com,s=components(src['bank']['observation'],x,c['counts'])
        native=read(result_path(c,c['native']))['metrics']['p99_makespan']; p=np.asarray([read(result_path(c,k))['metrics']['p99_makespan'] for k in keys]); selected=int(np.argmin(s));best=int(np.argmin(p))
        labels=np.where(p<=.98*native,'win',np.where(p>=1.02*native,'harm','near'))
        variants={'full':s}
        # Drop a term without refitting. This shows mathematical sensitivity,
        # not evidence that the resulting rule generalizes.
        for term in com[0]: variants['drop_'+term]=s-np.asarray([d[term] for d in com])
        predictions={name:int(np.argmin(v)) for name,v in variants.items()}
        rows.append(dict(app=case['app'],seed=case['seed'],trace_row=case['trace_row'],decision=case['decision'],native_p99=native,selected=selected,best=best,labels=labels.tolist(),p99=p.tolist(),scores=s.tolist(),components=com,predictions=predictions))
    summary={}
    for app in sorted({r['app'] for r in rows}):
        rr=[r for r in rows if r['app']==app];d={}
        for v in rr[0]['predictions']:
            picks=[r['predictions'][v] for r in rr];pct=np.array([100*(r['p99'][i]/r['native_p99']-1) for r,i in zip(rr,picks,strict=True)])
            d[v]=dict(win=int(sum(pct<=-2)),harm=int(sum(pct>=2)),geomean_pct=float(100*np.expm1(np.mean(np.log1p(pct/100)))))
        summary[app]=d
    write(OUT/'component-diagnosis.json',dict(scope='post-hoc sensitivity only',summary=summary,rows=rows));print(summary)
if __name__=='__main__':main()
