"""Incremental lower-bound study at a fixed feasible upper bound."""
import argparse,time,json
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import campaign as run,pricing,strong,engine
from report import table
OUT=Path(__file__).resolve().parent/'extension'

def one(job):
    a,wind,old=job
    pts=[run.local(g) for g in a['nodes']]
    patterns=[[],[],[],[]]
    duration=[0.,0.,0.,0.]
    for p,b in zip(a['patterns'],old['bounds']):
        cols=[[],[],[],[]]
        for j,w in enumerate(wind):
            t=pricing.physics(pts,p['z'],w)
            base=p['lb'][j]
            tic=time.perf_counter()
            tree=max(base,strong.certified(t,2,75))
            t1=time.perf_counter()
            first=max(tree,strong.walk(t,2,p['seed_loss'][j],120))
            t2=time.perf_counter()
            last=max(first,strong.walk(t,2,p['seed_loss'][j],360))
            t3=time.perf_counter()
            duration[1]+=t1-tic;duration[2]+=t2-t1;duration[3]+=t3-t2
            assert abs(first-b[j])<=1.e-6
            assert last<=p['loss'][j]+1.e-7
            for k,v in enumerate((base,tree,first,last)):cols[k].append(v)
        for rows,c in zip(patterns,cols):rows.append(dict(p,lb=c))
    result=[]
    for k,stage in enumerate(['original','forest','walk120','walk120+360']):
        for lam in run.LAMBDAS:
            q=run.choose(patterns[k],wind,lam)
            result.append(dict(n=a['n'],seed=a['seed'],lam=lam,stage=stage,increment_s=duration[k],lb=q['lb'],ub=q['ub'],gap=q['relative_gap']))
    return dict(n=a['n'],seed=a['seed'],rows=result,values=[[r['lb'] for r in g] for g in patterns[1:]])
def execute(folder):
    path=run.OUT/'training.json'
    train=json.loads(path.read_bytes())
    archive=json.loads((folder/'tight.json').read_bytes())
    assert archive['train_sha256']==engine.digest(path.read_bytes())
    result=dict(train_sha256=archive['train_sha256'],cases=[])
    with ProcessPoolExecutor(max_workers=2) as pool:
        for r in pool.map(one,[(a,train['winds'],b) for a,b in zip(train['cases'],archive['cases'])]):
            print(r['seed'],r['n'],[round(q['gap'],5) for q in r['rows'] if q['lam']],flush=True)
            result['cases'].append(r)
    run.write(folder/'bound_study.json',result)
    table(folder,'iterations',[r for a in result['cases'] for r in a['rows']])
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=OUT)
    execute(p.parse_args().out)

def audit(folder,train,tight,deep=False):
    obj=json.loads((folder/'bound_study.json').read_bytes())
    assert obj['train_sha256']==tight['train_sha256'] and len(obj['cases'])==25
    summary=[]
    ref=json.loads((run.OUT/'exact_ten.json').read_bytes())
    for a,b,c in zip(train['cases'],tight['cases'],obj['cases']):
        assert (a['seed'],a['n'])==(c['seed'],c['n']) and len(c['rows'])==8
        original=[p['lb'] for p in a['patterns']]
        assert len(c['values'])==3
        blocks=[original,*c['values']]
        for k,name in enumerate(('original','forest','walk120','walk120+360')):
            vv=blocks[k]
            assert len(vv)==3
            for i,row in enumerate(vv):
                assert len(row)==30
                for j,x in enumerate(row):
                    assert 0<=x<=a['patterns'][i]['loss'][j]+1e-7
                    if a['n']==10:
                        exact=next(e for e in ref['cases'] if e['seed']==a['seed'])
                        assert x<=exact['patterns'][i]['loss'][j]+1.e-7
                    if k:assert x>=blocks[k-1][i][j]-1e-8
                    if k==2:assert abs(x-b['bounds'][i][j])<1e-6
            pats=[dict(p,lb=row) for p,row in zip(a['patterns'],vv)]
            for d,lam in enumerate(run.LAMBDAS):
                r=c['rows'][2*k+d]
                assert r['stage']==name and r['n']==a['n'] and r['seed']==a['seed'] and r['lam']==lam
                policy=run.choose(pats,train['winds'],lam)
                assert abs(r['gap']-policy['relative_gap'])<1e-8 and r['ub']==policy['ub'] and abs(r['lb']-policy['lb'])<1e-8
        if deep:
            rebuild=one((a,train['winds'],b))
            import numpy as np
            assert np.allclose(c['values'],rebuild['values'],rtol=0,atol=1.e-7)
    from statistics import mean,median
    for n in run.SIZES:
        data=[a['rows'][1::2] for a in obj['cases'] if a['n']==n]
        gap=[mean(a[k]['gap'] for a in data) for k in range(4)]
        extra=median(a[3]['increment_s'] for a in data)
        summary.append(dict(n=n,gaps=gap,increment_s=extra,pp=100*(gap[2]-gap[3])))
    return summary
