from join_price import *
@lru_cache
def engine():
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/'exchange.so'
        subprocess.run(['c++','-std=c++17','-O3','-shared','-fPIC',str(Path(__file__).with_name('exchange.cpp')),'-o',str(f)],check=True)
        fn=ctypes.CDLL(str(f)).exchange
        i,p=ctypes.c_int,ctypes.c_void_p
        fn.argtypes=[i,i,p,p,i,i,p];fn.restype=ctypes.c_double
        return fn
def move(job):
    c,z,r,it,rep=job;n=c['n'];o=r['o'];w=c['winds'][o]
    mats=[pf.mix.matrix(c['pts'],[c['bases'][j] for j in z],w,k) for k in c['kinds']]
    d=np.ascontiguousarray([t for t,b in mats]);limits=np.array([b for t,b in mats])
    seq=np.zeros((3,n),dtype='int32')
    for k,s in enumerate(r['plan']):seq[k,:len(s)]=s
    v=engine()(n,3,limits.ctypes.data,d.ctypes.data,2190+o+it*30,rep,seq.ctypes.data)
    plans=[[int(x) for x in row if x] for row in seq]
    assert abs(pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],w,plans)-v)<1.e-7
    return dict(o=o,ub=min(v,r['ub']),plan=plans if v<r['ub'] else r['plan'],lb=0.)
def assemble(folder,seed,n,extra=True):
    c,rec,m=inputs(folder,seed,n)
    for k in ['boost']+(['join'] if n<=30 else [])+(['move'] if extra else []):
        src=read(folder/f'{k}_{seed}_{n}.json')
        assert src['sha']==pf.canonical_hash(c)
        for h in src['blocks']:
            i=h['i'];m.refine(i,h['rows'])
            for a,b in zip(rec[i],h['rows'],strict=True):
                if b['ub']<a['ub']:a.update(ub=b['ub'],plan=b['plan'])
    return c,rec,m
def search(folder,seed,n,pool):
    dest=folder/f'move_{seed}_{n}.json'
    if dest.exists():return
    c,rec,m=assemble(folder,seed,n,False)
    blocks=[];seen=set()
    for it in range(5):
        i=min((i for i in m.upper if i not in seen),key=lambda j:score(m.upper[j],m.p,*m.risk)['value'])
        seen.add(i);tic=time.monotonic()
        rows=list(pool.map(move,[(c,m.homes[i],r,it,{20:42,30:36,50:28,100:15}[n]) for r in rec[i]]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,result=s,seconds=time.monotonic()-tic))
    m.milp()
    run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
    print(seed,n,pr.gap(s),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--sizes',nargs='+',type=int,default=[20,30,50,100]);p.add_argument('--workers',type=int,default=4)
    a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in run.SEEDS:search(a.out,seed,n,pool)
