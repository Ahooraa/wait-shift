"""Small checks for the grouped saved-bank comparison, independent of case outcomes."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'output/data-analysis'))
import graph_set_relative_report as report
import graph_set_relative_regret as fit


def test_disjoint_folds():
    rows=fit.assign()
    for i in range(4):
        test=[z for z in rows.values() if z['fold']==i]
        train=[z for z in rows.values() if z['fold'] not in (i,None)]
        val=[z for z in rows.values() if z['fold'] is None]
        assert [len(train),len(val),len(test)]==[18,8,6]
        assert len({z['trace_row'] for z in train+val+test})==32
        assert sorted(z['demand'] for z in test)==['high','high','low','low','medium','medium']


def synthetic():
    rows=list(fit.assign().values())
    banks=[]
    for z in rows:
        if z['split']!='training':
            continue
        for app,scale in zip(report.APPS,(1,25,1,100)):
            for cb in fit.TIMES:
                first=cb==1
                banks.append(dict(row=z['trace_row'],app=app,callback=cb,fold=z['fold'],
                                  seed=z['seed'],demand=z['demand'],
                                  p99=[scale,.75*scale,.875*scale] if first else [scale],
                                  picks=dict(relative=int(first),f7=0,ridge=2*int(first),seconds=0)))
    return rows,banks


def test_scale_invariance_and_ties():
    rows,banks=synthetic()
    out=report.analyze(banks,rows)
    assert out['decision']=='advance for consideration'
    first=out['first']
    assert first['macro_regret_pp']==dict(relative=0.,seconds=25.,ridge=12.5,f7=25.)
    assert first['differences_pp']['ridge']['ci95']==[-12.5,-12.5]
    assert out['later']['choice_banks']==0
    for v in out['later']['by_workload'].values():
        assert v['row_win_tie_loss']['ridge']==[0,24,0]
        assert v['choice_only']['rows']==0
    for b in banks:
        b['picks']['ridge']=b['picks']['relative']
    assert report.analyze(banks,rows)['decision']=='hold'


def test_pairing_and_source_rows():
    rows,banks=synthetic()
    with pytest.raises(ValueError,match='Unbalanced'):
        report.analyze(banks[:-1],rows)
    banks[0]['fold']=-1
    with pytest.raises(ValueError,match='Split violation'):
        report.analyze(banks,rows)
    # Opposite differences across two workloads cancel within each source row.
    # Row-wise resampling must preserve the cancellation exactly.
    rows,banks=synthetic()
    for b in banks:
        if b['callback']==1 and b['app'] in ('690.ml','680.excamera'):
            b['picks']['relative'],b['picks']['ridge']=2,1
    assert report.analyze(banks,rows)['first']['differences_pp']['ridge']['ci95']==[0.,0.]


def test_later_denominator():
    rows,banks=synthetic()
    for b in banks:
        if b['callback']==4:
            b['p99']=[1.,.75]
            b['picks']['relative']=1
    late=report.analyze(banks,rows)['later']
    assert late['total_banks']==288 and late['choice_banks']==96
    assert np.isclose(late['macro_regret_pp']['f7'],25/3)
    for v in late['by_workload'].values():
        assert v['choice_only']['regret_pp']['f7']==25.
        assert v['row_win_tie_loss']['ridge']==[24,0,0]
