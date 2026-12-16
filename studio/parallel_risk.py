"""Freeze policies without accessing withheld wind or recourse, then replay."""
import argparse,hashlib
from pathlib import Path
import numpy as np
from polish_master import integrate,read,pf,run,bf
from mixed_master import score
from risk_path import OUT as FRONT
from report import table
GRID=[(0.,0.)]+[(.5,r) for r in (0.,.01,.025,.05,.1)]
def sources(folder,seed,n):
    key=f'1_{seed}_{n}.json'
    x=read(folder/('f'+key))
    addons=[] if n==10 else [read(folder/(k+key)) for k in 'ptbd']
    c=x['instance']
    if not (x['sha']==pf.canonical_hash(pf.instance(seed,n))==pf.canonical_hash(c)
            and all(h['sha']==x['sha'] for h in addons)):raise ValueError('instance changed')
    return x,addons

def gap(s):return max(0.,1-s['lb']/s['ub'])
def train(folder):
    choices=[];traces=[]
    for n in run.SIZES:
        for seed in run.SEEDS:
            x,addons=sources(folder,seed,n)
            extra=[a for h in addons for a in h['extra']]
            prev=[integrate(x,stage='base').optimize(),x['result']]+[h['result'] for h in addons]
            traces.append(dict(seed=seed,n=n,trace=[dict(lb=t['lb'],ub=t['ub'],i=t['chosen']) for t in x['trace']]+
                          [dict(lb=t['lb'],ub=t['ub'],i=None) for t in prev[1:]],stages=prev,
                          seconds=x['seconds']+sum(a['seconds'] for a in extra if 'seconds' in a)+sum(a.get('seconds',0) for a in addons)))
            for cap in (0,1):
                m=integrate(x,extra,cap)
                for lam,rho in GRID:
                    m.risk=(.9,lam,rho)
                    s=m.optimize();m.milp()
                    top=s['best'];cost=score(m.upper[top],m.p,*m.risk)
                    viable=sum(score(r,m.p,*m.risk)['value']<=s['ub']+1.e-7 for r in m.theta)
                    choices.append(dict(seed=seed,n=n,cap=cap,lam=lam,rho=rho,home=list(m.homes[top]),
                        count=len(m.homes),possible=viable,lb=s['lb'],ub=s['ub'],gap=gap(s),
                        mean=cost['mean'],cvar=cost['cvar'],worst=cost['worst'],sha=x['sha']))
    return dict(choices=choices,traces=traces)

def holdjob(job):
    c,z,w,o=job
    n=c['n'];args=c['pts'],c['bases'],z,c['kinds'],w
    mats=[pf.mix.matrix(c['pts'],[c['bases'][j] for j in z],w,k) for k in c['kinds']]
    D=np.ascontiguousarray([t for t,b in mats]);limits=np.array([b for t,b in mats])
    seq=np.zeros((3,n),dtype='int32')
    cost=bf.compiler().fleet_mixed(n,3,limits.ctypes.data,D.ctypes.data,8,seq.ctypes.data)
    if cost<0:raise ArithmeticError('unreachable holdout')
    r=dict(ub=cost,plan=[[int(i) for i in row if i] for row in seq])
    pf.routes(*args,r,100000+o,8)
    if abs(pf.bp.verify(*args,r['plan'])-r['ub'])>1e-7:raise ArithmeticError('holdout replay')
    return r

def evaluate(folder,workers):
    frozen=read(folder/'fit.json')
    winds=read(FRONT/'cds.json')['winds']
    dp=read(FRONT/'mixed.json')
    data=[];seen=set()
    with pf.pool(workers) as pool:
        for r in frozen['choices']:
            seed,n,z=r['seed'],r['n'],r['home']
            key=seed,n,tuple(z)
            if key in seen:continue
            seen.add(key)
            c=pf.instance(seed,n)
            assert pf.canonical_hash(c)==r['sha']
            if n==10:
                values=next(v['loss'] for v in dp['test'] if v['seed']==seed)[dp['patterns'].index(z+[1])]
                plans=None
            else:
                rows=list(pool.map(holdjob,[(c,z,w,o) for o,w in enumerate(winds)],chunksize=5))
                values=[row['ub'] for row in rows];plans=[row['plan'] for row in rows]
            data.append(dict(n=n,seed=seed,home=z,loss=values,plans=plans))
            print('replay',n,seed,z,flush=True)
    run.write(folder/'replay.json',dict(frozen=pf.canonical_hash(frozen),winds=pf.canonical_hash(winds),outcomes=data))

def rows(folder):
    fit=read(folder/'fit.json');held=read(folder/'replay.json')
    winds=read(FRONT/'cds.json')['winds']
    assert pf.canonical_hash(fit)==held['frozen'] and pf.canonical_hash(winds)==held['winds']
    outcomes={(a['n'],a['seed'],tuple(a['home'])):a['loss'] for a in held['outcomes']}
    result=[]
    for r in fit['choices']:
        vals=outcomes[r['n'],r['seed'],tuple(r['home'])]
        s=score(vals,[w['p'] for w in winds],.9,.5)
        result.append(dict(r,test_mean=s['mean'],test_cvar=s['cvar']))
    return result
def flat(data):
    return [dict(r,home='+'.join('B'+str(j+1) for j in r['home'])) for r in data]
def execute(folder,workers):
    fit=train(folder)
    run.write(folder/'fit.json',fit)
    print('frozen',len(fit['choices']),pf.canonical_hash(fit),flush=True)
    evaluate(folder,workers)
    table(folder,'policies',flat(rows(folder)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--out',type=Path,default=pf.OUT);p.add_argument('--workers',type=int,default=5)
    a=p.parse_args();execute(a.out,a.workers)
