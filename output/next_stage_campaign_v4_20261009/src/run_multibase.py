"""Predeclared fixed-fleet conditional multi-base experiment; no semantic gold."""
from pathlib import Path
import copy,json,csv,sys,time,hashlib
import numpy as np
from pilot_runtime import BASE,write_json
from old_instance_adapter import project
sys.path.insert(0,str(BASE/'src/core'))
from campaign_solver import solve_instance,clean_json
from run_campaign import audit

def prepare():
 a=json.loads((BASE/'configs/idealized_assumptions.json').read_text());geo=json.loads((BASE/'data/geography_registry.json').read_text())
 source=BASE/'data/runtime/EXT_RAGASA_2025_scenarios.csv'
 with source.open() as f:rows=list(csv.DictReader(f))
 reps=[rows[i] for i in [0,5,10,15,20,25]];rv=np.array([[float(r['east_ms']),float(r['north_ms'])] for r in reps]);counts=[0]*6;mapping=[]
 for r in rows:
  i=int(np.argmin(np.sum((rv-np.array([float(r['east_ms']),float(r['north_ms'])]))**2,axis=1)));n=int(r['assigned_count_5000']);counts[i]+=n
  mapping.append({'source_scenario_id':r['scenario_id'],'representative':reps[i]['scenario_id'],'assigned_count_5000':n})
 assert sum(counts)==5000 and all(counts)
 winds=[{'scenario_id':f'CB{i}','east_ms':float(r['east_ms']),'north_ms':float(r['north_ms']),'prob':counts[i]/5000} for i,r in enumerate(reps)]
 c=copy.deepcopy(a['model_parameters']);features=sorted(geo,key=lambda g:g['feature_id'])
 c.update(bases=[s['xy_m'] for s in a['sites']],base_ids=[s['site_id'] for s in a['sites']],targets=[project(g['latitude'],g['longitude'],a['projection']['origin_lat_lon']) for g in features],
  target_ids=[g['feature_id'] for g in features],service_min=[2.]*len(features),deadlines_min=[30.]*len(features),priority=[1.]*len(features),winds=winds)
 for typ in c['types']:typ['count']=3
 protocol={'phase':'conditional_idealized_development','source_scenario_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
  'wind_reduction':'Deterministic first/stride medoids at indices 0,5,10,15,20,25 of the frozen chronological 30-scenario Ragasa training set. Assign all 30 weights by nearest u/v; counts still sum5000. Six positive scenarios, not the original150.',
  'wind_mapping':mapping,'common_fleet_per_type':3,'total_drones':9,'p_values':[1,2,3],'repetitions':2,'budgets_seconds':30,'workers':2,'threads_per_worker':1,
  'task_scope':'Synthetic three-location stress instance using sourced proxy geometries from different report events. Only museum was a Ragasa named damage task; do not claim all three were Ragasa damage locations.',
  'comparison':'Same fleet, targets, geometry, scenario probabilities, aircraft, task parameters and objective across p. Only number of bases changes. Zero idle/opening costs are inherited; unused aircraft create no cost.',
  'formal_test':False,'semantic_accuracy':None,'real_eligibility':'unknown','p2_p3_structural_fleet_requirement_satisfied':True}
 write_json(BASE/'configs/multibase_protocol.json',protocol);write_json(BASE/'data/multibase_common_instance.json',c)


def main():
 from run_extension import freeze
 freeze();c=json.loads((BASE/'data/multibase_common_instance.json').read_text());proto=json.loads((BASE/'configs/multibase_protocol.json').read_text());summary=[]
 for rep in [1,2]:
  for p in ([1,2,3] if rep==1 else [3,2,1]):
   name=f'p{p}_r{rep}';path=BASE/'results/multibase'/f'{name}.json'
   if path.exists():r=json.loads(path.read_text())
   else:
    inp=copy.deepcopy(c);inp['p']=p;start=time.perf_counter();raw=solve_instance(inp,budget=30,workers=2,route_cap=500)
    checked=audit(inp,raw);elapsed=time.perf_counter()-start
    r=clean_json({**raw,'p':p,'repetition':rep,'fleet_per_type':3,'independent_audit':checked,'pipeline_seconds':elapsed,
     'certificate_returned_within_30s':checked['checked'] and elapsed<=30,'scope':proto['task_scope'],'numeric_instance_sha256':hashlib.sha256(json.dumps(inp,sort_keys=True).encode()).hexdigest()})
    write_json(path,r)
   summary.append({k:r.get(k) for k in ['p','repetition','status','LB','UB','absolute_gap','relative_gap','certificate_valid','tolerance_certified','pipeline_seconds','certificate_returned_within_30s','independent_audit']})
   write_json(BASE/'results/multibase_summary.json',summary)
   print(json.dumps(summary[-1],ensure_ascii=False),flush=True)

if __name__=='__main__':
 if len(sys.argv)>1 and sys.argv[1]=='prepare':prepare()
 else:main()
