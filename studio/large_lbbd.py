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
