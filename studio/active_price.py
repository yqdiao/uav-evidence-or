"""Continue the master for all large cases still above the ten percent target."""
from intensify import *
def job(data):
    c,z,o,u,r,lb,steps,budget=data
    args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    a=stabilize(args,u,r['plan'],lb,steps,budget,width=.025 if c['n']==50 else .016)
    return dict(a,o=o,ub=r['ub'],plan=r['plan'])
def execute(folder,n,seed,pool):
    c,rec,m=load_case(folder,seed,n,['transfer','shuffle','focus'])
    dest=folder/f'active_{seed}_{n}.json'
    for name in ['boost','focus']:
        for h in read(folder/f'{name}_{seed}_{n}.json')['blocks']:
            for r in h['rows']:
                if r['witness']:rec[h['i']][r['o']]['u']=r['witness']['dual']
    blocks=[];seen=set()
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);seen.add(h['i'])
    steps,budget=(25,35000) if n==50 else (10,4800)
    for _ in range(len(blocks),16):
        i=min((j for j in m.upper if j not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
        if score(m.theta[i],m.p,*m.risk)['value']>=m.optimize()['ub']*.901:break
        seen.add(i);tic=time.monotonic()
        rows=list(pool.map(job,[(c,m.homes[i],o,r['u'],r,float(m.theta[i,o]),steps,budget) for o,r in enumerate(rec[i])]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,result=s,steps=steps,budget=budget,seconds=time.monotonic()-tic))
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
        print(n,seed,len(blocks),i,round(pr.gap(s),6),round(blocks[-1]['seconds'],2),flush=True)
    m.milp()
    run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--workers',type=int,default=6)
    a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for n in (50,100):
            for seed in run.SEEDS:execute(a.out,n,seed,pool)
