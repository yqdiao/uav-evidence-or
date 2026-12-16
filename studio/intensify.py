"""Iterated cross-scenario repair and repeated bound improvement on weak homes."""
from transfer import transfer
from exchange import *

def load_case(folder,seed,n,phases):
    c,rec,m=assemble(folder,seed,n)
    for k in phases:
        x=read(folder/f'{k}_{seed}_{n}.json')
        assert x['sha']==pf.canonical_hash(c)
        for b in x['blocks']:
            m.refine(b['i'],b['rows'])
            for a,r in zip(rec[b['i']],b['rows'],strict=True):
                if r['ub']<a['ub']:a.update(plan=r['plan'],ub=r['ub'])
    return c,rec,m

def best_routes(job):
    c,z,records,o,rep=job
    r=transfer((c,z,records,o))
    return move((c,z,r,rep,16 if c['n']<100 else 6))

def exchange_rounds(folder,n,seed,pool):
    dest=folder/f'shuffle_{seed}_{n}.json'
    if dest.exists():return
    c,rec,m=load_case(folder,seed,n,['transfer'])
    blocks=[]
    for it in range(4):
        byub=sorted(m.upper,key=lambda j:score(m.upper[j],m.p,*m.risk)['value'])
        ids=byub[:10 if it==0 else 4]
        for i in ids:
            v=[dict(plan=r['plan'],ub=r['ub']) for r in rec[i]]
            rows=list(pool.map(best_routes,[(c,m.homes[i],v,o,100+it) for o in range(30)]))
            m.refine(i,rows)
            for a,r in zip(rec[i],rows,strict=True):a.update(ub=r['ub'],plan=r['plan'])
            blocks.append(dict(i=i,rows=rows,result=m.optimize()))
    m.milp()
    run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
    print(n,seed,pr.gap(m.optimize()),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--workers',type=int,default=5)
    p.add_argument('--sizes',nargs='+',type=int,default=[50,100,30,20]);a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in run.SEEDS:exchange_rounds(a.out,n,seed,pool)
