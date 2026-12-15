"""Shared deterministic tools; the same input and permission boundary for R/S/M."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import math
import copy

BASE=Path(__file__).resolve().parents[1]
RUNTIME=BASE/'data/runtime'
DOCS=[json.loads(s) for s in (BASE/'data/development_corpus.jsonl').read_text().splitlines()]
PLACES=json.loads((RUNTIME/'place_catalog.json').read_text())


def event_bundle(event_id):
    return [{k:r[k] for k in ['source_id','title','text','published_lower','published_upper','body_update_time','T0_proposed','historical_version_verified','text_sha256']} for r in DOCS if r['event_id']==event_id]


def lookup_places(queries):
    out=[]
    for q in queries[:30]:
        hits=[r for r in PLACES if q and (q in r['name'] or r['name'] in q)]
        out.append({'query':q,'matches':hits[:4], 'rule':'Only sourced_current_proxy entries may be joined by the deterministic compiler under declared retrospective assumptions. Model outputs must keep IDs/coordinates null.'})
    return out


def site_registry(event_id):
    assumptions=json.loads((BASE/'configs/idealized_assumptions.json').read_text())
    return {'event_id':event_id,'study_eligible_sites':assumptions['sites'],
        'status':'SHARED_IDEALIZED_STUDY_SITES','verified_real_eligible_sites':[],
        'equipment':assumptions['model_parameters'],'rule':'Study sites and equipment are shared exogenous assumptions; real eligibility unknown. Report locations still need evidence and geometry.'}


def wind_manifest(event_id):
    manifest=json.loads((RUNTIME/(event_id+'_wind_manifest.json')).read_text())
    # Snapshot the file evidence that the agent can inspect through a read-only tool.
    manifest['scenario_file_exists']=(BASE/manifest['scenario_file']).is_file()
    manifest['actual_scenario_sha256']=hashlib.sha256((BASE/manifest['scenario_file']).read_bytes()).hexdigest()
    return manifest


def compact_wind(manifest):
    return {k:v for k,v in manifest.items() if not k.startswith('evaluation') and not k.startswith('mission_evaluation') and k not in ['training_storm_ids','source_observations_path','generator_sha256','source_observations_sha256']}


def audit_wind(manifest):
    codes=[]
    if manifest.get('wind_speed_unit')!='m/s':codes.append('UNIT_MISMATCH')
    if not manifest.get('scenario_file_exists'):codes.append('MISSING_FILE')
    if manifest.get('scenario_file_sha256')!=manifest.get('actual_scenario_sha256'):codes.append('HASH_MISMATCH')
    train=manifest.get('training_storm_ids',[]);evaluate=manifest.get('evaluation_storm_ids',[])
    if len(train)!=len(set(train)):codes.append('DUPLICATE_STORM')
    if set(train)&set(evaluate):codes.append('STORM_SPLIT_OVERLAP')
    if datetime.fromisoformat(manifest['training_max_timestamp'])>=datetime.fromisoformat(manifest['T0']):codes.append('TIME_LEAKAGE')
    prob=manifest.get('sum_probability')
    if not isinstance(prob,(float,int)) or not math.isfinite(prob) or abs(prob-1)>1e-9 or manifest.get('min_probability',0)<=0:codes.append('INVALID_PROBABILITY')
    return {'contract_errors':codes,'contract_status':'FAIL' if codes else 'PASS',
            'as_issued_status':'UNVERIFIED'}


def context(event_id):
    docs=event_bundle(event_id)
    queries=[p['name'] for p in PLACES if any(p['name'] in d['text'] for d in docs)]
    wind=wind_manifest(event_id)
    return {'documents':docs,'place_lookup':lookup_places(queries),'site_registry':site_registry(event_id),
            'wind_manifest':compact_wind(wind),'wind_contract_check':audit_wind(wind),
            'provenance':'Shared deterministic read-only tool results; not a human reference dataset.'}


TOOLS=[
    {'type':'function','function':{'name':'lookup_places','description':'Query shared place catalog. All current entries have unverified geometry or identity; never treat them as qualified launch sites.','parameters':{'type':'object','properties':{'queries':{'type':'array','items':{'type':'string'}}},'required':['queries'],'additionalProperties':False}}},
    {'type':'function','function':{'name':'read_wind_manifest','description':'Read chronological wind manifest and deterministic contract checks for this event.','parameters':{'type':'object','properties':{},'additionalProperties':False}}},
    {'type':'function','function':{'name':'read_site_registry','description':'Read the shared idealized site and equipment register; real eligibility remains unknown.','parameters':{'type':'object','properties':{},'additionalProperties':False}}}
]


def dispatch(name,args,event_id):
    if name=='lookup_places' and set(args)=={'queries'} and isinstance(args['queries'],list) and all(isinstance(x,str) for x in args['queries']):return lookup_places(args['queries'])
    if name=='read_wind_manifest' and not args:
        m=wind_manifest(event_id);return {'manifest':compact_wind(m),'checks':audit_wind(m)}
    if name=='read_site_registry' and not args:return site_registry(event_id)
    raise ValueError('Unsupported tool or invalid arguments')


STATES={'observed_damage','forecast','closed_pending_inspection','closed','reopened','preventive','aggregate','uncertain'}


def validate_instance(instance,event_id):
    errors=[];accepted=[];rejected=[]
    documents={d['source_id']:d for d in event_bundle(event_id)}
    records=instance.get('records')
    if not isinstance(records,list):return {'status':'SCHEMA_ERROR','errors':['records must be a list'],'accepted':[],'rejected':[]}
    seen=set()
    for r in records:
        why=[]
        if not isinstance(r,dict):rejected.append({'record':r,'errors':['RECORD_NOT_OBJECT']});continue
        rid=r.get('id');source=documents.get(r.get('source_id'))
        if not isinstance(rid,str) or not rid or rid in seen:why.append('INVALID_OR_DUPLICATE_ID')
        seen.add(str(rid))
        quote=r.get('evidence')
        if not source or not isinstance(quote,str) or not quote or quote not in source['text']:why.append('NO_EXACT_EVIDENCE')
        place=r.get('place_text')
        if not isinstance(place,str):why.append('PLACE_NOT_STRING')
        if r.get('event_status') not in STATES:why.append('INVALID_STATUS')
        if not isinstance(r.get('task_candidate'),bool):why.append('INVALID_TASK_FLAG')
        if any(r.get(k) is not None for k in ['feature_id','latitude','longitude']):why.append('UNVERIFIED_GEOMETRY_ADMITTED')
        if r.get('site_eligibility','unknown')!='unknown':why.append('UNVERIFIED_SITE_ADMITTED')
        if r.get('task_candidate') and r.get('event_status') not in ['observed_damage','closed_pending_inspection']:why.append('TASK_POLICY_VIOLATION')
        if why:rejected.append({'record':r,'errors':why})
        else:accepted.append(r)
    mandatory=[r for r in records if isinstance(r,dict) and r.get('task_candidate') is True]
    registry=json.loads((BASE/'data/geography_registry.json').read_text())
    unresolved=[r for r in mandatory if len([g for g in registry if r.get('place_text') in g['aliases']])!=1]
    errors+=['UNRESOLVED_TASK_GEOMETRY'] if unresolved else []
    # Idealized exogenous sites satisfy study eligibility; real status remains unknown.
    # Decision-time validation uses training scenarios only; holdout is offline.
    return {'status':'UNRESOLVED_INPUT' if unresolved or rejected else ('READY_DEVELOPMENT' if mandatory else 'NO_TASKS_PROPOSED'),'errors':errors,'accepted':accepted,'rejected':rejected,
            'proposed_records':len(records),'accepted_record_count':len(accepted),'rejected_record_count':len(rejected),
            'exact_quote_supported_count':sum(isinstance(r,dict) and isinstance(r.get('evidence'),str) and bool(r['evidence']) and r.get('source_id') in documents and r['evidence'] in documents[r['source_id']]['text'] for r in records),
            'mandatory_candidates':len(mandatory),'or_dispatch':'SKIPPED_UNRESOLVED_INPUT' if unresolved or rejected else ('READY_FOR_STRICT_COMPILER' if mandatory else 'SKIPPED_EMPTY_PROPOSAL'),
            'evaluation_limitations':['HUMAN_REFERENCE_MISSING','AS_ISSUED_VERSION_UNVERIFIED'],
            'candidate_reachability':'NOT_EVALUABLE','joint_deployment_feasibility':'NOT_EVALUABLE','fixed_deployment_feasibility':'NOT_EVALUABLE',
            'semantic_accuracy':None,'regret':None}
