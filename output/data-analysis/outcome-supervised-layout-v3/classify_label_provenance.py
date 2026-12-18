"""Resolve rowless labels using their matched saved collector cells."""
import collections, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
a=json.loads((ROOT/'output/data-analysis/outcome-supervised-layout-v3/full-row-audit.json').read_text())
rowless=set(a['unresolved_rowless_outcome_files']); base=ROOT/'results/host-network'
counts=collections.Counter(); records=[]
for dataset in ('outcome-labels','joint-win-classifier','joint-win-classifier-expanded','joint-win-candidate-expansion'):
 for path in sorted((base/dataset/'labels').glob('*.json')):
  ref='repo-results/'+path.relative_to(ROOT/'results').as_posix()
  if ref not in rowless: continue
  cell=base/dataset/'cells'/path.name
  try:
   p=json.loads(cell.read_text())['provenance']; row=p['trace_row']
   if p['trace_span']!='dev' or not isinstance(row,int) or not 0<=row<200: raise ValueError('not a development row')
   counts[dataset]+=1
   records.append({'label':ref,'matching_cell':'repo-results/'+cell.relative_to(ROOT/'results').as_posix(),'row':row,'seed':p.get('seed')})
  except (OSError,ValueError,KeyError,TypeError,json.JSONDecodeError): counts[dataset+'-unresolved']+=1
report={'classification':'matched Azure F1 development outcomes (collector code verified separately)','identified_count':len(records),'identified_by_dataset':dict(counts),'remaining_unclassified':len(rowless)-len(records),'distinct_identified_rows':len({r['row'] for r in records}),'records':records,'note':'No claim is made that remaining files are non-Azure, mismarked, or Azure. Per-dataset collector provenance must be checked.'}
print(json.dumps(report,indent=2,sort_keys=True))
