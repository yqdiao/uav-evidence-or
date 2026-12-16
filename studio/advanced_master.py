"""In-memory continuation of the live deployment master. No file or test-wind reads."""
from intensify import *
import collections,boost,join_price,focus_price,active_price,exhaust,strengthen_tail

def improve_master(x,m,pool,depth='full'):
    import copy
    c=x['instance'];n=c['n']
    if depth not in ['quick','full'] or n not in (20,30,50,100) or c['kinds']!=[0,0,1]:
        raise ValueError('advanced presets require AAB, 20, 30, 50 or 100 targets')
    if not m.upper:return
    rec={b[0]['i']:copy.deepcopy(b) for b in x['batches'] if b[0]['i'] in m.upper}
    for h in x['extra']+[a for p in x['passes'] for a in p['extra']]:
        for old,r in zip(rec[h['i']],h['rows'],strict=True):
            if r.get('witness'):old['u']=r['witness']['dual']
            if r.get('walk'):old['u']=r['walk']
            if r.get('affine'):old['u']=r['affine']['dual']
            if 'plan' in r:old.update(plan=r['plan'],ub=r['ub'])
    for i,b in rec.items():
        for o,r in enumerate(b):
            r.update(lb=float(m.theta[i,o]))
            if 'u' not in r:r['u']=r['affine']['dual']
    ns=len(m.p)
    def priority(i):return score(m.theta[i],m.p,*m.risk)['value']
    def feasible(i):return score(m.upper[i],m.p,*m.risk)['value']
    def apply(name,i,fn,jobs,**params):
        start=time.monotonic()
        rows=list(pool.map(fn,jobs))
        m.refine(i,rows)
        for a,r in zip(rec[i],rows,strict=True):
            if r['ub']<a['ub']:a.update(ub=r['ub'],plan=r['plan'])
            w=r.get('witness')
            if w:a.update(u=w['dual'],prior=w)
        x['passes'].append(dict(name=name,extra=[dict(i=i,rows=rows,**params)],result=m.optimize(),seconds=time.monotonic()-start))
        return rows
    def weakest(ids):return min(ids,key=lambda i:(priority(i),i))
    left=set(rec);boosted={}
    passes,steps,budget={20:(18,40,20000),30:(14,20,6500),50:(8,8,2200),100:(5,3,650)}[n]
    fast=depth=='quick'
    if fast:passes,steps,budget=2,min(5,steps),min(budget,1500)
    for it in range(min(passes,len(left))):
        i=weakest(left);left.remove(i)
        boosted[i]=apply('boost',i,boost.strong,[(c,m.homes[i],r,steps,budget,it<3) for r in rec[i]],budget=budget)
    if n<=30:
        for _ in range(min(len(boosted),8 if n==20 else 9)):
            i=weakest(boosted)
            apply('join',i,join_price.combine,[(c,m.homes[i],i,r,12000 if fast else (95000 if n==20 else 39000)) for r in boosted.pop(i)])
    left=set(rec)
    for _ in range(min(len(left),2 if fast else 5)):
        i=min(left,key=lambda j:(feasible(j),j));left.remove(i)
        apply('move',i,move,[(c,m.homes[i],r,0,3 if fast else {20:42,30:36,50:28,100:15}[n]) for r in rec[i]])
    for i in sorted(m.upper,key=feasible)[:2 if fast else 6]:
        apply('transfer',i,transfer,[(c,m.homes[i],rec[i],o) for o in range(ns)])
    if fast:return
    prior=copy.deepcopy(rec)
    for it in range(4):
        for i in sorted(m.upper,key=feasible)[:10 if it==0 else 4]:
            apply('shuffle',i,best_routes,[(c,m.homes[i],rec[i],o,100+it) for o in range(ns)])
    if n==20:return
    times,steps,budget={30:(8,15,24000),50:(7,8,7000),100:(6,4,2200)}[n]
    left=set(rec)
    for _ in range(min(times,len(left))):
        i=weakest(left);left.remove(i)
        apply('focus',i,focus_price.deepen,[(c,m.homes[i],dict(r,lb=float(m.theta[i,o])),n,steps,budget) for o,r in enumerate(prior[i])],budget=budget)
    left=set(rec)
    for _ in range(min(14 if n==30 else 16,len(left))):
        i=weakest(left);left.remove(i)
        if priority(i)>=m.optimize()['ub']*(.946 if n==30 else .901):break
        if n==30:
            apply('exhaust',i,exhaust.check,[(c,m.homes[i],o,r.get('prior'),r,float(m.theta[i,o]),600000) for o,r in enumerate(rec[i])])
        else:
            steps,budget=(25,35000) if n==50 else (10,4800)
            apply('active',i,active_price.job,[(c,m.homes[i],o,r['u'],r,float(m.theta[i,o]),steps,budget) for o,r in enumerate(rec[i])],budget=budget)
    if n==30:return
    hits=collections.Counter()
    for _ in range(24):
        s=m.optimize();i=s['master']
        if pr.gap(s)<.09995 or hits[i]>=3 or i not in rec:break
        hits[i]+=1;steps,budget=(32,51000) if n==50 else (17,7000)
        apply('tail',i,strengthen_tail.process,[(c,m.homes[i],o,r,r['u'],float(m.theta[i,o]),steps,budget) for o,r in enumerate(rec[i])],budget=budget)
    if n==100:
        from frontier_close import close_open
        witness={(i,o):r['prior'] for i in rec for o,r in enumerate(rec[i]) if r.get('prior')}
        def log(blocks):
            x['passes'].append(dict(name='close',extra=[blocks[-1]],result=m.optimize(),seconds=blocks[-1]['seconds']))
        close_open(c,rec,m,pool,witness,[],log)
        from repair_final import restore
        parallel=copy.deepcopy(m)
        def record(b):
            block=b[-1];m.refine(block['i'],block['rows'])
            x['passes'].append(dict(name='repair',extra=[block],result=m.optimize(),seconds=block['seconds']))
        from last_price import finish
        def save(blocks):
            x['passes'].append(dict(name='last',extra=[blocks[-1]],result=m.optimize(),seconds=blocks[-1]['seconds']))
        finish(c,rec,m,pool,[],save)
        restore(c,rec,parallel,pool,record,[])
        from ray_price import run_ray
        def snap(b):
            x['passes'].append(dict(name='ray',extra=[b[-1]],result=m.optimize(),seconds=b[-1]['seconds']))
        run_ray(c,rec,m,pool,[],snap)
