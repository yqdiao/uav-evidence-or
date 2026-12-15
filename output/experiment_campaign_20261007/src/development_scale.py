"""Resource-limited scale exploration; every capped/unfinished case is retained."""
import copy
import json
import math
import time
from pathlib import Path
import numpy as np
import model
from campaign_solver import save_json,solve_scenario

ROOT=Path(__file__).resolve().parents[1]

def main():
    formal=json.loads((ROOT/"src/formal_config.json").read_text())
    mac=json.loads((ROOT/"archive/multistop_v1/instances/MAC-s101-P1-M15-K9.json").read_text())
    rng=np.random.Generator(np.random.PCG64(91001))
    pts={
        "uniform":rng.uniform([0,0],[6000,5000],size=(15,2)).tolist(),
        "clustered":(rng.normal(0,500,size=(15,2))+[3000,2200]).tolist(),
        "elongated":np.column_stack([rng.uniform(0,11000,15),rng.uniform(0,500,15)]).tolist(),
        "macau_proxy_and_archived_synthetic_extension":mac["targets"][:15],
    }
    winds=[dict(east_ms=0,north_ms=0,prob=1),
           dict(east_ms=9,north_ms=0,prob=1),
           dict(east_ms=0,north_ms=9,prob=1)]
    counts=[];solves=[]
    for layout,targets in pts.items():
        for n in [3,4,5,6,7,8,9,10,12,15]:
            c=copy.deepcopy(formal);c.update(targets=targets[:n],service_min=[2]*n,
                deadlines_min=[20]*n,priority=[1]*n,winds=[winds[0]])
            for h in range(3):
                for oi,w in enumerate(winds):
                    model.ROUTE_DEADLINE=time.perf_counter()+2
                    begin=time.perf_counter()
                    try:
                        qs,st=model.generate_routes(c,0,h,w,cap=5000)
                        counts.append(dict(layout=layout,targets=n,type=h,wind=oi,**st))
                    except TimeoutError:
                        counts.append(dict(layout=layout,targets=n,type=h,wind=oi,
                            complete=False,status="TIME_LIMIT",seconds=time.perf_counter()-begin))
                    finally:model.ROUTE_DEADLINE=math.inf
            if n<=5:
                c["winds"]=[winds[1]]
                z=[1,1,1,0,0,0]
                a=solve_scenario(c,0,z,time.perf_counter()+3,route_cap=500)
                solves.append(dict(layout=layout,targets=n,**{k:a.get(k) for k in [
                    "status","seconds","variables","rows","route_count","q_lb","q_ub","integer_certified"]}))
                print("scale",layout,n,a["status"],a.get("seconds"),flush=True)
    save_json(ROOT/"results/development_scale.json",dict(scope="development only",seed=91001,
        route_counts=counts,recourse=solves,cap=5000,route_seconds_limit=2,recourse_seconds_limit=3))
    print("saved scale report",len(counts),len(solves),flush=True)

if __name__=="__main__":main()
