"""Controlled city layouts. No geocoding of historic incident claims."""
import os
for var in ('OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[var]='1'
import parallel_fleet as pf, campaign as cp, geo_policy as geo
from mixed_master import layouts,score
import numpy as np, json,math,time,csv
from pathlib import Path
from functools import lru_cache
ROOT=Path(__file__).resolve().parent/'city'
SEEDS=(610031,620039,630043,640049)
ZONES=['澳门半岛','氹仔','路氹城','路环']
SIZES=[10,20,30,50,100]
QUOTA=[[4,2,2,2],[8,5,3,4],[12,7,5,6],[20,12,8,10],[40,25,15,20]]
SITES=[(22.188,113.536),(22.195,113.551),(22.205,113.54),(22.209,113.555),
       (22.159,113.547),(22.155,113.559),(22.163,113.57),(22.143,113.557),(22.144,113.572),
       (22.118,113.552),(22.13,113.56),(22.123,113.58)]
BASES=[cp.local(dict(lat=y,lon=x)) for y,x in SITES]
TYPES=[0,0,1,1];CAP=[1]*12
H=np.array(layouts(TYPES,CAP))
def zone(g):
    y,x=g['lat'],g['lon']
    if y>=22.175:return 0
    if y>=22.15:return 1
    if x<113.55 and y<22.139:return None # exclude southwest campus strip
    if y>=22.135 and x<=113.58:return 2
    return 3
@lru_cache(None)
def pools():
    buckets=[[] for _ in ZONES];seen=set()
    for g in geo.network()['intersections']:
        j=zone(g);x=tuple(cp.local(g))
        if j is None or x in seen:continue
        seen.add(x);buckets[j].append(dict(g,zone=j))
    return buckets
def nodes(seed,kind):
    rng=np.random.default_rng(seed);groups=[]
    for b in pools():
        order=rng.permutation(len(b))
        if kind=='cluster':
            xy=np.array([cp.local(x) for x in b])
            ds=np.linalg.norm(xy[:,None,:]-xy[order[:2]],axis=2).min(axis=1)
            order=np.argsort(ds,kind='stable')
        groups.append([b[j] for j in order])
    out=[];prev=[0]*4
    for q in QUOTA:
        for b,s,t in zip(groups,prev,q):out.extend(b[s:t])
        prev=q
    assert len(set(x['id'] for x in out))==len(out)==100
    return out
def case(seed,kind,n):
    w=json.loads((ROOT.parent/'advances/frozen.json').read_bytes())['winds']
    pts=nodes(seed,kind)[:n]
    c=dict(n=n,seed=seed,design=kind,pts=[cp.local(g) for g in pts],bases=BASES,kinds=TYPES,capacity=CAP,types=pf.mix.TYPES,winds=w)
    pf.validate(c)
    return c
def arrays(c,w):
    pair=[pf.mix.matrix(c['pts'],BASES,w,h) for h in (0,1)]
    n=c['n'];d=np.asarray([t for t,_ in pair]);limits=np.array([b for _,b in pair])
    go=d[:,n:,:n];back=d[:,:n,n:].transpose(0,2,1)
    return d,limits,go,back
def feasible(c):
    n=c['n'];ok=np.ones(len(H),bool)
    for w in c['winds']:
        d,lim,a,b=arrays(c,w)
        cover=(a+b<=lim[:,None,None]+1.e-9)
        ok&=np.logical_or.reduce([cover[k,H[:,i]] for i,k in enumerate(TYPES)]).all(axis=1)
    return H[ok]
if __name__=='__main__':
    ROOT.mkdir(exist_ok=True)
    print(len(H),list(map(len,pools())),flush=True)
    for kind in ('random','cluster'):
        for seed in SEEDS:print(kind,seed,[len(feasible(case(seed,kind,n))) for n in SIZES],flush=True)
