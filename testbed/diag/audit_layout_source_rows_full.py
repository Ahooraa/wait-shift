"""Deterministic full-file metadata audit; no simulator outcome evaluation."""
import collections, gzip, hashlib, json, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from testbed.sebs_scenario import azure_series
ROW=re.compile(rb'"(?:trace_row|azure_row)"\s*:\s*(\d+)')
OUT=re.compile(rb'"(?:p99_makespan|avg_makespan|event_hash|paired_against_f7|outcomes)"\s*:')
RES=re.compile(rb'"(?:reserved_seeds|validation_seeds|evaluation_seeds|training_seeds|windows)"\s*:')
AZ=re.compile(rb'(?:F1_dev|Azure F1|azure)',re.I)
SUFFIX=('.json','.jsonl','.json.gz','.jsonl.gz')
RETIRED=('outcome-supervised-layout-v1/','outcome-supervised-layout-v2/')

def main():
 refs={i:[] for i in range(200)}; files=[]; unscanned=[]; errors=[]; rowless=[]; retire=[]
 for name,root in [('repo-results',ROOT/'results'),('home-results',Path.home()/'testbed-results')]:
  if not root.exists(): errors.append({'root':name,'error':'missing root'}); continue
  for path in sorted(root.rglob('*')):
   if not path.is_file():continue
   rel=name+'/'+path.relative_to(root).as_posix(); size=path.stat().st_size
   if not path.name.endswith(SUFFIX):
    unscanned.append({'file':rel,'size':size});continue
   rows=set(); has_out=False; has_res=False; azure=False; digest=hashlib.sha256(); tail=b''; read=0
   try:
    opener=gzip.open if path.name.endswith('.gz') else open
    with opener(path,'rb') as f:
     while True:
      b=f.read(1024*1024)
      if not b:break
      digest.update(b);read+=len(b); block=tail+b
      if b'trace_row' in block or b'azure_row' in block:
       rows.update(int(x) for x in ROW.findall(block) if int(x)<200)
      if not has_out: has_out = any(k in block for k in (b'\"p99_makespan\"',b'\"avg_makespan\"',b'\"event_hash\"',b'\"paired_against_f7\"',b'\"outcomes\"'))
      if not has_res: has_res = any(k in block for k in (b'\"reserved_seeds\"',b'\"validation_seeds\"',b'\"evaluation_seeds\"',b'\"training_seeds\"',b'\"windows\"'))
      if not azure: azure = any(k in block for k in (b'F1_dev',b'Azure F1',b'azure',b'Azure',b'AZURE'))
      tail=block[-512:]
   except (OSError, EOFError) as e:
    errors.append({'file':rel,'size':size,'error':str(e)});continue
   retired=any(x in rel for x in RETIRED) and path.name=='split-manifest.json'
   kind='retired_metadata' if retired and not has_out else 'outcome' if has_out else 'metadata'
   # Explicit Azure evidence separates identifiable from ambiguous references.
   provenance='azure-indicated' if azure else 'unverified'
   item={'file':rel,'size':size,'decompressed_bytes':read,'sha256_uncompressed':digest.hexdigest(),'kind':kind,'provenance':provenance,'rows':sorted(rows)}
   files.append(item)
   if retired:retire.append(rel)
   if has_out and not rows:rowless.append(rel)
   for row in rows:refs[row].append({'file':rel,'kind':kind,'provenance':provenance})
 held={str(s):sorted({int(azure_series(s,n)[1]) for n in (16,18)}) for s in range(7,11)}
 heldrows={r for v in held.values() for r in v}; unresolved=bool(rowless or errors or unscanned)
 manifest=[]
 for i in range(200):
  reasons=[]; rr=refs[i]
  if i in heldrows: reasons.append('formal_holdout')
  if any(x['kind']=='outcome' for x in rr): reasons.append('outcome_file_reference')
  # Metadata can be active reservation: cannot establish status from keys alone.
  if any(x['kind']=='metadata' for x in rr): reasons.append('metadata_reservation_status_unverified')
  optimistic=not any(r in reasons for r in ('formal_holdout','outcome_file_reference'))
  conservative=optimistic and not reasons and not unresolved
  manifest.append({'row':i,'references':rr,'reasons':reasons,'optimistic_clean':optimistic,'conservative_clean':conservative})
 v2=json.loads((ROOT/'results/host-network/outcome-supervised-layout-v2/split-manifest.json').read_text()); vrows=sorted({w['trace_row'] for w in v2['windows']})
 report={'schema':1,'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'scope':'local results and ~/testbed-results JSON/JSONL, including gzip','heldout_seed_rows':held,'files':files,'unscanned_other_formats':unscanned,'read_errors':errors,'unresolved_rowless_outcome_files':rowless,'rows':manifest,'counts':{'optimistic':sum(x['optimistic_clean'] for x in manifest),'conservative':sum(x['conservative_clean'] for x in manifest),'v2_optimistic':sum(manifest[i]['optimistic_clean'] for i in vrows),'v2_conservative':sum(manifest[i]['conservative_clean'] for i in vrows)},'v2_rows':vrows,'conservative_note':'Unresolved rowless outcomes, inaccessible inputs or unscanned file formats could in principle map to any row; conservative cleanliness cannot be established for any row until resolved. Optimistic counts ignore those unknown associations and unverified metadata reservations.'}
 print(json.dumps(report,indent=2,sort_keys=True,ensure_ascii=True))
if __name__=='__main__':main()
