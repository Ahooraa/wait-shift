"""Select training decision states by pre-outcome candidate queue/transfer spread."""
import json
from pathlib import Path
import numpy as np
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from testbed.diag.host1_routing_headroom import scenario

OUT=ROOT/'results/host-network/transformer-router-v1'
APPS=('690.ml','660.map-reduce')
KINDS=('root','single_parent_late_bind')
N_PER_STRATUM=2

def enrich(row, exec_mean):
 candidates=row['candidates']; f=int(row['function'])
 scores=[]
 for c in candidates:
  q=int(c['queue']); idle=int(c['idle']); n=int(c['replicas'])
  wait=0.0 if idle>q else (q+1-idle)*exec_mean/max(n,1)
  scores.append((float(c['transfer_s'])+wait, float(c['transfer_s']), wait, int(c['node'])))
 score_span=max(x[0] for x in scores)-min(x[0] for x in scores)
 transfer_span=max(x[1] for x in scores)-min(x[1] for x in scores)
 wait_span=max(x[2] for x in scores)-min(x[2] for x in scores)
 row['_feature_spread']={'score_span_s':score_span,'transfer_span_s':transfer_span,'wait_span_s':wait_span}
 row['_predicted_scores']=[{'node':x[3],'sum_s':x[0],'transfer_s':x[1],'wait_s':x[2]} for x in scores]
 return row

def main():
 manifest=json.loads((OUT/'seed-reservation.json').read_text()); selected=[]
 for seed in manifest['training_seeds']:
  for app in APPS:
   sc,_,_=scenario(app,seed)
   means=np.array([f.exec_time for f in sc.functions],float)
   path=OUT/'training'/f'{app}.s{seed}.jsonl'
   groups={k:[] for k in KINDS}
   for line in path.open():
    row=json.loads(line)
    if row['kind'] in groups and len(row['candidates'])>=3:
     groups[row['kind']].append(enrich(row,float(means[int(row['function'])])))
   for kind,rows in groups.items():
    rows.sort(key=lambda r:(r['_feature_spread']['score_span_s'],r['_feature_spread']['transfer_span_s'],r['_feature_spread']['wait_span_s']),reverse=True)
    chosen=[]; used=set()
    for row in rows:
     ident=(row['request'],row['task'])
     if ident in used:continue
     if chosen and min(abs(row['time_s']-x['time_s']) for x in chosen)<30:continue
     chosen.append(row);used.add(ident)
     if len(chosen)==N_PER_STRATUM:break
    if len(chosen)<N_PER_STRATUM:raise RuntimeError(f'insufficient informative states: {app}/{seed}/{kind}')
    for row in chosen:
     scored=sorted(row['_predicted_scores'],key=lambda x:(x['sum_s'],x['transfer_s'],x['node']))
     f7=int(row['chosen_node'])
     # Candidate panel contains F7, predicted best, transfer extreme, and queue-wait extreme, deduplicated.
     order=[f7,scored[0]['node'],min(scored,key=lambda x:(x['transfer_s'],x['node']))['node'],max(scored,key=lambda x:(x['wait_s'],-x['node']))['node']]
     panel=[]
     for node in order:
      if node not in panel:panel.append(node)
     for item in scored:
      if item['node'] not in panel:panel.append(item['node'])
      if len(panel)>=min(4,len(row['candidates'])):break
     row['outcome_candidate_nodes']=panel
     row['selection_rule']='top pre-outcome spread by current queue/service plus HOST-1 transfer; at least 3 feasible candidates; 30 s separation within stratum'
     selected.append(row)
 out=OUT/'counterfactual-selection.json';out.write_text(json.dumps({'status':'selected_without_outcomes','training_seeds':manifest['training_seeds'],'evaluation_seeds_untouched':manifest['evaluation_seeds'],'per_stratum':N_PER_STRATUM,'candidate_panel_size_max':4,'selection_metric':'range of decision-time queue/service estimate plus transfer, with transfer and wait spreads as tie-breaks','states':selected},indent=2)+'\n')
 print(json.dumps({'selected':len(selected),'by_kind':{k:sum(x['kind']==k for x in selected) for k in KINDS},'min_panel':min(len(x['outcome_candidate_nodes']) for x in selected),'max_panel':max(len(x['outcome_candidate_nodes']) for x in selected),'manifest':str(out)},indent=2))
if __name__=='__main__':main()
