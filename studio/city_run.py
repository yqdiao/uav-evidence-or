from city_cases import *
from factorial import save,read
from concurrent.futures import ProcessPoolExecutor
import ctypes,subprocess,tempfile,sys
from cooperative import tail
from exchange import engine
clock=time.monotonic
BUDGET=15
def risk(x,p,lam=.5):
    y=x@p
    if not lam:return y
    idx=np.argsort(-x,axis=1)
    pp=p[idx]
    return y+lam*(np.take_along_axis(x,idx,axis=1)*np.minimum(pp,np.maximum(0.,.1-(np.cumsum(pp,axis=1)-pp)))).sum(axis=1)*10

def setup(c):
    homes=feasible(c);n=c['n'];lp=[];proxy=[];data=[]
    assert len(homes)
    for w in c['winds']:
        d,L,a,b=arrays(c,w);data.append((d,L))
        rt=a+b
        allowed=rt<=L[:,None,None]+1e-9
        near=np.full((len(homes),n),1.e30);first=near.copy()
        for k,h in enumerate(TYPES):
            near=np.minimum(near,np.where(allowed[h],rt[h],1.e30)[homes[:,k]])
            first=np.minimum(first,np.where(allowed[h],a[h],1.e30)[homes[:,k]])
        # Relax flow to one incoming and one outgoing leg at each target.
        # Depot arcs are counted once, target-target arcs half at each end.
        legs=d[:,:n,:n].min(axis=0);np.fill_diagonal(legs,np.inf)
        inc=legs.min(axis=0)*.5;out=legs.min(axis=1)*.5
        depin=np.minimum.reduce([a[h,homes[:,k]] for k,h in enumerate(TYPES)])
        depout=np.minimum.reduce([b[h,homes[:,k]] for k,h in enumerate(TYPES)])
        total=(np.minimum(depin,inc)+np.minimum(depout,out)).sum(axis=1)
        largest=near.max(axis=1)
        lp.append(.015*total+.07*(np.maximum(largest,total/4)+np.maximum(0,first-2).mean(axis=1))-1e-7)
        proxy.append(.50*largest+near.mean(axis=1))
    return homes,np.array(lp).T,np.array(proxy).T,data

def route(c,z,w,data,steps,old=None,serial=0):
    n=c['n'];m=len(TYPES);d,lim=data
    idx=np.r_[0:n,n+z]
    t=np.ascontiguousarray(d[TYPES][:,idx][:,:,idx]);limits=np.ascontiguousarray(lim[TYPES])
    seq=np.zeros((m,n),np.int32)
    if old is None:
        val=pf.bf.compiler().fleet_mixed(n,m,limits.ctypes.data,t.ctypes.data,steps,seq.ctypes.data)
        if val<0:return None
    else:
        for k,r in enumerate(old):seq[k,:len(r)]=r
        val=engine()(n,m,limits.ctypes.data,t.ctypes.data,serial,steps,seq.ctypes.data)
    plans=[[int(x) for x in row if x] for row in seq]
    actual=pf.bp.verify(c['pts'],BASES,z,TYPES,w,plans)
    assert abs(val-actual)<1e-7
    return actual,plans
def grab(c,homes,data,i,steps):
    r=[route(c,homes[i],w,d,steps) for w,d in zip(c['winds'],data)]
    return dict(loss=[x[0] for x in r],plans=[x[1] for x in r])

def initialize(c):
    homes,lb,proxy,data=setup(c);p=np.array([w['p'] for w in c['winds']])
    prior=risk(proxy,p);top=[]
    for v in (prior,risk(proxy,p,0),risk(lb,p)):
        top.extend(np.argsort(v)[:4].tolist())
    return homes,lb,prior,data,p,{i:grab(c,homes,data,i,2) for i in dict.fromkeys(top)}

def search(c,state,mode,seconds=BUDGET):
    import copy
    homes,l0,prior,data,p,u0=state
    lower=l0.copy();pool=copy.deepcopy(u0)
    visits=np.zeros_like(lower);moves=np.zeros_like(lower)
    start=clock();cpu=time.process_time();trace=[];cuts=[];seen=set(pool)
    def metrics():
        vals=risk(lower,p)
        costs={i:score(v['loss'],p,.9,.5)['value'] for i,v in pool.items()}
        best=min(costs,key=costs.get);lo=float(vals.min());hi=costs[best]
        assert lo<=hi+1e-7
        return vals,best,lo,hi
    vals,best,lo,hi=metrics()
    trace.append([0.,lo,hi,'start',best,-1])
    rates=[0.,0.];seq=0;warm={};last=[0,0]
    while clock()-start<seconds-min(seconds*.4,.65 if c["n"]>=50 else .15):
        before=clock();step=seq;seq+=1
        role=step%2
        if mode=='joint':
            role=int(rates[1]>rates[0])
            if step-last[0]>=3:role=0
            if step-last[1]>=4:role=1
        last[role]=step
        cut=None;change=None;o=-1;local=0.
        if role==0 and step%9==0 and len(pool)<min(36,len(homes)):
            rank=np.argsort(prior if mode=='fixed' else prior+.8*vals)
            i=next(int(h) for h in rank if h not in seen)
            change=grab(c,homes,data,i,3);label='deploy'
        elif role==0:
            i=best
            if mode=='joint' and step%5==2:i=sorted(pool,key=lambda k:score(pool[k]['loss'],p,.9,.5)['value'])[1]
            row=pool[i];q=np.array(tail(row['loss'],p,.9))
            weight=p+(.5*q if mode=='joint' else 0)
            o=int(np.argmax(weight*(row['loss']-lower[i])/(1+moves[i])**2))
            v,r=route(c,homes[i],c['winds'][o],data[o],2,row['plans'][o],o+100*int(moves[i,o]))
            moves[i,o]+=1
            change=dict(loss=row['loss'].copy(),plans=row['plans'].copy())
            for h,w in enumerate(c['winds']):
                try:y=pf.bp.verify(c['pts'],BASES,homes[i],TYPES,w,r)
                except AssertionError:continue
                if y<change['loss'][h]:
                    local+=p[h]*(change['loss'][h]-y);change['loss'][h]=y;change['plans'][h]=r
            label='route'
        else:
            i=int(np.argmin(vals));q=np.array(tail(lower[i],p,.9))
            weight=p+(.5*q if mode=='joint' else 0)
            o=int(np.argmax(weight*np.maximum(0,hi-lower[i])/(1+visits[i])**2))
            key=(i,o);d=12 if mode=='fixed' else (24 if q[o]>0 else 9)
            a=pf.dual.bound(c['pts'],BASES,homes[i],TYPES,c['winds'][o],d,warm.get(key))
            warm[key]=a['dual'];visits[i,o]+=1
            col=a['constant']+np.asarray(a['coef'])[np.arange(4),homes].sum(axis=1)
            local=weight[o]*max(0.,float(col[i]-lower[i,o]))
            cut=[i,o,a['dual']];label='price'
        if clock()-start>seconds-.035:break
        if cut is not None:
            lower[:,o]=np.maximum(lower[:,o],col);cuts.append(cut)
        else:pool[i]=change;seen.add(i)
        old=hi-lo;vals,best,lo,hi=metrics()
        rates[role]=.75*rates[role]+.25*(max(0.,old-hi+lo)+.15*local)/max(.001,clock()-before)
        trace.append([clock()-start,lo,hi,label,i,o])
    elapsed=clock()-start
    assert elapsed<=seconds
    return dict(mode=mode,trace=trace,cuts=cuts,pool=pool,elapsed=elapsed,cpu=time.process_time()-cpu,lb=lo,ub=hi,gap=1-lo/hi)

def lane(key):
    kind,seed,n=key
    f=ROOT/f'{kind}_{seed}_{n}.json.gz'
    if f.exists():return
    c=case(seed,kind,n);t=clock();state=initialize(c)
    common=clock()-t;outputs=[]
    order=['fixed','joint']
    if (SEEDS.index(seed)+SIZES.index(n))%2:order.reverse()
    for rep in [1,2]:
        for m in order:
            x=search(c,state,m);x.update(rep=rep);outputs.append(x)
        order.reverse()
    save(f,dict(c=c,sha=pf.canonical_hash(c),common=common,feasible=len(state[0]),runs=outputs))
    print(time.strftime('%T'),kind,seed,n,len(state[0]),[round(z['gap'],4) for z in outputs],flush=True)
def warm():
    engine();pf.dual.library();pf.bf.compiler()
if __name__=='__main__':
    if 'run' in sys.argv:
        jobs=[(k,s,n) for n in reversed(SIZES) for k in ('random','cluster') for s in SEEDS]
        with ProcessPoolExecutor(8,initializer=warm) as pool:list(pool.map(lane,jobs))
    else:
        warm()
        for n in [10,100]:
            c=case(SEEDS[0],'random',n);t=clock();a=initialize(c);print('init',n,clock()-t,len(a[-1]))
            for m in ['joint','fixed']:
                r=search(c,a,m,2);print(m,len(r['trace']),r['trace'][0],r['trace'][-1],r['gap'])
