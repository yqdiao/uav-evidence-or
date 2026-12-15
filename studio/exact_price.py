"""Finite branch-and-price over Pareto duty labels for a fixed fleet and wind.
The pricing oracle scans a DP frontier, never the whole permutation tree.
"""
import numpy as np
import tempfile,subprocess,math,warnings,time,heapq,itertools
from pathlib import Path
from scipy.optimize import linprog
from mixed_study import matrix
from functools import lru_cache
@lru_cache
def binary():
    global tmp
    tmp=tempfile.TemporaryDirectory()
    path=Path(tmp.name)/'pricing'
    subprocess.run(['c++','-O3','-std=c++17',str(Path(__file__).with_name('duty_columns.cpp')),'-o',str(path)],check=True)
    return path

def verify(pts,bases,z,kinds,w,plan):
    from mixed_study import TYPES
    assert len(plan)==len(z)==len(kinds)
    seen=[];ts=[];late=0.
    for k,seq in enumerate(plan):
        va,wh,power=TYPES[kinds[k]]
        def leg(p,q):
            x,y=q[0]-p[0],q[1]-p[1];d=math.hypot(x,y)
            if d==0:return 0.
            f=(x*w['u']+y*w['v'])/d
            return d/(60*(f+math.sqrt(va**2-w['u']**2-w['v']**2+f*f)))
        home=bases[z[k]];prev=home;tm=start=0.
        for h,a in enumerate(seq):
            assert a and (h or a<0) and 1<=abs(a)<=len(pts)
            if a<0:
                tm+=leg(prev,home)
                assert (tm-start)*power/60<=wh*.8+1e-7
                start=tm;prev=home
            i=abs(a)-1;seen.append(i)
            tm+=leg(prev,pts[i]);prev=pts[i];late+=max(0.,tm-2.)
        tm+=leg(prev,home)
        assert (tm-start)*power/60<=wh*.8+1e-7
        ts.append(tm)
    assert sorted(seen)==list(range(len(pts)))
    return .015*sum(ts)+.07*(max(ts)+late/len(pts))

def columns(pts,bases,z,kinds,w):
    n=len(pts);m=len(z)
    data=[str(n)+' '+str(m)]
    for j,h in zip(z,kinds):
        t,B=matrix(pts,[bases[j]],w,h)
        data.append(' '.join(map(str,[B,*t.ravel()])))
    res=subprocess.run([binary()],input='\n'.join(data)+'\n',text=True,capture_output=True,check=True)
    lines=[s.split() for s in res.stdout.splitlines()]
    k,mask,d,l=np.array([a[:4] for a in lines],dtype=float).T
    k=k.astype(int);mask=mask.astype(int)
    A=np.vstack([((mask[None,:]>>np.arange(n)[:,None])&1),np.arange(m)[:,None]==k])
    return A.astype(float),A[n:]*d,.015*d+.07*l/n,[list(map(int,a[4:])) for a in lines],k,mask

def solve(pts,bases,z,kinds,w,max_nodes=None):
    n=len(pts);m=len(z)
    if not (1<=n<=11 and 1<=m<=8 and len(kinds)==m):raise ValueError('frontier size')
    start=time.perf_counter()
    A,G,c,seq,ks,mask=columns(pts,bases,z,kinds,w)
    # With identical coverage, a faster lower-fee column dominates all slower costly alternatives.
    q=n+m;M=len(c)
    # A greedy partition plus the empty duty of each aircraft.
    pool=set(np.flatnonzero(mask==0).tolist())
    sets=[0]*m
    index={}
    for j,(k,a) in enumerate(zip(ks,mask)):
        val=c[j]+.07*G[k,j]
        if (k,a) not in index or val<index[k,a][0]:index[k,a]=(val,j)
    for i in range(n):
        avail=[(index[k,a|(1<<i)][0],k) for k,a in enumerate(sets) if (k,a|(1<<i)) in index]
        if not avail:return dict(status='INFEASIBLE',reason='unreachable')
        sets[min(avail)[1]]|=1<<i
    chosen=[index[k,a][1] for k,a in enumerate(sets)]
    pool.update(chosen)
    def score(js):return float(c[js].sum()+.07*G[:,js].sum(axis=1).max())
    ub=score(chosen);penalty=ub+1
    frontier=[(0.,0,(),())];ticket=itertools.count(1);closed=[];rounds=nodes=branches=0
    eye=np.eye(q);rhs=np.ones(q);zeros=np.zeros(m);tol=1e-7
    while frontier and (max_nodes is None or nodes<max_nodes):
        inherited,_,fixed,drop=heapq.heappop(frontier)
        if inherited>=ub-tol:closed.append(inherited);continue
        nodes+=1
        valid=np.ones(M,dtype=bool);valid[list(drop)]=False
        for j in fixed:
            valid[(ks==ks[j])|((mask&mask[j])!=0)]=False
            valid[j]=True
        bound=inherited;split=False
        while True:
            rounds+=1
            js=np.array(sorted(j for j in pool if valid[j]),int)
            with warnings.catch_warnings():
                warnings.filterwarnings('ignore',message='Unrecognized options.*threads.*')
                lp=linprog(np.r_[c[js],np.full(q,penalty),.07],np.c_[G[:,js],np.zeros((m,q)),-np.ones(m)],zeros,
                    np.c_[A[:,js],eye,np.zeros(q)],rhs,method='highs-ds',
                    options=dict(threads=1,primal_feasibility_tolerance=1e-9,dual_feasibility_tolerance=1e-9))
            if not lp.success:raise ArithmeticError(lp.message)
            beta=np.maximum(-lp.ineqlin.marginals,0.)
            if beta.sum()>.07:beta*=.07/beta.sum()
            dual=lp.eqlin.marginals.copy()
            rc=c-np.einsum('ij,i->j',A,dual)+np.einsum('ij,i->j',G,beta)
            rc[~valid]=np.inf
            # Repair each convexity dual by the most negative pricing residual.
            for k in range(m):
                ix=np.flatnonzero((ks==k)&valid)
                if not len(ix):
                    bound=math.inf;break
                dual[n+k]+=min(0.,float(rc[ix].min()))
            bound=max(bound,float(dual.sum())-1e-9)
            if bound>=ub-tol:break
            rc[js]=np.inf
            new=np.flatnonzero(rc< -1e-9)
            if len(new):
                for k in range(m):
                    candidates=new[ks[new]==k]
                    pool.update(candidates[np.argsort(rc[candidates])[:10]].tolist())
                continue
            # A fixed column must be present in any real integer solution:
            # all its aircraft's alternatives have been removed.
            frac=np.flatnonzero((lp.x[:len(js)]>1e-8)&(lp.x[:len(js)]<1-1e-8))
            if not len(frac):
                if lp.x[len(js):-1].sum()>1e-7:raise ArithmeticError('unresolved artificial variables')
                sel=js[lp.x[:len(js)]>.5].tolist()
                assert len(sel)==m and (A[:,sel].sum(axis=1)==1).all()
                if score(sel)<ub:ub=score(sel);chosen=sel
                assert bound>=ub-2e-7
                break
            h=int(js[min(frac,key=lambda i:abs(lp.x[i]-.5))])
            heapq.heappush(frontier,(bound,next(ticket),fixed+(h,),drop))
            heapq.heappush(frontier,(bound,next(ticket),fixed,drop+(h,)))
            branches+=1;split=True;break
        if not split:closed.append(bound)
    lower=min([ub]+closed+[v[0] for v in frontier])
    plan=[seq[i] for i in sorted(chosen,key=lambda j:ks[j])]
    assert abs(verify(pts,bases,z,kinds,w,plan)-ub)<1e-7
    return dict(status='OPTIMAL_TOL' if ub-lower<=2e-7 else 'NODE_LIMIT',lb=lower,ub=ub,plan=plan,labels=M,
        columns=len(pool),nodes=nodes,branches=branches,rounds=rounds,seconds=time.perf_counter()-start)
