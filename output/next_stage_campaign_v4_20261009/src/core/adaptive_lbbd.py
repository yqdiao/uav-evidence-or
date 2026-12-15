"""Exact tail-adaptive LBBD with batched parallel scenario agents.

Scenario ordering is adaptive, but correctness never depends on the ordering:
all generated cuts are globally valid, an upper bound is accepted only after a
deployment is certified in every positive-probability scenario, and stopping
uses a valid master lower bound against such a fully certified upper bound.
"""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import math
import time
from pathlib import Path

from lbbd import (_cut_hash, _payloads, risk_value, solve_master)
from neighborhood_oracle import AdaptiveRadius, local_neighborhood_bound
from p0_benders import canonical_hash, drone_kinds, integer_lshaped_cut, no_good_cut
from scenario_cache import ScenarioCache
from scenario_agents import worker
from structural_cuts import (coverage_cuts, eval_affine_cut,
                             neighborhood_lower_cut, scarcity_weights)


def cvar_tail_density(losses,probs,alpha,tol=1e-12):
    """Return one valid CVaR dual optimizer rho for a discrete distribution."""
    if not 0<=alpha<1:raise ValueError("alpha must lie in [0,1)")
    if abs(sum(probs)-1)>1e-8:raise ValueError("probabilities must sum to one")
    remaining=1-alpha;rho=[0.0]*len(losses)
    # Stable index tie-break makes runs reproducible.  Ties admit many optima.
    for o in sorted(range(len(losses)),key=lambda i:(-losses[i],i)):
        take=min(probs[o],remaining)
        if probs[o]>tol:rho[o]=take/(probs[o]*(1-alpha))
        remaining-=take
        if remaining<=tol:break
    if remaining>1e-9:raise ValueError("insufficient positive probability mass")
    if abs(sum(p*r for p,r in zip(probs,rho))-1)>1e-8:raise AssertionError("tail-density normalization")
    return rho


def _zmap(c,z):
    kk=len(drone_kinds(c));return {(j,k):z[j*kk+k] for j in range(len(c["bases"])) for k in range(kk)}


def _run_payloads(payloads,workers,cache=None):
    ready=[];missing=[]
    for p in payloads:
        hit=cache.get(p) if cache else None
        if hit is None:missing.append(p)
        else:ready.append(hit)
    if workers==1:fresh=[worker(p) for p in missing]
    else:
        with cf.ProcessPoolExecutor(max_workers=workers) as pool:fresh=list(pool.map(worker,missing))
    if cache:
        cache.put_many(list(zip(missing,fresh)))
    return ready+fresh


def run_adaptive_lbbd(instance_path,master_solver="highs",sub_solver="highs",
                      workers=1,batch_size=16,seconds=120,max_iterations=1000,
                      abs_tol=1e-8,rel_tol=1e-8,use_coverage=True,
                      use_neighborhood=True,neighborhood_radius=1,
                      max_pattern_enumeration=5000,output=None,
                      priority_mode="tail_violation",tail_update_frequency=1,
                      persistent_cache_path=None,adaptive_radius=False,
                      radius_min_binding_rate=.05,neighborhood_solver="highs",
                      subproblem_backend="route_milp"):
    path=Path(instance_path).resolve();c=json.loads(path.read_text(encoding="utf8"))
    no=len(c["winds"]);probs=[w["prob"] for w in c["winds"]]
    cuts=[];cut_hashes=set();cache={};logs=[];incumbent=None;UB=math.inf;last_LB=-math.inf
    rho=[0.0]*no;started=time.perf_counter();status="ITERATION_LIMIT";complete_candidates=0
    solve_time=[1.0]*no;cache_db=ScenarioCache(persistent_cache_path) if persistent_cache_path else None
    if use_coverage:
        for o,w in enumerate(c["winds"]):
            for cut in coverage_cuts(c,w,w.get("scenario_id",f"W{o:03d}")):
                h=_cut_hash(cut)
                if h not in cut_hashes:cut_hashes.add(h);cuts.append(cut)
    radius_policy=AdaptiveRadius(neighborhood_radius,0,radius_min_binding_rate) if adaptive_radius else None
    weights=scarcity_weights(c)
    pending_neighborhood=[]

    for iteration in range(1,max_iterations+1):
        master=solve_master(c,cuts,master_solver,seconds)
        if master["status"]=="INFEASIBLE":
            status="INFEASIBLE" if incumbent is None else "UNVERIFIED_MASTER";break
        if master["status"]!="OPTIMAL":status="UNVERIFIED_MASTER";break
        if radius_policy and pending_neighborhood:
            znow=_zmap(c,master["z"]);active=0
            for cut in pending_neighborhood:
                o=cut["scenario_index"]
                if master["theta"][o]-eval_affine_cut(cut,znow)<=1e-7:active+=1
            radius_policy.observe(active/len(pending_neighborhood),len(pending_neighborhood))
            pending_neighborhood=[]
        LB=max(last_LB,master["best_bound"]);last_LB=LB
        gap=UB-LB if math.isfinite(UB) else math.inf
        if incumbent is not None and (gap<=abs_tol or gap/max(1,abs(UB))<=rel_tol):
            status="OPTIMAL";logs.append(dict(iteration=iteration,LB=LB,UB=UB,
                full_scenario_certification=True,master_only_termination=True,total_cuts=len(cuts),
                elapsed_seconds=time.perf_counter()-started));break
        z=master["z"];zhash=canonical_hash(z);entry=cache.setdefault(zhash,{"z":z,"results":{},"infeasible":False})
        unresolved=[o for o in range(no) if o not in entry["results"] and probs[o]>0]
        if not unresolved:
            # A fully cut pattern should not remain strictly underestimated.
            raise AssertionError("master revisited a fully certified inexact pattern")
        if incumbent is None:
            ordered=sorted(unresolved,key=lambda o:(-probs[o],o));take=ordered
        else:
            inc_loss=incumbent["losses"]
            def score(o):
                if priority_mode=="probability":return probs[o]
                importance=probs[o]*(1+c["risk_weight"]*rho[o])
                if priority_mode=="tail":return importance
                predicted_violation=max(0.0,inc_loss[o]-master["theta"][o])
                value=importance*(1+predicted_violation)
                if priority_mode=="tail_violation_time":value/=max(solve_time[o],1e-6)
                elif priority_mode!="tail_violation":raise ValueError("unknown priority_mode")
                return value
            ordered=sorted(unresolved,key=lambda o:(-score(o),o));take=ordered[:batch_size]
        all_payloads=_payloads(path,c,z,sub_solver,seconds,True,iteration)
        for p in all_payloads:
            p["backend"]=subproblem_backend
            p["model_version"]+=f"-{subproblem_backend}"
        payloads=[all_payloads[o] for o in take];results=_run_payloads(payloads,workers,cache_db)
        expected={(p["iteration_id"],p["z_hash"],p["scenario_id"]) for p in payloads}
        got={(r["iteration_id"],r["z_hash"],r["scenario_id"]) for r in results}
        if got!=expected or len(results)!=len(payloads):raise RuntimeError("stale/missing/duplicate scenario result")
        new=[];batch_status=[]
        for r in results:
            o=r["scenario_index"];entry["results"][o]=r
            observed=r.get("lp",{}).get("seconds",0)+r.get("milp",{}).get("seconds",0)
            if observed>0:solve_time[o]=.7*solve_time[o]+.3*observed
            if r["lp"]["status"]=="OPTIMAL":
                cut=dict(r["lp"]["cut"],scenario_id=r["scenario_id"],scenario_index=o,
                         source_solver=sub_solver,source_z_hash=zhash);new.append(cut)
            elif r["lp"].get("farkas_ray_available"):
                cut=dict(r["lp"]["farkas_cut"],scenario_id=r["scenario_id"],scenario_index=o,
                         source_solver=sub_solver,source_z_hash=zhash);new.append(cut)
            if r["lp"]["status"]=="INFEASIBLE" or r.get("milp",{}).get("status")=="INFEASIBLE":entry["infeasible"]=True
            elif r["lp"]["status"]!="OPTIMAL" or r.get("milp",{}).get("status")!="OPTIMAL":
                status="UNVERIFIED_SUBPROBLEM";break
            else:
                ic=integer_lshaped_cut(r["milp"]["objective"],0.0,_zmap(c,z))
                ic.update(scenario_id=r["scenario_id"],scenario_index=o,
                          source_solver=sub_solver,source_z_hash=zhash);new.append(ic)
                if use_neighborhood and (radius_policy is None or radius_policy.radius>0):
                    radius=radius_policy.radius if radius_policy else neighborhood_radius
                    oracle=local_neighborhood_bound(c,c["winds"][o],_zmap(c,z),radius,
                        neighborhood_solver,True,seconds,weights)
                    if oracle["status"]=="OPTIMAL":
                        nc=neighborhood_lower_cut(_zmap(c,z),radius,oracle["lower_bound"],0.0,
                                                  r["scenario_id"],o,weights)
                        nc.update(oracle="local LP structural bound",oracle_seconds=oracle["seconds"]);new.append(nc)
            batch_status.append(dict(index=o,id=r["scenario_id"],lp=r["lp"]["status"],
                                     milp=r.get("milp",{}).get("status"),
                                     pricing_iterations=r.get("lp",{}).get("pricing_iterations"),
                                     initial_columns=r.get("lp",{}).get("initial_columns"),
                                     final_columns=r.get("lp",{}).get("final_columns")))
        if status=="UNVERIFIED_SUBPROBLEM":break
        if entry["infeasible"]:
            ng=no_good_cut(_zmap(c,z));ng.update(source_z_hash=zhash);new.append(ng)
        added={}
        for cut in new:
            h=_cut_hash(cut)
            if h not in cut_hashes:
                cut_hashes.add(h);cuts.append(cut);added[cut["kind"]]=added.get(cut["kind"],0)+1
                if cut["kind"]=="NEIGHBORHOOD_LB":pending_neighborhood.append(cut)
        complete=entry["infeasible"] or all(o in entry["results"] for o in range(no) if probs[o]>0)
        candidate=None
        if complete and not entry["infeasible"]:
            losses=[entry["results"][o]["milp"]["objective"] for o in range(no)]
            candidate=risk_value(c,losses)
            complete_candidates+=1
            if candidate["objective"]<UB:
                UB=candidate["objective"];incumbent=dict(z=z,y=master["y"],losses=losses,
                    risk=candidate,iteration=iteration,fully_certified_scenarios=no,
                    certificates=[dict(index=o,scenario_id=entry["results"][o]["scenario_id"],
                        status=entry["results"][o]["milp"]["status"],
                        objective=entry["results"][o]["milp"]["objective"],
                        best_bound=entry["results"][o]["milp"].get("best_bound"),
                        gap=entry["results"][o]["milp"].get("gap"),
                        route_set_status=entry["results"][o]["milp"].get("route_set_status"),
                        independent_check_passed=entry["results"][o]["milp"].get("independent_check",{}).get("passed"))
                        for o in range(no)])
                if complete_candidates%tail_update_frequency==0:
                    rho=cvar_tail_density(losses,probs,c["alpha"]) if c["risk_weight"] else [0.0]*no
        gap=UB-LB if math.isfinite(UB) else math.inf
        logs.append(dict(iteration=iteration,LB=LB,UB=None if not math.isfinite(UB) else UB,
                         z_hash=zhash,batch_size=len(take),batch_indices=take,
                         batch_status=batch_status,scenario_pairs_cached=sum(len(v["results"]) for v in cache.values()),
                         deployment_scenarios_complete=complete,candidate=candidate,cuts_added=added,
                         total_cuts=len(cuts),tail_density=rho if incumbent is not None else None,
                         abs_gap=None if not math.isfinite(gap) else gap,
                         elapsed_seconds=time.perf_counter()-started))
    report=dict(status=status,algorithm="tail-adaptive-exact-LBBD",master_solver=master_solver,
                sub_solver=sub_solver,workers=workers,batch_size=batch_size,iterations=iteration,
                LB=last_LB,UB=None if not math.isfinite(UB) else UB,
                incumbent=incumbent,scenario_pairs_solved=sum(len(v["results"]) for v in cache.values()),
                patterns_touched=len(cache),coverage_cuts=use_coverage,
                neighborhood_cuts=use_neighborhood,priority_mode=priority_mode,
                subproblem_backend=subproblem_backend,
                tail_update_frequency=tail_update_frequency,
                adaptive_radius_history=None if radius_policy is None else radius_policy.history,
                cache=None if cache_db is None else cache_db.stats(),logs=logs,seconds=time.perf_counter()-started,
                exactness_certificate=(status=="OPTIMAL" and incumbent is not None and
                                       incumbent["fully_certified_scenarios"]==no and
                                       abs(UB-last_LB)<=max(abs_tol,rel_tol*max(1,abs(UB)))),
                exactness_conditions=["all cuts are globally valid","UB uses all positive-probability scenarios",
                                      "termination compares valid master LB with fully certified UB",
                                      "stale or mismatched agent replies are rejected"])
    report["instance_sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
    report["data_version"]=c.get("wind_data_version",c.get("version"))
    if incumbent is not None:
        report["incumbent_scenario_certification"]=incumbent["certificates"]
    if output:
        out=Path(output);out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    if cache_db:cache_db.close()
    return report
