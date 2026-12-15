"""Native COPT DualFarkas extraction and sign-calibration regression."""
import json
from pathlib import Path

from lbbd import risk_value, run_benders
from p0_benders import eval_cut, solve_subproblem
from p0_micro_truth import feasible_z, recourse
from test_p0 import make_four_cases
from verify import cases

ROOT=Path(__file__).resolve().parent;OUT=ROOT/"results"/"algorithm_validation"


def main():
    partial=make_four_cases()["partial_z_infeasible"];zs=feasible_z(partial)
    solved=[solve_subproblem(partial,0,z,True,"copt",60) for z in zs]
    infeasible=[(i,r) for i,r in enumerate(solved) if r["status"]=="INFEASIBLE"]
    feasible=[i for i,r in enumerate(solved) if r["status"]=="OPTIMAL"]
    assert len(infeasible)==len(feasible)==1
    zi,r=infeasible[0];cert=r["farkas_certificate"];cut=r["farkas_cut"]
    values=[float(eval_cut(cut,z)) for z in zs]
    assert cert["available"] and cert["copt_raw_to_nonnegative_multiplier"]==-1.0
    assert cert["min_multiplier"]>=-1e-8 and cert["max_stationarity_residual"]<=1e-7
    assert values[zi]<-1e-7 and all(values[i]>=-1e-7 for i in feasible)
    global_bad=cases()["wind_infeasible"];gz=feasible_z(global_bad)[0]
    gr=solve_subproblem(global_bad,0,gz,True,"copt",60)
    assert gr["status"]=="INFEASIBLE" and gr["farkas_ray_available"]
    assert all(abs(a)<=1e-12 for a in gr["farkas_cut"]["coefficients"].values())
    OUT.mkdir(parents=True,exist_ok=True)
    partial_path=OUT/"partial_pattern_farkas_instance.json"
    partial_path.write_text(json.dumps(partial,indent=2),encoding="utf8")
    loop=run_benders(partial_path,"lbbd","copt","copt",1,60,20,
                     output=OUT/"partial_pattern_farkas_lbbd.json")
    feasible_z0=zs[feasible[0]]
    truth_losses=[recourse(partial,w,feasible_z0)["best"]["loss"] for w in partial["winds"]]
    truth=risk_value(partial,truth_losses)["objective"]
    assert loop["status"]=="OPTIMAL" and abs(loop["UB"]-truth)<=1e-7
    assert loop["cut_counts"]["FARKAS"]>=1 and loop["cut_counts"]["NO_GOOD"]>=1
    assert any(row["infeasible"] for row in loop["logs"])
    report={"status":"PASS","solver":"COPT 8 native DualFarkas",
            "calibration":{"raw_multiplier_sign":-1,"reason":"COPT raw ray is negated to obtain lambda>=0 for Ax<=b",
                           "standard":"lambda>=0, A^T lambda=0, lambda^T b(zbar)<0",
                           "necessary_cut":"lambda^T b(z)>=0"},
            "partial_pattern_test":{"infeasible_pattern":zi,"feasible_patterns":feasible,
                                    "cut_values":values,"certificate":cert},
            "global_infeasible_test":{"cut":gr["farkas_cut"],"meaning":"empty feasible first-stage set for this wind fixture"},
            "integrated_lbbd_test":{"status":loop["status"],"objective":loop["UB"],
                                    "truth":truth,"iterations":loop["iterations"],
                                    "cut_counts":loop["cut_counts"]},
            "fallback":"If no algebraically valid native ray is available, return no ray and use a valid LBBD/no-good cut."}
    (OUT/"copt_farkas_validation.json").write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps(report,indent=2))


if __name__=="__main__":main()
