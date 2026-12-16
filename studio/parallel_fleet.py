"""Scenario-parallel heterogeneous LBBD. Master logic never sees holdout data."""
import os,time,itertools,argparse,multiprocessing,math,json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import numpy as np
import branch_fleet as bf, exact_price as bp, mixed_study as mix, dual_fleet as dual, improve
import campaign as run
from mixed_master import Master,score
from p0_benders import canonical_hash

OUT=Path(__file__).resolve().parent/'parallel'
OPTIONS=dict(nodes=3,rounds=5,labels=1200,walk_rounds=48)
def instance(seed,n,kind=1,cap=1):
    tr=json.loads((run.OUT/'training.json').read_bytes())
    c=next(c for c in tr['cases'] if c['seed']==seed and c['n']==n)
    bases=json.loads((run.ROOT/'extension'/'fleet.json').read_bytes())['bases'][:4]
    return dict(seed=seed,n=n,pts=[run.local(g) for g in c['nodes']],bases=bases,winds=tr['winds'],
                kinds=[0,0,kind],capacity=list(mix.CAPS[cap]),types=mix.TYPES)
def validate(c):
    n=c['n'];m=len(c['kinds'])
    if not __debug__:raise RuntimeError('disable -O')
    if not (len(c['pts'])==n and 0<n<=120 and 1<=m<=8 and len(c['bases'])==len(c['capacity'])
            and all(h in (0,1) for h in c['kinds']) and c['winds'] and np.array_equal(c['types'],mix.TYPES)
            and all(math.hypot(w['u'],w['v'])<=10+1e-9 for w in c['winds'])
            and np.isfinite(np.array(c['pts']+c['bases'])).all()):raise ValueError('invalid fleet instance')
def routes(pts,bases,z,kinds,w,r,start,steps):
    n,m=len(pts),len(z)
    matrices=[mix.matrix(pts,[bases[j] for j in z],w,k) for k in kinds]
    D=np.ascontiguousarray([t for t,b in matrices])
    limits=np.array([b for t,b in matrices])
    seq=np.zeros((m,n),dtype=np.int32)
    for k,s in enumerate(r['plan']):seq[k,:len(s)]=s
    cost=improve.lib()(n,m,limits.ctypes.data,D.ctypes.data,start,steps,seq.ctypes.data)
    plan=[[int(x) for x in s if x] for s in seq]
    if cost<r['ub']-1e-10:
        if abs(cost-bp.verify(pts,bases,z,kinds,w,plan))>1e-7:raise ArithmeticError('replay')
        r.update(ub=cost,plan=plan)

def worker(job):
    c,z,i,o,mode=job
    n=c['n'];w=c['winds'][o];kinds=c['kinds']
    args=c['pts'],c['bases'],z,kinds,w
    if mode=='exact':
        r=bp.solve(*args)
    else:
        r=bf.solve(*args,**OPTIONS)
    if r['status']=='INFEASIBLE':return dict(i=i,o=o,status='INFEASIBLE')
    base_lb,base_ub=r['lb'],r['ub']
    if mode!='exact':
        # Reuse deterministic seeds of the preceding study in the first pass.
        pattern=tuple(z)+(kinds[-1],)
        group=sorted(mix.patterns(0,mix.CAPS[1])+mix.patterns(1,mix.CAPS[1]))
        key=(group.index(pattern) if len(z)==3 and pattern in group else i)*30+o
        routes(*args,r,key,6 if n<=50 else 3)
    first=r['ub']
    a=dual.bound(*args,rounds=100 if n<=50 else 84)
    r['lb']=max(r['lb'],a['lower'])
    if mode!='exact':
        routes(*args,r,10000+key,12 if n<=50 else 8)
    if r['lb']>r['ub']+1e-7 or abs(bp.verify(*args,r['plan'])-r['ub'])>1e-7:raise ArithmeticError('inconsistent')
    return dict(i=i,o=o,base_lb=base_lb,base_ub=base_ub,first=first,affine=a,**r)

def solve(c,pool,lam=.5,alpha=.9,radius=0.,mode='auto',full=True,limit=None,log=False):
    validate(c)
    tic=time.monotonic()
    if mode=='auto':mode='exact' if c['n']<=10 else 'limited'
    if mode=='exact' and c['n']>11:raise ValueError('exact pricing dimension')
    if mode not in ('exact','limited'):raise ValueError(mode)
    master=Master(c['kinds'],c['capacity'],[w['p'] for w in c['winds']],alpha,lam,radius)
    trace=[];batches=[]
    while True:
        s=master.optimize()
        if s is None:break
        if s['next'] is None or (limit is not None and len(trace)>=limit):break
        if not full and s['best'] is not None and (s['ub']-s['lb']<=1e-6 or s['unseen_bound']>=s['ub']):break
        stamp=master.milp()
        i=s['next'];z=master.homes[i]
        if stamp['index'] not in master.visited and abs(s['lb']-score(master.theta[stamp['index']],master.p,*master.risk)['value'])<1e-8:
            i=stamp['index'];z=master.homes[i]
        batch=list(pool.map(worker,[(c,z,i,o,mode) for o in range(len(master.p))]))
        if [(r['i'],r['o']) for r in batch]!=[(i,o) for o in range(len(master.p))]:raise ArithmeticError('identity')
        master.apply(i,batch);batches.append(batch)
        trace.append(dict(**s,chosen=i,stamp=stamp,seconds=time.monotonic()-tic))
        if log and len(trace)%6==0:print(c['seed'],c['n'],len(trace),round(time.monotonic()-tic,1),flush=True)
    final=master.milp()
    status='INFEASIBLE' if s is None else ('NO_INCUMBENT' if s['ub'] is None else ('OPTIMAL_TOL' if s['ub']-s['lb']<=1e-6 else 'BOUNDED'))
    return dict(instance=c,sha=canonical_hash(c),mode=mode,homes=master.homes,risk=master.risk,trace=trace,batches=batches,
                status=status,final=final,result=s,seconds=time.monotonic()-tic)

def pool(workers):
    return ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn'))
def batch(out,seeds,sizes,workers,kind):
    out.mkdir(parents=True,exist_ok=True)
    with pool(workers) as p:
        for n in sizes:
            for seed in seeds:
                file=out/f'f{kind}_{seed}_{n}.json'
                c=instance(seed,n,kind)
                if file.exists():
                    if json.loads(file.read_bytes())['sha']!=canonical_hash(c):raise ValueError('stale')
                    continue
                from large_lbbd import solve_fleet
                r=solve_fleet(c,executor=p,polish=0,log=True)
                run.write(file,r);print('done',file.name,r['status'],r['result'],flush=True)
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--out',type=Path,default=OUT);arg.add_argument('--workers',type=int,default=6)
    arg.add_argument('--seeds',nargs='+',type=int,default=run.SEEDS);arg.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100])
    arg.add_argument('--kind',type=int,default=1,choices=[0,1])
    a=arg.parse_args();batch(a.out,a.seeds,a.sizes,a.workers,a.kind)
