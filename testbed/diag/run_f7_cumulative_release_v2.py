"""Run one reserved trace under F7, the frozen 12 policy and higher-budget 24 policy."""
import argparse, json, sys
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from testbed.diag.f7_cumulative_release import run_one

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--app',required=True);ap.add_argument('--seed',type=int,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
 manifest=json.loads((ROOT/'results/host-network/f7-cumulative-release-v2/trace-reservation.json').read_text())
 expected=next(x for x in manifest['matched_seed_pairs'] if x['seed']==a.seed)
 arms={}
 for name,budget,percb in [('f7',0,4),('release12',12,4),('release24',24,8)]:
  r=run_one(a.app,a.seed,budget,expected,percb)
  arms[name]=r
 for name in ('release12','release24'):
  assert arms[name]['n_arrived']==arms['f7']['n_arrived']
  assert arms[name]['n_completed']==arms['f7']['n_completed']
  assert arms[name]['n_unfinished']==arms['f7']['n_unfinished']==0
  assert arms[name]['request_ids_sha256']==arms['f7']['request_ids_sha256']
  assert arms[name]['resources']['window_s']==arms['f7']['resources']['window_s']
  assert arms[name]['resources']['provisioned_capacity_s']>0
  arms[name]['saving_fraction']=float(1-arms[name]['resources']['provisioned_capacity_s']/arms['f7']['resources']['provisioned_capacity_s'])
  arms[name]['p99_ratio']=float(arms[name]['p99_makespan']/arms['f7']['p99_makespan'])
  arms[name]['joint_pass']=bool(arms[name]['saving_fraction']>=.05 and arms[name]['p99_ratio']<=1.05)
 a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps({'app':a.app,'seed':a.seed,'trace_row':expected['trace_row'],'trace_offset_min':expected['trace_offset_min'],'arms':arms},indent=2)+'\n')
 r12=arms['release12'];r24=arms['release24']
 print(a.app,a.seed,'save12',r12['saving_fraction'],'save24',r24['saving_fraction'],'p99ratio24',r24['p99_ratio'],'pass24',r24['joint_pass'],flush=True)
if __name__=='__main__':main()
