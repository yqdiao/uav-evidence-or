"""Resource-limited multi-aircraft duty branch-and-price.
Assignment branching filters the pricing graph of each aircraft.
"""
import ctypes,tempfile,subprocess,math,time,warnings,heapq,itertools
from pathlib import Path
from functools import lru_cache
import numpy as np
from scipy.optimize import linprog
import exact_price as bp, mixed_study as mix, fleet,pricing,strong

@lru_cache
def compiler(sparse=False):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'element.so'
        subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',str(Path(__file__).with_name('labels.cpp' if sparse=='labels' else 'suffix.cpp' if sparse=='time' else 'sparse_price.cpp' if sparse else 'elementary.cpp')),'-o',str(path)],check=True)
        dll=ctypes.CDLL(str(path));fn=dll.price
        i,p,x=ctypes.c_int,ctypes.c_void_p,ctypes.c_double
        fn.argtypes=[i,i,p,p,p,x,x,p,p];fn.restype=i
        if sparse:return dll
        dll.fleet_mixed.argtypes=[i,i,p,p,i,p];dll.fleet_mixed.restype=x
        dll.lower_mixed.argtypes=[i,i,p,p,i,x,p];dll.lower_mixed.restype=x
    return dll

def price(mat,dual,allowed,B,a,budget,sparse=False):
    n=len(dual)
    assert mat.shape==(n+1,n+1) and 0<n<=150 and 0<budget<=2147483647 and a>=.015
    d=np.ascontiguousarray(mat,dtype='float64');pi=np.ascontiguousarray(dual,dtype='float64')
    ok=np.ascontiguousarray(allowed,dtype='uint8')
    assert pi.shape==ok.shape==(n,)
    output=np.zeros(n,dtype='int32');ret=np.zeros(3)
    if sparse=='labels' and n>128:raise ValueError('mask capacity')
    if sparse is True and n>58:raise ValueError("mask capacity")
    closed=compiler(sparse).price(n,budget,d.ctypes.data,pi.ctypes.data,ok.ctypes.data,B,a,output.ctypes.data,ret.ctypes.data)
    return output[output!=0].tolist(),float(ret[0]),float(ret[1]),bool(closed),int(ret[2])

def measure(mat,B,path):
    h=len(mat)-1;prev=h;tm=used=late=0.
    for a in path:
        if a<0:tm+=mat[prev,h];prev=h;used=0.
        i=abs(a)-1
        tm+=mat[prev,i];used+=mat[prev,i]
        if used+mat[i,h]>B+1.e-8:raise ValueError('battery')
        prev=i;late+=max(0.,tm-2)
    tm+=mat[prev,h]
    return float(tm),float(.015*tm+.07*late/h)

def solve(pts,bases,z,kinds,w,*,nodes=4,rounds=6,labels=1500,walk_rounds=24,sparse=False,incumbent=None):
    tic=time.perf_counter()
    n=len(pts);m=len(z)
    assert 0<n<=150 and 1<=m<=8 and len(kinds)==m and nodes>=1 and rounds>=1
    mats=[mix.matrix(pts,[bases[j]],w,h) for j,h in zip(z,kinds)]
    ok=np.array([t[n,:n]+t[:n,n]<=b+1e-9 for t,b in mats])
    if not ok.any(axis=0).all():return dict(status='INFEASIBLE')
    pool={};ub=math.inf;plan=None;lower=0.
    def add(k,x):
        key=(k,tuple(x))
        if key in pool:return
        tm,fee=measure(*mats[k],x)
        v=np.zeros(n+m);v[n+k]=1
        for i in x:v[abs(i)-1]=1
        assert sum(v)==1+len(x)
        pool[key]=(tm,fee,v)
    def consider(paths):
        nonlocal ub,plan
        for k,x in enumerate(paths):add(k,x)
        vals=[pool[k,tuple(x)] for k,x in enumerate(paths)]
        assert (sum(v for _,_,v in vals)==1).all()
        obj=.07*max(e[0] for e in vals)+sum(e[1] for e in vals)
        if obj<ub:ub=obj;plan=paths
    def start(can):
        paths=[[] for _ in z];last=[n]*m;used=[0.]*m;free=[0.]*m
        left=set(range(n))
        while left:
            def options():
                for k,(t,B) in enumerate(mats):
                    for i in left:
                        if not can[k,i]:continue
                        reset=last[k]==n or used[k]+t[last[k],i]+t[i,n]>B+1e-9
                        cost=t[last[k],n]+t[n,i] if reset else t[last[k],i]
                        yield (cost+.35*free[k],k,i,reset,cost)
            _,k,i,r,cost=min(options())
            if r:used[k]=0.;last[k]=n
            used[k]+=mats[k][0][last[k],i];free[k]+=cost
            paths[k].append(-i-1 if r else i+1);last[k]=i;left.remove(i)
        consider(paths)
    for k in range(m):add(k,[])
    start(ok)
    if incumbent is not None:consider(incumbent)
    if n<=120:
        allbases=[bases[j] for j in z]
        D=np.ascontiguousarray([mix.matrix(pts,allbases,w,h)[0] for h in kinds])
        limits=np.array([b for t,b in mats],float)
        seq=np.zeros((m,n),dtype=np.int32)
        cost=compiler().fleet_mixed(n,m,limits.ctypes.data,D.ctypes.data,8,seq.ctypes.data)
        if cost>=0:consider([[int(i) for i in row if i] for row in seq])
        duals=np.zeros(n+m)
        reach=np.ascontiguousarray(ok,dtype='uint8')
        v=compiler().lower_mixed(n,m,D.ctypes.data,reach.ctypes.data,walk_rounds,ub,duals.ctypes.data)
        assert np.isfinite(v) and min(duals[n:])>=0 and abs(sum(duals[n:])-.07)<1e-9
        lower=max(0.,v-1e-7)
        if not any(kinds):lower=max(fleet.quick(D[0],m),lower)
    assert lower<=ub+1e-7
    initial=ub
    # Each child either bars a target from aircraft k or bars it from all others.
    queue=[(lower,0,ok)];done=[];serial=itertools.count(1)
    count=loops=full=visited=split=0;root=lower
    while queue and count<nodes:
        bound,_,can=heapq.heappop(queue)
        if bound>=ub-1e-7:done.append(bound);continue
        count+=1;start(can)
        for it in range(rounds):
            loops+=1
            keys=[(k,x) for k,x in pool if all(can[k,abs(i)-1] for i in x)]
            A=np.array([pool[key][2] for key in keys]).T
            d=np.array([pool[key][0] for key in keys])
            c=np.array([pool[key][1] for key in keys])
            with warnings.catch_warnings():
                warnings.filterwarnings('ignore',message='Unrecognized options.*threads.*')
                lp=linprog(np.r_[c,.07],np.c_[A[n:]*d,-np.ones(m)],np.zeros(m),
                       np.c_[A,np.zeros(n+m)],np.ones(n+m),method='highs-ds',
                       options=dict(threads=1,primal_feasibility_tolerance=1.e-9,dual_feasibility_tolerance=1.e-9))
            if not lp.success:raise ArithmeticError(lp.message)
            dual=lp.eqlin.marginals
            beta=np.maximum(-lp.ineqlin.marginals,0.)
            if beta.sum()>.07:beta*=.07/beta.sum()
            val=float(dual[:n].sum())
            changed=False
            for k,(t,B) in enumerate(mats):
                path,best,lo,complete,vis=price(t,dual[:n],can[k],B,.015+beta[k],labels,sparse)
                full+=int(complete);visited+=vis
                val+=lo
                if best<dual[n+k]-1e-8 and (k,tuple(path)) not in pool:add(k,path);changed=True
            bound=max(bound,val-1e-8)
            if count==1:root=bound
            if bound>=ub-1e-7 or not changed:break
        # Round on each machine only if assignment is integral.
        x=(A[n:]*lp.x[:-1])@A[:n].T
        dist=np.abs(x-.5)
        k,i=np.unravel_index(dist.argmin(),dist.shape)
        if dist[k,i]>.5-1.e-7:
            paths=[list(keys[int(np.argmax(lp.x[:-1]*A[n+h]))][1]) for h in range(m)]
            consider(paths)
            if bound<ub-1e-7:
                candidates=np.flatnonzero(can.sum(axis=0)>1)
                if not len(candidates):
                    # Fixed partition. Resolve any residual time/fee tradeoff
                    # over all assignments with the exact small-instance engine.
                    if n<=11 and nodes>=10000:
                        return bp.solve(pts,bases,z,kinds,w)
                    done.append(bound)
                    continue
                i=candidates[0];k=int(np.argmax(x[:,i]))
        if bound>=ub-1e-7:done.append(bound)
        else:
            split+=1
            for yes in (False,True):
                child=can.copy()
                if yes:child[:,i]=False
                child[k,i]=yes
                if child.any(axis=0).all():heapq.heappush(queue,(bound,next(serial),child))
    lb=min([ub]+done+[a[0] for a in queue])
    assert root<=ub+1e-7 and abs(ub-bp.verify(pts,bases,z,kinds,w,plan))<1e-7
    return dict(lb=lb,ub=ub,root=root,initial=initial,plan=plan,nodes=count,split=split,columns=len(pool),calls=loops*m,
        exact_prices=full,visited=visited,seconds=time.perf_counter()-tic,status='OPTIMAL_TOL' if ub-lb<=2e-7 else 'BOUNDED')
