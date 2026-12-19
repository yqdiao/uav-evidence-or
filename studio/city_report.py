"""Replay affine cuts and all retained feasible plans before comparing risk."""
from city_run import *
import statistics as st
def verify(c,z,ws,block):
    for w,plan,val in zip(ws,block['plans'],block['loss'],strict=True):
        if val is None:
            assert plan is None
            continue
        assert abs(pf.bp.verify(c['pts'],BASES,z,TYPES,w,plan)-val)<1.e-7

def analyze(path):
    rec=read(path);c=rec['c'];seed=c['seed'];kind=c['design'];n=c['n']
    assert rec['sha']==pf.canonical_hash(case(seed,kind,n))==pf.canonical_hash(c)
    homes,l0,prior,data,p,start=initialize(c)
    assert len(homes)==rec['feasible'] and len(rec['runs'])==4
    base=dict(seed=seed,design=kind,n=n,feasible=len(homes),sha=rec['sha'])
    runs=[];pool={};memo={};summary=[];low=l0.copy()
    for x in rec['runs']:
        assert x['elapsed']<=BUDGET and x['trace'][-1][0]<=x['elapsed']
        lower=l0.copy()
        for i,o,u in x['cuts']:
            key=o,tuple(u)
            if key not in memo:
                a=pf.dual.bound(c['pts'],BASES,homes[i],TYPES,c['winds'][o],1,u)
                memo[key]=np.asarray(a['coef'])[np.arange(4),homes].sum(axis=1)+a['constant']
            lower[:,o]=np.maximum(lower[:,o],memo[key])
        low=np.maximum(low,lower)
        ub=1.e50
        for idx,y in x['pool'].items():
            i=int(idx);verify(c,homes[i],c['winds'],y)
            val=score(y['loss'],p,.9,.5)['value'];ub=min(ub,val)
            if i not in pool:pool[i]=y
            else:
                for h,v in enumerate(y['loss']):
                    if v<pool[i]['loss'][h]:pool[i]['loss'][h]=v;pool[i]['plans'][h]=y['plans'][h]
        assert abs(ub-x['ub'])<1e-7 and abs(risk(lower,p).min()-x['lb'])<1e-7
        assert all(a[1]<=b[1]+1e-8 and a[2]>=b[2]-1e-8 for a,b in zip(x['trace'],x['trace'][1:]))
        runs.append(dict(**base,mode=x['mode'],rep=x['rep'],setup=rec['common'],elapsed=x['elapsed'],cpu=x['cpu'],lb=x['lb'],ub=ub,gap=1-x['lb']/ub,cuts=len(x['cuts']),deployments=len(x['pool'])))
    assert all(np.all(low[i]<=np.asarray(y['loss'])+1.e-7) for i,y in pool.items())
    ps=[];tested={}
    ws=json.loads((ROOT.parent/'advances/field.json').read_bytes())['winds']
    assert not {w['sid'] for w in ws}&{w['source']['storm_id'] for w in c['winds']}
    for lam in (0.,.5):
        val,i=min((score(y['loss'],p,.9,lam)['value'],i) for i,y in pool.items())
        z=homes[i];l=risk(low,p,lam);lb=float(l.min())
        sc=score(pool[i]['loss'],p,.9,lam)
        if i not in tested:
            out=[route(c,z,w,arrays(c,w)[:2],10) for w in ws]
            block=dict(z=z.tolist(),loss=[a[0] if a else None for a in out],plans=[a[1] if a else None for a in out])
            verify(c,z,ws,block)
            for h,a in enumerate(out):
                if a is None:
                    _,lim,go,back=arrays(c,ws[h])
                    assert not np.any(go[TYPES,z]+back[TYPES,z]<=lim[TYPES,None]+1e-9,axis=0).all()
            tested[i]=block
        h=tested[i];miss=h['loss'].count(None)
        test=score(h['loss'],[w['p'] for w in ws],.9,lam) if not miss else {}
        ps.append(dict(z=z.tolist(),lam=lam,lb=lb,ub=val,gap=1-lb/val,possible=int((l<=val+1e-8).sum()),**sc,**pool[i],test=test,miss=miss))
        summary.append(dict(**base,lam=lam,homes='-'.join(str(j+1) for j in z),mean=sc['mean'],cvar=sc['cvar'],lb=lb,ub=val,gap=1-lb/val,miss=miss,test_mean=test.get('mean'),test_cvar=test.get('cvar')))
    assert ps[0]['mean']<=ps[1]['mean']+1e-8 and ps[1]['cvar']<=ps[0]['cvar']+1e-8
    return runs,summary,dict(**base,city=True,nodes=nodes(seed,kind)[:n],policies=ps,held=list(tested.values()),
        gaps=[st.mean(x['gap'] for x in runs if x['mode']==mode) for mode in ('fixed','joint')])
def write(name,rows):
    with (ROOT/name).open('w') as f:
        w=csv.DictWriter(f,list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
if __name__=='__main__':
    paths=[ROOT/f'{k}_{s}_{n}.json.gz' for k in ('random','cluster') for s in SEEDS for n in SIZES]
    if 'test' in sys.argv:paths=[next(ROOT.glob('*.json.gz'))]
    with ProcessPoolExecutor(min(len(paths),8),initializer=warm) as ex:out=list(ex.map(analyze,paths))
    runs,rows,cs=zip(*out);runs=sum(runs,[]);rows=sum(rows,[])
    if len(paths)<40:print(rows);sys.exit()
    write('runs.csv',runs);write('risk.csv',rows)
    cp.write(ROOT/'map.json',dict(bases=BASES,sites=SITES,zones=ZONES,types=TYPES,capacity=CAP,cases=cs))
    print('max elapsed',max(x['elapsed'] for x in runs))
    for k in ('random','cluster','all'):
        rr=[v for v in runs if k=='all' or v['design']==k]
        for n in SIZES+[0]:
            batch=[v for v in rr if not n or v['n']==n]
            print(k,n,*[round(100*st.mean(v['gap'] for v in batch if v['mode']==m),3) for m in ['fixed','joint']])
    pairs=list(zip(rows[::2],rows[1::2]))
    print('changes',sum(a['homes']!=b['homes'] for a,b in pairs),'miss',sum(v['miss'] for v in rows))
    for k in ['mean','cvar','test_mean','test_cvar']:
        good=[(a[k],b[k]) for a,b in pairs if a[k]!=None and b[k]!=None]
        if good:print(k,len(good),[st.mean(col) for col in zip(*good)],sum(a>b+1e-8 for a,b in good),sum(a<b-1e-8 for a,b in good))
