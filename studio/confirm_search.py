"""Reference and feedback strategies under matched process and CPU caps."""
from confirm_init import ROOT,SEEDS,save,read
from cooperative import INTERACTIVE_SEARCH_CAP
from memory6 import load,price,mats,oracle
from anytime import clock,mp,wait,collections,engine,pf,repair5,move,np,checkpoint,tail,score,policy,time
from anytime import prepare,commit,verify
from itertools import permutations
import resource,os
from concurrent.futures import ProcessPoolExecutor

MODES=('ref6','search6')
def cpu():
    r=resource.getrusage(resource.RUSAGE_SELF)
    return r.ru_utime+r.ru_stime

def work(ch,c):
    engine();pf.dual.library();repair5.library();load()
    ch.send(True)
    while True:
        j,u,plan,ub,other=ch.recv();t=cpu()
        z,o,d=j['z'],j['o'],j['depth']
        if j['role']=='UB':
            for source in other:
                for perm in permutations(source):
                    try:y=verify(c,z,o,perm)
                    except AssertionError:continue
                    if y<ub:ub=y;plan=list(perm)
            r=move((c,z,dict(o=o,plan=plan,ub=ub),j['visit'],d))
            ans=dict(plan=r['plan'])
        else:
            if j['width']:
                a=price(c,z,o,u,d,j['visit'])
                for k,times in enumerate(mats(c,z,o)):
                    low=oracle(times,a['dual'],.015+a['dual'][c['n']+k],j['width'])[0]
                    a['coef'][k][z[k]]=max(a['coef'][k][z[k]],low)
            else:a=pf.dual.bound(c['pts'],c['bases'],z,c['kinds'],c['winds'][o],d,u)
            ans=dict(dual=a['dual'],coef=a['coef'])
        ch.send((ans,cpu()-t))

def solve6(args,emit=lambda x:None,lanes=1,interactive=False):
    tic=clock();mode=args['mode'];seconds=args['seconds'];lam=args['lam']
    paired=mode=='dual'
    if paired or interactive:
        if not 0 < seconds <= 120:raise ValueError('interactive limit is 120 seconds')
    assert (paired or mode in MODES and args['n']==100) and 0<seconds<=300 and lam in (0,.5)
    new=mode=='search6' or paired
    c,b,name,digest=checkpoint(args['seed'],args['n'])
    sha=pf.canonical_hash(c);emit(dict(type='loading',sha=sha))
    m,plans,dual=prepare(c,b,lam)
    p=np.array(m.p);s=initial=m.optimize()
    if paired:
        from dual_memory import DualMemory
        memory=DualMemory(m,plans,b)
    ctx=mp.get_context('spawn');pipes=[];procs=[]
    busy={};trace=[];updates=[];rates=dict(LB=0.,UB=0.);cost={}
    visits=collections.Counter();stale=collections.Counter();seen=set();skips=0
    N=0;last=dict(UB=0,LB=0);used=0.
    def log(t,jobs):
        row=dict(t=t,lb=s['lb'],ub=s['ub'],gap=max(0,1-s['lb']/s['ub']),best=m.homes[s['best']],rates=rates.copy(),jobs=jobs,cpu=used)
        if paired:row['memory']=memory.summary()
        trace.append(row);emit(dict(type='step',**row))
    try:
        for _ in range(lanes):
            a,d=ctx.Pipe();proc=ctx.Process(target=work,args=(d,c))
            proc.start();procs.append(proc);pipes.append(a);d.close()
        for a in pipes:
            if (interactive or paired) and not a.poll(max(0.,tic+INTERACTIVE_SEARCH_CAP-clock())):
                raise TimeoutError('workers did not start within the interactive deadline')
            assert a.recv()
        log(0.,[])
        parent=cpu();start=clock();stop=start+seconds-min(.35,.05*seconds)
        if interactive or paired:stop=min(stop,tic+INTERACTIVE_SEARCH_CAP)
        while clock()<stop and s['ub']-s['lb']>1e-6:
            for a in pipes:
                if a in busy:continue
                frac=(clock()-start)/seconds
                phase='routes' if frac<.1 else 'pricing' if frac>.62 else 'feedback'
                boost=2.5 if phase=='routes' else .3 if phase=='pricing' else 1.
                role='UB' if (N==0 or boost*rates['UB']>rates['LB']) else 'LB'
                if N-last['LB']>=2:role='LB'
                if N-last['UB']>=(3 if phase=='routes' else 12 if phase=='pricing' else 7):role='UB'
                last[role]=N;N+=1
                i=s['master'] if role=='LB' else s['best']
                others=[]
                if paired and role=='UB':
                    i=memory.target(last.get('route',0))
                    last['route']=last.get('route',0)+1
                elif new and role=='UB':
                    top=sorted(m.upper,key=lambda k:score(m.upper[k],m.p,*m.risk)['value'])[:3]
                    if last.get('route',0)%5==3:i=top[min(1,len(top)-1)]
                    last['route']=last.get('route',0)+1
                if new and role=='LB':
                    # Score candidate deployments by distance from the global bound.
                    # A stalled pair cannot be selected again.
                    potential=-1.;pick=None
                    for k in m.upper:
                        slack=max(0.,score(m.theta[k],m.p,*m.risk)['value']-s['lb'])
                        if slack>.015*s['ub']:continue
                        weights=p+lam*np.array(tail(m.theta[k],p,.9))
                        for h in range(len(p)):
                            key=('LB',k,h);cnt=visits[key]
                            if stale[key]>=2 or cnt>=5:continue
                            if any(x['role']=='LB' and (x['i'],x['o'])==(k,h) for x,_ in busy.values()):continue
                            val=weights[h]*max(0,m.upper[k][h]-m.theta[k,h])/((1+cnt)**1.5*(1+slack/(.0005*s['ub']))**2)
                            if val>potential:pick=(k,h);potential=val
                    if pick is None:
                        if busy:continue
                        break
                    i,chosen=pick
                q=np.array(tail(m.theta[i] if role=='LB' else m.upper[i],p,.9))
                diff=np.maximum(0,np.array(m.upper[i])-m.theta[i])
                count=np.array([visits[role,i,h] for h in range(len(p))])
                rank=(p+lam*q)*diff/(1+count)**2
                for job,_ in busy.values():
                    if (job['role'],job['i'])==(role,i):rank[job['o']]=-1
                o=chosen if new and role=='LB' else int(rank.argmax())
                v=int(count[o]);visits[role,i,o]+=1
                coverage=float(p[count>0].sum())
                intensity=(p[o]+lam*q[o])*diff[o]/max(1e-10,s['ub']-s['lb'])
                mult=1+min(1.,4*intensity)+.6*coverage+.25*min(3,v)
                mult=min(mult,max(.35,(stop-clock())/max(.01,cost.get(role,.5))))
                depth=max(1,int((6 if role=='UB' else 96)*mult))
                width=0
                u=dual[i,o]
                if paired and role=='LB':u=memory.pricing_start(i,o,u,v)
                if new and role=='LB':
                    depth=max(8,int((68 if v==0 else 15)*mult))
                    width=5 if v==0 else 7
                    key=(i,o,width,depth,tuple(u))
                    if key in seen:
                        skips+=1;stale[role,i,o]=2
                        continue
                    seen.add(key)
                if new and role=='UB':
                    others=memory.donors(i,o,last['route']) if paired else [plans[k,o] for k in top if k!=i]
                    if v%3==2:depth*=2
                j=dict(i=i,z=m.homes[i],o=o,q=float(q[o]),depth=depth,role=role,visit=v,width=width,phase=phase)
                if paired:j.update(warmStart=u is not dual[i,o],donors=len(others))
                busy[a]=(j,clock());a.send((j,u,plans[i,o],m.upper[i][o],others))
                emit(dict(type='dispatch',jobs=[x[0] for x in busy.values()]))
            if not busy:
                if new and role=='LB' and pick is None:break
                continue
            ready=wait(list(busy),max(0,stop-clock()))
            if not ready or clock()>=stop:break
            a=ready[0];j,then=busy.pop(a);r,spent=a.recv()
            used+=spent
            if used>seconds*lanes:break
            if paired:
                if j['role']=='UB':old=memory.snapshot(j['i'])
                else:old=m.theta[:,j['o']].copy()
            gain,newstate=commit(m,plans,dual,c,j,r)
            if paired:
                memory.stats['warmStarts']+=int(j['warmStart'])
                memory.stats['donors']+=j['donors']
                if j['role']=='UB':memory.archive(j['i'],old)
                else:memory.record_cut(j['o'],r,c['n'],old,newstate['lb']-s['lb'])
            role=j['role'];dt=clock()-then
            key=(role,j['i'],j['o'])
            stale[key]=stale[key]+1 if gain<1e-5 else 0
            delta=newstate['lb']-s['lb']+s['ub']-newstate['ub']
            local=gain*((p[j['o']]+lam*j['q']) if role=='LB' else 1.)
            rates[role]=.75*rates[role]+.25*(max(0.,delta)+.2*local)/max(.001,dt)
            cost[role]=.7*cost.get(role,dt)+.3*dt
            j.update(gain=gain,seconds=dt,cpu=spent);s=newstate
            updates.append(r);log(clock()-start,[j])
        elapsed=clock()-start;parent=cpu()-parent
    finally:
        for proc in procs:proc.terminate()
        for proc in procs:proc.join()
        for a in pipes:a.close()
    assert elapsed<=seconds
    stamp=m.milp();out=policy(m,plans,c,lam)
    result=dict(**args,sha=sha,checksum=digest,checkpoint=name,trace=trace,initial=initial,updates=updates,
                policy=out,elapsed=elapsed,setup=start-tic,wall=clock()-tic,master=stamp,lanes=lanes,
                coordinator_cpu=parent,worker_cpu=used,duplicates_skipped=skips,retired=sum(k[0]=='LB' and (v>=5 or stale[k]>=2) for k,v in visits.items()))

    if paired:result['memory']=memory.summary()
    return result

def lane(k):
    assert SEEDS==(360007,420001,480013,540041) and ROOT.name=='confirm'
    seed=SEEDS[k%4];rep=k//4+1
    assert checkpoint(seed,100)[0]['seed']==seed
    for l in range(2):
        mode=MODES[(k+rep+l)%2]
        path=ROOT/f'{mode}_{seed}_{rep}.json.gz'
        if path.exists():continue
        x=solve6(dict(seed=seed,n=100,lam=.5,mode=mode,seconds=300))
        x.update(repeat=rep);save(path,x)
        print(time.strftime('%T'),path.name,len(x['updates']),x['worker_cpu'],x['policy']['gap'],flush=True)
if __name__=='__main__':
    import sys
    if 'run' in sys.argv:
        with ProcessPoolExecutor(8) as pool:list(pool.map(lane,range(8)))
    else:
        x=solve6(dict(seed=196613,n=100,lam=.5,mode='search6',seconds=15))
        print(len(x['updates']),x['worker_cpu'],x['policy']['gap'])
