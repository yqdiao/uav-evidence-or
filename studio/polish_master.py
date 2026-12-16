"""Second LBBD pass. Select weakest and incumbent deployments; pool only valid cuts."""
from pathlib import Path
import numpy as np
import time,json,math,argparse
import parallel_fleet as pf,branch_fleet as bf
from mixed_master import Master,score
from risk_path import read
import campaign as run

def integrate(x,extra=(),cap=1,lam=.5,radius=0.,stage='final'):
    c=x['instance']
    p=[w['p'] for w in c['winds']]
    m=Master(c['kinds'],list(pf.mix.CAPS[cap]),p,.9,lam,radius)
    ids={tuple(z):i for i,z in enumerate(m.homes)}
    truth=[ids.get(tuple(z)) for z in x['homes']]
    for batch in x['batches']:
        i=truth[batch[0]['i']]
        if i is None:continue
        if stage=='base':
            batch=[dict(r,lb=r['base_lb'],ub=r['first'],affine=None) for r in batch]
        m.apply(i,batch)
    if stage=='final':
        for h in extra:
            i=truth[h['i']]
            if i is None:continue
            m.refine(i,h['rows'])
    if any(np.any(m.theta[i]>np.asarray(y)+1e-7) for i,y in m.upper.items()):raise ArithmeticError('bound')
    return m
def strengthen(job):
    c,z,i,r=job
    n=c['n'];o=r['o'];w=c['winds'][o];kinds=c['kinds']
    args=c['pts'],c['bases'],z,kinds,w
    a=pf.dual.bound(*args,rounds={20:260,30:180,50:120,100:60}.get(n,60),warm=r['affine']['dual'])
    out=dict(o=o,lb=max(r['lb'],a['lower']),affine=a,ub=r['ub'],plan=r['plan'])
    if n==20:
        v=sum(a['dual'][:n]);pr=[]
        for k,j in enumerate(z):
            mat,B=pf.mix.matrix(c['pts'],[c['bases'][j]],w,kinds[k])
            ok=mat[-1,:n]+mat[:n,-1]<=B+1e-9
            for limit in [1500000,5000000]:
                path,best,lo,done,vis=bf.price(mat,a['dual'][:n],ok,B,.015+a['dual'][n+k],limit,True)
                if done:break
            v+=lo;pr.append(dict(closed=done,visited=vis,lo=lo,best=best,path=path))
        out.update(lb=max(out['lb'],v-1e-8),prices=pr)
    pf.routes(*args,out,50000+i*30+o,30 if n<100 else 18)
    if out['lb']>out['ub']+1e-7:raise ArithmeticError(out)
    return out
def polish(x,pool,limit=6):
    c=x['instance'];n=c['n'];extra=[];seen=set()
    if n<=10:return []
    original={b[0]['i']:b for b in x['batches']}
    for it in range(limit):
        m=integrate(x,extra)
        s=m.optimize()
        candidates=sorted(m.upper,key=lambda i:score(m.theta[i],m.p,*m.risk)['value'])
        # Alternate incumbent and smallest proxy, then expand by lower bound.
        order=[s['master'],s['best']]+candidates if it==0 else [s['best']]+candidates
        i=next((i for i in order if i not in seen),None)
        if i is None:break
        seen.add(i)
        tic=time.monotonic()
        rows=list(pool.map(strengthen,[(c,x['homes'][i],i,r) for r in original[i]]))
        extra.append(dict(i=i,rows=rows,before=s,seconds=time.monotonic()-tic))
    m=integrate(x,extra);m.milp()
    return extra
def execute(folder,workers,sizes,kind):
    with pf.pool(workers) as pool:
        for n in sizes:
            for seed in run.SEEDS:
                file=folder/f'f{kind}_{seed}_{n}.json'
                dest=folder/('p'+file.name[1:])
                if dest.exists():continue
                if not file.exists():raise FileNotFoundError(file)
                x=read(file)
                rec=polish(x,pool)
                m=integrate(x,rec);s=m.optimize()
                run.write(dest,dict(sha=x['sha'],extra=rec,result=s))
                print(seed,n,len(rec),round(1-x['result']['lb']/x['result']['ub'],5),round(1-s['lb']/s['ub'],5),
                      sum(r['seconds'] for r in rec),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=pf.OUT);p.add_argument('--workers',type=int,default=4)
    p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100]);p.add_argument('--kind',type=int,default=1)
    a=p.parse_args();execute(a.out,a.workers,a.sizes,a.kind)
