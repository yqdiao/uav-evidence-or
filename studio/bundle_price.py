"""Box-stabilized dual column generation. A restricted dual objective never certifies a bound."""
import numpy as np
from scipy.optimize import linprog
import warnings,time,argparse
from pathlib import Path
from time_price import pf,integrate,read,run,bf

def generate(job):
    c,z,i,r,steps,budget=job
    n=c['n'];w=c['winds'][r['o']];m=len(z)
    mats=[pf.mix.matrix(c['pts'],[c['bases'][j]],w,k) for k,j in zip(c['kinds'],z)]
    ok=[t[-1,:n]+t[:n,-1]<=B+1e-9 for t,B in mats]
    center=np.array(r['affine']['dual']);best=r['lb'];witness=None
    columns={}
    def add(k,path):
        key=k,tuple(path)
        if key in columns:return False
        row=np.zeros(n+2*m)
        for a in path:row[abs(a)-1]=1
        tm,fee=bf.measure(*mats[k],path)
        row[n+k]=-tm;row[n+m+k]=1
        columns[key]=(row,fee)
        return True
    for k,path in enumerate(r['plan']):add(k,path)
    costs=np.r_[-np.ones(n),np.zeros(m),-np.ones(m)]
    eq=np.r_[np.zeros(n),np.ones(m),np.zeros(m)]
    u=center.copy();u[:n]*=1.06 if n<100 else 1.005
    width=max(np.mean(abs(center[:n]))*(.14 if n<100 else .025),1e-6)
    prices=closed=0
    for it in range(steps):
        changed=False;v=sum(u[:n]);low=[]
        for k,(t,B) in enumerate(mats):
            path,fee,lo,done,count=bf.price(t,u[:n],ok[k],B,.015+u[n+k],budget,'time')
            v+=lo;low.append(lo);prices+=1;closed+=done
            changed|=add(k,path)
        if v-1e-7>best:
            best=v-1e-7;witness=dict(dual=u.tolist(),lower=low)
        if it==steps-1 or (it and not changed):break
        rows,rhs=zip(*columns.values())
        box=[(a-width,a+width) for a in center[:n]]+[(max(0.,a-width*.2),a+width*.2) for a in center[n:]]+[(None,0)]*m
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            lp=linprog(costs,rows,rhs,[eq],[.07],bounds=box,method='highs-ds',options={'threads':1})
        if not lp.success:raise ArithmeticError(lp.message)
        u=lp.x[:n+m];u[n:]=np.maximum(u[n:],0);u[n:]*=.07/u[n:].sum()
    if best>r['ub']+1e-7:raise ArithmeticError('bundle')
    return dict(o=r['o'],lb=float(best),ub=r['ub'],witness=witness,prices=prices,closed=closed,columns=len(columns))

def execute(folder,workers,sizes):
    with pf.pool(workers) as pool:
        for n in sizes:
            for seed in run.SEEDS:
                tic=time.monotonic()
                key=f'1_{seed}_{n}.json';dest=folder/('b'+key)
                if dest.exists():continue
                x,h,t=[read(folder/(k+key)) for k in 'fpt']
                steps,budget={20:(15,3500),30:(10,1800),50:(3,1200),100:(4,750)}[n]
                extra=[];seen=set()
                original={b[0]['i']:b for b in x['batches']}
                for a,b in zip(h['extra'],t['extra'],strict=True):
                    original[a['i']]=[dict(v,lb=u['lb']) for v,u in zip(a['rows'],b['rows'],strict=True)]
                m=integrate(x,h['extra']+t['extra'])
                for it in range(8 if n<=30 else 4):
                    i=min((i for i in m.upper if i not in seen),key=lambda j:pf.score(m.theta[j],m.p,*m.risk)['value'])
                    seen.add(i)
                    rows=list(pool.map(generate,[(x['instance'],x['homes'][i],i,r,steps,budget) for r in original[i]]))
                    m.refine(i,rows)
                    extra.append(dict(i=i,rows=rows))
                s=m.optimize();elapsed=time.monotonic()-tic
                run.write(dest,dict(sha=x['sha'],steps=steps,budget=budget,extra=extra,result=s,seconds=elapsed))
                print(seed,n,round(1-s['lb']/s['ub'],6),round(elapsed,1),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=pf.OUT);p.add_argument('--workers',type=int,default=4)
    p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50])
    a=p.parse_args();execute(a.out,a.workers,a.sizes)
