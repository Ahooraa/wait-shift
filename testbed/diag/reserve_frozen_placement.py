"""Reserve disjoint development inputs using identifiers only."""
import gzip
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.reserve_f7_timing_conversion import walk_manifest
from testbed import sebs_scenario as S

OUT = ROOT / 'results/host-network/frozen-placement-scores-v1'
APPS = ('660.map-reduce', '650.vid', '690.ml', '680.excamera')
ARMS = ('on', 'off', 'f7', 'heu', 'clu', 'rl')
FIELD = re.compile(rb'"(seed|trace_row|trace_offset_min|trace_offset)"\s*:\s*(\d+)')
SEED_NAME = re.compile(r'(?:^|[._/-])s(\d+)(?:[._/-]|$)')

def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    seeds, windows = set(range(11)), set()
    files = 0
    for root in (ROOT/'results', Path.home()/'testbed-results'):
        for p in root.rglob('*'):
            if not p.name.endswith(('.json','.json.gz','.jsonl','.jsonl.gz')):
                continue
            files += 1
            seeds.update(map(int, SEED_NAME.findall(str(p))))
            opener = gzip.open if p.suffix == '.gz' else open
            with opener(p,'rb') as src:
                if any(w in p.name.lower() for w in ('reservation','manifest','metadata-audit')):
                    if '.jsonl' in p.name:
                        for line in src:
                            if line.strip():
                                walk_manifest(json.loads(line),seeds,windows)
                    else:
                        walk_manifest(json.load(src),seeds,windows)
                else:
                    # Only identifier fields in metadata headers enter the reservation.
                    fields = FIELD.findall(src.read(65536))
                    rows = {int(v) for k,v in fields if k==b'trace_row'}
                    offsets = {int(v) for k,v in fields if k.startswith(b'trace_offset')}
                    windows.update((r,o) for r in rows for o in offsets)
                    seeds.update(int(v) for k,v in fields if k==b'seed')
    # Also reconstruct both standard source windows for historical seeds
    # whose archived output omitted a source-window field.
    import numpy as np
    from dfps import traces
    counts = traces.load_counts('F1','dev')
    def window(seed,bins):
        rng=np.random.default_rng(seed+1000)
        for _ in range(4000):
            r=int(rng.integers(len(counts)))
            o=int(rng.integers(counts.shape[1]-bins))
            seg=counts[r,o:o+bins]
            if seg.mean()>0 and 1.5<=seg.max()/seg.mean()<=2.5:
                return r,o
        return None
    for seed in seeds:
        for bins in (16,18):
            found=window(seed,bins)
            if found:
                windows.add(found)
    selected=[]
    seed=11000
    while len(selected)<4:
        if seed not in seeds:
            seg,r,o,_=S.azure_series(seed,18)
            if (seg[:16].mean()>0 and 1.5<=seg[:16].max()/seg[:16].mean()<=2.5
                and all(r!=old or abs(o-start)>=60 for old,start in windows)
                and all(r!=s['trace_row'] for s in selected)):
                selected.append(dict(seed=seed,trace_row=r,trace_offset_min=o))
                windows.add((r,o))
        seed+=1
    OUT.mkdir(parents=True)
    data=dict(windows=selected,metadata_files=files,excluded_seeds=len(seeds),apps=APPS,arms=ARMS)
    (OUT/'reservation.json').write_text(json.dumps(data,indent=2)+'\n')
    print(data,flush=True)

if __name__=='__main__':
    main()
