"""Tiny independent enumerator. Includes reset, co-location, forbidden coverage and mixed speeds."""
import itertools,random,math
import exact_price as bp,branch_fleet as bf
import numpy as np
from mixed_study import matrix
def brute(pts,bases,z,kinds,w):
    n,m=len(pts),len(z);best=math.inf
    d=[matrix(pts,[bases[j]],w,h) for j,h in zip(z,kinds)]
    def travel(k,seq):
        t,B=d[k];prev=n;tm=b=late=0.
        for a in seq:
            if a<0:tm+=t[prev,n];prev=n;b=0.
            i=abs(a)-1;tm+=t[prev,i];b+=t[prev,i];prev=i
            if b+t[i,n]>B+1e-9:return (math.inf,math.inf)
            late+=max(tm-2.,0.)
        return tm+t[prev,n],late
    for perm in itertools.permutations(range(1,n+1)):
        for cuts in itertools.combinations_with_replacement(range(n+1),m-1):
            endpoints=(0,*cuts,n)
            optional=[i for i in range(n) if i not in endpoints]
            for flags in itertools.product((-1,1),repeat=len(optional)):
                signs=dict(zip(optional,flags))
                times=[travel(k,[perm[i]*signs.get(i,-1) for i in range(a,b)]) for k,(a,b) in enumerate(zip(endpoints,endpoints[1:]))]
                tm,late=zip(*times)
                best=min(best,.07*(max(tm)+sum(late)/n)+.015*sum(tm))
    return best
def check():
    trials=[([[5400,0],[-5400,0]],[[0,0]],[0],[0],dict(u=0,v=0)),
            ([[4200,0],[-4200,0],[0,4200]],[[0,0]],[0,0],[1,1],dict(u=0,v=0)),
            ([[50000,50000]],[[0,0]],[0,0],[0,1],dict(u=0,v=0))]
    rng=random.Random(2718)
    for k in range(28):
        trials.append(([[rng.randrange(-3600,4100),rng.randrange(-2800,4000)] for _ in range(k%4+1)],
          [[0,0],[3300,1000]], [0,0,1],[0,0,k%2],dict(u=rng.choice([-8,0,6]),v=4)))
    reset=bad=good=0
    for args in trials:
        val=brute(*args);r=bp.solve(*args)
        run=bf.solve(*args,nodes=5,rounds=4,labels=3)
        if not math.isfinite(val):
            assert run['status']=='INFEASIBLE'
            assert r['status']=='INFEASIBLE';bad+=1;continue
        assert r['status']=='OPTIMAL_TOL' and abs(val-r['ub'])<=2e-7
        assert run['lb']<=val+1e-7 and run['ub']>=val-1e-7
        early=bp.solve(*args,max_nodes=1)
        assert early['lb']<=val+1e-7 and early['ub']>=val-1e-7
        reset+=int(any(sum(v<0 for v in path)>1 for path in r['plan']))
        good+=1
    assert reset>=2 and bad>=1
    checks=0
    for n in range(2,9):
        pts=[[rng.randint(-4300,4300),rng.randint(-4200,4200)] for _ in range(n)]
        w=dict(u=-4,v=3)
        A,G,c,seq,ks,mask=bp.columns(pts,[[0,0]],[0,0],[0,1],w)
        for k in range(2):
            t,B=matrix(pts,[[0,0]],w,k)
            for _ in range(8):
                a=rng.uniform(.015,.085)
                can=np.array([rng.random()>.25 for _ in pts])
                dual=np.array([rng.uniform(-.05,.9) for _ in pts])
                valid=(ks==k)&((~can)@A[:n]==0)
                ref=(c+(a-.015)*G[k]-dual@A[:n])[valid].min()
                for sparse,labels in itertools.product((False,True,"time","labels"),(2,20000000)):
                    path,val,lb,closed,_=bf.price(t,dual,can,B,a,labels,sparse)
                    tm,fee=bf.measure(t,B,path)
                    assert abs(fee+(a-.015)*tm-sum(dual[abs(x)-1] for x in path)-val)<1e-8
                    assert lb<=ref+1e-8 and val>=ref-1e-8,(n,k,can,dual,a,labels,path,val,ref,lb,pts)
                    if labels>2:assert closed
                    if closed:assert abs(val-ref)<1e-8
                    checks+=1
    return dict(prices=checks,feasible=good,infeasible=bad,reset=reset)
if __name__=='__main__':print(check())
