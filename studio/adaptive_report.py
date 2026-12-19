"""Rebuild all cuts and route updates without trusting logged bounds."""
from anytime import *
import csv,sys,math,statistics as st
from concurrent.futures import ProcessPoolExecutor

def check(x):
    seed=x['seed'];c,b,_,digest=checkpoint(seed,x['n'])
    assert digest==x['checksum'] and x['sha']==pf.canonical_hash(c)
    m,plans,dual=prepare(c,b,x['lam'])
    s=m.optimize();before=x['trace'][0]
    assert before['t']==0 and x['elapsed']<=x['seconds']
    total=collections.Counter();covered=set();stats=[];memo={}
    for step,r in zip(x['trace'][1:],x['updates'],strict=True):
        j,=step['jobs'];i,o,z=j['i'],j['o'],tuple(j['z'])
        assert z==m.homes[i] and before['t']<=step['t']<=x['elapsed']
        if j['role']=='LB':
            covered.add((i,o))
            u=r['dual'];key=(i,o,tuple(u),j['width'])
            if key not in memo:
                a=pf.dual.bound(c['pts'],c['bases'],z,c['kinds'],c['winds'][o],1,u)
                if j['width']:
                    if x['mode']=='search6':
                        import memory6
                        low=[memory6.oracle(t,u,.015+u[c['n']+k],j['width'])[0] for k,t in enumerate(memory6.mats(c,z,o))]
                    else:low=ng_walk.certify(c,z,o,u,j['width'])['low']
                    for k,h in enumerate(z):a['coef'][k][h]=max(a['coef'][k][h],low[k])
                memo[key]=a
            a=memo[key]
            assert np.max(abs(np.array(a['coef'])-r['coef']))<1e-8
            for l,home in enumerate(m.homes):
                v=a['constant']+sum(a['coef'][k][h] for k,h in enumerate(home))
                m.theta[l,o]=max(m.theta[l,o],v)
        else:
            for h in range(len(m.p)):
                try:v=verify(c,z,h,r['plan'])
                except AssertionError:
                    if h==o:raise
                    continue
                if v<m.upper[i][h]:m.upper[i][h]=v;plans[i,h]=r['plan']
        total[j['role']]+=1
        s=m.optimize()
        assert max(abs(step[k]-s[k]) for k in ('ub','lb'))<1e-7
        assert before['lb']<=s['lb']+1e-7 and before['ub']>=s['ub']-1e-7
        assert abs(1-s['lb']/s['ub']-step['gap'])<1e-7
        before=step;stats.append((step,total['LB'],total['UB'],len(covered)))
    stamp=m.milp();final=policy(m,plans,c,x['lam'])
    assert abs(stamp['value']-s['lb'])<1e-7 and final['plans']==x['policy']['plans']
    return [dict(seed=seed,mode=x['mode'],repeat=x.get('repeat',0),budget=t,sha=x['sha'],
                 last=row['t'],lb=row['lb'],ub=row['ub'],gap=row['gap'],lb_jobs=l,ub_jobs=h,pairs=d,
                 search=x['elapsed'],setup=x['setup'],wall=x['wall']) for t in sorted({15,60,300,x['seconds']}) if t<=x['seconds']
            for row,l,h,d in [max([(x['trace'][0],0,0,0)]+[v for v in stats if v[0]['t']<=t],key=lambda v:v[0]['t'])]]

def process(path):
    import hashlib,json
    key=hashlib.sha256(path.read_bytes()).hexdigest()
    cache=ROOT.parent/'runs'/('audit4_'+key+'.json')
    if not cache.exists():
        rows=check(read(path));cache.write_text(json.dumps(rows))
        print(path.name,'verified',flush=True)
    return json.loads(cache.read_text())

def report():
    files=sorted(ROOT.glob('run_*.json.gz'))
    with ProcessPoolExecutor(6) as pool:rows=sum(pool.map(process,files),[])
    if len(files)==32:
        assert len(rows)==96 and {(r['seed'],r['mode'],r['repeat'],r['budget']) for r in rows}=={(s,m,h,t) for s in SEEDS for m in V4 for h in [1,2] for t in [15,60,300]}
        with (ROOT/'results.csv').open('w') as f:
            w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    for mode in V4:
        for t in (15,60,300):
            rr=[r for r in rows if (r['mode'],r['budget'])==(mode,t)]
            if rr:print(mode,t,len(rr),*[round(st.mean(r[k] for r in rr),6) for k in ('gap','lb','ub','pairs')])
if __name__=='__main__':
    if 'test' in sys.argv:
        import json
        print(check(json.loads(open('runs/live4.jsonl').readlines()[-1])['result']))
    else:report()
