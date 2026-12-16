"""Validate serialized deployments, proof witnesses, schedules and frozen policies."""
import argparse,hashlib,sys,math,ctypes,subprocess,tempfile,csv,collections
from functools import lru_cache
from pathlib import Path
import numpy as np
import parallel_risk as pr
from parallel_risk import pf,run,read,FRONT,integrate,bf
from mixed_master import Master
from verify_frontier import ru,close
from time_price import price

def manifest(folder):
    paths=[run.OUT/'training.json',run.ROOT/'extension'/'fleet.json',FRONT/'mixed.json',FRONT/'cds.json',FRONT/'final.csv']
    return {k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in
            [(p.name,p) for p in sorted(folder.iterdir()) if p.suffix in ('.json','.csv') and p.name!='summary.json']+
            [('input/'+str(p.relative_to(run.ROOT)),p) for p in paths]}
def quick(folder=pf.OUT):
    s=read(folder/'summary.json')
    if s['checksums']!=manifest(folder):raise ValueError('stale parallel archive')
    return s['counts']

@lru_cache
def witness():
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'w.so'
        subprocess.run(['c++','-O3','-std=c++17','-fPIC','-shared',str(Path(__file__).with_name('bound_check.cpp')),'-o',str(f)],check=True)
        fn=ctypes.CDLL(str(f)).witness
        fn.restype=ctypes.c_double;fn.argtypes=[ctypes.c_int]*2+[ctypes.c_void_p]*3
        return fn

def check_dual(args,u,lower,budget,walk=False):
    pts,bases,z,kinds,w=args
    n=len(pts);du=np.asarray(u,dtype='float64')
    assert du.shape==(n+3,) and min(du[n:])>=0 and abs(du[n:].sum()-.07)<1.e-10
    if walk:
        mats=[pf.mix.matrix(pts,[bases[j] for j in z],w,h) for h in kinds]
        d=np.ascontiguousarray([t for t,B in mats])
        ok=np.ascontiguousarray([t[n+k,:n]+t[:n,n+k]<=B+1.e-9 for k,(t,B) in enumerate(mats)],dtype='uint8')
        return witness()(n,3,d.ctypes.data,ok.ctypes.data,du.ctypes.data)-1.e-7
    for k,j in enumerate(z):
        t,B=pf.mix.matrix(pts,[bases[j]],w,kinds[k])
        ok=t[n,:n]+t[:n,n]<=B+1.e-9
        path,val,lo,done,count=bf.price(t,du[:n],ok,B,.015+du[n+k],budget,'time')
        close(lo,lower[k])
    return sum(du[:n])+sum(lower)-1e-7

def check_case(folder,seed,n,deep,counts,dp):
    x,parts=pr.sources(folder,seed,n);c=x['instance']
    pf.validate(c);winds=c['winds'];p=[w['p'] for w in winds]
    m=Master(c['kinds'],c['capacity'],p)
    assert [list(h) for h in m.homes]==x['homes'] and len(m.homes)==len(x['trace'])==24
    if n==10:
        loss=next(v['loss'] for v in dp['training'] if v['seed']==seed)
        opt=np.array([loss[dp['patterns'].index(z+[1])] for z in x['homes']])
    def replay(i,o,r):
        args=c['pts'],c['bases'],x['homes'][i],c['kinds'],winds[o]
        close(pf.bp.verify(*args,r['plan']),r['ub'])
        assert r['lb']<=r['ub']+1e-7
        a=r['affine']
        if deep:
            y=pf.dual.bound(*args,1,warm=a['dual'])
            assert np.max(np.abs(np.array(y['coef'])-a['coef']))<1e-8
            close(a['constant'],y['constant']);close(a['lower'],y['lower'])
        counts['affine']+=1
    records={}
    for h,b in zip(x['trace'],x['batches'],strict=True):
        s=m.optimize();i=h['chosen']
        for k,v in s.items():assert v==h[k] or (v is not None and abs(v-h[k])<1.e-8)
        close(h['stamp']['value'],s['lb']);close(h['stamp']['bound'],s['lb'])
        assert i not in m.visited and len(b)==len(winds)==30
        close(pf.score(m.theta[i],p,*m.risk)['value'],s['unseen_bound'])
        for o,r in enumerate(b):
            assert r['i']==i and r['o']==o and r['base_ub']+1e-8>=r['first']>=r['ub']-1e-8
            close(r['lb'],max(r['base_lb'],r['affine']['lower']))
            replay(i,o,r)
            counts['training']+=1
            if n==10:
                assert abs(r['ub']-opt[i,o])<=2.e-7 and r['lb']<=opt[i,o]+1.e-7
                counts['dp']+=1
        records[i]=b
        m.apply(i,b)
        if n==10:assert np.max(m.theta-opt)<=1e-7
    close(x['final']['value'],m.optimize()['lb'])
    for k in ('lb','ub'):close(m.optimize()[k],x['result'][k])
    if n==10:assert x['status']=='OPTIMAL_TOL'
    for phase,part in zip('ptbd',parts):
        seen=set()
        for h in part['extra']:
            i=h['i'];z=x['homes'][i]
            assert i not in seen;seen.add(i)
            if phase=='p':
                for field in ('lb','ub'):close(h['before'][field],m.optimize()[field])
            for o,r in enumerate(h['rows']):
                old=records[i][o];args=c['pts'],c['bases'],z,c['kinds'],winds[o]
                assert r['ub']<=old['ub']+1e-7 and r['lb']+1.e-8>=old['lb']
                if phase=='p':
                    replay(i,o,r);counts['refined']+=1
                    lb=max(old['lb'],r['affine']['lower'])
                    if n==20:lb=max(lb,sum(r['affine']['dual'][:n])+sum(a['lo'] for a in r['prices'])-1.e-8)
                    close(lb,r['lb'])
                elif phase=='t':
                    if deep:
                        y=price((c,z,i,old,part['limit']))
                        close(y['lb'],r['lb'])
                        for a,b in zip(y['prices'],r['prices'],strict=True):
                            assert a['closed']==b['closed'];close(a['best'],b['best']);close(a['lo'],b['lo'])
                            if n==20:assert a['closed'] and a['best']-a['lo']<2.e-8
                    counts['time_prices']+=3
                    counts['time_closed']+=sum(p['closed'] for p in r['prices'])
                else:
                    counts['bundle_prices']+=r['prices'];counts['bundle_closed']+=r['closed']
                    if 'walk' in r:
                        if deep:close(r['lb'],check_dual(args,r['walk'],None,None,True))
                    elif r['witness']:
                        u=r['witness']
                        if deep:close(r['lb'],check_dual(args,u['dual'],u['lower'],part['budget']))
                    else:close(r['lb'],old['lb'])
                records[i][o]=dict(old,**r)
            m.refine(i,h['rows'])
        for k in ('lb','ub'):close(m.optimize()[k],part['result'][k])
    m.milp()
    counts['cases']+=1

def validate(folder,deep=False):
    if not __debug__:raise RuntimeError('disable -O')
    counts=collections.Counter()
    dp=read(FRONT/'mixed.json')
    for n in run.SIZES:
        for seed in run.SEEDS:check_case(folder,seed,n,deep,counts,dp)
        print('checked',n,flush=True)
    fit=read(folder/'fit.json')
    assert pf.canonical_hash(fit)==pf.canonical_hash(pr.train(folder))
    winds=read(FRONT/'cds.json')['winds'];held=read(folder/'replay.json')
    assert len(set(w['sid'] for w in winds))==5 and len(winds)==125
    keys=set()
    for s in held['outcomes']:
        seed,n,z=s['seed'],s['n'],s['home']
        key=seed,n,tuple(z);assert key not in keys;keys.add(key)
        c=pf.instance(seed,n)
        assert not {w['sid'] for w in winds}&{w['source']['storm_id'] for w in c['winds']}
        if n==10:
            assert s['loss']==next(v['loss'] for v in dp['test'] if v['seed']==seed)[dp['patterns'].index(z+[1])]
            counts['test_dp']+=len(winds)
        else:
            for w,r,loss in zip(winds,s['plans'],s['loss'],strict=True):
                close(loss,pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],w,r))
                counts['test_routes']+=1
        counts['held_layouts']+=1
        a,b=ru(s['loss'],winds,.9);ref=pf.score(s['loss'],[w['p'] for w in winds],.9,.5)
        close(ref['mean'],a);close(ref['cvar'],b)
    data=pr.rows(folder)
    assert len(data)==300 and {(r['seed'],r['n'],tuple(r['home'])) for r in data}==keys
    with (folder/'policies.csv').open(encoding='utf-8-sig') as fh:
        for a,b in zip(pr.flat(data),csv.DictReader(fh),strict=True):assert {k:str(v) for k,v in a.items()}==b
    counts['policies']=len(data)
    return dict(counts)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--deep',action='store_true')
    p.add_argument('--out',type=Path,default=pf.OUT);a=p.parse_args()
    counts=validate(a.out,a.deep);assert counts==quick(a.out)
    print('PASS',counts)
