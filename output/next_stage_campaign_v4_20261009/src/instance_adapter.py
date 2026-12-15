"""Strict new-record adapter; retain uncertainty rather than silently drop mandatory tasks."""
from pathlib import Path
from datetime import datetime
import copy,json,time,hashlib
from old_instance_adapter import ContractError,require,project,validate_geometry,validate_numerical,wind_inputs,digest
from agent_tools import validate_instance,event_bundle
BASE=Path(__file__).resolve().parents[1]

def compile_instance(event,proposal):
 start=time.perf_counter();checked=validate_instance(proposal,event)
 require(not checked['rejected'],'REJECTED_RECORDS_REMAIN')
 a=json.loads((BASE/'configs/idealized_assumptions.json').read_text());geo=json.loads((BASE/'data/geography_registry.json').read_text())
 m,winds,wa=decision_wind_inputs(event)
 docs={d['source_id']:d for d in event_bundle(event)};tasks={};trace=[]
 for r in checked['accepted']:
  d=docs[r['source_id']]
  require(datetime.fromisoformat(d['published_upper'])<=datetime.fromisoformat(m['T0']),'POST_T0_SOURCE')
  if not r['task_candidate']:continue
  require(r['event_status'] in ['observed_damage','closed_pending_inspection'],'TASK_POLICY_VIOLATION')
  require(r['place_text'] and r['place_text'] in d['text'],'PLACE_NAME_NOT_IN_SOURCE')
  matches=[g for g in geo if r['place_text'] in g['aliases']]
  require(len(matches)==1,'UNRESOLVED_MANDATORY_GEOMETRY',r['place_text']);g=matches[0];validate_geometry(g)
  require(g['geometry_status']=='sourced_current_proxy' and a['allow_current_geometry_proxy_for_retrospective_development'],'GEOMETRY_ASSUMPTION_MISSING')
  require(22.10<=g['latitude']<=22.23 and 113.52<=g['longitude']<=113.60,'GEOGRAPHY_RANGE')
  tasks[g['feature_id']]=g;offset=d['text'].find(r['evidence'])
  trace.append({'record_id':r['id'],'source_id':r['source_id'],'source_text_sha256':d['text_sha256'],'evidence_quote':r['evidence'],
    'evidence_start':offset,'evidence_end':offset+len(r['evidence']),'feature_id':g['feature_id'],'reported_status':r['event_status'],
    'semantic_reference_status':'NOT_HUMAN_ANNOTATED','geometry_source_url':g['source_url'],'geometry_source_sha256':g['source_sha256'],
    'historical_geometry_verified':False,'point_representation':'assumed_bbox_midpoint'})
 features=[tasks[k] for k in sorted(tasks)]
 c=copy.deepcopy(a['model_parameters']);c.update(bases=[s['xy_m'] for s in a['sites']],base_ids=[s['site_id'] for s in a['sites']],
  targets=[project(g['latitude'],g['longitude'],a['projection']['origin_lat_lon']) for g in features],target_ids=[g['feature_id'] for g in features],
  service_min=[a['task_defaults']['service_min']]*len(features),deadlines_min=[a['task_defaults']['deadline_min']]*len(features),priority=[a['task_defaults']['priority']]*len(features),winds=winds)
 validate_numerical(c,a)
 return {'status':'READY_DEVELOPMENT' if features else 'NO_TASKS_PROPOSED','event_id':event,'numeric_instance':c,'numeric_hash':digest(c),'lineage':trace,
  'wind_audit':wa,'compile_seconds':time.perf_counter()-start,'semantic_accuracy':None,'real_deployment_regret':None,
  'remaining_limitations':['NO_HUMAN_REFERENCE','HISTORICAL_VERSIONS_UNVERIFIED','CURRENT_GEOMETRY_PROXY','ABSTRACT_BASES','ASSUMED_EQUIPMENT','REGIONAL_10M_WIND','STRAIGHT_FLIGHT_ASSUMPTION']}


def compile_named_scope(event,proposal):
 """Explicit subset experiment, with full excluded queue; no full-instance assertion."""
 check=validate_instance(proposal,event)
 geo=json.loads((BASE/'data/geography_registry.json').read_text());docs={d['source_id']:d for d in event_bundle(event)}
 kept=[];excluded=copy.deepcopy(check['rejected'])
 for r in check['accepted']:
  if r['task_candidate']:
   matches=[g for g in geo if r['place_text'] in g['aliases']]
   if not r['place_text'] or r['place_text'] not in docs[r['source_id']]['text'] or len(matches)!=1:
    excluded.append({'record':r,'errors':['OUTSIDE_NAMED_GEOGRAPHIC_SCOPE']});continue
  kept.append(r)
 scoped=copy.deepcopy(proposal);scoped['records']=kept
 result=compile_instance(event,scoped)
 result.update(certificate_scope='ONLY_ACCEPTED_NAMED_POINT_TASKS',original_proposal_sha256=digest(proposal),scoped_proposal_sha256=digest(scoped),
  excluded_record_queue=excluded,all_report_incidents_represented=False,
  scope_note='Excluded records remain in a visible queue. Complete-report certification is unavailable. Semantic validity is not established by exact quote matching.')
 return result


def decision_wind_inputs(event):
 """Read only training scenario file; target-future file is not an input dependency."""
 import csv,math
 full=json.loads((BASE/'data/runtime'/f'{event}_wind_manifest.json').read_text())
 m={k:v for k,v in full.items() if not k.startswith('evaluation') and not k.startswith('mission_evaluation')}
 require(m['event_id']==event and m['wind_speed_unit']=='m/s' and m['wind_direction_convention']=='meteorological_from_degrees','WIND_METADATA_MISMATCH')
 require(datetime.fromisoformat(m['training_max_timestamp'])<datetime.fromisoformat(m['T0']),'TIME_LEAKAGE')
 require(len(m['training_storm_ids'])==len(set(m['training_storm_ids'])) and m['target_storm_id'] not in m['training_storm_ids'],'STORM_SPLIT_OVERLAP')
 path=(BASE/m['scenario_file']).resolve();require(path.is_relative_to(BASE) and path.is_file(),'MISSING_TRAINING_SCENARIOS')
 require(hashlib.sha256(path.read_bytes()).hexdigest()==m['scenario_file_sha256'],'TRAINING_HASH_MISMATCH')
 with path.open() as f:items=list(csv.DictReader(f))
 winds=[];seen=set();removed=[]
 for row in items:
  sid=row['scenario_id'];require(sid and sid not in seen,'DUPLICATE_SCENARIO');seen.add(sid)
  u,v,p,s,d=[float(row[k]) for k in ['east_ms','north_ms','probability_weight','wind_speed_ms','wind_dir_met_deg']]
  require(all(math.isfinite(x) for x in [u,v,p,s,d]) and p>=0 and s>=0 and 0<=d<360,'INVALID_WIND_VALUE')
  require(abs(math.hypot(u,v)-s)<1e-7 and abs(u+s*math.sin(math.radians(d)))<1e-7 and abs(v+s*math.cos(math.radians(d)))<1e-7,'WIND_VECTOR_MISMATCH')
  require(abs(p-int(row['assigned_count_5000'])/m['probability_denominator'])<1e-10,'PROBABILITY_COUNT_MISMATCH')
  if p==0:removed.append(sid);continue
  require(s<=10,'WIND_OUTSIDE_DOMAIN');winds.append({'scenario_id':sid,'east_ms':u,'north_ms':v,'prob':p})
 require(winds and abs(sum(w['prob'] for w in winds)-1)<1e-10,'INVALID_PROBABILITY_TOTAL')
 return m,winds,{'removed_training_zero_probability_ids':removed,'target_future_inputs_read':False,'as_issued_version':'UNVERIFIED'}
