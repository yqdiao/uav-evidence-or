"""Deterministic serial/parallel scenario-agent runner for a fixed deployment."""
import argparse
import concurrent.futures as cf
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

from p0_benders import canonical_hash, solve_subproblem


def file_sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def worker(payload):
    c=json.loads(Path(payload["instance_path"]).read_text(encoding="utf8"))
    if file_sha(payload["instance_path"])!=payload["instance_sha256"]: raise RuntimeError("instance hash mismatch")
    z=payload["z"]
    if canonical_hash(z)!=payload["z_hash"]: raise RuntimeError("z hash mismatch")
    oi=payload["scenario_index"]
    if c["winds"][oi].get("scenario_id",f"W{oi:03d}")!=payload["scenario_id"]: raise RuntimeError("scenario key mismatch")
    out={"iteration_id":payload["iteration_id"],"z_hash":payload["z_hash"],
         "scenario_id":payload["scenario_id"],"scenario_index":oi,
         "model_version":payload["model_version"],"data_version":payload["data_version"]}
    if payload.get("backend","route_milp")=="duty_column":
        from duty_column_generation import solve_duty_recourse
        q=solve_duty_recourse(c,c["winds"][oi],z,payload["solver"],payload["seconds"])
        if q["status"]=="INFEASIBLE":
            out["lp"]={"status":"INFEASIBLE","route_set_status":"pricing_closed",
                       "farkas_ray_available":False}
            if payload["integer"]:out["milp"]={"status":"INFEASIBLE","route_set_status":"complete"}
            return out
        if q["status"]!="OPTIMAL":
            out["lp"]={"status":"ERROR","route_set_status":"restricted","farkas_ray_available":False}
            return out
        out["lp"]={"status":"OPTIMAL","objective":q["cg_lp_objective"],"cut":q["lp_cut"],
                   "route_set_status":"pricing_closed","pricing_iterations":q["cg_iterations"],
                   "initial_columns":q["initial_pool_size"],"final_columns":q["final_pool_size"],
                   "universe_columns":q["universe_size"],"seconds":sum(x.get("seconds",0) for x in q["logs"])}
        if payload["integer"]:
            out["milp"]={"status":"OPTIMAL","objective":q["integer_objective"],
                         "best_bound":q["integer_objective"],"gap":0.0,
                         "route_set_status":"complete","solution":None,"seconds":0.0,
                         "integer_certification":q["integer_certification"]}
        return out
    out["lp"]=solve_subproblem(c,oi,z,True,payload["solver"],payload["seconds"])
    if payload["integer"] and out["lp"]["status"] not in ("INFEASIBLE","INF_OR_UNBD","UNBOUNDED","ERROR"):
        out["milp"]=solve_subproblem(c,oi,z,False,payload["solver"],payload["seconds"])
        if out["lp"]["status"]==out["milp"]["status"]=="OPTIMAL":
            if out["lp"]["objective"]>out["milp"]["objective"]+1e-7*max(1,abs(out["milp"]["objective"])):
                raise AssertionError("Q_LP > Q_MILP")
    return out


def run(instance_path,z_path,solver="highs",mode="parallel",workers=4,seconds=120,integer=True,out_path=None):
    instance_path=Path(instance_path).resolve();z_path=Path(z_path).resolve()
    c=json.loads(instance_path.read_text(encoding="utf8"));z=json.loads(z_path.read_text(encoding="utf8"))
    zhash=canonical_hash(z); ihash=file_sha(instance_path); iteration="fixed-z-0001"
    payloads=[dict(iteration_id=iteration,z_hash=zhash,z=z,scenario_id=w.get("scenario_id",f"W{oi:03d}"),
                   scenario_index=oi,model_version="p0-fixed-scenario-api-v1-20260909",
                   data_version="paired-wind-v2-20260907",instance_path=str(instance_path),
                   instance_sha256=ihash,solver=solver,seconds=seconds,integer=integer)
              for oi,w in enumerate(c["winds"])]
    start=time.perf_counter()
    if mode=="serial": results=[worker(p) for p in payloads]
    else:
        with cf.ProcessPoolExecutor(max_workers=workers) as pool: results=list(pool.map(worker,payloads))
    results.sort(key=lambda r:r["scenario_id"])
    expected={(p["iteration_id"],p["z_hash"],p["scenario_id"]) for p in payloads}
    got={(r["iteration_id"],r["z_hash"],r["scenario_id"]) for r in results}
    if got!=expected or len(results)!=len(payloads): raise RuntimeError("missing, duplicate, stale, or mismatched agent result")
    statuses={"lp":{},"milp":{}}
    for r in results:
        for mode_key in ("lp","milp"):
            if mode_key in r: statuses[mode_key][r[mode_key]["status"]]=statuses[mode_key].get(r[mode_key]["status"],0)+1
    report={"status":"COMPLETE" if all(r["lp"]["status"]=="OPTIMAL" and
             (not integer or r["milp"]["status"]=="OPTIMAL") for r in results) else "UNVERIFIED",
            "claim_scope":"150-scenario synthetic API/concurrency smoke; not a Macau large-scale experiment",
            "mode":mode,"workers":1 if mode=="serial" else workers,"solver":solver,"integer":integer,
            "scenario_count":len(results),"iteration_id":iteration,"z_hash":zhash,
            "z":z,"recovered_y":[int(any(z[j*sum(t["count"] for t in c["types"])+k]
                 for k in range(sum(t["count"] for t in c["types"])))) for j in range(len(c["bases"]))],
            "instance":str(instance_path),"instance_sha256":ihash,"elapsed_seconds":time.perf_counter()-start,
            "statuses":statuses,"ordered_scenario_ids":[r["scenario_id"] for r in results],"results":results,
            "environment":{"python":sys.version,"platform":platform.platform()}}
    target=Path(out_path) if out_path else instance_path.with_name(f"agents_{mode}_{solver}.json")
    target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(report,indent=2),encoding="utf8")
    print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("instance");p.add_argument("z")
    p.add_argument("--solver",choices=["highs","copt"],default="highs")
    p.add_argument("--mode",choices=["serial","parallel"],default="parallel")
    p.add_argument("--workers",type=int,default=4);p.add_argument("--seconds",type=float,default=120)
    p.add_argument("--lp-only",action="store_true");p.add_argument("--out")
    a=p.parse_args();run(a.instance,a.z,a.solver,a.mode,a.workers,a.seconds,not a.lp_only,a.out)
