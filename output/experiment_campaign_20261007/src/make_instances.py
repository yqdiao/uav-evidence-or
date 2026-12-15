"""Materialize paired p/M/K instance grid and bounded route-generation benchmark."""
import copy
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from model import generate_routes

ROOT=Path(__file__).resolve().parent
DATA=ROOT.parent/'data'


def read(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def project(rows,origin=(22.17,113.55)):
    lat0,lon0=origin;earth=6371000
    return [[earth*math.cos(math.radians(lat0))*math.radians(float(r['lon'])-lon0),
             earth*math.radians(float(r['lat'])-lat0)] for r in rows]


def main():
    preset=json.loads((ROOT/'formal_config.json').read_text())
    windpath=DATA/'derived/wind_v2_20260907/conditional_scenarios_150.csv'
    ws=read(windpath)
    winds=[dict(east_ms=float(w['east_ms']),north_ms=float(w['north_ms']),prob=float(w['probability_weight']),scenario_id=w['scenario_id']) for w in ws]
    out=ROOT/'instances';out.mkdir(exist_ok=True)
    base_rows,target_rows=read(DATA/'stations.csv'),read(DATA/'targets.csv')
    bases,targets=project(base_rows),project(target_rows)
    rng=np.random.default_rng(101)
    lo=np.min(targets,axis=0);hi=np.max(targets,axis=0)
    mac_targets=targets+rng.uniform(lo,hi,size=(6,2)).tolist()
    pools=[('MAC',101,bases,mac_targets,[r['id'] for r in base_rows],
            [dict(id=r['id'],kind='geographic_proxy_not_verified_inspection_asset',source=r['source']) for r in target_rows]+
            [dict(id=f'SYN_EXTRA_{i+1}',kind='synthetic_bbox',source='PCG64 seed101') for i in range(6)])]
    for seed in preset['experiment_grid']['geographic_seeds']:
        rng=np.random.default_rng(seed)
        b=rng.uniform(0,6000,size=(11,2)).tolist();t=rng.uniform(0,6000,size=(15,2)).tolist()
        pools.append(('SYN',seed,b,t,[f'B{i+1}' for i in range(11)],
                      [dict(id=f'T{i+1}',kind='synthetic_uniform_6000m_square',source=f'PCG64 seed{seed}') for i in range(15)]))
    index=[]
    for family,seed,b,t,bids,tmeta in pools:
        for p in preset['experiment_grid']['p']:
            for n in preset['experiment_grid']['targets']:
                for inventory in preset['experiment_grid']['inventory_per_type']:
                    c=copy.deepcopy(preset);name=f'{family}-s{seed}-P{p}-M{n}-K{3*inventory}'
                    c.update(instance_id=name,bases=b,targets=t[:n],p=p,
                             service_min=[2]*n,deadlines_min=[30]*n,priority=[1]*n,winds=winds,
                             scenario_note='Fixed wind-v2 conditional 150-scenario sample shared by all instances.',
                             base_ids=bids,target_metadata=tmeta[:n],
                             geometry_note='MAC: local equirectangular metric with origin22.17N113.55E, spherical radius6371000m; all sites idealized usable. SYN: planar metres.')
                    for typ in c['types']:typ['count']=inventory
                    file=out/(name+'.json');file.write_text(json.dumps(c,ensure_ascii=False,indent=2),encoding='utf8')
                    index.append(dict(instance_id=name,family=family,seed=seed,p=p,targets=n,uavs=3*inventory,
                                      wind_scenarios=150,candidate_bases=len(b),status='generated_not_solved',sha256=hashlib.sha256(file.read_bytes()).hexdigest()))
    with (out/'index.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(index[0]));w.writeheader();w.writerows(index)
    benchmark=[]
    for n in [5,9,15]:
        c=json.loads((out/f'SYN-s101-P1-M{n}-K9.json').read_text(encoding='utf8'))
        # A generator scalability probe only: one base, one 6m/s vector, all types.
        for h in range(3):
            qs,stats=generate_routes(c,0,h,dict(east_ms=6,north_ms=0,prob=1),cap=10000)
            benchmark.append(dict(targets=n,kind=h,cap=10000,**stats,
                                  distinct_targets_in_pool=len({i for q in qs for i in q['seq']}),
                                  max_stops=max((len(q['seq']) for q in qs),default=0)))
    (ROOT/'results/route_generation_benchmark.json').write_text(json.dumps(benchmark,indent=2),encoding='utf8')
    manifest=dict(instances=len(index),macau=27,synthetic=135,all_unsolved=True,
                  paired_factors='All p/K variants use identical full base pool, prefix target sets, and the same 150 wind scenarios.',
                  wind_sha256=hashlib.sha256(windpath.read_bytes()).hexdigest(),
                  preset_sha256=hashlib.sha256((ROOT/'formal_config.json').read_bytes()).hexdigest(),
                  source_sha256={f:hashlib.sha256((DATA/f).read_bytes()).hexdigest() for f in ['stations.csv','targets.csv']},
                  generator_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                  caveat='No large MILP has been launched. Capped route benchmark is NOT an exact large-instance solution.')
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    print(json.dumps(dict(manifest=manifest,route_benchmark=benchmark),indent=2))


if __name__=='__main__':main()
