"""P1/P3 mathematical, implementation, and certificate regression suite."""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path

from branch_and_price import solve_branch_and_price
from duty_column_generation import _duty
from label_pricing import price_duties, reduced_cost
from lbbd import build_master, solve_master
from neighborhood_oracle import local_neighborhood_bound
from p0_benders import drone_kinds, integer_lshaped_cut, solve_highs
from p0_micro_truth import drone_plans, feasible_z, kinds, recourse
from structural_cuts import (enumerated_neighborhood_bound, eval_affine_cut,
    neighborhood_lower_cut, scarcity_weights, structural_loss_lower_bound,
    weighted_relocation_distance)
from verify import cases

ROOT=Path(__file__).resolve().parent;OUT=ROOT/"results"/"p3";TOL=1e-7


def labeling(report):
    c=cases()["micro"];rng=random.Random(17);checks=0;dominated=0
    for trial in range(40):
        dual=dict(choose=rng.uniform(-2,2),availability=rng.uniform(-2,0),
            makespan=rng.uniform(-2,2),loss=rng.uniform(-1,2),
            cover=[rng.uniform(-2,2) for _ in c["targets"]],
            completion=[rng.uniform(-2,2) for _ in c["targets"]])
        for w in c["winds"]:
            for k,h in enumerate(kinds(c)):
                for j in range(len(c["bases"])):
                    full=[_duty(k,h,j,q,p) for p,q in enumerate(drone_plans(c,j,h,w))]
                    want=min(reduced_cost(c,d,dual) for d in full)
                    got=price_duties(c,k,h,j,w,dual,60,256)
                    assert got["pricing_closed"] and abs(want-got["minimum_reduced_cost"])<TOL
                    dominated+=got["dominated_rejected"]+got["dominated_removed"];checks+=1
    report["labeling"]=dict(random_dual_oracles=checks,all_minimum_reduced_costs_match=True,
                              dominance_events=dominated)


def branch_price(report):
    c=cases()["micro"];rows=[]
    for zi,z in enumerate(feasible_z(c)):
        for oi,w in enumerate(c["winds"]):
            r=solve_branch_and_price(c,w,z,"highs",60);truth=recourse(c,w,z)
            assert r["status"]=="OPTIMAL" and abs(r["objective"]-truth["best"]["loss"])<TOL
            rows.append(dict(z=zi,scenario=oi,objective=r["objective"],nodes=r["nodes"]))
    assert any(q["nodes"]>1 for q in rows)
    report["branch_and_price"]=dict(rows=rows,all_match_independent_truth=True,
        actual_branching_observed=True,integer_leaf_certificate="complete duty pool")


def neighborhood(report):
    c=copy.deepcopy(cases()["micro"]);c["bases"]=[[0,0],[2500,0],[1200,1800]];c["p"]=2
    c["types"]=[dict(name="H",battery_wh=500,air_cost_per_min=1.2,count=3)]
    c["winds"]=[dict(scenario_id="N",east_ms=5,north_ms=-2,prob=1.)]
    ps=feasible_z(c);z=ps[0];rows=[]
    for radius in range(4):
        enum=enumerated_neighborhood_bound(c,c["winds"][0],z,radius,ps)["lower_bound"]
        milp=local_neighborhood_bound(c,c["winds"][0],z,radius,"highs",False)
        lp=local_neighborhood_bound(c,c["winds"][0],z,radius,"highs",True)
        assert abs(enum-milp["lower_bound"])<TOL and lp["lower_bound"]<=milp["lower_bound"]+TOL
        rows.append(dict(radius=radius,enumerated=enum,milp=milp["lower_bound"],lp=lp["lower_bound"]))
    h=copy.deepcopy(c);h["types"]=[dict(name="rare",battery_wh=500,air_cost_per_min=1.2,count=1),
                                   dict(name="common",battery_wh=500,air_cost_per_min=1.2,count=2)]
    h["p"]=1
    weights=scarcity_weights(h);assert sorted(weights.values())==[1,1,2]
    hps=feasible_z(h);center=hps[0];qvals=[recourse(h,h["winds"][0],q)["best"]["loss"] for q in hps]
    radius=3;inside=[q for q in hps if weighted_relocation_distance(q,center,weights)<=radius]
    nlb=min(structural_loss_lower_bound(h,h["winds"][0],q) for q in inside)
    cut=neighborhood_lower_cut(center,radius,nlb,0,"N",0,weights)
    assert all(eval_affine_cut(cut,q)<=v+TOL for q,v in zip(hps,qvals))
    report["neighborhood_oracle"]=dict(radii=rows,heterogeneous_weights=weights,
        weighted_cut_globally_valid=True)


def highs_presolve_regression(report):
    c=json.loads((ROOT/"results"/"p2_factorial"/"three_bases_instance.json").read_text(encoding="utf8"))
    source=[1,1,1,0,0,0,0,0,0];kk=len(drone_kinds(c));z={(j,k):source[j*kk+k] for j in range(3) for k in range(kk)}
    cut=integer_lshaped_cut(.18667169387253138,0,z);cut.update(scenario_id=c["winds"][0]["scenario_id"],scenario_index=0)
    mdl,_=build_master(c,[cut]);r=solve_highs(mdl,False,60)
    assert r["status"]=="OPTIMAL" and r["presolve_retry"]
    report["highs_presolve_regression"]=dict(false_infeasibility_rejected=True,
        no_presolve_status=r["status"],presolve_retry=r["presolve_retry"])


def cross_solver(report):
    h=json.loads((OUT/"medium_three_bases_highs.json").read_text(encoding="utf8"))
    c=json.loads((OUT/"medium_three_bases_copt.json").read_text(encoding="utf8"))
    assert h["status"]==c["status"]=="OPTIMAL" and h["exactness_certificate"] and c["exactness_certificate"]
    assert h["instance_sha256"]==c["instance_sha256"] and abs(h["UB"]-c["UB"])<1e-10
    assert h["incumbent"]["z"]==c["incumbent"]["z"]
    assert len(h["incumbent_scenario_certification"])==len(c["incumbent_scenario_certification"])==30
    report["medium_cross_solver"]=dict(instance_sha256=h["instance_sha256"],
        highs=dict(objective=h["UB"],bound=h["LB"],status=h["status"]),
        copt=dict(objective=c["UB"],bound=c["LB"],status=c["status"]),same_incumbent=True)


def main():
    OUT.mkdir(parents=True,exist_ok=True);report={"version":"p1-p3-validation-v1-20260910"}
    labeling(report);branch_price(report);neighborhood(report);highs_presolve_regression(report);cross_solver(report)
    report["status"]="PASS";(OUT/"p1_p3_validation.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__":main()
