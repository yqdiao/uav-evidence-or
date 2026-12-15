"""Certify multi-base gaps. Full placement scan with shorter relaxed pricing on large cases."""
import itertools,time,json,os,argparse,tempfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import campaign as run, strong, fleet, pricing, external_eval as ex
from risk_path import read,OUT
from report import table
from statistics import mean
from math import comb

def init():
    global data,wind
    data=read(ex.OUT/'fleet.json')
    wind=read(run.OUT/'training.json')['winds']
    strong.lib()

def work(job):
    pos,lo,hi=job
    c=data['cases'][pos]
    pts=[run.local(g) for g in run.points(c['seed'])[0][:c['n']]]
    rows=[]
    for pattern in c['patterns'][lo:hi]:
        z=pattern['z'];m=len(z)
        lb=[]
        for w,ub,old in zip(wind,pattern['loss'],pattern['lb']):
            t=pricing.physics(pts,z,w,bases=data['bases'])
            fresh=max(old,strong.walk(t,m,ub,{10:60,20:60,30:48,50:36,100:24}[c['n']]))
            assert fresh<=ub+1e-7
            lb.append(fresh)
        rows.append(lb)
    return (pos,lo,rows)

def summarize(data,allbounds):
    rows=[]
    for a,b in zip(data['cases'],allbounds):
        for d in a['designs']:
            j,m=d['j'],d['m']
            if m<3:continue
            indices=[i for i,p in enumerate(a['patterns']) if len(p['z'])==m and max(p['z'])<j]
            assert len(indices)==comb(j,m)
            ps=[dict(a['patterns'][i],lb=b[i]) for i in indices]
            for policy in d['policies']:
                result=run.choose(ps,wind,policy['lam'])
                assert result['lb']>=policy['lb']-1e-9 and result['ub']==policy['ub']
                rows.append(dict(seed=a['seed'],n=a['n'],j=j,m=m,lam=policy['lam'],ub=result['ub'],
                                 old_lb=policy['lb'],new_lb=result['lb'],old_gap=policy['relative_gap'],new_gap=result['relative_gap']))
    return rows

def execute(folder,workers):
    init()
    oracle=read(ex.OUT/'fleet_exact.json')
    rows=[[p['lb'] if len(p['z'])==2 else None for p in c['patterns']] for c in data['cases']]
    with ProcessPoolExecutor(max_workers=workers,initializer=init) as pool:
        for n in [10,20,30,50,100]:
            tic=time.perf_counter()
            jobs=[]
            for i,c in enumerate(data['cases']):
                if c['n']!=n:continue
                for j,p in enumerate(c['patterns']):
                    if len(p['z'])>=3:jobs.append((i,j,j+1))
            for i,j,lb in pool.map(work,jobs,chunksize=2):
                rows[i][j]=lb[0]
                if n==10:
                    x=next(a for a in oracle['cases'] if a['seed']==data['cases'][i]['seed'])
                    assert all(l<=v+1e-7 for l,v in zip(lb[0],x['values'][j]))
            print(n,len(jobs),round(time.perf_counter()-tic,1),flush=True)
            run.write(folder/'scale.partial',rows)
    (folder/'scale.partial').replace(folder/'scale.json')
    results=summarize(data,rows)
    table(folder,'scale',results)
    for n in run.SIZES:
        for j,m in fleet.DESIGNS[2:]:
            sub=[r for r in results if (r['n'],r['j'],r['m'],r['lam'])==(n,j,m,.5)]
            print(n,j,m,*[round(mean(r[k] for r in sub),4) for k in ('old_gap','new_gap')],flush=True)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=OUT)
    a.add_argument('--workers',type=int,default=3)
    x=a.parse_args();execute(x.out,x.workers)
