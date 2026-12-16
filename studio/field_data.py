"""Compile only validated deployment records for the offline route map and shift study."""
from intensify import *
from report import table
import statistics,collections

def select(folder,final=True):
    cases=[]
    nodes=read(run.OUT/'training.json')['cases']
    for n in (20,30,50,100):
        for seed in run.SEEDS:
            phases=['transfer','shuffle']
            if final and n!=20:phases.extend(['focus','exhaust' if n==30 else 'active'])
            if final and n>=50:phases.append('tail')
            if final and n==100:phases.extend(['close','last','repair','ray'])
            c,rec,m=load_case(folder,seed,n,phases)
            if final and n!=20:
                assert len(read(folder/f'focus_{seed}_{n}.json')['blocks'])=={30:8,50:7,100:6}[n]
            m.milp()
            g=next(a['nodes'] for a in nodes if a['n']==n and a['seed']==seed)
            assert all(list(run.local(p))==list(v) for p,v in zip(g,c['pts'],strict=True))
            policies=[]
            for lam in (0.,.5):
                m.risk=(.9,lam,0.)
                s=m.optimize();i=s['best'];z=m.homes[i];plans=[r['plan'] for r in rec[i]]
                vals=[pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],w,r) for w,r in zip(c['winds'],plans,strict=True)]
                cost=score(vals,m.p,*m.risk)
                assert abs(cost['value']-s['ub'])<1.e-7
                policies.append(dict(lam=lam,z=z,lb=s['lb'],ub=s['ub'],gap=pr.gap(s),loss=vals,plans=plans,
                    cvar=cost['cvar'],mean=cost['mean'],possible=sum(score(v,m.p,*m.risk)['value']<=s['ub']+1.e-7 for v in m.theta)))
            cases.append(dict(seed=seed,n=n,nodes=g,sha=pf.canonical_hash(c),policies=policies))
    return dict(cases=cases,winds=c['winds'],bases=c['bases'],types=c['types'])

def evaluate(folder):
    frozen=read(folder/'frozen.json')
    weather=read(pr.FRONT/'cds.json')
    winds=weather['winds']
    results=[]
    with pf.pool(4) as pool:
        for case in frozen['cases']:
            seed,n=case['seed'],case['n']
            c=pf.instance(seed,n)
            assert case['sha']==pf.canonical_hash(c)
            seen=set()
            for s in case['policies']:
                z=s['z']
                if tuple(z) in seen:continue
                seen.add(tuple(z))
                # Matched heuristic budget on both weather samples.
                out=list(pool.map(pr.holdjob,[(c,z,w,j) for seq in (c['winds'],winds) for j,w in enumerate(seq)],chunksize=5))
                results.append(dict(seed=seed,n=n,z=z,loss=[r['ub'] for r in out[30:]],plans=[r['plan'] for r in out[30:]],
                                    matched=[r['ub'] for r in out[:30]],training=[r['plan'] for r in out[:30]]))
            print('compiled',seed,n,flush=True)
    run.write(folder/'field.json',dict(frozen=pf.canonical_hash(frozen),winds=winds,storms=weather['storms'],results=results))

def tail(y,p):
    y=np.array(y);p=np.array(p);ok=p>0
    return score(y[ok],p[ok]/sum(p[ok]),.9,0.)['cvar']

def shift(folder):
    frozen=read(folder/'frozen.json');d=read(folder/'field.json')
    assert d['frozen']==pf.canonical_hash(frozen)
    tr=frozen['winds'];te=d['winds'];ids=np.array([w['sid'] for w in te])
    xy=lambda a:np.array([[v['u'],v['v']] for v in a])
    dist=np.linalg.norm(xy(te)[:,None,:]-xy(tr)[None,:,:],axis=2)
    near=dist.argmin(axis=1);mass=np.bincount(near,minlength=30)/len(te)
    p=[w['p'] for w in tr];q=[w['p'] for w in te]
    rows=[];storm=[];detail=[]
    for case in frozen['cases']:
        seed,n=case['seed'],case['n'];s,t=case['policies']
        a,b=[next(v for v in d['results'] if v['n']==n and v['seed']==seed and v['z']==pol['z']) for pol in (s,t)]
        diff=lambda key,weight:tail(b[key],weight)-tail(a[key],weight)
        delta=t['cvar']-s['cvar'];matched=diff('matched',p);proxy=diff('matched',mass);actual=diff('loss',q)
        drops=[]
        for w in d['storms']:
            idx=ids==w['sid'];drop=diff('loss',~idx);drops.append(drop)
            storm.append(dict(seed=seed,n=n,storm=w['name'],sid=w['sid'],only=diff('loss',idx),without=drop))
        rows.append(dict(seed=seed,n=n,changed=s['z']!=t['z'],train=delta,matched=matched,remapped=proxy,held=actual,
                    solver_difference=matched-delta,mass_difference=proxy-matched,support_residual=actual-proxy,
                    min_drop=min(drops),max_drop=max(drops)))
        if s['z']!=t['z']:
            for j,w in enumerate(te):
                detail.append(dict(seed=seed,n=n,utc=w['utc'],sid=w['sid'],nearest=int(near[j])+1,ms=float(dist[j,near[j]]),
                                   neutral=a['loss'][j],averse=b['loss'][j]))
    table(folder,'shift',rows);table(folder,'storms',storm)
    if detail:table(folder,'wind_pairs',detail)
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT);p.add_argument('--draft',action='store_true')
    a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    run.write(a.out/'frozen.json',select(a.out,not a.draft))
    evaluate(a.out);shift(a.out)
