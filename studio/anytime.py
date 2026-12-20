"""V4 bounded continuation. Only the parent commits verified messages."""
from adaptive_init import SEEDS,ROOT,save,read
from cooperative import V4,checkpoint,Master,score,tail,move,engine,policy,pf
import ng_walk,candidate4,repair5,time,collections,multiprocessing as mp
from multiprocessing.connection import wait
import numpy as np
clock=time.monotonic

def prepare(c,b,lam):
    if not __debug__:raise RuntimeError('assertions required')
    pf.validate(c)
    m=Master(c['kinds'],c['capacity'],[w['p'] for w in c['winds']],.9,lam)
    plans={};dual={}
    for rows in b:
        i=rows[0]['i'];m.apply(i,rows)
        if i not in m.upper:continue
        for o,r in enumerate(rows):
            assert r['o']==o and abs(verify(c,m.homes[i],o,r['plan'])-r['ub'])<1e-7
            plans[i,o]=r['plan'];dual[i,o]=r['affine']['dual']
    assert len(m.visited)==len(m.homes) and m.upper
    return m,plans,dual

def verify(c,z,o,plan):
    return pf.bp.verify(c['pts'],c['bases'],z,c['kinds'],c['winds'][o],plan)

def worker(ch,c,repair=False):
    if repair:repair5.library()
    engine();candidate4.library();pf.dual.library();ng_walk.load()
    ch.send(True)
    while True:
        j,u,plan,ub=ch.recv()
        z,o,d=j['z'],j['o'],j['depth']
        if j['role']=='UB':
            r=move((c,z,dict(o=o,plan=plan,ub=ub),j['visit'],d))
            ch.send(dict(plan=r['plan']))
        else:
            args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
            width=j['width']
            a=(repair5 if repair else candidate4 if width else pf.dual).bound(*args,d,u)
            if width:
                g=ng_walk.certify(c,z,o,a['dual'],width)
                for k,h in enumerate(z):a['coef'][k][h]=max(a['coef'][k][h],g['low'][k])
            ch.send(dict(dual=a['dual'],coef=a['coef']))

def commit(m,plans,dual,c,j,r):
    i,o,z=j['i'],j['o'],j['z']
    if j['role']=='LB':
        v=sum(r['dual'][:c['n']])-1e-7+np.asarray(r['coef'])[np.arange(3),m.indices].sum(axis=1)
        gain=max(0.,float(v[i]-m.theta[i,o]))
        if gain:dual[i,o]=r['dual']
        m.theta[:,o]=np.maximum(m.theta[:,o],v)
        assert all(m.theta[k,o]<=y[o]+1e-7 for k,y in m.upper.items())
    else:
        gain=0.
        for h in range(len(m.p)):
            try:v=verify(c,z,h,r['plan'])
            except AssertionError:
                if h==o:raise
                continue
            if v<m.upper[i][h]:
                gain+=m.p[h]*(m.upper[i][h]-v)
                m.upper[i][h]=v;plans[i,h]=r['plan']
                assert v+1e-7>=m.theta[i,h]
    return gain,m.optimize()

def solve(args,emit=lambda x:None,lanes=1,deadline=None):
    tic=clock();mode=args['mode'];seconds=args['seconds'];lam=args['lam']
    repair=mode=="repair5"
    assert (repair or mode in V4) and 0<seconds<=300 and lam in (0,.5)
    dynamic=repair or mode in ('control4','joint4');strong=repair or mode in ('price4','joint4')
    c,b,name,digest=checkpoint(args['seed'],args['n'])
    sha=pf.canonical_hash(c);emit(dict(type='loading',sha=sha))
    m,plans,dual=prepare(c,b,lam)
    p=np.array(m.p);s=initial=m.optimize()
    ctx=mp.get_context('spawn');pipes=[];procs=[]
    busy={};trace=[];updates=[];rates=dict(LB=0.,UB=0.);cost={}
    visits=collections.Counter();N=0;last=dict(UB=0,LB=0)
    def log(t,jobs):
        row=dict(t=t,lb=s['lb'],ub=s['ub'],gap=max(0,1-s['lb']/s['ub']),best=m.homes[s['best']],rates=rates.copy(),jobs=jobs)
        trace.append(row);emit(dict(type='step',**row))
    try:
        for _ in range(lanes):
            a,d=ctx.Pipe();proc=ctx.Process(target=worker,args=(d,c,repair))
            proc.start();procs.append(proc);pipes.append(a);d.close()
        for a in pipes:
            if deadline is not None and not a.poll(max(0.,deadline-clock())):
                raise TimeoutError('interactive preparation timeout')
            assert a.recv()
        log(0.,[])
        start=clock();stop=start+seconds-min(.35,.05*seconds)
        if deadline is not None:stop=min(stop,deadline)
        while clock()<stop and s['ub']-s['lb']>1e-6:
            for a in pipes:
                if a in busy:continue
                frac=(clock()-start)/seconds
                phase='routes' if frac<.1 else 'pricing' if frac>.62 else 'feedback'
                role='UB' if N%4==0 else 'LB'
                if dynamic:
                    boost=2.5 if phase=='routes' else .3 if phase=='pricing' else 1.
                    role='UB' if (N==0 or boost*rates['UB']>rates['LB']) else 'LB'
                    if N-last['LB']>=2:role='LB'
                    if N-last['UB']>= (3 if phase=='routes' else 12 if phase=='pricing' else 7):role='UB'
                if repair and frac>.1 and N-last['LB']>=1 and N%9:role='LB'
                last[role]=N;N+=1
                i=s['master'] if role=='LB' else s['best']
                if repair and role=='UB' and N%2==0:
                    i=sorted(m.upper,key=lambda k:score(m.upper[k],m.p,*m.risk)['value'])[min(1,len(m.upper)-1)]
                q=np.array(tail(m.theta[i] if role=='LB' else m.upper[i],p,.9))
                diff=np.maximum(0,np.array(m.upper[i])-m.theta[i])
                count=np.array([visits[role,i,h] for h in range(len(p))])
                rank=(p+(lam*q if dynamic else 0))*diff/(1+count)**2
                for job,_ in busy.values():
                    if (job['role'],job['i'])==(role,i):rank[job['o']]=-1
                o=int(rank.argmax());v=int(count[o]);visits[role,i,o]+=1
                depth=8 if role=='UB' else 160
                if dynamic:
                    coverage=float(p[count>0].sum())
                    intensity=(p[o]+lam*q[o])*diff[o]/max(1e-10,s['ub']-s['lb'])
                    mult=1+min(1.,4*intensity)+.6*coverage+.25*min(3,v)
                    mult=min(mult,max(.35,(stop-clock())/max(.01,cost.get(role,.5))))
                    depth=max(1,int((6 if role=='UB' else 96)*mult))
                if repair and role=='LB':depth=max(50,min(260,depth))
                j=dict(i=i,z=m.homes[i],o=o,q=float(q[o]),depth=depth,role=role,visit=v,
                       width=(6 if depth>=150 else 4) if strong and role=='LB' else 0,phase=phase if dynamic else 'fixed')
                busy[a]=(j,clock());a.send((j,dual[i,o],plans[i,o],m.upper[i][o]))
                emit(dict(type='dispatch',jobs=[x[0] for x in busy.values()]))
            ready=wait(list(busy),max(0,stop-clock()))
            if not ready or clock()>=stop:break
            a=ready[0];j,then=busy.pop(a);r=a.recv()
            gain,new=commit(m,plans,dual,c,j,r)
            role=j['role'];dt=clock()-then
            delta=new['lb']-s['lb']+s['ub']-new['ub']
            local=gain*((p[j['o']]+lam*j['q']) if role=='LB' else 1.)
            rates[role]=.75*rates[role]+.25*(max(0.,delta)+.2*local)/max(.001,dt)
            cost[role]=.7*cost.get(role,dt)+.3*dt
            j.update(gain=gain,seconds=dt);s=new
            updates.append(r);log(clock()-start,[j])
        elapsed=clock()-start
    finally:
        for proc in procs:proc.terminate()
        for proc in procs:proc.join()
        for a in pipes:a.close()
    assert elapsed<=seconds
    stamp=m.milp();out=policy(m,plans,c,lam)
    return dict(**args,sha=sha,checksum=digest,checkpoint=name,trace=trace,initial=initial,updates=updates,
                policy=out,elapsed=elapsed,setup=start-tic,wall=clock()-tic,master=stamp,lanes=lanes)

def lane(k):
    seed=SEEDS[k%4];rep=1+k//4
    for l in range(4):
        mode=V4[(k+(l if rep==1 else 3-l))%4]
        f=ROOT/f'run_{seed}_{rep}_{mode}.json.gz'
        if f.exists():continue
        x=solve(dict(seed=seed,n=100,mode=mode,seconds=300,lam=.5))
        x.update(repeat=rep);save(f,x)
        print(time.strftime('%T'),f.name,len(x['updates']),x['elapsed'],x['policy']['gap'],flush=True)

if __name__=='__main__':
    import sys
    if 'run' in sys.argv:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(8) as pool:list(pool.map(lane,range(8)))
    else:
        x=solve(dict(seed=104729,n=100,mode='joint4',seconds=4,lam=.5))
        print(len(x['updates']),x['elapsed'],x['policy']['gap'])
