"""LBBD with parallel duty pricing. Only global recourse LOWER bounds generate cuts."""
import itertools, time, multiprocessing
from concurrent.futures import ProcessPoolExecutor
import campaign, engine, paper_solver, pricing
from p0_benders import validate_first_stage, integer_lshaped_cut, no_good_cut, canonical_hash
from lbbd import solve_master

def decompose(c,pool,options,alpha,lam,battery):
    start=time.monotonic()
    cuts=[cut for w in c['winds'] for cut in paper_solver.coverage_cuts(c,w,w['scenario_id'])]
    seen=set();best=None;trace=[];lb=0.;tol=1e-6
    winds=[dict(u=w['east_ms'],v=w['north_ms'],p=w['prob']) for w in c['winds']]
    for _ in range(4):
        m=solve_master(c,cuts,seconds=15)
        if m['status']=='INFEASIBLE':
            if best:raise ArithmeticError('inconsistent feasibility')
            return dict(status='INFEASIBLE',trace=trace,cuts=cuts,lb=None,ub=None)
        if m['status']!='OPTIMAL':raise RuntimeError('master limit')
        lb=max(lb,m['best_bound'])
        if best and best['value']-lb<=tol:break
        z=tuple(sorted(paper_solver.homes(c,validate_first_stage(c,m['z']))))
        if z in seen:
            rest=[p for p in itertools.combinations(range(3),2) if p not in seen]
            if not rest:break
            z=rest[0]
        seen.add(z)
        rows=campaign.records(pool,c['targets'],z,winds,options,battery)
        good=all(r['status']!='INFEASIBLE' for r in rows)
        # Homogeneous aircraft permit the same bound after relabeling.
        for assignment in itertools.permutations(z):
            zz=validate_first_stage(c,[int(j==a) for j in range(3) for a in assignment])
            if not good:cuts.append(no_good_cut(zz));continue
            for w,r in zip(c['winds'],rows):
                cuts.append(dict(integer_lshaped_cut(max(0,r['lb']-1.e-9),0,zz),scenario_id=w['scenario_id']))
        if good:
            plans=[r['plan'] for r in rows]
            val=engine.risk(plans,winds,alpha,lam)
            if not best or val['value']<best['value']:best=dict(z=z,plans=plans,**val)
        trace.append(dict(z=z,cut='duty lower bound' if good else 'no-good',lb=lb,ub=best and best['value'],
            stats=campaign.condense(rows,z).get('stats')))
    ub=best and best['value']
    if ub is None or lb>ub+tol:raise ArithmeticError('bounds')
    return dict(best=best,lb=lb,ub=ub,gap=ub-lb,trace=trace,cuts=cuts,seconds=time.monotonic()-start,
        instance_sha256=canonical_hash(c),status='OPTIMAL_TOL' if ub-lb<=tol else 'FEASIBLE_LIMIT')

def solve(points,winds,alpha=.9,lam=.5,battery=90,workers=2,options=None):
    c=paper_solver.instance(points,winds,alpha,lam,battery,2)
    paper_solver.validate(c)
    with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        return decompose(c,pool,options or campaign.OPTIONS,alpha,lam,battery)

def solve_fleet(instance, *, workers=4, alpha=.9, lam=.5, radius=0., mode='auto',
                full=True, limit=None, polish=6, extended=None, executor=None, log=False, advanced=None):
    """Heterogeneous counterpart of solve. Supply one common fleet, not one per site."""
    from contextlib import nullcontext
    import parallel_fleet as pf
    from polish_master import strengthen
    from mixed_master import Master,score
    if not 1<=workers<=16 or (limit is not None and limit<1) or polish<0:
        raise ValueError('invalid work budget')
    if advanced is not None and (advanced not in ('quick','full') or not polish or extended is False
            or instance['n'] not in (20,30,50,100) or instance['kinds']!=[0,0,1]):
        raise ValueError('select quick/full with polishing enabled on the AAB study grid')
    if mode=='exact' and instance['n']>11:raise ValueError('use limited for large instances')
    with (pf.pool(workers) if executor is None else nullcontext(executor)) as pool:
        x=pf.solve(instance,pool,lam,alpha,radius,mode,full,limit,log)
        if not polish or x['mode']=='exact' or x['result'] is None:return x
        m=Master(instance['kinds'],instance['capacity'],[w['p'] for w in instance['winds']],alpha,lam,radius)
        batches={b[0]['i']:b for b in x['batches']}
        for i,b in batches.items():m.apply(i,b)
        x['extra']=[];seen=set()
        for _ in range(polish):
            s=m.optimize()
            if s['best'] is None or s['ub']-s['lb']<=1e-6:break
            candidates=sorted(m.upper,key=lambda i:score(m.theta[i],m.p,*m.risk)['value'])
            order=([s['master']] if not seen else [])+[s['best']]+candidates
            i=next((k for k in order if k in m.upper and k not in seen),None)
            if i is None:break
            seen.add(i)
            tic=time.monotonic()
            rows=list(pool.map(strengthen,[(instance,x['homes'][i],i,r) for r in batches[i]]))
            m.refine(i,rows)
            x['extra'].append(dict(i=i,rows=rows,before=s,seconds=time.monotonic()-tic))
        if extended or (extended is None and instance['n'] in (20,30,50,100) and instance['kinds']==[0,0,1]):
            from chain import continue_master
            continue_master(x,m,pool)
            if advanced:
                from advanced_master import improve_master
                improve_master(x,m,pool,advanced)
            x['seconds']+=sum(t['seconds'] for t in x['passes'])
        x['first_result']=x['result']
        x['final']=m.milp()
        x['result']=m.optimize()
        x['seconds']+=sum(b['seconds'] for b in x['extra'])
        if x['result']['ub'] is not None and x['result']['ub']-x['result']['lb']<=1e-6:x['status']='OPTIMAL_TOL'
        return x

def solve_cooperative(instance,batches,pool,seconds,mode='risk',lam=.5,emit=lambda event:None,**kwargs):
    """Continue the complete scenario batches of solve_fleet, before polishing."""
    from cooperative import search
    return search(instance,batches,pool,seconds,mode,lam,emit,**kwargs)
