"""Common deadline and fixed cold-start sequence. The deadline applies to returned certificates."""
import time,math
import numpy as np
from boost import pf,run,score,stabilize,bf
from mixed_master import Master

def prepare():
    pf.dual.library();bf.compiler();bf.compiler('time');bf.compiler('labels');pf.improve.lib()
    return True

def dispatch(job):
    c,z,o=job;w=c['winds'][o];n=c['n'];args=c['pts'],c['bases'],z,c['kinds'],w
    mats=[pf.mix.matrix(c['pts'],[c['bases'][j] for j in z],w,k) for k in c['kinds']]
    D=np.ascontiguousarray([t for t,b in mats]);limits=np.array([b for t,b in mats])
    seq=np.zeros((3,n),dtype='int32')
    cost=bf.compiler().fleet_mixed(n,3,limits.ctypes.data,D.ctypes.data,5,seq.ctypes.data)
    if cost<0:raise ArithmeticError('infeasible')
    plan=[[int(i) for i in row if i] for row in seq]
    assert abs(pf.bp.verify(*args,plan)-cost)<1.e-7
    return dict(o=o,plan=plan,ub=cost,lb=0.,status='BOUNDED')

def refine(job):
    c,z,o,r,method,stage=job;n=c['n'];w=c['winds'][o];args=c['pts'],c['bases'],z,c['kinds'],w
    if stage==0:
        r=dispatch((c,z,o))
        a=pf.dual.bound(*args,rounds={20:50,30:45,50:24,100:9}[n])
        r.update(lb=max(a['lower'],0.),dual=a['dual'])
        if method!='point':r['affine']=a
        return r
    pf.routes(*args,r,stage*100000+o,3 if n<=50 else 2)
    if stage%2==0:
        a=pf.dual.bound(*args,rounds=30 if n<=50 else 10,warm=r['dual'])
        if a['lower']>r['lb']:
            r.update(lb=a['lower'],dual=a['dual'])
            if method!='point':r['affine']=a
    else:
        u=stabilize(args,r['dual'],r['plan'],r['lb'],4,500,mode='time' if method=='plain' else 'labels')
        if u['witness']:r.update(lb=u['lb'],dual=u['witness']['dual'])
    return r

def seedplan(c):
    z=[1,2,3]
    rows=[dispatch((c,z,o)) for o in range(len(c['winds']))]
    v=score([r['ub'] for r in rows],[w['p'] for w in c['winds']],.9,.5)['value']
    return z,rows,v

def compare(method,c,seconds,threads,file,executor=None):
    from contextlib import nullcontext
    assert method in ('full','point','plain','warm')
    warm=seedplan(c) if method=='warm' else None
    with (nullcontext(executor) if executor else pf.pool(threads)) as pool:
        if executor is None:
            assert all(q.result() for q in [pool.submit(prepare) for _ in range(threads)])
            print('READY',flush=True)
        tic=time.monotonic();p=[w['p'] for w in c['winds']]
        m=Master(c['kinds'],c['capacity'],p)
        stage=0;trace=[];record={};seen=set()
        while time.monotonic()-tic<.90*seconds:
            s=m.optimize()
            if len(seen)==len(m.homes):
                seen.clear();stage+=1
            if not stage:
                i=s['next'] if seen else m.homes.index((1,2,3))
            else:
                i=min((k for k in m.upper if k not in seen),key=lambda k:score(m.theta[k],p,*m.risk)['value'])
            z=m.homes[i];seen.add(i)
            rows=list(pool.map(refine,[(c,z,o,record[i][o] if stage else None,method,stage) for o in range(len(p))]))
            if stage:m.refine(i,rows)
            else:m.apply(i,rows)
            record[i]=rows
            s=m.optimize();j=s['best']
            if warm and warm[2]<s['ub']:
                ub=warm[2];home=warm[0];best=warm[1]
            else:ub=s['ub'];home=m.homes[j];best=record[j]
            end=time.monotonic()-tic
            if end>seconds:break
            trace.append(dict(end=end,lb=s['lb'],ub=ub,i=i,stage=stage))
            run.write(file,dict(status='BOUNDED',lb=s['lb'],ub=ub,z=home,plans=[r['plan'] for r in best],
                                trace=trace,end=end,initial=warm and warm[2]))
