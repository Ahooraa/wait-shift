"""Reserve metadata-only Azure windows for the F7 router comparison."""
from __future__ import annotations
import json, re, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
OUT=ROOT/'results/host-network/transformer-router-v1'
APPS=('690.ml','660.map-reduce')
SPAN=16; MIN_GAP=30
EXCLUDED={1100,1101,1102,1103,1201,1202,1203,1204,1205,1206}
def field(prefix,name):
 m=re.search(rf'"{re.escape(name)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)',prefix)
 if not m:return None
 tok=m.group(1)
 if tok.startswith('"'):return json.loads(tok)
 try:return int(tok)
 except ValueError:return float(tok)
def segments(obj):
 stack=[obj]
 while stack:
  x=stack.pop()
  if isinstance(x,dict):
   if 'trace_row' in x and 'trace_offset_min' in x:
    try:yield int(x['trace_row']),int(x['trace_offset_min'])
    except (ValueError,TypeError):pass
   stack.extend(x.values())
  elif isinstance(x,list):stack.extend(x)
def main():
 listing=subprocess.run(['rg','--no-ignore','-l','"trace_row"','results','--glob','*.json'],cwd=ROOT,capture_output=True,text=True,check=True).stdout.splitlines()
 prior_windows=set(); prior_seeds={a:set() for a in APPS}
 for rel in listing:
  p=ROOT/rel
  try:pre=p.open('rb').read(8192).decode('utf8','replace')
  except OSError:continue
  a=field(pre,'app'); s=field(pre,'seed'); row=field(pre,'trace_row'); off=field(pre,'trace_offset_min')
  if a in prior_seeds and s is not None:prior_seeds[a].add(int(s))
  if row is not None and off is not None:prior_windows.add((int(row),int(off)))
 manifests=sorted((ROOT/'results').rglob('*seed-reservation.json'))
 for p in manifests:
  try:o=json.loads(p.read_text())
  except (OSError,json.JSONDecodeError):continue
  prior_windows.update(segments(o))
  if isinstance(o,dict) and 'seeds' in o:
   if any(a in o.get('apps',[]) for a in APPS):
    for a in APPS:
     if a in o.get('apps',[]):prior_seeds[a].update(int(s) for s in o['seeds'] if str(s).isdigit())
 from testbed import sebs_scenario
 chosen=[]; seed=1211
 while len(chosen)<4:
  if seed in EXCLUDED or any(seed in prior_seeds[a] for a in APPS):seed+=1;continue
  try:_,row,off,ptm=sebs_scenario.azure_series(seed,SPAN)
  except RuntimeError:seed+=1;continue
  blocked=any(r==row and abs(off-old)<MIN_GAP for r,old in prior_windows)
  blocked|=any(r==row and abs(off-old)<MIN_GAP for x in chosen for r,old in [(x['trace_row'],x['trace_offset_min'])])
  if blocked:seed+=1;continue
  chosen.append({'seed':seed,'trace_row':int(row),'trace_offset_min':int(off),'trace_span_min':SPAN,'trace_peak_to_mean':float(ptm)})
  seed+=1
 OUT.mkdir(parents=True,exist_ok=True)
 obj={'study':'transformer-router-v1','status':'training_and_evaluation_windows_reserved_before_outcomes','reserved_on':'2026-11-28','metadata_only':True,'archived_result_rows_scanned':len(listing),'reservation_manifests_scanned':len(manifests),'scan_method':'Read only app, seed, trace row and offset from the first 8192 bytes of archived result JSON; read trace-row/offset pairs from reservation manifests. Candidate windows generated from Azure trace metadata only; no outcomes used.','minimum_same_row_start_gap_min':MIN_GAP,'apps':list(APPS),'training_seeds':[x['seed'] for x in chosen[:2]],'evaluation_seeds':[x['seed'] for x in chosen[2:]],'seeds':[x['seed'] for x in chosen],'segments':{str(x['seed']):[{'app':a,**{k:x[k] for k in ('trace_row','trace_offset_min','trace_span_min','trace_peak_to_mean')}} for a in APPS] for x in chosen},'demand':'nominal rho=0.5, uncapped','node_count':10,'capacity_model':'CAP-W2 rounded','network_model':'HOST-1','note':'Development seeds only. First two metadata-selected windows are training; last two are reserved untouched for one-time evaluation. Same Azure segment paired across ML and MapReduce; windows are separated from archived/reserved same-row windows by at least 30 minutes.'}
 (OUT/'seed-reservation.json').write_text(json.dumps(obj,indent=2)+'\n')
 print(json.dumps({k:obj[k] for k in ('archived_result_rows_scanned','reservation_manifests_scanned','seeds','segments')},indent=2))
if __name__=='__main__':main()
