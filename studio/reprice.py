"""Elementary pricing under saved multipliers instead of unrestricted LP duals."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import argparse,time
import price_large as pl,branch_fleet as bf,improve, campaign as run
from report import table
from risk_path import OUT,read
BUDGET=1500000
def work(job):
    r,m=job
    n=r['n'];d=m['dual'];z=pl.m['patterns'][r['ix']]
    val=sum(d[:n]);prices=[]
    for k,h in enumerate(z[:3]):
        t,B=bf.mix.matrix(pl.pts[n],[pl.m['bases'][h]],pl.wind[r['j']],z[-1] if k==2 else 0)
        ok=t[-1,:n]+t[:n,-1]<=B+1e-9
        path,ub,lb,closed,vis=bf.price(t,d[:n],ok,B,.015+d[n+k],BUDGET,True)
        if not closed:
            path,ub,lb,closed,vis=bf.price(t,d[:n],ok,B,.015+d[n+k],10000000,True)
        val+=lb
        prices.append(dict(path=path,ub=ub,lb=lb,closed=closed,visited=vis))
    assert val<=r['ub']+1e-7
    if n==10:
        ref=next(c['loss'][r['ix']][r['j']] for c in pl.m['training'] if c['seed']==42)
        assert val<=ref+1e-7
    return dict(n=n,ix=r['ix'],j=r['j'],prices=prices,lb=max(val-1.e-8,m['lb']))
def execute(folder):
    pl.init(folder)
    data=read(folder/'large.json')['records'];duals=read(folder/'multipliers.json')['values'];sol=read(folder/'incumbents.json')
    tasks=[(r,d) for r,d in zip(sol,duals,strict=True) if r['n']<=20]
    post=[];tic=time.perf_counter()
    with ProcessPoolExecutor(max_workers=4,initializer=pl.init,initargs=(folder,)) as pool:
        for a in pool.map(work,tasks,chunksize=4):
            post.append(a)
            if len(post)%200==0:print(len(post),round(time.perf_counter()-tic,2),flush=True)
    run.write(folder/'reprice.json',post)
    stats=improve.summary(data,post+duals[len(post):],sol)
    table(folder,'reprice',[r for r in stats if r['n']<=20])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    execute(p.parse_args().out)
