"""Sublevel decision oracle for three aircraft."""
import ctypes,tempfile,subprocess
from functools import lru_cache
from boost import *
@lru_cache
def lib():
    with tempfile.TemporaryDirectory() as d:
        so=Path(d)/'join.so'
        subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC',str(Path(__file__).with_name('join.cpp')),'-o',str(so)],check=True)
        f=ctypes.CDLL(str(so)).join3;i,p=ctypes.c_int,ctypes.c_void_p
        f.argtypes=[i,i,p,p,p,p,ctypes.c_double,p,p];f.restype=i
        return f

def join(args,u,lo,target,limit,frontier=False):
    pts,bases,z,kinds,w=args;n=len(pts)
    assert n<=60 and len(z)==3 and min(u[n:])>=0 and abs(sum(u[n:])-.07)<1e-9
    mats=[pf.mix.matrix(pts,[bases[j]],w,k) for k,j in zip(kinds,z)]
    d=np.ascontiguousarray([t for t,b in mats]);B=np.array([b for t,b in mats])
    dual=np.array(u,dtype='float64');lower=np.array(lo,dtype='float64')
    assert dual.shape==(n+3,) and lower.shape==(3,)
    dest=np.zeros((3,n),dtype='int32');info=np.zeros(7)
    assert 0<limit<2**31
    done=lib()(n,-limit if frontier else limit,d.ctypes.data,B.ctypes.data,dual.ctypes.data,lower.ctypes.data,target,dest.ctypes.data,info.ctypes.data)
    if done not in (0,1) or (done and max(info[:3])>limit):
        raise ArithmeticError("invalid enumeration completion flag")
    a=dict(done=bool(done),vis=info[:3].tolist(),counts=info[3:6].tolist(),target=target,limit=limit)
    if done:
        a['lb']=float(info[6]-1e-7)
        if np.any(dest):
            plan=[[int(i) for i in row if i] for row in dest]
            a.update(plan=plan,ub=pf.bp.verify(*args,plan))
            assert abs(info[6]-a['ub'])<1e-7
    return a

def combine(job):
    c,z,i,r,limit=job
    o=r['o'];args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    out=dict(o=o,lb=r['lb'],ub=r['ub'],plan=r['plan'],trials=[])
    a=r.get('witness')
    if not a:return out
    base=r['lb']
    for fraction in ([.055,.03,.012] if c['n']==20 else [.035,.015,.005]):
        target=min(out['ub'],base*(1+fraction))
        test=join(args,a['dual'],a['low'],target,limit)
        out['trials'].append(test)
        if test['done']:
            out['lb']=max(out['lb'],test['lb'])
            if 'ub' in test and test['ub']<out['ub']:out.update(plan=test['plan'],ub=test['ub'])
            break
    assert out['lb']<=out['ub']+1e-7
    return out

def execute(folder,n,seed,pool):
    c,rec,m=inputs(folder,seed,n)
    src=read(folder/f'boost_{seed}_{n}.json')
    assert len(src['blocks'])=={20:18,30:14}[n]
    active={}
    for h in src['blocks']:
        active[h['i']]=h['rows'];m.refine(h['i'],h['rows'])
    dest=folder/f'join_{seed}_{n}.json';blocks=[]
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);del active[h['i']]
    for _ in range(len(blocks),8 if n==20 else 9):
        i=min(active,key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
        tic=time.monotonic()
        rows=list(pool.map(combine,[(c,m.homes[i],i,r,95000 if n==20 else 39000) for r in active.pop(i)]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,seconds=time.monotonic()-tic,result=s))
        run.write(dest,dict(sha=src['sha'],blocks=blocks))
        print(seed,n,i,len(blocks),sum(any(t['done'] for t in r['trials']) for r in rows),round(pr.gap(s),5),round(blocks[-1]['seconds'],2),flush=True)
    m.milp()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=3)
    p.add_argument('--out',type=Path,default=OUT);p.add_argument('--sizes',type=int,nargs='+',default=[20,30])
    a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in run.SEEDS:execute(a.out,n,seed,pool)
