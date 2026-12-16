"""Reprice fixed multipliers at deeper label limits. No extra dual steps."""
from intensify import *
def reprice(args):
    c,z,r,w,budget=args
    n=c['n'];o=r['o']
    out=dict(o=o,plan=r['plan'],ub=r['ub'],lb=0.,witness=None,closed=0,labels=0)
    if not w:return out
    u=w['dual'];low=[]
    for k,j in enumerate(z):
        t,B=pf.mix.matrix(c['pts'],[c['bases'][j]],c['winds'][o],c['kinds'][k])
        ok=t[n,:n]+t[:n,n]<=B+1.e-9
        p,v,l,done,x=bf.price(t,u[:n],ok,B,.015+u[n+k],budget,'labels')
        low.append(l);out['closed']+=int(done);out['labels']+=x
    out.update(witness=dict(dual=u,low=low),lb=sum(u[:n])+sum(low)-1e-7)
    return out
def close_open(c,rec,m,pool,witnesses,blocks,save):
    for budget in (100000,400000):
        seen={h['i'] for h in blocks if h['budget']==budget}
        for _ in range(len(m.upper)-len(seen)):
            i=min((j for j in m.upper if j not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
            if score(m.theta[i],m.p,*m.risk)['value']>=m.optimize()['ub']*.9002:break
            seen.add(i);tic=time.monotonic()
            rows=list(pool.map(reprice,[(c,m.homes[i],r,witnesses.get((i,o)),budget) for o,r in enumerate(rec[i])]))
            m.refine(i,rows)
            blocks.append(dict(i=i,budget=budget,rows=rows,seconds=time.monotonic()-tic,result=m.optimize()))
            save(blocks)
        if pr.gap(m.optimize())<.10:break
def execute(folder,seed,pool):
    n=100
    c,rec,m=load_case(folder,seed,n,['transfer','shuffle','focus','active','tail'])
    dest=folder/f'close_{seed}_{n}.json'
    witnesses={}
    for name in ['boost','focus','active','tail']:
        for h in read(folder/f'{name}_{seed}_{n}.json')['blocks']:
            for r in h['rows']:
                if r['witness']:witnesses[h['i'],r['o']]=r['witness']
    blocks=[]
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows'])
    def save(b):
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=b))
        if b:print(seed,len(b),b[-1]['i'],round(pr.gap(m.optimize()),6),round(b[-1]['seconds'],2),flush=True)
    close_open(c,rec,m,pool,witnesses,blocks,save)
    m.milp();save(blocks)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    a=p.parse_args()
    with pf.pool(6) as pool:
        for seed in run.SEEDS:execute(a.out,seed,pool)
