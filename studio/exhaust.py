"""Deep sublevel separation on the active master set, 30 tasks."""
from intensify import *
def check(job):
    c,z,o,w,r,lb,limit=job
    args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
    out=dict(o=o,lb=lb,ub=r['ub'],plan=r['plan'],trials=[])
    if not w or lb>=r['ub']-1.e-6:return out
    base=sum(w['dual'][:30])+sum(w['low'])-1e-7
    for factor in (.046,.035,.026):
        target=min(base*(1+factor),out['ub'])
        if target<=lb+1.e-6:break
        test=join(args,w['dual'],w['low'],target,limit,frontier=True)
        out['trials'].append(test)
        if test['done']:
            out['lb']=max(lb,test['lb'])
            if test.get('ub',math.inf)<r['ub']:out.update(plan=test['plan'],ub=test['ub'])
            break
    assert out['lb']<=out['ub']+1.e-7
    return out
def execute(folder,seed,pool,limit):
    c,rec,m=load_case(folder,seed,30,['transfer','shuffle','focus'])
    dest=folder/f'exhaust_{seed}_30.json'
    witnesses={}
    for name in ['boost','focus']:
        for h in read(folder/f'{name}_{seed}_30.json')['blocks']:
            for r in h['rows']:
                if r['witness']:witnesses[h['i'],r['o']]=r['witness']
    blocks=[];seen=set()
    if dest.exists():
        blocks=read(dest)['blocks']
        for h in blocks:m.refine(h['i'],h['rows']);seen.add(h['i'])
    for _ in range(len(blocks),14):
        i=min((j for j in m.upper if j not in seen),key=lambda j:score(m.theta[j],m.p,*m.risk)['value'])
        if score(m.theta[i],m.p,*m.risk)['value']>=m.optimize()['ub']*.946:break
        seen.add(i);tic=time.monotonic()
        rows=list(pool.map(check,[(c,m.homes[i],o,witnesses.get((i,o)),r,float(m.theta[i,o]),limit) for o,r in enumerate(rec[i])]))
        m.refine(i,rows);s=m.optimize()
        blocks.append(dict(i=i,rows=rows,result=s,seconds=time.monotonic()-tic))
        run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
        print(seed,len(blocks),i,round(pr.gap(s),6),round(blocks[-1]['seconds'],2),flush=True)
    m.milp()
    run.write(dest,dict(sha=pf.canonical_hash(c),blocks=blocks))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--workers',type=int,default=6)
    a=p.parse_args()
    with pf.pool(a.workers) as pool:
        for seed in (73,1729,42,911,2026):execute(a.out,seed,pool,600000)
