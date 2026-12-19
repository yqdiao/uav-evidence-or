"""Export only verified all-scenario deployments, before wind selection."""
from city_run import ROOT, feasible, read, score, pf, BASES, TYPES
from pathlib import Path
import json
target=ROOT.parents[1]/'docs/map/deployments'
target.mkdir(exist_ok=True)
for path in sorted(ROOT.glob('*.json.gz')):
    rec=read(path)
    c=rec['c']
    assert pf.canonical_hash(c)==rec['sha']
    homes=feasible(c)
    assert len(homes)==rec['feasible']
    merged={}
    for run in rec['runs']:
        for key,val in run['pool'].items():
            row=merged.setdefault(key,dict(z=homes[int(key)].tolist(),loss=[float('inf')]*30,plans=[None]*30))
            for j,v in enumerate(val['loss']):
                if v<row['loss'][j]:
                    row['loss'][j]=v
                    row['plans'][j]=val['plans'][j]
    for row in merged.values():
        for w,plan,v in zip(c['winds'],row['plans'],row['loss'],strict=True):
            assert abs(pf.bp.verify(c['pts'],BASES,row['z'],TYPES,w,plan)-v)<1e-7
        sc=score(row['loss'],[w['p'] for w in c['winds']],.9,.5)
        row.update(mean=sc['mean'],cvar=sc['cvar'])
    (target/path.stem).write_text(json.dumps(dict(sha=rec['sha'],rows=list(merged.values())),separators=(',',':'),allow_nan=False)+'\n')
    print(path.name,len(merged),flush=True)
