import numpy as np,ctypes,tempfile,subprocess,time
from pathlib import Path
from functools import lru_cache
from mixed_study import matrix
@lru_cache
def load():
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'ng.so'
        subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',str(Path(__file__).with_suffix('.cpp')),'-o',str(f)],check=True)
        fun=ctypes.CDLL(str(f)).ng
        i,p,x=ctypes.c_int,ctypes.c_void_p,ctypes.c_double
        fun.argtypes=[i,i,i,p,p,x,p];fun.restype=x
        return fun
def oracle(t,u,a,width,arcs):
    n=len(t)-1
    assert 0<=width<=8 and 1<=n<=120 and len(u)>=n
    v=np.zeros(n+1,dtype=np.int32)
    t=np.ascontiguousarray(t,dtype='float64');u=np.ascontiguousarray(u,dtype='float64')
    val=load()(n,width,arcs,t.ctypes.data,u.ctypes.data,a,v.ctypes.data)
    return val,v[1:v[0]+1].tolist()

def certify(c,z,o,u,width):
    n=c['n'];lo=[]
    assert len(u)==n+3 and min(u[n:])>=0 and abs(sum(u[n:])-.07)<1e-9
    for k,j in enumerate(z):
        t=matrix(c['pts'],[c['bases'][j]],c['winds'][o],c['kinds'][k])[0]
        lo.append(oracle(t,u,.015+u[n+k],width,n)[0])
    return dict(dual=list(u),low=lo,width=width)

def test():
    import itertools
    rng=np.random.default_rng(123)
    for n in range(3,9):
        pts=rng.uniform(-1800,1800,(n,2)).tolist()
        t=matrix(pts,[[0.,0.]],dict(u=5.,v=-3.),0)[0]
        for it in range(5):
            u=rng.uniform(.003,.13,n);a=.035
            best=0.
            for l in range(1,n+1):
                for route in itertools.permutations(range(n),l):
                    tot=0.;fee=0.;j=n
                    for i in route:
                        tot+=t[j,i];fee+=.07/n*max(0.,tot-2)-u[i];j=i
                    best=min(best,fee+a*(tot+t[j,n]))
            vals=[oracle(t,u,a,width,n)[0] for width in (1,3,5,7)]
            assert all(x<=y+1.e-9 for x,y in zip(vals,vals[1:]+[best])),(n,vals,best)
    print('30 exhaustive tests passed')
if __name__=='__main__':test()
