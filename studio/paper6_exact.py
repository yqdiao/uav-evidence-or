"""Frozen protocol for the capacity model. Offline subset-DP control and stress study."""
import csv, json, math, subprocess, tempfile, sys
from pathlib import Path
import numpy as np
import mixed_study as mix, campaign as run
from paper6_timing import SEEDS,case,OUT
from mixed_master import layouts,score
from test_frontier import brute
HERE=Path(__file__).resolve().parent
Z=layouts([0,0,1],[1,2,1,2])
assert len(Z)==24
def save(folder,name,rows):
    with (folder/name).open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(rows[0]));wr.writeheader();wr.writerows(rows)
def compile_dp(tmp,single):
    # Reuse the exact AAB combination and Pareto code; a single sortie may start only at mask 0.
    s=(HERE/'duty_dp.cpp').read_text()
    if single:
        assert s.count('for(const auto& p:complete[mask])')==1
        s=s.replace('for(const auto& p:complete[mask])','if(mask==0) for(const auto& p:complete[mask])')
    d=Path(tmp)
    (d/'duty_dp.cpp').write_text(s)
    for name in ['fleet_oracle.cpp','mixed_dp.cpp']:(d/name).write_bytes((HERE/name).read_bytes())
    exe=d/('once' if single else 'multi')
    subprocess.run(['c++','-O3','-std=c++17',str(d/'mixed_dp.cpp'),'-o',str(exe)],check=True)
    return exe
def compute(exe,pts,bases,winds,frac=1.,verify=True):
    n=len(pts);data=[];match=[]
    for w in winds:
        data.append(f'{n} {len(bases)} {len(Z)}')
        ok=[]
        for h in (0,1):
            t,B=mix.matrix(pts,bases,w,h)
            data.append(' '.join(map(str,[B*frac,*t.ravel()])))
            ok.append(t[n:,:n]+t[:n,n:].T<=B*frac+1e-9)
        match.append([np.logical_or.reduce([ok[h][j] for j,h in zip(z,(0,0,1))]).all() for z in Z])
        data.extend(' '.join(map(str,(*z,1))) for z in Z)
    raw=subprocess.run([exe],input='\n'.join(data)+'\n',capture_output=True,text=True,check=True)
    x=np.loadtxt(raw.stdout.splitlines(),ndmin=2)
    assert x.shape==(len(winds),len(Z))
    if verify:assert np.array_equal(np.array(match),x<1e25)
    return x.T
def metric(v,w,lam):
    return score(v,[a['p'] for a in w],.90,lam)
def choose(x,w,p,lam):
    return min((metric(v,w,lam)['value'],i) for i,v in enumerate(x)
               if (not p or len(set(Z[i]))==p) and max(v)<1e25)
def execute(folder):
    folder.mkdir(exist_ok=True,parents=True)
    rows=[];errors=[];stress=[];d={}
    with tempfile.TemporaryDirectory() as tmp:
        multi=compile_dp(tmp,False);once=compile_dp(tmp,True)
        for seed in SEEDS:
            c=case(8,seed);w=c['winds'];pts=c['pts'];b=c['bases']
            more=case(9,seed)['pts']
            x=compute(multi,pts,b,w)
            if seed==SEEDS[0]:
                tiny=compute(multi,pts[:3],b,w[:2])
                for j,z in enumerate(Z):
                    for o,u in enumerate(w[:2]):assert abs(tiny[j,o]-brute(pts[:3],b,z,[0,0,1],u))<1e-8
            for frac in (1.,.60,.40,.25):
                a=x if frac==1. else compute(multi,pts,b,w,frac)
                single=compute(once,pts,b,w,frac,False)
                assert np.all(a<=single+1e-7)
                good=(a.max(axis=1)<1e25);limited=(single.max(axis=1)<1e25)
                best=choose(a,w,None,.5)[0] if good.any() else ''
                alt=choose(single,w,None,.5)[0] if limited.any() else ''
                stress.append(dict(seed=seed,battery_factor=frac,feasible=int(sum(good)),one_sortie=int(sum(limited)),
                           feasible_pairs=int((a<1e25).sum()),multi_only_pairs=int(((a<1e25)&(single>=1e25)).sum()),
                           best=best,single_best=alt))
                d[f's{seed}_{frac}']=a;d[f'once{seed}_{frac}']=single
            # Freeze both policies before accessing any holdout wind.
            for p in (2,3,None):
                for lam in (0.,.5):
                    val,i=choose(x,w,p,lam);m=metric(x[i],w,lam)
                    rows.append(dict(seed=seed,p=p or 0,lam=lam,layout=i,home=' '.join(str(j+1) for j in Z[i]),mean=m['mean'],tail=m['cvar'],value=val))
            ref,j=choose(x,w,None,.5)
            moved=[list(t) for t in pts];moved[0][0]+=1000
            for name,y in [('omit',pts[1:]),('extra',more),('duplicate',pts+[pts[0]]),('offset',moved),('wind',pts)]:
                wc=[dict(q,u=-q['u'],v=-q['v']) for q in w] if name=='wind' else w
                wrong=compute(multi,y,b,wc)
                d[f'{name}{seed}']=wrong
                value,i=choose(wrong,wc,None,.5)
                r=metric(x[i],w,.5)
                assert r['value']>=ref-1e-8
                errors.append(dict(seed=seed,error=name,nominal=value,chosen=i,ref_layout=j,changed=int(i!=j),evaluated=r['value'],
                    reference=ref,regret=max(0.,r['value']-ref),relative=(r['value']-ref)/ref,tail=r['cvar'],mean=r['mean']))
            print('freeze',seed,flush=True)
        save(folder,'errors.csv',errors);save(folder,'stress.csv',stress);save(folder,'freeze.csv',rows)
        hold=json.loads((HERE/'frontier/cds.json').read_text())['winds']
        assert len(hold)==125
        for seed in SEEDS:
            c=case(8,seed);he=compute(multi,c['pts'],c['bases'],hold)
            d[f'held{seed}']=he
            for r in rows:
                if r['seed']==seed:
                    test=metric(he[r['layout']],hold,r['lam'])
                    r.update(held_mean=test['mean'],held_tail=test['cvar'])
            print('test',seed,flush=True)
        save(folder,'fixed.csv',rows)
        np.savez_compressed(folder/'dp.npz',**d)
        (folder/'layouts.json').write_text(json.dumps(Z))
if __name__=='__main__':execute(Path(sys.argv[1]) if len(sys.argv)>1 else OUT)
