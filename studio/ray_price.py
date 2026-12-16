"""One-dimensional coverage multiplier search with a longer fixed pricing horizon."""
from frontier_close import reprice
from intensify import *
def probe(job):
    c,z,r,u,lb,factors,budget=job
    pick=dict(o=r['o'],plan=r['plan'],ub=r['ub'],lb=lb,witness=None,factor=1.)
    for f in factors:
        w=dict(dual=[x*f for x in u[:-3]]+u[-3:])
        a=reprice((c,z,r,w,budget))
        if a['lb']>pick['lb']:pick=dict(a,factor=f)
    return pick
def previous(folder,seed):
    c,rec,m=load_case(folder,seed,100,['transfer','shuffle','focus','active','tail','close','last','repair'])
    for name in ['boost','focus','active','tail','close','last']:
        for h in read(folder/f'{name}_{seed}_100.json')['blocks']:
            for r in h['rows']:
                if r['witness']:rec[h['i']][r['o']]['u']=r['witness']['dual']
    return c,rec,m
def run_ray(c,rec,m,pool,blocks,save):
    seen={h['i']for h in blocks}
    for _ in range(len(m.upper)-len(seen)):
        i=min((j for j in m.upper if j not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
        if score(m.theta[i],m.p,*m.risk)['value']>=m.optimize()['ub']*.90001:break
        seen.add(i);tic=time.monotonic()
        steps=[.984,.993,.997,1.004,1.008,1.014]
        budget=160000
        rows=list(pool.map(probe,[(c,m.homes[i],r,r['u'],float(m.theta[i,o]),steps,budget) for o,r in enumerate(rec[i])]))
        m.refine(i,rows)
        blocks.append(dict(i=i,budget=budget,rows=rows,seconds=time.monotonic()-tic,result=m.optimize()))
        save(blocks)
def execute(folder,seed,pool):
    c,rec,m=previous(folder,seed)
    dest=folder/f'ray_{seed}_100.json';blocks=[]
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows'])
    def save(b):
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=b))
        if b:print(seed,len(b),b[-1]['i'],round(pr.gap(m.optimize()),6),round(b[-1]['seconds'],2),flush=True)
    run_ray(c,rec,m,pool,blocks,save)
    m.milp();save(blocks)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);a=p.parse_args()
    with pf.pool(6) as pool:
        for seed in run.SEEDS:execute(a.out,seed,pool)
