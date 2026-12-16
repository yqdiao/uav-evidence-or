"""Restart on open cases with a narrower dual box. All bounds go through Master.refine."""
from active_price import *
def tighten(c,z,o,r,u,lb,steps,budget):
    n=c['n']
    args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    a=stabilize(args,u,r['plan'],lb,steps,budget,width=.011 if n==100 else .022)
    return dict(a,o=o,plan=r['plan'],ub=r['ub'])
def process(job):return tighten(*job)
def execute(folder,n,seed,pool):
    c,rec,m=load_case(folder,seed,n,['transfer','shuffle','focus','active'])
    dest=folder/f'tail_{seed}_{n}.json'
    def renew(h):
        for r in h['rows']:
            if r['witness']:rec[h['i']][r['o']]['u']=r['witness']['dual']
    for name in ['boost','focus','active']:
        for h in read(folder/f'{name}_{seed}_{n}.json')['blocks']:renew(h)
    blocks=[];hits=[0]*len(m.homes)
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);renew(h);hits[h['i']]+=1
    for _ in range(len(blocks),24):
        s=m.optimize();i=s['master']
        if pr.gap(s)<.09995 or hits[i]>=3:break
        hits[i]+=1;tic=time.monotonic()
        steps,budget=(32,51000) if n==50 else (17,7000)
        rows=list(pool.map(process,[(c,m.homes[i],o,r,r['u'],float(m.theta[i,o]),steps,budget) for o,r in enumerate(rec[i])]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,result=s,steps=steps,budget=budget,seconds=time.monotonic()-tic))
        renew(blocks[-1])
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
        print(n,seed,len(blocks),i,round(pr.gap(s),6),round(blocks[-1]['seconds'],2),flush=True)
    run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
    m.milp()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--workers',type=int,default=6)
    a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for n in (50,100):
            for seed in run.SEEDS:execute(a.out,n,seed,pool)
