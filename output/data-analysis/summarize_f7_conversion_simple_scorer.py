"""Summarize fixed scorer's preregistered paired action screen."""
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'results/host-network/f7-conversion-simple-scorer-v1'


def main():
    manifest=json.loads((OUT/'trace-reservation.json').read_text())
    rows=[]; statuses=[]
    for spec in manifest['training']:
        seed=spec['seed']; folder=OUT/f's{seed}'; status=folder/'status.json'
        state=json.loads(status.read_text()) if status.exists() else {'state':'pending','seed':seed}
        statuses.append(state)
        for path in sorted(folder.glob('*.summary.json')):
            row=json.loads(path.read_text()); relative=row['p99_gain_s']/row['keep_p99_s']
            row['observed_class']='win' if relative >= .01 else ('harm' if relative <= -.01 else 'tie')
            row['score_correct']=None if row['observed_class']=='tie' else (
                (row['score_action']=='convert') == (row['observed_class']=='win'))
            rows.append(row)
    if any(x['state']!='complete' for x in statuses):
        raise RuntimeError(f'incomplete or failed traces: {statuses}')
    non_tied=[x for x in rows if x['score_correct'] is not None]
    correct=sum(x['score_correct'] for x in non_tied)
    wins=[x for x in rows if x['observed_class']=='win' and x['score_action']=='convert']
    false=[x for x in rows if x['observed_class']=='harm' and x['score_action']=='convert']
    traces_with_non_tie=len({x['seed'] for x in non_tied})
    traces_with_win=len({x['seed'] for x in wins})
    passed=(traces_with_non_tie>=4 and len(non_tied)>0 and correct/len(non_tied)>=.75
            and traces_with_win>=3 and len(false)<=len(wins))
    report={'study':'f7-conversion-simple-scorer-v1','statuses':statuses,'rows':rows,
            'counts':dict(Counter(x['observed_class'] for x in rows)),
            'non_tied_states':len(non_tied),'non_tied_traces':traces_with_non_tie,
            'correct_non_tied':correct,'correct_fraction':correct/len(non_tied) if non_tied else None,
            'correct_material_wins':len(wins),'traces_with_correct_wins':traces_with_win,
            'false_conversions':len(false),'passed_registered_gate':passed}
    (OUT/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='rows'},indent=2))


if __name__=='__main__':main()
