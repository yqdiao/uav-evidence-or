"""Deterministic evidence-to-model adapter. No paid API and no semantic gold labels."""
from pathlib import Path
from datetime import datetime, timedelta
import copy,csv,hashlib,json,math,sys,time
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src/core'))
import model

def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def filehash(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads((ROOT/p).read_text())
def save(p,v):
    p=ROOT/p;p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
class ContractError(ValueError):
    def __init__(self,code,detail=''):self.code=code;super().__init__(code+(': '+detail if detail else ''))
def require(ok,code,detail=''):
    if not ok:raise ContractError(code,detail)
def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def finite(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def project(lat,lon,origin):
    r=6371000.;lat0,lon0=origin
    return [r*math.cos(math.radians(lat0))*math.radians(lon-lon0),r*math.radians(lat-lat0)]

def validate_geometry(g):
    p=(ROOT/g['source_file']).resolve();require(p.is_relative_to(ROOT),'UNSAFE_SOURCE_PATH')
    require(p.is_file() and filehash(p)==g['source_sha256'],'GEOGRAPHY_HASH_MISMATCH')
    require(g.get('crs')=='WGS84','GEOGRAPHY_CRS_MISMATCH')
    raw=json.loads(p.read_text());ways=[x for x in raw['elements'] if x['type']=='way' and x['id']==g['osm_way_id']]
    require(len(ways)==1,'GEOGRAPHY_IDENTITY_UNRESOLVED');w=ways[0]
    require(g['name'] in w['tags'].get('name:zh',w['tags'].get('name','')),'GEOGRAPHY_IDENTITY_UNRESOLVED')
    nodes={x['id']:x for x in raw['elements'] if x['type']=='node'}
    coords=[nodes[i] for i in w['nodes']]
    box={'south':min(x['lat'] for x in coords),'north':max(x['lat'] for x in coords),'west':min(x['lon'] for x in coords),'east':max(x['lon'] for x in coords)}
    require(box==g['bbox'] and abs(g['latitude']-(box['south']+box['north'])/2)<1e-10 and abs(g['longitude']-(box['west']+box['east'])/2)<1e-10,'GEOMETRY_VALUE_SOURCE_MISMATCH')

def prepare_configuration():
    geo_sources=read('data/geography_sources.json');lookup={x['id']:x for x in geo_sources}
    registry=[]
    for fid,name,sid,osm_id in [('TAIPA_POOL','氹仔中央公園泳池','POOL_OSM',819665840),('COLOANE_KART','路環小型賽車場','KART_OSM',192095904)]:
        source=lookup[sid];require(source['status']=='ARCHIVED','GEOGRAPHY_SOURCE_UNAVAILABLE',sid)
        require(filehash(ROOT/source['file'])==source['sha256'],'GEOGRAPHY_HASH_MISMATCH')
        way=next((w for w in source['ways'] if w['id']==osm_id),None)
        require(way is not None and name in way.get('tags',{}).get('name:zh',way.get('tags',{}).get('name','')),'GEOGRAPHY_IDENTITY_UNRESOLVED')
        b=source['bbox'];lat=(b['south']+b['north'])/2;lon=(b['west']+b['east'])/2
        registry.append(dict(feature_id=fid,name=name,aliases=[name],latitude=lat,longitude=lon,crs='WGS84',
            geometry_type='representative_point_of_current_OSM_facility_boundary',representative_rule='bounding_box_midpoint',
            bbox=b,geometry_status='sourced_current_proxy',source_file=source['file'],source_sha256=source['sha256'],source_url=source['url'],
            osm_way_id=osm_id,osm_way_version=way['version'],osm_way_timestamp=way['timestamp'],
            attribution='© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright',
            official_identity_evidence='SAOLA_SPORTS archived official notice; names only, no coordinates',
            historical_geometry_verified=False,flight_target_point_verified=False,launch_eligibility='unknown'))
    save('data/geography_registry.json',registry)
    preset=read('configs/formal_config.json')
    excluded={'version','parameter_status','bases','targets','service_min','deadlines_min','priority','winds','information','scenario_note','experiment_grid'}
    pars={k:v for k,v in preset.items() if k not in excluded}
    origin=[22.15,113.555]
    xy=[project(g['latitude'],g['longitude'],origin) for g in registry]
    synthetic=[{'site_id':'DEV_B01','xy_m':[xy[0][0]-200,xy[0][1]],'real_eligibility':'unknown'},
               {'site_id':'DEV_B02','xy_m':[(xy[0][0]+xy[1][0])/2+100,(xy[0][1]+xy[1][1])/2],'real_eligibility':'unknown'},
               {'site_id':'DEV_B03','xy_m':[xy[1][0]-200,xy[1][1]],'real_eligibility':'unknown'}]
    ass={'version':'development-assumptions-20261009-v1','mode':'assumption_only_not_operational',
        'parameter_basis':'Inherited synthetic numerical configuration; not calibrated aircraft or inferred report fields',
        'units':{'coordinates':'m','time':'min','power':'W','energy':'Wh','wind':'m/s','cost':'arbitrary_cost_unit'},
        'projection':{'method':'local_equirectangular','origin_lat_lon':origin,'earth_radius_m':6371000.,'crs':'local_metric'},
        'model_parameters':pars,'task_defaults':{'service_min':2.,'deadline_min':30.,'priority':1.},
        'sites':synthetic,'site_assumption':'Three abstract experiment depots defined by offsets from two proxy points. Locations/availability are assumed, not actual eligible sites.',
        'site_generation_rule':'B01 200m west of pool proxy; B02 100m east of midpoint; B03 200m west of kart proxy',
        'structure':{'uniform_stationary_wind':True,'straight_flight_all_pairs':True,'heading_independent_safety':True,'no_mandatory_detours':True,'soft_deadlines_only':True,'no_hard_mission_horizon':True},
        'allow_current_geometry_proxy_for_retrospective_development':True,'historical_as_issued_claim':False,
        'zero_probability_policy':'Remove zero-probability input scenarios before model creation; reject negative probability or nonunit total; no silent renormalization',
        'empty_task_policy':'NO_TASKS_PROPOSED, core not called, no optimization certificate',
        'evaluation':'Each retained future hourly vector is an equally weighted static wind scenario. This is not a time-varying flight simulation.',
        'per_parameter_provenance':{k:'assumed_from_existing_synthetic_config' for k in pars}}
    save('configs/development_assumptions.json',ass)
    save('configs/run_protocol.json',{'version':'development-integration-20261009-v1','model_core':'unchanged snapshot of 20261007 src',
        'main_budget_seconds':30,'monolithic_budget_seconds':30,'evaluation_budget_seconds':20,
        'deadline_budgets_seconds':[0.05,0.2,1.,5.],'workers':[1,2],'repetitions':2,'solver_threads_per_worker':1,
        'timing_order':'reverse worker order in second repetition; development only, not a performance significance study',
        'route_cap':500,'abs_tolerance':1e-7,'rel_tolerance':1e-7,'new_paid_llm_calls':0,
        'scope':'replayed frozen R/S/M outputs; identical numerical instances deduplicated for main solve; no human reference',
        'deadline_scope':'cold adapter + solver + cleanup + independent certificate audit; no cached LLM/retrieval time included; solver gets residual wall budget',
        'not_claimed':['natural semantic accuracy','actual launch eligibility','real deployment regret','LLM multi-agent advantage']})

def wind_inputs(event,manifest=None,wind_rows=None,evaluation_rows=None):
    m=copy.deepcopy(manifest if manifest is not None else read(f'data/runtime/{event}_wind_manifest.json'))
    require(m['event_id']==event,'EVENT_MISMATCH')
    require(m.get('wind_speed_unit')=='m/s','UNIT_MISMATCH')
    require(m.get('wind_direction_convention')=='meteorological_from_degrees','DIRECTION_CONVENTION_MISMATCH')
    t0=datetime.fromisoformat(m['T0'])
    require(datetime.fromisoformat(m['training_max_timestamp'])<t0,'TIME_LEAKAGE')
    train=m['training_storm_ids'];ev=m['evaluation_storm_ids']
    require(len(train)==len(set(train)) and len(ev)==len(set(ev)),'DUPLICATE_STORM')
    require(not set(train)&set(ev) and m['target_storm_id'] not in train,'STORM_SPLIT_OVERLAP')
    for f,h in [('scenario_file','scenario_file_sha256'),('evaluation_file','evaluation_file_sha256')]:
        p=(ROOT/m[f]).resolve();require(p.is_relative_to(ROOT),'UNSAFE_SOURCE_PATH')
        require(p.is_file(),'MISSING_FILE',m[f]);require(filehash(p)==m[h],'HASH_MISMATCH',m[f])
    ws=copy.deepcopy(wind_rows if wind_rows is not None else rows(ROOT/m['scenario_file']))
    es=copy.deepcopy(evaluation_rows if evaluation_rows is not None else rows(ROOT/m['evaluation_file']))
    def parse(items,training):
        seen=set();out=[];zero=[]
        for r in items:
            sid=r['scenario_id'];require(sid and sid not in seen,'DUPLICATE_SCENARIO');seen.add(sid)
            u,v,p,s,d=[float(r[k]) for k in ['east_ms','north_ms','probability_weight','wind_speed_ms','wind_dir_met_deg']]
            require(all(math.isfinite(x) for x in [u,v,p,s,d]),'NONFINITE_WIND')
            require(p>=0,'NEGATIVE_PROBABILITY');require(s>=0 and 0<=d<360,'INVALID_WIND_REPRESENTATION')
            require(abs(math.hypot(u,v)-s)<1e-7 and abs(u+s*math.sin(math.radians(d)))<1e-7 and abs(v+s*math.cos(math.radians(d)))<1e-7,'WIND_VECTOR_MISMATCH')
            if p==0:zero.append(sid);continue
            require(s<=10+1e-9,'WIND_OUTSIDE_DOMAIN')
            if training:
                require(abs(p-int(r['assigned_count_5000'])/m['probability_denominator'])<1e-10,'PROBABILITY_COUNT_MISMATCH')
            out.append(dict(scenario_id=sid,east_ms=u,north_ms=v,prob=p))
        require(out and abs(sum(w['prob'] for w in out)-1)<1e-10,'INVALID_PROBABILITY_TOTAL')
        return out,zero
    winds,removed=parse(ws,True);evaluation,excluded=parse(es,False)
    for r in es:
        ts=datetime.fromisoformat(r['timestamp_utc'])
        require(t0<ts<=t0+timedelta(hours=m['evaluation_horizon_hours']),'EVALUATION_WINDOW_MISMATCH')
        require(r['storm_id']==m['target_storm_id'],'EVALUATION_STORM_MISMATCH')
        require((float(r['wind_speed_ms'])<=10)==(r['in_operating_domain']=='True'),'DOMAIN_FLAG_MISMATCH')
    require(len(set(r['timestamp_utc'] for r in es))==len(es),'DUPLICATE_EVALUATION_TIME')
    return m,winds,evaluation,{'removed_training_zero_probability_ids':removed,'excluded_evaluation_ids':excluded,'evaluation_excluded_probability_mass':m['evaluation_excluded_probability_mass']}

def validate_numerical(c,ass):
    require(ass.get('units')=={'coordinates':'m','time':'min','power':'W','energy':'Wh','wind':'m/s','cost':'arbitrary_cost_unit'},'UNIT_MISMATCH')
    require(all(ass['structure'].get(k) is True for k in ['uniform_stationary_wind','straight_flight_all_pairs','heading_independent_safety','no_mandatory_detours','soft_deadlines_only','no_hard_mission_horizon']),'UNSUPPORTED_STRUCTURE')
    require(c['operating_wind_max_ms']<c['speed_ms'],'WIND_AIRSPEED_CONDITION')
    require(isinstance(c['p'],int) and 1<=c['p']<=len(c['bases']),'INVALID_P')
    require(all(isinstance(t['count'],int) and not isinstance(t['count'],bool) and t['count']>=0 for t in c['types']),'INVALID_FLEET')
    # Too few drones for p is physical infeasibility, not malformed input; let master certify it.
    for group in ['bases','targets']:
        require(all(len(x)==2 and all(finite(v) and abs(v)<30000 for v in x) for x in c[group]),'INVALID_METRIC_COORDINATES')
    for k in ['service_min','deadlines_min','priority']:
        require(len(c[k])==len(c['targets']) and all(finite(x) for x in c[k]),'INVALID_TASK_PARAMETERS',k)
    for k in ['speed_ms','cruise_w','service_w','reserve','turn_min','takeoff_min','landing_min','takeoff_wh','landing_wh','energy_cost_per_wh','launch_cost','turn_cost','theta','beta_l','t_ref','c_ref','alpha','risk_weight','operating_wind_max_ms']:
        require(finite(c[k]),'NONFINITE_PARAMETER',k)
    for typ in c['types']:
        require(finite(typ['battery_wh']) and finite(typ['air_cost_per_min']),'NONFINITE_PARAMETER')
    if c['targets']:
        try:model.validate(c)
        except AssertionError as e:raise ContractError('NUMERICAL_MODEL_INVALID') from e

def compile_instance(event,method,mode='development_assumed',proposal=None,assumptions=None,registry=None,manifest=None,wind_rows=None):
    begin=time.perf_counter()
    require(mode in ['development_assumed','evidence_only'],'INVALID_MODE')
    p=copy.deepcopy(proposal if proposal is not None else read(f'data/proposals/{event}_{method}.json'))
    a=copy.deepcopy(assumptions if assumptions is not None else read('configs/development_assumptions.json'))
    geo=copy.deepcopy(registry if registry is not None else read('data/geography_registry.json'))
    require(p['event_id']==event and p['method']==method,'EVENT_METHOD_MISMATCH')
    m,winds,evaluation,wind_audit=wind_inputs(event,manifest=manifest,wind_rows=wind_rows)
    docs={d['source_id']:d for d in map(json.loads,(ROOT/'data/development_corpus.jsonl').read_text().splitlines()) if d['event_id']==event}
    seen=set();tasks=[];trace=[];dedup={}
    for record in p['task_candidates']+p['context_records']:
        rid=record.get('id');require(isinstance(rid,str) and rid and rid not in seen,'DUPLICATE_RECORD');seen.add(rid)
        d=docs.get(record.get('source_id'));require(d is not None,'UNKNOWN_SOURCE')
        quote=record.get('evidence');require(isinstance(quote,str) and quote and quote in d['text'],'NO_EXACT_EVIDENCE')
        require(datetime.fromisoformat(d['published_upper'])<=datetime.fromisoformat(m['T0']) and (not d.get('body_update_time') or datetime.fromisoformat(d['body_update_time'])<=datetime.fromisoformat(m['T0'])),'POST_T0_SOURCE')
        require(isinstance(record.get('task_candidate'),bool),'INVALID_TASK_FLAG')
    for r in p['task_candidates']:
        require(r['task_candidate'] is True and r['event_status'] in ['observed_damage','closed_pending_inspection'],'TASK_POLICY_VIOLATION')
        matches=[g for g in geo if r['place_text'] in g['aliases']]
        require(len(matches)==1,'UNRESOLVED_MANDATORY_GEOMETRY',r['place_text']);g=matches[0]
        require(g.get('geometry_status')=='sourced_current_proxy','UNRESOLVED_MANDATORY_GEOMETRY')
        validate_geometry(g)
        lat,lon=g['latitude'],g['longitude']
        require(finite(lat) and finite(lon) and 22.10<=lat<=22.23 and 113.52<=lon<=113.60,'GEOGRAPHY_RANGE_MISMATCH')
        require(a.get('allow_current_geometry_proxy_for_retrospective_development') is True,'HISTORICAL_GEOMETRY_UNVERIFIED')
        # These are provenance-preserving assignments, not human semantic adjudication.
        fid=g['feature_id']
        if fid not in dedup:dedup[fid]=len(tasks);tasks.append(g)
        d=docs[r['source_id']];offset=d['text'].find(r['evidence'])
        trace.append({'record_id':r['id'],'source_id':r['source_id'],'source_article_sha256':d['article_sha256'],'evidence_quote':r['evidence'],
          'evidence_start':offset,'evidence_end':offset+len(r['evidence']),'feature_id':fid,'reported_status':r['event_status'],
          'semantic_reference_status':'not_human_annotated','task_rule':'assumed conversion of admitted proposal','geometry_source_url':g['source_url'],
          'geometry_historical_validity':'unverified','point_representation':'assumed_bbox_midpoint'})
    for r in p['context_records']:require(r['task_candidate'] is False,'TASK_CONTEXT_PARTITION_MISMATCH')
    siteids=[s['site_id'] for s in a['sites']];require(len(siteids)==len(set(siteids)),'DUPLICATE_SITE')
    require(all(s['real_eligibility']=='unknown' for s in a['sites']),'UNSUPPORTED_SITE_ELIGIBILITY_CLAIM')
    if mode=='evidence_only':raise ContractError('EVIDENCE_ONLY_NOT_ADMISSIBLE','No verified actual launch sites; current proxy geometry and as-issued versions remain unverified')
    require(a['mode']=='assumption_only_not_operational' and a['historical_as_issued_claim'] is False,'UNDECLARED_ASSUMPTION')
    tasks.sort(key=lambda x:x['feature_id']);ids=[g['feature_id'] for g in tasks]
    for t in trace:t['numeric_target_index']=ids.index(t['feature_id'])
    c=copy.deepcopy(a['model_parameters'])
    c.update(bases=[s['xy_m'] for s in a['sites']],base_ids=siteids,
        targets=[project(g['latitude'],g['longitude'],a['projection']['origin_lat_lon']) for g in tasks],target_ids=ids,
        service_min=[a['task_defaults']['service_min']]*len(tasks),deadlines_min=[a['task_defaults']['deadline_min']]*len(tasks),priority=[a['task_defaults']['priority']]*len(tasks),winds=winds)
    validate_numerical(c,a)
    return {'event_id':event,'method':method,'mode':mode,'status':'READY_DEVELOPMENT' if tasks else 'NO_TASKS_PROPOSED',
        'numeric_instance':c,'numeric_hash':digest(c),'input_hashes':{'proposal':digest(p),'assumptions':digest(a),'registry':digest(geo),'manifest':digest(m)},
        'lineage':trace,'geographic_features':tasks,'assumed_sites':copy.deepcopy(a['sites']),
        'T0':m['T0'],'evaluation_winds':evaluation,'wind_audit':wind_audit,'original_input_blockers':p['input_blockers'],
        'remaining_real_world_limitations':['NO_HUMAN_REFERENCE','AS_ISSUED_VERSION_UNVERIFIED','HISTORICAL_GEOMETRY_UNVERIFIED','NO_ACTUAL_LAUNCH_ELIGIBILITY','HARDWARE_AND_SERVICE_PARAMETERS_ASSUMED','STRAIGHT_FLIGHT_ASSUMED'],
        'semantic_accuracy':None,'real_deployment_regret':None,'compile_seconds':time.perf_counter()-begin}

def main():
    prepare_configuration();summary=[]
    for event in ['DEV_SAOLA_2023','DEV_YAGI_2024']:
        for method in ['R','S','M']:
            x=compile_instance(event,method);save(f'data/compiled/{event}_{method}.json',x)
            y=compile_instance(event,method);require(x['numeric_hash']==y['numeric_hash'],'NONDETERMINISTIC_ADAPTER')
            summary.append({k:x[k] for k in ['event_id','method','status','numeric_hash','compile_seconds']})
    save('results/compilation_summary.json',summary);print(json.dumps(summary,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
