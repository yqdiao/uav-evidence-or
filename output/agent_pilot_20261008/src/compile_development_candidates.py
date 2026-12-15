"""Deterministically compile admitted records with immutable numerical wind inputs.

No text produced by an LLM can replace the canonical numerical manifest. Human
reference availability is separate from whether a solver input is complete.
"""
from pathlib import Path
import csv
import hashlib
import json
import math
from datetime import datetime, timedelta
from pilot_runtime import BASE, OUT, write_json
from agent_tools import wind_manifest, audit_wind

compiled=[]
for folder in sorted((OUT/'runs').iterdir()):
    result=json.loads((folder/'result.json').read_text())
    if result['status']!='COMPLETED_INCOMPLETE_INPUT':continue
    gate=json.loads((folder/'validation.json').read_text())
    event=result['event_id'];manifest=wind_manifest(event)
    assert audit_wind(manifest)['contract_status']=='PASS'
    for path_field,hash_field in [('scenario_file','scenario_file_sha256'),('evaluation_file','evaluation_file_sha256')]:
        path=(BASE/manifest[path_field]).resolve()
        if not path.is_relative_to(BASE):raise ValueError('Numerical artifact outside declared package')
        assert hashlib.sha256(path.read_bytes()).hexdigest()==manifest[hash_field]
    with (BASE/manifest['evaluation_file']).open() as f:evaluation=list(csv.DictReader(f))
    t0=datetime.fromisoformat(manifest['T0']);end=t0+timedelta(hours=manifest['evaluation_horizon_hours'])
    assert all(t0<datetime.fromisoformat(r['timestamp_utc'])<=end for r in evaluation)
    active=[r for r in evaluation if float(r['probability_weight'])>0]
    assert abs(sum(float(r['probability_weight']) for r in active)-1)<1e-12
    assert all(0<=float(r['wind_speed_ms'])<=10 for r in active)
    tasks=[dict(r,evidence_provenance_type='reported',task_rule_provenance_type='assumed',geometry_status='unverified') for r in gate['accepted'] if r['task_candidate']]
    blockers=['NO_VERIFIED_LAUNCH_SITES','FLEET_AND_TASK_PARAMETER_ADAPTER_NOT_FROZEN']
    if tasks and any(r['latitude'] is None or r['longitude'] is None for r in tasks):blockers.append('UNRESOLVED_MANDATORY_TARGET_GEOMETRY')
    candidate={'event_id':event,'method':result['method'],'status':'INCOMPLETE_REPRESENTATION','task_candidates':tasks,
        'context_records':[r for r in gate['accepted'] if not r['task_candidate']], 'eligible_launch_sites':[],
        'canonical_wind_manifest':manifest,'numeric_authority':'deterministic pipeline files only; LLM wind_audit is advisory text',
        'input_blockers':blockers,'evaluation_limitations':['NO_HUMAN_REFERENCE','AS_ISSUED_VERSION_UNVERIFIED'],
        'solver_dispatched':False,'objective':None,'LB':None,'UB':None,'gap':None,
        'historical_agent_window_claims':'Continuous-window membership verified by timestamps; textual criticism cannot alter data.'}
    write_json(folder/'compiled_candidate_instance.json',candidate)
    compiled.append({'event_id':event,'method':result['method'],'input_blockers':blockers,'numerical_checks_passed':True,'solver_dispatched':False})
write_json(OUT/'compiled_instances_summary.json',compiled)
print(json.dumps(compiled,ensure_ascii=False,indent=2))
