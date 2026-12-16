"""Audit route feasibility, master values, saved pricing witnesses, and all timing pairs."""
import argparse,collections,csv
from field_data import *
from verify_frontier import ru,close,csvrows
from verify_parallel import quick

def proof(args,w,budget,ok=None):
    pts,bases,z,kinds,wind=args;n=len(pts)
    u=w['dual'];low=w['low']
    assert len(u)==n+3 and len(low)==3 and min(u[n:])>=0
    close(sum(u[n:]),.07)
    for k,j in enumerate(z):
        t,B=pf.mix.matrix(pts,[bases[j]],wind,kinds[k])
        a=t[-1,:n]+t[:n,-1]<=B+1e-9
        if ok is not None:a &=ok[k]
        _,_,v,_,_=bf.price(t,u[:n],a,B,.015+u[n+k],budget,'labels')
        close(v,low[k])

def recheck(job):
    args,ops=job
    for a in ops:
        if a[0]=='price':proof(args,*a[1:])
        else:
            _,w,t,frontier=a
            r=join(args,w['dual'],w['low'],t['target'],t['limit'],frontier)
            assert r['done']
            close(r['lb'],t['lb'])
    return len(ops)

def verify_case(folder,n,seed,pool,cnt):
    c,rec,m=inputs(folder,seed,n);sha=pf.canonical_hash(c)
    phases=['boost']+(['join'] if n<=30 else [])+['move','transfer','shuffle']
    if n>=30:phases+=['focus']+(['exhaust'] if n==30 else ['active','tail'])
    if n==100:phases.extend(['close','last','repair','ray'])
    W={};jobs=[]
    for phase in phases:
        d=read(folder/f'{phase}_{seed}_{n}.json')
        assert d['sha']==sha
        for h in d['blocks']:
            i=h['i'];z=m.homes[i]
            for o,r in enumerate(h['rows']):
                args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
                ops=[];close(r['ub'],pf.bp.verify(*args,r['plan']))
                cnt['recourse']+=1
                prior=float(m.theta[i,o])
                def priced(a,allowed=None):
                    w=a.get('witness')
                    if not w:return -math.inf
                    cnt['witness']+=1
                    ops.append(('price',w,h['budget'],allowed))
                    return sum(w['dual'][:n])+sum(w['low'])-1e-7
                cert=max(prior,priced(r))
                if r.get('witness'):W[i,o]=r['witness']
                if 'children' in r:
                    assert len(r['children'])==2
                    k,idx=r['split'];child=[]
                    for incl,v in enumerate(r['children']):
                        ok=np.ones((3,n),bool)
                        if incl:ok[:,idx]=False
                        ok[k,idx]=incl
                        if v.get('infeasible'):
                            allowed=[]
                            for b,j in enumerate(z):
                                t,B=pf.mix.matrix(c['pts'],[c['bases'][j]],args[-1],c['kinds'][b])
                                allowed.append(ok[b]&(t[-1,:n]+t[:n,-1]<=B+1e-9))
                            assert not np.any(allowed,axis=0).all()
                            continue
                        assert v['lb']<=max(cert,priced(v,ok))+1.e-8
                        child.append(v['lb'])
                    cert=max(cert,min(child));cnt['branches']+=1
                for t in r.get('trials',[]):
                    if not t['done']:
                        assert 'lb' not in t
                        cnt['incomplete']+=1;continue
                    assert max(t['vis'])<=t['limit']
                    cnt['closed']+=1
                    assert (i,o) in W and t['lb']<=t['target']+1.e-8
                    if 'plan' in t:close(t['ub'],pf.bp.verify(*args,t['plan']))
                    close(t['lb'],t.get('ub',t['target'])-1.e-7)
                    ops.append(('join',W[i,o],t,phase=='exhaust'));cert=max(cert,t['lb'])
                if ops and pool:jobs.append((args,ops))
                assert r['lb']<=cert+1e-8,(phase,i,o,r['lb'],cert)
            m.refine(i,h['rows'])
    if jobs:cnt['checked']+=sum(pool.map(recheck,jobs,chunksize=2))
    m.milp()
    return m.optimize()

def check_races(folder,cnt):
    for n in [20,30,50,100]:
        for seed in run.SEEDS:
            c=pf.instance(seed,n)
            for method in ['full','point','plain','milp']+(['warm','mipstart'] if seed==42 else []):
                d=read(folder/f'race_{method}_{seed}_{n}.json')
                assert d['n']==n and d['seed']==seed and d['method']==method
                assert d['seconds']==(20 if method in ('warm','mipstart') else 6) and d['threads']==4
                assert d['sha']==pf.canonical_hash(c) and d['lb']>=0 and d['status']!='INFEASIBLE'
                cnt['race']+=1
                if d['ub'] is None:
                    assert method=='milp'
                    continue
                assert 0<=d['end']<=d['seconds'] and d['ub']>=d['lb']-1e-7
                z=d['z']
                assert tuple(z) in pf.Master(c['kinds'],c['capacity'],[w['p'] for w in c['winds']]).homes
                v=[pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],w,plan) for w,plan in zip(c['winds'],d['plans'],strict=True)]
                mu,t=ru(v,c['winds'],.9);close(d['ub'],mu+.5*t)
                if method=='warm':start=d['initial']
                if method=='mipstart':
                    close(d['initial'],start)
                    assert d['violation']<=1e-7
                for a,b in zip(d.get('trace',[]),d.get('trace',[])[1:]):
                    assert a['end']<=b['end']<=d['seconds'] and a['lb']<=b['lb']+1e-7 and b['ub']<=a['ub']+1.e-7

def audit(folder,deep,workers):
    if not __debug__:raise RuntimeError('assertions required')
    quick();counts=collections.Counter()
    from contextlib import nullcontext
    with (pf.pool(workers) if deep else nullcontext()) as pool:
        for n in (20,30,50,100):
            for seed in run.SEEDS:
                s=verify_case(folder,n,seed,pool,counts)
                print('master',n,seed,round(pr.gap(s),6),flush=True)
    check_races(folder,counts)
    f=read(folder/'frozen.json');d=read(folder/'field.json')
    assert pf.canonical_hash(select(folder))==pf.canonical_hash(f)==d['frozen']
    assert d['winds']==read(pr.FRONT/'cds.json')['winds'] and len(d['winds'])==125
    for case in f['cases']:
        n,seed=case['n'],case['seed'];c=pf.instance(seed,n)
        for s in case['policies']:
            mu,t=ru(s['loss'],f['winds'],.9);close(mu,s['mean']);close(t,s['cvar'])
            a,=[x for x in d['results'] if x['n']==n and x['seed']==seed and x['z']==s['z']]
            for winds,plans,vals in [(f['winds'],a['training'],a['matched']),(d['winds'],a['plans'],a['loss'])]:
                for w,v,y in zip(winds,plans,vals,strict=True):
                    close(pf.bp.verify(c['pts'],c['bases'],s['z'],c['kinds'],w,v),y)
                    counts['matched_replays']+=1
    assert len(csvrows(folder,'pricing_pairs'))==1800
    for row in csvrows(folder,'shift'):
        close(float(row['held'])-float(row['train']),sum(float(row[k]) for k in ['solver_difference','mass_difference','support_residual']))
    print('PASS',dict(counts),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,default=OUT)
    p.add_argument('--deep',action='store_true');p.add_argument('--workers',type=int,default=5);a=p.parse_args()
    audit(a.out,a.deep,a.workers)
