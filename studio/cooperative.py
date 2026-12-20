"""Online, budgeted continuation of the AAB parallel LBBD master."""
import json, math, time, hashlib, collections
from pathlib import Path
from concurrent.futures import wait
import parallel_fleet as pf
from mixed_master import Master, score
from paper6_long import SEEDS, SIZES, OUT, read
from boost import stabilize
from transfer import transfer
from exchange import move, engine
from map_archive import policy

LAYOUT6=(360007,420001,480013,540041)
V4=('base4','control4','price4','joint4')
LAYOUT4=(196613,224737,262147,299993)
MODES=("ref6","search6","repair5",)+V4+('fixed','adaptive','risk','plain2','tail2','dynamic2','joint2','stage3','price3','both3')
INTERACTIVE_MODES=('dual',)+MODES
INTERACTIVE_SECONDS=(4,15,60,120)
INTERACTIVE_SEARCH_CAP=max(INTERACTIVE_SECONDS)-1  # reserve final replay time
NEW_SEEDS=(104729,130363,155921)
def checkpoint(seed,n):
    if (seed in NEW_SEEDS and n in SIZES) or (seed in (*LAYOUT4,*LAYOUT6) and n==100):
        f=Path(__file__).parent/'phase'/f'base_{seed}_{n}.json.gz'
        if seed in LAYOUT4:f=Path(__file__).parent/'adaptive'/f'base_{seed}.json.gz'
        if seed in LAYOUT6:f=Path(__file__).parent/"confirm"/f"base_{seed}.json.gz"
        x=read(f)
        if x['sha']!=pf.canonical_hash(x['instance']) or (x['instance']['seed'],x['instance']['n'])!=(seed,n):raise ValueError('identity')
        return x['instance'],x['batches'],f.name,hashlib.sha256(f.read_bytes()).hexdigest()
    if n not in SIZES or seed not in (*SEEDS,*pf.run.SEEDS):raise ValueError('unknown case')
    file=OUT/f'long_{seed}_{n}.json.gz' if seed in SEEDS else pf.OUT/f'f1_{seed}_{n}.json'
    x=read(file) if seed in SEEDS else json.loads(file.read_bytes())
    c=x['instance']
    if (c['seed'],c['n'],c['kinds'],len(c['winds']))!=(seed,n,[0,0,1],30) or pf.canonical_hash(c)!=x['sha']:
        raise ValueError('instance mismatch')
    return c,x['batches'],file.name,hashlib.sha256(file.read_bytes()).hexdigest()

def tail(loss,p,alpha):
    q=[0.]*len(p)
    remaining=1.
    for o in sorted(range(len(p)),key=lambda o:-loss[o]):
        q[o]=min(remaining,p[o]/(1-alpha))
        remaining-=q[o]
        if remaining<=0:break
    return q

def warm():
    pf.bf.compiler('labels')
    engine()

def task(job):
    c,z,role,o,seq,low,u,records,*extra=job
    start=time.monotonic()
    if role=='LB':
        args=c['pts'],c['bases'],z,c['kinds'],c['winds'][o]
        cap=min(80000,3000*(1+seq)**2)
        history=extra[0] if extra else None
        if history is not None:
            cap=min(240000,6000*(1+seq)**2)
        r=stabilize(args,u,records[o]['plan'],low,6,cap,history=history)
        r['budget']=cap
    else:
        r=transfer((c,z,records,o))
        source=r['source']
        r=move((c,z,r,seq,16 if c['n']<=30 else 5))
        r['source']=source
    r['seconds']=time.monotonic()-start
    return r

def search(c,batches,pool,seconds,mode='risk',lam=.5,emit=lambda x:None,max_rounds=None,hard_stop=None):
    pf.validate(c)
    if mode not in MODES or lam not in (0.,.5) or not 0<seconds<=300:raise ValueError('settings')
    p=[w['p'] for w in c['winds']]
    m=Master(c['kinds'],c['capacity'],p,.9,lam)
    plans={};duals={}
    for batch in batches:
        i=batch[0]['i']
        if [(r['i'],r['o']) for r in batch]!=[(i,o) for o in range(len(p))]:raise ValueError('scenario order')
        m.apply(i,batch)
        if i not in m.upper:continue
        for o,r in enumerate(batch):
            val=pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],r['plan'])
            if abs(val-r['ub'])>1e-7:raise ArithmeticError('initial route')
            plans[i,o]=r['plan'];duals[i,o]=r['affine']['dual']
    if len(m.visited)!=len(m.homes) or not m.upper:raise ValueError('complete feasible checkpoint required')
    s=m.optimize()
    initial=s.copy()
    counts=collections.Counter()
    rates=dict(LB=0.,UB=0.)
    v2=mode.endswith(('2','3'))
    staged=mode in ('stage3','both3')
    strong=mode in ('price3','both3')
    pools={}
    durations={}
    log=[];proof=[]
    def point(elapsed,jobs):
        item=dict(t=elapsed,lb=s['lb'],ub=s['ub'],gap=max(0,s['ub']-s['lb'])/max(s['ub'],1e-12),
                  best=m.homes[s['best']],rates=rates.copy(),jobs=jobs)
        log.append(item)
        emit(dict(type='step',**item))
    point(0,[])
    start=time.monotonic()
    deadline=start+seconds
    if hard_stop is not None:deadline=min(deadline,hard_stop)
    while time.monotonic()<deadline and s['ub']-s['lb']>1e-6:
        turn=len(log)-1
        if max_rounds is not None and turn>=max_rounds:break
        # One guaranteed slot per side. Two marginal slots follow recent verified gains.
        favored='LB' if rates['LB']>rates['UB'] else 'UB'
        split=2 if mode in ('fixed','plain2','tail2') or turn==0 or rates['LB']==rates['UB'] else (3 if favored=='LB' else 1)
        phase='feedback'
        if staged:
            frac=(time.monotonic()-start)/seconds
            if frac<.15:
                split=1;phase='routes'
            elif frac>=.50:
                split=3;phase='pricing'
        jobs=[];payload=[]
        for role,size in [('LB',split),('UB',4-split)]:
            i=s['master'] if role=='LB' else s['best']
            q=tail(m.upper[i],p,.9)
            if v2:
                # Side-specific tail subgradient, shrunk to limit concentration.
                q=tail(m.theta[i] if role=='LB' else m.upper[i],p,.9)
            weights=[p[o]+(lam*.25*q[o] if mode in ('tail2','joint2','stage3','price3','both3') else 0.) for o in range(len(p))]
            records=[dict(plan=plans[i,o],ub=m.upper[i][o]) for o in range(len(p))]
            pri=[(p[o]+(lam*q[o] if mode=='risk' else 0))*max(0,m.upper[i][o]-m.theta[i,o]) for o in range(len(p))]
            if v2:
                pri=[weights[o]*max(0,m.upper[i][o]-m.theta[i,o])/max(.002,durations.get((role,i,o),.01))**.5 for o in range(len(p))]
            active=[o for o in range(len(p)) if m.upper[i][o]-m.theta[i,o]>1e-7]
            def rank(o):
                hits=counts[role,i,o]
                if mode=='fixed':return hits,o
                if turn%5==4:return hits,-pri[o]
                return -pri[o]/(1+hits),hits
            for o in sorted(active,key=rank)[:size]:
                seq=counts[role,i,o];counts[role,i,o]+=1
                jobs.append(dict(role=role,phase=phase,i=i,o=o,z=m.homes[i],q=q[o],priority=pri[o],visit=seq))
                payload.append((c,m.homes[i],role,o,seq,float(m.theta[i,o]),duals[i,o],records,pools.get((i,o),[]) if strong else None))
        if not jobs:break
        emit(dict(type='dispatch',jobs=jobs,t=time.monotonic()-start))
        futures=[pool.submit(task,a) for a in payload]
        _,late=wait(futures,timeout=max(0,deadline-time.monotonic()))
        if late or time.monotonic()>deadline:
            for f in futures:f.cancel()
            break
        changed={};updates=[]
        for job,future in zip(jobs,futures):
            r=future.result();i=job['i'];o=job['o']
            if i not in changed:
                changed[i]=[dict(o=j,lb=float(m.theta[i,j]),ub=m.upper[i][j]) for j in range(len(p))]
            row=changed[i][o]
            if job['role']=='LB':
                if 'pool' in r:pools[i,o]=r.pop('pool')
                row['lb']=max(row['lb'],r['lb'])
                if r['witness']:duals[i,o]=r['witness']['dual']
                job['gain']=max(0,row['lb']-float(m.theta[i,o])-1e-9)
            else:
                val=pf.bp.verify(c['pts'],c['bases'],m.homes[i],c['kinds'],c['winds'][o],r['plan'])
                if abs(val-r['ub'])>1e-7:raise ArithmeticError('candidate route')
                if val<row['ub']:row['ub']=val;plans[i,o]=r['plan']
                job['gain']=m.upper[i][o]-row['ub']
            job['seconds']=r['seconds']
            durations[job['role'],i,o]=r['seconds']
            updates.append(r)
        for i,rows in changed.items():m.refine(i,rows)
        old=s;s=m.optimize()
        if s['lb']<old['lb']-1e-8 or s['ub']>old['ub']+1e-8:raise ArithmeticError('regression')
        for role,delta in [('LB',s['lb']-old['lb']),('UB',old['ub']-s['ub'])]:
            group=[j for j in jobs if j['role']==role]
            effort=sum(j['seconds'] for j in group)
            reward=max(0,delta)+.1*sum(p[j['o']]*j['gain'] for j in group)
            if v2:
                reward=max(0,delta)+.1*sum((p[j['o']]+(.25*lam*j['q'] if mode in ('joint2','tail2','stage3','price3','both3') else 0))*j['gain'] for j in group)
            rates[role]=.7*rates[role]+.3*reward/max(.001,effort)
        proof.append(updates)
        point(time.monotonic()-start,jobs)
    elapsed=time.monotonic()-start
    stamp=m.milp()
    result=policy(m,plans,c,lam)
    return dict(sha=pf.canonical_hash(c),seed=c['seed'],n=c['n'],mode=mode,alpha=.9,lam=lam,
                initial=initial,limit=seconds,elapsed=elapsed,trace=log,updates=proof,master=stamp,
                policy=result,status='OPTIMAL_TOL' if s['ub']-s['lb']<=1e-6 else 'BOUNDED')

def run(args,emit):
    if (type(args.get('seconds')) is not int or args['seconds'] not in INTERACTIVE_SECONDS
            or args.get('mode') not in INTERACTIVE_MODES):
        raise ValueError('invalid interactive mode or time limit')
    if args['mode'] in ('dual','ref6','search6'):
        from confirm_search import solve6
        return solve6(args,emit,2,interactive=True)
    if args['mode'] in (*V4,'repair5'):
        from anytime import solve
        return solve(args,emit,2,deadline=time.monotonic()+INTERACTIVE_SEARCH_CAP)
    import large_lbbd
    tic=time.monotonic()
    c,b,name,digest=checkpoint(args['seed'],args['n'])
    emit(dict(type='loading',sha=pf.canonical_hash(c)))
    with pf.pool(4) as pool:
        list(pool.map(warm_job,range(4)))
        available=INTERACTIVE_SEARCH_CAP-(time.monotonic()-tic)
        if available<=0:raise TimeoutError('interactive preparation timeout')
        out=large_lbbd.solve_cooperative(c,b,pool,min(args['seconds'],available),args['mode'],args['lam'],emit,
                                         hard_stop=tic+INTERACTIVE_SEARCH_CAP)
    out.update(checkpoint=name,checksum=digest,wall=time.monotonic()-tic)
    return out

def warm_job(_):warm()
