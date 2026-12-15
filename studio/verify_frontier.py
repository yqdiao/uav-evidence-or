"""Re-evaluate recorded policies and routes without using the solver's tail sort."""
import argparse,csv,ctypes,subprocess,tempfile,hashlib,math
from pathlib import Path
from functools import lru_cache
import numpy as np
import price_trials as pt,price_large as pl,exact_price as bp,frontier_cds as cds
import risk_path as risk, tighten_mixed as tm, mixed_study as mix
from risk_path import read,OUT,run,ext
def csvrows(folder,name):
    with (folder/(name+'.csv')).open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def manifest(folder):
    inputs=[run.OUT/'training.json']+[ext.OUT/(k+'.json') for k in ('rolling_train','rolling_hold','fleet','fleet_exact','cds_check','data/freeze','data/openmeteo')]
    return {k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in
            [(p.name,p) for p in sorted(folder.iterdir()) if p.is_file() and p.name!='summary.json' and p.suffix in ('.json','.csv','.nc','.zip')]+
            [('input/'+str(p.relative_to(run.ROOT)),p) for p in inputs]}
def quick(folder=OUT):
    if not __debug__:raise RuntimeError('Do not use -O')
    s=read(folder/'summary.json')
    assert s['checksums']==manifest(folder)
    return s['counts']
def ru(x,w,a):
    y=np.asarray(x);p=risk.prob(w)
    assert len(p)==len(y) and abs(p.sum()-1)<1e-8 and p.min()>=0 and np.isfinite(y).all()
    order=np.argsort(y)
    v=y[order[np.searchsorted(np.cumsum(p[order]),a)]]
    return float(y@p),float(v+np.maximum(y-v,0)@p/(1-a))
def close(a,b):assert abs(float(a)-float(b))<1.e-8,(a,b)
def check_sweep(folder):
    tr=read(ext.OUT/'rolling_train.json');te=read(ext.OUT/'rolling_hold.json')
    fit=read(folder/'fit.json');held=read(folder/'outcomes.json')
    assert held['source']==ext.nw.sha(folder/'fit.json')
    lookup={(c['year'],c['seed']):{tuple(p['z']):p['loss'] for p in c['patterns']} for c in tr['cases']}
    test={(src,c['year'],c['seed']):{tuple(p['z']):p['loss'] for p in c['plans']} for src in ('archive','cds') for c in held[src]}
    wind=read(folder/'cds.json')['winds']
    @lru_cache(None)
    def train(y,s,z,a):
        return ru(lookup[y,s][z],tr['folds'][str(y)]['train'],a)
    @lru_cache(None)
    def check(src,y,s,z,a):
        return ru(test[src,y,s][z],te['folds'][str(y)]['test'] if src=='archive' else wind,a)
    rows=csvrows(folder,'sweep')
    assert len(rows)==6000 and len(fit['records'])==5000
    for r,p in zip(rows,fit['records']+[x for x in fit['records'] if x['year']==2026],strict=True):
        y,s,a,l=p['year'],p['seed'],p['alpha'],p['lam']
        z,z0=tuple(p['z']),tuple(p['neutral'])
        assert (int(r['year']),int(r['seed']),float(r['alpha']),float(r['lam']))==(y,s,a,l)
        assert r['z']=='+'.join('B'+str(i+1) for i in z)
        opts={h:train(y,s,h,a) for h in lookup[y,s] if len(h)==p['m'] and max(h)<p['j']}
        e0,t0=opts[z0];e,t=opts[z]
        close(e0,min(v[0] for v in opts.values()))
        close(e+l*t,min(x+l*b for x,b in opts.values()))
        close(r['train_mean'],e);close(r['train_tail'],t)
        roots=[max(0.,(x-e0)/(t0-b)) for x,b in opts.values() if b<t0-1e-10]
        if roots:close(min(roots),r['threshold'])
        else:assert not r['threshold']
        mu,cv=check(r['source'],y,s,z,a);em,ct=check(r['source'],y,s,z0,a)
        for key,x in [('test_mean',mu),('test_tail',cv),('test_dt',cv-ct),('test_de',mu-em)]:close(r[key],x)
        close(cv-ct,t-t0+float(r['within'])+float(r['weight']))
    return len(rows)
def validate(folder,deep=False):
    if not __debug__:raise RuntimeError('Do not use -O')
    if deep:
        import event_grid
        assert cds.check(folder)==read(folder/'cds.json')
        assert event_grid.build(folder)==read(folder/'grid.json')
    p=read(folder/'price.json');m=read(folder/'mixed.json')
    train=read(run.OUT/'training.json')
    nodes={(c['seed'],c['n']):[run.local(g) for g in c['nodes']] for c in train['cases']}
    bases=read(ext.OUT/'fleet.json')['bases'];w=train['winds']
    assert m['bases']==bases[:4] and len(m['patterns'])==34
    assert len(p)==1224
    for x,ref in zip(p,pt.generate(folder),strict=True):
        assert all(x[k]==v for k,v in ref.items()) and x['status']=='OPTIMAL_TOL'
        close(bp.verify(nodes[x['seed'],10],bases,x['z'],x['types'],w[x['j']],x['plan']),x['ub'])
        assert x['lb']<=ref['reference']+1e-8 and x['ub']-x['lb']<=2e-7 and abs(x['ub']-x['reference'])<2e-7
    caps=csvrows(folder,'capacity')
    assert len(caps)==800
    wind=read(folder/'cds.json')['winds']
    for a in caps:
        kind,cap,s,alpha,lam=[f(a[k]) for f,k in zip((int,int,int,float,float),('kind','cap','seed','alpha','lam'))]
        chosen=[int(j[1:])-1 for j in a['home'].split('+')]+[kind]
        zs=mix.patterns(kind,mix.CAPS[cap]);assert tuple(chosen) in zs and len(zs)==int(a['count'])
        h=m['patterns'].index(chosen)
        data=[next(r['loss'] for r in m[key] if r['seed']==s) for key in ('training','test')]
        mu,cv=ru(data[0][h],w,alpha);ex,tc=ru(data[1][h],wind,alpha)
        for k,b in [('mean',mu),('cvar',cv),('test_mean',ex),('test_tail',tc)]:close(a[k],b)
        close(a['obj'],min(x+lam*y for x,y in (ru(data[0][m['patterns'].index(list(z))],w,alpha) for z in zs)))
    big=read(folder/'large.json');extra=read(folder/'multipliers.json')
    assert big['options']==pl.OPTIONS and len(big['records'])==5100 and big['seed']==42 and extra['rounds']==tm.ROUNDS
    if deep:
        pl.init(folder)
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'w.so'
            subprocess.run(['c++','-O3','-std=c++17','-fPIC','-shared',str(Path(__file__).with_name('bound_check.cpp')),'-o',str(f)],check=True)
            witness=ctypes.CDLL(str(f)).witness
            witness.restype=ctypes.c_double;witness.argtypes=[ctypes.c_int]*2+[ctypes.c_void_p]*3
    for idx,(r,u) in enumerate(zip(big['records'],extra['values'],strict=True)):
        n,i,j=r['n'],r['ix'],r['j'];z=m['patterns'][i]
        assert (n,i,j)==(run.SIZES[idx//1020],idx//30%34,idx%30)
        assert r['root']<=r['lb']+1e-8 and r['lb']<=u['lb']<=r['ub']+1e-8 and r['ub']<=r['initial']+1e-8
        close(bp.verify(nodes[42,n],bases,z[:3],[0,0,z[3]],w[j],r['plan']),r['ub'])
        close(u['lb'],max(r['lb'],u['raw']-1e-7))
        du=np.array(u['dual'],dtype=np.float64)
        assert du.shape==(n+3,) and min(du[n:])>=0 and abs(du[n:].sum()-.07)<1.e-10
        if deep:
            d,ok=tm.arrays(r)
            close(witness(n,3,d.ctypes.data,ok.ctypes.data,du.ctypes.data),u['raw'])
        if n==10:
            ref=next(a['loss'][i][j] for a in m['training'] if a['seed']==42)
            assert u['lb']<=ref+1e-7 and ref<=r['ub']+1e-7
    sol=read(folder/'incumbents.json')
    for a,b,u in zip(sol,big['records'],extra['values'],strict=True):
        assert all(a[k]==b[k] for k in ('n','ix','j'))
        z=m['patterns'][a['ix']]
        assert u['lb']<=a['ub']+1.e-7 and a['ub']<=b['ub']+1.e-8
        close(bp.verify(nodes[42,a['n']],bases,z[:3],[0,0,z[3]],w[a['j']],a['plan']),a['ub'])
        if a['n']==10:
            assert next(c['loss'][a['ix']][a['j']] for c in m['training'] if c['seed']==42)<=a['ub']+1e-7
    import branch_fleet as bf
    post=read(folder/'reprice.json')
    assert len(post)==2040
    for i,r in enumerate(post):
        a=sol[i];u=extra['values'][i];n=a['n'];z=m['patterns'][a['ix']];du=u['dual']
        assert all(r[k]==a[k] for k in ('n','ix','j')) and len(r['prices'])==3
        for k,v in enumerate(r['prices']):
            mat,B=mix.matrix(nodes[42,n],[bases[z[k]]],w[a['j']],z[3] if k==2 else 0)
            t,c=bf.measure(mat,B,v['path'])
            close(v['ub'],c+t*du[n+k]-sum(du[abs(x)-1] for x in v['path']))
            assert len(set(map(abs,v['path'])))==len(v['path']) and v['closed']
            close(v['ub'],v['lb'])
        close(r['lb'],max(u['lb'],sum(du[:n])+sum(p['lb'] for p in r['prices'])-1e-8))
        assert r['lb']<=a['ub']+1e-7
    # Compute each aggregate with the RU representation instead of tail sorting.
    for row in csvrows(folder,'refined')+[dict(a,repriced=True) for a in csvrows(folder,'reprice')]:
        n,k,cap,l=int(row['n']),int(row['kind']),int(row['cap']),float(row['lam'])
        ids=[m['patterns'].index(list(z)) for z in mix.patterns(k,mix.CAPS[cap])]
        bounds=post if row.get('repriced') else extra['values']
        for src,field in [(sol,'ub'),(bounds,'lb'),(big['records'],'first_ub')]:
            vals=[]
            for i in ids:
                offset=run.SIZES.index(n)*1020+i*30
                e,t=ru([x['lb' if field=='lb' else 'ub'] for x in src[offset:offset+30]],w,.9)
                vals.append(e+l*t)
            close(row[field],min(vals))
        close(row['gap'],1-float(row['lb'])/float(row['ub']))
    total=0
    for c,lb in zip(read(ext.OUT/'fleet.json')['cases'],read(folder/'scale.json'),strict=True):
        for pat,v in zip(c['patterns'],lb,strict=True):
            if len(pat['z'])<3:continue
            assert len(v)==30 and all(a<=b<=h+1.e-7 for a,b,h in zip(pat['lb'],v,pat['loss'],strict=True))
            total+=len(v)
    assert total==94500
    return dict(exact=len(p),reprice=len(post)*3,refined=len(sol),large=len(big['records']),multipliers=len(extra['values']),scale=total,
        sweep=check_sweep(folder),capacity=len(caps),hours=len(wind),mixed=sum(len(seq) for k in ('training','test') for c in m[k] for seq in c['loss']))
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=OUT);parser.add_argument('--deep',action='store_true')
    a=parser.parse_args()
    print(quick(a.out))
    assert validate(a.out,a.deep)==quick(a.out)
