from anytime import *
import ctypes,subprocess,tempfile
from functools import lru_cache
from pathlib import Path
@lru_cache
def load():
    with tempfile.TemporaryDirectory() as folder:
        f=Path(folder)/'memory.so'
        subprocess.run(['c++','-std=c++17','-O3','-shared','-fPIC',str(Path(__file__).with_suffix('.cpp')),'-o',str(f)],check=True)
        fn=ctypes.CDLL(str(f)).memory6
        p,i=ctypes.c_void_p,ctypes.c_int
        fn.argtypes=[i,i,p,p,ctypes.c_double,p];fn.restype=ctypes.c_double
        return fn
def oracle(t,u,a,w):
    n=len(t)-1
    assert t.shape==(n+1,n+1) and len(u)>=n and 0<w<=10
    t=np.ascontiguousarray(t,float);u=np.ascontiguousarray(u,float)
    path=np.zeros(n+1,np.int32)
    val=load()(n,w,t.ctypes.data,u.ctypes.data,a,path.ctypes.data)
    return val,path[1:path[0]+1].tolist()
def mats(c,z,o):
    return [pf.mix.matrix(c['pts'],[c['bases'][j]],c['winds'][o],kind)[0] for j,kind in zip(z,c['kinds'])]
def ascent(c,z,o,start,rounds):
    t=mats(c,z,o);n=c['n']
    u=np.array(start);unit=np.mean(abs(u[:n]));best=-1e20;direction=np.zeros_like(u)
    for it in range(rounds):
        g=np.ones_like(u);v=u[:n].sum()
        for k,d in enumerate(t):
            y,path=oracle(d,u,.015+u[n+k],3)
            v+=y
            np.add.at(g,path,-1.)
            g[n+k]=sum(d[i,j] for i,j in zip([n]+path,path+[n]))
        if v>best:best=v;saved=u.copy()
        g[n:]-=g[n:].mean()
        direction=.5*direction+g/max(.001,np.linalg.norm(g))
        step=unit*.023*np.sqrt(n)*(.03+(1-it/rounds)**2)
        u+=step*direction/max(.001,np.linalg.norm(direction))
        u[n:]=np.maximum(0,u[n:]-max((np.cumsum(np.sort(u[n:])[::-1])-.07)/np.arange(1,4)))
    return saved.tolist()
def price(c,z,o,start,d,v):
    args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    if not v:return repair5.bound(*args,d,start)
    u=ascent(c,z,o,start,d)
    return pf.dual.bound(*args,1,u)
if __name__=='__main__':
    load();repair5.library();pf.dual.library()
    c,b,*_=checkpoint(196613,100);m,p,u=prepare(c,b,.5)
    for i,o in [(23,21),(23,0),(16,14)]:
        z=m.homes[i];x=u[i,o]
        for v in range(2):
            t=clock();a=price(c,z,o,x,180 if not v else 28,v)
            x=a['dual'];low=[oracle(d,x,.015+x[100+k],6)[0] for k,d in enumerate(mats(c,z,o))]
            print(i,o,v,clock()-t,m.theta[i,o],a['lower'],a['constant']+sum(low),m.upper[i][o],flush=True)
