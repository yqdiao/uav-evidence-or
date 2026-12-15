"""Solver-neutral full-recourse elementary-route MILP. Units: metre/minute/W/Wh.

DFS is exact unless a route cap is explicitly set. Capped route sets produce
restricted-master bounds, NEVER global lower bounds for the full model.
"""
import argparse
import hashlib
import json
import math
import os
import time
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

ROUTE_DEADLINE = math.inf


def check_route_deadline():
    if time.perf_counter() >= ROUTE_DEADLINE:
        raise TimeoutError("global deadline during route preprocessing")


def validate(c):
    m = len(c['targets'])
    assert m > 0 and 1 <= c['p'] <= len(c['bases'])
    assert len(c['service_min']) == len(c['deadlines_min']) == len(c['priority']) == m
    assert all(x > 0 for x in c['priority']) and all(x >= 0 for x in c['service_min'])
    # The manuscript allows tasks already overdue at the common flight origin.
    assert all(math.isfinite(x) for x in c['deadlines_min'])
    assert 0 < c['theta'] < 1 and 0 <= c['alpha'] < 1
    assert c['risk_weight'] >= 0 and c['beta_l'] > 0
    assert c['t_ref'] > 0 and c['c_ref'] > 0 and c['turn_min'] >= 0
    assert 0 <= c['reserve'] < 1 and c['speed_ms'] > 0
    assert c['cruise_w'] > 0 and c['service_w'] >= 0
    assert all(c[k] >= 0 for k in ['energy_cost_per_wh', 'launch_cost', 'turn_cost',
                                  'takeoff_min', 'landing_min', 'takeoff_wh', 'landing_wh'])
    assert all(t['battery_wh'] > 0 and t['air_cost_per_min'] >= 0 and
               isinstance(t['count'], int) and t['count'] >= 0 for t in c['types'])
    assert all(w['prob'] > 0 for w in c['winds'])
    assert abs(sum(w['prob'] for w in c['winds']) - 1) < 1e-10


def arc(a, b, w, c):
    dx, dy = b[0]-a[0], b[1]-a[1]
    d = math.hypot(dx, dy)
    if d == 0:
        return 0.0
    along = (dx*w['east_ms'] + dy*w['north_ms']) / d
    cross2 = max(0.0, w['east_ms']**2 + w['north_ms']**2 - along**2)
    if cross2 > c['speed_ms']**2:
        return math.inf
    g = math.sqrt(c['speed_ms']**2-cross2) + along
    return d/(60*g) if g > 1e-10 else math.inf


def generate_routes(c, j, h, w, cap=None):
    """Bitmask resource-pruned DFS, cached arc times; no assumed sortie limit.

    All elementary sequences are explored. Prune only already-spent energy:
    an infeasible immediate return alone is NOT a reason to prune extensions.
    """
    check_route_deadline()
    start = time.perf_counter()
    if math.hypot(w['east_ms'], w['north_ms']) > c['operating_wind_max_ms'] + 1e-10:
        return [], dict(complete=True, nodes=0, routes=0, reason='outside_operating_domain')
    pts = c['targets'] + [c['bases'][j]]
    n, home = len(c['targets']), len(c['targets'])
    tt = [[arc(a, b, w, c) for b in pts] for a in pts]
    budget = (1-c['reserve'])*c['types'][h]['battery_wh']
    routes, nodes, complete = [], 0, True
    if cap is not None and cap < 1:
        raise ValueError('route cap must be positive')
    # Seed all feasible single-target routes before capped depth-first search.
    # The safety cap is soft only for these seeds, preventing avoidable loss of
    # target coverage solely because DFS first explored one long branch.
    seeded = set()
    for i in range(n):
        dt,back=tt[home][i],tt[i][home]
        energy=(c['takeoff_wh']+c['landing_wh']+c['cruise_w']*(dt+back)/60+
                c['service_w']*c['service_min'][i]/60)
        if math.isfinite(dt+back) and energy<=budget+1e-9:
            offset=c['takeoff_min']+dt+c['service_min'][i]
            duration=offset+back+c['landing_min']
            fee=c['energy_cost_per_wh']*energy+c['types'][h]['air_cost_per_min']*duration+c['launch_cost']
            routes.append(dict(home=j,kind=h,seq=[i],duration=duration,energy=energy,offsets={i:offset},fee=fee))
            seeded.add((i,))

    def visit(last, seq, mask, elapsed, energy, offsets):
        nonlocal nodes, complete
        if nodes % 128 == 0:
            check_route_deadline()
        if not complete:
            return
        nodes += 1
        if seq:
            back = tt[last][home]
            total_e = energy + c['cruise_w']*back/60 + c['landing_wh']
            if math.isfinite(back) and total_e <= budget + 1e-9 and seq not in seeded:
                dur = elapsed+back+c['landing_min']
                fee = (c['energy_cost_per_wh']*total_e +
                       c['types'][h]['air_cost_per_min']*dur + c['launch_cost'])
                routes.append(dict(home=j, kind=h, seq=list(seq), duration=dur,
                                   energy=total_e, offsets=dict(offsets), fee=fee))
                if cap is not None and len(routes) >= cap:
                    complete = False
                    return
        for i in range(n):
            if mask & (1 << i) or not math.isfinite(tt[last][i]):
                continue
            en = energy + c['cruise_w']*tt[last][i]/60 + c['service_w']*c['service_min'][i]/60
            if en + c['landing_wh'] > budget + 1e-9:
                continue
            dt = elapsed + tt[last][i]+c['service_min'][i]
            visit(i, seq+(i,), mask | (1 << i), dt, en, {**offsets, i: dt})

    if cap is not None and len(routes)>=cap:
        complete=False
    else:
        visit(home, (), 0, c['takeoff_min'], c['takeoff_wh'], {})
    return routes, dict(complete=complete, nodes=nodes, routes=len(routes),
                        seconds=time.perf_counter()-start)


class LinearModel:
    def __init__(self):
        self.names, self.lb, self.ub, self.integer, self.cost = [], [], [], [], []
        self.rows, self.row_lb, self.row_ub = [], [], []

    def var(self, name, lb=0, ub=math.inf, integer=0, cost=0):
        idx = len(self.names)
        self.names.append(name); self.lb.append(lb); self.ub.append(ub)
        self.integer.append(integer); self.cost.append(cost)
        return idx

    def row(self, terms, lb=-math.inf, ub=math.inf):
        out = {}
        for idx, coef in terms:
            out[idx] = out.get(idx, 0)+coef
        self.rows.append({idx: v for idx, v in out.items() if v})
        self.row_lb.append(lb); self.row_ub.append(ub)

    def matrix(self):
        ii, jj, vv = [], [], []
        for r, row in enumerate(self.rows):
            for k, v in row.items():
                ii.append(r); jj.append(k); vv.append(v)
        return coo_matrix((vv, (ii, jj)), shape=(len(self.rows), len(self.names))).tocsc()

    def write_lp(self, path):
        def expr(row):
            return ' '.join(f'{v:+.17g} {self.names[k]}' for k, v in row.items() if v) or f'0 {self.names[0]}'
        lines = ['Minimize', ' obj: '+expr(dict(enumerate(self.cost))), 'Subject To']
        for r, row in enumerate(self.rows):
            lo, hi = self.row_lb[r], self.row_ub[r]
            if lo == hi:
                lines.append(f' c{r}: {expr(row)} = {lo:.17g}')
            else:
                if math.isfinite(lo): lines.append(f' c{r}l: {expr(row)} >= {lo:.17g}')
                if math.isfinite(hi): lines.append(f' c{r}u: {expr(row)} <= {hi:.17g}')
        lines.append('Bounds')
        for name, lo, hi in zip(self.names, self.lb, self.ub):
            if math.isfinite(hi): lines.append(f' {lo:.17g} <= {name} <= {hi:.17g}')
            elif math.isfinite(lo): lines.append(f' {name} >= {lo:.17g}')
            else: lines.append(f' {name} free')
        lines += ['Binary'] + [' '+n for n, v in zip(self.names, self.integer) if v] + ['End']
        path.write_text('\n'.join(lines)+'\n', encoding='ascii')


def build(c, cap=None):
    validate(c)
    b, n = len(c['bases']), len(c['targets'])
    kinds = [h for h, typ in enumerate(c['types']) for _ in range(typ['count'])]
    model = LinearModel()
    y = [model.var(f'y_{j}', ub=1, integer=1) for j in range(b)]
    z = {(j,k): model.var(f'z_{j}_{k}', ub=1, integer=1) for j in range(b) for k in range(len(kinds))}
    model.row([(v,1) for v in y], c['p'], c['p'])
    for k in range(len(kinds)):
        model.row([(z[j,k],1) for j in range(b)], 1, 1)
    for j in range(b):
        for h, typ in enumerate(c['types']):
            terms = [(z[j,k],1) for k in range(len(kinds)) if kinds[k] == h]
            model.row(terms+[(y[j],-1)], lb=0)
            model.row(terms+[(y[j],-typ['count'])], ub=0)
    eta = model.var('eta', lb=-math.inf, cost=c['risk_weight'])
    meta = dict(y=y, z=z, kinds=kinds, scenarios=[], generation=[], complete=True)
    for o, wind in enumerate(c['winds']):
        by_h = {h: [] for h in range(len(c['types']))}
        for h in by_h:
            for j in range(b):
                qs, stats = generate_routes(c,j,h,wind,cap)
                by_h[h].extend(qs)
                meta['generation'].append(dict(scenario=o, home=j, kind=h, **stats))
                meta['complete'] &= stats['complete']
        pts = c['targets']+c['bases']
        times = [arc(a,bb,wind,c) for a in pts for bb in pts]
        tmax = max((t for t in times if math.isfinite(t)), default=0)
        U = 2*n*tmax+sum(c['service_min'])+n*(c['takeoff_min']+c['landing_min'])+(n-1)*c['turn_min']
        T = model.var(f'T_{o}', ub=U)
        loss = model.var(f'ell_{o}', cost=wind['prob'])
        xi = model.var(f'xi_{o}', cost=c['risk_weight']*wind['prob']/(1-c['alpha']))
        model.row([(xi,1),(loss,-1),(eta,1)],lb=0)
        cover, comp = [[] for _ in range(n)], [[] for _ in range(n)]
        cost_terms, xs, timelines = [], [], []
        for k,h in enumerate(kinds):
            prevF = prevu = None
            for r in range(n):
                u = model.var(f'u_{o}_{k}_{r}',ub=1,integer=1)
                S = model.var(f'S_{o}_{k}_{r}',ub=U)
                F = model.var(f'F_{o}_{k}_{r}',ub=U)
                eq, duration = [(u,-1)], [(F,1),(S,-1)]
                if r == 0:
                    model.row([(S,1)],0,0)
                else:
                    model.row([(u,1),(prevu,-1)],ub=0)
                    model.row([(S,1),(prevF,-1),(u,-c['turn_min'])],0,0)
                    cost_terms.append((u,c['turn_cost']))
                for qi,q in enumerate(by_h[h]):
                    x = model.var(f'x_{o}_{k}_{r}_{qi}',ub=1,integer=1)
                    v = model.var(f'v_{o}_{k}_{r}_{qi}',ub=U)
                    eq.append((x,1)); duration.append((x,-q['duration']))
                    model.row([(x,1),(z[q['home'],k],-1)],ub=0)
                    model.row([(v,1),(x,-U)],ub=0)
                    model.row([(v,1),(S,-1)],ub=0)
                    model.row([(v,1),(S,-1),(x,-U)],lb=-U)
                    cost_terms.append((x,q['fee']))
                    xs.append(dict(x=x,v=v,k=k,r=r,q=q,S=S,F=F))
                    for i in q['seq']:
                        cover[i].append((x,1))
                        comp[i] += [(v,1),(x,q['offsets'][i])]
                model.row(eq,0,0); model.row(duration,0,0)
                timelines.append(dict(k=k,r=r,u=u,S=S,F=F))
                prevF, prevu = F,u
            model.row([(T,1),(prevF,-1)],lb=0)
        Ls, Cs = [], []
        for i in range(n):
            model.row(cover[i],1,1)
            C = model.var(f'C_{o}_{i}',ub=U)
            L = model.var(f'L_{o}_{i}',ub=max(0.0,U-c['deadlines_min'][i]))
            model.row([(C,1)]+[(v,-a) for v,a in comp[i]],0,0)
            model.row([(L,1),(C,-1)],lb=-c['deadlines_min'][i])
            Cs.append(C); Ls.append(L)
        terms = [(loss,1),(T,-c['theta']/c['t_ref'])]
        terms += [(L,-c['theta']*c['beta_l']*c['priority'][i]/(c['t_ref']*sum(c['priority']))) for i,L in enumerate(Ls)]
        terms += [(v,-(1-c['theta'])*a/c['c_ref']) for v,a in cost_terms]
        model.row(terms,0,0)
        meta['scenarios'].append(dict(xs=xs,timelines=timelines,U=U,T=T,C=Cs,L=Ls,loss=loss,xi=xi))
    return model, meta


def solve_highs(model, seconds=120):
    t = time.perf_counter()
    res = milp(np.array(model.cost), integrality=np.array(model.integer),
               bounds=Bounds(model.lb,model.ub),
               constraints=LinearConstraint(model.matrix(),model.row_lb,model.row_ub),
               options=dict(time_limit=seconds,mip_rel_gap=0,threads=1,disp=False))
    return dict(solver='HiGHS via scipy.milp',status=int(res.status),message=res.message,
                optimal=res.status==0,infeasible=res.status==2,objective=res.fun,
                bound=getattr(res,'mip_dual_bound',None),gap=getattr(res,'mip_gap',None),
                seconds=time.perf_counter()-t,x=None if res.x is None else res.x.tolist())


def solve_copt(model, output, seconds=120):
    import coptpy as cp
    t = time.perf_counter()
    env = cp.Envr()
    m = env.createModel('multistop_full_recourse')
    # Native COPT logger has an ANSI-path issue on this Windows installation.
    # An ASCII relative path avoids the Chinese workspace component.
    m.setLogFile(os.path.relpath(output/'copt.log'))
    m.setParam(cp.COPT.Param.TimeLimit,seconds)
    m.setParam(cp.COPT.Param.RelGap,0)
    m.setParam(cp.COPT.Param.Threads,1)
    m.setParam(cp.COPT.Param.IntTol,1e-9)
    m.setParam(cp.COPT.Param.FeasTol,1e-8)
    m.setParam(cp.COPT.Param.AbsGap,1e-9)
    # Same solver-neutral matrix, separate native model construction.
    vs = [m.addVar(lb=lo if math.isfinite(lo) else -cp.COPT.INFINITY,
                   ub=hi if math.isfinite(hi) else cp.COPT.INFINITY,
                   vtype=cp.COPT.BINARY if it else cp.COPT.CONTINUOUS,name=name)
          for name,lo,hi,it in zip(model.names,model.lb,model.ub,model.integer)]
    for row,lo,hi in zip(model.rows,model.row_lb,model.row_ub):
        expr = cp.quicksum(a*vs[idx] for idx,a in row.items())
        if lo == hi: m.addConstr(expr == lo)
        else:
            if math.isfinite(lo): m.addConstr(expr >= lo)
            if math.isfinite(hi): m.addConstr(expr <= hi)
    m.setObjective(cp.quicksum(a*v for a,v in zip(model.cost,vs)),cp.COPT.MINIMIZE)
    m.solve()
    has = bool(m.getAttr(cp.COPT.Attr.HasMipSol))
    status = m.status
    import importlib.metadata
    return dict(solver='COPT',version=importlib.metadata.version('coptpy'),status=status,
                optimal=status==cp.COPT.OPTIMAL,infeasible=status==cp.COPT.INFEASIBLE,
                objective=m.objval if has else None,
                bound=m.getAttr(cp.COPT.Attr.BestBnd) if has else None,
                gap=m.getAttr(cp.COPT.Attr.BestGap) if has else None,
                seconds=time.perf_counter()-t,x=[v.x for v in vs] if has else None)


def decode(c, meta, result):
    x = result['x']
    if x is None: return None
    return dict(selected_bases=[j for j,v in enumerate(meta['y']) if x[v]>.5],
                home=[next(j for j in range(len(c['bases'])) if x[meta['z'][j,k]]>.5) for k in range(len(meta['kinds']))],
                scenarios=[dict(routes=[dict(drone=e['k'],slot=e['r'],home=e['q']['home'],
                                             targets=e['q']['seq'],start_min=x[e['S']],
                                             finish_min=x[e['F']]) for e in s['xs'] if x[e['x']]>.5],
                                completion_min=[x[v] for v in s['C']],
                                tardiness_min=[x[v] for v in s['L']],finish_min=x[s['T']],loss=x[s['loss']])
                           for s in meta['scenarios']], objective=result['objective'])


def run(c, folder, solver, seconds=120, cap=None):
    from check_solution import check
    folder = Path(folder); folder.mkdir(parents=True,exist_ok=True)
    (folder/'instance.json').write_text(json.dumps(c,indent=2),encoding='utf8')
    model, meta = build(c,cap)
    model.write_lp(folder/'model.lp')
    result = solve_highs(model,seconds) if solver=='highs' else solve_copt(model,folder,seconds)
    decoded = decode(c,meta,result)
    report = {k:v for k,v in result.items() if k!='x'}
    report.update(variables=len(model.names),constraints=len(model.rows),
                  route_set_complete=meta['complete'],generation=meta['generation'])
    report['instance_sha256']=hashlib.sha256((folder/'instance.json').read_bytes()).hexdigest()
    report['lp_sha256']=hashlib.sha256((folder/'model.lp').read_bytes()).hexdigest()
    report['builder_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if not meta['complete']:
        report['bound_scope'] = 'restricted_master_only_NOT_full_model_lower_bound'
    else: report['bound_scope'] = 'full_elementary_route_model'
    if decoded is not None:
        report['independent_check'] = check(c,decoded)
        xx=np.asarray(result['x']); ax=model.matrix()@xx
        viol=max(float(np.max(np.maximum(np.array(model.row_lb)-ax,0))),
                 float(np.max(np.maximum(ax-np.array(model.row_ub),0))),
                 float(np.max(np.maximum(np.array(model.lb)-xx,0))),
                 float(np.max(np.maximum(xx-np.array(model.ub),0))))
        integ=max((abs(xx[i]-round(xx[i])) for i,it in enumerate(model.integer) if it),default=0)
        report['matrix_max_violation']=viol;report['integrality_max_violation']=integ
        assert viol<1e-5 and integ<1e-5
        (folder/f'{solver}_solution.json').write_text(json.dumps(decoded,indent=2),encoding='utf8')
        (folder/f'{solver}_vector.json').write_text(json.dumps(dict(zip(model.names,result['x']))),encoding='utf8')
    (folder/f'{solver}_result.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in report.items() if k not in ['generation','independent_check']}),flush=True)
    return report


if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('--solver',choices=['highs','copt'],required=True)
    p.add_argument('--out',required=True);p.add_argument('--seconds',type=float,default=120);p.add_argument('--route-cap',type=int)
    a=p.parse_args();run(json.loads(Path(a.config).read_text(encoding='utf8')),a.out,a.solver,a.seconds,a.route_cap)
