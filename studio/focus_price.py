"""Bound the lowest-scoring deployments via additional column search and exact sublevel checks."""
from intensify import *
def deepen(job):
    c,z,r,n,rounds,budget=job
    o=r['o'];args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    a=stabilize(args,r['u'],r['plan'],r['lb'],rounds,budget,width=.055 if n==30 else .026 if n==50 else .012)
    out=dict(a,o=o,ub=r['ub'],plan=r['plan'],trials=[])
    w=a['witness'] or r.get('prior')
    if w and n<=50:
        base=sum(w['dual'][:n])+sum(w['low'])-1.e-7
        for factor in ([.037,.024,.012] if n==30 else [.016,.008]):
            target=min(base*(1+factor),r['ub'])
            if target<out['lb']+1.e-6:break
            t=join(args,w['dual'],w['low'],target,130000 if n==30 else 38000)
            out['trials'].append(t)
            if t['done']:
                out['lb']=max(t['lb'],out['lb'])
                if t.get('ub',math.inf)<out['ub']:out.update(ub=t['ub'],plan=t['plan'])
                break
    assert out['lb']<=out['ub']+1.e-7
    return out
def execute(folder,n,seed,pool):
    dest=folder/f'focus_{seed}_{n}.json'
    c,rec,m=load_case(folder,seed,n,['transfer'])
    for h in read(folder/f'boost_{seed}_{n}.json')['blocks']:
        for a,r in zip(rec[h['i']],h['rows'],strict=True):
            if r['witness']:a.update(u=r['witness']['dual'],prior=r['witness'])
    blocks=[];seen=set()
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);seen.add(h['i'])
    times,rounds,budget={30:(8,15,24000),50:(7,8,7000),100:(6,4,2200)}[n]
    for _ in range(len(blocks),times):
        i=min((j for j in m.upper if j not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
        seen.add(i);tic=time.monotonic()
        rows=list(pool.map(deepen,[(c,m.homes[i],dict(r,lb=float(m.theta[i,o])),n,rounds,budget) for o,r in enumerate(rec[i])]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,rounds=rounds,budget=budget,seconds=time.monotonic()-tic,result=s))
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
        print(n,seed,len(blocks),i,round(pr.gap(s),5),round(blocks[-1]['seconds'],2),flush=True)
    m.milp()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--workers',type=int,default=6)
    p.add_argument('--sizes',nargs='+',type=int,default=[50,100,30]);a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for n in a.sizes:
            for seed in run.SEEDS:execute(a.out,n,seed,pool)
