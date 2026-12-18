"""Metadata-only reservation for the higher-budget cumulative-release comparison."""

from __future__ import annotations

import gzip, json, os, re
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from testbed import sebs_scenario as S
from testbed.diag.reserve_f7_node_join_bottleneck_v1 import field,collect_manifest_metadata

OUT=ROOT/'results/host-network/f7-cumulative-release-v2'
HELD={7,8,9,10}; APPS=['690.ml','660.map-reduce']

def main():
 if OUT.exists():raise FileExistsError(OUT)
 useds=set(); windows=set(); nfiles=nman=0
 for base in (ROOT/'results',Path.home()/'testbed-results'):
  if not base.exists():continue
  for d,_,names in os.walk(base):
   for name in names:
    if not name.endswith(('.json','.json.gz','.jsonl','.jsonl.gz')):continue
    path=Path(d)/name
    mt=re.search(r'(?:^|[._-])s(\d+)(?:[._-]|$)',name)
    if mt:useds.add(int(mt.group(1)))
    opener=gzip.open if name.endswith('.gz') else open
    try:
     with opener(path,'rb') as f: prefix=f.read(65536).decode('utf-8','replace')
     nfiles+=1; s=field(prefix,'seed'); row=field(prefix,'trace_row'); off=field(prefix,'trace_offset_min')
     if s is not None:useds.add(int(s))
     if row is not None and off is not None:windows.add((int(row),float(off)))
     if 'reservation' in name.lower() or 'manifest' in name.lower():
      try: collect_manifest_metadata(json.loads(prefix),useds,windows); nman+=1
      except json.JSONDecodeError:pass
    except (OSError,EOFError,UnicodeError) as e:raise RuntimeError(f'metadata scan failed: {path}: {e}')
 selected=[];seed=5003
 while len(selected)<3:
  if seed in useds or seed in HELD:seed+=1;continue
  try:_,row,off,ptm=S.azure_series(seed,16)
  except RuntimeError:seed+=1;continue
  if any(r==row and abs(off-old)<60 for r,old in windows):seed+=1;continue
  selected.append(dict(seed=seed,trace_row=int(row),trace_offset_min=int(off),trace_span_min=16,trace_peak_to_mean=float(ptm)))
  useds.add(seed);windows.add((int(row),float(off)));seed+=1
 m=dict(study='f7-cumulative-release-v2-higher-budget',metadata_only=True,reserved_on='2026-12-09',training_only=True,apps=APPS,matched_seed_pairs=selected,rho_nominal=.5,peak_tasks_cap=300,n_nodes=10,capacity_model='CAP-W2',network_model='HOST-1',warmup_s=60,measurement_window_s=900,held_out_excluded=[7,8,9,10],metadata_files_scanned=nfiles,reservation_manifests_scanned=nman,roots_scanned=[str(ROOT/'results'),str(Path.home()/'testbed-results')],outcome_values_used=False,minimum_same_row_gap_min=60)
 OUT.mkdir(parents=True,exist_ok=False);(OUT/'trace-reservation.json').write_text(json.dumps(m,indent=2)+'\n')
 print(json.dumps(m,indent=2))
if __name__=='__main__':main()
