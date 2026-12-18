"""Metadata-only conservative audit of source rows for placement-study reservation."""
import collections, gzip, hashlib, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.sebs_scenario import azure_series
ROW = re.compile(rb'"trace_row"\s*:\s*(\d+)')
SEED = re.compile(rb'"seed"\s*:\s*(\d+)')
OUTCOME = re.compile(rb'"(?:p99_makespan|avg_makespan|event_hash|metrics|outcomes|paired_against_f7)"\s*:')
RESERVE = re.compile(rb'"(?:reserved_seeds|validation_seeds|evaluation_seeds|training_seeds|windows)"\s*:')
RETIRED = ('outcome-supervised-layout-v1/', 'outcome-supervised-layout-v2/')

def main():
    groups = {k: collections.defaultdict(list) for k in ('outcome','reservation_or_unverified','retired')}
    errors=[]; total=0
    for root in (ROOT/'results', Path.home()/'testbed-results'):
        if not root.exists(): continue
        for path in root.rglob('*'):
            if not path.is_file() or not (path.name.endswith('.json') or path.name.endswith('.json.gz')): continue
            if 'outcome-supervised-layout-v3' in str(path): continue
            total+=1
            try:
                op=gzip.open if path.name.endswith('.gz') else open
                with op(path,'rb') as f: data=f.read(131072)
                rows={int(x) for x in ROW.findall(data) if int(x)<200}
                # Infer source rows only for explicitly recorded outcome seeds.
                is_retired=any(t in str(path) for t in RETIRED) and path.name=='split-manifest.json'
                kind='retired' if is_retired else 'outcome' if OUTCOME.search(data) else 'reservation_or_unverified'
                for row in rows: groups[kind][row].append(str(path.relative_to(root)))
            except (OSError, EOFError) as e: errors.append([str(path),str(e)])
    held={}
    for seed in range(7,11):
        held[str(seed)]=sorted({int(azure_series(seed,n)[1]) for n in (16,18)})
    held_rows={r for v in held.values() for r in v}
    blocked=set(groups['outcome']) | set(groups['reservation_or_unverified']) | held_rows
    clean=sorted(set(range(200))-blocked)
    retired=set(groups['retired']); reusable=sorted(retired-blocked)
    report={'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'files_scanned':total,'read_errors':errors,'read_limit_per_file':131072,'row_universe':'Azure F1 development top 200, indices 0..199','outcome_rows':sorted(groups['outcome']),'reservation_or_unverified_rows':sorted(groups['reservation_or_unverified']),'held_out_rows':held,'retired_rows':sorted(retired),'retired_rows_reusable':reusable,'conservatively_clean_rows':clean,'classification_note':'Only explicit trace_row fields in first 128 KiB are classified; rowless outcomes, inaccessible files, and windows elsewhere in large files remain unverified. Non-outcome metadata is conservatively blocked unless an explicitly retired manifest. Source row identity assumes Azure F1 dev; provenance must be verified before use. This is not a full-corpus proof.'}
    print(json.dumps(report,indent=2))
if __name__=='__main__': main()
