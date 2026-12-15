"""Freeze numeric campaign and derive small scenario configurations transparently."""
import copy
import csv
import hashlib
import json
import math
import shutil
from pathlib import Path
import numpy as np
from rebuild_wind import select,assign,scenario_row
from campaign_solver import save_json

ROOT=Path(__file__).resolve().parents[1]
DATA=Path("typhoon_wind_pipeline/data")

def main():
    config_path=ROOT/"configs/numerical_protocol.json"
    if config_path.exists():
        raise RuntimeError("Protocol already frozen; changes require a new revision")
    raw=ROOT/"data/raw";raw.mkdir(exist_ok=True)
    hashes={}
    for name in ["wind_observations.csv","typhoon_events.csv","holdout_events.csv"]:
        shutil.copyfile(DATA/name,raw/name)
        hashes[name]=hashlib.sha256((raw/name).read_bytes()).hexdigest()
    def read(name):
        with (raw/name).open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))
    obs=read("wind_observations.csv");holdids={r["storm_id"] for r in read("holdout_events.csv")}
    train=[r for r in obs if r["storm_id"] not in holdids]
    usable=[r for r in train if 0<=float(r["wind_speed_ms"])<=10]
    a=np.array([[float(r["wind_speed_ms"]),float(r["wind_dir_deg"])%360] for r in usable])
    idx=np.random.Generator(np.random.PCG64(42)).integers(0,len(a),size=5000)
    draws=a[idx]
    pool=np.random.Generator(np.random.PCG64(42)).choice(5000,size=800,replace=False)
    scenario_sets={}
    for size in [6,30,150]:
        chosen=select(draws[pool],size);reps=draws[pool[chosen]]
        labels,weights,dist=assign(draws,reps)
        rows=[]
        for i,(sp,di) in enumerate(reps):
            if weights[i]<=0:continue
            q=scenario_row(f"W{i:03d}",sp,di,weights[i])
            q["prob"]=q.pop("probability_weight")
            q["representative_training_row"]=int(idx[pool[chosen[i]]])
            q["assigned_draws"]=int(sum(labels==i))
            rows.append(q)
        scenario_sets[size]=rows
        save_json(ROOT/f"data/scenarios_{size}.json",rows)
    hold=[r for r in obs if r["storm_id"] in holdids and 0<=float(r["wind_speed_ms"])<=10]
    eval_winds=[]
    for i,r in enumerate(hold):
        q=scenario_row(f"H{i:03d}",float(r["wind_speed_ms"]),float(r["wind_dir_deg"])%360,1/len(hold))
        q["prob"]=q.pop("probability_weight");q["storm_id"]=r["storm_id"]
        q["timestamp"]=r["timestamp"];eval_winds.append(q)
    save_json(ROOT/"data/scenarios_eval.json",eval_winds)
    archived=json.loads((ROOT/"archive/multistop_v1/results/p0_150/p0_150_smoke_instance.json").read_text())
    err=max(abs(a[k]-b[k]) for a,b in zip(scenario_sets[150],archived["winds"])
            for k in ["east_ms","north_ms","prob"])
    assert len(scenario_sets[150])==150 and err<1e-10,err
    formal=json.loads((ROOT/"src/formal_config.json").read_text())
    mac=json.loads((ROOT/"archive/multistop_v1/instances/MAC-s101-P1-M9-K9.json").read_text())
    refs=[]
    for ri,name in enumerate(["MAC_proxy_A","MAC_proxy_B","uniform_A","uniform_B","clustered","elongated"]):
        c=copy.deepcopy(formal)
        c.update(version=f"controlled-reference-{name}-20261007",
                 winds=scenario_sets[6],wind_data_version="paired-wind-v2-20260907-S6-config",
                 p=1,service_min=[2]*3,deadlines_min=[12]*3,priority=[1]*3)
        rng=np.random.Generator(np.random.PCG64(102001+ri))
        if ri<2:
            c["bases"]=mac["bases"][:6]
            c["targets"]=mac["targets"][ri*3:ri*3+3]
        else:
            c["bases"]=[[0,0],[2000,0],[4000,0],[0,3000],[2000,3000],[4000,3000]]
            if ri in [2,3]:c["targets"]=rng.uniform([300,300],[3700,2700],(3,2)).tolist()
            elif ri==4:c["targets"]=(rng.normal(0,400,(3,2))+[2100,1600]).tolist()
            else:c["targets"]=[[500,500],[2200,600],[4300,450]]
        c["base_ids"]=[f"B{j}" for j in range(6)]
        c["target_ids"]=[f"T{i}" for i in range(3)]
        c["reference_id"]=name
        c["data_scope"]="geographic proxy" if ri<2 else "synthetic controlled geometry"
        c["site_eligibility_status"]="assumed eligible for numerical benchmark"
        save_json(ROOT/f"data/references/{name}.json",c)
        refs.append(name)
    manifest=dict(source_hashes=hashes,observations=len(obs),train=len(train),train_retained=len(usable),
                  train_outside_mass=1-len(usable)/len(train),holdout=len(hold),
                  holdout_storms=sorted(holdids),scenario150_max_error_against_archive=err,
                  scenario_generation="condition first, paired PCG64 bootstrap 5000, selection pool 800, forward selection, assign all 5000",
                  sampling_seed=42,scenario_sizes=[6,30,150],scope="aggregate historical benchmark; not event-specific T0 reconstruction")
    save_json(ROOT/"data/wind_manifest.json",manifest)
    protocol=dict(version="numeric-campaign-20261007-v1",status="frozen_before_confirmatory_runs",
        geometry_references=refs,training_scenarios=6,evaluation_scenarios=len(hold),
        reference_targets=3,reference_bases=6,reference_p=1,
        rationale="Development showed a clustered five-target single scenario exceeding the 3s probe; use small controlled cases, with larger-scale failures retained in S1.",
        random_repetitions=10,seeds=list(range(42000,42010)),
        factors={"P1_deleted_targets":[1,2],"P2_added_targets":[1],
                 "P3_coordinate_shift_m":[100,300,1000],"P4_invalid_sites":[1,2],
                 "P5_omitted_sites":[1,2],"P6_speed_scale":[.8,.9,1.1,1.2],
                 "P7_probability_tilt":[-.2,.2],"P8_dirichlet_concentration":[100,20]},
        deterministic_factors=["P6_speed_scale","P7_probability_tilt"],
        solve_budget_seconds=20,evaluation_budget_seconds=20,
        eval_optimum_method="all six reference p=1 deployments, using same holdout problem",
        s1=dict(J=[8,12],p=[2,3],target_counts=[3,5],type_counts=[3,3,3],scenarios=30,budget=15,workers=2),
        s2=dict(scenarios=[30,150],repetitions=3,workers=[1,2],
                policies=["after_full_certification","after_each_batch"],priorities=["probability","tail"],
                batch_size=32,budget=60,cold_cache=True),
        s0_random=dict(instances=50,seed=9107,targets=3,bases=2,drone_types=2,scenarios=2),
        timing=dict(no_other_experiment_process_during_S2=True,solver_threads=1),
        labels=dict(E2="synthetic perturbations, not observed Agent errors",
                    E7="numerical deadline component only; actual LLM frontend unavailable",
                    E1_E3="not executable without actual annotated corpus and configured model"),
        deviations_from_original_TODO=[
            "Controlled E2 uses six representatives regenerated by the same frozen algorithm, not the formal 150-scenario instance.",
            "Use target counts instead of indistinguishable 10/20/30 percent rounding on three targets.",
            "False-positive perturbation adds one target; larger cases belong to scale testing.",
            "HiGHS available; COPT absent; Gurobi license probe returned error 10009.",
            "No fabricated human labels or measured multi-Agent advantage."
        ])
    save_json(config_path,protocol)
    save_json(ROOT/"configs/protocol_manifest.json",{
        "sha256":hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "source_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/"src").glob("*.py")},
        "source_change_policy":"Record bug fixes and rerun affected results; no result-driven instance replacement."})
    print(json.dumps(manifest,indent=2),flush=True)

if __name__=="__main__":main()
