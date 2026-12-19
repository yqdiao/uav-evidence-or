"""Continue a verified search. Only proven lower bounds survive node cutoffs."""
from pathlib import Path
import math,time,argparse,warnings
import numpy as np
from scipy.optimize import linprog
import parallel_risk as pr
from parallel_risk import pf,run,read,integrate,bf,score
OUT=Path(__file__).resolve().parent/'advances'

def stabilize(args,center,plan,lb,rounds,budget,allowed=None,mode='labels',width=.12,history=None):
    pts,bases,z,kinds,w=args;n=len(pts);m=len(z)
    mats=[pf.mix.matrix(pts,[bases[j]],w,k) for k,j in zip(kinds,z)]
    ok=np.array([t[n,:n]+t[:n,n]<=b+1e-9 for t,b in mats])
    if allowed is not None:ok &= allowed
    if not ok.any(axis=0).all():return dict(lb=None,infeasible=True,calls=0,closed=0)
    C={};u=np.array(center)
    def add(k,path):
        key=k,tuple(path)
        if key in C or any(not ok[k,abs(i)-1] for i in path):return False
        a=np.zeros(n+2*m);a[n+m+k]=1.
        for i in path:a[abs(i)-1]=1.
        tm,fee=bf.measure(*mats[k],path);a[n+k]=-tm
        C[key]=(a,fee)
        return True
    for k,v in enumerate(plan):add(k,v)
    # Recompute every cached duty for the identical aircraft/home/wind.
    if history is not None:
        for k,path in history:add(k,path)
    obj=np.r_[-np.ones(n),np.zeros(m),-np.ones(m)];eq=np.r_[np.zeros(n),np.ones(m),np.zeros(m)]
    best=lb;witness=None;steps=closed=calls=0
    unit=max(1e-6,np.mean(abs(u[:n])));anchor=u.copy();anchorval=-1e20;stale=0
    for it in range(rounds):
        v=sum(u[:n]);lo=[];changed=False;paths=[]
        for k,(t,B) in enumerate(mats):
            path,cost,low,done,vis=bf.price(t,u[:n],ok[k],B,.015+u[n+k],budget,mode)
            v+=low;lo.append(low);changed|=add(k,path)
            steps+=vis;closed+=done;calls+=1;paths.append(path)
        if v-1.e-7>best:
            best=float(v-1.e-7);witness=dict(dual=u.tolist(),low=lo)
        if v>anchorval+1e-9:anchor=u.copy();anchorval=v;stale=0
        else:stale+=1
        if stale>=5:width*=.65;stale=0
        if it+1==rounds:break
        A,rhs=zip(*C.values())
        delta=unit*width
        box=[(a-delta,a+delta) for a in anchor[:n]]+[(max(0.,a-.2*delta),a+.2*delta) for a in anchor[n:]]+[(None,0)]*m
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            lp=linprog(obj,A,rhs,[eq],[.07],bounds=box,method='highs-ds',options={'threads':1})
        if not lp.success:raise ArithmeticError(lp.message)
        if -lp.fun<=anchorval+1e-8:break
        new=lp.x[:n+m];new[n:]=np.maximum(new[n:],0.);new[n:]*=.07/sum(new[n:])
        u=.68*new+.32*anchor
    result=dict(lb=best,witness=witness,calls=calls,closed=closed,labels=steps)
    if history is not None:
        result['pool']=list(C)[-96:]
    return result

def inputs(folder,seed,n):
    x,parts=pr.sources(pf.OUT,seed,n)
    extra=[a for h in parts for a in h['extra']]
    m=integrate(x,extra)
    rec={b[0]['i']:b for b in x['batches']}
    for h in extra:
        i=h['i']
        for o,r in enumerate(h['rows']):
            old=rec[i][o]
            if r.get('witness'):old['u']=r['witness']['dual']
            if r.get('walk'):old['u']=r['walk']
            if r.get('affine'):old['u']=r['affine']['dual']
            if 'plan' in r:old.update(plan=r['plan'],ub=r['ub'])
    for i,b in rec.items():
        for o,r in enumerate(b):
            r['lb']=float(m.theta[i,o])
            if 'u' not in r:r['u']=r['affine']['dual']
    return x['instance'],rec,m

def strong(job):
    c,z,r,steps,budget,branch=job
    o=r['o'];args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    a=stabilize(args,r['u'],r['plan'],r['lb'],steps,budget)
    u=(a['witness'] or {}).get('dual',r['u'])
    out=dict(a,o=o,ub=r['ub'],plan=r['plan'])
    if branch and out['lb']<r['ub']-.00001:
        n=c['n'];idx=sorted(range(n),key=lambda j:-u[j])[0]
        k=next(k for k,p in enumerate(r['plan']) if idx+1 in map(abs,p))
        children=[]
        for include in (False,True):
            ok=np.ones((len(z),n),dtype=bool)
            if include:ok[:,idx]=False
            ok[k,idx]=include
            children.append(stabilize(args,u,r['plan'],out['lb'],max(2,steps//4),budget,ok))
        out.update(split=[k,idx],children=children,lb=min(v['lb'] for v in children if v['lb'] is not None))
    if out['lb']>out['ub']+1.e-7:raise ArithmeticError('bound crossed')
    return out

def run_case(folder,seed,n,pool,passes,steps,budget,branch=True):
    key=folder/f'boost_{seed}_{n}.json'
    c,rec,m=inputs(folder,seed,n);seen=set();blocks=[]
    if key.exists():
        saved=read(key);assert saved['sha']==pf.canonical_hash(c)
        blocks=saved['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);seen.add(h['i'])
    for it in range(len(blocks),passes):
        i=min((i for i in m.upper if i not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
        seen.add(i);start=time.monotonic()
        rows=list(pool.map(strong,[(c,m.homes[i],r,steps,budget,branch and it<3) for r in rec[i]]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,seconds=time.monotonic()-start,result=s,steps=steps,budget=budget))
        run.write(key,dict(sha=pf.canonical_hash(c),blocks=blocks))
        print(n,seed,it,i,round(pr.gap(s),5),round(blocks[-1]['seconds'],2),flush=True)
    m.milp()

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--sizes',type=int,nargs='+',default=[20,30,50,100]);p.add_argument('--workers',type=int,default=5)
    p.add_argument('--seeds',type=int,nargs='+',default=run.SEEDS);p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in a.seeds:
                run_case(a.out,seed,n,pool,*{20:(18,40,20000),30:(14,20,6500),50:(8,8,2200),100:(5,3,650)}[n])
