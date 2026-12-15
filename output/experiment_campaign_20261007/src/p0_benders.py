"""P0 fixed-deployment scenario subproblem and verified Benders cuts.

The public entry point is::

    solve_subproblem(instance, omega, z, relax=False, solver="highs")

All route alternatives remain in the model.  The fixed first-stage deployment
enters only through explicit rows x[q,k,r] <= z[home(q),k], which is essential
for obtaining a valid value-function subgradient.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
import warnings
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from scipy.sparse import coo_matrix

from model import arc, generate_routes, validate, check_route_deadline

warnings.filterwarnings("ignore", message="Unrecognized options detected.*")


STATUS = {
    0: "OPTIMAL",
    1: "FEASIBLE_LIMIT",
    2: "INFEASIBLE",
    3: "UNBOUNDED",
    4: "ERROR",
}

_COPT_DLL_DIRS=[]


def _import_coptpy():
    """Load COPT from COPT_HOME even when coptpy was not pip-installed."""
    root=os.environ.get("COPT_HOME")
    if root and os.name=="nt" and hasattr(os,"add_dll_directory"):
        for folder in (Path(root)/"bin",Path(root)/"lib"/"python"/"deps"):
            if folder.exists():_COPT_DLL_DIRS.append(os.add_dll_directory(str(folder)))
    try:
        import coptpy as cp
        return cp
    except (ModuleNotFoundError,ImportError):
        if not root:raise
        pyver=f"{sys.version_info.major}{sys.version_info.minor}"
        package_root=str(Path(root)/"lib"/"python"/pyver)
        if package_root not in sys.path:sys.path.insert(0,package_root)
        import coptpy as cp
        return cp


def canonical_hash(value):
    def clean(v):
        if isinstance(v, float) and not math.isfinite(v):
            return "+INF" if v > 0 else "-INF"
        if isinstance(v, dict): return {str(k):clean(x) for k, x in v.items()}
        if isinstance(v, (list, tuple)): return [clean(x) for x in v]
        return v
    raw = json.dumps(clean(value), sort_keys=True, separators=(",", ":"),
                     ensure_ascii=False, allow_nan=False).encode("utf8")
    return hashlib.sha256(raw).hexdigest()


def drone_kinds(c):
    return [h for h, typ in enumerate(c["types"]) for _ in range(typ["count"])]


def normalize_z(c, z):
    """Return {(base, individual_drone): 0/1}; the key order is (j,k)."""
    b, kk = len(c["bases"]), len(drone_kinds(c))
    if isinstance(z, dict):
        out = {}
        for j in range(b):
            for k in range(kk):
                out[j, k] = int(z.get((j, k), z.get(f"{j},{k}", z.get(f"z_{j}_{k}", -1))))
    else:
        flat = list(z)
        if len(flat) != b * kk:
            raise ValueError(f"z must have {b*kk} entries in (j,k) order")
        out = {(j, k): int(flat[j * kk + k]) for j in range(b) for k in range(kk)}
    if any(v not in (0, 1) for v in out.values()):
        raise ValueError("z must be binary and complete")
    return out


def validate_first_stage(c, z):
    z = normalize_z(c, z)
    kinds = drone_kinds(c)
    used = {j for j in range(len(c["bases"])) if any(z[j, k] for k in range(len(kinds)))}
    if len(used) != c["p"]:
        raise ValueError(f"z uses {len(used)} bases, expected exactly p={c['p']}")
    for k in range(len(kinds)):
        if sum(z[j, k] for j in range(len(c["bases"]))) != 1:
            raise ValueError(f"drone {k} must have exactly one home")
    for j in used:
        for h in range(len(c["types"])):
            if not any(z[j, k] and kinds[k] == h for k in range(len(kinds))):
                raise ValueError(f"used base {j} has no drone of type {h}")
    return z


def scenario_from(instance, omega):
    if isinstance(omega, int):
        wind = dict(instance["winds"][omega]); sid = wind.get("scenario_id", f"W{omega:03d}")
    else:
        wind = dict(omega); sid = wind.get("scenario_id", canonical_hash(wind)[:12])
    return sid, wind


class LinearModel:
    def __init__(self):
        self.names, self.lb, self.ub, self.integer, self.cost = [], [], [], [], []
        self.rows, self.row_lb, self.row_ub, self.row_names = [], [], [], []

    def var(self, name, lb=0.0, ub=math.inf, integer=False, cost=0.0):
        i = len(self.names)
        self.names.append(name); self.lb.append(lb); self.ub.append(ub)
        self.integer.append(int(integer)); self.cost.append(cost)
        return i

    def row(self, name, terms, lb=-math.inf, ub=math.inf):
        row = {}
        for i, a in terms:
            row[i] = row.get(i, 0.0) + a
        self.rows.append({i: a for i, a in row.items() if a})
        self.row_lb.append(lb); self.row_ub.append(ub); self.row_names.append(name)
        return len(self.rows) - 1

    def matrix(self):
        rr, cc, vv = [], [], []
        for r, row in enumerate(self.rows):
            for i, a in row.items():
                rr.append(r); cc.append(i); vv.append(a)
        return coo_matrix((vv, (rr, cc)), shape=(len(self.rows), len(self.names))).tocsc()


def build_subproblem(instance, omega, z, relax=False, route_cap=None):
    c = instance
    validate(c); z = validate_first_stage(c, z)
    sid, wind = scenario_from(c, omega)
    b, n, kinds = len(c["bases"]), len(c["targets"]), drone_kinds(c)
    mdl = LinearModel()
    by_h = {h: [] for h in range(len(c["types"]))}
    generation, complete = [], True
    for h in by_h:
        for j in range(b):
            qs, stats = generate_routes(c, j, h, wind, route_cap)
            by_h[h].extend(qs)
            generation.append(dict(scenario_id=sid, home=j, kind=h, **stats))
            complete = complete and stats["complete"]

    predicted_variables=2*n*sum(len(by_h[h]) for h in kinds)+3*n*len(kinds)+2*n+2
    variable_limit=c.get('max_subproblem_variables',40000)
    if predicted_variables>variable_limit:
        raise MemoryError(f"subproblem variable guard: {predicted_variables} > {variable_limit}")
    pts = c["targets"] + c["bases"]
    finite_times = [arc(a, d, wind, c) for a in pts for d in pts]
    finite_times = [v for v in finite_times if math.isfinite(v)]
    tmax = max(finite_times, default=0.0)
    U = (2*n*tmax + sum(c["service_min"]) + n*(c["takeoff_min"]+c["landing_min"])
         + max(0, n-1)*c["turn_min"])
    T = mdl.var("T", ub=U)
    loss = mdl.var("loss", cost=1.0)
    cover, comp, cost_terms, selected, timelines = [[] for _ in range(n)], [[] for _ in range(n)], [], [], []
    availability_rows = []
    for k, h in enumerate(kinds):
        prev_f = prev_u = None
        for r in range(n):
            u = mdl.var(f"u_{k}_{r}", ub=1, integer=not relax)
            s = mdl.var(f"S_{k}_{r}", ub=U)
            f = mdl.var(f"F_{k}_{r}", ub=U)
            choose, duration = [(u, -1)], [(f, 1), (s, -1)]
            if r == 0:
                mdl.row(f"first_start_{k}", [(s, 1)], 0, 0)
            else:
                mdl.row(f"slot_prefix_{k}_{r}", [(u, 1), (prev_u, -1)], ub=0)
                mdl.row(f"turn_{k}_{r}", [(s, 1), (prev_f, -1), (u, -c["turn_min"])], 0, 0)
                cost_terms.append((u, c["turn_cost"]))
            for qi, q in enumerate(by_h[h]):
                if qi % 128 == 0:
                    check_route_deadline()
                x = mdl.var(f"x_{k}_{r}_{qi}", ub=1, integer=not relax)
                v = mdl.var(f"v_{k}_{r}_{qi}", ub=U)
                choose.append((x, 1)); duration.append((x, -q["duration"]))
                row_id = mdl.row(f"availability_{q['home']}_{k}_{r}_{qi}", [(x, 1)], ub=z[q["home"], k])
                availability_rows.append(dict(row=row_id, home=q["home"], drone=k, slot=r, route=qi))
                mdl.row(f"prod_ubx_{k}_{r}_{qi}", [(v, 1), (x, -U)], ub=0)
                mdl.row(f"prod_ubs_{k}_{r}_{qi}", [(v, 1), (s, -1)], ub=0)
                mdl.row(f"prod_lb_{k}_{r}_{qi}", [(v, 1), (s, -1), (x, -U)], lb=-U)
                cost_terms.append((x, q["fee"]))
                selected.append(dict(x=x, v=v, k=k, kind=h, slot=r, q=q, S=s, F=f))
                for i in q["seq"]:
                    cover[i].append((x, 1)); comp[i].extend([(v, 1), (x, q["offsets"][i])])
            mdl.row(f"choose_{k}_{r}", choose, 0, 0)
            mdl.row(f"duration_{k}_{r}", duration, 0, 0)
            timelines.append(dict(k=k, slot=r, u=u, S=s, F=f))
            prev_f, prev_u = f, u
        mdl.row(f"makespan_{k}", [(T, 1), (prev_f, -1)], lb=0)

    completion, tardiness = [], []
    for i in range(n):
        mdl.row(f"cover_{i}", cover[i], 1, 1)
        cv = mdl.var(f"C_{i}", ub=U)
        lv = mdl.var(f"L_{i}", ub=max(0.0, U-c["deadlines_min"][i]))
        mdl.row(f"completion_{i}", [(cv, 1)] + [(v, -a) for v, a in comp[i]], 0, 0)
        mdl.row(f"lateness_{i}", [(lv, 1), (cv, -1)], lb=-c["deadlines_min"][i])
        completion.append(cv); tardiness.append(lv)
    terms = [(loss, 1), (T, -c["theta"]/c["t_ref"])]
    terms += [(lv, -c["theta"]*c["beta_l"]*c["priority"][i]
               /(c["t_ref"]*sum(c["priority"]))) for i, lv in enumerate(tardiness)]
    terms += [(v, -(1-c["theta"])*a/c["c_ref"]) for v, a in cost_terms]
    mdl.row("loss_definition", terms, 0, 0)
    meta = dict(scenario_id=sid, wind=wind, z=z, kinds=kinds, U=U, T=T, loss=loss,
                completion=completion, tardiness=tardiness, selected=selected,
                timelines=timelines, availability_rows=availability_rows,
                generation=generation, route_set_status="complete" if complete else "restricted")
    return mdl, meta


def _linprog_form(mdl):
    # The archived dense conversion has quadratic storage and becomes the
    # bottleneck before optimization. Preserve the small regression path;
    # construct exactly the same rows sparsely for larger models.
    if len(mdl.names) > 5000:
        ur=[];uc=[];uv=[];er=[];ec=[];ev=[]
        bub=[];beq=[];ub_map=[];eq_map=[]
        for r,(row,lo,hi) in enumerate(zip(mdl.rows,mdl.row_lb,mdl.row_ub)):
            if r % 128 == 0:check_route_deadline()
            if lo == hi:
                pos=len(beq);beq.append(lo);eq_map.append(r)
                for j,a in row.items():er.append(pos);ec.append(j);ev.append(a)
            else:
                for bound,sign,side in [(hi,1,'upper'),(lo,-1,'lower')]:
                    if math.isfinite(bound):
                        pos=len(bub);bub.append(sign*bound);ub_map.append((r,side))
                        for j,a in row.items():ur.append(pos);uc.append(j);uv.append(sign*a)
        au=coo_matrix((uv,(ur,uc)),shape=(len(bub),len(mdl.names))).tocsr() if bub else None
        ae=coo_matrix((ev,(er,ec)),shape=(len(beq),len(mdl.names))).tocsr() if beq else None
        return au,np.asarray(bub),ub_map,ae,np.asarray(beq),eq_map
    aub, bub, ub_map, aeq, beq, eq_map = [], [], [], [], [], []
    for r, (row, lo, hi) in enumerate(zip(mdl.rows, mdl.row_lb, mdl.row_ub)):
        dense = np.zeros(len(mdl.names))
        for i, a in row.items(): dense[i] = a
        if lo == hi:
            aeq.append(dense); beq.append(lo); eq_map.append(r)
        else:
            if math.isfinite(hi): aub.append(dense); bub.append(hi); ub_map.append((r, "upper"))
            if math.isfinite(lo): aub.append(-dense); bub.append(-lo); ub_map.append((r, "lower"))
    return (np.asarray(aub) if aub else None, np.asarray(bub) if bub else None, ub_map,
            np.asarray(aeq) if aeq else None, np.asarray(beq) if beq else None, eq_map)


def solve_highs(mdl, relax, seconds):
    start = time.perf_counter()
    if relax:
        aub, bub, ub_map, aeq, beq, eq_map = _linprog_form(mdl)
        res = linprog(mdl.cost, A_ub=aub, b_ub=bub, A_eq=aeq, b_eq=beq,
                      bounds=list(zip(mdl.lb, mdl.ub)), method="highs",
                      options={"time_limit": seconds, "threads": 1})
        out = dict(raw_status=int(res.status), status=STATUS.get(int(res.status), "ERROR"),
                   message=res.message, objective=None if res.fun is None else float(res.fun),
                   best_bound=None if res.fun is None else float(res.fun), gap=0.0 if res.success else None,
                   x=None if res.x is None else res.x.tolist(), row_marginals={})
        if res.success:
            for pos, (r, side) in enumerate(ub_map):
                # derivative with respect to the original row bound.
                m = float(res.ineqlin.marginals[pos])
                out["row_marginals"][r] = m if side == "upper" else -m
            for pos, r in enumerate(eq_map): out["row_marginals"][r] = float(res.eqlin.marginals[pos])
            dual = float(np.dot(bub, res.ineqlin.marginals) + np.dot(beq, res.eqlin.marginals))
            for lo, hi, lm, um in zip(mdl.lb, mdl.ub, res.lower.marginals, res.upper.marginals):
                if math.isfinite(lo): dual += lo*lm
                if math.isfinite(hi): dual += hi*um
            out["dual_objective"] = dual
        else:
            out["dual_objective"] = None
    else:
        res = milp(np.asarray(mdl.cost), integrality=np.asarray(mdl.integer),
                   bounds=Bounds(mdl.lb, mdl.ub),
                   constraints=LinearConstraint(mdl.matrix(), mdl.row_lb, mdl.row_ub),
                   options={"time_limit": seconds, "mip_rel_gap": 0.0, "threads": 1, "disp": False})
        presolve_retry=False
        if int(res.status)==2:
            # HiGHS 1.9/SciPy can falsely declare some symmetric deployment
            # masters infeasible after presolving scaled integer L-shaped cuts.
            # Never accept that certificate without a no-presolve re-solve.
            retry = milp(np.asarray(mdl.cost), integrality=np.asarray(mdl.integer),
                         bounds=Bounds(mdl.lb, mdl.ub),
                         constraints=LinearConstraint(mdl.matrix(), mdl.row_lb, mdl.row_ub),
                         options={"time_limit": seconds, "mip_rel_gap": 0.0, "threads": 1,
                                  "presolve": False, "disp": False})
            presolve_retry=True
            if int(retry.status)!=2:res=retry
        has = res.x is not None
        dual_bound = getattr(res, "mip_dual_bound", None)
        mip_gap = getattr(res, "mip_gap", None)
        out = dict(raw_status=int(res.status), status=STATUS.get(int(res.status), "ERROR"),
                   message=res.message, objective=float(res.fun) if has else None,
                   best_bound=float(dual_bound) if dual_bound is not None else None,
                   gap=float(mip_gap) if mip_gap is not None else None,
                   x=res.x.tolist() if has else None,presolve_retry=presolve_retry)
    out.update(solver="HiGHS via SciPy", seconds=time.perf_counter()-start)
    return out


def solve_copt(mdl, relax, seconds):
    cp=_import_coptpy()
    import importlib.metadata
    start = time.perf_counter(); env = cp.Envr(); m = env.createModel("fixed_scenario")
    m.setParam(cp.COPT.Param.Logging, 0); m.setParam(cp.COPT.Param.TimeLimit, seconds)
    if relax: m.setParam(cp.COPT.Param.ReqFarkasRay, 1)
    m.setParam(cp.COPT.Param.RelGap, 0); m.setParam(cp.COPT.Param.Threads, 1)
    vs = [m.addVar(lb=lo if math.isfinite(lo) else -cp.COPT.INFINITY,
                   ub=hi if math.isfinite(hi) else cp.COPT.INFINITY,
                   vtype=cp.COPT.CONTINUOUS if relax or not it else cp.COPT.BINARY, name=name)
          for name, lo, hi, it in zip(mdl.names, mdl.lb, mdl.ub, mdl.integer)]
    row_handles = {}
    for r, (row, lo, hi) in enumerate(zip(mdl.rows, mdl.row_lb, mdl.row_ub)):
        expr = cp.quicksum(a*vs[i] for i, a in row.items())
        if lo == hi: row_handles[r] = m.addConstr(expr == lo, name=f"r{r}")
        else:
            hs = []
            if math.isfinite(lo): hs.append(("lower", m.addConstr(expr >= lo, name=f"r{r}l")))
            if math.isfinite(hi): hs.append(("upper", m.addConstr(expr <= hi, name=f"r{r}u")))
            row_handles[r] = hs
    m.setObjective(cp.quicksum(a*v for a, v in zip(mdl.cost, vs)), cp.COPT.MINIMIZE); m.solve()
    if m.status==cp.COPT.INF_OR_UNB:
        # Required status disambiguation: never report INF_OR_UNBD as infeasible.
        m.setParam(cp.COPT.Param.Presolve,0);m.solve()
    status_names = {cp.COPT.OPTIMAL:"OPTIMAL", cp.COPT.INFEASIBLE:"INFEASIBLE",
                    cp.COPT.UNBOUNDED:"UNBOUNDED", cp.COPT.INF_OR_UNB:"INF_OR_UNBD"}
    has = bool(m.getAttr(cp.COPT.Attr.HasLpSol if relax else cp.COPT.Attr.HasMipSol))
    out = dict(solver="COPT", version=importlib.metadata.version("coptpy"), raw_status=int(m.status),
               status=status_names.get(m.status, "FEASIBLE_LIMIT" if has else "ERROR"),
               objective=float(m.objval) if has else None, x=[float(v.x) for v in vs] if has else None,
               seconds=time.perf_counter()-start)
    if relax and has:
        marg = {}
        for r, hs in row_handles.items():
            if isinstance(hs, list):
                # A subproblem row never has two finite unequal bounds in this implementation.
                side, con = hs[0]; pi = float(con.pi); marg[r] = pi
            else: marg[r] = float(hs.pi)
        out.update(best_bound=out["objective"], gap=0.0, dual_objective=out["objective"], row_marginals=marg)
    elif has:
        out.update(best_bound=float(m.getAttr(cp.COPT.Attr.BestBnd)), gap=float(m.getAttr(cp.COPT.Attr.BestGap)))
    else: out.update(best_bound=None, gap=None)
    return out


def extract_copt_farkas(mdl, meta, tol=1e-7):
    """Rebuild Ax<=b(z) with free variables and extract a native COPT ray.

    COPT 8.0.6 returns -lambda for this <= convention.  We nevertheless test
    both signs and accept only a ray satisfying lambda>=0, A'lambda=0 and
    lambda'b(zbar)<0.  Variable bounds are explicit rows, so the certificate
    includes every fixed RHS contribution.
    """
    cp=_import_coptpy()
    env=cp.Envr();m=env.createModel("farkas_certificate")
    m.setParam(cp.COPT.Param.Logging,0);m.setParam(cp.COPT.Param.ReqFarkasRay,1)
    vs=[m.addVar(lb=-cp.COPT.INFINITY,ub=cp.COPT.INFINITY,vtype=cp.COPT.CONTINUOUS,
                 name=f"free_{name}") for name in mdl.names]
    availability={item["row"]:(item["home"],item["drone"]) for item in meta["availability_rows"]}
    records=[]
    def add(row,rhs,const,coeff,label):
        con=m.addConstr(cp.quicksum(a*vs[i] for i,a in row.items())<=rhs,
                        name=f"f{len(records)}")
        records.append(dict(row=dict(row),rhs=float(rhs),constant=float(const),coeff=dict(coeff),
                            label=label,con=con))
    for r,(row,lo,hi) in enumerate(zip(mdl.rows,mdl.row_lb,mdl.row_ub)):
        if math.isfinite(hi):
            if r in availability:
                key=availability[r];add(row,hi,0.0,{key:1.0},f"row_{r}_upper_availability")
            else:add(row,hi,hi,{},f"row_{r}_upper")
        if math.isfinite(lo):add({i:-a for i,a in row.items()},-lo,-lo,{},f"row_{r}_lower")
    for i,(lo,hi) in enumerate(zip(mdl.lb,mdl.ub)):
        if math.isfinite(hi):add({i:1.0},hi,hi,{},f"var_{i}_upper")
        if math.isfinite(lo):add({i:-1.0},-lo,-lo,{},f"var_{i}_lower")
    m.setObjective(0,cp.COPT.MINIMIZE);m.solve()
    if m.status!=cp.COPT.INFEASIBLE or not bool(m.getAttr(cp.COPT.Attr.HasDualFarkas)):
        return dict(available=False,status=int(m.status),reason="COPT did not return DualFarkas")
    raw=np.asarray([float(r["con"].getInfo(cp.COPT.Info.DualFarkas)) for r in records])
    chosen=None
    for sign in (1.0,-1.0):
        lam=sign*raw
        residual=np.zeros(len(mdl.names))
        for weight,record in zip(lam,records):
            for i,a in record["row"].items():residual[i]+=weight*a
        violation=float(np.dot(lam,[r["rhs"] for r in records]))
        scale=max(1.0,float(np.max(np.abs(lam))))
        if float(np.min(lam))>=-tol*scale and float(np.max(np.abs(residual)))<=tol*scale and violation < -tol:
            chosen=(sign,lam,residual,violation);break
    if chosen is None:
        return dict(available=False,status=int(m.status),reason="native ray failed explicit algebra check",
                    raw_min=float(raw.min()),raw_max=float(raw.max()))
    sign,lam,residual,violation=chosen
    norm=max(abs(violation),float(np.max(np.abs(lam))),1e-15);lam=lam/norm
    constant=sum(weight*r["constant"] for weight,r in zip(lam,records))
    coeff={(j,k):0.0 for j,k in meta["z"]}
    for weight,r in zip(lam,records):
        for key,a in r["coeff"].items():coeff[key]+=weight*a
    source_lhs=constant+sum(coeff[key]*meta["z"][key] for key in coeff)
    if source_lhs>=-tol: raise AssertionError("Farkas cut does not cut source point")
    cut=dict(kind="FARKAS",sense=">=",rhs=0.0,constant=constant,
             coefficients={f"{j},{k}":a for (j,k),a in coeff.items()},
             source_lhs=source_lhs,standard_form="A x <= b(z); lambda>=0; A^T lambda=0; lambda^T b(z)>=0")
    return dict(available=True,copt_raw_to_nonnegative_multiplier=sign,
                max_stationarity_residual=float(np.max(np.abs(residual)))/norm,
                min_multiplier=float(np.min(lam)),source_violation=source_lhs,
                transformed_rows=len(records),cut=cut)


def decode_integer(instance, meta, result):
    x = result["x"]
    if x is None: return None
    routes = [dict(drone=e["k"], kind=e["kind"], slot=e["slot"], home=e["q"]["home"],
                   targets=e["q"]["seq"], start_min=x[e["S"]], finish_min=x[e["F"]])
              for e in meta["selected"] if x[e["x"]] > .5]
    return dict(routes=routes, completion_min=[x[v] for v in meta["completion"]],
                tardiness_min=[x[v] for v in meta["tardiness"]],
                finish_min=x[meta["T"]], loss=x[meta["loss"]])


def independent_check(instance, wind, z, solution, tol=2e-5):
    """Recompute route physics from coordinates; no generated route coefficients are used."""
    def checked_arc(a, b):
        dx,dy=b[0]-a[0],b[1]-a[1];dist=math.hypot(dx,dy)
        if dist==0:return 0.0
        along=(dx*wind["east_ms"]+dy*wind["north_ms"])/dist
        cross2=max(0.0,wind["east_ms"]**2+wind["north_ms"]**2-along**2)
        if cross2>instance["speed_ms"]**2:return math.inf
        ground=math.sqrt(instance["speed_ms"]**2-cross2)+along
        return dist/(60*ground) if ground>1e-12 else math.inf
    kinds, n = drone_kinds(instance), len(instance["targets"])
    homes = {k: next(j for j in range(len(instance["bases"])) if z[j, k]) for k in range(len(kinds))}
    seen, ends, total_fee = {}, [0.0]*len(kinds), 0.0
    for k, h in enumerate(kinds):
        rs = sorted((q for q in solution["routes"] if q["drone"] == k), key=lambda q:q["slot"])
        if [q["slot"] for q in rs] != list(range(len(rs))): raise AssertionError("non-prefix slots")
        for r, q in enumerate(rs):
            if q["home"] != homes[k]: raise AssertionError("wrong fixed home")
            start = ends[k] + (instance["turn_min"] if r else 0.0)
            if abs(q["start_min"]-start) > tol*(1+abs(start)): raise AssertionError("wrong start")
            elapsed, energy = instance["takeoff_min"], instance["takeoff_wh"]
            seq = q["targets"]
            if not seq or len(seq) != len(set(seq)): raise AssertionError("non-elementary route")
            points = [instance["bases"][homes[k]]] + [instance["targets"][i] for i in seq] + [instance["bases"][homes[k]]]
            for pos, (a, b) in enumerate(zip(points, points[1:])):
                dt = checked_arc(a, b)
                if not math.isfinite(dt): raise AssertionError("infeasible wind arc")
                elapsed += dt; energy += instance["cruise_w"]*dt/60
                if pos < len(seq):
                    i = seq[pos]
                    if i in seen: raise AssertionError("duplicate coverage")
                    elapsed += instance["service_min"][i]
                    energy += instance["service_w"]*instance["service_min"][i]/60
                    seen[i] = start+elapsed
            elapsed += instance["landing_min"]; energy += instance["landing_wh"]
            if energy > (1-instance["reserve"])*instance["types"][h]["battery_wh"]+tol:
                raise AssertionError("battery")
            ends[k] = start+elapsed
            if abs(q["finish_min"]-ends[k]) > tol*(1+abs(ends[k])): raise AssertionError("wrong finish")
            total_fee += energy*instance["energy_cost_per_wh"] + elapsed*instance["types"][h]["air_cost_per_min"] + instance["launch_cost"]
            if r: total_fee += instance["turn_cost"]
    if set(seen) != set(range(n)): raise AssertionError("coverage")
    late = [max(0.0, seen[i]-instance["deadlines_min"][i]) for i in range(n)]
    finish = max(ends)
    mean_late = sum(instance["priority"][i]*late[i] for i in range(n))/sum(instance["priority"])
    loss = (instance["theta"]*(finish+instance["beta_l"]*mean_late)/instance["t_ref"]
            +(1-instance["theta"])*total_fee/instance["c_ref"])
    for got, want in zip(solution["completion_min"], (seen[i] for i in range(n))):
        if abs(got-want) > tol*(1+abs(want)): raise AssertionError("completion")
    for got, want in zip(solution["tardiness_min"], late):
        if abs(got-want) > tol*(1+abs(want)): raise AssertionError("tardiness")
    if abs(solution["finish_min"]-finish) > tol*(1+abs(finish)): raise AssertionError("makespan")
    if abs(solution["loss"]-loss) > tol*(1+abs(loss)): raise AssertionError("loss")
    return dict(passed=True, finish_min=finish, cost=total_fee, mean_tardiness_min=mean_late, loss=loss)


def lp_cut(result, meta):
    if result["status"] != "OPTIMAL": raise ValueError("LP optimality cut requires OPTIMAL")
    coeff = {(j, k): 0.0 for j, k in meta["z"]}
    for item in meta["availability_rows"]:
        marginal = result["row_marginals"][item["row"]]
        coeff[item["home"], item["drone"]] += marginal
    if any(a > 1e-7 for a in coeff.values()): raise AssertionError("availability derivative must be nonpositive")
    q = result["objective"]; constant = q-sum(coeff[key]*meta["z"][key] for key in coeff)
    return dict(kind="LP_OPTIMALITY", sense="theta>=", constant=constant,
                coefficients={f"{j},{k}":a for (j,k),a in coeff.items()}, source_value=q)


def eval_cut(cut, z):
    return cut["constant"] + sum(a*z[tuple(map(int, key.split(",")))] for key, a in cut["coefficients"].items())


def integer_lshaped_cut(qbar, lower_bound, zbar):
    if lower_bound > qbar: raise ValueError("lower bound exceeds incumbent")
    d = qbar-lower_bound; ones = sum(zbar.values())
    coef = {key:(d if val else -d) for key, val in zbar.items()}
    return dict(kind="INTEGER_LSHAPED", sense="theta>=", constant=qbar-d*ones,
                coefficients={f"{j},{k}":a for (j,k),a in coef.items()}, source_value=qbar,
                global_lower_bound=lower_bound)


def no_good_cut(zbar):
    # Delta(z,zbar) >= 1, represented as constant + coefficients*z >= 1.
    coef = {key:(-1.0 if val else 1.0) for key, val in zbar.items()}
    return dict(kind="NO_GOOD", sense=">=", rhs=1.0, constant=float(sum(zbar.values())),
                coefficients={f"{j},{k}":a for (j,k),a in coef.items()})


def coverage_sets(meta, target_count):
    out = [set() for _ in range(target_count)]
    for e in meta["selected"]:
        for i in e["q"]["seq"]: out[i].add((e["q"]["home"], e["k"]))
    return out


def solve_subproblem(instance, omega, z, relax=False, solver="highs", seconds=120, route_cap=None):
    mdl, meta = build_subproblem(instance, omega, z, relax=relax, route_cap=route_cap)
    result = solve_highs(mdl, relax, seconds) if solver == "highs" else solve_copt(mdl, relax, seconds)
    result.update(scenario_id=meta["scenario_id"], probability=meta["wind"].get("prob"),
                  z_hash=canonical_hash([meta["z"][key] for key in sorted(meta["z"])]),
                  model_fingerprint=canonical_hash(dict(names=mdl.names, lb=mdl.lb, ub=mdl.ub,
                                                        cost=mdl.cost, rows=mdl.rows,
                                                        row_lb=mdl.row_lb, row_ub=mdl.row_ub)),
                  route_set_status=meta["route_set_status"], generation=meta["generation"])
    if relax and result["status"] == "OPTIMAL":
        result["absolute_dual_gap"] = abs(result["objective"]-result["dual_objective"])
        result["relative_dual_gap"] = result["absolute_dual_gap"]/max(1.0, abs(result["objective"]))
        result["cut"] = lp_cut(result, meta)
        result["availability_mu"] = {key:-value for key, value in result["cut"]["coefficients"].items()}
    elif relax:
        # SciPy's HiGHS wrapper does not expose an infeasibility certificate;
        # COPT extraction is intentionally deferred until its ray convention is
        # independently calibrated.  Never manufacture a feasibility cut.
        result["farkas_ray"] = None
        result["farkas_ray_available"] = False
        if solver=="copt" and result["status"]=="INFEASIBLE":
            cert=extract_copt_farkas(mdl,meta)
            result["farkas_certificate"]=cert
            result["farkas_ray_available"]=cert["available"]
            if cert["available"]:result["farkas_cut"]=cert["cut"]
    if not relax and result["x"] is not None:
        sol = decode_integer(instance, meta, result)
        result["solution"] = sol
        result["independent_check"] = independent_check(instance, meta["wind"], meta["z"], sol)
    result.pop("x", None)
    return result
