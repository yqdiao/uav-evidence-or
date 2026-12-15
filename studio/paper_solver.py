"""Full-route, finite MILP master with independent HiGHS scenario workers."""
import sys, math, time, itertools, multiprocessing
from concurrent.futures import ProcessPoolExecutor
from engine import ROOT, BASES, risk

SRC=ROOT/'output/experiment_campaign_20261007/src'
sys.path.insert(0,str(SRC))
from lbbd import solve_master
from p0_benders import (solve_subproblem, canonical_hash, integer_lshaped_cut,
                         independent_check, validate_first_stage, drone_kinds)
from structural_cuts import (coverage_cuts, construct_singleton_recourse,
                             neighborhood_lower_cut, enumerated_neighborhood_bound)
from check_solution import tail_cvar
from model import validate

def instance(points,winds,alpha,lam,battery,p):
    n=len(points)
    return dict(targets=points,bases=BASES,p=p,types=[dict(count=2,battery_wh=battery,air_cost_per_min=1.)],
        speed_ms=15,operating_wind_max_ms=10,reserve=.2,cruise_w=300,service_w=0,service_min=[0]*n,
        turn_min=0,takeoff_min=0,landing_min=0,takeoff_wh=0,landing_wh=0,turn_cost=0,launch_cost=0,
        priority=[1]*n,deadlines_min=[2]*n,energy_cost_per_wh=0,theta=.7,beta_l=1,t_ref=10,c_ref=20,
        alpha=alpha,risk_weight=lam,winds=[dict(scenario_id=f'W{i:03}',east_ms=w['u'],north_ms=w['v'],prob=w['p']) for i,w in enumerate(winds)])

def scenario(payload):
    c,i,z,deadline=payload
    if time.monotonic()>=deadline:return None
    lp=solve_subproblem(c,i,z,True,seconds=max(.01,deadline-time.monotonic()))
    if time.monotonic()>=deadline:return None
    mip=solve_subproblem(c,i,z,False,seconds=max(.01,deadline-time.monotonic()))
    if mip['route_set_status']!='complete' or lp['route_set_status']!='complete':
        raise RuntimeError('restricted routes')
    if mip['status']!='OPTIMAL':return None
    cut=None
    if lp['status']=='OPTIMAL' and lp['absolute_dual_gap']<=1e-7 and lp['objective']<=mip['objective']+1e-7:
        cut=dict(lp['cut'],scenario_id=c['winds'][i]['scenario_id'])
    return i,cut,mip['solution'],mip['best_bound']

def homes(c,z):
    return [next(j for j in range(len(c['bases'])) if z[j,k]) for k in range(len(drone_kinds(c)))]

def unpack(c,w,z,s):
    info=independent_check(c,w,z,s)
    drones=[dict(base=j,arrivals={},sorties=[],finish=0.) for j in homes(c,z)]
    for route in sorted(s['routes'],key=lambda r:r['slot']):
        d=drones[route['drone']]
        for i in route['targets']:d['arrivals'][i]=s['completion_min'][i]
        d['finish']=route['finish_min']
        d['sorties'].append(dict(last=route['targets'][-1],back=d['finish'],
              wh=(d['finish']-route['start_min'])*c['cruise_w']/60))
    return dict(loss=info['loss'],finish=info['finish_min'],late=info['mean_tardiness_min'],
                cost=info['cost'],drones=drones,routes=s['routes'])

def evaluate(c,z,solutions):
    if len(solutions)!=len(c['winds']):raise ValueError('incomplete scenarios')
    plans=[unpack(c,w,z,s) for w,s in zip(c['winds'],solutions)]
    vals=risk(plans,[dict(p=w['prob']) for w in c['winds']],c['alpha'],c['risk_weight'])
    if not math.isclose(vals['cvar'],tail_cvar([p['loss'] for p in plans],[w['prob'] for w in c['winds']],c['alpha']),abs_tol=1e-7):
        raise ArithmeticError('tail mismatch')
    return dict(z=homes(c,z),plans=plans,**vals)

def solve(c,seconds=45,workers=2):
    start=time.monotonic()
    deadline=start+seconds
    validate(c)
    if any(c[k]!=0 for k in ['turn_min','takeoff_min','landing_min','takeoff_wh','landing_wh','turn_cost','launch_cost']) or any(c['service_min']):
        raise ValueError('requires zero operations')
    if c['operating_wind_max_ms']>=c['speed_ms'] or any(math.hypot(w['east_ms'],w['north_ms'])>c['operating_wind_max_ms']+1e-9 for w in c['winds']):
        raise ValueError('wind domain')
    if len(c['targets'])>5 or len(c['bases'])**len(drone_kinds(c))>10000:raise ValueError('route or pattern guard')
    patterns=[]
    for assignment in itertools.product(range(len(c['bases'])),repeat=len(drone_kinds(c))):
        raw=[int(j==a) for j in range(len(c['bases'])) for a in assignment]
        try:patterns.append(validate_first_stage(c,raw))
        except ValueError:continue
    cuts=[cut for w in c['winds'] for cut in coverage_cuts(c,w,w['scenario_id'])]
    lb=0.; best=None; trace=[]; visited=set(); status='TIME_LIMIT'
    tol=1e-6
    with ProcessPoolExecutor(max_workers=workers,mp_context=multiprocessing.get_context('spawn')) as pool:
        while time.monotonic()<deadline:
            m=solve_master(c,cuts,seconds=max(.01,deadline-time.monotonic()))
            if m['status']=='INFEASIBLE':
                if best:raise ArithmeticError('master contradicts incumbent')
                status='INFEASIBLE';break
            if m['status']!='OPTIMAL':
                if m.get('best_bound') is not None and math.isfinite(m['best_bound']):
                    lb=max(lb,m['best_bound'])
                if m['status']!='FEASIBLE_LIMIT':status='NUMERICAL_LIMIT'
                break
            lb=max(lb,m['best_bound'])
            if best and lb>best['value']+tol:raise ArithmeticError('invalid lower bound')
            if best and best['value']-lb<=tol:
                status='OPTIMAL_TOL';break
            z=validate_first_stage(c,m['z'])
            key=tuple(m['z'])
            if key in visited:
                status='NUMERICAL_LIMIT';break
            visited.add(key)
            baseline=evaluate(c,z,[construct_singleton_recourse(c,w,z) for w in c['winds']])
            if not best or baseline['value']<best['value']:best=baseline
            line=dict(z=homes(c,z),lb=lb,ub=best['value'],cut='singleton',iteration=len(trace)+1)
            trace.append(line)
            results=list(pool.map(scenario,[(c,i,key,deadline) for i in range(len(c['winds']))]))
            if None in results:
                if time.monotonic()<deadline:status='SUBPROBLEM_LIMIT'
                break
            if [r[0] for r in results]!=list(range(len(c['winds']))):raise ValueError('scenario identity')
            trial=evaluate(c,z,[r[2] for r in results])
            if trial['value']<best['value']:best=trial
            line.update(ub=best['value'],losses=[p['loss'] for p in trial['plans']],cut='LP + integer + neighborhood')
            for i,lp,sol,bound in results:
                w=c['winds'][i]
                if lp:cuts.append(lp)
                q=max(0.,min(bound,sol['loss'])-1e-9)
                cuts.append(dict(integer_lshaped_cut(q,0,z),scenario_id=w['scenario_id']))
                neighborhood=enumerated_neighborhood_bound(c,w,z,1,patterns)
                cuts.append(neighborhood_lower_cut(z,1,neighborhood['lower_bound'],scenario_id=w['scenario_id'],scenario_index=i))
    ub=best['value'] if best else None
    gap=ub-lb if best else None
    if best and lb>ub+tol:raise ArithmeticError('inconsistent bounds')
    if best and gap<0:status='BOUND_CONFLICT'
    elif best and gap<=tol:status='OPTIMAL_TOL'
    cert=dict(status=status,lb=lb if status!='INFEASIBLE' else None,ub=ub,gap=gap,
            relative_gap=gap/abs(ub) if ub else None,abs_tol=tol,seconds=time.monotonic()-start,
            workers=workers,instance_sha256=canonical_hash(c),scenarios=len(c['winds']),
            verified_scenarios=len(best['plans']) if best else 0,patterns=len(patterns),cuts=len(cuts))
    return dict(points=c['targets'],bases=c['bases'],best=best,trace=trace,certificate=cert,instance=c,cuts=cuts)
