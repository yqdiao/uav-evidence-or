"""Rescore sequence transfers, then independently replay the selected routes."""
from exchange import *
def transfer(job):
    c,z,records,o=job
    n=c['n'];w=c['winds'][o]
    mats=[pf.mix.matrix(c['pts'],[c['bases'][j] for j in z],w,k) for k in c['kinds']]
    d=np.ascontiguousarray([t for t,b in mats]);limits=np.array([b for t,b in mats])
    row=records[o]
    out=dict(ub=row['ub'],plan=row['plan'],o=o,lb=0.,source=o)
    seen=set()
    for j,r in enumerate(records):
        key=tuple(tuple(abs(a) for a in p) for p in r['plan'])
        if key in seen:continue
        seen.add(key)
        if any(d[k,n+k,i-1]+d[k,i-1,n+k]>limits[k]+1e-9 for k,seq in enumerate(key) for i in seq):continue
        seq=np.zeros((3,n),dtype='int32')
        for k,s in enumerate(r['plan']):seq[k,:len(s)]=s
        v=engine()(n,3,limits.ctypes.data,d.ctypes.data,0,1,seq.ctypes.data)
        if v<out['ub']:
            plan=[[int(a) for a in s if a] for s in seq]
            out.update(ub=v,plan=plan,source=j)
    assert abs(pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],w,out['plan'])-out['ub'])<1e-7
    return out
def execute(folder,n,seed,pool):
    dest=folder/f'transfer_{seed}_{n}.json'
    if dest.exists():return
    c,rec,m=assemble(folder,seed,n)
    blocks=[]
    for i in sorted(m.upper,key=lambda j:score(m.upper[j],m.p,*m.risk)['value'])[:6]:
        records=[dict(plan=r['plan'],ub=r['ub']) for r in rec[i]]
        rows=list(pool.map(transfer,[(c,m.homes[i],records,o) for o in range(len(m.p))]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,result=s))
    m.milp()
    run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
    print(seed,n,pr.gap(s),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);a=p.parse_args()
    with pf.pool(5) as pool:
        for n in (20,30,50,100):
            for seed in run.SEEDS:execute(a.out,n,seed,pool)
