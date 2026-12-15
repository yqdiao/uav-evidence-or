"""Explicit-CVaR master and finite-pattern AB--Benders--LBBD driver."""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import math
import time
from pathlib import Path

from check_solution import tail_cvar
from p0_benders import (LinearModel, canonical_hash, drone_kinds,
                        integer_lshaped_cut, no_good_cut, solve_copt,
                        solve_highs)
from scenario_agents import worker


def _sid(w, oi): return str(w.get("scenario_id", f"W{oi:03d}"))


def risk_value(c, losses):
    probs=[w["prob"] for w in c["winds"]]
    expectation=sum(p*q for p,q in zip(probs,losses))
    if c["risk_weight"]==0: return dict(expectation=expectation,cvar=None,objective=expectation)
    risk=tail_cvar(losses,probs,c["alpha"])
    return dict(expectation=expectation,cvar=risk,objective=expectation+c["risk_weight"]*risk)


def build_master(c, cuts):
    b, kinds, no = len(c["bases"]), drone_kinds(c), len(c["winds"])
    mdl=LinearModel()
    y=[mdl.var(f"y_{j}",ub=1,integer=True) for j in range(b)]
    z={(j,k):mdl.var(f"z_{j}_{k}",ub=1,integer=True) for j in range(b) for k in range(len(kinds))}
    mdl.row("open_exactly_p",[(v,1) for v in y],c["p"],c["p"])
    for k in range(len(kinds)):
        mdl.row(f"one_home_{k}",[(z[j,k],1) for j in range(b)],1,1)
    for j in range(b):
        for h,typ in enumerate(c["types"]):
            terms=[(z[j,k],1) for k in range(len(kinds)) if kinds[k]==h]
            mdl.row(f"type_present_{j}_{h}",terms+[(y[j],-1)],lb=0)
            mdl.row(f"closed_empty_{j}_{h}",terms+[(y[j],-typ["count"])],ub=0)
    theta=[mdl.var(f"theta_{o}",cost=c["winds"][o]["prob"]) for o in range(no)]
    if c["risk_weight"]>0:
        eta=mdl.var("eta",lb=-math.inf,cost=c["risk_weight"])
        xi=[mdl.var(f"xi_{o}",cost=c["risk_weight"]*c["winds"][o]["prob"]/(1-c["alpha"])) for o in range(no)]
        for o in range(no): mdl.row(f"cvar_{o}",[(xi[o],1),(theta[o],-1),(eta,1)],lb=0)
    else:
        eta=mdl.var("eta",lb=0,ub=0);xi=[]
    sid_to_o={_sid(w,o):o for o,w in enumerate(c["winds"])}
    for ci,cut in enumerate(cuts):
        if cut["kind"] in ("LP_OPTIMALITY","INTEGER_LSHAPED","NEIGHBORHOOD_LB"):
            o=cut.get("scenario_index",sid_to_o[cut["scenario_id"]])
            terms=[(theta[o],1)]
            for key,a in cut["coefficients"].items():
                j,k=map(int,key.split(","));terms.append((z[j,k],-a))
            mdl.row(f"cut_{ci}_{cut['kind']}",terms,lb=cut["constant"])
        elif cut["kind"] in ("NO_GOOD","FARKAS"):
            terms=[]
            for key,a in cut["coefficients"].items():
                j,k=map(int,key.split(","));terms.append((z[j,k],a))
            mdl.row(f"cut_{ci}_{cut['kind']}",terms,lb=cut["rhs"]-cut.get("constant",0.0))
        elif cut["kind"]=="COVERAGE":
            terms=[]
            for key,a in cut["coefficients"].items():
                j,k=map(int,key.split(","));terms.append((z[j,k],a))
            mdl.row(f"cut_{ci}_COVERAGE",terms,lb=cut["rhs"])
        else: raise ValueError(f"unknown cut kind {cut['kind']}")
    return mdl,dict(y=y,z=z,theta=theta,eta=eta,xi=xi,kinds=kinds)


def solve_master(c,cuts,solver="highs",seconds=120):
    mdl,meta=build_master(c,cuts)
    r=solve_highs(mdl,False,seconds) if solver=="highs" else solve_copt(mdl,False,seconds)
    if r["x"] is not None:
        x=r["x"]
        r["z"]=[int(x[meta["z"][j,k]]>.5) for j,k in sorted(meta["z"])]
        r["y"]=[int(x[v]>.5) for v in meta["y"]]
        r["theta"]=[x[v] for v in meta["theta"]]
        r["eta"]=x[meta["eta"]]
        r["xi"]=[x[v] for v in meta["xi"]]
    r.pop("x",None)
    return r


def _payloads(instance_path,c,z,solver,seconds,integer,iteration):
    path=Path(instance_path).resolve();ihash=hashlib.sha256(path.read_bytes()).hexdigest();zhash=canonical_hash(z)
    return [dict(iteration_id=f"iter-{iteration:04d}",z_hash=zhash,z=z,
                 scenario_id=_sid(w,o),scenario_index=o,
                 model_version="p0-fixed-scenario-api-v1-20260909",
                 data_version=c.get("wind_data_version","paired-wind-v2-20260907"),
                 instance_path=str(path),instance_sha256=ihash,solver=solver,
                 seconds=seconds,integer=integer) for o,w in enumerate(c["winds"])]


def dispatch(instance_path,c,z,solver,seconds,integer,iteration,workers):
    payloads=_payloads(instance_path,c,z,solver,seconds,integer,iteration)
    if workers==1: ans=[worker(p) for p in payloads]
    else:
        with cf.ProcessPoolExecutor(max_workers=workers) as pool: ans=list(pool.map(worker,payloads))
    ans.sort(key=lambda r:r["scenario_id"])
    expected={(p["iteration_id"],p["z_hash"],p["scenario_id"]) for p in payloads}
    got={(r["iteration_id"],r["z_hash"],r["scenario_id"]) for r in ans}
    if len(ans)!=len(payloads) or got!=expected: raise RuntimeError("scenario-agent protocol mismatch")
    return ans


def _cut_hash(cut):
    keep={k:v for k,v in cut.items() if k not in ("source_solver","source_seconds")}
    return canonical_hash(keep)


def run_benders(instance_path,mode="lbbd",master_solver="highs",sub_solver="highs",
                workers=1,seconds=120,max_iterations=100,abs_tol=1e-8,rel_tol=1e-8,
                output=None):
    if mode not in ("lp","lbbd"): raise ValueError("mode must be lp or lbbd")
    instance_path=Path(instance_path).resolve();c=json.loads(instance_path.read_text(encoding="utf8"))
    cuts=[];cut_hashes=set();visited=set();logs=[];incumbent=None;UB=math.inf;last_LB=-math.inf
    started=time.perf_counter();status="ITERATION_LIMIT"
    for iteration in range(1,max_iterations+1):
        master=solve_master(c,cuts,master_solver,seconds)
        if master["status"]=="INFEASIBLE":
            status="INFEASIBLE" if incumbent is None else "UNVERIFIED_MASTER";break
        if master["status"]!="OPTIMAL": status="UNVERIFIED_MASTER";break
        raw_lb=master["best_bound"];LB=max(last_LB,raw_lb)
        if raw_lb < last_LB-1e-7*max(1,abs(last_LB)): raise AssertionError("raw LB decreased")
        last_LB=LB
        gap=UB-LB if math.isfinite(UB) else math.inf
        if incumbent is not None and (gap<=abs_tol or gap/max(1,abs(UB))<=rel_tol):
            status="OPTIMAL";logs.append(dict(iteration=iteration,LB=LB,UB=UB,abs_gap=gap,
                 rel_gap=gap/max(1,abs(UB)),z_hash=canonical_hash(master["z"]),master_only_termination=True,
                 cuts=len(cuts)));break
        z=master["z"];zhash=canonical_hash(z)
        if zhash in visited: raise AssertionError("master revisited an inexact pattern")
        visited.add(zhash)
        results=dispatch(instance_path,c,z,sub_solver,seconds,mode=="lbbd",iteration,workers)
        if any(r["lp"]["route_set_status"] not in ("complete","pricing_closed") or
               ("milp" in r and r["milp"]["route_set_status"] not in ("complete","pricing_closed"))
               for r in results):
            status="RESTRICTED_ROUTE_MODEL";break
        allowed={"OPTIMAL","INFEASIBLE"}
        if any(r["lp"]["status"] not in allowed or
               (mode=="lbbd" and r["lp"]["status"]=="OPTIMAL" and
                r.get("milp",{}).get("status") not in allowed) for r in results):
            status="UNVERIFIED_SUBPROBLEM";break
        infeasible=any(r["lp"]["status"]=="INFEASIBLE" or
                       (mode=="lbbd" and r.get("milp",{}).get("status")=="INFEASIBLE") for r in results)
        new=[]
        for o,r in enumerate(results):
            if r["lp"]["status"]=="OPTIMAL":
                cut=dict(r["lp"]["cut"],scenario_id=r["scenario_id"],scenario_index=o,
                         source_solver=sub_solver,source_z_hash=zhash)
                new.append(cut)
            elif r["lp"].get("farkas_ray_available"):
                fcut=dict(r["lp"]["farkas_cut"],scenario_id=r["scenario_id"],scenario_index=o,
                          source_solver=sub_solver,source_z_hash=zhash)
                new.append(fcut)
        if infeasible:
            ng=no_good_cut({(j,k):z[j*len(drone_kinds(c))+k]
                            for j in range(len(c["bases"])) for k in range(len(drone_kinds(c)))})
            ng.update(source_z_hash=zhash);new.append(ng);candidate=None
        else:
            source="milp" if mode=="lbbd" else "lp"
            losses=[r[source]["objective"] for r in results]
            candidate=risk_value(c,losses)
            if candidate["objective"]<UB:
                UB=candidate["objective"]
                incumbent=dict(z=z,y=master["y"],losses=losses,risk=candidate,iteration=iteration,
                               scenario_solutions=[r.get("milp",{}).get("solution") for r in results]
                                                  if mode=="lbbd" else None)
            if mode=="lbbd":
                zmap={(j,k):z[j*len(drone_kinds(c))+k]
                      for j in range(len(c["bases"])) for k in range(len(drone_kinds(c)))}
                for o,r in enumerate(results):
                    ic=integer_lshaped_cut(r["milp"]["objective"],0.0,zmap)
                    ic.update(scenario_id=r["scenario_id"],scenario_index=o,
                              source_solver=sub_solver,source_z_hash=zhash);new.append(ic)
        added={"LP_OPTIMALITY":0,"INTEGER_LSHAPED":0,"NEIGHBORHOOD_LB":0,
               "NO_GOOD":0,"FARKAS":0,"COVERAGE":0}
        for cut in new:
            h=_cut_hash(cut)
            if h not in cut_hashes:
                cut_hashes.add(h);cuts.append(cut);added[cut["kind"]]+=1
        gap=UB-LB if math.isfinite(UB) else math.inf
        logs.append(dict(iteration=iteration,LB=LB,UB=None if not math.isfinite(UB) else UB,
                         abs_gap=None if not math.isfinite(gap) else gap,
                         rel_gap=None if not math.isfinite(gap) else gap/max(1,abs(UB)),
                         z_hash=zhash,z=z,infeasible=infeasible,candidate=candidate,
                         cuts_added=added,total_cuts=len(cuts),visited_z=len(visited),
                         scenario_status=[dict(id=r["scenario_id"],lp=r["lp"]["status"],
                            milp=r.get("milp",{}).get("status")) for r in results]))
    else: iteration=max_iterations
    report=dict(status=status,mode=mode,master_solver=master_solver,sub_solver=sub_solver,
                workers=workers,iterations=iteration,visited_patterns=len(visited),LB=last_LB,
                UB=None if not math.isfinite(UB) else UB,
                abs_gap=None if not math.isfinite(UB) else UB-last_LB,
                incumbent=incumbent,cut_counts={kind:sum(cut["kind"]==kind for cut in cuts)
                    for kind in ("LP_OPTIMALITY","INTEGER_LSHAPED","NEIGHBORHOOD_LB",
                                 "NO_GOOD","FARKAS","COVERAGE")},
                logs=logs,seconds=time.perf_counter()-started,
                finite_convergence_claim=(status=="OPTIMAL" and mode in ("lp","lbbd")),
                claim_scope=("global optimum of integer-first-stage / LP-recourse relaxation" if mode=="lp"
                             else "global optimum of integer-recourse model") if status=="OPTIMAL" else "unverified")
    if output:
        path=Path(output);path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(report,indent=2),encoding="utf8")
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("instance")
    p.add_argument("--mode",choices=["lp","lbbd"],default="lbbd")
    p.add_argument("--master-solver",choices=["highs","copt"],default="highs")
    p.add_argument("--sub-solver",choices=["highs","copt"],default="highs")
    p.add_argument("--workers",type=int,default=1);p.add_argument("--seconds",type=float,default=120)
    p.add_argument("--max-iterations",type=int,default=100);p.add_argument("--output",required=True)
    a=p.parse_args();ans=run_benders(a.instance,a.mode,a.master_solver,a.sub_solver,a.workers,
                                     a.seconds,a.max_iterations,output=a.output)
    print(json.dumps({k:v for k,v in ans.items() if k not in ("incumbent","logs")},indent=2))
