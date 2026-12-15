"""Certified route and arrival bounds. Penalties may be arbitrary real numbers."""
import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.optimize import linear_sum_assignment
from functools import lru_cache
import math

def prefix(t,m):
    # A prefix of k visits shortcuts inter-sortie returns. With roots merged,
    # its k edges are a forest. Directed transit = symmetric length + potential.
    n=len(t)-m
    q=(t+t.T)*.5
    potential=(t[:,0]-t[0,:])*.5 # directed time = symmetric + pot(i) - pot(j)
    reduced=q[:n+1,:n+1].copy()
    reduced[n,:n]=reduced[:n,n]=q[n:,:n].min(axis=0)
    added=minimum_spanning_tree(reduced+1).data-1
    forest=np.sort(added).cumsum()
    # At most m nonempty prefixes. Drop nonpositive corrections if idle.
    discount=np.maximum(0,np.sort(potential[:n])[::-1][:min(n,m)]-np.sort(potential[n:])[:min(n,m)]).cumsum()
    path=forest-discount[np.minimum(np.arange(n),len(discount)-1)]
    # Directed assignment with at most one successor per vertex.
    cost=t[:,:n].copy()
    np.fill_diagonal(cost,np.inf)
    incoming=np.sort(cost.min(axis=0)).cumsum()
    # symmetric metric plus Johnson potentials turning edge weights back
    # to directed lengths gives a second, direction-aware graphic bound
    g=np.minimum(t,t.T)[:n+1,:n+1].copy()
    g[n,:n]=g[:n,n]=t[n:,:n].min(axis=0)
    direct=np.sort(minimum_spanning_tree(g+1).data-1).cumsum()
    return np.maximum.reduce((path,incoming,direct))/m

def path_tree(t,m,limit=110):
    # Enumerate the number of nonempty aircraft via the cheapest r-forest.
    # Two terminal edges attach each used home to the target forest.
    n=len(t)-m
    sym=(t+t.T)/2
    targets=sym[:n,:n];root=sym[n:,:n]
    u=np.zeros(n);best=0.;best_u=u.copy()
    idx=np.arange(m);R=min(m,n)
    typical=np.median(np.partition(targets,min(n-1,2),axis=1)[:,min(n-1,2)])
    # subgradient ascent, with bounded momentum. Validity is independent of steps.
    momentum=np.zeros(n)
    for step in range(limit):
        a=targets+u[:,None]+u[None,:]
        edges=minimum_spanning_tree(a+(1-a.min())).tocoo()
        if edges.nnz!=n-1:raise ValueError('invalid tree')
        cost=a[edges.row,edges.col]
        cut=cost.argsort()[::-1][:R-1]
        penalties=root+u
        cols=penalties.argmin(axis=1)
        terminals=2*penalties[idx,cols]
        active=terminals.argsort()[:R]
        scores=cost.sum()-np.r_[0.,cost[cut].cumsum()]+terminals[active].cumsum()-2*u.sum()
        r=scores.argmin()
        if scores[r]>best:best=float(scores[r]);best_u=u.copy()
        degree=np.bincount(np.concatenate((edges.row,edges.col)),minlength=n)
        for i in cut[:r]:
            degree[edges.row[i]]-=1;degree[edges.col[i]]-=1
        for k in active[:r+1]:degree[cols[k]]+=2
        if np.all(degree==2):break
        momentum=.6*momentum+.4*(degree-2)
        u+=typical*.68*(1-step/limit)**1.5*momentum
    return best,best_u

def certified(t,m=2,iterations=100):
    n=len(t)-m
    assert n>=1 and m>=1
    lower_dist,u=path_tree(t,m,iterations)
    # Another necessary condition: two distinct neighbours for multi-target
    # paths. Repeated home edges are allowed for singleton sorties.
    arc=t.copy();np.fill_diagonal(arc[:n,:n],np.inf)
    ri,ci=linear_sum_assignment(arc)
    radial=(t[:n,n:]+t[n:,:n].T).min(axis=1)
    dist=max(lower_dist,float(arc[ri,ci].sum()),float(radial.max()))
    # First, second, ... arrivals are bounded by rooted prefix forests.
    early=np.maximum(np.sort(t[n:,:n].min(axis=0)),prefix(t,m))
    end=max(dist/m,float(radial.max()))
    # At least one aircraft needs a final inbound leg after the last arrival.
    end=max(end,early[-1]+float(t[:n,n:].min()))
    return max(0,.015*dist+.07*(end+np.maximum(early-2,0).mean())-1e-8)

@lru_cache
def lib():
    import tempfile,subprocess,ctypes
    from pathlib import Path
    here=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as d:
        obj=Path(d)/'bound.so'
        subprocess.run(['c++','-O3','-shared','-fPIC','-std=c++17',str(here/'duty_bound.cpp'),'-o',str(obj)],check=True)
        fn=ctypes.CDLL(str(obj)).lower
        i,x,p=ctypes.c_int,ctypes.c_double,ctypes.c_void_p
        fn.argtypes=[i,i,p,p,i,x,p];fn.restype=x
    return fn
def walk(t,m,ub,rounds=60,B=14.4):
    n=len(t)-m
    t=np.ascontiguousarray(t,dtype='float64')
    assert 0<n<=150 and 0<m<=12 and rounds>0 and t.shape==(n+m,n+m) and np.isfinite(t).all()
    ok=np.ascontiguousarray(t[n:,:n]+t[:n,n:].T<=B+1e-9,dtype=np.uint8)
    vec=np.zeros(n+m)
    v=lib()(n,m,t.ctypes.data,ok.ctypes.data,rounds,ub,vec.ctypes.data)
    assert np.isfinite(v) and min(vec[n:])>=0 and abs(sum(vec[n:])-.07)<1e-9
    return max(0,v-1e-7)
