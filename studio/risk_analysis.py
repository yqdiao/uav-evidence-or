"""Pair same-layout policies under the same wind. Decompose train-to-test tail changes."""
from risk_path import *
from mixed_study import CAPS,patterns,TYPES
from scipy.optimize import linprog
from scipy.sparse import kron,eye,vstack,csr_matrix
from scipy.spatial.distance import cdist
from functools import lru_cache
import csv
def home(z):return '+'.join('B'+str(i+1) for i in z)
def mixed(folder):
    data=read(folder/'mixed.json');winds=read(run.OUT/'training.json')['winds']
    test=read(folder/'cds.json')['winds'];rows=[]
    assert data['types']==list(map(list,TYPES)) and data['caps']==list(map(list,CAPS))
    for c,h in zip(data['training'],data['test']):
        assert c['seed']==h['seed']
        for kind,cap in itertools.product((0,1),range(len(CAPS))):
            zs=patterns(kind,CAPS[cap]);ix=[data['patterns'].index(list(z)) for z in zs]
            for a in ALPHAS:
                train=[metrics(c['loss'][i],winds,a) for i in ix]
                for lam in LAM:
                    k=min(range(len(zs)),key=lambda j:train[j][0]+lam*train[j][1])
                    mu,tail=train[k];z=zs[k]
                    em,et=metrics(h['loss'][ix[k]],test,a)
                    rows.append(dict(seed=c['seed'],kind=kind,cap=cap,count=len(zs),alpha=a,lam=lam,
                        home=home(z[:3]),shared=int(len(set(z[:3]))<3),mean=mu,cvar=tail,obj=mu+lam*tail,test_mean=em,test_tail=et))
    table(folder,'capacity',rows)
    return rows

def displacement(before,after):
    a,b=uv(before),uv(after)
    p,q=prob(before),prob(after)
    # discrete W1 in the wind vector plane with Euclidean transport cost
    A=vstack([kron(eye(len(p)),np.ones((1,len(q)))),kron(np.ones((1,len(p))),eye(len(q)))],format='csr')
    opt=linprog(cdist(a,b).ravel(),A_eq=A,b_eq=np.r_[p,q],method='highs')
    if not opt.success:raise ArithmeticError(opt.message)
    return dict(w1=float(opt.fun),train_speed=float(p@np.linalg.norm(a,axis=1)),test_speed=float(q@np.linalg.norm(b,axis=1)),
        train_u=float(p@a[:,0]),test_u=float(q@b[:,0]),train_v=float(p@a[:,1]),test_v=float(q@b[:,1]))
def evaluate(folder):
    fit=read(folder/'fit.json');out=read(folder/'outcomes.json')
    assert out['source']==ext.nw.sha(folder/'fit.json')
    tr=read(ext.OUT/'rolling_train.json');te=read(ext.OUT/'rolling_hold.json')
    results=[];shifts=[];storms=[];tails=[]
    for src in ['archive','cds']:
        for year in ([2026] if src=='cds' else range(2022,2027)):
            w=tr['folds'][str(year)]['train']
            test=read(folder/'cds.json')['winds'] if src=='cds' else te['folds'][str(year)]['test']
            shifts.append(dict(source=src,year=year,storms=len(set(v['sid'] for v in test)),hours=len(test),**displacement(w,test)))
            nearest=cdist(uv(test),uv(w)).argmin(axis=1)
            mapped=[dict(r,p=float(p)) for r,p in zip(w,np.bincount(nearest,minlength=len(w))/len(test))]
            for a in (x for x in out[src] if x['year']==year):
                s=a['seed']
                b=next(x for x in tr['cases'] if x['year']==year and x['seed']==s)
                lookup={tuple(x['z']):x['loss'] for x in b['patterns']}
                held={tuple(x['z']):x['loss'] for x in a['plans']}
                @lru_cache
                def assess(z,alpha):
                    x=lookup[z];y=held[z]
                    return (metrics(x,w,alpha),metrics(x,mapped,alpha),metrics(y,test,alpha))
                for p in fit['records']:
                    if p['year']!=year or p['seed']!=s:continue
                    z=tuple(p['z']);z0=tuple(p['neutral']);alpha=p['alpha']
                    base=assess(z0,alpha);current=assess(z,alpha)
                    d0,d1,d2=[v[1]-u[1] for u,v in zip(base,current)]
                    assert abs(d0-p['train_dt'])<1e-9 and d0<=1e-8
                    assert p['train_de']>=-1e-9 and p['train_de']+p['lam']*d0<=1e-8
                    r=dict(p,source=src,z=home(z),neutral=home(z0),test_mean=current[2][0],test_tail=current[2][1],
                         test_de=current[2][0]-base[2][0],test_dt=d2,mapped_dt=d1,weight=d1-d0,within=d2-d1,reversal=d0< -1e-8 and d2>1e-8)
                    results.append(r)
                    if src!='archive' or not p['changed'] or alpha!=.9 or p['lam']!=.5:continue
                    groups=sorted(set(v['sid'] for v in test))
                    for sid in groups:
                        sub=[i for i,v in enumerate(test) if v['sid']==sid]
                        val=[tail_cvar([held[h][i] for i in sub],[1/len(sub)]*len(sub),alpha) for h in [z0,z]]
                        remain=[i for i,v in enumerate(test) if v['sid']!=sid]
                        loo=[tail_cvar([held[h][i] for i in remain],[1/len(remain)]*len(remain),alpha) for h in (z0,z)]
                        storms.append(dict(leave_out=loo[1]-loo[0],flip=int((loo[1]-loo[0])*d2<0),year=year,seed=s,j=p['j'],m=p['m'],sid=sid,hours=len(sub),neutral=val[0],averse=val[1],delta=val[1]-val[0]))
                    for label,h in [('neutral',z0),('averse',z)]:
                        left=1-alpha
                        for i in np.argsort(-np.array(held[h]),kind='stable'):
                            if left<1e-11:break
                            take=min(left,test[i]['p']);left-=take
                            tails.append(dict(year=year,seed=s,j=p['j'],m=p['m'],policy=label,sid=test[i]['sid'],utc=test[i]['utc'],
                                u=test[i]['u'],v=test[i]['v'],loss=held[h][i],fraction=take/(1-alpha)))
    table(folder,'sweep',results);table(folder,'shift',shifts);table(folder,'storms',storms);table(folder,'tail_hours',tails)
    return results,shifts
def execute(folder):
    mix=mixed(folder);rr,shift=evaluate(folder)
    assert len(rr)==6000 and len(mix)==800
    orig=[r for r in rr if r['source']=='archive']
    summary=[]
    for alpha,lam in itertools.product(ALPHAS,LAM):
        a=[r for r in orig if (r['alpha'],r['lam'])==(alpha,lam)]
        assert len(a)==125
        summary.append(dict(alpha=alpha,lam=lam,changed=sum(r['changed'] for r in a),dominant=sum(r['threshold'] is None for r in a),
             down=sum(r['test_dt']< -1e-8 for r in a),up=sum(r['test_dt']>1e-8 for r in a),
             train_dt=mean(r['train_dt'] for r in a),test_dt=mean(r['test_dt'] for r in a),test_de=mean(r['test_de'] for r in a)))
    table(folder,'sensitivity',summary)
    agg=[]
    for kind,cap in itertools.product((0,1),repeat=2):
        a=[r for r in mix if (r['kind'],r['cap'],r['alpha'],r['lam'])==(kind,cap,.9,.5)]
        assert len(a)==5
        agg.append(dict(kind=kind,cap=cap,count=a[0]['count'],shared=sum(r['shared'] for r in a),**{k:mean(r[k] for r in a) for k in ['obj','test_mean','test_tail']}))
    examples=[r for r in rr if r['alpha']==.9 and r['lam']==.5 and r['changed']]
    paired=[(a,b) for a,b in zip([x for x in orig if x['year']==2026],[x for x in rr if x['source']=='cds'],strict=True)]
    assert len(paired)==1000 and all(a['z']==b['z'] and a['alpha']==b['alpha'] for a,b in paired)
    check=dict(max_tail_diff=max(abs(a['test_tail']-b['test_tail']) for a,b in paired),switches=sum(int(np.sign(a['test_dt'])!=np.sign(b['test_dt'])) for a,b in paired))
    run.write(folder/'risk.json',dict(sweep=summary,capacity=agg,examples=examples,shift=shift,check=check))
    print('capacity',agg)
    for r in examples:print(r['source'],r['year'],*[round(r[k],6) for k in ['train_dt','mapped_dt','test_dt','weight','within']])
    print(check)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,default=OUT)
    execute(a.parse_args().out)
