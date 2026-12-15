"""Exact micro duty-column oracle for fixed-deployment scenario recourse.

A column is one drone's complete daily duty: an ordered sequence of feasible
closed sorties, its target-completion times, duty finish, and operating cost.
The LP is solved by restricted-master column generation.  Integer exactness is
certified only with the complete enumerated duty pool; large instances require
branch-and-price (or the existing complete-route MILP) for the final certificate.
"""
from __future__ import annotations

import math

from p0_benders import (LinearModel, canonical_hash, drone_kinds, normalize_z,
                        solve_copt, solve_highs, validate_first_stage)
from p0_micro_truth import drone_plans
from label_pricing import price_duties
from structural_cuts import (construct_singleton_recourse,
                             recourse_feasible_by_singletons, singleton)


def _duty(k, h, j, plan, ordinal):
    routes=tuple(tuple(q["seq"]) for q in plan["routes"])
    return dict(id=f"d{k}_{j}_{ordinal}",drone=k,kind=h,home=j,mask=int(plan["mask"]),
                finish=float(plan["finish"]),fee=float(plan["fee"]),
                completion={int(i):float(v) for i,v in plan["completion"].items()},
                routes=routes)


def enumerate_duties(c, wind, max_targets=8):
    """Complete enumerative pricing universe, intended for proof-scale instances."""
    if len(c["targets"])>max_targets:
        raise ValueError("complete duty enumeration is limited to proof-scale instances")
    hs=drone_kinds(c);out={k:[] for k in range(len(hs))}
    for k,h in enumerate(hs):
        for j in range(len(c["bases"])):
            seen=set()
            for ordinal,plan in enumerate(drone_plans(c,j,h,wind)):
                sig=(plan["mask"],tuple(tuple(q["seq"]) for q in plan["routes"]))
                if sig in seen:continue
                seen.add(sig);out[k].append(_duty(k,h,j,plan,ordinal))
    return out


def _initial_pool(c,wind,z):
    """Scalable seed: empty/singleton duties plus one feasible partition."""
    hs=drone_kinds(c);chosen={k:[] for k in range(len(hs))}
    for k,h in enumerate(hs):
        for j in range(len(c["bases"])):
            chosen[k].append(dict(id=f"I{k}_{j}_empty",drone=k,kind=h,home=j,mask=0,
                                  finish=0.0,fee=0.0,completion={},routes=()))
            for i in range(len(c["targets"])):
                q=singleton(c,wind,j,h,i)
                if q is not None:
                    chosen[k].append(dict(id=f"I{k}_{j}_single_{i}",drone=k,kind=h,home=j,
                        mask=1<<i,finish=q["duration"],fee=q["fee"],
                        completion={i:q["completion"]},routes=((i,),)))
    proof=construct_singleton_recourse(c,wind,z)
    by_k={k:[] for k in chosen}
    for q in sorted(proof["routes"],key=lambda x:(x["drone"],x["slot"])):
        by_k[q["drone"]].append(tuple(q["targets"]))
    for k,seqs in by_k.items():
        if not seqs:continue
        home=next(j for j in range(len(c["bases"])) if z[j,k])
        h=hs[k];finish=fee=0.0;completion={};first=True
        for seq in seqs:
            q=singleton(c,wind,home,h,seq[0]);begin=finish+(0 if first else c["turn_min"])
            completion[seq[0]]=begin+q["completion"];finish=begin+q["duration"]
            fee+=q["fee"]+(0 if first else c["turn_cost"]);first=False
        match=dict(id=f"I{k}_{home}_proof",drone=k,kind=h,home=home,
                   mask=sum(1<<seq[0] for seq in seqs),finish=finish,fee=fee,
                   completion=completion,routes=tuple(seqs))
        if all(d["routes"]!=match["routes"] or d["home"]!=home for d in chosen[k]):chosen[k].append(match)
    return chosen


def build_duty_master(c,z,pool,relax=True):
    z=validate_first_stage(c,normalize_z(c,z));n=len(c["targets"]);hs=drone_kinds(c)
    max_finish=max((d["finish"] for duties in pool.values() for d in duties),default=0.0)
    mdl=LinearModel();loss=mdl.var("loss",cost=1);T=mdl.var("T",ub=max_finish)
    C=[mdl.var(f"C_{i}",ub=max_finish) for i in range(n)]
    L=[mdl.var(f"L_{i}",ub=max_finish) for i in range(n)]
    lam={}
    for k,duties in pool.items():
        for d in duties:lam[k,d["id"]]=mdl.var(f"lam_{d['id']}",ub=1,integer=not relax)

    rows={"choose":{},"availability":{},"makespan":{},"cover":{},"completion":{}}
    for k,duties in pool.items():
        rows["choose"][k]=mdl.row(f"choose_{k}",[(lam[k,d["id"]],1) for d in duties],1,1)
        rows["makespan"][k]=mdl.row(f"makespan_{k}",[(T,1)]+[(lam[k,d["id"]],-d["finish"]) for d in duties],lb=0)
        for j in range(len(c["bases"])):
            rows["availability"][j,k]=mdl.row(
                f"availability_{j}_{k}",[(lam[k,d["id"]],1) for d in duties if d["home"]==j],ub=z[j,k])
    for i in range(n):
        cover=[];completion=[(C[i],1)]
        for k,duties in pool.items():
            for d in duties:
                if d["mask"]&(1<<i):
                    cover.append((lam[k,d["id"]],1));completion.append((lam[k,d["id"]],-d["completion"][i]))
        rows["cover"][i]=mdl.row(f"cover_{i}",cover,1,1)
        rows["completion"][i]=mdl.row(f"completion_{i}",completion,0,0)
        mdl.row(f"lateness_{i}",[(L[i],1),(C[i],-1)],lb=-c["deadlines_min"][i])
    cost_terms=[]
    for k,duties in pool.items():
        cost_terms.extend((lam[k,d["id"]],d["fee"]) for d in duties)
    ptotal=sum(c["priority"])
    loss_terms=[(loss,1),(T,-c["theta"]/c["t_ref"])]
    loss_terms.extend((L[i],-c["theta"]*c["beta_l"]*c["priority"][i]/(c["t_ref"]*ptotal)) for i in range(n))
    loss_terms.extend((v,-(1-c["theta"])*a/c["c_ref"]) for v,a in cost_terms)
    rows["loss"]=mdl.row("loss_definition",loss_terms,0,0)
    return mdl,dict(z=z,rows=rows,lam=lam,loss=loss,T=T,C=C,L=L,pool=pool)


def _column_coefficients(c,d,rows):
    a={rows["choose"][d["drone"]]:1.0,
       rows["availability"][d["home"],d["drone"]]:1.0,
       rows["makespan"][d["drone"]]:-d["finish"],
       rows["loss"] :-(1-c["theta"])*d["fee"]/c["c_ref"]}
    for i in range(len(c["targets"])):
        if d["mask"]&(1<<i):
            a[rows["cover"][i]]=1.0;a[rows["completion"][i]]=-d["completion"][i]
    return a


def _solve(mdl,relax,solver,seconds):
    return solve_highs(mdl,relax,seconds) if solver=="highs" else solve_copt(mdl,relax,seconds)


def _decode(c,meta,result):
    if result.get("x") is None:return None
    x=result["x"]
    picked=[]
    for k,duties in meta["pool"].items():
        for d in duties:
            if x[meta["lam"][k,d["id"]]]>.5:picked.append(d)
    return dict(loss=x[meta["loss"]],finish_min=x[meta["T"]],
                completion_min=[x[v] for v in meta["C"]],
                tardiness_min=[x[v] for v in meta["L"]],duties=picked)


def solve_duty_recourse(c,wind,z,solver="highs",seconds=120,max_cg_iterations=100,
                        add_all_negative=True):
    """Run LP column generation and complete-pool integer certification."""
    z=validate_first_stage(c,normalize_z(c,z))
    if not recourse_feasible_by_singletons(c,wind,z):
        return dict(status="INFEASIBLE",reason="singleton coverage characterization",
                    pricing_closed=True,integer_pool_complete=True)
    pool=_initial_pool(c,wind,z)
    logs=[];pricing_closed=False
    for it in range(1,max_cg_iterations+1):
        mdl,meta=build_duty_master(c,z,pool,True);res=_solve(mdl,True,solver,seconds)
        if res["status"]!="OPTIMAL":
            return dict(status="UNVERIFIED",stage="restricted_master",result=res,logs=logs)
        pool_ids={(k,d["home"],d["routes"]) for k,duties in pool.items() for d in duties}
        priced=[];pricing_stats=[];all_closed=True;minimum_rc=math.inf
        for k,h in enumerate(drone_kinds(c)):
            for j in range(len(c["bases"])):
                dual=dict(choose=res["row_marginals"][meta["rows"]["choose"][k]],
                          availability=res["row_marginals"][meta["rows"]["availability"][j,k]],
                          makespan=res["row_marginals"][meta["rows"]["makespan"][k]],
                          loss=res["row_marginals"][meta["rows"]["loss"]],
                          cover=[res["row_marginals"][meta["rows"]["cover"][i]] for i in range(len(c["targets"]))],
                          completion=[res["row_marginals"][meta["rows"]["completion"][i]] for i in range(len(c["targets"]))])
                pr=price_duties(c,k,h,j,wind,dual,seconds,64)
                all_closed &= pr["pricing_closed"]
                if pr["minimum_reduced_cost"] is not None:minimum_rc=min(minimum_rc,pr["minimum_reduced_cost"])
                pricing_stats.append(dict(drone=k,home=j,minimum_reduced_cost=pr["minimum_reduced_cost"],
                    pricing_closed=pr["pricing_closed"],duty_labels=pr.get("duty_labels"),
                    route_labels=pr.get("route_stats",{}).get("labels_processed"),
                    dominated=pr.get("dominated_rejected",0)+pr.get("dominated_removed",0),seconds=pr["seconds"]))
                for d in pr["negative_columns"]:
                    if (k,j,d["routes"]) not in pool_ids:priced.append((d["reduced_cost"],k,d))
        priced.sort(key=lambda x:x[0])
        logs.append(dict(iteration=it,objective=res["objective"],pool_size=len(pool_ids),
                         negative_columns=len(priced),most_negative=None if not priced else priced[0][0],
                         minimum_reduced_cost=minimum_rc,pricing_closed=all_closed,
                         label_pricing=pricing_stats))
        if not all_closed:return dict(status="UNVERIFIED",stage="pricing_time_limit",logs=logs)
        if not priced:
            pricing_closed=True;cg_res=res;cg_meta=meta;break
        additions=priced if add_all_negative else priced[:1]
        for _,k,d in additions:pool[k].append(d)
    else:
        return dict(status="UNVERIFIED",stage="pricing_iteration_limit",logs=logs)

    universe=enumerate_duties(c,wind)
    full_mdl,full_meta=build_duty_master(c,z,universe,True)
    full_lp=_solve(full_mdl,True,solver,seconds)
    int_mdl,int_meta=build_duty_master(c,z,universe,False)
    integer=_solve(int_mdl,False,solver,seconds)
    if full_lp["status"]!="OPTIMAL" or integer["status"]!="OPTIMAL":
        return dict(status="UNVERIFIED",stage="complete_pool",full_lp=full_lp,integer=integer,logs=logs)
    if abs(cg_res["objective"]-full_lp["objective"])>1e-7*max(1,abs(full_lp["objective"])):
        raise AssertionError("pricing closure does not match complete duty LP")
    coeff={(j,k):full_lp["row_marginals"][full_meta["rows"]["availability"][j,k]]
           for j in range(len(c["bases"])) for k in range(len(drone_kinds(c)))}
    if any(v>1e-7 for v in coeff.values()):raise AssertionError("availability derivative sign")
    cut=dict(kind="LP_OPTIMALITY",constant=full_lp["objective"]-sum(coeff[q]*z[q] for q in coeff),
             coefficients={f"{j},{k}":v for (j,k),v in coeff.items()},
             source_value=full_lp["objective"],source="duty-column-generation")
    return dict(status="OPTIMAL",pricing_closed=pricing_closed,integer_pool_complete=True,
                integer_certification="complete enumerated duty pool",
                cg_lp_objective=cg_res["objective"],full_lp_objective=full_lp["objective"],
                integer_objective=integer["objective"],cg_iterations=len(logs),
                initial_pool_size=logs[0]["pool_size"],final_pool_size=logs[-1]["pool_size"],
                universe_size=sum(map(len,universe.values())),lp_cut=cut,logs=logs,
                integer_solution=_decode(c,int_meta,integer),
                fingerprint=canonical_hash(dict(z=z,wind=wind,universe={k:[d["id"] for d in v] for k,v in universe.items()})))
