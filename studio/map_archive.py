"""Build independent-seed map data from immutable main runs. No paid calls."""
from pathlib import Path
import json
from paper6_long import OUT, SEEDS, SIZES, read, frozen, pf
from paper6_extra import state
from mixed_master import score
from verify_frontier import close
from parallel_risk import holdjob
import campaign

DEST = Path(__file__).parent/'map_cases.json'

def policy(m, plans, c, lam):
    m.risk=(.9,lam,0.)
    s=m.optimize()
    i=s['best']
    z=m.homes[i]
    seq=[plans[i,o] for o in range(len(c['winds']))]
    v=[pf.bp.verify(c['pts'], c['bases'], z, c['kinds'], w, a)
       for w,a in zip(c['winds'],seq,strict=True)]
    cost=score(v,m.p,*m.risk)
    close(cost['value'],s['ub'])
    return dict(lam=lam,z=z,lb=s['lb'],ub=s['ub'],gap=max(0.,1-s['lb']/s['ub']) if s['ub'] else 0.,loss=v,plans=seq,
                cvar=cost['cvar'],mean=cost['mean'],
                possible=sum(score(v,m.p,*m.risk)['value']<=s['ub']+1e-7 for i,v in enumerate(m.theta) if i not in m.excluded))

def build():
    old=json.loads((DEST.parent/'advances/frozen.json').read_bytes())
    cases=[]
    for n in SIZES:
        for seed in SEEDS:
            x=read(OUT/f'long_{seed}_{n}.json.gz')
            c=frozen(seed,n)
            assert pf.canonical_hash(c)==x['sha']==pf.canonical_hash(x['instance'])
            assert c['winds']==old['winds'] and c['bases']==old['bases']
            m,plans,_=state(x)
            ps=[policy(m,plans,c,w) for w in (0.,.5)]
            for k in ('lb','ub'):close(ps[1][k],x['result'][k])
            nodes=campaign.points(seed)[0][:n]
            assert [campaign.local(g) for g in nodes]==c['pts']
            cases.append(dict(seed=seed,n=n,nodes=nodes,sha=x['sha'],policies=ps,independent=True))
    held=json.loads((DEST.parent/'advances/field.json').read_bytes())
    results=[]
    with pf.pool(4) as pool:
        for case in cases:
            n,seed=case['n'],case['seed']
            c=frozen(seed,n)
            for z in sorted(set(p['z'] for p in case['policies'])):
                out=list(pool.map(holdjob,[(c,z,w,j) for j,w in enumerate(held['winds'])],chunksize=5))
                results.append(dict(seed=seed,n=n,z=z,loss=[r['ub'] for r in out],plans=[r['plan'] for r in out]))
            print(n,seed,len(results),flush=True)
    campaign.write(DEST,dict(cases=cases,results=results,windHash=pf.canonical_hash(held['winds'])))
if __name__=='__main__':build()
