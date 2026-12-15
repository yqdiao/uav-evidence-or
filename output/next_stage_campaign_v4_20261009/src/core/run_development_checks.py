import copy
import json
from pathlib import Path

from campaign_solver import solve_instance,save_json,check_joint_feasibility,evaluate_deployment
from p0_benders import solve_subproblem
from p0_micro_truth import feasible_z,recourse
from verify import cases
from validate_structural_upgrade import theorem_checks,neighborhood_checks,column_checks

ROOT=Path(__file__).resolve().parents[1]

def main():
    report={"scope":"Development correctness checks, not held-out experiments",
            "new_independent_oracle":True}
    theorem_checks(report);neighborhood_checks(report);column_checks(report)
    c=cases()["micro"]
    variants=[]
    for policy in ["after_full_certification","after_each_batch"]:
        for workers in [1,2]:
            r=solve_instance(c,budget=10,workers=workers,policy=policy,batch_size=1,
                             output=ROOT/f"results/dev_{policy}_{workers}.json")
            assert r["tolerance_certified"],r["status"]
            assert abs(r["UB"]-1.1089075803783994)<1e-7,r["UB"]
            assert r["master_calls"]<=(3 if policy=="after_full_certification" else 7)
            assert r["certified_pairs"]<=6
            variants.append({k:r[k] for k in ["master_resolve_policy","workers","UB","LB","master_calls","certified_pairs","seconds"]})
    report["new_driver"]=variants
    overdue=copy.deepcopy(c);overdue["deadlines_min"]=[-1000,-900,-800]
    z=feasible_z(overdue)[0]
    a=solve_subproblem(overdue,0,z,False,"highs",10)
    b=recourse(overdue,overdue["winds"][0],z)
    assert a["status"]=="OPTIMAL" and abs(a["objective"]-b["best"]["loss"])<1e-7
    report["negative_deadlines"]={"status":a["status"],"objective":a["objective"],"enumeration":b["best"]["loss"]}
    joint=copy.deepcopy(c);joint.update(bases=[[0,0],[20000,0]],targets=[[100,0],[20100,0]],
        service_min=[1,1],deadlines_min=[30,30],priority=[1,1],
        winds=[{"east_ms":0,"north_ms":0,"prob":1}])
    gate=check_joint_feasibility(joint,5)
    assert gate["status"]=="INFEASIBLE"
    report["individually_reachable_but_joint_infeasible"]=gate
    deadline=solve_instance(c,budget=.02,workers=1,output=ROOT/"results/dev_deadline.json")
    assert deadline["status"] in ("TIME_LIMIT","TOLERANCE_CERTIFIED")
    if deadline["incumbent"]:
        r=evaluate_deployment(c,deadline["incumbent"]["z"],10)
        assert r["feasible"] and r["upper"]["objective"]<=deadline["UB"]+1e-7
    report["deadline"]={k:deadline[k] for k in ["status","LB","UB","seconds","deadline_overrun_seconds"]}
    report["status"]="PASS"
    save_json(ROOT/"results/development_correctness.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ["duty_column_generation_highs"]},indent=2),flush=True)

if __name__=="__main__":main()
