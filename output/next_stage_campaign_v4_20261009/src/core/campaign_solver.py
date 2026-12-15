"""Deadline-aware, certificate-audited LBBD using the archived mathematical core.

Only complete-route LP duals and certified integer point values produce cuts.
Feasible singleton schedules initialize per-deployment upper certificates.
Raw archive drivers remain available separately for regression comparisons.
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
import multiprocessing as mp
from multiprocessing.connection import wait
import time
import warnings
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp, linprog
import model
from check_solution import tail_cvar
from lbbd import build_master
from p0_benders import (build_subproblem, decode_integer, independent_check,
                       lp_cut, integer_lshaped_cut, normalize_z, validate_first_stage,
                       drone_kinds, _linprog_form, canonical_hash)
from structural_cuts import (coverage_cuts, singleton_gamma, construct_singleton_recourse)
from adaptive_lbbd import cvar_tail_density

VERSION = "campaign-lbbd-20261007-v1"


def clean_json(value):
    if isinstance(value,dict):
        return {str(k):clean_json(v) for k,v in value.items()}
    if isinstance(value,(list,tuple)):
        return [clean_json(v) for v in value]
    if isinstance(value,float) and not math.isfinite(value):
        return None
    if isinstance(value,np.generic):
        return clean_json(value.item())
    return value


def save_json(path,value):
    p=Path(path);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(clean_json(value),ensure_ascii=False,indent=2,allow_nan=False)+"\n")


def risk(c,q):
    ps=[w["prob"] for w in c["winds"]]
    mean=sum(p*v for p,v in zip(ps,q))
    cv=tail_cvar(q,ps,c["alpha"])
    return dict(expectation=mean,cvar=cv,objective=mean+c["risk_weight"]*cv)


def validate_certifiable(c):
    model.validate(c)
    if not c["operating_wind_max_ms"] < c["speed_ms"]:
        raise ValueError("the structural certificate requires operating wind < airspeed")
    if any(math.hypot(w["east_ms"],w["north_ms"]) > c["operating_wind_max_ms"]+1e-9
           for w in c["winds"]):
        raise ValueError("retained scenario outside the declared operating domain")
    ids=[w.get("scenario_id",str(i)) for i,w in enumerate(c["winds"])]
    if len(set(ids))!=len(ids):
        raise ValueError("scenario identifiers must be unique")
    if c.get("mandatory_unresolved",0):
        raise ValueError("incomplete_representation")


def solve_linear(mdl,relax,deadline):
    remain=deadline-time.perf_counter()
    if remain<=0:
        return dict(status="TIME_LIMIT",x=None,best_bound=None,objective=None)
    opts=dict(time_limit=remain,threads=1,random_seed=42)
    start=time.perf_counter()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore",message="Unrecognized options detected.*")
        if relax:
            aub,bub,ubmap,aeq,beq,eqmap=_linprog_form(mdl)
            r=linprog(mdl.cost,A_ub=aub,b_ub=bub,A_eq=aeq,b_eq=beq,
                      bounds=list(zip(mdl.lb,mdl.ub)),method="highs",options=opts)
        else:
            r=milp(np.asarray(mdl.cost),integrality=np.asarray(mdl.integer),
                   bounds=Bounds(mdl.lb,mdl.ub),
                   constraints=LinearConstraint(mdl.matrix(),mdl.row_lb,mdl.row_ub),
                   options={**opts,"mip_rel_gap":0.0,"mip_abs_gap":1e-9,"disp":False})
    status={0:"OPTIMAL",1:"TIME_LIMIT",2:"INFEASIBLE",3:"UNBOUNDED",4:"ERROR"}.get(r.status,"ERROR")
    # Confirm numerical infeasibility without presolve, within remaining time.
    retry=False
    if not relax and status=="INFEASIBLE":
        remain=deadline-time.perf_counter()
        if remain<=0:
            status="TIME_LIMIT"
        else:
            retry=True
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore",message="Unrecognized options detected.*")
                rr=milp(np.asarray(mdl.cost),integrality=np.asarray(mdl.integer),
                        bounds=Bounds(mdl.lb,mdl.ub),
                        constraints=LinearConstraint(mdl.matrix(),mdl.row_lb,mdl.row_ub),
                        options={**opts,"time_limit":remain,"mip_rel_gap":0.0,
                                 "mip_abs_gap":1e-9,"presolve":False,"disp":False})
            r=rr;status={0:"OPTIMAL",1:"TIME_LIMIT",2:"INFEASIBLE",3:"UNBOUNDED",4:"ERROR"}.get(r.status,"ERROR")
    out=dict(status=status,x=None if r.x is None else r.x.tolist(),
             objective=None if r.x is None else float(r.fun),
             best_bound=(float(r.fun) if relax and status=="OPTIMAL" else
                         getattr(r,"mip_dual_bound",None)),seconds=time.perf_counter()-start,
             gap=getattr(r,"mip_gap",None),message=r.message,presolve_retry=retry)
    if relax and status=="OPTIMAL":
        marg={}
        for pos,(row,side) in enumerate(ubmap):
            v=float(r.ineqlin.marginals[pos]);marg[row]=v if side=="upper" else -v
        for pos,row in enumerate(eqmap):
            marg[row]=float(r.eqlin.marginals[pos])
        out["row_marginals"]=marg
    return out


def solve_scenario(c,oi,z,deadline,route_cap=500,with_lp=True):
    begin=time.perf_counter();old=model.ROUTE_DEADLINE;model.ROUTE_DEADLINE=deadline
    ans=dict(scenario_index=oi,integer_oracle="route_milp",lp_pricing=False,
             q_lb=0.0,q_ub=math.inf,integer_certified=False)
    try:
        if with_lp:
            mdl,meta=build_subproblem(c,oi,z,relax=True,route_cap=route_cap)
            if meta["route_set_status"]!="complete":
                return {**ans,"status":"ROUTE_LIMIT","route_set_status":"restricted"}
            lp=solve_linear(mdl,True,deadline)
            if lp["status"]=="OPTIMAL":
                ans["lp_cut"]=lp_cut(lp,meta)
                ans["q_lb"]=max(0.0,lp["objective"])
            if lp["status"]=="INFEASIBLE":
                return {**ans,"status":"INFEASIBLE"}
        mdl,meta=build_subproblem(c,oi,z,relax=False,route_cap=route_cap)
        if meta["route_set_status"]!="complete":
            return {**ans,"status":"ROUTE_LIMIT","route_set_status":"restricted"}
        rr=solve_linear(mdl,False,deadline)
        ans.update(status=rr["status"],route_set_status="complete",
                   best_bound=rr["best_bound"],gap=rr["gap"],
                   rows=len(mdl.rows),variables=len(mdl.names),
                   route_count=sum(g["routes"] for g in meta["generation"]))
        if rr.get("best_bound") is not None and math.isfinite(rr["best_bound"]):
            ans["q_lb"]=max(ans["q_lb"],rr["best_bound"])
        if rr["x"] is not None:
            sol=decode_integer(c,meta,rr)
            chk=independent_check(c,c["winds"][oi],meta["z"],sol)
            if not chk["passed"]:
                raise AssertionError("feasible schedule failed independent checker")
            ans.update(q_ub=sol["loss"],solution=sol,independent_check=chk)
            ans["integer_certified"]=rr["status"]=="OPTIMAL"
        if ans["q_lb"]>ans["q_ub"]+1e-6:
            raise AssertionError("scenario lower bound exceeds checked feasible schedule")
        ans["seconds"]=time.perf_counter()-begin
        return ans
    except TimeoutError:
        return {**ans,"status":"TIME_LIMIT","seconds":time.perf_counter()-begin}
    except MemoryError as exc:
        return {**ans,"status":"MODEL_LIMIT","reason":str(exc),"seconds":time.perf_counter()-begin}
    finally:
        model.ROUTE_DEADLINE=old


def _worker_loop(connection):
    while True:
        task=connection.recv()
        if task is None:
            break
        try:
            ans=solve_scenario(*task)
        except Exception as exc:
            ans=dict(status="ERROR",error=repr(exc),scenario_index=task[1])
        connection.send(ans)
    connection.close()


class ScenarioPool:
    """Persistent workers with explicit cancellation and measured cleanup."""
    def __init__(self,n):
        self.n=n;self.items=[]
        if n>1:
            ctx=mp.get_context("spawn")
            for _ in range(n):
                a,b=ctx.Pipe()
                proc=ctx.Process(target=_worker_loop,args=(b,),daemon=True)
                proc.start();b.close();self.items.append((a,proc))
    def run(self,c,z,indices,deadline,cap):
        if self.n==1:
            out=[]
            for oi in indices:
                if time.perf_counter()>=deadline:break
                out.append(solve_scenario(c,oi,z,deadline,cap))
            return out
        pending=list(indices);active={};out=[]
        for conn,proc in self.items:
            if pending:
                oi=pending.pop(0);conn.send((c,oi,z,deadline,cap));active[conn]=oi
        while active:
            remaining=deadline-time.perf_counter()
            if remaining<=0:break
            for conn in wait(list(active),timeout=min(.1,remaining)):
                try:answer=conn.recv()
                except EOFError:
                    answer=dict(status='WORKER_FAILURE',scenario_index=active[conn],q_lb=0.)
                out.append(answer);del active[conn]
                if answer['status']=='WORKER_FAILURE':continue
                if pending and time.perf_counter()<deadline:
                    oi=pending.pop(0);conn.send((c,oi,z,deadline,cap));active[conn]=oi
        return out
    def close(self):
        for conn,proc in self.items:
            if proc.is_alive():
                try:conn.send(None)
                except (BrokenPipeError,OSError):pass
        for conn,proc in self.items:
            proc.join(timeout=.05)
            if proc.is_alive():proc.terminate();proc.join(timeout=.5)
            if proc.is_alive():proc.kill();proc.join(timeout=.5)
            conn.close()


def _coverage(c):
    cuts=[];seen=set()
    for oi,w in enumerate(c["winds"]):
        for cut in coverage_cuts(c,w,w.get("scenario_id",str(oi))):
            sig=canonical_hash(cut["coefficients"])
            if sig not in seen:cuts.append(cut);seen.add(sig)
    return cuts


def check_joint_feasibility(c,seconds=5):
    validate_certifiable(c);start=time.perf_counter();deadline=start+seconds
    mdl,meta=build_master(c,_coverage(c))
    mdl.cost=[0.0]*len(mdl.cost)
    rr=solve_linear(mdl,False,deadline)
    out=dict(status=rr["status"],seconds=time.perf_counter()-start)
    if rr["x"] is not None:
        z=[int(rr["x"][meta["z"][j,k]]>.5) for j,k in sorted(meta["z"])]
        validate_first_stage(c,z)
        out["z"]=z
    return out


def solve_instance(c,budget=30,workers=1,policy="after_full_certification",
                   batch_size=8,priority="probability",route_cap=500,
                   abs_tol=1e-7,rel_tol=1e-7,output=None,max_iterations=10000):
    start=time.perf_counter();deadline=start+budget
    validate_certifiable(c)
    if policy not in ("after_full_certification","after_each_batch"):
        raise ValueError("unknown resolve policy")
    if workers<1 or batch_size<1:raise ValueError("worker and batch counts must be positive")
    cuts=_coverage(c);cache={};cutkeys=set()
    lb=0.0;ub=math.inf;inc=None;logs=[];status="TIME_LIMIT"
    master_calls=0;pair_calls=0;completed=0;pool=None;first_feasible=None
    ordering_losses=None;abort=False
    try:
        pool=ScenarioPool(workers)
        while time.perf_counter()<deadline and master_calls<max_iterations:
            mdl,meta=build_master(c,cuts)
            rr=solve_linear(mdl,False,deadline);master_calls+=1
            bound=rr.get("best_bound")
            if bound is not None and math.isfinite(bound):lb=max(lb,float(bound))
            if math.isfinite(ub) and lb>ub+1e-5:
                raise AssertionError("global lower bound exceeds feasible incumbent")
            if rr["status"]=="INFEASIBLE":
                if inc is not None:raise AssertionError("master excluded a feasible incumbent")
                status="INFEASIBLE";break
            if inc and ub-lb<=abs_tol+rel_tol*max(1,abs(ub)):
                status="TOLERANCE_CERTIFIED"
                logs.append(dict(master_call=master_calls,LB=lb,UB=ub,master_only_termination=True,
                                 elapsed=time.perf_counter()-start))
                break
            if rr["status"]!="OPTIMAL":
                status=rr["status"]
                logs.append(dict(master_call=master_calls,master_status=rr["status"],
                                 message=rr.get("message"),elapsed=time.perf_counter()-start))
                break
            z=[int(rr["x"][meta["z"][j,k]]>.5) for j,k in sorted(meta["z"])]
            zmap=validate_first_stage(c,z);key=canonical_hash(z)
            if key not in cache:
                sols=[]
                for w in c["winds"]:
                    if time.perf_counter()>=deadline:abort=True;break
                    sol=construct_singleton_recourse(c,w,z)
                    if sol is None:raise AssertionError("coverage master returned no singleton schedule")
                    sols.append(sol)
                if abort:break
                cache[key]=dict(z=z,solutions=sols,q_ub=[s["loss"] for s in sols],
                                q_lb=[0.0]*len(sols),certified=set(),results={})
                val=risk(c,cache[key]["q_ub"])
                if val["objective"]<ub:
                    ub=val["objective"];inc=dict(z=z,losses=list(cache[key]["q_ub"]),
                        risk=val,solutions=copy.deepcopy(sols),source="singleton_schedule")
                    if first_feasible is None:first_feasible=time.perf_counter()-start
            entry=cache[key]
            while True:
                unresolved=[o for o in range(len(c["winds"])) if o not in entry["certified"]]
                if not unresolved:break
                ps=[w["prob"] for w in c["winds"]]
                if priority=="tail" and ordering_losses is not None:
                    rho=cvar_tail_density(ordering_losses,ps,c["alpha"])
                    ordered=sorted(unresolved,key=lambda o:(-ps[o]*(1+c["risk_weight"]*rho[o]),o))
                else:
                    ordered=sorted(unresolved,key=lambda o:(-ps[o],o))
                take=ordered if completed==0 else ordered[:batch_size]
                answers=pool.run(c,z,take,deadline,route_cap)
                pair_calls+=len(answers);newpairs=0
                for ans in answers:
                    oi=ans["scenario_index"]
                    if ans["status"] in ("ERROR","INFEASIBLE"):
                        raise RuntimeError(f"unexpected scenario result: {ans}")
                    if ans.get("lp_cut"):
                        cut={**ans["lp_cut"],"scenario_index":oi,
                             "scenario_id":c["winds"][oi].get("scenario_id",f"W{oi:03d}")}
                        sig=canonical_hash(cut)
                        if sig not in cutkeys:cuts.append(cut);cutkeys.add(sig)
                    entry["q_lb"][oi]=max(entry["q_lb"][oi],ans.get("q_lb",0.0))
                    if ans.get("q_ub",math.inf)<entry["q_ub"][oi]:
                        entry["q_ub"][oi]=ans["q_ub"];entry["solutions"][oi]=ans["solution"]
                    entry["results"][oi]=ans
                    if ans.get("integer_certified"):
                        cut=integer_lshaped_cut(ans["q_ub"],0.0,zmap)
                        cut.update(scenario_index=oi,scenario_id=c["winds"][oi].get("scenario_id",f"W{oi:03d}"))
                        sig=canonical_hash(cut)
                        if sig not in cutkeys:cuts.append(cut);cutkeys.add(sig)
                        if oi not in entry["certified"]:newpairs+=1;entry["certified"].add(oi)
                    else:
                        abort=True
                        if ans["status"] in ('ROUTE_LIMIT','MODEL_LIMIT','WORKER_FAILURE'):
                            status=ans['status']
                val=risk(c,entry["q_ub"])
                if val["objective"]<=ub:
                    ub=val["objective"];inc=dict(z=z,losses=list(entry["q_ub"]),risk=val,
                        solutions=copy.deepcopy(entry["solutions"]),
                        source="integer_optima" if len(entry["certified"])==len(c["winds"]) else "mixed_feasible_schedules")
                full=len(entry["certified"])==len(c["winds"])
                if full:
                    if not entry.get("counted"):
                        completed+=1;entry["counted"]=True
                    ordering_losses=list(entry["q_ub"])
                logs.append(dict(master_call=master_calls,LB=lb,UB=ub,z_hash=key,
                                 new_certified_pairs=newpairs,batch_indices=take,
                                 full_deployment=full,elapsed=time.perf_counter()-start,
                                 certified_pairs=sum(len(e["certified"]) for e in cache.values()),
                                 completed_deployments=completed))
                if abort or time.perf_counter()>=deadline:break
                if full or policy=="after_each_batch":break
            if abort:break
        if inc and ub-lb<=abs_tol+rel_tol*max(1,abs(ub)):
            status="TOLERANCE_CERTIFIED"
    finally:
        if pool:pool.close()
    elapsed=time.perf_counter()-start
    if status=="TIME_LIMIT" and master_calls>=max_iterations:status="ITERATION_LIMIT"
    report=dict(version=VERSION,status=status,LB=lb,UB=ub,
                absolute_gap=None if not math.isfinite(ub) else max(0.0,ub-lb),
                relative_gap=None if not math.isfinite(ub) else max(0.0,ub-lb)/max(1,abs(ub)),
                incumbent=inc,certificate_valid=inc is not None,
                tolerance_certified=status=="TOLERANCE_CERTIFIED",budget_seconds=budget,
                seconds=elapsed,deadline_overrun_seconds=max(0.0,elapsed-budget),
                workers=workers,solver_threads=1,solver="HiGHS via SciPy",
                master_resolve_policy=policy,batch_size=batch_size,priority=priority,
                integer_oracle="route_milp",route_cap=route_cap,
                master_calls=master_calls,scenario_calls=pair_calls,
                certified_pairs=sum(len(e["certified"]) for e in cache.values()),
                complete_deployments=completed,deployments_touched=len(cache),
                first_feasible_seconds=first_feasible,abs_tol=abs_tol,rel_tol=rel_tol,
                instance_content_hash=canonical_hash(c),logs=logs,
                scenario_results=[dict(deployment_hash=k,**a) for k,e in cache.items() for a in e["results"].values()])
    if output:save_json(output,report)
    return report


def evaluate_deployment(c,z,budget=30):
    validate_certifiable(c);validate_first_stage(c,z)
    start=time.perf_counter();deadline=start+budget
    qlo=[];qhi=[];states=[]
    for oi,w in enumerate(c["winds"]):
        if time.perf_counter()>=deadline:
            return dict(status="TIME_LIMIT_NO_COMPLETE_EVALUATION",feasible=None,seconds=time.perf_counter()-start)
        seed=construct_singleton_recourse(c,w,z)
        if seed is None:
            return dict(status="INFEASIBLE",feasible=False,failed_scenario=oi,seconds=time.perf_counter()-start)
        qlo.append(0.0);qhi.append(seed["loss"]);states.append("SINGLETON")
    for oi in range(len(c["winds"])):
        if time.perf_counter()>=deadline:break
        ans=solve_scenario(c,oi,z,deadline)
        states[oi]=ans["status"]
        qlo[oi]=max(0.0,ans.get("q_lb",0.0))
        qhi[oi]=min(qhi[oi],ans.get("q_ub",math.inf))
    return dict(status="OPTIMAL" if all(s=="OPTIMAL" for s in states) else "FEASIBLE_WITH_INTERVAL",
                feasible=True,lower=risk(c,qlo),upper=risk(c,qhi),scenario_states=states,
                scenario_lower=qlo,scenario_upper=qhi,seconds=time.perf_counter()-start)
