import ctypes,subprocess,tempfile
from pathlib import Path
from functools import lru_cache
import numpy as np
import mixed_study as mix
@lru_cache
def library():
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'dual.so'
        subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',str(Path(__file__).with_name('candidate4.cpp')),'-o',str(f)],check=True)
        fn=ctypes.CDLL(str(f)).optimize
        i,p=ctypes.c_int,ctypes.c_void_p
        fn.argtypes=[i,i,i,p,p,i,p,p,i];fn.restype=ctypes.c_double
        return fn
def bound(pts,bases,z,types,w,rounds,warm=None):
    n,b,m=len(pts),len(bases),len(z)
    assert 0<n<=150 and 0<m<=8 and len(types)==m and min(z)>=0 and max(z)<b and rounds>0
    d=np.ascontiguousarray([mix.matrix(pts,bases,w,k)[0] for k in types],dtype=np.float64)
    homes=np.asarray(z,dtype=np.int32)
    x=np.zeros(n+m) if warm is None else np.array(warm,dtype=np.float64)
    assert x.shape==(n+m,)
    a=np.empty((m,b))
    v=library()(n,m,b,homes.ctypes.data,d.ctypes.data,rounds,x.ctypes.data,a.ctypes.data,int(warm is not None))
    assert min(x[n:])>=0 and abs(sum(x[n:])-.07)<1.e-10 and abs(v-sum(x[:n])-sum(a[k,j] for k,j in enumerate(z)))<1e-8
    return dict(dual=x.tolist(),constant=float(sum(x[:n]))-1e-7,coef=a.tolist(),lower=v-1e-7)
