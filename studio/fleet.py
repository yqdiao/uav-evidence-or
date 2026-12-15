"""Expanded deployment experiments. All patterns enumerated, no unverified pruning."""
import ctypes,subprocess,tempfile,time,itertools,json,math,argparse
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import campaign as run,engine,pricing,external_eval as ext,paper_solver
from check_solution import check
from compile_tasks import local
from scipy.sparse.csgraph import minimum_spanning_tree

OUT=ext.OUT
DESIGNS=((3,2),(6,2),(6,3),(8,3),(8,4))
@lru_cache
def candidates():
    old=json.loads((run.OUT/'training.json').read_bytes())
    points=np.array([local(g) for c in old['cases'] if c['n']==100 for g in c['nodes']])
    nodes=run.geo_policy.network()['intersections']
    xy=np.array([local(g) for g in nodes])
    d=np.linalg.norm(xy[:,None,:]-points[None,:,:],axis=2)
    ok=(d.min(axis=1)>=30)&(d.max(axis=1)<3500)
    bases=[list(a) for a in engine.BASES];source=[]
    for _ in range(5):
        k=np.argmax(np.linalg.norm(xy[:,None,:]-np.array(bases)[None,:,:],axis=2).min(axis=1)*ok)
        if not ok[k]:raise ValueError('no sites')
        bases.append(xy[k].tolist());source.append(nodes[k])
    return bases,source

@lru_cache
def compiler():
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'plans.so'
        subprocess.run(['c++','-O3','-std=c++17','-fPIC','-shared',str(Path(__file__).with_name('fleet_search.cpp')),'-o',str(f)],check=True)
        fn=ctypes.CDLL(str(f)).fleet
        i,x,p=ctypes.c_int,ctypes.c_double,ctypes.c_void_p
        fn.argtypes=[i,i,x,p,i,p];fn.restype=x
        return fn

def search(t,m,rounds=8,B=14.4):
    n=len(t)-m
    assert 1<=n<=120 and 1<=m<=8 and t.shape==(n+m,n+m) and np.isfinite(t).all()
    data=np.ascontiguousarray(t,dtype='float64')
    seq=np.zeros((m,n),dtype=np.int32)
    value=compiler()(n,m,B,data.ctypes.data,rounds,seq.ctypes.data)
    if value<0:raise ArithmeticError('unreachable')
    return value,seq

def decode(seq):
    routes=[]
    for k,row in enumerate(seq):
        for i in row.tolist():
            if i==0:break
            if i<0:routes.append([k,[]])
            routes[-1][1].append(abs(i)-1)
    return routes

def quick(t,m):
    n=len(t)-m
    g=(t+t.T)*.5
    tree=g[:n+1,:n+1].copy()
    tree[n,:n]=tree[:n,n]=g[n:,:n].min(axis=0)
    costs=minimum_spanning_tree(tree+1).data-1
    radii=g[n:,:n].min(axis=0)
    radial=2*float(radii.max())
    # Degree two on each target after shortcutting. An identical depot
    # neighbour can be counted twice; any other repeated neighbour is relaxed.
    mins=g[:n,:].copy();np.fill_diagonal(mins,np.inf)
    total=max(costs.sum(),radial,mins.min(axis=1).sum()+float(radii.min()))
    incoming=t[:,:n].copy();np.fill_diagonal(incoming,np.inf)
    early=np.maximum(np.sort(t[n:,:n].min(axis=0)),np.sort(incoming.min(axis=0)).cumsum()/m)
    return float(.07*(max(radial,total/m)+np.maximum(early-2,0).mean())+.015*total-1e-8)

def replay(pts,bases,z,wind,record,bat=90):
    c=paper_solver.instance(pts,wind,.9,.5,bat,len(z))
    c['bases']=bases;c['types'][0]['count']=len(z)
    paper_solver.validate(c)
    assert len(z)==len(set(z)) and len(record['routes'])==len(wind)==len(record['loss'])
    sc=[];n=len(pts)
    for w,rs,val in zip(wind,record['routes'],record['loss']):
        t=pricing.physics(pts,z,w,bases)
        ends=[0.]*len(z);slots=[0]*len(z);arr=[None]*n;routes=[]
        for k,path in rs:
            tm=ends[k];at=n+k
            for i in path:
                ends[k]+=float(t[at,i]);at=i;arr[i]=ends[k]
            ends[k]+=float(t[at,n+k])
            routes.append(dict(slot=slots[k],home=z[k],drone=k,targets=path,start_min=tm,finish_min=ends[k]))
            slots[k]+=1
        sc.append(dict(routes=routes,completion_min=arr,finish_min=max(ends),tardiness_min=[max(0.,a-2) for a in arr],loss=val))
    return check(c,dict(home=z,selected_bases=z,scenarios=sc,objective=run.risk(record['loss'],wind,.5)['value']),tol=1.e-7)

def evaluate(pts,bases,z,wind,detail=False):
    record=dict(z=z,loss=[],lb=[],status='VERIFIED')
    if detail:record.update(routes=[])
    for w in wind:
        t=pricing.physics(pts,z,w,bases)
        cost,seq=search(t,len(z))
        lower=quick(t,len(z))
        if lower>cost+1e-7:raise ArithmeticError('crossed bounds')
        record['loss'].append(cost);record['lb'].append(lower)
        if detail:record['routes'].append(decode(seq))
    if detail:replay(pts,bases,z,wind,record)
    return record

def fit_case(args):
    c,bases,winds=args
    pts=[local(g) for g in c['nodes']]
    cache={};rows=[];tic=time.perf_counter()
    for j,m in DESIGNS:
        patterns=[]
        for z in itertools.combinations(range(j),m):
            if z not in cache:cache[z]=evaluate(pts,bases,z,winds)
            patterns.append(cache[z])
        policies=[run.choose(patterns,winds,lam) for lam in run.LAMBDAS]
        rows.append(dict(j=j,m=m,count=len(patterns),policies=policies))
    for z in sorted({p['z'] for r in rows for p in r['policies']}):
        rec=evaluate(pts,bases,z,winds,True)
        assert rec['loss']==cache[z]['loss'];cache[z]=rec
    return dict(n=c['n'],seed=c['seed'],patterns=list(cache.values()),designs=rows,seconds=time.perf_counter()-tic)

def validate_case(args):
    c,bases,wind=args
    pts=[local(g) for g in run.points(c['seed'])[0][:c['n']]]
    choices=sorted({tuple(p['z']) for d in c['designs'] for p in d['policies']})
    out=[]
    for z in choices:
        rec=evaluate(pts,bases,z,wind,True)
        rec.update(scores=ext.score(rec['loss'],wind))
        out.append(rec)
    return dict(n=c['n'],seed=c['seed'],plans=out)

def grid(folder=OUT,workers=3):
    folder.mkdir(parents=True,exist_ok=True)
    for held in (False,True):
        file=folder/('fleet_hold.json' if held else 'fleet.json')
        source=folder/'fleet.json' if held else run.OUT/'training.json'
        data=json.loads(source.read_bytes())
        bases,source_nodes=candidates()
        wind=ext.winds()['winds'] if held else data['winds']
        output=dict(source_hash=engine.digest(source.read_bytes()),bases=bases,source_nodes=source_nodes,wind_hash=paper_solver.canonical_hash(wind),cases=[])
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for c in pool.map(validate_case if held else fit_case,[(c,bases,wind) for c in data['cases']]):
                print('test' if held else 'fit',c['n'],c['seed'],round(c.get('seconds',0),1),flush=True)
                output['cases'].append(c)
                run.write(file.with_suffix('.partial'),output)
        file.with_suffix('.partial').replace(file)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    grid(a.out)
