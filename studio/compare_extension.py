"""Compare regenerated numerical records while allowing timing and hash drift.
Always run the archive validator separately to authenticate the input links.
"""
import argparse,json,math
from pathlib import Path

BASE=Path(__file__).resolve().parent/'extension'

def equal(x,y,at):
    if isinstance(x,dict):
        assert isinstance(y,dict) and x.keys()==y.keys(),at
        for k,v in x.items():
            if k in ('seconds','increment_s','source_hash'):continue
            equal(v,y[k],at+'/'+str(k))
    elif isinstance(x,list):
        assert isinstance(y,list) and len(x)==len(y),at
        for i,(v,w) in enumerate(zip(x,y)):equal(v,w,at+'/'+str(i))
    elif isinstance(x,float):
        assert math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-8),at
    else:assert x==y,at

def compare(folder,core_only=False):
    if not __debug__:raise RuntimeError('assertions required')
    if folder.resolve()==BASE.resolve():raise ValueError('expected independent output directory')
    names=['tight','fleet','fleet_hold','external','fleet_exact','rolling_train','rolling_hold','cds_check']
    if not core_only:names.append('bound_study')
    for name in names:
        k=name+'.json'
        equal(json.loads((BASE/k).read_bytes()),json.loads((folder/k).read_bytes()),name)
        print('PASS',name)
    for k in ['exact.csv','comparison.csv','rolling.csv','storm_blocks.csv']:
        assert (BASE/k).read_bytes()==(folder/k).read_bytes(),k
        print('IDENTICAL',k)
    print('MILP limits and run times excluded. For feasibility and version checks use extension_check.py --out.')
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--core-only',action='store_true',help='omit the independent iteration study')
    a=p.parse_args()
    compare(a.folder,a.core_only)
