from memory6 import *
import itertools
rng=np.random.default_rng(611)
for n in range(3,9):
    pts=rng.uniform(-1800,1800,(n,2)).tolist()
    t=pf.mix.matrix(pts,[[0.,0.]],dict(u=5.,v=-3.),0)[0]
    for it in range(5):
        u=rng.uniform(.003,.13,n);a=.035;best=0.
        for l in range(1,n+1):
            for route in itertools.permutations(range(n),l):
                tot=0.;fee=0.;j=n
                for i in route:
                    tot+=t[j,i];fee+=.07/n*max(0.,tot-2)-u[i];j=i
                best=min(best,fee+a*(tot+t[j,n]))
        for w in (3,5,7):
            x,path=oracle(t,u,a,w)
            assert x<=ng_walk.oracle(t,u,a,w,n)[0]+1e-9<=best+2e-9
            prev=n;tot=fee=0.
            for j,i in enumerate(path):
                tot+=t[prev,i];fee+=.07/n*(max(0.,tot-2) if not j else tot-2)-u[i];prev=i
            assert abs(x-fee-a*(tot+t[prev,n]))<1.e-8
print('30 elementary comparisons, 90 paths verified')
