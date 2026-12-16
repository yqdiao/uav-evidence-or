"""Sharper elementary suffix bounds for the second pass."""
from pathlib import Path
import argparse,time,math
from polish_master import pf,integrate,read,run,bf

def price(job):
    c,z,i,r,limit=job
    n=c['n'];o=r['o'];w=c['winds'][o]
    dual=r['affine']['dual'];v=sum(dual[:n]);pr=[]
    for k,j in enumerate(z):
        mat,B=pf.mix.matrix(c['pts'],[c['bases'][j]],w,c['kinds'][k])
        ok=mat[-1,:n]+mat[:n,-1]<=B+1e-9
        path,best,lo,done,vis=bf.price(mat,dual[:n],ok,B,.015+dual[n+k],limit,'time')
        if 'prices' in r:
            old=r['prices'][k]
            if old['closed'] and done:assert abs(old['best']-best)<1.e-7
            assert lo<=old['best']+1.e-7 and old['lo']<=best+1.e-7
            lo=max(lo,old['lo'])
        v+=lo
        pr.append(dict(closed=done,visited=vis,lo=lo,best=best,path=path))
    assert v<r['ub']+1e-7
    return dict(o=o,lb=max(r['lb'],v-1e-8),ub=r['ub'],prices=pr)

def execute(folder,workers,sizes):
    with pf.pool(workers) as pool:
        for n in sizes:
            for seed in run.SEEDS:
                tic=time.monotonic()
                key=f'1_{seed}_{n}.json';dest=folder/('t'+key)
                if dest.exists():continue
                x=read(folder/('f'+key));h=read(folder/('p'+key))
                limit={20:100000,30:25000,50:4500,100:850}[n]
                extra=[]
                for a in h['extra']:
                    i=a['i']
                    rows=list(pool.map(price,[(x['instance'],x['homes'][i],i,r,limit) for r in a['rows']]))
                    extra.append(dict(i=i,rows=rows))
                m=integrate(x,h['extra']+extra);s=m.optimize()
                elapsed=time.monotonic()-tic
                run.write(dest,dict(sha=x['sha'],limit=limit,extra=extra,result=s,seconds=elapsed))
                print(seed,n,sum(p['closed'] for r in extra for v in r['rows'] for p in v['prices']),round(1-s['lb']/s['ub'],6),round(elapsed,1),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=pf.OUT);p.add_argument('--workers',type=int,default=3)
    p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100])
    a=p.parse_args();execute(a.out,a.workers,a.sizes)
