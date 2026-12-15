"""Independent regression checks for the structural/tail/column upgrade."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

from adaptive_lbbd import cvar_tail_density, run_adaptive_lbbd
from duty_column_generation import solve_duty_recourse
from p0_benders import arc, integer_lshaped_cut, solve_subproblem
from p0_micro_truth import feasible_z, recourse
from structural_cuts import (construct_singleton_recourse, enumerated_neighborhood_bound,
                             eval_affine_cut, neighborhood_lower_cut,
                             recourse_feasible_by_singletons, relocation_distance,
                             structural_loss_lower_bound)
from test_p0 import make_four_cases
from verify import cases

ROOT=Path(__file__).resolve().parent;OUT=ROOT/"results"/"structural_upgrade";TOL=1e-7


def close(a,b):return abs(a-b)<=TOL*max(1,abs(a),abs(b))


def theorem_checks(report):
    rows=0;feasible=0;infeasible=0
    for cname,c in make_four_cases().items():
        for z in feasible_z(c):
            for w in c["winds"]:
                truth=recourse(c,w,z);characterized=recourse_feasible_by_singletons(c,w,z)
                assert characterized==(truth["status"]=="OPTIMAL"),(cname,w.get("scenario_id"))
                rows+=1
                if characterized:
                    sol=construct_singleton_recourse(c,w,z);assert sol is not None
                    feasible+=1
                else:infeasible+=1
    # Direct wind-time subadditivity on every point triple in the base case.
    c=cases()["micro"];triangles=0
    pts=c["bases"]+c["targets"]
    for w in c["winds"]:
        for a in pts:
            for b in pts:
                for d in pts:
                    lhs=arc(a,d,w,c);rhs=arc(a,b,w,c)+arc(b,d,w,c)
                    if math.isfinite(rhs):assert lhs<=rhs+1e-9*max(1,rhs)
                    triangles+=1
    report["singleton_feasibility_theorem"]=dict(rows=rows,feasible=feasible,infeasible=infeasible,
        equivalence_with_independent_integer_enumeration=True,constructive_schedules_checked=feasible,
        wind_gauge_triangle_tests=triangles)


def neighborhood_checks(report):
    c=copy.deepcopy(cases()["micro"]);c["bases"]=[[0,0],[2500,0],[1200,1800]];c["p"]=2
    c["types"]=[dict(name="H",battery_wh=500,air_cost_per_min=1.2,count=3)]
    c["winds"]=[dict(scenario_id="N",east_ms=5,north_ms=-2,prob=1.0)]
    patterns=feasible_z(c);values=[]
    for z in patterns:
        q=recourse(c,c["winds"][0],z);assert q["status"]=="OPTIMAL"
        lb=structural_loss_lower_bound(c,c["winds"][0],z)
        assert lb<=q["best"]["loss"]+TOL;values.append(q["best"]["loss"])
    center=patterns[0];oracle=enumerated_neighborhood_bound(c,c["winds"][0],center,1,patterns)
    cut=neighborhood_lower_cut(center,1,oracle["lower_bound"],0.0,"N",0)
    inside=[]
    for z,q in zip(patterns,values):
        rhs=eval_affine_cut(cut,z);assert rhs<=q+TOL
        if relocation_distance(z,center)<=1+TOL:
            inside.append(rhs);assert rhs>0
    assert len(inside)>1
    point=integer_lshaped_cut(values[0],0.0,center)
    nontrivial_neighborhood=sum(eval_affine_cut(cut,z)>TOL for z in patterns)
    nontrivial_point=sum(eval_affine_cut(point,z)>TOL for z in patterns)
    assert nontrivial_neighborhood>nontrivial_point
    report["neighborhood_cut"]=dict(patterns=len(patterns),radius=1,
        patterns_inside=sum(relocation_distance(z,center)<=1+TOL for z in patterns),
        neighborhood_lb=oracle["lower_bound"],globally_valid=True,
        nontrivial_patterns=nontrivial_neighborhood,point_cut_nontrivial_patterns=nontrivial_point)


def column_checks(report,solver="highs"):
    c=cases()["micro"];rows=[]
    for zi,z in enumerate(feasible_z(c)):
        for oi,w in enumerate(c["winds"]):
            duty=solve_duty_recourse(c,w,z,solver=solver,seconds=60)
            arc_milp=solve_subproblem(c,oi,z,False,solver,60)
            truth=recourse(c,w,z)
            assert duty["status"]==arc_milp["status"]==truth["status"]=="OPTIMAL"
            assert close(duty["cg_lp_objective"],duty["full_lp_objective"])
            assert close(duty["integer_objective"],arc_milp["objective"])
            assert close(duty["integer_objective"],truth["best"]["loss"])
            rows.append(dict(z=zi,scenario=oi,cg_lp=duty["cg_lp_objective"],
                             integer=duty["integer_objective"],iterations=duty["cg_iterations"],
                             initial=duty["initial_pool_size"],final=duty["final_pool_size"],
                             universe=duty["universe_size"]))
    report[f"duty_column_generation_{solver}"]=dict(rows=rows,pricing_closed_all=True,
        complete_pool_integer_matches_route_MILP=True,integer_matches_independent_enumeration=True)


def tail_checks(report):
    losses=[1,2,10];probs=[.8,.15,.05];alpha=.9
    rho=cvar_tail_density(losses,probs,alpha)
    assert all(0<=v<=1/(1-alpha)+TOL for v in rho)
    assert close(sum(p*r for p,r in zip(probs,rho)),1)
    assert close(sum(p*r*q for p,r,q in zip(probs,rho,losses)),6)
    micro=ROOT/"results"/"micro"/"instance.json"
    adaptive=run_adaptive_lbbd(micro,workers=2,batch_size=1,seconds=60,
                               output=OUT/"adaptive_micro.json")
    assert adaptive["status"]=="OPTIMAL" and adaptive["exactness_certificate"]
    assert close(adaptive["UB"],1.108907580378399)
    report["tail_adaptive_lbbd"]=dict(rho=rho,cvar_dual_value=6,
        objective=adaptive["UB"],iterations=adaptive["iterations"],
        scenario_pairs=adaptive["scenario_pairs_solved"],parallel_workers=2,
        full_scenario_UB_certification=True,LB_equals_UB=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True);report={"version":"structural-upgrade-v1-20260910"}
    theorem_checks(report);neighborhood_checks(report);column_checks(report);tail_checks(report)
    report["status"]="PASS"
    (OUT/"structural_upgrade_validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":main()

