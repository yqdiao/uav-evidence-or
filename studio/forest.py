"""Lagrangian bound for at most two symmetric tours with prescribed homes."""
import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree

def forest(t,iterations=18):
    n=len(t)-2
    cost=(t+t.T)/2
    if n<3 or iterations<1:return 0.
    penalty=np.zeros(n)
    orig=cost[:n,:n]
    best=0.
    step=float(np.median(orig))*0.4
    # Cycle edges never have a fixed charge. Shift by a constant only for MST.
    for r in range(iterations):
        w=orig+penalty[:,None]+penalty[None,:]
        shift=1.-w.min()
        a=minimum_spanning_tree(w+shift).tocoo()
        if a.nnz!=n-1:raise ArithmeticError('tree')
        tree=float(w[a.row,a.col].sum())
        deg=np.bincount(np.r_[a.row,a.col],minlength=n)
        root=cost[n:,:n]+penalty
        idx=root.argmin(axis=1)
        price=2*root[np.arange(2),idx]
        max_edge=int(a.data.argmax())
        i,j=a.row[max_edge],a.col[max_edge]
        q=int(price.argmin())
        one=tree+price[q]
        two=tree-w[i,j]+price.sum()
        if one<=two:
            deg[idx[q]]+=2
        else:
            deg[i]-=1;deg[j]-=1
            deg[idx[0]]+=2;deg[idx[1]]+=2
        best=max(best,min(one,two)-2*penalty.sum())
        g=deg-2
        norm=np.linalg.norm(g)
        if norm<1e-9:break
        penalty+=step*(1-r/iterations)*g/norm
    return float(best)
