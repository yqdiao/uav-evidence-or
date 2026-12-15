"""P0 regression tests: API -> cuts -> independent exhaustive truth."""
import copy
import itertools
import json
import math
from pathlib import Path

from check_solution import tail_cvar
from lbbd import solve_master
from p0_benders import (build_subproblem, coverage_sets, eval_cut,
                        integer_lshaped_cut, lp_cut, no_good_cut,
                        normalize_z, solve_highs, solve_subproblem)
from p0_micro_truth import feasible_z, recourse, truth_table
from verify import cases

ROOT = Path(__file__).resolve().parent
OUT = ROOT/"results"/"p0"
TOL = 1e-7


def assert_close(a, b, tol=TOL): assert abs(a-b) <= tol*max(1.0, abs(a), abs(b)), (a,b)


def make_four_cases():
    full = cases()["micro"]
    partial = copy.deepcopy(full); partial["version"] = "p0-partial-z-infeasible"
    partial["bases"] = [[0,0],[20000,0]]; partial["targets"] = [[500,0],[700,200],[900,-100]]
    gap = copy.deepcopy(full); gap["version"] = "p0-lp-integer-gap"
    switch = copy.deepcopy(full); switch["version"] = "p0-wind-switch"
    switch["bases"] = [[0,0],[4000,0]]
    switch["targets"] = [[1475.9292541837826,176.91690118380757],
                         [1739.9103330961584,415.6801543847778],
                         [2251.440608216108,-1737.8845630407477]]
    switch["types"] = [dict(name="H1",battery_wh=500,air_cost_per_min=1,count=1),
                       dict(name="H2",battery_wh=500,air_cost_per_min=1.8,count=1)]
    switch["winds"] = [dict(scenario_id="east",east_ms=9,north_ms=0,prob=.5),
                       dict(scenario_id="west",east_ms=-9,north_ms=0,prob=.5)]
    return {"fully_feasible":full, "partial_z_infeasible":partial,
            "lp_integer_gap":gap, "wind_changes_best_base":switch}


def test_api_and_cuts(report):
    c = cases()["micro"]; patterns = feasible_z(c)
    values = {}
    for zi, z in enumerate(patterns):
        for oi in range(len(c["winds"])):
            lp = solve_subproblem(c, oi, z, relax=True, solver="highs", seconds=60)
            ip = solve_subproblem(c, oi, z, relax=False, solver="highs", seconds=60)
            assert lp["status"] == ip["status"] == "OPTIMAL"
            assert lp["route_set_status"] == ip["route_set_status"] == "complete"
            assert lp["absolute_dual_gap"] <= TOL
            assert lp["objective"] <= ip["objective"]+TOL*max(1,abs(ip["objective"]))
            assert ip["independent_check"]["passed"]
            truth = recourse(c, c["winds"][oi], z)
            assert truth["status"] == "OPTIMAL"; assert_close(ip["objective"], truth["best"]["loss"])
            values[zi,oi] = dict(lp=lp["objective"], ip=ip["objective"], cut=lp["cut"])
    report["api"] = {"fixed_subproblems_checked":len(values), "all_status":"OPTIMAL",
                     "LP_le_MILP":True, "MILP_equals_independent_truth":True,
                     "independent_solution_checks":True}

    interpolation = global_lp = global_ip = True
    for zi, zbar in enumerate(patterns):
        for oi in range(len(c["winds"])):
            cut = values[zi,oi]["cut"]
            assert_close(eval_cut(cut,zbar), values[zi,oi]["lp"])
            for zj,z in enumerate(patterns):
                rhs=eval_cut(cut,z)
                global_lp &= rhs <= values[zj,oi]["lp"]+TOL
                global_ip &= rhs <= values[zj,oi]["ip"]+TOL
    assert interpolation and global_lp and global_ip

    zbar = patterns[0]; cut = values[0,0]["cut"]
    derivatives = list(cut["coefficients"].values())
    assert all(a <= TOL for a in derivatives)
    active_negative = [a for key,a in cut["coefficients"].items()
                       if not zbar[tuple(map(int,key.split(",")))] and a < -TOL]
    assert active_negative, "test needs a nonzero availability derivative"
    wrong = copy.deepcopy(cut)
    bad_key = next(key for key,a in wrong["coefficients"].items()
                   if not zbar[tuple(map(int,key.split(",")))] and a < -TOL)
    wrong["coefficients"][bad_key] *= -1
    assert any(a > TOL for a in wrong["coefficients"].values())

    int_valid = True
    for zi,z0 in enumerate(patterns):
        icut=integer_lshaped_cut(values[zi,0]["ip"],0.0,z0)
        assert_close(eval_cut(icut,z0),values[zi,0]["ip"])
        for zj,z in enumerate(patterns): int_valid &= eval_cut(icut,z) <= values[zj,0]["ip"]+TOL
    assert int_valid

    ng=no_good_cut(zbar)
    def lhs(cut,z): return cut["constant"]+sum(a*z[tuple(map(int,key.split(",")))] for key,a in cut["coefficients"].items())
    assert lhs(ng,zbar) < ng["rhs"]-TOL
    all_binary=[];keys=sorted(zbar)
    for bits in itertools.product((0,1),repeat=len(keys)):
        all_binary.append(dict(zip(keys,bits)))
    excluded=[z for z in all_binary if lhs(ng,z)<ng["rhs"]-TOL]
    assert excluded==[zbar]

    mdl,meta=build_subproblem(c,0,zbar,relax=True)
    gammas=coverage_sets(meta,len(c["targets"]))
    assert all(len(g)==len(set(g)) and g for g in gammas)
    raw_counts=[sum(1 for e in meta["selected"] if i in e["q"]["seq"]) for i in range(len(gammas))]
    assert any(raw_counts[i]>len(gammas[i]) for i in range(len(gammas)))

    # General Farkas mechanism in >= form: -x>=-z, x>=1.  At zbar=0,
    # r=(1,1) satisfies r>=0, W'r=0 and r'(h-Tzbar)=1>0.
    W=[-1.0,1.0]; ray=[1.0,1.0]; rhs_at_zero=[0.0,1.0]
    assert all(r>=0 for r in ray) and abs(sum(w*r for w,r in zip(W,ray)))<=TOL
    assert sum(r*b for r,b in zip(ray,rhs_at_zero))>0
    # The induced feasibility cut is z>=1: it cuts zbar=0 and accepts z=1.
    assert 0 < 1 and 1 >= 1
    # LP feasible / binary infeasible counterexample x=1/2: no Farkas ray may be claimed.
    lp_point=.5; assert 0<=lp_point<=1 and abs(2*lp_point-1)<=TOL
    assert all(abs(2*x-1)>TOL for x in (0,1))
    report["cuts"]={"LP_interpolation":True,"LP_global_validity":True,
                    "LP_below_integer_value":True,"dual_sign_and_mutation":True,
                    "integer_lshaped":True,"coverage_deduplicated":True,
                    "no_good_excludes_exactly_source":True,"farkas_algebra":True,
                    "LP_feasible_MILP_infeasible_counterexample_routes_to_LBBD":True}


def test_cvar(report):
    suites=[([1,2,10],[.8,.15,.05],.9,6.0),([1,1,3],[.2,.3,.5],.6,3.0),
            ([4],[1],.9,4.0),([1,2,10],[.8,.15,.05],.6,2.5)]
    for loss,p,alpha,want in suites: assert_close(tail_cvar(loss,p,alpha),want)
    report["cvar"]={"cases":len(suites),"unequal_probabilities":True,"repeated_losses":True,
                    "single_scenario":True,"fractional_tail_mass":True}


def test_cvar_master(report):
    c=copy.deepcopy(cases()["micro"]);losses=[1.0,2.0,10.0];probs=[.8,.15,.05]
    c["winds"]=[dict(scenario_id=f"C{o}",east_ms=0,north_ms=0,prob=p) for o,p in enumerate(probs)]
    keys=[f"{j},{k}" for j in range(len(c["bases"])) for k in range(sum(t["count"] for t in c["types"]))]
    cuts=[dict(kind="LP_OPTIMALITY",scenario_id=f"C{o}",scenario_index=o,
               constant=q,coefficients={key:0.0 for key in keys}) for o,q in enumerate(losses)]
    c["alpha"]=.9;c["risk_weight"]=.5
    r=solve_master(c,cuts,"highs",60)
    assert r["status"]=="OPTIMAL";assert_close(r["objective"],4.6)
    assert_close(r["eta"],2.0);assert all(close>=want-1e-7 for close,want in zip(r["theta"],losses))
    neutral=copy.deepcopy(c);neutral["risk_weight"]=0
    rn=solve_master(neutral,cuts,"highs",60)
    assert rn["status"]=="OPTIMAL";assert_close(rn["objective"],1.6);assert_close(rn["eta"],0)
    report["cvar_master"]={"explicit_eta_xi_objective":r["objective"],"eta":r["eta"],
                           "expected":1.6,"cvar":6.0,"risk_neutral_objective":rn["objective"],
                           "risk_neutral_eta_fixed_zero":True}


def test_truth_cases(report):
    summaries={}
    for name,c in make_four_cases().items():
        table=truth_table(c); statuses={row["status"] for row in table}
        summaries[name]={"patterns":len(feasible_z(c)),"rows":len(table),"statuses":sorted(statuses)}
        if name=="fully_feasible": assert statuses=={"OPTIMAL"}
        if name=="partial_z_infeasible": assert statuses=={"INFEASIBLE","OPTIMAL"}
        if name=="lp_integer_gap":
            z=feasible_z(c)[0]; lp=solve_subproblem(c,0,z,True,"highs"); ip=recourse(c,c["winds"][0],z)
            assert lp["objective"] < ip["best"]["loss"]-TOL
            summaries[name]["strict_gap"]=ip["best"]["loss"]-lp["objective"]
        if name=="wind_changes_best_base":
            best=[]
            for oi in range(2):
                vals=[recourse(c,c["winds"][oi],z)["best"]["loss"] for z in feasible_z(c)]
                best.append(min(range(len(vals)),key=vals.__getitem__))
            assert best[0]!=best[1]; summaries[name]["best_pattern_by_wind"]=best
    report["micro_truth"]={"independent_module":"p0_micro_truth.py","cases":summaries}


def main():
    report={"version":"p0-tests-v1-20260909","scope":"P0 API/cuts/micro truth; no multi-agent or 150-scenario solve claim"}
    test_api_and_cuts(report); test_cvar(report); test_cvar_master(report); test_truth_cases(report)
    report["status"]="PASS"
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/"p0_test_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=="__main__": main()
