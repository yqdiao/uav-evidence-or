"""Scan all 34 distinct home/type combinations of the 4-base experiment."""
import argparse,time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import branch_fleet as bf, mixed_study as mix, campaign as run
from risk_path import read,OUT
from report import table
OPTIONS=dict(nodes=3,rounds=5,labels=1200,walk_rounds=48)
def init(folder):
    global pts,wind,m
    d=read(run.OUT/'training.json')
    pts={c['n']:[run.local(g) for g in c['nodes']] for c in d['cases'] if c['seed']==42}
    wind=d['winds'];m=read(folder/'mixed.json')
    bf.compiler()
def solve(job):
    n,ix,j=job
    z=m['patterns'][ix]
    r=bf.solve(pts[n],m['bases'],z[:3],[0,0,z[3]],wind[j],**OPTIONS)
    if r['status']=='INFEASIBLE':raise ValueError(job)
    if n==10:
        ref=next(c['loss'][ix][j] for c in m['training'] if c['seed']==42)
        assert r['lb']<=ref+1.e-7 and r['ub']>=ref-1.e-7
    return dict(n=n,ix=ix,j=j,**r)
def summarize(data):
    rows=[]
    for n in run.SIZES:
        r=[a for a in data if a['n']==n]
        assert [(a['ix'],a['j']) for a in r]==[(i,j) for i in range(34) for j in range(30)]
        for t in range(2):
            for cap,c in enumerate(mix.CAPS):
                pool=[]
                for z in mix.patterns(t,c):
                    i=m['patterns'].index(list(z))
                    part=r[i*30:i*30+30]
                    pool.append(dict(status='VERIFIED',z=list(z[:3]),lb=[a['lb'] for a in part],loss=[a['ub'] for a in part]))
                for lam in (0.,.5):
                    a=run.choose(pool,wind,lam)
                    rows.append(dict(n=n,kind=t,cap=cap,count=len(pool),lam=lam,home='+'.join(f'B{i+1}' for i in a['z']),
                        lb=a['lb'],ub=a['ub'],gap=a['relative_gap']))
    return rows
def execute(folder):
    init(folder)
    data=[]
    with ProcessPoolExecutor(max_workers=4,initializer=init,initargs=(folder,)) as pool:
        for n in run.SIZES:
            tic=time.perf_counter()
            for r in pool.map(solve,[(n,i,j) for i in range(34) for j in range(30)],chunksize=3):
                data.append(r)
                if len(data)%150==0:print(n,len(data),round(time.perf_counter()-tic,1),flush=True)
            run.write(folder/'large.partial',dict(options=OPTIONS,seed=42,records=data))
    (folder/'large.partial').replace(folder/'large.json')
    table(folder,'large',summarize(data))
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=OUT)
    execute(a.parse_args().out)
